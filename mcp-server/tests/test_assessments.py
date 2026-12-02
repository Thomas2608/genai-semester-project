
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
            self.assertEqual(data["risk_level"], "limited")
            self.assertEqual(
                data["status"], "pending_human_review"
            )
            self.assertIn(data["assessment_id"], assessments)
            self.assertEqual(
                assessments[data["assessment_id"]], data
            )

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
