"""
Plugin facade (services/plugin_api.py) and context proxy without database
(see docs/plugin-api.md, 9). Needs config.py (imported by services and core),
but no database connection: core and services are replaced by mocks.
"""
import datetime
import decimal
import inspect
import json
import logging
import os
import tempfile
import unittest
from unittest import mock

from core import exceptions
from core.context import Context, ContextProxy
from core.exceptions import PluginApiMisuse, RestApiNotAllowed, WrongFetchMode
from core.plugin import Plugin, is_new_form, call_plugin
from services import plugin_api
from services.plugin_api import PluginApi

#
# The public interface of the facade. Any change here changes the interface
# for plugins in other repositories: adjust docs/plugin-api.md, 5.2.
#
EXPECTED_API={
    'action': {
        'call': '(name, input, required=True)',
        'call_on_behalf': '(name, input, user_id, required=True)',
    },
    'ai': {
        'chat': '(messages, system=None, tools=None, timeout=None)',
        'complete': '(prompt, system=None, schema=None, timeout=None)',
        'context': '(source)',
    },
    'context': 'attribute',
    'db': {
        'build_by_alias': "(alias, id=None, data=None, type='select', **kwargs)",
        'by_alias': "(alias, id=None, data=None, type='select', run_as_system=False, fetch_mode=0, **kwargs)",
        'commit': '()',
        'escape': '(value)',
        'fetchsql': '(sql, run_as_system=False, fetch_mode=0, page=0, page_size=0)',
        'fetchxml': '(xml, run_as_system=False, fetch_mode=0, page=0, page_size=0)',
        'insert': '(entity)',
        'lookup': '(alias, filter_field_name=None, filter_value=None, fields_select=[], run_as_system=False, fetch_mode=0, **kwargs)',
        'objects': '(model)',
        'update': '(entity)',
    },
    'endpoint': {
        'register': "(url, action, methods=['POST'], blueprint='solution')",
    },
    'errors': ['ActionNotRegistered', 'AiError', 'AiTimeout', 'AiUnavailable', 'BadRequest', 'FileNotFoundInDatabase', 'NotAllowed',
        'NotFound', 'TableMetaDataNotFound', 'WrongFetchMode'],
    'file': {
        'create': '(file, remote_path, **args)',
        'exists': '(remote_path)',
        'read': '(remote_path)',
        'read_upload': '(file_full_name, binary=False)',
        'update': '(file, remote_path, **args)',
    },
    'instance_id': 'attribute',
    'json': {
        'dumps': '(obj)',
        'merge': '(a, b)',
        'serial': '(obj)',
    },
    'log': ['debug', 'error', 'exception', 'info', 'warning'],
    'meta': {
        'all_tables': '()',
        'fields': '(table_alias=None, table_id=None)',
        'table': '(alias=None, table_name=None, table_id=None)',
        'table_info': '(table_name=None, table_alias=None, table_id=None)',
    },
    'mqtt': {
        'client': "(broker='default')",
        'publish': "(topic, payload, retain=False, broker='default', qos=None)",
    },
    'permission': {
        'is_admin': '(username=None)',
        'table_permissions': '(username=None)',
        'validate': '(mode, table, username=None)',
    },
    'process': {
        'cancel': '()',
        'set_status_info': '(text)',
        'set_transcript': '(data)',
    },
    'request': {
        'files': "(name='file')",
    },
    'setting': {
        'get_value': "(name, default_value='')",
    },
    'template': {
        'from_file': '(path)',
        'from_string': '(text)',
        'register_filter': '(alias, fn)',
        'register_function': '(alias, fn)',
    },
    'xml': {
        'read': '(xml, event, globals=None, aliases=None, callback=None)',
    },
}

LOG_METHODS=['debug', 'error', 'exception', 'info', 'warning']

#
# Reads the public interface of a PluginApi object in the form of EXPECTED_API
#
def describe_api(api):
    result={}
    for name in sorted(vars(api)):
        if name.startswith('_'):
            continue
        value=getattr(api, name)

        if name=='log':
            result[name]=sorted(m for m in LOG_METHODS if callable(getattr(value, m, None)))
        elif name=='errors':
            result[name]=sorted(n for n in vars(value) if not n.startswith('_') and inspect.isclass(getattr(value, n)))
        elif name in ('context', 'instance_id'):
            result[name]='attribute'
        else:
            functions={}
            for fn_name in dir(value):
                if fn_name.startswith('_'):
                    continue
                fn=getattr(value, fn_name)
                if callable(fn):
                    functions[fn_name]=str(inspect.signature(fn))
            result[name]=functions

    return result

#
# Test methods for every function of EXPECTED_API: test_<area>_<function>,
# or test_<area> for areas without functions
#
def expected_test_names():
    names=[]
    for area, value in EXPECTED_API.items():
        if isinstance(value, dict):
            names+=[f"test_{area}_{fn}" for fn in value]
        else:
            names.append(f"test_{area}")
    return names

def _context_mock(username="root"):
    context=mock.MagicMock(spec=Context)
    context.get_username.return_value=username
    context.get_session_id.return_value="sid-1"
    return context


class TestPluginForm(unittest.TestCase):
    def test_old_form(self):
        def execute(context, plugin_context, params):
            pass
        self.assertFalse(is_new_form(execute))

    def test_new_form(self):
        def execute(context, plugin_context, params, api):
            pass
        self.assertTrue(is_new_form(execute))

    def test_var_args(self):
        def execute(*args):
            pass
        self.assertTrue(is_new_form(execute))

    def test_default_fourth(self):
        def execute(context, plugin_context, params, api=None):
            pass
        self.assertTrue(is_new_form(execute))

    def test_fifth_with_default(self):
        def execute(context, plugin_context, params, api, x=1):
            pass
        self.assertTrue(is_new_form(execute))

    def test_five_required(self):
        def execute(context, plugin_context, params, api, x):
            pass
        self.assertFalse(is_new_form(execute))
        with self.assertRaises(TypeError):
            call_plugin(execute, _context_mock(), {}, {})

    def test_call_old_form_gets_real_context(self):
        context=_context_mock()
        received=[]
        def execute(context, plugin_context, params):
            received.append(context)
        call_plugin(execute, context, {}, {})
        self.assertIs(received[0], context)


class TestContextProxy(unittest.TestCase):
    def setUp(self):
        self.context=_context_mock()
        self.proxy=ContextProxy(self.context)

    def test_allowed_methods(self):
        self.context.get_userdata.return_value="x"
        self.assertEqual(self.proxy.get_username(), "root")
        self.assertEqual(self.proxy.get_session_id(), "sid-1")
        self.assertEqual(self.proxy.get_userdata("k", 1), "x")
        self.context.get_userdata.assert_called_with("k", 1)
        self.proxy.set_userdata("k", 2)
        self.context.set_userdata.assert_called_with("k", 2)
        self.proxy.get_arg("a", "d")
        self.context.get_arg.assert_called_with("a", "d")
        self.proxy.get_session_value("s", 3)
        self.context.get_session_value.assert_called_with("s", 3)
        for name in ['get_user_id', 'get_userinfo', 'get_session_values', 'get_args']:
            getattr(self.proxy, name)()
            getattr(self.context, name).assert_called_with()

    def test_blocked_methods(self):
        for name in ContextProxy._BLOCKED:
            with self.assertRaises(PluginApiMisuse, msg=name) as cm:
                getattr(self.proxy, name)
            self.assertNotIsInstance(cm.exception, RestApiNotAllowed)
            self.assertIn("not available in plugins", str(cm.exception))
        self.context.get_connection.assert_not_called()
        self.context.commit.assert_not_called()
        self.context.close.assert_not_called()

    def test_blocked_hint(self):
        with self.assertRaisesRegex(PluginApiMisuse, r"get_connection\(\).*api\.db"):
            self.proxy.get_connection()
        with self.assertRaisesRegex(PluginApiMisuse, r"api\.db\.commit\(\)"):
            self.proxy.commit()

    def test_unknown_name(self):
        with self.assertRaises(AttributeError):
            self.proxy.unknown_method
        self.assertFalse(hasattr(self.proxy, "unknown_method"))
        self.assertEqual(getattr(self.proxy, "unknown_method", 42), 42)

    def test_repr(self):
        self.assertEqual(repr(self.proxy), "<ContextProxy user=root session=sid-1>")
        self.assertEqual(str(self.proxy), repr(self.proxy))

    def test_no_way_back(self):
        public=[n for n in dir(self.proxy) if not n.startswith('_')]
        for name in public:
            self.assertIsNot(getattr(self.proxy, name), self.context)
        with self.assertRaises(AttributeError):
            self.proxy.x=1


class TestCreateApi(unittest.TestCase):
    def setUp(self):
        self._saved=Plugin._api_class

    def tearDown(self):
        Plugin._api_class=self._saved

    def test_not_registered(self):
        Plugin._api_class=None
        with self.assertRaisesRegex(Exception, "plugin api not registered"):
            Plugin.create_api(_context_mock(), None, {}, "m")

    def test_new_object_per_call(self):
        Plugin.register_api(PluginApi)
        context=_context_mock()
        proxy=ContextProxy(context)
        api1=Plugin.create_api(context, proxy, {}, "m")
        api2=Plugin.create_api(context, proxy, {}, "m")
        self.assertIsNot(api1, api2)
        self.assertIs(api1.context, proxy)
        self.assertIs(api1.db._context, context)

    def test_call_new_form(self):
        Plugin.register_api(PluginApi)
        context=_context_mock()
        received=[]
        def execute(context, plugin_context, params, api):
            received.append((context, api))
        call_plugin(execute, context, {}, {})
        proxy, api=received[0]
        self.assertIsInstance(proxy, ContextProxy)
        self.assertIsInstance(api, PluginApi)
        self.assertIs(api.context, proxy)


class TestPluginApiUnit(unittest.TestCase):
    def setUp(self):
        self.context=_context_mock()
        self.proxy=ContextProxy(self.context)
        self.plugin_context={"process_id": "p1", "cancel": False}
        self.api=PluginApi(self.context, self.proxy, self.plugin_context, "my_plugin_module")

    # interface

    def test_interface(self):
        self.assertEqual(describe_api(self.api), EXPECTED_API)

    def test_completeness(self):
        import test_plugin_api
        loader=unittest.TestLoader()
        names=set(loader.getTestCaseNames(TestPluginApiUnit))
        for cls in vars(test_plugin_api).values():
            if inspect.isclass(cls) and issubclass(cls, unittest.TestCase):
                names|=set(loader.getTestCaseNames(cls))

        missing=[n for n in expected_test_names() if n not in names]
        self.assertEqual(missing, [], "facade functions without test")

    # db

    def _patch_exec(self):
        return mock.patch.object(plugin_api, 'DatabaseServices')

    def test_db_fetchxml(self):
        with self._patch_exec() as db, mock.patch.object(plugin_api, 'FetchXmlParser') as parser:
            self.api.db.fetchxml("<xml/>")
            parser.assert_called_with("<xml/>", self.context, 0, 0)
            db.exec.assert_called_with(parser.return_value, self.context, run_as_system=False, fetch_mode=0)

            self.api.db.fetchxml("<xml/>", run_as_system=True, fetch_mode=1, page=2, page_size=10)
            parser.assert_called_with("<xml/>", self.context, 2, 10)
            db.exec.assert_called_with(parser.return_value, self.context, run_as_system=True, fetch_mode=1)

            db.exec.reset_mock()
            for mode in (-1, 2):
                with self.assertRaises(WrongFetchMode):
                    self.api.db.fetchxml("<xml/>", fetch_mode=mode)
            db.exec.assert_not_called()

    def test_db_fetchsql(self):
        with self._patch_exec() as db, mock.patch.object(plugin_api, 'FetchSqlParser') as parser:
            self.api.db.fetchsql("SELECT 1")
            parser.assert_called_with("SELECT 1", self.context, 0, 0)
            db.exec.assert_called_with(parser.return_value, self.context, run_as_system=False, fetch_mode=0)

            db.exec.reset_mock()
            with self.assertRaises(WrongFetchMode):
                self.api.db.fetchsql("SELECT 1", fetch_mode=-1)
            db.exec.assert_not_called()

    def test_db_by_alias(self):
        with self._patch_exec() as db, mock.patch.object(plugin_api, 'FetchXmlParser') as parser, \
                mock.patch.object(plugin_api, 'build_fetchxml_by_alias', return_value="<x/>") as build:
            self.api.db.by_alias("dummy", id=1, data={"a": 1}, type="update", run_as_system=True, fetch_mode=1)
            build.assert_called_with(self.context, "dummy", id=1, data={"a": 1}, type="update")
            parser.assert_called_with("<x/>", self.context, 0, 0)
            db.exec.assert_called_with(parser.return_value, self.context, run_as_system=True, fetch_mode=1)

            build.reset_mock()
            with self.assertRaises(WrongFetchMode):
                self.api.db.by_alias("dummy", fetch_mode=-1)
            build.assert_not_called()

    def test_db_lookup(self):
        with self._patch_exec() as db, mock.patch.object(plugin_api, 'FetchXmlParser'), \
                mock.patch.object(plugin_api, 'build_fetchxml_lookup', return_value="<x/>") as build:
            self.api.db.lookup("dummy", filter_field_name="name", filter_value="x", fields_select=["id"])
            build.assert_called_with(self.context, "dummy", filter_field_name="name", filter_value="x", fields_select=["id"])
            self.assertEqual(db.exec.call_args[1], {"run_as_system": False, "fetch_mode": 0})

    def test_db_build_by_alias(self):
        with mock.patch.object(plugin_api, 'build_fetchxml_by_alias', return_value="<x/>") as build:
            self.assertEqual(self.api.db.build_by_alias("dummy", id=5), "<x/>")
            build.assert_called_with(self.context, "dummy", id=5, data=None, type="select")

    def test_db_escape(self):
        self.assertEqual(self.api.db.escape('<a & "b">'), '&lt;a &amp; &quot;b&quot;&gt;')

    def test_db_objects(self):
        model=mock.MagicMock()
        self.assertIs(self.api.db.objects(model), model.objects.return_value)
        model.objects.assert_called_with(self.context)

    def test_db_insert(self):
        entity=mock.MagicMock()
        entity.insert.return_value=7
        self.assertEqual(self.api.db.insert(entity), 7)
        entity.insert.assert_called_with(self.context)

    def test_db_update(self):
        entity=mock.MagicMock()
        self.api.db.update(entity)
        entity.update.assert_called_with(self.context)

    def test_db_commit(self):
        self.api.db.commit()
        self.context.commit.assert_called_once_with()

    # setting, log, meta, permission

    def test_setting_get_value(self):
        with mock.patch.object(plugin_api, 'Setting') as setting:
            self.api.setting.get_value("a.b")
            setting.get_value.assert_called_with(self.context, "a.b", '')
            self.api.setting.get_value("a.b", 5)
            setting.get_value.assert_called_with(self.context, "a.b", 5)

    def test_log(self):
        self.assertIsInstance(self.api.log, logging.Logger)
        self.assertEqual(self.api.log.name, "my_plugin_module")

    def test_meta_table(self):
        with mock.patch.object(plugin_api, 'read_table_meta') as fn:
            self.api.meta.table(alias="a", table_name="t", table_id=3)
            fn.assert_called_with(self.context, alias="a", table_name="t", table_id=3)

    def test_meta_fields(self):
        with mock.patch.object(plugin_api, 'read_table_field_meta') as fn:
            self.api.meta.fields(table_alias="a", table_id=3)
            fn.assert_called_with(self.context, table_alias="a", table_id=3)

    def test_meta_all_tables(self):
        with mock.patch.object(plugin_api, 'read_all_table_meta') as fn:
            self.api.meta.all_tables()
            fn.assert_called_with(self.context)

    def test_meta_table_info(self):
        with mock.patch.object(plugin_api, 'TableInfo') as fn:
            self.api.meta.table_info(table_alias="a")
            fn.assert_called_with(self.context, table_name=None, table_alias="a", table_id=None)

    def test_permission_is_admin(self):
        with mock.patch.object(plugin_api, 'Permission') as permission:
            self.api.permission.is_admin()
            permission.return_value.is_admin.assert_called_with(self.context, "root")
            self.api.permission.is_admin("other")
            permission.return_value.is_admin.assert_called_with(self.context, "other")

    def test_permission_table_permissions(self):
        with mock.patch.object(plugin_api, 'Permission') as permission:
            self.api.permission.table_permissions()
            permission.return_value.read_table_permissions.assert_called_with(self.context, "root")

    def test_permission_validate(self):
        with mock.patch.object(plugin_api, 'Permission') as permission:
            self.api.permission.validate("select", "dummy")
            permission.return_value.validate.assert_called_with(self.context, "select", "root", "dummy")

    # process, file, mqtt, template

    def test_process_set_status_info(self):
        with mock.patch.object(plugin_api, 'ProcessTools') as tools:
            self.api.process.set_status_info("50%")
            tools.set_process_status_info.assert_called_with(self.context, self.plugin_context, "50%")

    def test_process_set_transcript(self):
        with mock.patch.object(plugin_api, 'ProcessTools') as tools:
            self.api.process.set_transcript({"rounds": []})
            tools.set_process_transcript.assert_called_with(self.context, self.plugin_context, {"rounds": []})

    def test_process_cancel(self):
        self.api.process.cancel()
        self.assertTrue(self.plugin_context['cancel'])

    def test_file_unit(self):
        with mock.patch.object(plugin_api, 'File') as file:
            self.api.file.read("/a")
            file.return_value.read_file.assert_called_with(self.context, "/a")
            self.api.file.create(b"x", "/a", name="n")
            file.return_value.create_file.assert_called_with(self.context, b"x", "/a", name="n")
            self.api.file.update(b"y", "/a")
            file.return_value.update_file.assert_called_with(self.context, b"y", "/a")
            self.api.file.exists("/a")
            file.return_value.exists_file.assert_called_with(self.context, "/a")

    def test_mqtt_client(self):
        with mock.patch.object(plugin_api, 'MqttClient') as client:
            self.assertIs(self.api.mqtt.client(), client.return_value)
            client.assert_called_with(self.context, broker="default")
            self.api.mqtt.client(broker="relay")
            client.assert_called_with(self.context, broker="relay")

    def test_mqtt_publish(self):
        with mock.patch.object(plugin_api, 'MqttClient') as client, \
                mock.patch.object(plugin_api.AppInfo, 'get_current_config', return_value="inst1"):
            client.return_value.qos=1
            paho=client.return_value.__enter__.return_value
            # like paho: the network thread calls on_connect
            paho.loop_start.side_effect=lambda: paho.on_connect(paho, None, {}, 0)
            self.api.mqtt.publish("restapi/$instance/x", "payload", retain=True)
            client.assert_called_with(self.context, broker="default")
            paho.publish.assert_called_with("restapi/inst1/x", "payload", qos=1, retain=True)
            paho.publish.return_value.wait_for_publish.assert_called_with(timeout=10)
            # disconnect before loop_stop, otherwise every message takes up to 1 s
            names=[call[0] for call in paho.method_calls]
            self.assertLess(names.index('loop_start'), names.index('publish'))
            self.assertLess(names.index('disconnect'), names.index('loop_stop'))
            client.return_value.__exit__.assert_called()

            self.api.mqtt.publish("a/b", "p", broker="relay", qos=0)
            client.assert_called_with(self.context, broker="relay")
            paho.publish.assert_called_with("a/b", "p", qos=0, retain=False)

    def test_action_call_on_behalf(self):
        with mock.patch.object(plugin_api.Permission, 'is_admin', return_value=True), \
                mock.patch.object(plugin_api.Plugin, 'execute_action', return_value={"ok": 1}) as action:
            self.assertEqual(self.api.action.call_on_behalf("a1", {"x": 1}, 101), {"ok": 1})
            action.assert_called_with(self.context, "a1", {"x": 1}, caller_user_id=101)

            action.side_effect=exceptions.ActionNotRegistered("a1")
            self.assertIsNone(self.api.action.call_on_behalf("a1", {}, 101, required=False))
            with self.assertRaises(exceptions.ActionNotRegistered):
                self.api.action.call_on_behalf("a1", {}, 101)

        with mock.patch.object(plugin_api.Permission, 'is_admin', return_value=False), \
                mock.patch.object(plugin_api.Plugin, 'execute_action') as action:
            with self.assertRaises(RestApiNotAllowed):
                self.api.action.call_on_behalf("a1", {}, 101)
            action.assert_not_called()

    # ai (docs/core-ai-preparation.md, 7)

    AI_SETTINGS={"ai.provider": "claude", "ai.model": "m-1", "ai.api_key": "k-1",
        "ai.max_tokens": "200", "ai.timeout_sec": "33", "ai.context_max_bytes": "100"}

    def _ai_settings(self, settings):
        def get_value(context, name, default_value=''):
            return settings.get(name, default_value)
        return mock.patch.object(plugin_api.Setting, 'get_value', side_effect=get_value)

    def test_ai_chat(self):
        settings=dict(self.AI_SETTINGS)
        with self._ai_settings(settings), mock.patch.object(plugin_api, 'ClaudeClient') as client:
            client.return_value.chat.return_value="reply"
            messages=[{"role": "user", "content": "Hi"}]
            self.assertEqual(self.api.ai.chat(messages, system="s", tools=[{"name": "t"}]), "reply")
            client.assert_called_with(api_key="k-1", model="m-1", max_tokens=200)
            client.return_value.chat.assert_called_with(messages, system="s", tools=[{"name": "t"}], timeout=33.0)

            # own timeout wins over ai.timeout_sec
            self.api.ai.chat(messages, timeout=5)
            client.return_value.chat.assert_called_with(messages, system=None, tools=None, timeout=5.0)

            # changed ai.model works on the next call
            settings["ai.model"]="m-2"
            self.api.ai.chat(messages)
            client.assert_called_with(api_key="k-1", model="m-2", max_tokens=200)

        # code defaults for provider, max_tokens and timeout
        with self._ai_settings({"ai.model": "m-1", "ai.api_key": "k-1"}), \
                mock.patch.object(plugin_api, 'ClaudeClient') as client:
            self.api.ai.chat([])
            client.assert_called_with(api_key="k-1", model="m-1", max_tokens=4096)
            client.return_value.chat.assert_called_with([], system=None, tools=None, timeout=60.0)

    def test_ai_chat_errors(self):
        # the real ClaudeClient: no model name and no key in code
        for missing, text in [("ai.api_key", "ai.api_key not set"), ("ai.model", "ai.model not set")]:
            settings=dict(self.AI_SETTINGS)
            settings[missing]=""
            with self._ai_settings(settings):
                with self.assertRaisesRegex(exceptions.AiError, text):
                    self.api.ai.chat([{"role": "user", "content": "Hi"}])

        settings=dict(self.AI_SETTINGS)
        settings["ai.provider"]="other"
        with self._ai_settings(settings), mock.patch.object(plugin_api, 'ClaudeClient') as client:
            with self.assertRaisesRegex(exceptions.AiError, "unknown ai.provider"):
                self.api.ai.chat([])
            client.assert_not_called()

    def _reply(self, text):
        return mock.Mock(text=text)

    def test_ai_complete(self):
        with self._ai_settings(self.AI_SETTINGS), mock.patch.object(plugin_api, 'ClaudeClient') as client:
            chat=client.return_value.chat
            chat.return_value=self._reply("Hallo")
            self.assertEqual(self.api.ai.complete("Sag Hallo"), "Hallo")
            chat.assert_called_with([{"role": "user", "content": "Sag Hallo"}], system=None, tools=None, timeout=33.0)

            schema={"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}

            # valid answer, also inside a code fence
            chat.return_value=self._reply('{"n": 3}')
            self.assertEqual(self.api.ai.complete("Zahl", system="Sei kurz", schema=schema), {"n": 3})
            system=chat.call_args.kwargs["system"]
            self.assertTrue(system.startswith("Sei kurz"))
            self.assertIn(json.dumps(schema), system)
            self.assertIsNone(chat.call_args.kwargs["tools"])

            chat.return_value=self._reply('```json\n{"n": 4}\n```')
            self.assertEqual(self.api.ai.complete("Zahl", schema=schema), {"n": 4})

            # no JSON: AiError, no second attempt
            chat.reset_mock()
            chat.return_value=self._reply('drei')
            with self.assertRaisesRegex(exceptions.AiError, "not JSON"):
                self.api.ai.complete("Zahl", schema=schema)
            self.assertEqual(chat.call_count, 1)

            # JSON against the schema
            chat.return_value=self._reply('{"n": "drei"}')
            with self.assertRaisesRegex(exceptions.AiError, "does not match the schema"):
                self.api.ai.complete("Zahl", schema=schema)

            # invalid schema: no call at all
            chat.reset_mock()
            with self.assertRaisesRegex(exceptions.AiError, "schema not valid"):
                self.api.ai.complete("Zahl", schema={"type": 5})
            chat.assert_not_called()

    def test_ai_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=os.path.join(tmp, "ai")
            os.makedirs(os.path.join(root, "iot"))
            with open(os.path.join(root, "CLAUDE.md"), "w") as f:
                f.write("Regeln")
            with open(os.path.join(root, "iot", "notes.txt"), "w") as f:
                f.write("IoT")
            with open(os.path.join(root, "big.md"), "w") as f:
                f.write("x"*101)
            with open(os.path.join(root, "script.py"), "w") as f:
                f.write("x")
            with open(os.path.join(tmp, "secret.md"), "w") as f:
                f.write("geheim")
            os.symlink(os.path.join(tmp, "secret.md"), os.path.join(root, "link.md"))

            with self._ai_settings(self.AI_SETTINGS), mock.patch.object(plugin_api, 'AI_ROOT', root):
                self.assertEqual(self.api.ai.context("fs:CLAUDE.md"), "Regeln")
                self.assertEqual(self.api.ai.context("fs:iot/notes.txt"), "IoT")

                for source in ["fs:../secret.md", "fs:iot/../../secret.md", "fs:" + os.path.join(tmp, "secret.md"),
                        "fs:link.md", "fs:script.py", "fs:big.md", "fs:", "CLAUDE.md", "xx:CLAUDE.md"]:
                    with self.assertRaises(exceptions.RestApiBadRequest, msg=source):
                        self.api.ai.context(source)

                with self.assertRaises(exceptions.RestApiNotFound):
                    self.api.ai.context("fs:missing.md")

        with mock.patch.object(plugin_api, 'File') as file:
            file.return_value.read_file.return_value={"text": "aus der DB", "file": None}
            self.assertEqual(self.api.ai.context("db:/ai/core.md"), "aus der DB")
            file.return_value.read_file.assert_called_with(self.context, "/ai/core.md")

            file.return_value.read_file.return_value={"text": None, "file": "Bytes äö".encode("utf-8")}
            self.assertEqual(self.api.ai.context("db:/ai/core.md"), "Bytes äö")

            file.return_value.read_file.return_value=None
            with self.assertRaises(exceptions.RestApiNotFound):
                self.api.ai.context("db:/ai/missing.md")

    def test_setting_get_value_secret(self):
        with mock.patch.object(plugin_api, 'Setting') as setting, \
                mock.patch.object(plugin_api.Permission, 'is_admin', return_value=False):
            for secret in ("ai.api_key", "notification.nc_talk.app_password"):
                with self.assertRaises(RestApiNotAllowed, msg=secret):
                    self.api.setting.get_value(secret)
            setting.get_value.assert_not_called()
            self.api.setting.get_value("ai.model")
            setting.get_value.assert_called_with(self.context, "ai.model", '')

        with mock.patch.object(plugin_api, 'Setting') as setting, \
                mock.patch.object(plugin_api.Permission, 'is_admin', return_value=True):
            setting.get_value.return_value="k"
            self.assertEqual(self.api.setting.get_value("ai.api_key"), "k")

    def test_template_register_function(self):
        fn=lambda: "x"
        self.api.template.register_function("__test_fn", fn)
        try:
            self.assertIs(plugin_api.JinjaEnvironment._template_functions["__test_fn"], fn)
        finally:
            del plugin_api.JinjaEnvironment._template_functions["__test_fn"]

    def test_template_register_filter(self):
        fn=lambda v: v
        self.api.template.register_filter("__test_filter", fn)
        try:
            self.assertIs(plugin_api.JinjaEnvironment._filters["__test_filter"], fn)
        finally:
            del plugin_api.JinjaEnvironment._filters["__test_filter"]

    def test_template_from_file(self):
        with mock.patch.object(plugin_api, 'JinjaTemplate') as template:
            self.api.template.from_file("a.htm")
            template.create_file_template.assert_called_with(self.context, "a.htm")

    # json, instance_id, errors, context

    def test_json_serial(self):
        self.assertEqual(json.dumps({"d": decimal.Decimal("1.5")}, default=self.api.json.serial), '{"d": "1.5"}')

    def test_json_dumps(self):
        text=self.api.json.dumps({"d": datetime.date(2026, 12, 2), "n": decimal.Decimal("2")})
        self.assertEqual(json.loads(text)["d"][:10], "2026-12-02")

    def test_json_merge(self):
        self.assertEqual(self.api.json.merge({"a": 1}, {"b": 2}), {"a": 1, "b": 2})

    def test_instance_id(self):
        with mock.patch.object(plugin_api.AppInfo, 'get_current_config', return_value="inst1") as config:
            api=PluginApi(self.context, self.proxy, {}, "m")
            config.assert_called_with("instance", "id", "_")
            self.assertEqual(api.instance_id, "inst1")

    def test_errors(self):
        self.assertIs(self.api.errors.NotAllowed, exceptions.RestApiNotAllowed)
        self.assertIs(self.api.errors.BadRequest, exceptions.RestApiBadRequest)
        self.assertIs(self.api.errors.NotFound, exceptions.RestApiNotFound)
        self.assertIs(self.api.errors.ActionNotRegistered, exceptions.ActionNotRegistered)
        self.assertIs(self.api.errors.WrongFetchMode, exceptions.WrongFetchMode)
        self.assertFalse(hasattr(self.api.errors, "PluginApiMisuse"))

    def test_context(self):
        self.assertIs(self.api.context, self.proxy)


if __name__ == '__main__':
    unittest.main()
