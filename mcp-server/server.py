
import os
from uuid import uuid4
from datetime import datetime, timezone

from mcp.server import MCPServer
from database import (
    fetch_use_cases,
    fetch_use_case,
    insert_use_case,
    insert_assessment,
    search_passages_by_vector,
    search_passages_by_text,
    fetch_passages_by_id,
    fetch_passages_by_citation
)
import rag
from classification import (
    UseCaseFacts,
    classify,
    normalize_risk_level
)
from demo_use_cases import DEMO_USE_CASES, as_use_case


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
    },
    **{demo["id"]: as_use_case(demo) for demo in DEMO_USE_CASES}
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
    description: str,
    intake_answers: dict | None = None
) -> dict:
    """Register a new AI use case.

    intake_answers: optional answers from an intake form
    (e.g. role, safety function), stored with the use case.
    """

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
            description,
            intake_answers
        )

    new_case = {
        "id": use_case_id,
        "name": name,
        "company": company,
        "department": department,
        "description": description,
        "intake_answers": {**(intake_answers or {}), "company": company}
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
    passage_ids: list[int] | None = None,
    classification: dict | None = None
) -> dict:
    """Save a preliminary compliance assessment.

    risk_level must be one of: verboten, hoch, begrenzt, minimal
    (English aliases like "high" or "limited" are normalized).
    Pass the result of classify_use_case as classification; its
    risk_level must then match.

    PostgreSQL mode requires the actual model name,
    the evaluated use case snapshot and the IDs of
    the legal source passages used in the assessment.
    Pass an empty passage_ids list only if no source
    passages were used.
    """

    risk_level = normalize_risk_level(risk_level)

    report = {
        "risk_level": risk_level,
        "findings": findings,
        "legal_references": legal_references,
        "status": "pending_human_review"
    }

    if classification is not None:
        engine_level = classification.get("risk_level")
        if engine_level is None or                 normalize_risk_level(engine_level) != risk_level:
            raise ValueError(
                "risk_level does not match the classification "
                f"({engine_level!r})"
            )
        report["classification"] = classification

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


# TOOL 5 - CLASSIFY USE CASE (DETERMINISTIC RULES)

@mcp.tool()
def classify_use_case(
    facts: UseCaseFacts,
    use_case_id: str | None = None
) -> dict:
    """Classify an AI use case under the EU AI Act with fixed rules
    (Art. 5 prohibited practices, Art. 6(1) + Annex I product safety
    components incl. machinery, Art. 6(2)/(3) + Annex III, Art. 50
    transparency). Legal status: AI Act as amended by Regulation (EU)
    2026/1744.

    Input: structured facts extracted from the use case (null = unknown).
    Output: risk_level (verboten | hoch | begrenzt | minimal), reasons and
    an obligations checklist with article citations, open_questions for
    unknown facts. reason_citations can be passed to get_legal_passage
    to load the exact wording. Same facts always give the same result.
    """

    result = classify(facts)
    if use_case_id:
        result = {"use_case_id": use_case_id, **result}
    return result


# TOOL 6 - SEARCH LEGAL SOURCES (RAG)

PASSAGE_KINDS = ("article", "annex", "recital")


def _require_postgres():
    if STORAGE_MODE != "postgres":
        raise ValueError(
            "Legal source search needs MCP_STORAGE=postgres "
            "and imported passages (see docs/rag.md)"
        )


@mcp.tool()
def search_legal_sources(
    query: str,
    limit: int = 8,
    include_recitals: bool = False
) -> dict:
    """Search the EU AI Act (Regulation (EU) 2024/1689 as amended by
    Regulation (EU) 2026/1744, consolidated German text)
    for the passages most relevant to a question or use case description.

    Returns passages with passage_id, citation_label (e.g. "Art. 50 Abs. 1"),
    source_version and full text. Cite passages by citation_label and pass the
    passage_id values to save_assessment. Articles and annexes are searched;
    set include_recitals=true to also search the recitals (Erwägungsgründe).
    """

    _require_postgres()

    if not query.strip():
        raise ValueError("Query is required")

    limit = max(1, min(limit, 20))
    kinds = list(PASSAGE_KINDS if include_recitals else PASSAGE_KINDS[:2])
    source_key, version = rag.source_key(), rag.source_version()
    candidates = limit * 3

    text_hits = search_passages_by_text(
        source_key, query, kinds, candidates, version
    )
    rankings = [[hit["passage_id"] for hit in text_hits]]
    similarity = {}
    mode = "fulltext"

    if rag.embeddings_configured():
        vector = rag.to_pgvector(rag.embed([query], kind="query")[0])
        vector_hits = search_passages_by_vector(
            source_key, vector, kinds, candidates, version
        )
        if vector_hits:
            mode = "hybrid"
            rankings.insert(0, [hit["passage_id"] for hit in vector_hits])
            similarity = {
                hit["passage_id"]: round(float(hit["similarity"]), 4)
                for hit in vector_hits
            }

    scores = rag.reciprocal_rank_fusion(*rankings)
    top_ids = sorted(scores, key=scores.get, reverse=True)[:limit]
    passages = {p["passage_id"]: p for p in fetch_passages_by_id(top_ids)}

    results = []
    for passage_id in top_ids:
        passage = dict(passages[passage_id])
        passage["score"] = round(scores[passage_id], 5)
        passage["similarity"] = similarity.get(passage_id)
        results.append(passage)

    return {"query": query, "mode": mode, "results": results}


# TOOL 7 - GET LEGAL PASSAGE BY CITATION

@mcp.tool()
def get_legal_passage(citation: str) -> dict:
    """Return the exact wording of an EU AI Act provision by citation,
    e.g. "Art. 50", "Art. 50 Abs. 1", "Artikel 6 Absatz 2",
    "Anhang III Nr. 4" or "ErwG 132". Without a paragraph number
    all passages of the article or annex are returned in order.
    """

    _require_postgres()

    parsed = rag.normalize_citation(citation)
    source_key, version = rag.source_key(), rag.source_version()
    passages = fetch_passages_by_citation(
        source_key, parsed["article"], parsed["label"], version
    )

    if not passages:
        raise ValueError(f"No passage found for {citation!r}")

    return {"citation": parsed["label"] or parsed["article"],
            "passages": passages}


# TOOL 8 - GET SEVERAL LEGAL PASSAGES (FOR classify_use_case)

@mcp.tool()
def get_legal_passages(
    citations: list[str],
    max_passages_per_citation: int = 3
) -> dict:
    """Return the exact wording for several citations at once, e.g. the
    reason_citations of classify_use_case. Citations that are not found
    (or not part of the AI Act text) are listed under "missing" instead
    of raising an error.
    """

    _require_postgres()

    max_passages_per_citation = max(1, min(max_passages_per_citation, 10))
    source_key, version = rag.source_key(), rag.source_version()
    found, missing = [], []

    for citation in dict.fromkeys(citations):
        try:
            parsed = rag.normalize_citation(citation)
        except ValueError:
            missing.append(citation)
            continue

        passages = fetch_passages_by_citation(
            source_key, parsed["article"], parsed["label"], version
        )

        if not passages:
            missing.append(citation)
            continue

        found.append({
            "citation": citation,
            "passages": passages[:max_passages_per_citation]
        })

    return {"results": found, "missing": missing}


# SERVER START

if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8000
    )
