"""
Tests for the hint on async tools in mcpservice.py (docs/process-result.md, 6.1 and 9).

mcpservice.py runs in its own venv (venv/mcp). Run these tests with it:
    venv/mcp/bin/python -m unittest discover -v -s test -p 'test_mcp_async_hint.py'
With the restapi venv (no mcp package) the tests are skipped.
"""
import asyncio
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

try:
    import httpx
    import mcpservice
except ImportError:
    mcpservice = None


def _row(name, action, description="Fachliche Beschreibung."):
    return {"name": name, "description": description, "action": action,
            "input_schema": '{"type":"object","properties":{}}', "output_schema": None, "is_read_only": "-1"}


@unittest.skipIf(mcpservice is None, "mcp package not installed (use venv/mcp)")
class TestMcpAsyncHint(unittest.TestCase):
    def setUp(self):
        self.registry = mcpservice.mcp._tool_manager._tools
        self.names = []

    def tearDown(self):
        for name in self.names:
            self.registry.pop(name, None)

    def _load(self, rows, async_response):
        def handler(request):
            if request.url.path.endswith("/v1.0/action/api_mcp_async_actions"):
                return async_response
            return httpx.Response(200, json=rows)

        self.names.extend(row["name"] for row in rows)
        transport = httpx.MockTransport(handler)
        real_client = httpx.AsyncClient
        with mock.patch.object(mcpservice.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw)), \
                mock.patch.object(mcpservice, "_action_tool_names", set()):
            asyncio.run(mcpservice.load_action_tools())
        return {row["name"]: self.registry[row["name"]].description for row in rows}

    def test_hint_only_for_async_actions(self):
        rows = [_row("t_async", "a_async"), _row("t_sync", "a_sync")]
        descriptions = self._load(rows, httpx.Response(200, json={"actions": ["a_async"]}))
        self.assertEqual(descriptions["t_async"], f"Fachliche Beschreibung.\n\n{mcpservice.ASYNC_HINT}")
        self.assertEqual(descriptions["t_sync"], "Fachliche Beschreibung.")

    def test_hint_not_twice(self):
        text = f"Fachliche Beschreibung. {mcpservice.ASYNC_HINT}"
        descriptions = self._load([_row("t_twice", "a_async", text)],
                                  httpx.Response(200, json={"actions": ["a_async"]}))
        self.assertEqual(descriptions["t_twice"], text)

    def test_no_hint_without_action(self):
        # older restapi without api_mcp_async_actions: tools are loaded without hint
        with self.assertLogs("dk9mbs-mcp", level="WARNING"):
            descriptions = self._load([_row("t_old", "a_async")],
                                      httpx.Response(404, json={"message": "action not registered"}))
        self.assertEqual(descriptions["t_old"], "Fachliche Beschreibung.")

    def test_listed_description(self):
        self._load([_row("t_listed", "a_async")], httpx.Response(200, json={"actions": ["a_async"]}))
        listed = [t for t in asyncio.run(mcpservice.mcp.list_tools()) if t.name == "t_listed"][0]
        self.assertTrue(listed.description.endswith(mcpservice.ASYNC_HINT))


if __name__ == "__main__":
    unittest.main()
