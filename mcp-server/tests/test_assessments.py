
import unittest
from mcp import Client
from server import mcp, assessments
from test_inventory import extract_data


class TestAssessments(unittest.IsolatedAsyncioTestCase):

    async def test_save_assessment(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "save_assessment",
                {
                    "use_case_id": "UC-02",
                    "risk_level": "limited",
                    "findings": ["Transparency requirements apply."],
                    "legal_references": ["EU AI Act Article 50"]
                }
            )

            self.assertFalse(result.is_error)

            data = extract_data(result)

            self.assertEqual(data["use_case_id"], "UC-02")
            self.assertEqual(data["risk_level"], "begrenzt")
            self.assertEqual(
                data["status"], "pending_human_review"
            )
            self.assertIn(data["assessment_id"], assessments)
            self.assertEqual(
                assessments[data["assessment_id"]], data
            )

    async def test_create_use_case_with_intake_answers(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "create_use_case",
                {
                    "name": "Formular-Test",
                    "company": "Muster GmbH",
                    "department": "IT",
                    "description": "Test aus dem Formular.",
                    "intake_answers": {"rolle": "Betreiber"}
                }
            )
            self.assertFalse(result.is_error, result.content)
            data = extract_data(result)
            self.assertEqual(data["intake_answers"]["rolle"], "Betreiber")
            self.assertEqual(data["intake_answers"]["company"], "Muster GmbH")

    async def test_invalid_risk_level(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "save_assessment",
                {
                    "use_case_id": "UC-02",
                    "risk_level": "unklar",
                    "findings": [],
                    "legal_references": []
                }
            )

            self.assertTrue(result.is_error)

    async def test_assessment_with_classification(self):
        async with Client(mcp) as client:
            classification = extract_data(await client.call_tool(
                "classify_use_case",
                {"facts": {"is_ai_system": False}}
            ))

            ok = await client.call_tool(
                "save_assessment",
                {
                    "use_case_id": "demo-mb-03",
                    "risk_level": "minimal",
                    "findings": ["Kein KI-System."],
                    "legal_references": ["Art. 3 Nr. 1"],
                    "classification": classification
                }
            )
            self.assertFalse(ok.is_error, ok.content)
            self.assertEqual(
                extract_data(ok)["classification"]["risk_level"], "minimal"
            )

            mismatch = await client.call_tool(
                "save_assessment",
                {
                    "use_case_id": "demo-mb-03",
                    "risk_level": "hoch",
                    "findings": [],
                    "legal_references": [],
                    "classification": classification
                }
            )
            self.assertTrue(mismatch.is_error)

    async def test_invalid_assessment(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "save_assessment",
                {
                    "use_case_id": "UC-999",
                    "risk_level": "limited",
                    "findings": [],
                    "legal_references": []
                }
            )

            self.assertTrue(result.is_error)


if __name__ == "__main__":
    unittest.main()
