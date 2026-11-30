
import os
import psycopg
from psycopg.rows import dict_row


def get_connection():
    """Establish a connection to the PostgreSQL database."""

    return psycopg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=15,
        row_factory=dict_row
    )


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




def insert_use_case(
    use_case_id: str,
    name: str,
    company: str,
    department: str,
    description: str
):
    """Insert a new AI use case into PostgreSQL."""

    from psycopg.types.json import Jsonb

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
                          intake_answers->>'company' AS company
            """, (
                use_case_id,
                name,
                department,
                description,
                Jsonb({"company": company})
            ))

            return cur.fetchone()
