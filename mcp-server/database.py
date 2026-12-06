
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

PASSAGE_COLUMNS = """
    p.passage_id,
    p.citation_label,
    p.kind,
    p.article,
    p.heading,
    p.chapter,
    p.original_text AS text,
    d.title AS document_title,
    d.source_url
"""


def search_passages_by_vector(
    document_id: str,
    query_vector: str,
    model: str,
    kinds: list[str],
    limit: int
):
    """Nearest passages by cosine distance (same embedding model only)."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute("""
                SELECT p.passage_id,
                       1 - (p.embedding <=> %s::public.vector) AS similarity
                FROM radar.source_passages p
                WHERE p.document_id = %s
                  AND p.embedding_model = %s
                  AND p.embedding IS NOT NULL
                  AND p.kind = ANY(%s)
                ORDER BY p.embedding <=> %s::public.vector
                LIMIT %s
            """, (query_vector, document_id, model, kinds,
                  query_vector, limit))

            return cur.fetchall()


def search_passages_by_text(
    document_id: str,
    query: str,
    kinds: list[str],
    limit: int
):
    """German full-text search; any query word may match (OR)."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute("""
                WITH q AS (
                    SELECT to_tsquery('german', string_agg(
                               quote_literal(lexeme), ' | ')) AS query
                    FROM unnest(to_tsvector('german', %s))
                )
                SELECT p.passage_id,
                       ts_rank_cd(p.fts, q.query) AS rank
                FROM radar.source_passages p, q
                WHERE q.query IS NOT NULL
                  AND p.document_id = %s
                  AND p.kind = ANY(%s)
                  AND p.fts @@ q.query
                ORDER BY rank DESC
                LIMIT %s
            """, (query, document_id, kinds, limit))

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
                WHERE p.passage_id = ANY(%s)
            """, (passage_ids,))

            return cur.fetchall()


def fetch_passages_by_citation(
    document_id: str,
    article: str,
    label: str | None
):
    """All passages of an article/annex, or one specific paragraph."""

    with get_connection() as conn:
        conn.read_only = True

        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT {PASSAGE_COLUMNS}
                FROM radar.source_passages p
                JOIN radar.source_documents d USING (document_id)
                WHERE p.document_id = %s
                  AND p.article = %s
                  AND (%s::text IS NULL
                       OR p.citation_label = %s
                       OR p.citation_label LIKE %s || ' (Teil %%')
                ORDER BY p.passage_order
            """, (document_id, article, label, label, label))

            return cur.fetchall()
