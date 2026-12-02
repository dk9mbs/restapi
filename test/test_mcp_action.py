"""
Tests for the error handling of action calls in mcpservice.py (_error_text, _request).

mcpservice.py runs in its own venv (venv/mcp). Run these tests with it:
    venv/mcp/bin/python -m unittest discover -v -s test -p 'test_mcp_action.py'
With the restapi venv (no mcp package) the tests are skipped.
"""
import asyncio
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

try:
    import httpx
    import mcpservice
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:
    mcpservice = None


@unittest.skipIf(mcpservice is None, "mcp package not installed (use venv/mcp)")
class TestMcpAction(unittest.TestCase):
    def _request_with(self, response):
        transport = httpx.MockTransport(lambda request: response)
        real_client = httpx.AsyncClient

        def client(**kwargs):
            return real_client(transport=transport, **kwargs)

        with mock.patch.object(mcpservice.httpx, "AsyncClient", client):
            return asyncio.run(mcpservice._request("/v1.0/action/x", payload={}))

    def test_error_text_message(self):
        response = httpx.Response(404, json={"message": "action not registered: x"})
        self.assertEqual(mcpservice._error_text(response), "action not registered: x")

    def test_error_text_plain(self):
        response = httpx.Response(502, text="Bad Gateway")
        self.assertEqual(mcpservice._error_text(response), "Bad Gateway")

    def test_request_error(self):
        with self.assertRaisesRegex(ToolError, r"^restapi 404: Tabelle 'x' unbekannt$"):
            self._request_with(httpx.Response(404, json={"message": "Tabelle 'x' unbekannt"}))
        with self.assertRaisesRegex(ToolError, r"^restapi 500: internal error"):
            self._request_with(httpx.Response(500, json={"message": "internal error while executing the action"}))

    def test_request_ok(self):
        self.assertEqual(self._request_with(httpx.Response(200, json={"tables": []})), {"tables": []})


if __name__ == "__main__":
    unittest.main()
