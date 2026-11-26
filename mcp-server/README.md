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
