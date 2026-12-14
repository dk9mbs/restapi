"""
services/ai_client.py without network and database (docs/core-ai-preparation.md, 7.6):
ClaudeClient with a fake of the anthropic SDK, and the mapping of the real SDK
errors (only if the package anthropic is installed).
"""
import json
import types
import unittest

from core.exceptions import AiError, AiTimeout, AiUnavailable
from services.ai_client import ClaudeClient, ChatReply, ToolCall


class FakeConnectionError(Exception):
    pass

class FakeTimeoutError(FakeConnectionError):
    pass

class FakeStatusError(Exception):
    def __init__(self, status_code):
        super().__init__(f"status {status_code}")
        self.status_code=status_code


def _block(**kwargs):
    return types.SimpleNamespace(**kwargs)

#
# Fake of the anthropic module: records constructor and create arguments,
# answers with a given response or raises a given error
#
def fake_sdk(response=None, error=None):
    calls={"init": [], "create": []}

    class Messages:
        def create(self, **kwargs):
            calls["create"].append(kwargs)
            if error is not None:
                raise error
            return response

    class Anthropic:
        def __init__(self, **kwargs):
            calls["init"].append(kwargs)
            self.messages=Messages()

    sdk=types.SimpleNamespace(Anthropic=Anthropic, APIConnectionError=FakeConnectionError,
        APITimeoutError=FakeTimeoutError, APIStatusError=FakeStatusError)
    return sdk, calls


def response(*blocks, stop_reason="end_turn"):
    return types.SimpleNamespace(content=list(blocks), stop_reason=stop_reason,
        usage=types.SimpleNamespace(input_tokens=12, output_tokens=7))


class TestClaudeClient(unittest.TestCase):
    def test_text_reply(self):
        sdk, calls=fake_sdk(response(_block(type="text", text="Hallo "), _block(type="text", text="Welt")))
        client=ClaudeClient("k1", "m1", 100, sdk=sdk)
        reply=client.chat([{"role": "user", "content": "Hi"}], timeout=5)

        self.assertIsInstance(reply, ChatReply)
        self.assertEqual(reply.text, "Hallo Welt")
        self.assertEqual(reply.stop_reason, "end_turn")
        self.assertEqual(reply.tool_calls, [])
        self.assertEqual(reply.usage, {"input_tokens": 12, "output_tokens": 7})

        self.assertEqual(calls["init"], [{"api_key": "k1", "timeout": 5, "max_retries": 0}])
        self.assertEqual(calls["create"][0]["model"], "m1")
        self.assertEqual(calls["create"][0]["max_tokens"], 100)
        self.assertNotIn("system", calls["create"][0])
        self.assertNotIn("tools", calls["create"][0])

    def test_client_per_call(self):
        sdk, calls=fake_sdk(response(_block(type="text", text="x")))
        client=ClaudeClient("k1", "m1", 100, sdk=sdk)
        client.chat([{"role": "user", "content": "a"}])
        client.chat([{"role": "user", "content": "b"}])
        self.assertEqual(len(calls["init"]), 2)

    def test_system_with_cache_control(self):
        sdk, calls=fake_sdk(response(_block(type="text", text="x")))
        ClaudeClient("k1", "m1", 100, sdk=sdk).chat([{"role": "user", "content": "a"}], system="Sei kurz")
        self.assertEqual(calls["create"][0]["system"],
            [{"type": "text", "text": "Sei kurz", "cache_control": {"type": "ephemeral"}}])

    def test_tool_use(self):
        tools=[{"name": "get_temp", "description": "Temperatur", "input_schema": {"type": "object"}}]
        sdk, calls=fake_sdk(response(
            _block(type="text", text="Ich schaue nach."),
            _block(type="tool_use", id="tu_1", name="get_temp", input={"room": "Bad"}),
            _block(type="thinking", thinking="ignored"),
            stop_reason="tool_use"))
        reply=ClaudeClient("k1", "m1", 100, sdk=sdk).chat([{"role": "user", "content": "a"}], tools=tools)

        self.assertEqual(calls["create"][0]["tools"], tools)
        self.assertEqual(reply.stop_reason, "tool_use")
        self.assertEqual(len(reply.tool_calls), 1)
        call=reply.tool_calls[0]
        self.assertIsInstance(call, ToolCall)
        self.assertEqual((call.id, call.name, call.input), ("tu_1", "get_temp", {"room": "Bad"}))

        self.assertEqual(call.result("21 Grad"),
            {"type": "tool_result", "tool_use_id": "tu_1", "content": "21 Grad", "is_error": False})
        self.assertEqual(call.error("kaputt"),
            {"type": "tool_result", "tool_use_id": "tu_1", "content": "kaputt", "is_error": True})

        message=reply.as_message()
        self.assertEqual(json.loads(json.dumps(message)), message)
        self.assertEqual(message, {"role": "assistant", "content": [
            {"type": "text", "text": "Ich schaue nach."},
            {"type": "tool_use", "id": "tu_1", "name": "get_temp", "input": {"room": "Bad"}},
        ]})

    def test_missing_key_or_model(self):
        sdk, calls=fake_sdk(response())
        with self.assertRaisesRegex(AiError, "ai.api_key not set"):
            ClaudeClient("", "m1", 100, sdk=sdk)
        with self.assertRaisesRegex(AiError, "ai.model not set"):
            ClaudeClient("k1", "", 100, sdk=sdk)

    def _error_for(self, error):
        sdk, calls=fake_sdk(error=error)
        with self.assertRaises(AiError) as cm:
            ClaudeClient("geheim", "m1", 100, sdk=sdk).chat([{"role": "user", "content": "a"}])
        self.assertNotIn("geheim", str(cm.exception))
        return cm.exception

    def test_error_mapping(self):
        self.assertIsInstance(self._error_for(FakeTimeoutError()), AiTimeout)
        self.assertIsInstance(self._error_for(FakeConnectionError()), AiUnavailable)
        for status in [429, 503, 529]:
            self.assertIsInstance(self._error_for(FakeStatusError(status)), AiUnavailable)
        for status in [400, 401, 403, 404, 500]:
            err=self._error_for(FakeStatusError(status))
            self.assertIs(type(err), AiError)
        self.assertIs(type(self._error_for(ValueError("x"))), AiError)

    def test_error_classes(self):
        self.assertTrue(issubclass(AiTimeout, AiError))
        self.assertTrue(issubclass(AiUnavailable, AiError))
        self.assertFalse(issubclass(AiTimeout, AiUnavailable))


try:
    import anthropic
    import httpx2
except ImportError:
    anthropic=None


@unittest.skipIf(anthropic is None, "package anthropic not installed")
class TestRealSdkErrors(unittest.TestCase):
    def setUp(self):
        self.request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")

    def _map(self, err):
        return ClaudeClient("k", "m", 1, sdk=anthropic)._map_error(anthropic, err)

    def _status(self, cls, status):
        return cls("x", response=httpx2.Response(status, request=self.request), body=None)

    def test_mapping(self):
        self.assertIsInstance(self._map(anthropic.APITimeoutError(request=self.request)), AiTimeout)
        self.assertIsInstance(self._map(anthropic.APIConnectionError(request=self.request)), AiUnavailable)
        self.assertIsInstance(self._map(self._status(anthropic.RateLimitError, 429)), AiUnavailable)
        self.assertIsInstance(self._map(self._status(anthropic.APIStatusError, 529)), AiUnavailable)
        self.assertIs(type(self._map(self._status(anthropic.AuthenticationError, 401))), AiError)
        self.assertIs(type(self._map(self._status(anthropic.BadRequestError, 400))), AiError)


if __name__=='__main__':
    unittest.main()
