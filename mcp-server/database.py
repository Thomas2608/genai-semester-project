
import os
import psycopg

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


# DATABASE CONNECTION

def get_connection():
    """Establish a connection to the PostgreSQL database."""

    return psycopg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        # Supabase requires TLS: set DB_SSLMODE=require there.
        # "prefer" keeps the old local/Tailscale setup working.
        sslmode=os.environ.get("DB_SSLMODE", "prefer"),
        connect_timeout=15,
        # No server-side prepared statements, so the connection
        # also works through Supabase's transaction pooler.
        prepare_threshold=None,
        row_factory=dict_row
    )


# TOOL 1 - READ ALL USE CASES

def fetch_use_cases():
    """Retrieve all AI use cases from PostgreSQL."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute("""
                SELECT case_id AS id,
                       title AS name,
                       department,
                       description,
                       intake_answers->>'company' AS company,
                       intake_answers
                FROM radar.use_cases
                ORDER BY case_id
            """)

            return cur.fetchall()


# TOOL 2 - READ SINGLE USE CASE

def fetch_use_case(use_case_id: str):
    """Retrieve a specific AI use case from PostgreSQL."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute("""
                SELECT case_id AS id,
                       title AS name,
                       department,
                       description,
                       intake_answers->>'company' AS company,
                       intake_answers
                FROM radar.use_cases
                WHERE case_id = %s
            """, (use_case_id,))

            return cur.fetchone()


# TOOL 3 - INSERT USE CASE

def insert_use_case(
    use_case_id: str,
    name: str,
    company: str,
    department: str,
    description: str,
    intake_answers: dict | None = None
):
    """Insert a new AI use case into PostgreSQL."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO radar.use_cases
                    (case_id, title, department,
                     description, intake_answers)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING case_id AS id,
                          title AS name,
                          department,
                          description,
                          intake_answers->>'company' AS company,
                          intake_answers
            """, (
                use_case_id,
                name,
                department,
                description,
                Jsonb({**(intake_answers or {}), "company": company})
            ))

            return cur.fetchone()


# TOOL 4 - INSERT ASSESSMENT

def insert_assessment(
    use_case_id: str,
    input_snapshot: dict,
    model_name: str,
    report: dict,
    passage_ids: list[int]
):
    """Save an assessment and its legal sources."""

    with get_connection() as conn:
        with conn.cursor() as cur:

            # Save assessment

            cur.execute("""
                INSERT INTO radar.assessment_runs
                    (case_id, input_snapshot,
                     model_name, report)
                VALUES (%s, %s, %s, %s)
                RETURNING run_id,
                          case_id,
                          model_name,
                          report,
                          created_at
            """, (
                use_case_id,
                Jsonb(input_snapshot),
                model_name,
                Jsonb(report)
            ))

            assessment = cur.fetchone()

            # Link legal source passages

            for passage_id in dict.fromkeys(passage_ids):
                cur.execute("""
                    INSERT INTO radar.assessment_sources
                        (run_id, passage_id)
                    VALUES (%s, %s)
                """, (
                    assessment["run_id"],
                    passage_id
                ))

            assessment["passage_ids"] = list(
                dict.fromkeys(passage_ids)
            )

            assessment["created_at"] = (
                assessment["created_at"].isoformat()
            )

            return assessment


# RAG - LEGAL SOURCE SEARCH
#
# Andis Schema (Supabase, Schema radar):
#   source_documents(document_id, source_key, source_version, title,
#                    source_url, language_code, retrieved_at)
#   source_passages(passage_id, document_id, citation_label, passage_order,
#                   original_text, embedding vector(1024))
# Art (article/annex/recital) und Artikel/Anhang werden aus citation_label
# abgeleitet ("Art. 50 Abs. 1", "Anhang III Nr. 4", "ErwG 12"), die
# Volltextsuche berechnet to_tsvector bei jeder Abfrage (wenige hundert Zeilen).

# Dokument-ID der gewünschten Fassung: neueste Fassung zum source_key,
# oder genau die Fassung RAG_SOURCE_VERSION.
DOCUMENT_ID_SQL = """
    (SELECT d0.document_id
     FROM radar.source_documents d0
     WHERE d0.source_key = %(source_key)s
       AND (%(source_version)s::text IS NULL
            OR d0.source_version = %(source_version)s)
     ORDER BY d0.retrieved_at DESC, d0.document_id DESC
     LIMIT 1)
"""

KIND_SQL = """
    CASE
        WHEN p.citation_label LIKE 'Anhang %%' THEN 'annex'
        WHEN p.citation_label LIKE 'ErwG %%' THEN 'recital'
        ELSE 'article'
    END
"""

ARTICLE_SQL = r"""
    substring(p.citation_label
              from '^(Art\. [0-9]+[a-z]?|Anhang [IVXLC]+|ErwG [0-9]+)')
"""

PASSAGE_COLUMNS = f"""
    p.passage_id,
    p.citation_label,
    {KIND_SQL} AS kind,
    {ARTICLE_SQL} AS article,
    p.original_text AS text,
    d.title AS document_title,
    d.source_version,
    d.source_url
"""


def _source(source_key: str, source_version: str | None = None) -> dict:
    return {"source_key": source_key, "source_version": source_version}


def search_passages_by_vector(
    source_key: str,
    query_vector: str,
    kinds: list[str],
    limit: int,
    source_version: str | None = None
):
    """Nearest passages by cosine distance."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT p.passage_id,
                       1 - (p.embedding <=> %(vec)s::public.vector) AS similarity
                FROM radar.source_passages p
                WHERE p.document_id = {DOCUMENT_ID_SQL}
                  AND p.embedding IS NOT NULL
                  AND {KIND_SQL} = ANY(%(kinds)s)
                ORDER BY p.embedding <=> %(vec)s::public.vector
                LIMIT %(limit)s
            """, {**_source(source_key, source_version), "vec": query_vector,
                  "kinds": kinds, "limit": limit})

            return cur.fetchall()


def search_passages_by_text(
    source_key: str,
    query: str,
    kinds: list[str],
    limit: int,
    source_version: str | None = None
):
    """German full-text search; any query word may match (OR)."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute(f"""
                WITH q AS (
                    SELECT to_tsquery('german', string_agg(
                               quote_literal(lexeme), ' | ')) AS query
                    FROM unnest(to_tsvector('german', %(query)s))
                ),
                p AS (
                    SELECT p.passage_id, p.citation_label,
                           to_tsvector('german', p.citation_label || ' '
                                       || p.original_text) AS fts
                    FROM radar.source_passages p
                    WHERE p.document_id = {DOCUMENT_ID_SQL}
                )
                SELECT p.passage_id,
                       ts_rank_cd(p.fts, q.query) AS rank
                FROM p, q
                WHERE q.query IS NOT NULL
                  AND {KIND_SQL} = ANY(%(kinds)s)
                  AND p.fts @@ q.query
                ORDER BY rank DESC
                LIMIT %(limit)s
            """, {**_source(source_key, source_version), "query": query,
                  "kinds": kinds, "limit": limit})

            return cur.fetchall()


def fetch_passages_by_id(passage_ids: list[int]):
    """Load full passages for the given IDs."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT {PASSAGE_COLUMNS}
                FROM radar.source_passages p
                JOIN radar.source_documents d USING (document_id)
                WHERE p.passage_id = ANY(%(ids)s)
            """, {"ids": passage_ids})

            return cur.fetchall()


def fetch_passages_by_citation(
    source_key: str,
    article: str,
    label: str | None,
    source_version: str | None = None
):
    """All passages of an article/annex, or one specific paragraph."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT {PASSAGE_COLUMNS}
                FROM radar.source_passages p
                JOIN radar.source_documents d USING (document_id)
                WHERE p.document_id = {DOCUMENT_ID_SQL}
                  AND (p.citation_label = %(article)s
                       OR p.citation_label LIKE %(article)s || ' %%')
                  AND (%(label)s::text IS NULL
                       OR p.citation_label = %(label)s
                       OR p.citation_label LIKE %(label)s || ' (Teil %%'
                       -- "Anhang VIII Abschnitt B" -> alle Nummern des Abschnitts
                       OR p.citation_label LIKE %(label)s || ' Nr. %%'
                       -- "Anhang VIII Nr. 1" ohne Abschnitt -> Nr. 1 aller Abschnitte
                       OR regexp_replace(p.citation_label,
                                         ' Abschnitt [A-Z0-9]+', '') = %(label)s
                       OR regexp_replace(p.citation_label,
                                         ' Abschnitt [A-Z0-9]+', '')
                          LIKE %(label)s || ' (Teil %%')
                ORDER BY p.passage_order
            """, {**_source(source_key, source_version),
                  "article": article, "label": label})

            return cur.fetchall()
