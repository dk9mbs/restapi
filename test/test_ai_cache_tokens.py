import types
import unittest
from unittest import mock

from core.exceptions import AiError, AiTimeout, AiUnavailable, RestApiBadRequest
from services.ai_client import ChatReply, ClaudeClient, _usage_to_dict
import api_lib_ai_agent

#
# Token counts with the prompt cache (docs/ai-agent.md, 9): the API leaves the
# cached tokens out of input_tokens, so the client passes them on and the agent
# adds them to tokens_in. No DB, no network.
#


def _sdk_usage(**kwargs):
    values={"input_tokens": 12, "output_tokens": 7}
    values.update(kwargs)
    return types.SimpleNamespace(**values)


def _fake_sdk(usage):
    class Messages:
        def create(self, **kwargs):
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="ok")],
                stop_reason="end_turn", usage=usage)

    class Anthropic:
        def __init__(self, **kwargs):
            self.messages=Messages()

    class Error(Exception):
        pass

    return types.SimpleNamespace(Anthropic=Anthropic, APIConnectionError=Error,
        APITimeoutError=Error, APIStatusError=Error)


class TestClientUsage(unittest.TestCase):
    def test_usage_without_cache(self):
        self.assertEqual(_usage_to_dict(_sdk_usage()), {"input_tokens": 12, "output_tokens": 7})

    def test_usage_with_cache(self):
        usage=_sdk_usage(cache_creation_input_tokens=3000, cache_read_input_tokens=200)
        self.assertEqual(_usage_to_dict(usage), {"input_tokens": 12, "output_tokens": 7,
            "cache_creation_input_tokens": 3000, "cache_read_input_tokens": 200})

    def test_usage_cache_zero_or_none_left_out(self):
        usage=_sdk_usage(cache_creation_input_tokens=0, cache_read_input_tokens=None)
        self.assertEqual(_usage_to_dict(usage), {"input_tokens": 12, "output_tokens": 7})

    def test_usage_cache_not_int_left_out(self):
        # e.g. a MagicMock in a test, or a future type of the SDK
        usage=_sdk_usage(cache_creation_input_tokens=mock.MagicMock(), cache_read_input_tokens="5")
        self.assertEqual(_usage_to_dict(usage), {"input_tokens": 12, "output_tokens": 7})

    def test_chat_reply_has_cache_usage(self):
        sdk=_fake_sdk(_sdk_usage(cache_read_input_tokens=4096))
        reply=ClaudeClient("k", "m", 100, sdk=sdk).chat([{"role": "user", "content": "Hi"}], timeout=5)
        self.assertEqual(reply.usage, {"input_tokens": 12, "output_tokens": 7, "cache_read_input_tokens": 4096})


class TestAgentUsage(unittest.TestCase):
    def test_usage_sum(self):
        usage={"input_tokens": 425, "output_tokens": 27,
            "cache_creation_input_tokens": 5000, "cache_read_input_tokens": 100}
        self.assertEqual(api_lib_ai_agent._usage(usage), (5525, 27, 5000, 100))

    def test_usage_without_cache(self):
        self.assertEqual(api_lib_ai_agent._usage({"input_tokens": 10, "output_tokens": 2}), (10, 2, 0, 0))
        self.assertEqual(api_lib_ai_agent._usage({}), (0, 0, 0, 0))

    def test_tokens(self):
        self.assertEqual(api_lib_ai_agent._tokens(10, 2), {"input": 10, "output": 2})
        self.assertEqual(api_lib_ai_agent._tokens(10, 2, 0, 0), {"input": 10, "output": 2})
        self.assertEqual(api_lib_ai_agent._tokens(10, 2, 3, 0), {"input": 10, "output": 2, "cache_write": 3})
        self.assertEqual(api_lib_ai_agent._tokens(10, 2, 0, 4), {"input": 10, "output": 2, "cache_read": 4})


#
# run_steps with a fake api: two rounds, the first writes the cache, the second reads it.
#
class TestRunStepsCacheTokens(unittest.TestCase):
    def _api(self, replies):
        api=mock.MagicMock()
        api.errors=types.SimpleNamespace(AiError=AiError, AiTimeout=AiTimeout, AiUnavailable=AiUnavailable,
            BadRequest=RestApiBadRequest)
        api.ai.chat.side_effect=list(replies)
        self.saved=[]
        api.process.set_transcript.side_effect=lambda data: self.saved.append(
            {"tokens": dict(data['tokens']), "rounds": [dict(r['tokens']) for r in data['rounds']]})
        return api

    def _run(self):
        run=object.__new__(api_lib_ai_agent.Run)
        run.agent={"name": "cache_test"}
        run.max_steps=5
        run.max_run_sec=60
        run.max_retries=0
        run.max_result_bytes=1000
        run.timeout_sec=10
        run.tools={}
        run.system="System"
        run.messages=[{"role": "user", "content": "Tu was"}]
        run.started=api_lib_ai_agent.time.monotonic()
        run.steps=0
        run.tokens_in=0
        run.tokens_out=0
        run.tokens_cache_write=0
        run.tokens_cache_read=0
        run.transcript={"agent": "cache_test", "rounds": [], "status": "running"}
        return run

    def test_cache_tokens_counted(self):
        tool_use={"type": "tool_use", "id": "toolu_1", "name": "unknown_tool", "input": {}}
        replies=[
            ChatReply("tool_use", [tool_use], {"input_tokens": 425, "output_tokens": 27,
                "cache_creation_input_tokens": 5000}),
            ChatReply("end_turn", [{"type": "text", "text": "fertig"}], {"input_tokens": 600, "output_tokens": 40,
                "cache_read_input_tokens": 5000}),
        ]
        api=self._api(replies)
        run=self._run()

        self.assertEqual(api_lib_ai_agent.run_steps(api, run), "fertig")
        self.assertEqual((run.tokens_in, run.tokens_out), (425+5000+600+5000, 67))
        self.assertEqual((run.tokens_cache_write, run.tokens_cache_read), (5000, 5000))

        last=self.saved[-1]
        self.assertEqual(last['rounds'], [
            {"input": 5425, "output": 27, "cache_write": 5000},
            {"input": 5600, "output": 40, "cache_read": 5000}])
        self.assertEqual(last['tokens'], {"input": 11025, "output": 67, "cache_write": 5000, "cache_read": 5000})
        self.assertEqual(run.transcript['status'], "done")

    def test_without_cache_unchanged(self):
        replies=[ChatReply("end_turn", [{"type": "text", "text": "ok"}], {"input_tokens": 100, "output_tokens": 5})]
        api=self._api(replies)
        run=self._run()

        api_lib_ai_agent.run_steps(api, run)
        self.assertEqual(self.saved[-1], {"tokens": {"input": 100, "output": 5},
            "rounds": [{"input": 100, "output": 5}]})


if __name__=='__main__':
    unittest.main()
