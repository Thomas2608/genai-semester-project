"""Maschinenbau-Demo-Use-Cases in radar.use_cases anlegen.

  python seed_demo_use_cases.py          # direkt in die DB (Werte aus .env)
  python seed_demo_use_cases.py --sql    # SQL ausgeben (für den Supabase SQL Editor)

Wiederholbar: vorhandene Demo-Fälle werden aktualisiert.
"""

import argparse
import json

from demo_use_cases import DEMO_USE_CASES

UPSERT = """
    INSERT INTO radar.use_cases
        (case_id, title, department, description, intake_answers)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (case_id) DO UPDATE
       SET title = EXCLUDED.title,
           department = EXCLUDED.department,
           description = EXCLUDED.description,
           intake_answers = EXCLUDED.intake_answers
"""


def _row(demo: dict) -> tuple:
    return (demo["id"], demo["name"], demo["department"],
            demo["description"], demo["intake_answers"])


def _literal(value) -> str:
    if isinstance(value, dict):
        value = json.dumps(value, ensure_ascii=False, indent=2)
        return "'" + value.replace("'", "''") + "'::jsonb"
    return "'" + str(value).replace("'", "''") + "'"


def render_sql() -> str:
    lines = [
        "-- Maschinenbau-Demo-Use-Cases (fiktiv).",
        "-- ERZEUGT mit: python mcp-server/seed_demo_use_cases.py --sql",
        "-- Nicht von Hand ändern, sondern mcp-server/demo_use_cases.py.",
        "-- Im Supabase SQL Editor ausführen. Wiederholbar.",
        "",
    ]
    statement = " ".join(UPSERT.split())
    for demo in DEMO_USE_CASES:
        values = ",\n  ".join(_literal(v) for v in _row(demo))
        lines.append(statement.replace(
            "VALUES (%s, %s, %s, %s, %s)", f"VALUES (\n  {values}\n)")
            .replace(" ON CONFLICT", "\nON CONFLICT") + ";")
        lines.append("")
    lines.append("select case_id, title from radar.use_cases "
                 "where case_id like 'demo-mb-%' order by case_id;")
    return "\n".join(lines) + "\n"


def seed_database():
    from psycopg.types.json import Jsonb
    from database import get_connection

    with get_connection() as conn:
        with conn.cursor() as cur:
            for demo in DEMO_USE_CASES:
                row = list(_row(demo))
                row[-1] = Jsonb(row[-1])
                cur.execute(UPSERT, row)
    print(f"{len(DEMO_USE_CASES)} Demo-Use-Cases gespeichert: "
          + ", ".join(d["id"] for d in DEMO_USE_CASES))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql", action="store_true",
                        help="nur SQL ausgeben")
    args = parser.parse_args()
    if args.sql:
        print(render_sql(), end="")
    else:
        seed_database()
