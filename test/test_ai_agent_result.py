import unittest

from core.sql import exec_raw_sql
import test_ai_agent
from test_ai_agent import FakeClient, _reply

#
# Result of the latest run at the agent (api_ai_agent.last_status, last_answer,
# last_answer_on, last_process_id): kept until the next run, also when the run
# fails (docs/plugins.md, "KI-Agenten"). Uses the setup of test_ai_agent.
#


class TestAiAgentResult(test_ai_agent.TestAiAgent):
    def _last(self, name):
        self.context.commit()
        return exec_raw_sql(self.context, """SELECT last_status,last_answer,last_answer_on,last_process_id
            FROM api_ai_agent WHERE name=%s""", [name], 1, False)

    def test_result_saved(self):
        self._agent("tag_result")
        answer="Alle Sensoren in Ordnung.\n\n- Zeile mit \"Anführungszeichen\" & <Zeichen>\n- Ümläute"
        FakeClient.script=[_reply("end_turn", answer)]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_result"})

        last=self._last("tag_result")
        self.assertEqual(last['last_status'], "done")
        self.assertEqual(last['last_answer'], answer)
        self.assertEqual(last['last_process_id'], process_id)
        self.assertIsNotNone(last['last_answer_on'])

    def test_result_kept_without_process_log(self):
        self._agent("tag_keep")
        FakeClient.script=[_reply("end_turn", "Ergebnis bleibt")]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_keep"})
        exec_raw_sql(self.context, "DELETE FROM api_process_log WHERE id=%s", [process_id], 0, False)
        self.assertEqual(self._last("tag_keep")['last_answer'], "Ergebnis bleibt")

    def test_next_run_replaces_result(self):
        self._agent("tag_next")
        FakeClient.script=[_reply("end_turn", "erster Lauf")]
        self._run_agent(self.mcp_context, {"agent": "tag_next"})
        FakeClient.script=[_reply("end_turn", "zweiter Lauf")]
        second=self._run_agent(self.mcp_context, {"agent": "tag_next"})

        last=self._last("tag_next")
        self.assertEqual((last['last_status'], last['last_answer'], last['last_process_id']),
            ("done", "zweiter Lauf", second))

    def test_error_replaces_result(self):
        self._agent("tag_fail", max_steps=1, tools=[self.read_tool])
        FakeClient.script=[_reply("end_turn", "alles gut")]
        self._run_agent(self.mcp_context, {"agent": "tag_fail"})

        FakeClient.script=[_reply("tool_use", tool_calls=[("tag_tool_read", {"room": "Bad"})])]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_fail"})

        last=self._last("tag_fail")
        self.assertEqual(last['last_status'], "error")
        self.assertIn("zu viele Schritte", last['last_answer'])
        self.assertEqual(last['last_process_id'], process_id)

    def test_not_allowed_caller_leaves_result(self):
        # a caller who may not start the agent does not touch its result
        root_id=exec_raw_sql(self.context, "SELECT id FROM api_user WHERE username='root'", [], 1, False)['id']
        self._agent("tag_foreign", owner=root_id)
        exec_raw_sql(self.context, "UPDATE api_ai_agent SET last_status='done',last_answer='alt' WHERE name='tag_foreign'", [], 0, False)
        self.context.commit()
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_foreign"})

        self.assertEqual(self._result(self.mcp_context, process_id)['status'], "error")
        last=self._last("tag_foreign")
        self.assertEqual((last['last_status'], last['last_answer'], last['last_process_id']), ("done", "alt", None))
        self.assertEqual(FakeClient.calls, [])


def load_tests(loader, tests, pattern):
    # only the tests of this module, not the inherited ones of TestAiAgent
    names=[name for name in TestAiAgentResult.__dict__ if name.startswith("test_")]
    return unittest.TestSuite(TestAiAgentResult(name) for name in sorted(names))


if __name__=='__main__':
    unittest.main()
