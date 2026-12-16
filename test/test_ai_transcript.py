import json
import os
import sys
import tempfile
import time
import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.exceptions import RestApiNotFound
from core.fetchsqlparser import FetchSqlParser
from core.plugin import Plugin, ProcessTools, ASYNC_KEY
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi
import api_process_get_result

#
# Transcript of an agent run (api_process_log.ai_transcript, docs/ai-agent.md, 4.10):
# ProcessTools.set_process_transcript writes it, api_process_get_result returns it
# as 'transcript' to the caller and admins.
# Test actions tat_* with handlers in api_event_handler, removed after each test.
# Non-admin caller: user 'mcp' (id 101) from install/db/basedata.sql.
#
MODULE="test_ai_transcript_module"
PLUGIN_CODE="""
from core.plugin import ProcessTools

def config():
    return {"raise_exception": True}

# writes the transcript like an agent after every round, then ends as asked
def execute(context, plugin_context, params, api):
    for round in range(1, 3):
        ProcessTools.set_process_transcript(None, plugin_context, {"task": "Test", "rounds": [{"no": n} for n in range(1, round+1)]})
    if params['input'].get('mode')=='crash':
        raise ValueError("abgebrochen nach Runde 2")
    params['output']['answer']="fertig"
"""

MCP_USER_ID=101
HANDLER_BASE=900601
# action -> (run_async, run_queue)
HANDLERS={
    "tat_queue": (-1, -1),
    "tat_thread": (-1, 0),
}
WAIT_SECONDS=15
TRANSCRIPT={
    "task": "Prüfe die Sensoren",
    "context_files": ["ai/CLAUDE.md"],
    "rounds": [
        {"reply": "Ich lese die Sensoren.", "stop_reason": "tool_use",
            "tool_calls": [{"name": "query_records", "input": {"table": "iot_sensor"}, "output": {"records": [], "truncated": False}}],
            "tokens": {"input": 1200, "output": 80}},
        {"reply": "Alles in Ordnung.", "stop_reason": "end_turn", "tokens": {"input": 1400, "output": 20}},
    ],
    "tokens": {"input": 2600, "output": 100},
    "duration_sec": 4.2,
}


def _get_result(context, process_id):
    # new snapshot like a new request
    context.commit()
    params={"input": {"process_id": process_id}, "output": {}}
    proxy=ContextProxy(context)
    api_process_get_result.execute(proxy, None, params, PluginApi(context, proxy, {}, "api_process_get_result"))
    return params['output']


class TestAiTranscript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._dir=tempfile.TemporaryDirectory()
        with open(os.path.join(cls._dir.name, f"{MODULE}.py"), "w") as f:
            f.write(PLUGIN_CODE)
        sys.path.insert(0, cls._dir.name)

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(cls._dir.name)
        cls._dir.cleanup()

    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        parser=FetchSqlParser(f"SELECT password FROM api_user WHERE id={MCP_USER_ID}", self.context)
        rs=DatabaseServices.exec(parser, self.context, run_as_system=True, fetch_mode=1)
        self.assertIsNotNone(rs.get_result(), "user 'mcp' (id 101) missing - run install/db/basedata.sql")
        session_id=AppInfo.login("mcp", rs.get_result()['password'])
        self.mcp_context=AppInfo.create_context(session_id)

        self._cleanup()
        id=HANDLER_BASE
        for action, (run_async, run_queue) in HANDLERS.items():
            exec_raw_sql(self.context, """INSERT INTO api_event_handler
                (id,plugin_module_name,publisher,event,type,sorting,run_async,run_queue)
                VALUES (%s,%s,%s,'execute','before',10,%s,%s)""", [id, MODULE, action, run_async, run_queue], 0, False)
            id+=1
        self.context.commit()

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        for context in (self.mcp_context, self.context):
            AppInfo.save_context(context, True)
            AppInfo.logoff(context)

    def _cleanup(self):
        ids=list(range(HANDLER_BASE, HANDLER_BASE+len(HANDLERS)))
        marks=','.join(['%s']*len(ids))
        exec_raw_sql(self.context, f"DELETE FROM api_process_log WHERE event_handler_id IN ({marks})", ids, 0, False)
        exec_raw_sql(self.context, f"DELETE FROM api_event_handler WHERE id IN ({marks})", ids, 0, False)

    def _transcript(self, process_id):
        self.context.commit()
        row=exec_raw_sql(self.context, "SELECT ai_transcript FROM api_process_log WHERE id=%s", [process_id], 1, False)
        return row['ai_transcript']

    def _wait(self, process_id):
        end=time.time()+WAIT_SECONDS
        while time.time()<end:
            self.context.commit()
            row=exec_raw_sql(self.context, "SELECT status_id FROM api_process_log WHERE id=%s", [process_id], 1, False)
            if row!=None and row['status_id']>=10:
                return
            time.sleep(0.1)
        self.fail(f"process {process_id} did not finish")

    def _queued_job(self, context):
        return Plugin.execute_action(context, "tat_queue", {})[ASYNC_KEY][0]['process_id']

    # ------------------------------------------------------------------ ProcessTools.set_process_transcript

    def test_set_transcript(self):
        process_id=self._queued_job(self.mcp_context)
        self.assertIsNone(self._transcript(process_id))

        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, TRANSCRIPT)
        self.assertEqual(json.loads(self._transcript(process_id)), TRANSCRIPT)

        # replaced as a whole, not merged
        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, [{"round": 1}])
        self.assertEqual(json.loads(self._transcript(process_id)), [{"round": 1}])

        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, None)
        self.assertIsNone(self._transcript(process_id))

    def test_set_transcript_kept_on_rollback(self):
        # own connection: written at once and kept when the run's transaction is rolled back
        process_id=self._queued_job(self.mcp_context)
        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, TRANSCRIPT)
        self.context.get_connection().rollback()
        self.assertEqual(json.loads(self._transcript(process_id)), TRANSCRIPT)

    def test_set_transcript_json_serial(self):
        import datetime
        import decimal
        process_id=self._queued_job(self.mcp_context)
        ProcessTools.set_process_transcript(self.context, {"process_id": process_id},
            {"when": datetime.datetime(2026, 12, 16, 9, 30, 0), "amount": decimal.Decimal('1.50')})
        self.assertEqual(json.loads(self._transcript(process_id)), {"when": "2026-12-16T09:30:00", "amount": "1.50"})

    def test_set_transcript_unknown_process(self):
        # nothing to update, no error
        ProcessTools.set_process_transcript(self.context, {"process_id": "00000000-0000-0000-0000-000000000000"}, TRANSCRIPT)

    # ------------------------------------------------------------------ api_process_get_result

    def test_get_result_without_transcript(self):
        # runs without transcript keep their output unchanged
        process_id=self._queued_job(self.mcp_context)
        result=_get_result(self.mcp_context, process_id)
        self.assertEqual(sorted(result.keys()), ["error_text", "output", "process_id", "status"])

    def test_get_result_with_transcript(self):
        process_id=self._queued_job(self.mcp_context)
        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, TRANSCRIPT)

        # the caller and an admin get it
        self.assertEqual(_get_result(self.mcp_context, process_id)['transcript'], TRANSCRIPT)
        self.assertEqual(_get_result(self.context, process_id)['transcript'], TRANSCRIPT)

    def test_get_result_transcript_other_user(self):
        # started by root: mcp gets NotFound, not the transcript
        process_id=self._queued_job(self.context)
        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, TRANSCRIPT)
        with self.assertRaises(RestApiNotFound):
            _get_result(self.mcp_context, process_id)
        self.assertEqual(_get_result(self.context, process_id)['transcript'], TRANSCRIPT)

    def test_get_result_transcript_while_running(self):
        # visible before the run ends
        process_id=self._queued_job(self.mcp_context)
        exec_raw_sql(self.context, "UPDATE api_process_log SET status_id=5 WHERE id=%s", [process_id], 0, False)
        self.context.commit()
        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, {"rounds": [{"no": 1}]})
        result=_get_result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "running")
        self.assertEqual(result['transcript'], {"rounds": [{"no": 1}]})

    def test_thread_run(self):
        process_id=Plugin.execute_action(self.mcp_context, "tat_thread", {})[ASYNC_KEY][0]['process_id']
        self._wait(process_id)
        result=_get_result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "done")
        self.assertEqual(result['output'], {"answer": "fertig"})
        self.assertEqual(result['transcript'], {"task": "Test", "rounds": [{"no": 1}, {"no": 2}]})

    def test_thread_run_crash(self):
        # an aborted run shows how far it came
        process_id=Plugin.execute_action(self.mcp_context, "tat_thread", {"mode": "crash"})[ASYNC_KEY][0]['process_id']
        self._wait(process_id)
        result=_get_result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "error")
        self.assertEqual(result['transcript'], {"task": "Test", "rounds": [{"no": 1}, {"no": 2}]})

    def test_get_result_matches_mcp_schema(self):
        # output_schema of the MCP tool from basedata.sql knows 'transcript'
        import jsonschema
        row=exec_raw_sql(self.context, "SELECT output_schema FROM api_mcp_tool WHERE name='api_process_get_result'", [], 1, False)
        self.assertIsNotNone(row, "MCP tool api_process_get_result missing - run install/db/basedata.sql")
        schema=json.loads(row['output_schema'])
        self.assertIn("transcript", schema['properties'], "run install/db/basedata.sql")
        self.assertNotIn("transcript", schema['required'])

        process_id=self._queued_job(self.mcp_context)
        jsonschema.validate(_get_result(self.mcp_context, process_id), schema)
        ProcessTools.set_process_transcript(self.context, {"process_id": process_id}, TRANSCRIPT)
        jsonschema.validate(_get_result(self.mcp_context, process_id), schema)


if __name__ == '__main__':
    unittest.main()
