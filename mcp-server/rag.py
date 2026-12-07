"""RAG: Embeddings und Hilfsfunktionen für die Suche im AI Act.

Die Passagen liegen in Andis Supabase-Schema (radar.source_documents /
radar.source_passages, embedding vector(1024)). Import und Suche müssen
dieselben Embeddings verwenden, sonst passen die Vektoren nicht zueinander.

Konfiguration über Umgebungsvariablen (mcp-server/.env):

  EMBED_PROVIDER   gemini (Standard, native Gemini-API) oder openai
                   (beliebige OpenAI-kompatible API, z. B. Open WebUI)
  EMBED_API_KEY    API-Schlüssel (Gemini: aus Google AI Studio)
  EMBED_MODEL      Standard: gemini-embedding-001
  EMBED_DIMENSIONS Standard: 1024 (muss zur Spalte vector(1024) passen)
  EMBED_BASE_URL   nur für EMBED_PROVIDER=openai (bei gemini ignoriert)
  EMBED_QUERY_PREFIX / EMBED_PASSAGE_PREFIX
                   nur für EMBED_PROVIDER=openai, z. B. für E5-Modelle
  RAG_SOURCE_KEY   Standard: ai-act-de (radar.source_documents.source_key)
  RAG_SOURCE_VERSION
                   optional; leer = zuletzt importierte Fassung

Alle Vektoren werden auf Länge 1 normiert (bei gemini-embedding-001 mit
weniger als 3072 Dimensionen liefert die API sie nicht normiert). Hat ein
Vektor nicht genau EMBED_DIMENSIONS Werte, bricht das Programm ab.
"""

from __future__ import annotations

import math
import os
import re
import time

import httpx


DEFAULT_SOURCE_KEY = "ai-act-de"
DEFAULT_DOCUMENT_ID = DEFAULT_SOURCE_KEY      # alter Name, wird noch gelesen
DEFAULT_MODEL = "gemini-embedding-001"
DEFAULT_DIMENSIONS = 1024
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_MAX_BATCH = 100
RRF_K = 60


def source_key() -> str:
    return (os.environ.get("RAG_SOURCE_KEY")
            or os.environ.get("RAG_DOCUMENT_ID")
            or DEFAULT_SOURCE_KEY)


def source_version() -> str | None:
    return os.environ.get("RAG_SOURCE_VERSION") or None


# EMBEDDINGS -------------------------------------------------------------------

def embedding_provider() -> str:
    return (os.environ.get("EMBED_PROVIDER") or "gemini").strip().lower()


def embedding_model() -> str:
    return os.environ.get("EMBED_MODEL") or DEFAULT_MODEL


def embedding_dimensions() -> int:
    return int(os.environ.get("EMBED_DIMENSIONS") or DEFAULT_DIMENSIONS)


def embeddings_configured() -> bool:
    if embedding_provider() == "gemini":
        return bool(os.environ.get("EMBED_API_KEY"))
    return bool(os.environ.get("EMBED_BASE_URL") and os.environ.get("EMBED_MODEL"))


def normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0:
        raise RuntimeError("Embedding-API lieferte einen Nullvektor")
    return [x / norm for x in vector]


def check_and_normalize(vectors: list[list[float]], expected_count: int) -> list[list[float]]:
    dims = embedding_dimensions()
    if len(vectors) != expected_count:
        raise RuntimeError(
            f"Embedding-API lieferte {len(vectors)} Vektoren, erwartet {expected_count}"
        )
    for v in vectors:
        if len(v) != dims:
            raise RuntimeError(
                f"Embedding hat {len(v)} Dimensionen, erwartet {dims}. "
                "Abbruch, damit keine unpassenden Vektoren gespeichert werden."
            )
    return [normalize(v) for v in vectors]


def _post(url: str, payload: dict, headers: dict) -> dict:
    """POST mit Wiederholung bei 429/5xx (Rate-Limit der kostenlosen Stufe)."""
    delay = 5.0
    for attempt in range(8):
        response = httpx.post(url, json=payload, headers=headers, timeout=120)
        if response.status_code == 429 or response.status_code >= 500:
            if attempt == 7:
                break
            print(f"  Embedding-API {response.status_code}, warte {delay:.0f} s ...")
            time.sleep(delay)
            delay = min(delay * 2, 90)
            continue
        break
    if response.status_code >= 400:
        raise RuntimeError(
            f"Embedding-API antwortet {response.status_code}: {response.text[:300]}"
        )
    return response.json()


def _embed_gemini(texts: list[str], kind: str) -> list[list[float]]:
    model = embedding_model()
    model_path = model if model.startswith("models/") else f"models/{model}"
    base = GEMINI_BASE_URL            # EMBED_BASE_URL gilt nur für "openai"
    task = "RETRIEVAL_QUERY" if kind == "query" else "RETRIEVAL_DOCUMENT"
    headers = {"x-goog-api-key": os.environ["EMBED_API_KEY"]}

    vectors: list[list[float]] = []
    for start in range(0, len(texts), GEMINI_MAX_BATCH):
        chunk = texts[start:start + GEMINI_MAX_BATCH]
        body = _post(f"{base}/{model_path}:batchEmbedContents", {
            "requests": [{
                "model": model_path,
                "content": {"parts": [{"text": t}]},
                "taskType": task,
                "outputDimensionality": embedding_dimensions(),
            } for t in chunk]
        }, headers)
        vectors.extend(e["values"] for e in body.get("embeddings", []))
    return vectors


def _embed_openai(texts: list[str], kind: str) -> list[list[float]]:
    prefix = os.environ.get(
        "EMBED_QUERY_PREFIX" if kind == "query" else "EMBED_PASSAGE_PREFIX", ""
    )
    payload: dict = {
        "model": embedding_model(),
        "input": [prefix + t for t in texts],
        "dimensions": embedding_dimensions(),
    }
    headers = {}
    if os.environ.get("EMBED_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['EMBED_API_KEY']}"
    url = os.environ["EMBED_BASE_URL"].rstrip("/") + "/embeddings"
    body = _post(url, payload, headers)
    if "data" in body:                       # OpenAI-Format
        data = sorted(body["data"], key=lambda item: item.get("index", 0))
        return [item["embedding"] for item in data]
    if "embeddings" in body:                 # Ollama-Format (/api/embed)
        return body["embeddings"]
    raise RuntimeError(f"Unbekanntes Antwortformat der Embedding-API: {str(body)[:300]}")


def embed(texts: list[str], kind: str = "passage") -> list[list[float]]:
    """Erzeugt normierte Embeddings mit genau EMBED_DIMENSIONS Werten.
    kind: "passage" beim Import, "query" bei der Suche."""

    if not embeddings_configured():
        raise RuntimeError(
            "Embeddings nicht konfiguriert: EMBED_API_KEY setzen "
            "(bei EMBED_PROVIDER=openai auch EMBED_BASE_URL und EMBED_MODEL)"
        )
    if embedding_provider() == "gemini":
        vectors = _embed_gemini(texts, kind)
    elif embedding_provider() == "openai":
        vectors = _embed_openai(texts, kind)
    else:
        raise RuntimeError(f"Unbekannter EMBED_PROVIDER: {embedding_provider()!r}")
    return check_and_normalize(vectors, len(texts))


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

    # "Anhang VIII Abschnitt B Nr. 1", "Anhang I Teil A", "Anhang III Nr. 4"
    m = re.match(rf"^(?:Anhang|Annex)\s*({_ROMAN})\b\s*"
                 r"(?:(?:Abschnitt|Teil|Section)\s*([A-Z]|\d+)\b\s*)?"
                 r"(?:(?:Nr\.?|Nummer)?\s*(\d+))?", c, re.I)
    if m:
        article = f"Anhang {m.group(1).upper()}"
        base = f"{article} Abschnitt {m.group(2).upper()}" if m.group(2) else article
        if m.group(3):
            return {"article": article, "label": f"{base} Nr. {m.group(3)}"}
        return {"article": article, "label": base if m.group(2) else None}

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
