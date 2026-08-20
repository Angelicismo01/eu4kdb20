import importlib.util
import json
import unittest
from pathlib import Path

from eu4kb.mcp_server import create_server

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional MCP dependency is not installed")
class McpServerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = create_server(ROOT)

    async def test_retrieval_tools_expose_bounded_context_controls(self):
        tools = {tool.name: tool for tool in await self.server.list_tools()}
        search_schema = tools["search_eu4_docs"].input_schema["properties"]
        self.assertEqual(search_schema["context"]["enum"], ["short", "normal", "full"])
        self.assertEqual(search_schema["max_results"]["default"], 5)
        self.assertIn("max_chars", search_schema)

    async def test_search_tool_returns_valid_bounded_payload(self):
        result = await self.server.call_tool(
            "search_eu4_docs",
            {"query": "government reform gui", "max_results": 20, "max_chars": 2000},
        )
        text = result.content[0].text
        payload = json.loads(text)
        self.assertLessEqual(len(text), 2000)
        self.assertTrue(payload["truncated"])
        self.assertGreaterEqual(payload["returned_results"], 1)


if __name__ == "__main__":
    unittest.main()
