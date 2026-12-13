"""
Tests for api_mcp_tool.output_schema in mcpservice.py (docs/mcp-output-schema.md, 7):
outputSchema in tools/list, structuredContent in tools/call, check of the result.

mcpservice.py runs in its own venv (venv/mcp). Run these tests with it:
    venv/mcp/bin/python -m unittest discover -v -s test -p 'test_mcp_output_schema.py'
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
    from mcp.types import CallToolRequestParams
except ImportError:
    mcpservice = None

SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "integer", "description": "ID des angelegten Alarms"},
        "created_on": {"type": "string", "format": "date-time"},
        "amount": {"type": "string"},
    },
    "required": ["id"],
}


@unittest.skipIf(mcpservice is None, "mcp package not installed (use venv/mcp)")
class TestMcpOutputSchema(unittest.TestCase):
    def setUp(self):
        self.registry = mcpservice.mcp._tool_manager._tools
        self.names = []
        patcher = mock.patch.object(mcpservice, "READ_ONLY", False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        for name in self.names:
            self.registry.pop(name, None)

    def _register(self, name, output_schema=None):
        row = {"name": name, "description": f"Test {name}", "action": "test_action",
               "input_schema": '{"type":"object","properties":{}}', "is_read_only": "-1",
               "output_schema": output_schema}
        tool = mcpservice._build_action_tool(row)
        self.registry[name] = tool
        self.names.append(name)
        return tool

    def _call(self, name, response):
        transport = httpx.MockTransport(lambda request: response)
        real_client = httpx.AsyncClient

        def client(**kwargs):
            return real_client(transport=transport, **kwargs)

        with mock.patch.object(mcpservice.httpx, "AsyncClient", client):
            # same path as tools/call: errors become a result with is_error
            return asyncio.run(mcpservice.mcp._handle_call_tool(None, CallToolRequestParams(name=name, arguments={})))

    def _listed(self, name):
        tools = asyncio.run(mcpservice.mcp.list_tools())
        return [t for t in tools if t.name == name][0]

    def _wire(self, result):
        return result.model_dump(mode="json", by_alias=True, exclude_none=True)

    def test_without_output_schema(self):
        self._register("t_plain")
        listed = self._listed("t_plain")
        self.assertIsNone(listed.output_schema)
        self.assertNotIn("outputSchema", listed.model_dump(by_alias=True, exclude_none=True))

        result = self._call("t_plain", httpx.Response(200, json={"id": 1}))
        self.assertFalse(result.is_error)
        self.assertIsNone(result.structured_content)
        self.assertEqual(json.loads(result.content[0].text), {"id": 1})

    def test_empty_output_schema(self):
        self._register("t_empty", "  ")
        self.assertIsNone(self._listed("t_empty").output_schema)

    def test_with_output_schema(self):
        self._register("t_schema", json.dumps(SCHEMA))
        listed = self._listed("t_schema")
        self.assertEqual(listed.output_schema, SCHEMA)
        self.assertEqual(listed.model_dump(by_alias=True)["outputSchema"], SCHEMA)

        output = {"id": 42, "created_on": "2026-12-13T10:00:00", "amount": "12.50"}
        result = self._call("t_schema", httpx.Response(200, json=output))
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content, output)
        self.assertEqual(json.loads(result.content[0].text), output)
        self.assertEqual(self._wire(result)["structuredContent"], output)

    def test_output_not_matching_schema(self):
        self._register("t_mismatch", json.dumps(SCHEMA))
        with self.assertLogs("dk9mbs-mcp", level="ERROR") as logs:
            result = self._call("t_mismatch", httpx.Response(200, json={"id": "not a number"}))
        self.assertTrue(result.is_error)
        self.assertIsNone(result.structured_content)
        self.assertEqual(result.content[0].text, "Ergebnis von t_mismatch passt nicht zum gemeldeten Schema.")
        self.assertNotIn("not a number", result.content[0].text)
        self.assertIn("id", "\n".join(logs.output))

    def test_invalid_json(self):
        with self.assertLogs("dk9mbs-mcp", level="WARNING") as logs:
            self._register("t_badjson", "{no json")
        self.assertIn("kein gültiges JSON", "\n".join(logs.output))
        self.assertIsNone(self._listed("t_badjson").output_schema)
        result = self._call("t_badjson", httpx.Response(200, json={"id": 1}))
        self.assertFalse(result.is_error)
        self.assertIsNone(result.structured_content)

    def test_invalid_schema(self):
        with self.assertLogs("dk9mbs-mcp", level="WARNING"):
            self._register("t_badschema", '{"type":"object","properties":{"id":{"type":"no-type"}}}')
        self.assertIsNone(self._listed("t_badschema").output_schema)

    def test_root_not_object(self):
        with self.assertLogs("dk9mbs-mcp", level="WARNING"):
            self._register("t_array", '{"type":"array"}')
        self.assertIsNone(self._listed("t_array").output_schema)

    def test_action_error(self):
        self._register("t_error", json.dumps(SCHEMA))
        for status in (400, 403, 404):
            result = self._call("t_error", httpx.Response(status, json={"message": "Gerät unbekannt"}))
            self.assertTrue(result.is_error)
            self.assertIsNone(result.structured_content)
            self.assertEqual(result.content[0].text, f"restapi {status}: Gerät unbekannt")

    def test_load_action_tools_reads_output_schema(self):
        rows = [{"name": "t_loaded", "description": "d", "action": "a", "input_schema": None,
                 "output_schema": json.dumps(SCHEMA), "is_read_only": "-1"}]
        self.names.append("t_loaded")
        requests = []

        def handler(request):
            requests.append(request.content.decode("utf-8"))
            return httpx.Response(200, json=rows)

        transport = httpx.MockTransport(handler)
        real_client = httpx.AsyncClient
        with mock.patch.object(mcpservice.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw)), \
                mock.patch.object(mcpservice, "_action_tool_names", set()):
            asyncio.run(mcpservice.load_action_tools())
        self.assertIn('name="output_schema"', requests[0])
        self.assertEqual(self._listed("t_loaded").output_schema, SCHEMA)


if __name__ == "__main__":
    unittest.main()
