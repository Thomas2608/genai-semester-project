
from mcp.server import MCPServer
from uuid import uuid4

mcp = MCPServer("AI Compliance Radar")

# Synthetic test data
use_cases = {
    "UC-02": {
        "id": "UC-02",
        "name": "Customer Service Chatbot",
        "company": "TechNova GmbH",
        "department": "Customer Service",
        "description": "AI answers customer inquiries."
    }
}


@mcp.tool()
def list_use_cases() -> list[dict]:
    """List all registered AI use cases."""
    return list(use_cases.values())


@mcp.tool()
def get_use_case(use_case_id: str) -> dict:
    """Retrieve a specific AI use case by its ID."""
    if use_case_id not in use_cases:
        raise ValueError("Use case not found")

    return use_cases[use_case_id]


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

    new_case = {
        "id": use_case_id,
        "name": name,
        "company": company,
        "department": department,
        "description": description
    }

    use_cases[use_case_id] = new_case

    return new_case


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8000
    )
