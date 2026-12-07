# RAG: Passende AI-Act-Artikel zu einem Use-Case finden

> **Stand Dezember 2026: Supabase „Gen-AI“ (Andis Schema).** Import und Suche
> nutzen jetzt Andis Tabellen `radar.source_documents` (source_key `ai-act-de`,
> source_version = CELEX der Fassung) und `radar.source_passages`
> (`embedding vector(1024)`). `db/rag-schema.sql` dort **nicht** ausführen.
>
> - Text: konsolidierte Fassung `02024R1689-20260727` (AI Act in der Fassung
>   der VO (EU) 2026/1744, ohne Erwägungsgründe), geladen über die
>   Cellar-Schnittstelle des Amts für Veröffentlichungen (EUR-Lex selbst
>   blockiert Skripte). 764 Passagen.
> - Embeddings: `gemini-embedding-001`, native Gemini-API
>   (`batchEmbedContents`, `outputDimensionality=1024`, Task-Typ
>   RETRIEVAL_DOCUMENT bzw. RETRIEVAL_QUERY), auf Länge 1 normiert; falsche
>   Länge = Abbruch. Einstellungen siehe `mcp-server/.env.example`.
> - Import: `docker compose run --rm mcp-server python ingest_ai_act.py`
>   (wiederholbar, keine Duplikate; `--reembed` erzeugt alle Embeddings neu).
> - Art (article/annex), Artikel und Volltextindex werden bei der Suche aus
>   `citation_label` bzw. `original_text` berechnet, weil Andis Tabelle diese
>   Spalten nicht hat. Die Suche nimmt die zuletzt importierte Fassung
>   (oder `RAG_SOURCE_VERSION`).
>
> Die Abschnitte unten beschreiben noch das alte Schema und die Hochschul-API.

Das RAG-System sorgt dafür, dass das LLM die Einstufung nicht "aus dem Kopf"
macht, sondern mit dem echten Wortlaut der KI-Verordnung (VO (EU) 2024/1689)
arbeitet und jede Aussage mit einem Artikel belegt.

```
                 einmalig                                  bei jeder Prüfung
┌──────────────────────────────┐         ┌─────────────────────────────────────────────┐
│ ingest_ai_act.py             │         │ n8n-Workflow (siehe classification.md)        │
│  EUR-Lex (DE) laden          │         │  1. get_use_case            (MCP)            │
│  in Absätze zerlegen         │         │  2. search_legal_sources    (MCP)  ◄─ RAG    │
│  Embeddings (Hochschul-API)  │         │  3. LLM der Hochschule: Einstufung als JSON  │
│  -> radar.source_passages    │         │  4. Zitate prüfen, save_assessment (MCP)     │
└──────────────────────────────┘         └─────────────────────────────────────────────┘
```

## Bausteine

| Datei | Zweck |
| --- | --- |
| `db/rag-schema.sql` | Tabellen `radar.source_documents` und `radar.source_passages` (wiederholbar, passt zum alten Dump) |
| `mcp-server/ai_act_parser.py` | zerlegt den EUR-Lex-Text in Passagen: `Art. 50 Abs. 1`, `Art. 3 Nr. 1`, `Anhang III Nr. 4`, `ErwG 132` |
| `mcp-server/ingest_ai_act.py` | lädt den Text, speichert die Passagen, erzeugt die Embeddings |
| `mcp-server/rag.py` | Embedding-Aufruf (OpenAI-kompatibel), Zitat-Erkennung, Ranking |
| MCP-Tool `search_legal_sources` | sucht zu einem Text die passendsten Passagen (Vektor- + Volltextsuche) |
| MCP-Tool `get_legal_passage` | liefert den Wortlaut zu einem Zitat, z. B. `Art. 6 Abs. 2` |
| `n8n/workflows/compliance-radar-classification-v1.json` | Workflow: Use-Case -> LLM-Fakten -> Regel-Engine -> Wortlaut -> Prüflauf speichern (siehe [classification.md](classification.md)) |

**Embedding-Dimension:** Die Spalte `embedding` hat keine feste Dimension. Jedes
Embedding-Modell der Hochschul-API funktioniert ohne Schema-Änderung. In
`embedding_model` steht, welches Modell eine Zeile erzeugt hat; die Suche
vergleicht nur Vektoren desselben Modells. Wird `EMBED_MODEL` gewechselt,
einfach den Import nochmal starten.

**Ohne Embeddings:** Solange `EMBED_BASE_URL` leer ist, läuft die Suche als
deutsche Volltextsuche. Der Workflow funktioniert also schon, bevor das
Embedding-Modell feststeht (Ergebnis `"mode": "fulltext"` statt `"hybrid"`).

---

## Schritt 1: Tabellen anlegen (einmal pro Datenbank)

Supabase-Dashboard öffnen -> links **SQL Editor** -> **New query** -> Inhalt von
[`db/rag-schema.sql`](../db/rag-schema.sql) hineinkopieren -> **Run**.

Erwartet am Ende: eine Tabelle mit `passagen 0 | mit_embedding 0`.
Das Skript kann gefahrlos mehrfach laufen.

## Schritt 2: `.env` ergänzen

In `mcp-server/.env` (Vorlage: [`mcp-server/.env.example`](../mcp-server/.env.example))
die Werte der Hochschul-API eintragen:

```env
EMBED_BASE_URL=http://141.47.5.55:3000/api
EMBED_API_KEY=<eigener API-Key aus Open WebUI, beginnt mit sk->
EMBED_MODEL=<name des embedding-modells>
```

Die Hochschul-API ist das Open WebUI unter `http://141.47.5.55:3000` und nur im
Hochschulnetz oder per VPN erreichbar. **Der Rechner, auf dem MCP-Server und
n8n laufen (Andis Server), muss diese Adresse also auch erreichen.** Prüfen mit:

```sh
curl -H "Authorization: Bearer <key>" http://141.47.5.55:3000/api/models
```

Die Antwort listet alle Modelle, die euer Konto nutzen darf. Ein Embedding-Modell
erkennt man meist am Namen (`embed`, `bge`, `e5`, `nomic`, `gte`). Kurztest:

```sh
curl -H "Authorization: Bearer <key>" -H "Content-Type: application/json" \
  -d '{"model":"<modell>","input":["Test"]}' http://141.47.5.55:3000/api/embeddings
```

`EMBED_DIMENSIONS` nur setzen, wenn die API-Doku den Parameter `dimensions`
nennt. Bei E5-Modellen (Name enthält "e5") zusätzlich
`EMBED_QUERY_PREFIX=query: ` und `EMBED_PASSAGE_PREFIX=passage: ` setzen.

## Schritt 3: AI Act importieren

Auf dem Server (bzw. jedem Rechner mit Docker und dem Repo), im Hauptordner des Repos:

```sh
docker compose build mcp-server
docker compose run --rm mcp-server python ingest_ai_act.py
```

Erwartete Ausgabe (Zahlen der Amtsblatt-Fassung):

```
Zerlegt: {"passagen": ..., "artikel": 113, "anhaenge": 13, "erwaegungsgruende": 180}
... Passagen gespeichert (ai-act-de).
Erzeuge Embeddings mit <modell> ...
Fertig: ... Passagen neu eingebettet.
```

Weicht eine Zahl ab, gibt das Skript einen Hinweis aus. Dann bitte melden,
der Parser wurde mit einem nachgebauten Auszug getestet.

**Falls EUR-Lex den Download blockiert** (Meldung "Bot-Schutz"):
[die Seite](https://eur-lex.europa.eu/legal-content/DE/TXT/HTML/?uri=CELEX:32024R1689)
im Browser öffnen, **Strg+S** -> Dateityp **"Webseite, nur HTML"** ->
als `ai-act.html` in den Repo-Ordner speichern, dann:

```sh
docker compose run --rm -v ./ai-act.html:/app/ai-act.html mcp-server \
  python ingest_ai_act.py --html ai-act.html
```

Nur ausprobieren, ohne Datenbank: `... python ingest_ai_act.py --dry-run`.

Der Import ist wiederholbar. Unveränderte Passagen behalten `passage_id` und
Embedding, damit bestehende Prüfläufe (`radar.assessment_sources`) gültig bleiben.

## Schritt 4: MCP-Server neu starten

```sh
docker compose up -d --build
```

Test im MCP Inspector oder in n8n: Tool `search_legal_sources` mit
`{"query": "Chatbot im Kundenservice ohne Hinweis auf KI"}` -> unter den
Treffern sollte `Art. 50 Abs. 1` sein. `get_legal_passage` mit
`{"citation": "Anhang III Nr. 4"}` liefert den Wortlaut.

## Schritt 5: n8n-Workflow einrichten

1. n8n öffnen -> **Workflows** -> **Create Workflow** -> oben rechts **…** ->
   **Import from File** -> `n8n/workflows/compliance-radar-classification-v1.json`
   (Ablauf und Einrichtung: [classification.md](classification.md)).
2. Knoten **LLM der Hochschule** doppelklicken -> **Credential** ->
   **Create new credential** (Typ *OpenAI*):
   - **API Key**: eigener Key aus Open WebUI (`sk-…`)
   - **Base URL**: `http://141.47.5.55:3000/api`
   -> **Save**. Unter **Model** -> *By ID* den Modellnamen eintragen.
3. Knoten **Eingabe**: `use_case_id` (welcher Fall geprüft wird) und
   `model_name` (gleicher Modellname wie oben, wird mitgespeichert).
4. Die drei MCP-Knoten zeigen auf `http://mcp-server:8000/mcp`. Läuft n8n nicht
   im selben `docker compose`, die Adresse anpassen.
5. **Execute workflow**. Ergebnis: neuer Eintrag in `radar.assessment_runs`, die
   genutzten Quellen in `radar.assessment_sources`.

Der Knoten **Antwort prüfen** übernimmt nur `passage_id`s, die die Suche
wirklich geliefert hat. Erfundene Zitate des LLM landen in
`verworfene_passage_ids` und werden nicht gespeichert.

## Tests

```sh
cd mcp-server
python -m unittest discover -s tests          # Parser, Zitate, bestehende Tools
```

Integrationstest gegen eine Test-DB (nicht gegen die Team-DB!):

```sh
python ingest_ai_act.py --html tests/fixtures/ai_act_sample.html
RAG_TEST=1 MCP_STORAGE=postgres python -m unittest tests.test_legal_sources
```

## Fehlerbilder

| Meldung | Ursache |
| --- | --- |
| `relation "radar.source_passages" does not exist` | Schritt 1 fehlt |
| `column "kind" does not exist` / `"embedding_model"` | Schritt 1 auf dieser DB nicht ausgeführt (alte Tabelle aus dem Dump) |
| `cannot alter type of a column used by ...` beim Schema-Skript | Alter Vektor-Index mit anderem Namen: `\d radar.source_passages` ansehen, Index mit `drop index radar.<name>;` löschen, Skript nochmal |
| `Embedding-API antwortet 401` | `EMBED_API_KEY` falsch |
| `Embedding-API antwortet 404`/`405` | `EMBED_BASE_URL` muss auf `/api` enden (ohne `/embeddings`); evtl. ist das Open WebUI zu alt für `/api/embeddings` |
| `ConnectError` / Timeout bei der Embedding-API | Server nicht im Hochschulnetz/VPN |
| `Legal source search needs MCP_STORAGE=postgres` | `.env` fehlt oder `MCP_STORAGE=memory` |
| Suche liefert `"mode": "fulltext"` obwohl Embeddings gesetzt | Import lief mit anderem `EMBED_MODEL` -> Import nochmal starten |
| n8n: `Keine Rechtsquellen gefunden` | Schritt 3 fehlt |
| n8n: `LLM hat kein gültiges JSON geliefert` | Modell zu klein/kreativ; anderes Modell oder Temperatur 0 prüfen |
