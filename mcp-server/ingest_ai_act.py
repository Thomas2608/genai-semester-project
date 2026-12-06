"""Importiert den AI Act (VO (EU) 2024/1689, deutsch) in radar.source_passages
und erzeugt die Embeddings.

Im Docker-Container (empfohlen, nutzt mcp-server/.env):

    docker compose run --rm mcp-server python ingest_ai_act.py

Lokal mit Python:

    python ingest_ai_act.py                      # lädt von EUR-Lex
    python ingest_ai_act.py --html ai-act.html   # gespeicherte Seite verwenden
    python ingest_ai_act.py --dry-run            # nur zerlegen und zählen, keine DB

Das Skript ist wiederholbar: Unveränderte Passagen behalten ihre passage_id und
ihr Embedding. Neu eingebettet wird nur, was neu ist, sich geändert hat oder
mit einem anderen EMBED_MODEL erstellt wurde.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import httpx

import rag
from ai_act_parser import parse_html, summary


DEFAULT_URL = (
    "https://eur-lex.europa.eu/legal-content/DE/TXT/HTML/"
    "?uri=CELEX:32024R1689"
)

# Erwartete Anzahl in der Amtsblatt-Fassung 2024/1689
EXPECTED = {"artikel": 113, "anhaenge": 13, "erwaegungsgruende": 180}


def load_html(args) -> tuple[str, str]:
    if args.html:
        with open(args.html, encoding="utf-8") as fh:
            return fh.read(), args.url or DEFAULT_URL

    print(f"Lade {args.url} ...")
    response = httpx.get(
        args.url,
        timeout=120,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compliance-radar ingest)",
                 "Accept-Language": "de"},
    )
    response.raise_for_status()
    if "Artikel 1" not in response.text:
        sys.exit(
            "Die Seite enthält keinen Verordnungstext (evtl. Bot-Schutz von "
            "EUR-Lex). Seite im Browser öffnen, mit Strg+S als 'Webseite, nur "
            "HTML' speichern und mit --html <datei> erneut starten."
        )
    return response.text, args.url


def check_counts(counts: dict) -> None:
    print("Zerlegt:", json.dumps(counts, ensure_ascii=False))
    for key, expected in EXPECTED.items():
        if counts.get(key) != expected:
            print(f"  Hinweis: {key} = {counts.get(key)}, erwartet {expected}. "
                  "Bei einer konsolidierten Fassung kann das stimmen, sonst "
                  "Parser prüfen.")


def upsert(conn, args, html: str, url: str, passages) -> None:
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO radar.source_documents
                (document_id, title, celex, language, source_url,
                 retrieved_at, sha256)
            VALUES (%s, %s, %s, 'de', %s, %s, %s)
            ON CONFLICT (document_id) DO UPDATE SET
                title = EXCLUDED.title,
                celex = EXCLUDED.celex,
                language = EXCLUDED.language,
                source_url = EXCLUDED.source_url,
                retrieved_at = EXCLUDED.retrieved_at,
                sha256 = EXCLUDED.sha256
        """, (
            args.document_id,
            "Verordnung (EU) 2024/1689 (KI-Verordnung / AI Act)",
            "32024R1689",
            url,
            datetime.now(timezone.utc),
            hashlib.sha256(html.encode("utf-8")).hexdigest(),
        ))

        for p in passages:
            cur.execute("""
                INSERT INTO radar.source_passages
                    (document_id, passage_order, citation_label, kind,
                     article, heading, chapter, original_text)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (document_id, passage_order) DO UPDATE SET
                    citation_label = EXCLUDED.citation_label,
                    kind = EXCLUDED.kind,
                    article = EXCLUDED.article,
                    heading = EXCLUDED.heading,
                    chapter = EXCLUDED.chapter,
                    original_text = EXCLUDED.original_text,
                    embedding = CASE
                        WHEN (source_passages.original_text,
                              source_passages.citation_label,
                              coalesce(source_passages.heading, ''))
                             IS DISTINCT FROM
                             (EXCLUDED.original_text,
                              EXCLUDED.citation_label,
                              coalesce(EXCLUDED.heading, ''))
                        THEN NULL ELSE source_passages.embedding END
            """, (args.document_id, p.order, p.citation_label, p.kind,
                  p.article, p.heading, p.chapter, p.text))

        # Überzählige alte Passagen entfernen (falls der Text kürzer wurde).
        # Passagen, auf die ein gespeicherter Prüflauf verweist, bleiben.
        cur.execute("SELECT to_regclass('radar.assessment_sources') AS t")
        keep_referenced = (
            "AND NOT EXISTS (SELECT 1 FROM radar.assessment_sources s "
            "WHERE s.passage_id = p.passage_id)"
            if cur.fetchone()["t"] else ""
        )
        cur.execute(f"""
            DELETE FROM radar.source_passages p
            WHERE p.document_id = %s AND p.passage_order > %s
            {keep_referenced}
        """, (args.document_id, len(passages)))
    conn.commit()


def embed_missing(conn, args) -> int:
    model = rag.embedding_model()
    batch_size = int(os.environ.get("EMBED_BATCH_SIZE", "32"))
    done = 0

    while True:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT passage_id, citation_label, heading, chapter,
                       original_text
                FROM radar.source_passages
                WHERE document_id = %s
                  AND (embedding IS NULL OR embedding_model IS DISTINCT FROM %s)
                ORDER BY passage_order
                LIMIT %s
            """, (args.document_id, model, batch_size))
            rows = cur.fetchall()

        if not rows:
            return done

        texts = []
        for row in rows:
            head = f"KI-Verordnung (EU) 2024/1689, {row['citation_label']}"
            if row["heading"]:
                head += f" – {row['heading']}"
            if row["chapter"]:
                head += f" ({row['chapter']})"
            texts.append(f"{head}\n{row['original_text']}")

        vectors = rag.embed(texts, kind="passage")

        with conn.cursor() as cur:
            for row, vector in zip(rows, vectors):
                cur.execute("""
                    UPDATE radar.source_passages
                    SET embedding = %s::public.vector, embedding_model = %s
                    WHERE passage_id = %s
                """, (rag.to_pgvector(vector), model, row["passage_id"]))
        conn.commit()

        done += len(rows)
        print(f"  Embeddings: {done} (Dimension {len(vectors[0])})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--html", help="gespeicherte EUR-Lex-HTML-Datei")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--document-id",
                        default=os.environ.get("RAG_DOCUMENT_ID",
                                               rag.DEFAULT_DOCUMENT_ID))
    parser.add_argument("--no-recitals", action="store_true",
                        help="Erwägungsgründe nicht importieren")
    parser.add_argument("--dry-run", action="store_true",
                        help="nur zerlegen, nichts in die DB schreiben")
    parser.add_argument("--export", metavar="DATEI.jsonl",
                        help="Passagen zusätzlich als JSONL speichern")
    parser.add_argument("--skip-embeddings", action="store_true",
                        help="nur Text importieren (Volltextsuche)")
    args = parser.parse_args()

    html, url = load_html(args)
    passages = parse_html(html, include_recitals=not args.no_recitals)
    check_counts(summary(passages))

    if args.export:
        with open(args.export, "w", encoding="utf-8") as fh:
            for p in passages:
                fh.write(json.dumps(p.__dict__, ensure_ascii=False) + "\n")
        print(f"Exportiert nach {args.export}")

    if args.dry_run:
        for p in passages[:5]:
            print(f"  [{p.order}] {p.citation_label}: {p.text[:80]}...")
        return

    from database import get_connection   # erst hier: braucht DB_* Variablen

    with get_connection() as conn:
        upsert(conn, args, html, url, passages)
        print(f"{len(passages)} Passagen gespeichert ({args.document_id}).")

        if args.skip_embeddings:
            print("Embeddings übersprungen (--skip-embeddings).")
        elif not rag.embeddings_configured():
            print("EMBED_BASE_URL/EMBED_MODEL fehlen: keine Embeddings erzeugt. "
                  "Die Suche läuft dann nur als Volltextsuche.")
        else:
            print(f"Erzeuge Embeddings mit {rag.embedding_model()} ...")
            count = embed_missing(conn, args)
            print(f"Fertig: {count} Passagen neu eingebettet.")


if __name__ == "__main__":
    main()
