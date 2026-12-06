
FROM python:3.15-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV MCP_STORAGE=memory

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY server.py database.py rag.py ai_act_parser.py ingest_ai_act.py \
     classification.py demo_use_cases.py seed_demo_use_cases.py ./

RUN useradd --create-home mcpuser

USER mcpuser

EXPOSE 8000

CMD ["python", "-c", "from server import mcp; mcp.run(transport='streamable-http', host='0.0.0.0', port=8000)"]
