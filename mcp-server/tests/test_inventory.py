
import unittest
import json
from mcp import Client
from server import mcp


def extract_data(result):
    if result.structured_content is not None:
        return result.structured_content

    return json.loads(result.content[0].text)


class TestInventory(unittest.IsolatedAsyncioTestCase):

    async def test_list_use_cases(self):
        async with Client(mcp) as client:
            result = await client.call_tool("list_use_cases", {})
            self.assertFalse(result.is_error)

            cases = extract_data(result)["result"]
            self.assertTrue(any(c["id"] == "UC-02" for c in cases))

    async def test_get_use_case(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_use_case", {"use_case_id": "UC-02"}
            )
            self.assertFalse(result.is_error)
            self.assertEqual(extract_data(result)["id"], "UC-02")

    async def test_invalid_use_case(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_use_case", {"use_case_id": "UC-999"}
            )
            self.assertTrue(result.is_error)

    async def test_create_use_case(self):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "create_use_case",
                {
                    "name": "Test AI",
                    "company": "TechNova GmbH",
                    "department": "IT",
                    "description": "Automated test application."
                }
            )
            self.assertFalse(result.is_error)

            case_id = extract_data(result)["id"]

            retrieved = await client.call_tool(
                "get_use_case", {"use_case_id": case_id}
            )
            self.assertFalse(retrieved.is_error)
            self.assertEqual(
                extract_data(retrieved)["name"], "Test AI"
            )


if __name__ == "__main__":
    unittest.main()
