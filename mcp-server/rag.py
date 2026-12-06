"""RAG: Embeddings über die (OpenAI-kompatible) API der Hochschule und
Suche in radar.source_passages.

Konfiguration nur über Umgebungsvariablen (mcp-server/.env):

  EMBED_BASE_URL   Open WebUI der Hochschule: http://141.47.5.55:3000/api
                   (nur im Hochschulnetz/VPN; leer = nur Volltextsuche)
  EMBED_API_KEY    API-Key der Hochschule
  EMBED_MODEL      Name des Embedding-Modells
  EMBED_DIMENSIONS optional, nur setzen, wenn das Modell den Parameter
                   "dimensions" unterstützt (z. B. 1024)
  EMBED_QUERY_PREFIX / EMBED_PASSAGE_PREFIX
                   optional, z. B. "query: " / "passage: " für E5-Modelle
  RAG_DOCUMENT_ID  Standard: ai-act-de
"""

from __future__ import annotations

import os
import re

import httpx


DEFAULT_DOCUMENT_ID = "ai-act-de"
RRF_K = 60


# EMBEDDINGS -------------------------------------------------------------------

def embeddings_configured() -> bool:
    return bool(os.environ.get("EMBED_BASE_URL") and os.environ.get("EMBED_MODEL"))


def embedding_model() -> str:
    return os.environ.get("EMBED_MODEL", "")


def embed(texts: list[str], kind: str = "passage") -> list[list[float]]:
    """Erzeugt Embeddings über POST {EMBED_BASE_URL}/embeddings."""

    if not embeddings_configured():
        raise RuntimeError(
            "Embeddings nicht konfiguriert: EMBED_BASE_URL und EMBED_MODEL setzen"
        )

    prefix = os.environ.get(
        "EMBED_QUERY_PREFIX" if kind == "query" else "EMBED_PASSAGE_PREFIX", ""
    )
    payload: dict = {
        "model": os.environ["EMBED_MODEL"],
        "input": [prefix + t for t in texts],
    }
    if os.environ.get("EMBED_DIMENSIONS"):
        payload["dimensions"] = int(os.environ["EMBED_DIMENSIONS"])

    headers = {}
    if os.environ.get("EMBED_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['EMBED_API_KEY']}"

    url = os.environ["EMBED_BASE_URL"].rstrip("/") + "/embeddings"
    response = httpx.post(url, json=payload, headers=headers, timeout=120)
    if response.status_code >= 400:
        raise RuntimeError(
            f"Embedding-API antwortet {response.status_code}: {response.text[:300]}"
        )

    body = response.json()
    if "data" in body:                       # OpenAI-Format
        data = sorted(body["data"], key=lambda item: item.get("index", 0))
        return [item["embedding"] for item in data]
    if "embeddings" in body:                 # Ollama-Format (/api/embed)
        return body["embeddings"]
    raise RuntimeError(f"Unbekanntes Antwortformat der Embedding-API: {str(body)[:300]}")


def to_pgvector(vector: list[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


# ZITATE -----------------------------------------------------------------------

_ROMAN = r"[IVXLC]+"


def normalize_citation(citation: str) -> dict:
    """'Artikel 50 Absatz 1' / 'Art. 50(1)' / 'Anhang III Nr. 4' / 'ErwG 132'
    -> {'article': 'Art. 50', 'label': 'Art. 50 Abs. 1'}"""

    c = " ".join(citation.replace("\xa0", " ").split())

    m = re.match(r"^(?:Art\.?|Artikel)\s*(\d+[a-z]?)\s*"
                 r"(?:(?:Abs\.?|Absatz)\s*(\d+[a-z]?)|\((\d+[a-z]?)\)"
                 r"|(?:Nr\.?|Nummer)\s*(\d+[a-z]?))?", c, re.I)
    if m:
        article = f"Art. {m.group(1)}"
        if m.group(2) or m.group(3):
            return {"article": article,
                    "label": f"{article} Abs. {m.group(2) or m.group(3)}"}
        if m.group(4):
            return {"article": article, "label": f"{article} Nr. {m.group(4)}"}
        return {"article": article, "label": None}

    m = re.match(rf"^(?:Anhang|Annex)\s*({_ROMAN})\s*(?:(?:Nr\.?|Nummer)?\s*(\d+))?",
                 c, re.I)
    if m:
        article = f"Anhang {m.group(1).upper()}"
        label = f"{article} Nr. {m.group(2)}" if m.group(2) else None
        return {"article": article, "label": label}

    m = re.match(r"^(?:ErwG|Erwägungsgrund|EG)\s*(\d+)", c, re.I)
    if m:
        return {"article": f"ErwG {m.group(1)}", "label": None}

    raise ValueError(
        "Zitat nicht erkannt. Beispiele: 'Art. 50', 'Art. 50 Abs. 1', "
        "'Anhang III Nr. 4', 'ErwG 132'"
    )


# RANKING ----------------------------------------------------------------------

def reciprocal_rank_fusion(*rankings: list[int], k: int = RRF_K) -> dict[int, float]:
    """Kombiniert mehrere Trefferlisten (Listen von passage_ids)."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, passage_id in enumerate(ranking, start=1):
            scores[passage_id] = scores.get(passage_id, 0.0) + 1.0 / (k + rank)
    return scores
