"""Integrationstest für search_legal_sources / get_legal_passage.

Läuft nur mit Test-Datenbank, z. B.:
  RAG_TEST=1 MCP_STORAGE=postgres DB_HOST=... python -m unittest tests.test_legal_sources
Vorher (Testdatenbank mit Andis radar-Schema):
  python ingest_ai_act.py --html tests/fixtures/ai_act_sample.html --celex 32024R1689 --skip-embeddings
"""

import json
import os
import unittest

from mcp import Client


@unittest.skipUnless(os.environ.get("RAG_TEST"), "RAG_TEST nicht gesetzt")
class TestLegalSources(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        from server import mcp
        self.mcp = mcp

    async def call(self, tool, args):
        async with Client(self.mcp) as client:
            result = await client.call_tool(tool, args)
            self.assertFalse(result.is_error, result.content)
            if result.structured_content is not None:
                return result.structured_content
            return json.loads(result.content[0].text)

    async def test_search_finds_transparency_article(self):
        data = await self.call("search_legal_sources", {
            "query": "Chatbot spricht mit Kunden, kein Hinweis auf KI-System",
            "limit": 3
        })
        labels = [r["citation_label"] for r in data["results"]]
        self.assertIn("Art. 50 Abs. 1", labels)
        self.assertTrue(all(r["passage_id"] > 0 for r in data["results"]))

    async def test_search_excludes_recitals_by_default(self):
        data = await self.call("search_legal_sources", {
            "query": "Binnenmarkt", "limit": 10
        })
        self.assertTrue(all(r["kind"] != "recital" for r in data["results"]))

    async def test_get_passage(self):
        data = await self.call("get_legal_passage",
                               {"citation": "Artikel 50 Absatz 2"})
        self.assertEqual(len(data["passages"]), 1)
        self.assertIn("maschinenlesbaren", data["passages"][0]["text"])

        data = await self.call("get_legal_passage", {"citation": "Art. 50"})
        self.assertEqual(len(data["passages"]), 2)


if __name__ == "__main__":
    unittest.main()
