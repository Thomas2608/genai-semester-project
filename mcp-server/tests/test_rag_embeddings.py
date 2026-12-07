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


ANNEX_WITH_SECTIONS = """<html><body>
<p>ANHANG VIII</p>
<p>Bei der Registrierung bereitzustellende Informationen</p>
<p>Abschnitt A — Von Anbietern gemäß Artikel 49 Absatz 1</p>
<p>Folgende Informationen werden bereitgestellt:</p>
<table><tr><td>1.</td><td>der Name des Anbieters;</td></tr></table>
<table><tr><td>2.</td><td>der Handelsname;</td></tr></table>
<p>Abschnitt B — Von Anbietern gemäß Artikel 49 Absatz 2</p>
<table><tr><td>1.</td><td>der Name des Anbieters (B);</td></tr></table>
<p>—————</p>
<table><tr><td>8.</td><td>der Status des KI-Systems;</td></tr></table>
<p>ANHANG XI</p>
<p>Technische Dokumentation</p>
<p>Abschnitt 1</p>
<p>Von allen Anbietern bereitzustellende Informationen</p>
<table><tr><td>1.</td><td>Eine allgemeine Beschreibung;</td></tr></table>
<p>Abschnitt 2</p>
<table><tr><td>1.</td><td>Eine Beschreibung der Prüfstrategien;</td></tr></table>
</body></html>"""


class TestAnnexSections(unittest.TestCase):

    def test_section_in_label_and_no_duplicates(self):
        passages = parse_html(ANNEX_WITH_SECTIONS)
        labels = [p.citation_label for p in passages]
        self.assertEqual(labels, [
            "Anhang VIII Abschnitt A Nr. 1", "Anhang VIII Abschnitt A Nr. 2",
            "Anhang VIII Abschnitt B Nr. 1", "Anhang VIII Abschnitt B Nr. 8",
            "Anhang XI Abschnitt 1 Nr. 1", "Anhang XI Abschnitt 2 Nr. 1",
        ])
        by_label = {p.citation_label: p.text for p in passages}
        # Abschnittsüberschrift steht vor der Nummer, nicht am Ende der vorigen
        self.assertTrue(by_label["Anhang VIII Abschnitt B Nr. 1"]
                        .startswith("Abschnitt B — Von Anbietern"))
        self.assertNotIn("Abschnitt B", by_label["Anhang VIII Abschnitt A Nr. 2"])
        self.assertNotIn("—————", by_label["Anhang VIII Abschnitt B Nr. 1"])

    def test_citations_with_sections(self):
        cases = {
            "Anhang VIII Abschnitt B Nr. 1": "Anhang VIII Abschnitt B Nr. 1",
            "Anhang I Teil a": "Anhang I Abschnitt A",
            "Anhang I Abschnitt B": "Anhang I Abschnitt B",
            "Anhang XI Abschnitt 2 Nummer 3": "Anhang XI Abschnitt 2 Nr. 3",
            "Anhang VIII Nr. 1": "Anhang VIII Nr. 1",
        }
        for raw, label in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(rag.normalize_citation(raw)["label"], label)


if __name__ == "__main__":
    unittest.main()
