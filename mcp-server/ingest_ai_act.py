"""Importiert den AI Act (deutsch) in Andis Supabase-Tabellen
radar.source_documents / radar.source_passages und erzeugt die Embeddings.

Standard ist die konsolidierte Fassung 02024R1689-20260727: VO (EU) 2024/1689
in der Fassung der VO (EU) 2026/1744 (Digital Omnibus) inkl. Berichtigungen.
Konsolidierte Fassungen enthalten keine Erwägungsgründe.

Im Docker-Container (empfohlen, nutzt mcp-server/.env):

    docker compose run --rm mcp-server python ingest_ai_act.py

Lokal mit Python:

    python ingest_ai_act.py                      # lädt vom Amt für Veröffentlichungen
    python ingest_ai_act.py --html ai-act.html   # gespeicherte Seite verwenden
    python ingest_ai_act.py --dry-run            # nur zerlegen und zählen, keine DB
    python ingest_ai_act.py --celex 32024R1689   # Originalfassung 2024 (mit ErwG)

Das Skript ist wiederholbar: Dieselbe Fassung (source_key + source_version)
wird aktualisiert statt doppelt angelegt. Unveränderte Passagen behalten
passage_id und Embedding; eingebettet wird nur, was noch kein Embedding hat
(oder alles mit --reembed, z. B. nach einem Wechsel des Embedding-Modells).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone

import httpx

import rag
from ai_act_parser import parse_html, summary


DEFAULT_CELEX = "02024R1689-20260727"

# Maschinen-Schnittstelle (Cellar) des Amts für Veröffentlichungen der EU.
# eur-lex.europa.eu selbst blockiert Skripte mit einem Bot-Schutz.
CELLAR_URL = "http://publications.europa.eu/resource/celex/{celex}"
EURLEX_URL = "https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:{celex}"

# Erwartete Anzahl je Fassung (zur Kontrolle des Parsers)
EXPECTED = {
    "32024R1689": {"artikel": 113, "anhaenge": 13, "erwaegungsgruende": 180},
    "02024R1689-20260727": {"artikel": 119, "anhaenge": 14,
                            "erwaegungsgruende": 0},
}


def document_title(celex: str) -> str:
    m = re.match(r"^0(\d{4})R(\d{4})-(\d{4})(\d{2})(\d{2})$", celex)
    if m:
        return (f"Verordnung (EU) {m.group(1)}/{int(m.group(2))} "
                f"(KI-Verordnung / AI Act), konsolidierte Fassung vom "
                f"{m.group(5)}.{m.group(4)}.{m.group(3)}"
                + (" inkl. Verordnung (EU) 2026/1744 (Digital Omnibus)"
                   if m.group(3) >= "2026" and m.group(2) == "1689" else ""))
    return "Verordnung (EU) 2024/1689 (KI-Verordnung / AI Act)"


def load_html(args) -> str:
    if args.html:
        with open(args.html, encoding="utf-8") as fh:
            return fh.read()

    url = CELLAR_URL.format(celex=args.celex)
    print(f"Lade {url} ...")
    response = httpx.get(
        url,
        timeout=120,
        follow_redirects=True,
        headers={"Accept": "application/xhtml+xml",
                 "Accept-Language": "deu",
                 "User-Agent": "compliance-radar-ingest"},
    )
    response.raise_for_status()
    if not re.search(r"Artikel(\s|&nbsp;|&#160;)+1\b", response.text):
        sys.exit(
            "Die Antwort enthält keinen Verordnungstext. Seite auf EUR-Lex im "
            "Browser öffnen, mit Strg+S als 'Webseite, nur HTML' speichern und "
            "mit --html <datei> erneut starten."
        )
    return response.text


def check_counts(counts: dict, celex: str) -> None:
    print("Zerlegt:", json.dumps(counts, ensure_ascii=False))
    for key, expected in EXPECTED.get(celex, {}).items():
        if counts.get(key) != expected:
            print(f"  Hinweis: {key} = {counts.get(key)}, erwartet {expected}. "
                  "Parser prüfen.")


def upsert_document(cur, args) -> int:
    cur.execute("""
        INSERT INTO radar.source_documents
            (source_key, source_version, title, source_url,
             language_code, retrieved_at)
        VALUES (%s, %s, %s, %s, 'de', %s)
        ON CONFLICT (source_key, source_version, language_code) DO UPDATE SET
            title = EXCLUDED.title,
            source_url = EXCLUDED.source_url,
            retrieved_at = EXCLUDED.retrieved_at
        RETURNING document_id
    """, (
        args.source_key,
        args.celex,
        document_title(args.celex),
        EURLEX_URL.format(celex=args.celex),
        datetime.now(timezone.utc),
    ))
    return cur.fetchone()["document_id"]


def upsert(conn, args, passages) -> int:
    """Schreibt Dokument und Passagen; gibt die document_id zurück."""

    with conn.cursor() as cur:
        document_id = upsert_document(cur, args)

        for p in passages:
            cur.execute("""
                INSERT INTO radar.source_passages
                    (document_id, passage_order, citation_label, original_text)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (document_id, passage_order) DO UPDATE SET
                    citation_label = EXCLUDED.citation_label,
                    original_text = EXCLUDED.original_text,
                    embedding = CASE
                        WHEN (source_passages.original_text,
                              source_passages.citation_label)
                             IS DISTINCT FROM
                             (EXCLUDED.original_text, EXCLUDED.citation_label)
                        THEN NULL ELSE source_passages.embedding END
            """, (document_id, p.order, p.citation_label, p.text))

        # Überzählige alte Passagen entfernen (falls der Text kürzer wurde).
        # Passagen, auf die ein gespeicherter Prüflauf verweist, bleiben.
        cur.execute("""
            DELETE FROM radar.source_passages p
            WHERE p.document_id = %s AND p.passage_order > %s
              AND NOT EXISTS (SELECT 1 FROM radar.assessment_sources s
                              WHERE s.passage_id = p.passage_id)
        """, (document_id, len(passages)))
    conn.commit()
    return document_id


def embed_missing(conn, document_id: int, passages, reembed: bool) -> int:
    """Bettet Passagen ohne Embedding ein (mit --reembed: alle)."""

    by_order = {p.order: p for p in passages}
    batch_size = 100
    done = 0

    if reembed:
        with conn.cursor() as cur:
            cur.execute("UPDATE radar.source_passages SET embedding = NULL "
                        "WHERE document_id = %s", (document_id,))
        conn.commit()

    while True:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT passage_id, passage_order, citation_label, original_text
                FROM radar.source_passages
                WHERE document_id = %s AND embedding IS NULL
                ORDER BY passage_order
                LIMIT %s
            """, (document_id, batch_size))
            rows = cur.fetchall()

        if not rows:
            return done

        texts = []
        for row in rows:
            p = by_order.get(row["passage_order"])
            if p is not None and p.text == row["original_text"]:
                texts.append(p.embedding_text())
            else:   # alte Passage, die noch von einem Prüflauf genutzt wird
                texts.append(f"KI-Verordnung (EU) 2024/1689, "
                             f"{row['citation_label']}\n{row['original_text']}")

        vectors = rag.embed(texts, kind="passage")   # prüft Länge, normiert

        with conn.cursor() as cur:
            for row, vector in zip(rows, vectors):
                cur.execute("""
                    UPDATE radar.source_passages
                    SET embedding = %s::public.vector
                    WHERE passage_id = %s
                """, (rag.to_pgvector(vector), row["passage_id"]))
        conn.commit()

        done += len(rows)
        print(f"  Embeddings: {done} (Dimension {len(vectors[0])})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--celex", default=DEFAULT_CELEX,
                        help=f"CELEX-Nummer der Fassung (Standard {DEFAULT_CELEX}); "
                             "wird als source_version gespeichert")
    parser.add_argument("--html", help="gespeicherte HTML-Datei dieser Fassung")
    parser.add_argument("--source-key", default=rag.source_key(),
                        help="source_key in radar.source_documents "
                             f"(Standard {rag.DEFAULT_SOURCE_KEY})")
    parser.add_argument("--no-recitals", action="store_true",
                        help="Erwägungsgründe nicht importieren")
    parser.add_argument("--dry-run", action="store_true",
                        help="nur zerlegen, nichts in die DB schreiben")
    parser.add_argument("--export", metavar="DATEI.jsonl",
                        help="Passagen zusätzlich als JSONL speichern")
    parser.add_argument("--skip-embeddings", action="store_true",
                        help="nur Text importieren (Volltextsuche)")
    parser.add_argument("--reembed", action="store_true",
                        help="alle Embeddings dieser Fassung neu erzeugen")
    args = parser.parse_args()

    html = load_html(args)
    passages = parse_html(html, include_recitals=not args.no_recitals)
    check_counts(summary(passages), args.celex)

    if args.export:
        with open(args.export, "w", encoding="utf-8") as fh:
            for p in passages:
                fh.write(json.dumps(p.__dict__, ensure_ascii=False) + "\n")
        print(f"Exportiert nach {args.export}")

    if args.dry_run:
        for p in passages[:5]:
            print(f"  [{p.order}] {p.citation_label}: {p.text[:80]}...")
        return

    if not args.skip_embeddings and not rag.embeddings_configured():
        sys.exit("EMBED_API_KEY fehlt in der .env. Schlüssel eintragen oder "
                 "mit --skip-embeddings nur den Text importieren.")

    from database import get_connection   # erst hier: braucht DB_* Variablen

    with get_connection() as conn:
        document_id = upsert(conn, args, passages)
        print(f"{len(passages)} Passagen gespeichert "
              f"({args.source_key} / {args.celex}, document_id {document_id}).")

        if args.skip_embeddings:
            print("Embeddings übersprungen (--skip-embeddings).")
        else:
            print(f"Erzeuge Embeddings mit {rag.embedding_model()} "
                  f"({rag.embedding_dimensions()} Dimensionen) ...")
            count = embed_missing(conn, document_id, passages, args.reembed)
            print(f"Fertig: {count} Passagen neu eingebettet.")


if __name__ == "__main__":
    main()
