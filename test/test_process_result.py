import datetime
import json
import os
import sys
import tempfile
import time
import unittest

from flask import g

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.exceptions import RestApiNotFound, RestApiBadRequest, RestApiNotAllowed
from core.fetchsqlparser import FetchSqlParser
from core.plugin import Plugin, ASYNC_KEY
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi
import api_process_get_result
import api_mcp_async_actions

#
# Job id ($async) and result of async actions (docs/process-result.md, 9).
# Test actions tpr_* with handlers in api_event_handler, removed after each test.
# Non-admin caller: user 'mcp' (id 101) from install/db/basedata.sql.
#
PLUGIN_CODE="""
import datetime
import decimal

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    mode=params['input'].get('mode', 'ok')
    if mode=='bad':
        raise api.errors.BadRequest("Eingabe falsch: mode")
    if mode=='notfound':
        raise api.errors.NotFound("Sensor 4711 nicht gefunden")
    if mode=='notallowed':
        raise api.errors.NotAllowed("keine Berechtigung fuer Sensor 4711")
    if mode=='crash':
        params['output']['partial']=True
        raise ValueError("interner Fehler mit Details")
    params['output']['answer']=42
    params['output']['when']=datetime.datetime(2026, 12, 13, 10, 0, 0)
    params['output']['amount']=decimal.Decimal('12.50')
"""

SYNC_CODE="""
def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    if params['input'].get('mode')=='bad':
        raise api.errors.BadRequest("synchron falsch")
    params['output']['sync']="yes"
"""

MODULE="test_process_result_module"
SYNC_MODULE="test_process_result_sync"
MCP_USER_ID=101
HANDLER_BASE=900501
MCP_TOOL_NAME="tpr_tool_thread"
# action -> [(module, type, run_async, run_queue)]
HANDLERS={
    "tpr_queue": [(MODULE, 'before', -1, -1)],
    "tpr_thread": [(MODULE, 'before', -1, 0)],
    "tpr_mixed": [(SYNC_MODULE, 'before', 0, 0), (MODULE, 'after', -1, 0)],
    "tpr_sync": [(SYNC_MODULE, 'before', 0, 0)],
}
WAIT_SECONDS=15


def _get_result(context, process_id):
    # new snapshot like a new request (the test keeps its contexts open, REPEATABLE READ)
    context.commit()
    params={"input": {"process_id": process_id}, "output": {}}
    proxy=ContextProxy(context)
    api_process_get_result.execute(proxy, None, params, PluginApi(context, proxy, {}, "api_process_get_result"))
    return params['output']


class TestProcessResult(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._dir=tempfile.TemporaryDirectory()
        for name, code in ((MODULE, PLUGIN_CODE), (SYNC_MODULE, SYNC_CODE)):
            with open(os.path.join(cls._dir.name, f"{name}.py"), "w") as f:
                f.write(code)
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
        for action, handlers in HANDLERS.items():
            for module, type, run_async, run_queue in handlers:
                exec_raw_sql(self.context, """INSERT INTO api_event_handler
                    (id,plugin_module_name,publisher,event,type,sorting,run_async,run_queue)
                    VALUES (%s,%s,%s,'execute',%s,10,%s,%s)""", [id, module, action, type, run_async, run_queue], 0, False)
                id+=1
        self.context.commit()

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        for context in (self.mcp_context, self.context):
            AppInfo.save_context(context, True)
            AppInfo.logoff(context)

    def _cleanup(self):
        ids=list(range(HANDLER_BASE, HANDLER_BASE+10))
        marks=','.join(['%s']*len(ids))
        exec_raw_sql(self.context, f"DELETE FROM api_process_log WHERE event_handler_id IN ({marks})", ids, 0, False)
        exec_raw_sql(self.context, f"DELETE FROM api_event_handler WHERE id IN ({marks})", ids, 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_mcp_tool WHERE name=%s", [MCP_TOOL_NAME], 0, False)

    def _log(self, process_id):
        self.context.commit()   # new snapshot, the thread writes with its own connection
        return exec_raw_sql(self.context, """SELECT status_id,user_id,output_msg,public_error_text,error_text
            FROM api_process_log WHERE id=%s""", [process_id], 1, False)

    def _logs_of(self, action):
        self.context.commit()
        return exec_raw_sql(self.context, """SELECT l.id,l.user_id,l.output_msg,l.public_error_text,h.run_async
            FROM api_process_log l INNER JOIN api_event_handler h ON h.id=l.event_handler_id
            WHERE h.publisher=%s""", [action], 0, False)

    def _wait(self, process_id):
        end=time.time()+WAIT_SECONDS
        while time.time()<end:
            row=self._log(process_id)
            if row!=None and row['status_id']>=10:
                return row
            time.sleep(0.1)
        self.fail(f"process {process_id} did not finish")

    def _run_queue(self, process_id):
        # like TaskQueueWorker.run_waiting_tasks in timerservice.py, only for this entry
        self.context.commit()
        row=exec_raw_sql(self.context, "SELECT request_msg FROM api_process_log WHERE id=%s", [process_id], 1, False)
        exec_raw_sql(self.context, "UPDATE api_process_log SET status_id=5 WHERE id=%s", [process_id], 0, False)
        self.context.commit()
        self.assertEqual(_get_result(self.mcp_context, process_id)['status'], "running")
        plugin=Plugin(self.context, "tpr_queue", "execute", process_id=process_id)
        plugin.execute('before', json.loads(row['request_msg']))
        return self._wait(process_id)

    # ------------------------------------------------------------------ $async

    def test_queue(self):
        output=Plugin.execute_action(self.mcp_context, "tpr_queue", {})
        self.assertEqual(len(output[ASYNC_KEY]), 1)
        job=output[ASYNC_KEY][0]
        self.assertEqual(job['mode'], "queue")
        self.assertEqual(job['handler'], MODULE)
        self.assertEqual(list(output.keys()), [ASYNC_KEY])

        row=self._log(job['process_id'])
        self.assertEqual(row['status_id'], 0)
        self.assertEqual(row['user_id'], MCP_USER_ID)
        self.assertEqual(_get_result(self.mcp_context, job['process_id']),
            {"process_id": job['process_id'], "status": "waiting", "output": None, "error_text": None})

        row=self._run_queue(job['process_id'])
        self.assertEqual(row['status_id'], 10)
        self.assertEqual(row['user_id'], MCP_USER_ID)
        result=_get_result(self.mcp_context, job['process_id'])
        self.assertEqual(result['status'], "done")
        # json_serial: date and Decimal as text
        self.assertEqual(result['output'], {"answer": 42, "when": "2026-12-13T10:00:00", "amount": "12.50"})

    def test_thread(self):
        output=Plugin.execute_action(self.mcp_context, "tpr_thread", {})
        job=output[ASYNC_KEY][0]
        self.assertEqual(job['mode'], "thread")
        row=self._wait(job['process_id'])
        self.assertEqual(row['status_id'], 10)
        self.assertNotIn(ASYNC_KEY, json.loads(row['output_msg']))
        result=_get_result(self.mcp_context, job['process_id'])
        self.assertEqual(result['status'], "done")
        self.assertEqual(result['output']['answer'], 42)
        self.assertIsNone(result['error_text'])

    def test_mixed(self):
        output=Plugin.execute_action(self.mcp_context, "tpr_mixed", {})
        self.assertEqual(output['sync'], "yes")
        self.assertEqual([j['mode'] for j in output[ASYNC_KEY]], ["thread"])
        self._wait(output[ASYNC_KEY][0]['process_id'])

        logs={row['run_async']: row for row in self._logs_of("tpr_mixed")}
        self.assertEqual(logs[0]['user_id'], None)
        self.assertEqual(logs[0]['output_msg'], None)
        self.assertEqual(logs[-1]['user_id'], MCP_USER_ID)

    def test_sync_only(self):
        output=Plugin.execute_action(self.mcp_context, "tpr_sync", {})
        self.assertEqual(output, {"sync": "yes"})
        rows=self._logs_of("tpr_sync")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['user_id'], rows[0]['output_msg'], rows[0]['public_error_text']), (None, None, None))

        # a sync entry has no user_id: not found
        with self.assertRaises(RestApiNotFound):
            _get_result(self.context, rows[0]['id'])

    def test_sync_error(self):
        with self.assertRaises(RestApiBadRequest):
            Plugin.execute_action(self.mcp_context, "tpr_sync", {"mode": "bad"})
        rows=self._logs_of("tpr_sync")
        self.assertEqual(rows[0]['public_error_text'], None)

    # ------------------------------------------------------------------ errors

    def test_thread_other_exception(self):
        job=Plugin.execute_action(self.mcp_context, "tpr_thread", {"mode": "crash"})[ASYNC_KEY][0]
        row=self._wait(job['process_id'])
        self.assertEqual(row['status_id'], 20)
        self.assertIsNone(row['public_error_text'])
        # output written before the error is kept
        self.assertEqual(json.loads(row['output_msg']), {"partial": True})

        result=_get_result(self.mcp_context, job['process_id'])
        self.assertEqual(result['status'], "error")
        self.assertEqual(result['error_text'], api_process_get_result.GENERIC_ERROR)
        self.assertIn("interner Fehler mit Details", _get_result(self.context, job['process_id'])['error_text'])

    def test_thread_public_errors(self):
        for mode, text in (("bad", "Eingabe falsch: mode"), ("notfound", "Sensor 4711 nicht gefunden"),
                ("notallowed", "keine Berechtigung fuer Sensor 4711")):
            job=Plugin.execute_action(self.mcp_context, "tpr_thread", {"mode": mode})[ASYNC_KEY][0]
            row=self._wait(job['process_id'])
            self.assertEqual(row['public_error_text'], text)
            result=_get_result(self.mcp_context, job['process_id'])
            self.assertEqual((result['status'], result['error_text']), ("error", text))

    def test_queue_public_error(self):
        job=Plugin.execute_action(self.mcp_context, "tpr_queue", {"mode": "notfound"})[ASYNC_KEY][0]
        row=self._run_queue(job['process_id'])
        self.assertEqual(row['status_id'], 20)
        self.assertEqual(row['public_error_text'], "Sensor 4711 nicht gefunden")
        self.assertEqual(_get_result(self.mcp_context, job['process_id'])['error_text'], "Sensor 4711 nicht gefunden")

    # ------------------------------------------------------------------ api_process_get_result

    def test_get_result_permissions(self):
        job=Plugin.execute_action(self.context, "tpr_thread", {})[ASYNC_KEY][0]
        self._wait(job['process_id'])

        # started by root: mcp may not read it, root (admin) may
        with self.assertRaises(RestApiNotFound):
            _get_result(self.mcp_context, job['process_id'])
        self.assertEqual(_get_result(self.context, job['process_id'])['status'], "done")

        job=Plugin.execute_action(self.mcp_context, "tpr_thread", {})[ASYNC_KEY][0]
        self._wait(job['process_id'])
        self.assertEqual(_get_result(self.context, job['process_id'])['status'], "done")

        with self.assertRaises(RestApiNotFound):
            _get_result(self.mcp_context, "00000000-0000-0000-0000-000000000000")
        with self.assertRaises(RestApiBadRequest):
            _get_result(self.mcp_context, "")

    def test_get_result_matches_mcp_schema(self):
        # the MCP tool api_process_get_result from basedata.sql: output_schema fits every status
        import jsonschema
        row=exec_raw_sql(self.context, "SELECT input_schema,output_schema FROM api_mcp_tool WHERE name='api_process_get_result'",
            [], 1, False)
        self.assertIsNotNone(row, "MCP tool api_process_get_result missing - run install/db/basedata.sql")
        schema=json.loads(row['output_schema'])
        jsonschema.Draft202012Validator.check_schema(schema)

        job=Plugin.execute_action(self.mcp_context, "tpr_queue", {})[ASYNC_KEY][0]
        jsonschema.validate({"process_id": job['process_id']}, json.loads(row['input_schema']))
        jsonschema.validate(_get_result(self.mcp_context, job['process_id']), schema)
        self._run_queue(job['process_id'])
        jsonschema.validate(_get_result(self.mcp_context, job['process_id']), schema)

        job=Plugin.execute_action(self.mcp_context, "tpr_thread", {"mode": "crash"})[ASYNC_KEY][0]
        self._wait(job['process_id'])
        jsonschema.validate(_get_result(self.mcp_context, job['process_id']), schema)

    # ------------------------------------------------------------------ all ways to call an action

    def test_api_action_call(self):
        proxy=ContextProxy(self.mcp_context)
        api=PluginApi(self.mcp_context, proxy, {"process_id": None}, "test")
        output=api.action.call("tpr_thread", {})
        self.assertEqual(output[ASYNC_KEY][0]['mode'], "thread")
        self._wait(output[ASYNC_KEY][0]['process_id'])

    def test_http(self):
        from api.action import get_endpoint
        AppInfo.get_api().add_resource(get_endpoint(), "/v1.0/action/<action>")
        context=self.mcp_context
        @AppInfo.get_app().before_request
        def before_request():
            g.context=context

        api=PluginApi(self.context, ContextProxy(self.context), {"process_id": None}, "test")
        api.endpoint.register("/tpr/v1.0/run", "tpr_thread", methods=['POST'])
        client=AppInfo.get_app().test_client()

        for url in ("/api/v1.0/action/tpr_thread", "/tpr/v1.0/run"):
            response=client.post(url, json={})
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            job=response.get_json()[ASYNC_KEY][0]
            self.assertEqual(job['mode'], "thread")
            self._wait(job['process_id'])
            self.assertEqual(_get_result(self.mcp_context, job['process_id'])['status'], "done")

    # ------------------------------------------------------------------ api_mcp_async_actions

    def test_mcp_async_actions(self):
        exec_raw_sql(self.context, """INSERT INTO api_mcp_tool(name,description,action,input_schema,is_read_only)
            VALUES (%s,'Test','tpr_thread','{}',-1)""", [MCP_TOOL_NAME], 0, False)
        exec_raw_sql(self.context, """INSERT INTO api_mcp_tool(name,description,action,input_schema,is_read_only)
            VALUES (%s,'Test','tpr_sync','{}',-1)""", [MCP_TOOL_NAME+"_sync"], 0, False)
        try:
            self.context.commit()
            params={"input": {}, "output": {}}
            proxy=ContextProxy(self.mcp_context)
            api_mcp_async_actions.execute(proxy, None, params, PluginApi(self.mcp_context, proxy, {}, "api_mcp_async_actions"))
            self.assertIn("tpr_thread", params['output']['actions'])
            self.assertNotIn("tpr_sync", params['output']['actions'])
            # tpr_queue has an async handler but no MCP tool
            self.assertNotIn("tpr_queue", params['output']['actions'])
        finally:
            exec_raw_sql(self.context, "DELETE FROM api_mcp_tool WHERE name=%s", [MCP_TOOL_NAME+"_sync"], 0, False)


if __name__ == '__main__':
    unittest.main()
