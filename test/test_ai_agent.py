import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.exceptions import RestApiBadRequest, RestApiNotAllowed, RestApiNotFound, AiTimeout
from core.fetchxmlparser import FetchXmlParser
from core.plugin import Plugin, ASYNC_KEY
from core.sql import exec_raw_sql
from services import plugin_api
from services.ai_client import ChatReply
from services.database import DatabaseServices
from services.plugin_api import PluginApi
import api_ai_agent_validate
import api_lib_ai_agent
import api_process_get_result

#
# AI agents, first stage (docs/ai-agent.md, 4.8 and 4.9.0): api_ai_agent, the action
# api_ai_agent_execute, tools, context, run as caller (run_as_caller, call_on_behalf)
# and the minimum interval of agent schedules. The model is a script (FakeClient),
# no network and no ai.api_key needed.
# Test actions tag_*, agents tag_*, tools tag_*, removed after each test.
# Non-admin user: 'mcp' (id 101) from install/db/basedata.sql.
#
ACTION_CODE="""
calls=[]

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    calls.append({"action": plugin_context['publisher'], "user": context.get_username(), "input": dict(params['input'])})
    mode=params['input'].get('mode')
    if mode=='bad':
        raise api.errors.BadRequest("Sensor unbekannt")
    if mode=='crash':
        raise ValueError("interner Fehler")
    params['output']['rooms']=["Bad", "Keller"]
"""

MODULE="test_ai_agent_action"
HANDLER_BASE=900801
MCP_USER_ID=101
AGENT_ACTION="api_ai_agent_execute"
ASK_ACTION="api_ai_agent_ask"
WAIT_SECONDS=15
# action -> (run_async, run_queue, run_as_caller)
HANDLERS={
    "tag_read": (0, 0, 0),
    "tag_write": (0, 0, 0),
    "tag_thread": (-1, 0, 0),
    "tag_thread_caller": (-1, 0, -1),
}


def _reply(stop_reason, text="", tool_calls=(), tokens=(10, 2)):
    content=[]
    if text:
        content.append({"type": "text", "text": text})
    for i, (name, input) in enumerate(tool_calls):
        content.append({"type": "tool_use", "id": f"toolu_{i}", "name": name, "input": input})
    return ChatReply(stop_reason, content, {"input_tokens": tokens[0], "output_tokens": tokens[1]})


#
# Replaces ClaudeClient in services/plugin_api.py: answers from a script,
# records every call. An exception in the script is raised, a callable is
# called first (e.g. to move FakeTime on) and its result used.
#
class FakeClient:
    script=[]
    calls=[]

    def __init__(self, **kwargs):
        pass

    def chat(self, messages, system=None, tools=None, timeout=None):
        FakeClient.calls.append({"messages": json.loads(json.dumps(messages)), "system": system,
            "tools": tools, "timeout": timeout})
        item=FakeClient.script.pop(0)
        if callable(item):
            item=item()
        if isinstance(item, Exception):
            raise item
        return item


#
# Replaces the module time in api_lib_ai_agent: the clock only moves with advance()
#
class FakeTime:
    def __init__(self):
        self.now=1000.0

    def monotonic(self):
        return self.now

    def advance(self, seconds, item):
        self.now+=seconds
        return item


class TestAiAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._dir=tempfile.TemporaryDirectory()
        with open(os.path.join(cls._dir.name, f"{MODULE}.py"), "w") as f:
            f.write(ACTION_CODE)
        sys.path.insert(0, cls._dir.name)

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(cls._dir.name)
        sys.modules.pop(MODULE, None)
        cls._dir.cleanup()

    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        row=exec_raw_sql(self.context, "SELECT password FROM api_user WHERE id=%s", [MCP_USER_ID], 1, False)
        self.assertIsNotNone(row, "user 'mcp' (id 101) missing - run install/db/basedata.sql")
        session_id=AppInfo.login("mcp", row['password'])
        self.mcp_context=AppInfo.create_context(session_id)

        handler=exec_raw_sql(self.context, "SELECT id,run_as_caller FROM api_event_handler WHERE publisher=%s AND plugin_module_name='api_ai_agent'",
            [AGENT_ACTION], 1, False)
        self.assertIsNotNone(handler, "handler of api_ai_agent_execute missing - run install/db/basedata.sql")
        self.agent_handler_id=handler['id']

        self._cleanup()
        id=HANDLER_BASE
        for action, (run_async, run_queue, run_as_caller) in HANDLERS.items():
            exec_raw_sql(self.context, """INSERT INTO api_event_handler
                (id,plugin_module_name,publisher,event,type,sorting,run_async,run_queue,run_as_caller)
                VALUES (%s,%s,%s,'execute','before',10,%s,%s,%s)""", [id, MODULE, action, run_async, run_queue, run_as_caller], 0, False)
            id+=1
        self.read_tool=self._tool("tag_tool_read", "tag_read", read_only=-1,
            schema='{"type":"object","properties":{"room":{"type":"string"},"mode":{"type":"string"}},"required":["room"]}')
        self.write_tool=self._tool("tag_tool_write", "tag_write", read_only=0)
        self.context.commit()

        import test_ai_agent_action
        self.calls=test_ai_agent_action.calls
        self.calls.clear()
        FakeClient.script=[]
        FakeClient.calls=[]
        self._patch=mock.patch.object(plugin_api, 'ClaudeClient', FakeClient)
        self._patch.start()
        self.process_ids=[]

    def tearDown(self):
        self._patch.stop()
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
        for process_id in getattr(self, 'process_ids', []):
            exec_raw_sql(self.context, "DELETE FROM api_process_log WHERE id=%s", [process_id], 0, False)
        exec_raw_sql(self.context, """DELETE l FROM api_process_log l
            INNER JOIN api_event_handler h ON h.id=l.event_handler_id
            WHERE h.publisher=%s AND l.request_msg LIKE '%%"tag\\_%%'""", [ASK_ACTION], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_ai_agent WHERE name LIKE 'tag%%'", [], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_mcp_tool WHERE name LIKE 'tag%%'", [], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_schedule WHERE name LIKE 'tag%%'", [], 0, False)

    # ------------------------------------------------------------------ helpers

    def _tool(self, name, action, read_only=-1, agent_default=0, schema=None):
        exec_raw_sql(self.context, """INSERT INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default)
            VALUES (%s,%s,%s,%s,%s,%s)""", [name, f"Test-Tool {name}", action, schema, read_only, agent_default], 0, False)
        return exec_raw_sql(self.context, "SELECT id FROM api_mcp_tool WHERE name=%s", [name], 1, False)['id']

    def _agent(self, name, prompt="Prüfe die Räume.", owner=MCP_USER_ID, tools=(), max_steps=5,
            allow_write=0, is_action=-1, context=None, solution_id=1):
        exec_raw_sql(self.context, """INSERT INTO api_ai_agent(name,prompt,context,max_steps,allow_write,is_action,owner_id,solution_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", [name, prompt, context, max_steps, allow_write, is_action, owner, solution_id], 0, False)
        id=exec_raw_sql(self.context, "SELECT id FROM api_ai_agent WHERE name=%s", [name], 1, False)['id']
        for tool_id in tools:
            exec_raw_sql(self.context, "INSERT INTO api_ai_agent_tool(agent_id,tool_id) VALUES (%s,%s)", [id, tool_id], 0, False)
        self.context.commit()
        return id

    def _api(self, context, plugin_context=None):
        proxy=ContextProxy(context)
        return PluginApi(context, proxy, plugin_context or {"process_id": None}, "test_ai_agent")

    def _status(self, process_id):
        self.context.commit()
        return exec_raw_sql(self.context, "SELECT status_id FROM api_process_log WHERE id=%s", [process_id], 1, False)

    def _wait(self, process_id):
        end=time.time()+WAIT_SECONDS
        while time.time()<end:
            row=self._status(process_id)
            if row!=None and row['status_id']>=10:
                return
            time.sleep(0.1)
        self.fail(f"process {process_id} did not finish")

    def _result(self, context, process_id):
        context.commit()
        params={"input": {"process_id": process_id}, "output": {}}
        proxy=ContextProxy(context)
        api_process_get_result.execute(proxy, None, params, PluginApi(context, proxy, {}, "api_process_get_result"))
        return params['output']

    #
    # Starts the agent like a caller (queue entry) and runs the entry like the
    # timer service (TaskQueueWorker: as system, from request_msg)
    #
    def _run_agent(self, context, input):
        output=Plugin.execute_action(context, AGENT_ACTION, input)
        job=output[ASYNC_KEY][0]
        self.assertEqual(job['mode'], "queue")
        process_id=job['process_id']
        self.process_ids.append(process_id)

        self.context.commit()
        row=exec_raw_sql(self.context, "SELECT request_msg FROM api_process_log WHERE id=%s", [process_id], 1, False)
        exec_raw_sql(self.context, "UPDATE api_process_log SET status_id=5 WHERE id=%s", [process_id], 0, False)
        self.context.commit()
        credentials=AppInfo.system_credentials()
        system=AppInfo.create_context(AppInfo.login(credentials['username'], credentials['password']))
        try:
            Plugin(system, AGENT_ACTION, "execute", process_id=process_id).execute('before', json.loads(row['request_msg']))
        finally:
            AppInfo.save_context(system, True)
            AppInfo.logoff(system)
        self._wait(process_id)
        return process_id

    # ------------------------------------------------------------------ run of an agent

    def test_run_with_tool(self):
        self._agent("tag_watchdog", tools=[self.read_tool])
        FakeClient.script=[
            _reply("tool_use", "Ich prüfe das Bad.", [("tag_tool_read", {"room": "Bad"})], tokens=(100, 20)),
            _reply("end_turn", "Bad und Keller sind auffällig.", tokens=(150, 30)),
        ]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_watchdog", "question": "Was ist los?", "since": "1h"})

        result=self._result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "done")
        self.assertEqual(result['output'], {"answer": "Bad und Keller sind auffällig.", "steps": 2,
            "tokens_in": 250, "tokens_out": 50})

        # the tool ran once, as the owner (run_as_caller), not as system
        self.assertEqual(self.calls, [{"action": "tag_read", "user": "mcp", "input": {"room": "Bad"}}])

        # what the model got
        first=FakeClient.calls[0]
        self.assertIn("tag_tool_read", [t['name'] for t in first['tools']])
        self.assertNotIn("tag_tool_write", [t['name'] for t in first['tools']])
        task=first['messages'][0]['content']
        self.assertIn("<auftrag>\nPrüfe die Räume.\n</auftrag>", task)
        self.assertIn("<frage>\nWas ist los?\n</frage>", task)
        self.assertIn('"since": "1h"', task)
        self.assertNotIn('tag_watchdog', task)
        with open(os.path.join(os.path.dirname(plugin_api.AI_ROOT), "ai", "CLAUDE.md"), encoding="utf-8") as f:
            self.assertEqual(first['system'], f.read().rstrip('\n'))
        second=FakeClient.calls[1]['messages']
        self.assertEqual(second[1]['role'], "assistant")
        self.assertEqual(second[2]['content'][0]['tool_use_id'], "toolu_0")
        self.assertFalse(second[2]['content'][0]['is_error'])
        self.assertIn("Keller", second[2]['content'][0]['content'])

        transcript=result['transcript']
        self.assertEqual(transcript['status'], "done")
        self.assertEqual(transcript['agent'], "tag_watchdog")
        self.assertEqual(transcript['context_files'], ["fs:CLAUDE.md"])
        self.assertEqual([r['stop_reason'] for r in transcript['rounds']], ["tool_use", "end_turn"])
        self.assertEqual(transcript['rounds'][0]['tool_calls'],
            [{"name": "tag_tool_read", "input": {"room": "Bad"}, "output": {"rooms": ["Bad", "Keller"]}}])
        self.assertEqual(transcript['tokens'], {"input": 250, "output": 50})

    def test_tool_errors_go_to_the_model(self):
        self._agent("tag_errors", tools=[self.read_tool])
        FakeClient.script=[
            _reply("tool_use", tool_calls=[
                ("tag_tool_write", {}),                          # not offered (allow_write=0, not assigned)
                ("tag_tool_read", {"mode": "x"}),                # input_schema: room missing
                ("tag_tool_read", {"room": "Bad", "mode": "bad"}),   # BadRequest of the action
            ]),
            _reply("end_turn", "Konnte nichts prüfen."),
        ]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_errors"})
        result=self._result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "done")

        results=FakeClient.calls[1]['messages'][2]['content']
        self.assertEqual([r['tool_use_id'] for r in results], ["toolu_0", "toolu_1", "toolu_2"])
        self.assertTrue(all(r['is_error'] for r in results))
        self.assertEqual(results[0]['content'], "Tool nicht freigegeben")
        self.assertIn("input_schema", results[1]['content'])
        self.assertEqual(results[2]['content'], "Sensor unbekannt")
        # only the valid call reached the action
        self.assertEqual(len(self.calls), 1)

    def test_other_exception_ends_the_run(self):
        self._agent("tag_crash", tools=[self.read_tool])
        FakeClient.script=[_reply("tool_use", tool_calls=[("tag_tool_read", {"room": "Bad", "mode": "crash"})])]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_crash"})
        result=self._result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "error")
        self.assertEqual(result['error_text'], api_process_get_result.GENERIC_ERROR)
        self.assertEqual(result['transcript']['status'], "error")
        self.assertEqual(result['transcript']['error'], "interner Fehler")
        self.assertEqual(len(result['transcript']['rounds']), 1)

    def test_max_steps(self):
        self._agent("tag_loop", tools=[self.read_tool], max_steps=2)
        FakeClient.script=[_reply("tool_use", tool_calls=[("tag_tool_read", {"room": "Bad"})]) for _ in range(3)]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_loop"})
        result=self._result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "error")
        self.assertIn("zu viele Schritte", result['error_text'])
        self.assertEqual(len(FakeClient.calls), 2)
        self.assertEqual(len(result['transcript']['rounds']), 2)

    def test_unexpected_stop_reason(self):
        self._agent("tag_cut")
        FakeClient.script=[_reply("max_tokens", "abgeschnit")]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_cut"})
        result=self._result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "error")
        self.assertIn("max_tokens", result['transcript']['error'])

    def test_retry_on_timeout(self):
        self._agent("tag_retry")
        FakeClient.script=[AiTimeout("langsam"), _reply("end_turn", "fertig")]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_retry"})
        result=self._result(self.mcp_context, process_id)
        self.assertEqual(result['status'], "done")
        self.assertEqual(result['output']['answer'], "fertig")
        self.assertEqual(len(FakeClient.calls), 2)

    def test_retries_used_up(self):
        self._agent("tag_retry")
        exec_raw_sql(self.context, "UPDATE api_setting SET value='0' WHERE setting='ai.max_retries'", [], 0, False)
        self.context.commit()
        try:
            FakeClient.script=[AiTimeout("langsam"), _reply("end_turn", "fertig")]
            process_id=self._run_agent(self.mcp_context, {"agent": "tag_retry"})
        finally:
            exec_raw_sql(self.context, "UPDATE api_setting SET value='2' WHERE setting='ai.max_retries'", [], 0, False)
            self.context.commit()
        self.assertEqual(self._result(self.mcp_context, process_id)['status'], "error")
        self.assertEqual(len(FakeClient.calls), 1)

    # ------------------------------------------------------------------ who may start an agent

    def test_unknown_or_disabled_agent(self):
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_missing"})
        result=self._result(self.mcp_context, process_id)
        self.assertEqual((result['status'], result['error_text']), ("error", "Agent tag_missing nicht gefunden"))

        self._agent("tag_off")
        exec_raw_sql(self.context, "UPDATE api_ai_agent SET is_enabled=0 WHERE name='tag_off'", [], 0, False)
        self.context.commit()
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_off"})
        self.assertEqual(self._result(self.mcp_context, process_id)['error_text'], "Agent tag_off nicht gefunden")
        self.assertEqual(FakeClient.calls, [])

    def test_only_owner_or_admin(self):
        # owned by root: mcp gets the same answer as for an unknown agent
        root_id=exec_raw_sql(self.context, "SELECT id FROM api_user WHERE username='root'", [], 1, False)['id']
        self._agent("tag_root", owner=root_id)
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_root"})
        self.assertEqual(self._result(self.mcp_context, process_id)['error_text'], "Agent tag_root nicht gefunden")

        # an administrator may start an agent of another user, it runs with his rights
        self._agent("tag_mcp", tools=[self.read_tool])
        FakeClient.script=[_reply("tool_use", tool_calls=[("tag_tool_read", {"room": "Bad"})]), _reply("end_turn", "ok")]
        process_id=self._run_agent(self.context, {"agent": "tag_mcp"})
        self.assertEqual(self._result(self.context, process_id)['status'], "done")
        self.assertEqual([c['user'] for c in self.calls], ["root"])

    def test_disabled_owner(self):
        # the run fails, it does not fall back to system
        self._agent("tag_watchdog")
        exec_raw_sql(self.context, "UPDATE api_user SET disabled=-1 WHERE id=%s", [MCP_USER_ID], 0, False)
        self.context.commit()
        try:
            output=Plugin.execute_action(self.mcp_context, AGENT_ACTION, {"agent": "tag_watchdog"})
            process_id=output[ASYNC_KEY][0]['process_id']
            self.process_ids.append(process_id)
            self.context.commit()
            row=exec_raw_sql(self.context, "SELECT request_msg FROM api_process_log WHERE id=%s", [process_id], 1, False)
            Plugin(self.context, AGENT_ACTION, "execute", process_id=process_id).execute('before', json.loads(row['request_msg']))
            self._wait(process_id)
        finally:
            exec_raw_sql(self.context, "UPDATE api_user SET disabled=0 WHERE id=%s", [MCP_USER_ID], 0, False)
            self.context.commit()
        self.assertEqual(self._status(process_id)['status_id'], 20)
        self.assertEqual(FakeClient.calls, [])

    def test_is_action(self):
        self._agent("tag_scheduled_only", is_action=0)
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_scheduled_only"})
        self.assertIn("nur über einen Zeitplan", self._result(self.mcp_context, process_id)['error_text'])

        FakeClient.script=[_reply("end_turn", "ok")]
        process_id=self._run_agent(self.mcp_context, {"agent": "tag_scheduled_only", "scheduled_for": "2027-01-14T07:00:00"})
        self.assertEqual(self._result(self.mcp_context, process_id)['status'], "done")

    # ------------------------------------------------------------------ tools

    def _load_tools(self, agent_name):
        api=self._api(self.context)
        return api_lib_ai_agent.load_tools(api, api_lib_ai_agent.load_agent(api, agent_name))

    def test_automatic_tools(self):
        read_default=self._tool("tag_default_read", "tag_read", read_only=-1, agent_default=-1)
        self._tool("tag_default_write", "tag_write", read_only=0, agent_default=-1)
        self._tool("tag_default_off", "tag_read", read_only=-1, agent_default=-1)
        exec_raw_sql(self.context, "UPDATE api_mcp_tool SET is_enabled=0 WHERE name='tag_default_off'", [], 0, False)
        self._tool("tag_default_no_handler", "tag_missing_action", read_only=-1, agent_default=-1)
        self._tool("tag_default_bad_schema", "tag_read", read_only=-1, agent_default=-1, schema='{"type": "string"}')

        self._agent("tag_reader")
        tools=self._load_tools("tag_reader")
        self.assertIn("tag_default_read", tools)
        self.assertIn("query_records", tools)
        for name in ("tag_default_write", "tag_default_off", "tag_default_no_handler", "tag_default_bad_schema",
                "tag_tool_read", "insert_record"):
            self.assertNotIn(name, tools)
        self.assertEqual(tools["tag_default_read"]['input_schema'], {"type": "object", "properties": {}})

        # allow_write: also the automatic write tools
        self._agent("tag_writer", allow_write=-1)
        tools=self._load_tools("tag_writer")
        self.assertIn("tag_default_write", tools)
        self.assertIn("insert_record", tools)

        # assigned tools independent of allow_write, each tool once
        self._agent("tag_assigned", tools=[self.write_tool, read_default])
        tools=self._load_tools("tag_assigned")
        self.assertIn("tag_tool_write", tools)
        self.assertNotIn("insert_record", tools)
        self.assertEqual(sorted(t['name'] for t in api_lib_ai_agent.tool_definitions(tools)), sorted(tools))

    # ------------------------------------------------------------------ context

    def test_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=os.path.join(tmp, "ai")
            os.makedirs(os.path.join(root, "tagsol"))
            for path, text in {"CLAUDE.md": "Core", "tagsol/CLAUDE.md": "Lösung", "tagsol/raeume.md": "Räume: {{ 1+1 }}"}.items():
                with open(os.path.join(root, path), "w", encoding="utf-8") as f:
                    f.write(text)

            exec_raw_sql(self.context, "INSERT IGNORE INTO api_solution(id,name) VALUES (990001,'tag_solution')", [], 0, False)
            exec_raw_sql(self.context, "UPDATE api_solution SET solution_key='tagsol' WHERE id=990001", [], 0, False)
            try:
                self._agent("tag_ctx", context="fs:tagsol/raeume.md\n\nfs:CLAUDE.md", solution_id=990001)
                self._agent("tag_ctx_core", context='["fs:tagsol/raeume.md"]')
                api=self._api(self.context)
                with mock.patch.object(plugin_api, 'AI_ROOT', root):
                    text, names=api_lib_ai_agent.build_system(api, api_lib_ai_agent.load_agent(api, "tag_ctx"))
                    self.assertEqual(names, ["fs:CLAUDE.md", "fs:tagsol/CLAUDE.md", "fs:tagsol/raeume.md"])
                    self.assertEqual(text, "Core\n\nLösung\n\nRäume: 2")

                    # without solution_key no CLAUDE.md of a solution
                    text, names=api_lib_ai_agent.build_system(api, api_lib_ai_agent.load_agent(api, "tag_ctx_core"))
                    self.assertEqual(names, ["fs:CLAUDE.md", "fs:tagsol/raeume.md"])

                    # a solution without CLAUDE.md is no error
                    os.remove(os.path.join(root, "tagsol", "CLAUDE.md"))
                    text, names=api_lib_ai_agent.build_system(api, api_lib_ai_agent.load_agent(api, "tag_ctx"))
                    self.assertEqual(names, ["fs:CLAUDE.md", "fs:tagsol/raeume.md"])

                    # an explicit file that is missing is an error
                    os.remove(os.path.join(root, "tagsol", "raeume.md"))
                    with self.assertRaises(RestApiNotFound):
                        api_lib_ai_agent.build_system(api, api_lib_ai_agent.load_agent(api, "tag_ctx"))
            finally:
                exec_raw_sql(self.context, "DELETE FROM api_ai_agent WHERE solution_id=990001", [], 0, False)
                exec_raw_sql(self.context, "DELETE FROM api_solution WHERE id=990001", [], 0, False)
                self.context.commit()

    def test_context_from_api_file_replaces_file(self):
        # fs:<path>: a file ai/<path> in api_file wins (docs/ai-agent.md, 4.5.1)
        api=mock.MagicMock()
        api.errors.NotFound=RestApiNotFound
        files={"db:ai/iot/CLAUDE.md": "aus api_file", "fs:iot/CLAUDE.md": "aus Git", "fs:CLAUDE.md": "Core"}

        def context(source):
            if source not in files:
                raise RestApiNotFound(source)
            return files[source]
        api.ai.context.side_effect=context

        self.assertEqual(api_lib_ai_agent.read_context(api, "fs:iot/CLAUDE.md"), "aus api_file")
        self.assertEqual(api_lib_ai_agent.read_context(api, "fs:CLAUDE.md"), "Core")
        self.assertEqual(api_lib_ai_agent.read_context(api, "db:ai/iot/CLAUDE.md"), "aus api_file")
        self.assertIsNone(api_lib_ai_agent.read_context(api, "fs:missing.md", optional=True))
        with self.assertRaises(RestApiNotFound):
            api_lib_ai_agent.read_context(api, "fs:missing.md")

    def test_parse_context(self):
        api=self._api(self.context)
        self.assertEqual(api_lib_ai_agent.parse_context(api, None), [])
        self.assertEqual(api_lib_ai_agent.parse_context(api, " fs:a.md \n\ndb:ai/b.md"), ["fs:a.md", "db:ai/b.md"])
        self.assertEqual(api_lib_ai_agent.parse_context(api, '["fs:a.md", "db:b.md"]'), ["fs:a.md", "db:b.md"])
        for value in ("a.md", "fs:", "xx:a.md", "[1]", "[kaputt", '{"a": 1}'):
            with self.assertRaises(RestApiBadRequest, msg=value):
                api_lib_ai_agent.parse_context(api, value)

    def test_tool_result_truncated(self):
        self.assertEqual(api_lib_ai_agent._truncate("abc", 10), "abc")
        self.assertEqual(api_lib_ai_agent._truncate("abcdef", 3), "abc\n[gekürzt, 6 Bytes]")
        # never cuts a character in half
        self.assertTrue(api_lib_ai_agent._truncate("ääää", 3).startswith("ä\n"))

    # ------------------------------------------------------------------ api_ai_agent_validate

    def _insert_agent(self, context, fields):
        xml='<restapi type="insert"><table name="api_ai_agent"/><fields>'
        for k, v in fields.items():
            xml+=f'<field name="{k}"><value>{v}</value></field>'
        xml+='</fields></restapi>'
        DatabaseServices.exec(FetchXmlParser(xml, context), context)
        context.commit()
        return exec_raw_sql(self.context, "SELECT * FROM api_ai_agent WHERE name=%s", [fields.get('name', '').strip()], 1, False)

    def test_validate_insert(self):
        root_id=exec_raw_sql(self.context, "SELECT id FROM api_user WHERE username='root'", [], 1, False)['id']
        row=self._insert_agent(self.context, {"name": "tag_new", "prompt": "Tu was", "context": "fs:CLAUDE.md"})
        self.assertEqual(row['owner_id'], root_id)
        self.assertEqual((row['max_steps'], row['allow_write'], row['is_action'], row['is_enabled']), (10, 0, -1, -1))

        # an administrator may set another owner
        row=self._insert_agent(self.context, {"name": "tag_other", "prompt": "Tu was", "owner_id": str(MCP_USER_ID)})
        self.assertEqual(row['owner_id'], MCP_USER_ID)

        for fields in ({"name": "Tag Neu", "prompt": "x"}, {"name": "tag_empty", "prompt": " "},
                {"name": "tag_ctx", "prompt": "x", "context": "CLAUDE.md"}, {"name": "tag_steps", "prompt": "x", "max_steps": "0"},
                {"name": "tag_steps", "prompt": "x", "max_steps": "101"}):
            with self.assertRaises(RestApiBadRequest, msg=str(fields)):
                self._insert_agent(self.context, fields)
            self.context.get_connection().rollback()

    def test_validate_owner_only_admin(self):
        api=mock.MagicMock()
        api.errors.NotAllowed=RestApiNotAllowed
        api.errors.BadRequest=RestApiBadRequest
        api.permission.is_admin.return_value=False
        context=mock.MagicMock()
        context.get_user_id.return_value=MCP_USER_ID

        # insert: a non-admin is always the owner
        data={"name": {"value": "tag_x"}, "prompt": {"value": "x"}, "owner_id": {"value": 1}}
        api_ai_agent_validate.execute(context, {"trigger": "insert"}, {"data": data}, api)
        self.assertEqual(data['owner_id']['value'], MCP_USER_ID)

        with self.assertRaises(RestApiNotAllowed):
            api_ai_agent_validate.execute(context, {"trigger": "update"}, {"data": {"owner_id": {"value": 1}}}, api)

        api.permission.is_admin.return_value=True
        api_ai_agent_validate.execute(context, {"trigger": "update"}, {"data": {"owner_id": {"value": 1}}}, api)

    # ------------------------------------------------------------------ run as caller (core)

    def test_execute_action_as_caller(self):
        # call_on_behalf / execute_action with caller_user_id: runs with the rights of this user
        Plugin.execute_action(self.context, "tag_read", {"room": "Bad"}, caller_user_id=MCP_USER_ID)
        Plugin.execute_action(self.context, "tag_read", {"room": "Bad"})
        self.assertEqual([c['user'] for c in self.calls], ["mcp", "root"])

        api=self._api(self.context)
        api.action.call_on_behalf("tag_read", {"room": "Bad"}, MCP_USER_ID)
        self.assertEqual(self.calls[-1]['user'], "mcp")

        with self.assertRaises(RestApiNotAllowed):
            Plugin.execute_action(self.context, "tag_read", {}, caller_user_id=999999999)

    def test_thread_run_as_caller(self):
        for action, user in (("tag_thread", "system"), ("tag_thread_caller", "mcp")):
            output=Plugin.execute_action(self.mcp_context, action, {"room": "Bad"})
            self._wait(output[ASYNC_KEY][0]['process_id'])
            self.assertEqual(self.calls[-1]['user'], user, action)

    def test_queue_run_as_caller(self):
        # the handler of the agents: queue, run_as_caller
        row=exec_raw_sql(self.context, "SELECT run_async,run_queue,run_as_caller FROM api_event_handler WHERE id=%s",
            [self.agent_handler_id], 1, False)
        self.assertEqual((row['run_async'], row['run_queue'], row['run_as_caller']), (-1, -1, -1))

    # ------------------------------------------------------------------ api_ai_agent_ask (synchronous)

    def _ask(self, context, input, budget=40):
        clock=FakeTime()
        with mock.patch.object(api_lib_ai_agent, 'time', clock), \
                mock.patch.object(api_lib_ai_agent, 'sync_budget_sec', return_value=budget):
            return Plugin.execute_action(context, ASK_ACTION, input), clock

    def _last_result(self, name):
        self.context.commit()
        return exec_raw_sql(self.context, "SELECT last_status,last_answer FROM api_ai_agent WHERE name=%s", [name], 1, False)

    def test_ask_handler(self):
        row=exec_raw_sql(self.context, """SELECT run_async,run_queue,run_as_caller,type FROM api_event_handler
            WHERE publisher=%s AND event='execute' AND plugin_module_name='api_ai_agent'""", [ASK_ACTION], 1, False)
        self.assertIsNotNone(row, "handler of api_ai_agent_ask missing - run install/db/basedata.sql")
        self.assertEqual((row['run_async'], row['run_queue'], row['type']), (0, 0, "before"))
        tool=exec_raw_sql(self.context, "SELECT action,is_read_only FROM api_mcp_tool WHERE name=%s", [ASK_ACTION], 1, False)
        self.assertEqual((tool['action'], tool['is_read_only']), (ASK_ACTION, 0))

    def test_ask_answers_directly(self):
        self._agent("tag_ask", tools=[self.read_tool])
        FakeClient.script=[
            _reply("tool_use", tool_calls=[("tag_tool_read", {"room": "Bad"})], tokens=(100, 20)),
            _reply("end_turn", "Bad ist auffällig.", tokens=(150, 30)),
        ]
        output, clock=self._ask(self.mcp_context, {"agent": "tag_ask", "question": "Was ist los?"})
        self.assertEqual(output, {"answer": "Bad ist auffällig.", "steps": 2, "tokens_in": 250, "tokens_out": 50})
        self.assertNotIn(ASYNC_KEY, output)
        # synchronous: the tool ran in the request, as the caller
        self.assertEqual(self.calls, [{"action": "tag_read", "user": "mcp", "input": {"room": "Bad"}}])
        # a model call never waits longer than the budget
        self.assertTrue(all(c['timeout']<=40 for c in FakeClient.calls))
        self.assertEqual(self._last_result("tag_ask"), {"last_status": "done", "last_answer": "Bad ist auffällig."})

    def test_ask_budget_used_up(self):
        # after the first round only 2 of 10 seconds are left: no new model call,
        # BadRequest to the caller, no run in the background
        self._agent("tag_ask_slow", tools=[self.read_tool])
        clock=FakeTime()
        FakeClient.script=[
            lambda: clock.advance(8, _reply("tool_use", tool_calls=[("tag_tool_read", {"room": "Bad"})])),
            _reply("end_turn", "zu spät"),
        ]
        with mock.patch.object(api_lib_ai_agent, 'time', clock), \
                mock.patch.object(api_lib_ai_agent, 'sync_budget_sec', return_value=10):
            with self.assertRaisesRegex(RestApiBadRequest, "Zeitbudget"):
                Plugin.execute_action(self.mcp_context, ASK_ACTION, {"agent": "tag_ask_slow"})
        self.assertEqual(len(FakeClient.calls), 1)
        self.assertEqual(len(self.calls), 1)       # the tool call of the first round ran to its end
        last=self._last_result("tag_ask_slow")
        self.assertEqual(last['last_status'], "error")
        self.assertIn("Zeitbudget", last['last_answer'])
        self.context.commit()
        queued=exec_raw_sql(self.context, """SELECT COUNT(*) AS n FROM api_process_log WHERE event_handler_id=%s
            AND request_msg LIKE '%%tag\\_ask\\_slow%%'""", [self.agent_handler_id], 1, False)
        self.assertEqual(queued['n'], 0)

    def test_ask_no_retry_without_budget(self):
        # the model call times out and the budget is used up: no retry, BadRequest
        self._agent("tag_ask_timeout")
        clock=FakeTime()
        FakeClient.script=[lambda: clock.advance(38, AiTimeout("langsam")), _reply("end_turn", "fertig")]
        with mock.patch.object(api_lib_ai_agent, 'time', clock), \
                mock.patch.object(api_lib_ai_agent, 'sync_budget_sec', return_value=40):
            with self.assertRaisesRegex(RestApiBadRequest, "Zeitbudget"):
                Plugin.execute_action(self.mcp_context, ASK_ACTION, {"agent": "tag_ask_timeout"})
        self.assertEqual(len(FakeClient.calls), 1)

    def test_ask_retry_within_budget(self):
        # enough budget left: the timeout is repeated as in the background
        self._agent("tag_ask_retry")
        FakeClient.script=[AiTimeout("langsam"), _reply("end_turn", "fertig")]
        output, clock=self._ask(self.mcp_context, {"agent": "tag_ask_retry"})
        self.assertEqual(output['answer'], "fertig")
        self.assertEqual(len(FakeClient.calls), 2)

    def test_ask_same_checks_as_execute(self):
        root_id=exec_raw_sql(self.context, "SELECT id FROM api_user WHERE username='root'", [], 1, False)['id']
        self._agent("tag_ask_root", owner=root_id)
        with self.assertRaisesRegex(RestApiNotFound, "nicht gefunden"):
            self._ask(self.mcp_context, {"agent": "tag_ask_root"})
        self._agent("tag_ask_scheduled", is_action=0)
        with self.assertRaisesRegex(RestApiNotAllowed, "nur über einen Zeitplan"):
            self._ask(self.mcp_context, {"agent": "tag_ask_scheduled"})
        self.assertEqual(FakeClient.calls, [])

    def test_execute_has_no_budget(self):
        # in the background only ai.max_run_sec counts, not ai.sync_budget_sec
        self._agent("tag_bg")
        clock=FakeTime()
        FakeClient.script=[lambda: clock.advance(100, _reply("end_turn", "fertig"))]
        with mock.patch.object(api_lib_ai_agent, 'time', clock), \
                mock.patch.object(api_lib_ai_agent, 'sync_budget_sec', return_value=10):
            process_id=self._run_agent(self.mcp_context, {"agent": "tag_bg"})
        self.assertEqual(self._result(self.mcp_context, process_id)['output']['answer'], "fertig")

    # ------------------------------------------------------------------ schedules of agents

    def _schedule(self, name, cron, min_interval=None):
        xml=f'''<restapi type="insert"><table name="api_schedule"/><fields>
            <field name="name"><value>{name}</value></field><field name="cron"><value>{cron}</value></field>
            <field name="action"><value>{AGENT_ACTION}</value></field>
            <field name="input"><value>{{"agent": "tag_watchdog"}}</value></field>'''
        if min_interval!=None:
            xml+=f'<field name="min_interval_minutes"><value>{min_interval}</value></field>'
        xml+='</fields></restapi>'
        DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)
        self.context.commit()

    def test_schedule_minimum_for_agents(self):
        with self.assertRaisesRegex(RestApiBadRequest, "kleiner als min_interval_minutes \\(5\\)"):
            self._schedule("tag_every_minute", "* * * * *")
        self.context.get_connection().rollback()
        with self.assertRaisesRegex(RestApiBadRequest, "\\(10\\)"):
            self._schedule("tag_every_five", "*/5 * * * *", min_interval=10)
        self.context.get_connection().rollback()
        self._schedule("tag_every_five", "*/5 * * * *")
        self.assertIsNotNone(exec_raw_sql(self.context, "SELECT id FROM api_schedule WHERE name='tag_every_five'", [], 1, False))


if __name__ == '__main__':
    unittest.main()
