import unittest
from pathlib import Path

from ai_act_parser import parse_html, summary, _chunk
from rag import normalize_citation, reciprocal_rank_fusion


FIXTURE = Path(__file__).parent / "fixtures" / "ai_act_sample.html"


class TestAiActParser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.passages = parse_html(FIXTURE.read_text(encoding="utf-8"))
        cls.by_label = {p.citation_label: p for p in cls.passages}

    def test_counts(self):
        self.assertEqual(summary(self.passages), {
            "passagen": 11, "artikel": 4, "anhaenge": 1,
            "erwaegungsgruende": 2
        })

    def test_paragraphs_with_points(self):
        p = self.by_label["Art. 1 Abs. 2"]
        self.assertIn("a) harmonisierte Vorschriften", p.text)
        self.assertIn("b) Verbote", p.text)
        self.assertEqual(p.heading, "Gegenstand")
        self.assertTrue(p.chapter.startswith("Kapitel I"))

    def test_definitions_get_intro(self):
        p = self.by_label["Art. 3 Nr. 1"]
        self.assertTrue(p.text.startswith("Für die Zwecke"))
        self.assertIn("„KI-System“", p.text)

    def test_article_without_paragraphs(self):
        self.assertIn("Art. 4", self.by_label)

    def test_annex_numbers(self):
        p = self.by_label["Anhang III Nr. 4"]
        self.assertIn("Beschäftigung", p.text)
        self.assertEqual(p.kind, "annex")

    def test_footnotes_and_signatures_removed(self):
        text = "\n".join(p.text for p in self.passages)
        self.assertNotIn("ABl. C 517", text)
        self.assertNotIn("Geschehen zu Brüssel", text)
        self.assertNotIn("Im Namen", text)
        self.assertIn("verbessern.", self.by_label["ErwG 1"].text)

    def test_order_is_sequential(self):
        self.assertEqual([p.order for p in self.passages],
                         list(range(1, len(self.passages) + 1)))

    def test_recitals_optional(self):
        passages = parse_html(FIXTURE.read_text(encoding="utf-8"),
                              include_recitals=False)
        self.assertFalse(any(p.kind == "recital" for p in passages))
        self.assertEqual(passages[0].order, 1)

    def test_long_text_is_chunked(self):
        text = "\n".join(f"Satz {i}. " * 30 for i in range(20))
        chunks = _chunk(text, limit=1000)
        self.assertTrue(len(chunks) > 1)
        self.assertTrue(all(len(c) <= 1000 for c in chunks))


class TestCitations(unittest.TestCase):

    def test_variants(self):
        cases = {
            "Art. 50": ("Art. 50", None),
            "Artikel 50 Absatz 1": ("Art. 50", "Art. 50 Abs. 1"),
            "Art. 50(2)": ("Art. 50", "Art. 50 Abs. 2"),
            "art 3 nr 1": ("Art. 3", "Art. 3 Nr. 1"),
            "Anhang III Nr. 4": ("Anhang III", "Anhang III Nr. 4"),
            "Anhang iii": ("Anhang III", None),
            "ErwG 132": ("ErwG 132", None),
        }
        for raw, (article, label) in cases.items():
            with self.subTest(raw=raw):
                parsed = normalize_citation(raw)
                self.assertEqual(parsed["article"], article)
                self.assertEqual(parsed["label"], label)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            normalize_citation("Paragraph 5 BGB")

    def test_rrf_prefers_hits_in_both_lists(self):
        scores = reciprocal_rank_fusion([1, 2, 3], [3, 4])
        self.assertEqual(max(scores, key=scores.get), 3)


if __name__ == "__main__":
    unittest.main()
