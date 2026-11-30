
import os
from uuid import uuid4
from datetime import datetime, timezone

from mcp.server import MCPServer
from database import (
    fetch_use_cases,
    fetch_use_case,
    insert_use_case,
    insert_assessment
)


# STORAGE CONFIGURATION

STORAGE_MODE = os.environ.get("MCP_STORAGE", "memory")

if STORAGE_MODE not in ("memory", "postgres"):
    raise ValueError("Invalid MCP_STORAGE mode")


mcp = MCPServer("AI Compliance Radar")


# TEMPORARY LOCAL STORAGE

use_cases = {
    "UC-02": {
        "id": "UC-02",
        "name": "Customer Service Chatbot",
        "company": "TechNova GmbH",
        "department": "Customer Service",
        "description": "AI answers customer inquiries."
    }
}

assessments = {}


# TOOL 1 - READ ALL USE CASES

@mcp.tool()
def list_use_cases() -> list[dict]:
    """List all registered AI use cases."""

    if STORAGE_MODE == "postgres":
        return fetch_use_cases()

    return list(use_cases.values())


# TOOL 2 - READ SINGLE USE CASE

@mcp.tool()
def get_use_case(use_case_id: str) -> dict:
    """Retrieve a specific AI use case by its ID."""

    if STORAGE_MODE == "postgres":
        case = fetch_use_case(use_case_id)

        if case is None:
            raise ValueError("Use case not found")

        return case

    if use_case_id not in use_cases:
        raise ValueError("Use case not found")

    return use_cases[use_case_id]


# TOOL 3 - CREATE USE CASE

@mcp.tool()
def create_use_case(
    name: str,
    company: str,
    department: str,
    description: str
) -> dict:
    """Register a new AI use case."""

    if not all(value.strip() for value in
               (name, company, department, description)):
        raise ValueError("All fields are required")

    use_case_id = f"UC-{uuid4().hex[:12]}"

    if STORAGE_MODE == "postgres":
        return insert_use_case(
            use_case_id,
            name,
            company,
            department,
            description
        )

    new_case = {
        "id": use_case_id,
        "name": name,
        "company": company,
        "department": department,
        "description": description
    }

    use_cases[use_case_id] = new_case

    return new_case


# TOOL 4 - SAVE COMPLIANCE ASSESSMENT

@mcp.tool()
def save_assessment(
    use_case_id: str,
    risk_level: str,
    findings: list[str],
    legal_references: list[str],
    model_name: str | None = None,
    input_snapshot: dict | None = None,
    passage_ids: list[int] | None = None
) -> dict:
    """Save a preliminary compliance assessment.

    PostgreSQL mode requires the actual model name,
    the evaluated use case snapshot and the IDs of
    the legal source passages used in the assessment.
    Pass an empty passage_ids list only if no source
    passages were used.
    """

    if not risk_level.strip():
        raise ValueError("Risk level is required")

    report = {
        "risk_level": risk_level,
        "findings": findings,
        "legal_references": legal_references,
        "status": "pending_human_review"
    }

    if STORAGE_MODE == "postgres":

        if not model_name or not model_name.strip():
            raise ValueError("Model name is required")

        if not input_snapshot:
            raise ValueError("Input snapshot is required")

        if input_snapshot.get("id") != use_case_id:
            raise ValueError("Input snapshot does not match use case")

        if passage_ids is None:
            raise ValueError("Passage IDs must be provided")

        if any(passage_id <= 0 for passage_id in passage_ids):
            raise ValueError("Invalid passage ID")

        return insert_assessment(
            use_case_id=use_case_id,
            input_snapshot=input_snapshot,
            model_name=model_name,
            report=report,
            passage_ids=passage_ids
        )

    if use_case_id not in use_cases:
        raise ValueError("Use case not found")

    assessment_id = f"AS-{uuid4().hex[:12]}"

    assessment = {
        "assessment_id": assessment_id,
        "use_case_id": use_case_id,
        **report,
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    assessments[assessment_id] = assessment

    return assessment


# SERVER START

if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8000
    )
