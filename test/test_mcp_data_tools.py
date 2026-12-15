"""
Tests for the data tools in mcpservice.py (docs/mcp-data-tools.md, 8): list_tables, describe_table,
query_records, get_record, insert_record and update_record come from api_mcp_tool like every
other tool. The rows are read from install/db/basedata.sql, so the shipped schemas are checked too.

mcpservice.py runs in its own venv (venv/mcp). Run these tests with it:
    venv/mcp/bin/python -m unittest discover -v -s test -p 'test_mcp_data_tools.py'
With the restapi venv (no mcp package) the tests are skipped.
"""
import asyncio
import json
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

try:
    import httpx
    import mcpservice
    from mcp.types import CallToolRequestParams
except ImportError:
    mcpservice = None

DATA_TOOLS = {
    "list_tables": ("api_mcp_schema", "-1", []),
    "describe_table": ("api_mcp_schema", "-1", ["table"]),
    "query_records": ("api_data_query", "-1", ["table"]),
    "get_record": ("api_data_get", "-1", ["table", "record_id"]),
    "insert_record": ("api_data_insert", "0", ["table", "values"]),
    "update_record": ("api_data_update", "0", ["table", "record_id", "values"]),
}
READ_TOOLS = [name for name, (action, read_only, required) in DATA_TOOLS.items() if read_only == "-1"]

ROW = re.compile(
    r"INSERT IGNORE INTO api_mcp_tool\(name,description,action,input_schema,is_read_only,is_agent_default,solution_id\)\s*"
    r"VALUES \('([^']*)','([^']*)','([^']*)','([^']*)',(-?\d+),(-?\d+),1\);")


def _basedata_rows():
    """api_mcp_tool rows of the data tools as the restapi returns them (/v1.0/data)."""
    with open(os.path.join(ROOT, "install", "db", "basedata.sql"), encoding="utf-8") as f:
        text = f.read()
    rows = []
    for m in ROW.finditer(text):
        name, description, action, input_schema, is_read_only, is_agent_default = m.groups()
        rows.append({"name": name, "description": description, "action": action, "input_schema": input_schema,
                     "output_schema": "", "is_read_only": is_read_only, "is_agent_default": is_agent_default})
    return rows


@unittest.skipIf(mcpservice is None, "mcp package not installed (use venv/mcp)")
class TestMcpDataTools(unittest.TestCase):
    def setUp(self):
        self.registry = mcpservice.mcp._tool_manager._tools
        self.rows = _basedata_rows()
        self.requests = []

    def tearDown(self):
        for name in DATA_TOOLS:
            self.registry.pop(name, None)

    def _client(self, handler):
        transport = httpx.MockTransport(handler)
        real_client = httpx.AsyncClient
        return mock.patch.object(mcpservice.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw))

    def _load(self, read_only):
        def handler(request):
            if request.url.path.endswith("/v1.0/action/api_mcp_async_actions"):
                return httpx.Response(200, json={"actions": []})
            return httpx.Response(200, json=self.rows)

        with self._client(handler), mock.patch.object(mcpservice, "_action_tool_names", set()), \
                mock.patch.object(mcpservice, "READ_ONLY", read_only):
            asyncio.run(mcpservice.load_action_tools())

    def _call(self, name, arguments):
        def handler(request):
            self.requests.append((request.url.path.split("/v1.0/", 1)[1], json.loads(request.content)))
            return httpx.Response(200, json={"records": [], "truncated": False})

        with self._client(handler):
            return asyncio.run(mcpservice.mcp._handle_call_tool(None, CallToolRequestParams(name=name,
                                                                                          arguments=arguments)))

    def test_rows_in_basedata(self):
        self.assertEqual(sorted(r["name"] for r in self.rows), sorted(DATA_TOOLS))
        for row in self.rows:
            action, read_only, required = DATA_TOOLS[row["name"]]
            self.assertEqual(row["action"], action, row["name"])
            self.assertEqual(row["is_read_only"], read_only, row["name"])
            self.assertEqual(row["is_agent_default"], "-1", row["name"])
            self.assertLessEqual(len(row["description"]), 1000, row["name"])

    def test_no_builtin_data_tools(self):
        for name in DATA_TOOLS:
            self.assertNotIn(name, self.registry)

    def test_loaded_with_parameters(self):
        self._load(read_only=False)
        for name, (action, read_only, required) in DATA_TOOLS.items():
            tool = self.registry[name]
            self.assertEqual(tool.parameters.get("required", []), required, name)
        query = self.registry["query_records"].parameters["properties"]
        self.assertEqual(sorted(query), ["conditions", "fields", "filter_type", "limit", "table"])
        operators = query["conditions"]["items"]["properties"]["operator"]["enum"]
        self.assertIn("eq", operators)
        self.assertIn("olderThenXHours", operators)
        self.assertNotIn("in", operators)

    def test_read_only_hides_write_tools(self):
        self._load(read_only=True)
        for name in DATA_TOOLS:
            if name in READ_TOOLS:
                self.assertIn(name, self.registry)
            else:
                self.assertNotIn(name, self.registry)

    def test_call_goes_to_action(self):
        self._load(read_only=True)
        arguments = {"table": "iot_device", "conditions": [{"field": "name", "value": "x", "operator": "like"}],
                     "limit": 10}
        result = self._call("query_records", arguments)
        self.assertFalse(result.is_error)
        self.assertEqual(self.requests, [("action/api_data_query", arguments)])

    def test_call_with_wrong_operator(self):
        self._load(read_only=True)
        result = self._call("query_records", {"table": "x", "conditions": [{"field": "f", "operator": "in"}]})
        self.assertTrue(result.is_error)
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
