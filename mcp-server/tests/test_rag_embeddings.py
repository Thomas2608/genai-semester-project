"""Tests für rag.embed (ohne Netz) und konsolidierte EUR-Lex-Fassungen."""

import math
import os
import unittest
from unittest import mock

import rag
from ai_act_parser import parse_html


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.text = str(body)

    def json(self):
        return self._body


GEMINI_ENV = {"EMBED_PROVIDER": "gemini", "EMBED_API_KEY": "test-key",
              "EMBED_MODEL": "gemini-embedding-001", "EMBED_DIMENSIONS": "1024"}


class TestGeminiEmbeddings(unittest.TestCase):

    def test_request_and_normalisation(self):
        calls = []

        def fake_post(url, json, headers, timeout):
            calls.append((url, json, headers))
            return FakeResponse(200, {"embeddings": [
                {"values": [3.0] + [0.0] * 1022 + [4.0]}
                for _ in json["requests"]]})

        with mock.patch.dict(os.environ, GEMINI_ENV, clear=True), \
                mock.patch("rag.httpx.post", fake_post):
            vectors = rag.embed(["a", "b"], kind="query")

        url, payload, headers = calls[0]
        self.assertTrue(url.endswith(
            "/models/gemini-embedding-001:batchEmbedContents"))
        self.assertEqual(headers, {"x-goog-api-key": "test-key"})
        self.assertEqual(payload["requests"][0]["outputDimensionality"], 1024)
        self.assertEqual(payload["requests"][0]["taskType"], "RETRIEVAL_QUERY")
        self.assertEqual(len(vectors), 2)
        self.assertEqual(len(vectors[0]), 1024)
        self.assertAlmostEqual(math.sqrt(sum(x * x for x in vectors[0])), 1.0)
        self.assertAlmostEqual(vectors[0][0], 0.6)

    def test_passages_use_document_task_and_batches_of_100(self):
        sizes = []

        def fake_post(url, json, headers, timeout):
            sizes.append(len(json["requests"]))
            self.assertEqual(json["requests"][0]["taskType"],
                             "RETRIEVAL_DOCUMENT")
            return FakeResponse(200, {"embeddings": [
                {"values": [1.0] * 1024} for _ in json["requests"]]})

        with mock.patch.dict(os.environ, GEMINI_ENV, clear=True), \
                mock.patch("rag.httpx.post", fake_post):
            vectors = rag.embed(["x"] * 250)
        self.assertEqual(sizes, [100, 100, 50])
        self.assertEqual(len(vectors), 250)

    def test_wrong_dimension_aborts(self):
        def fake_post(url, json, headers, timeout):
            return FakeResponse(200, {"embeddings": [{"values": [1.0] * 3072}]})

        with mock.patch.dict(os.environ, GEMINI_ENV, clear=True), \
                mock.patch("rag.httpx.post", fake_post):
            with self.assertRaisesRegex(RuntimeError, "3072 Dimensionen"):
                rag.embed(["a"])

    def test_retries_on_rate_limit(self):
        answers = [FakeResponse(429, {}),
                   FakeResponse(200, {"embeddings": [{"values": [1.0] * 1024}]})]

        with mock.patch.dict(os.environ, GEMINI_ENV, clear=True), \
                mock.patch("rag.httpx.post", lambda *a, **k: answers.pop(0)), \
                mock.patch("rag.time.sleep") as sleep:
            self.assertEqual(len(rag.embed(["a"])), 1)
        sleep.assert_called_once()

    def test_not_configured_without_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(rag.embeddings_configured())
            self.assertEqual(rag.embedding_dimensions(), 1024)
            self.assertEqual(rag.source_key(), "ai-act-de")


CONSOLIDATED = """<html><body>
<p class="title-article-norm">Artikel 6</p>
<p class="stitle-article-norm">Einstufungsvorschriften für Hochrisiko-KI-Systeme</p>
<table><tr><td>(1)</td><td>Ungeachtet dessen, ob ein KI-System ...</td></tr></table>
<p>►M1 (1a) Für die Zwecke dieser Verordnung gelten ... ◄</p>
<table><tr><td>(2)</td><td>Zusätzlich zu den in Absatz 1 genannten ...</td></tr></table>
</body></html>"""


class TestConsolidatedLayout(unittest.TestCase):

    def test_lone_paragraph_numbers_are_paragraphs(self):
        labels = [p.citation_label for p in parse_html(CONSOLIDATED)]
        self.assertEqual(labels, ["Art. 6 Abs. 1", "Art. 6 Abs. 1a",
                                  "Art. 6 Abs. 2"])


if __name__ == "__main__":
    unittest.main()
