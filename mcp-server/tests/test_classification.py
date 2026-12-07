import json
import re
import unittest
from unittest import mock
from pathlib import Path

from mcp import Client

import rag
from classification import (
    FACT_FIELDS,
    RISK_LEVELS,
    UseCaseFacts,
    classify,
    normalize_risk_level,
)
from demo_use_cases import DEMO_USE_CASES
from seed_demo_use_cases import render_sql
from server import mcp
from test_inventory import extract_data

REPO = Path(__file__).resolve().parents[2]

NOT_PROHIBITED = {
    "manipulative_techniques": False,
    "exploits_vulnerabilities": False,
    "intimate_imagery_without_consent": False,
    "child_sexual_abuse_material": False,
    "social_scoring": False,
    "crime_prediction_by_profiling": False,
    "untargeted_facial_scraping": False,
}


def facts(**overrides):
    base = {
        "is_ai_system": True,
        "role": "provider",
        **NOT_PROHIBITED,
        "safety_component_or_product": False,
        "product_legislation": [],
        "annex_iii": [],
        "interacts_with_persons": False,
        "generates_synthetic_content": False,
        "emotion_recognition": False,
        "biometric_categorisation": False,
        "remote_biometric_identification": False,
    }
    base.update(overrides)
    return base


def citations(result, key="citation"):
    return [item[key] for item in result["reasons"] + result["obligations"]]


class TestRiskLevels(unittest.TestCase):

    def test_aliases(self):
        self.assertEqual(normalize_risk_level("High"), "hoch")
        self.assertEqual(normalize_risk_level(" limited "), "begrenzt")
        self.assertEqual(normalize_risk_level("Hochrisiko"), "hoch")
        self.assertEqual(normalize_risk_level("prohibited"), "verboten")
        for level in RISK_LEVELS:
            self.assertEqual(normalize_risk_level(level), level)

    def test_invalid(self):
        for value in ("unklar", "", "mittel", "very high"):
            with self.assertRaises(ValueError):
                normalize_risk_level(value)


class TestDemoUseCases(unittest.TestCase):

    def test_expected_risk_levels(self):
        for demo in DEMO_USE_CASES:
            with self.subTest(demo["id"]):
                result = classify(demo["facts"])
                self.assertEqual(result["risk_level"],
                                 demo["expected_risk_level"])
                self.assertTrue(result["complete"], result["open_questions"])

    def test_robot_cell_safety_function(self):
        result = classify(DEMO_USE_CASES[0]["facts"])
        cites = citations(result)
        self.assertIn("Art. 6 Abs. 1", cites)
        self.assertIn("Anhang I Abschnitt B", cites)
        self.assertIn("Art. 2 Abs. 2", cites)
        # Maschinen: Anforderungen über Maschinenverordnung, nicht Art. 9 ff.
        self.assertNotIn("Art. 9", cites)
        sources = {o["source"] for o in result["obligations"]}
        self.assertIn("MVO", sources)
        self.assertIn("Art. 4", cites)

    def test_predictive_maintenance_transparency(self):
        result = classify(DEMO_USE_CASES[1]["facts"])
        cites = citations(result)
        self.assertIn("Art. 50 Abs. 1", cites)
        self.assertIn("Art. 50 Abs. 2", cites)
        self.assertNotIn("Art. 6 Abs. 1", cites)

    def test_seed_sql_is_up_to_date(self):
        sql = (REPO / "db" / "seed-maschinenbau.sql").read_text("utf-8")
        self.assertEqual(sql, render_sql(),
                         "python seed_demo_use_cases.py --sql > "
                         "../db/seed-maschinenbau.sql ausführen")


class TestRules(unittest.TestCase):

    def test_not_an_ai_system(self):
        result = classify({"is_ai_system": False})
        self.assertEqual(result["risk_level"], "minimal")
        self.assertFalse(result["in_scope"])
        self.assertEqual(result["reason_citations"], ["Art. 3 Nr. 1"])

    def test_research_only_out_of_scope(self):
        result = classify(facts(research_only=True))
        self.assertFalse(result["in_scope"])

    def test_emotion_recognition_at_workplace_prohibited(self):
        result = classify(facts(
            emotion_recognition=True,
            emotion_recognition_setting="workplace",
            emotion_recognition_medical_or_safety=False,
        ))
        self.assertEqual(result["risk_level"], "verboten")
        self.assertIn("Art. 5 Abs. 1 Buchst. f", result["reason_citations"])
        self.assertTrue(all(o["citation"].startswith("Art. 5")
                            for o in result["obligations"]))

    def test_emotion_recognition_for_safety_is_high_risk(self):
        result = classify(facts(
            role="deployer",
            emotion_recognition=True,
            emotion_recognition_setting="workplace",
            emotion_recognition_medical_or_safety=True,
            used_at_workplace=True,
        ))
        self.assertEqual(result["risk_level"], "hoch")
        cites = citations(result)
        self.assertIn("Anhang III Nr. 1 Buchst. c", cites)
        self.assertIn("Art. 50 Abs. 3", cites)
        self.assertIn("Art. 26 Abs. 7", cites)

    def test_new_prohibition_ba(self):
        result = classify(facts(intimate_imagery_without_consent=True))
        self.assertEqual(result["risk_level"], "verboten")
        self.assertEqual(result["obligations"][0]["applies_from"],
                         "2026-12-02")

    def test_sensitive_biometric_categorisation_prohibited(self):
        result = classify(facts(
            biometric_categorisation=True,
            biometric_categorisation_sensitive_traits=True,
        ))
        self.assertEqual(result["risk_level"], "verboten")

    def test_recruiting_deployer(self):
        result = classify(facts(role="deployer", annex_iii=["4a"],
                                used_at_workplace=False))
        self.assertEqual(result["risk_level"], "hoch")
        cites = citations(result)
        self.assertIn("Anhang III Nr. 4 Buchst. a", cites)
        self.assertIn("Art. 26 Abs. 1", cites)
        self.assertIn("Art. 86", cites)
        self.assertNotIn("Art. 9", cites)       # Anbieterpflicht
        self.assertEqual(
            {o["applies_from"] for o in result["obligations"]
             if o["citation"].startswith("Art. 26")}, {"2027-12-02"})

    def test_art_6_3_exception(self):
        result = classify(facts(
            annex_iii=["4a"],
            art_6_3_exception="preparatory_task",
            profiling_of_persons=False,
        ))
        self.assertEqual(result["risk_level"], "minimal")
        cites = citations(result)
        self.assertIn("Art. 6 Abs. 4", cites)
        self.assertIn("Art. 49 Abs. 2", cites)

    def test_art_6_3_exception_not_with_profiling(self):
        result = classify(facts(
            annex_iii=["4b"],
            art_6_3_exception="preparatory_task",
            profiling_of_persons=True,
        ))
        self.assertEqual(result["risk_level"], "hoch")
        self.assertIn("Art. 6 Abs. 3 UAbs. 3", result["reason_citations"])

    def test_art_6_3_exception_unknown_profiling_stays_high(self):
        result = classify(facts(annex_iii=["4b"],
                                art_6_3_exception="preparatory_task"))
        self.assertEqual(result["risk_level"], "hoch")
        self.assertFalse(result["complete"])

    def test_machinery_without_third_party_assessment(self):
        result = classify(facts(
            safety_component_or_product=True,
            product_legislation=["machinery"],
            ml_safety_function=False,
            third_party_conformity_assessment=False,
        ))
        self.assertEqual(result["risk_level"], "minimal")

    def test_machinery_unknown_third_party_is_open_question(self):
        result = classify(facts(
            safety_component_or_product=True,
            product_legislation=["machinery"],
        ))
        self.assertFalse(result["complete"])
        self.assertTrue(any("third_party_conformity_assessment" in q
                            for q in result["open_questions"]))

    def test_section_a_product_full_regime(self):
        result = classify(facts(
            safety_component_or_product=True,
            product_legislation=["medical_devices"],
            third_party_conformity_assessment=True,
        ))
        self.assertEqual(result["risk_level"], "hoch")
        cites = citations(result)
        for cite in ("Art. 9", "Art. 14", "Art. 43 Abs. 3",
                     "Art. 25 Abs. 3", "Anhang I Abschnitt A"):
            self.assertIn(cite, cites)
        self.assertNotIn("Art. 49 Abs. 1", cites)
        self.assertEqual(
            {o["applies_from"] for o in result["obligations"]
             if o["citation"] == "Art. 9"}, {"2028-08-02"})

    def test_chatbot_limited(self):
        result = classify(facts(interacts_with_persons=True,
                                ai_interaction_obvious=False))
        self.assertEqual(result["risk_level"], "begrenzt")

    def test_obvious_chatbot_minimal(self):
        result = classify(facts(interacts_with_persons=True,
                                ai_interaction_obvious=True))
        self.assertEqual(result["risk_level"], "minimal")

    def test_unknown_facts_are_reported(self):
        result = classify({})
        self.assertIn(result["risk_level"], RISK_LEVELS)
        self.assertFalse(result["complete"])
        self.assertGreater(len(result["open_questions"]), 5)

    def test_unknown_field_rejected(self):
        with self.assertRaises(ValueError):
            classify({"is_ai_sytem": True})

    def test_deterministic(self):
        f = DEMO_USE_CASES[0]["facts"]
        self.assertEqual(classify(f), classify(f))

    def test_all_citations_resolvable_for_rag(self):
        cases = [d["facts"] for d in DEMO_USE_CASES] + [
            facts(role="both", annex_iii=["4a", "5b", "2"],
                  public_body_or_public_service=True,
                  used_at_workplace=True, interacts_with_persons=True,
                  generates_synthetic_content=True, deepfake=True,
                  public_interest_text=True),
            facts(safety_component_or_product=True,
                  product_legislation=["lifts"],
                  third_party_conformity_assessment=True),
            facts(social_scoring=True),
        ]
        for f in cases:
            result = classify(f)
            for cite in result["citations"]:
                with self.subTest(cite):
                    parsed = rag.normalize_citation(cite)
                    self.assertTrue(parsed["article"])


class TestClassifyTool(unittest.IsolatedAsyncioTestCase):

    async def test_classify_use_case_tool(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "classify_use_case",
                {"use_case_id": "demo-mb-01",
                 "facts": DEMO_USE_CASES[0]["facts"]}
            )
            self.assertFalse(result.is_error, result.content)
            data = extract_data(result)
            self.assertEqual(data["use_case_id"], "demo-mb-01")
            self.assertEqual(data["risk_level"], "hoch")

    async def test_classify_use_case_rejects_bad_enum(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "classify_use_case",
                {"facts": {"annex_iii": ["9z"]}}
            )
            self.assertTrue(result.is_error)

    async def test_demo_cases_listed(self):
        async with Client(mcp) as client:
            result = await client.call_tool("get_use_case",
                                            {"use_case_id": "demo-mb-03"})
            self.assertFalse(result.is_error)
            self.assertNotIn("facts", extract_data(result))


class TestWorkflow(unittest.TestCase):

    FILES = ("compliance-radar-classification-v1.json",
             "compliance-radar-form-v1.json")

    def load(self, name):
        path = REPO / "n8n" / "workflows" / name
        return json.loads(path.read_text("utf-8"))

    def test_extraction_prompt_lists_all_facts(self):
        for name in self.FILES:
            with self.subTest(name):
                workflow = self.load(name)
                text = json.dumps(workflow, ensure_ascii=False)
                for field in FACT_FIELDS:
                    self.assertIn(field, text, f"{field} fehlt im Prompt")
                tools = {n["parameters"].get("tool", {}).get("value")
                         for n in workflow["nodes"]}
                self.assertIn("classify_use_case", tools)
                self.assertIn("get_legal_passages", tools)
                self.assertIn("save_assessment", tools)
                self.assertNotIn("api_key", text.lower())
                self.assertNotIn("credentials", text)
                self.assertIsNone(re.search(r"sk-[A-Za-z0-9]{12,}", text))
                self.assertIsNone(re.search(r"AIza[0-9A-Za-z_-]{20,}", text))

    def test_workflow_files_match_builder(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "build_workflows", REPO / "n8n" / "build_workflows.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        built = {
            self.FILES[0]: builder.manual_workflow(),
            self.FILES[1]: builder.form_workflow(),
        }
        for name, data in built.items():
            with self.subTest(name):
                self.assertEqual(self.load(name), data,
                                 "python n8n/build_workflows.py ausführen")

    def test_form_workflow_shape(self):
        workflow = self.load(self.FILES[1])
        types = [n["type"] for n in workflow["nodes"]]
        self.assertEqual(types[0], "n8n-nodes-base.formTrigger")
        self.assertIn("n8n-nodes-base.form", types)
        trigger = workflow["nodes"][0]
        self.assertEqual(trigger["parameters"]["options"]["path"],
                         "ki-pruefung")
        labels = [f["fieldLabel"] for f in
                  trigger["parameters"]["formFields"]["values"]]
        setter = next(n for n in workflow["nodes"] if n["name"] == "Eingabe")
        expressions = json.dumps(setter, ensure_ascii=False)
        for label in labels:
            self.assertIn(json.dumps(label, ensure_ascii=False)[1:-1],
                          expressions)

    def test_facts_schema_is_json(self):
        schema = UseCaseFacts.model_json_schema()
        self.assertEqual(set(schema["properties"]), set(FACT_FIELDS))


if __name__ == "__main__":
    unittest.main()


class TestGetLegalPassages(unittest.IsolatedAsyncioTestCase):
    """get_legal_passages ohne echte DB (Datenbankfunktion ersetzt)."""

    async def test_found_and_missing(self):
        import server
        calls = []

        def fake_fetch(source_key, article, label, version=None):
            calls.append((article, label))
            if article == "Art. 6":
                return [{"passage_id": i, "citation_label": label}
                        for i in range(1, 6)]
            return []

        with mock.patch.object(server, "STORAGE_MODE", "postgres"), \
                mock.patch.object(server, "fetch_passages_by_citation",
                                  fake_fetch):
            async with Client(mcp) as client:
                result = await client.call_tool("get_legal_passages", {
                    "citations": ["Art. 6 Abs. 1", "Art. 6 Abs. 1",
                                  "MVO Art. 25", "Art. 99 Abs. 3"],
                    "max_passages_per_citation": 2,
                })
        self.assertFalse(result.is_error, result.content)
        data = extract_data(result)
        self.assertEqual(len(data["results"]), 1)
        self.assertEqual(len(data["results"][0]["passages"]), 2)
        self.assertEqual(data["missing"], ["MVO Art. 25", "Art. 99 Abs. 3"])
        self.assertEqual(calls[0], ("Art. 6", "Art. 6 Abs. 1"))
