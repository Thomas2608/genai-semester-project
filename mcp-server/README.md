# AI Compliance Radar - MCP Server

## Overview

Custom MCP server for managing AI use cases
within the AI Compliance Radar project.

## Installation

Tested with Python 3.15.2 and MCP SDK 2.3.0.

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

## Start Server

python server.py

Endpoint: http://127.0.0.1:8000/mcp
Transport: Streamable HTTP

## Implemented Tools

- list_use_cases (READ)
- get_use_case (READ)
- create_use_case (WRITE)
- save_assessment (WRITE)
- search_legal_sources (READ, RAG: hybrid vector + full-text search in the AI Act)
- get_legal_passage (READ, exact wording by citation, e.g. "Art. 50 Abs. 1")
- get_legal_passages (READ, wording for several citations at once)
- classify_use_case (READ, deterministic EU AI Act risk classification from structured facts; see [docs/classification.md](../docs/classification.md))

RAG setup (German): [docs/rag.md](../docs/rag.md)

## Testing

All three tools successfully tested using MCP Inspector.
Invalid use case IDs also tested.

## Current Limitations

- Synthetic test data
- In-memory storage
- Data is lost after server restart
- Database integration pending

## Next Steps

- Connect database
- Implement search_legal_sources
- Implement save_assessment
- Docker integration
- n8n integration

## Database (Supabase)

The PostgreSQL database is moving from the local Tailscale setup to Supabase.
Copy `.env.example` to `.env`, fill in the Supabase Session pooler values and set
`DB_SSLMODE=require`. Then run the container with `--env-file .env`.
Full migration guide (German): [docs/supabase-migration.md](../docs/supabase-migration.md)
