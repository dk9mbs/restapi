"""
Plugin facade (services/plugin_api.py), context proxy and endpoints of actions
with database (see docs/plugin-api.md, 9.2, 9.3 and 9.5).

The test plugins are written to a temporary directory and registered in
api_event_handler (ids 900201...), both are removed after each test.
"""
import io
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

from flask import g

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.exceptions import (ActionNotRegistered, RestApiBadRequest, RestApiNotAllowed, RestApiNotFound,
    PluginApiMisuse)
from core.fetchsqlparser import FetchSqlParser
from core.setting import Setting
from core.plugin import Plugin, AsyncWrapper, call_plugin
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi

# new form, raise_exception: True. Actions: input['cmd'] selects the behaviour.
PLUGIN_NEW="""
import threading
from core.appinfo import AppInfo

calls=[]
seen={}
done=threading.Event()

def config():
    return {"raise_exception": True}

def _visible(setting):
    cnn=AppInfo.create_connection()
    try:
        cur=cnn.cursor()
        cur.execute("SELECT id FROM api_setting WHERE setting=%s", [setting])
        return cur.fetchone()!=None
    finally:
        cnn.close()

def _status_info(process_id):
    cnn=AppInfo.create_connection()
    try:
        cur=cnn.cursor()
        cur.execute("SELECT status_info FROM api_process_log WHERE id=%s", [process_id])
        return cur.fetchone()['status_info']
    finally:
        cnn.close()

def _insert_setting(api, setting):
    api.db.fetchxml(f'''<restapi type="insert"><table name="api_setting"/><fields>
        <field name="setting" value="{api.db.escape(setting)}"/><field name="value" value="1"/>
        <field name="description" value="tpa"/></fields></restapi>''')

def _commit(api, setting):
    _insert_setting(api, setting)
    before=_visible(setting)
    api.db.commit()
    return {"visible_before": before, "visible_after": _visible(setting)}

def execute(context, plugin_context, params, api):
    calls.append((plugin_context['publisher'], plugin_context['type']))
    seen['context']=context
    seen['api']=api

    data=params.get('data')
    if isinstance(data, dict):
        if 'name' in data and data['name']['value']=='__tpa_cancel__':
            api.process.cancel()
        return

    input=params['input']
    output=params['output']
    cmd=input.get('cmd', 'echo')

    if plugin_context['run_async']!=0:
        seen['async_session_id']=context.get_session_id()
        seen['async_files']=api.request.files()
        if cmd=='commit':
            seen['async_commit']=_commit(api, '__tpa_commit_async')
        done.set()
        return

    if cmd=='echo':
        output['input']=dict(input)
        output['before']=True
    elif cmd=='raise_notfound':
        raise api.errors.NotFound("device not found")
    elif cmd=='raise_badrequest':
        raise api.errors.BadRequest("bad value")
    elif cmd=='raise_notallowed':
        raise api.errors.NotAllowed("not yours")
    elif cmd=='raise_other':
        raise Exception("secret detail")
    elif cmd=='get_connection':
        context.get_connection()
    elif cmd=='call':
        output['called']=api.action.call(input['target'], input.get('target_input', {}),
            required=input.get('required', True))
    elif cmd=='cancel':
        api.process.cancel()
    elif cmd=='files':
        output['files']=[[f.filename, f.read().decode()] for f in api.request.files(input.get('field', 'file'))]
        if 'inner' in input:
            output['inner']=api.action.call(input['inner'], {"cmd": "files"})['files']
    elif cmd=='commit':
        output.update(_commit(api, '__tpa_commit_sync'))
    elif cmd=='status':
        _insert_setting(api, '__tpa_status')
        api.process.set_status_info("half done")
        output['status_info']=_status_info(plugin_context['process_id'])
        output['row_visible']=_visible('__tpa_status')
"""

# new form, after plugin: sees the output of the before plugins
PLUGIN_AFTER="""
calls=[]

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    calls.append(plugin_context['publisher'])
    params['output']['after']=sorted(params['output'].keys())
"""

# old form
PLUGIN_OLD="""
seen={}

def execute(context, plugin_context, params):
    seen['context']=context
    params['output']['old']=True
"""

# new form without raise_exception
PLUGIN_NORAISE="""
calls=[]

def execute(context, plugin_context, params, api):
    calls.append(plugin_context['publisher'])
    if params['input'].get('cmd')=='raise':
        raise Exception("noraise failed")
    params['output']['noraise']=True
"""

# new form, handler for the elements of an XML (api.xml.read, docs/xml-import.md)
PLUGIN_XML="""
calls=[]

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    g=params['globals']
    calls.append((plugin_context['publisher'], plugin_context['type'], params['tag'], params['text'],
        params['attrib'], params['is_item'], g['path'], sorted(params['stack'])))
    g['count']=g.get('count', 0)+1
"""

MODULES={"tpa_new": PLUGIN_NEW, "tpa_after": PLUGIN_AFTER, "tpa_old": PLUGIN_OLD, "tpa_noraise": PLUGIN_NORAISE,
    "tpa_xml": PLUGIN_XML}

# id, module, publisher, event, type, run_async
HANDLERS=[
    (900201, "tpa_new", "tpa_echo", "execute", "before", 0),
    (900202, "tpa_after", "tpa_echo", "execute", "after", 0),
    (900203, "tpa_after", "tpa_after_only", "execute", "after", 0),
    (900204, "tpa_old", "tpa_old_action", "execute", "before", 0),
    (900205, "tpa_noraise", "tpa_noraise", "execute", "before", 0),
    (900206, "tpa_noraise", "tpa_async_noraise", "execute", "before", -1),
    (900207, "tpa_new", "tpa_async", "execute", "before", -1),
    (900208, "tpa_new", "tpa_inner", "execute", "before", 0),
    (900209, "tpa_new", "dummy", "insert", "before", 0),
    (900210, "tpa_old", "tpa_mixed", "execute", "before", 0),
    (900211, "tpa_noraise", "tpa_mixed", "execute", "before", 0),
    (900212, "tpa_new", "tpa_files", "execute", "before", 0),
    (900213, "tpa_new", "tpa_files", "execute", "before", -1),
    (900214, "tpa_xml", ".ORDER", "tpa_xml", "before", 0),
    (900215, "tpa_xml", ".ORDER", "tpa_xml", "after", 0),
    (900216, "tpa_xml", ".ORDER.ITEM.QTY", "tpa_xml", "before", 0),
    (900217, "tpa_xml", ".ORDER.ITEM", "tpa_xml", "after", 0),
    (900218, "api_xml_generic_import", "textfileimport2_tpa_xml", "post", "before", 0),
]
HANDLER_IDS=[h[0] for h in HANDLERS]

MCP_USER_ID=101

def _wait_for_async_plugins():
    for thread in threading.enumerate():
        if isinstance(thread, AsyncWrapper):
            thread.join(20)


class _PluginApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._dir=tempfile.TemporaryDirectory()
        for name, code in MODULES.items():
            with open(os.path.join(cls._dir.name, f"{name}.py"), "w") as f:
                f.write(code)
        sys.path.insert(0, cls._dir.name)

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(cls._dir.name)
        for name in MODULES:
            sys.modules.pop(name, None)
        cls._dir.cleanup()

    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        self._saved_api_class=Plugin._api_class
        Plugin.register_api(PluginApi)

        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._cleanup()
        sql="""INSERT INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async)
            VALUES (%s,%s,%s,%s,%s,10,%s)"""
        for handler in HANDLERS:
            exec_raw_sql(self.context, sql, list(handler), 0, False)
        self.context.commit()

        import tpa_new, tpa_after, tpa_old, tpa_noraise, tpa_xml
        self.xml=tpa_xml
        self.xml.calls.clear()
        self.new=tpa_new
        self.after=tpa_after
        self.old=tpa_old
        self.noraise=tpa_noraise
        self.new.calls.clear()
        self.new.seen.clear()
        self.new.done.clear()
        self.after.calls.clear()
        self.old.seen.clear()
        self.noraise.calls.clear()

    def tearDown(self):
        _wait_for_async_plugins()
        Plugin._api_class=self._saved_api_class
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        ids=",".join(str(x) for x in HANDLER_IDS)
        exec_raw_sql(self.context, f"DELETE FROM api_process_log WHERE event_handler_id IN ({ids})", [], 0, False)
        exec_raw_sql(self.context, f"DELETE FROM api_event_handler WHERE id IN ({ids})", [], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_setting WHERE setting LIKE '\\_\\_tpa%%'", [], 0, False)
        exec_raw_sql(self.context, "DELETE FROM dummy WHERE name='__tpa_cancel__'", [], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_file WHERE path LIKE '/tpa/%%'", [], 0, False)

    def _api(self, context=None, plugin_context=None):
        if context==None:
            context=self.context
        return PluginApi(context, ContextProxy(context), plugin_context or {}, "test_plugin_api")

    def _process_logs(self, handler_id):
        return exec_raw_sql(self.context, "SELECT status_id, error_text, status_info, request_msg FROM api_process_log WHERE event_handler_id=%s",
            [handler_id], 0, False) or []

    def _mcp_context(self):
        parser=FetchSqlParser(f"SELECT password FROM api_user WHERE id={MCP_USER_ID}", self.context)
        rs=DatabaseServices.exec(parser, self.context, run_as_system=True, fetch_mode=1)
        self.assertIsNotNone(rs.get_result(), "user 'mcp' (id 101) missing - run install/db/basedata.sql")
        session_id=AppInfo.login("mcp", rs.get_result()['password'])
        return AppInfo.create_context(session_id)


class TestPluginApiMechanics(_PluginApiTestCase):
    def test_old_form_gets_real_context(self):
        output=Plugin.execute_action(self.context, "tpa_old_action", {})
        self.assertEqual(output, {"old": True})
        self.assertIs(self.old.seen['context'], self.context)

    def test_new_form_gets_proxy_and_api(self):
        Plugin.execute_action(self.context, "tpa_echo", {})
        self.assertIsInstance(self.new.seen['context'], ContextProxy)
        self.assertIsInstance(self.new.seen['api'], PluginApi)
        self.assertIs(self.new.seen['api'].context, self.new.seen['context'])

    def test_async_uses_thread_context(self):
        Plugin.execute_action(self.context, "tpa_async", {})
        self.assertTrue(self.new.done.wait(20))
        self.assertNotEqual(self.new.seen['async_session_id'], self.context.get_session_id())

    def test_without_register_api(self):
        Plugin._api_class=None
        output=Plugin.execute_action(self.context, "tpa_mixed", {})
        self.assertEqual(output, {"old": True})
        self.assertEqual(self.noraise.calls, [])
        log=self._process_logs(900211)
        self.assertEqual(log[0]['status_id'], 20)
        self.assertIn("plugin api not registered", log[0]['error_text'])
        self.assertEqual(self._process_logs(900210)[0]['status_id'], 10)

    def test_exception_logged(self):
        Plugin.execute_action(self.context, "tpa_noraise", {"cmd": "raise"})
        log=self._process_logs(900205)
        self.assertEqual(log[0]['status_id'], 20)
        self.assertEqual(log[0]['error_text'], "noraise failed")

        # raise_exception: True passes the exception on, as for the old form
        # (the wrapper does not write a final status in this case)
        with self.assertRaisesRegex(Exception, "secret detail"):
            Plugin.execute_action(self.context, "tpa_echo", {"cmd": "raise_other"})
        self.assertEqual(len(self._process_logs(900201)), 1)
        self.assertEqual(self.after.calls, [])


class TestPluginApiDb(_PluginApiTestCase):
    def test_db_fetchxml(self):
        rs=self._api().db.fetchxml('<restapi type="select"><table name="api_user"/></restapi>')
        self.assertGreater(len(rs.get_result()), 0)
        rs=self._api().db.fetchxml('<restapi type="select"><table name="api_user"/><filter><condition field="id" value="1"/></filter></restapi>', fetch_mode=1)
        self.assertIsInstance(rs.get_result(), dict)

        mcp=self._mcp_context()
        try:
            with self.assertRaises(RestApiNotAllowed):
                self._api(mcp).db.fetchxml('<restapi type="select"><table name="api_user"/></restapi>')
            rs=self._api(mcp).db.fetchxml('<restapi type="select"><table name="api_user"/></restapi>', run_as_system=True)
            self.assertGreater(len(rs.get_result()), 0)
        finally:
            AppInfo.save_context(mcp, True)
            AppInfo.logoff(mcp)

    def test_db_fetchsql(self):
        rs=self._api().db.fetchsql("SELECT id FROM api_user WHERE id=1", fetch_mode=1)
        self.assertEqual(rs.get_result()['id'], 1)

    def test_db_by_alias(self):
        api=self._api()
        rs=api.db.by_alias("api_setting", data={"setting": "__tpa_alias", "value": "v", "description": "tpa"}, type="insert")
        id=rs.get_inserted_id()
        rs=api.db.by_alias("api_setting", id=id, fetch_mode=1)
        self.assertEqual(rs.get_result()['setting'], "__tpa_alias")

    def test_db_lookup(self):
        rs=self._api().db.lookup("api_setting", filter_field_name="setting", filter_value="portal.default_portal")
        self.assertIsInstance(rs.get_result(), list)

    def test_db_build_by_alias(self):
        xml=self._api().db.build_by_alias("api_setting", id=1)
        self.assertIn('<restapi type="select">', xml)

    def test_db_insert(self):
        from shared.model import api_activity
        api=self._api()
        activity=api_activity()
        activity.msg_text.value=""
        activity.subject.value="__tpa_activity"
        activity.type_id.value=4
        id=api.db.insert(activity)
        try:
            self.assertIsNotNone(id)
            activity=api.db.objects(api_activity).select().where(api_activity.id==id).to_entity()
            activity.subject.value="__tpa_activity2"
            api.db.update(activity)
            activity=api.db.objects(api_activity).select().where(api_activity.id==id).to_entity()
            self.assertEqual(activity.subject.value, "__tpa_activity2")
        finally:
            exec_raw_sql(self.context, "DELETE FROM api_activity WHERE id=%s", [id], 0, False)

    def test_db_objects(self):
        from shared.model import api_activity
        mcp=self._mcp_context()
        try:
            with self.assertRaises(RestApiNotAllowed):
                self._api(mcp).db.objects(api_activity).select().to_list()
        finally:
            AppInfo.save_context(mcp, True)
            AppInfo.logoff(mcp)

    def test_db_update(self):
        api=self._api()
        id=api.db.by_alias("api_setting", data={"setting": "__tpa_upd", "value": "1", "description": "tpa"}, type="insert").get_inserted_id()
        api.db.by_alias("api_setting", id=id, data={"value": "2"}, type="update")
        self.assertEqual(api.db.by_alias("api_setting", id=id, fetch_mode=1).get_result()['value'], "2")

    def test_db_commit(self):
        output=Plugin.execute_action(self.context, "tpa_echo", {"cmd": "commit"})
        self.assertEqual(output['visible_before'], False)
        self.assertEqual(output['visible_after'], True)

        Plugin.execute_action(self.context, "tpa_async", {"cmd": "commit"})
        self.assertTrue(self.new.done.wait(20))
        self.assertEqual(self.new.seen['async_commit'], {"visible_before": False, "visible_after": True})

    def test_setting_get_value(self):
        api=self._api()
        self.assertEqual(api.setting.get_value("portal.default_portal", "x"),
            exec_raw_sql(self.context, "SELECT value FROM api_setting WHERE setting='portal.default_portal'", [], 0, False)[0]['value'])
        self.assertEqual(api.setting.get_value("__tpa_missing", "dflt"), "dflt")

    def test_meta_table(self):
        api=self._api()
        self.assertEqual(api.meta.table(alias="api_setting")['alias'], "api_setting")
        with self.assertRaises(api.errors.TableMetaDataNotFound):
            api.meta.table(alias="__tpa_unknown")
        self.assertIn("api_setting", [t['alias'] for t in api.meta.all_tables()])
        self.assertGreater(len(api.meta.fields(table_alias="api_setting")), 0)
        self.assertEqual(api.meta.table_info(table_alias="api_setting").table_alias, "api_setting")

    def test_permission_is_admin(self):
        self.assertTrue(self._api().permission.is_admin())
        mcp=self._mcp_context()
        try:
            api=self._api(mcp)
            self.assertFalse(api.permission.is_admin())
            self.assertTrue(api.permission.validate("select", "api_table"))
            self.assertFalse(api.permission.validate("select", "api_user"))
            table_id=api.meta.table(alias="api_table")['id']
            self.assertTrue(api.permission.table_permissions()[table_id]['read'])
            self.assertFalse(api.permission.table_permissions()[table_id]['create'])
        finally:
            AppInfo.save_context(mcp, True)
            AppInfo.logoff(mcp)

    def test_process_set_status_info(self):
        output=Plugin.execute_action(self.context, "tpa_echo", {"cmd": "status"})
        self.assertEqual(output['status_info'], "half done")
        self.assertFalse(output['row_visible'])

    def test_process_cancel(self):
        rs=DatabaseServices.exec(FetchSqlParser("INSERT INTO dummy (name, Port) VALUES ('__tpa_cancel__', 1)", self.context),
            self.context, fetch_mode=0)
        self.assertEqual(rs.get_cursor().rowcount, 0)
        self.assertEqual(exec_raw_sql(self.context, "SELECT id FROM dummy WHERE name='__tpa_cancel__'", [], 0, False), None)

    def test_file_read(self):
        api=self._api()
        upload=mock.MagicMock()
        upload.filename="tpa.txt"
        upload.read.return_value=b"hello"
        self.assertFalse(api.file.exists("/tpa/tpa.txt"))
        api.file.create(upload, "/tpa")
        self.assertTrue(api.file.exists("/tpa/tpa.txt"))
        self.assertEqual(api.file.read("/tpa/tpa.txt")['file'], b"hello")
        upload.read.return_value=b"world"
        api.file.update(upload, "/tpa/tpa.txt")
        self.assertEqual(api.file.read("/tpa/tpa.txt")['file'], b"world")

    def test_file_read_upload(self):
        api=self._api()
        folder=Setting.get_value(self.context, 'upload.file.path', '/tmp/')
        with tempfile.NamedTemporaryFile("wb", dir=folder, prefix="restapi_tpa_", suffix=".csv", delete=False) as f:
            f.write("Empfänger;Betrag\nMüller;1,00\n".encode("cp1252"))
        try:
            self.assertIn("Müller", api.file.read_upload(f.name))
            # the same file over a path that leaves the folder and comes back
            folder_name=os.path.basename(os.path.realpath(folder))
            self.assertIn("Müller", api.file.read_upload(os.path.join(folder, "..", folder_name, os.path.basename(f.name))))
        finally:
            os.remove(f.name)

        with self.assertRaises(RestApiNotFound):
            api.file.read_upload(f.name)
        with self.assertRaises(RestApiNotAllowed):
            api.file.read_upload(os.path.join(folder, "..", "etc", "hostname"))
        with self.assertRaises(RestApiNotAllowed):
            api.file.read_upload(folder)

    def test_file_read_upload_binary(self):
        api=self._api()
        folder=Setting.get_value(self.context, 'upload.file.path', '/tmp/')
        content='<?xml version="1.0" encoding="ISO-8859-1"?><a>Müller</a>'.encode("latin-1")
        with tempfile.NamedTemporaryFile("wb", dir=folder, prefix="restapi_tpa_", suffix=".xml", delete=False) as f:
            f.write(content)
        try:
            self.assertEqual(api.file.read_upload(f.name, binary=True), content)
        finally:
            os.remove(f.name)

    test_file_create=test_file_read
    test_file_update=test_file_read
    test_file_exists=test_file_read

    def test_template_from_string(self):
        api=self._api()
        api.template.register_function("__tpa_fn", lambda: "from fn")
        try:
            self.assertEqual(api.template.from_string("{{ __tpa_fn() }}").render(), "from fn")
        finally:
            from core.jinjaenv import JinjaEnvironment
            del JinjaEnvironment._template_functions["__tpa_fn"]

    def test_template_api_variable(self):
        # every template gets the facade as variable api (docs/plugin-api.md, 12.4)
        from core.jinjaenv import JinjaEnvironment
        from services.jinjatemplate import JinjaTemplate
        JinjaEnvironment.register_template_function("__tpa_kind", lambda a: type(a).__name__)
        try:
            template=JinjaTemplate.create_string_template(self.context, "{{ __tpa_kind(api) }}|{{ api.instance_id }}")
            self.assertEqual(template.render(), f"PluginApi|{AppInfo.get_current_config('instance', 'id', '_')}")

            # the facade works on the context of the template
            template=JinjaTemplate.create_string_template(self.context, "{{ api.context.get_username() }}")
            self.assertEqual(template.render(), self.context.get_username())

            # context stays, a variable api passed to render() has priority
            template=JinjaTemplate.create_string_template(self.context, "{{ __tpa_kind(context) }}|{{ api }}")
            self.assertEqual(template.render({"context": self.context, "api": "own"}), "Context|own")

            # also in templates of plugins (api.template)
            self.assertEqual(self._api().template.from_string("{{ __tpa_kind(api) }}").render(), "PluginApi")
        finally:
            del JinjaEnvironment._template_functions["__tpa_kind"]

    def test_template_without_registered_api(self):
        from services.jinjatemplate import JinjaTemplate
        Plugin._api_class=None
        try:
            self.assertEqual(JinjaTemplate.create_string_template(self.context, "{{ api is defined }}").render(), "False")
        finally:
            Plugin.register_api(PluginApi)

    ORDER_XML="""<?xml version="1.0" encoding="UTF-8"?>
<ORDER id="7">
  <ITEM no="1"><QTY>3</QTY><NAME> Bolt </NAME></ITEM>
  <ITEM no="2"><QTY>5</QTY></ITEM>
</ORDER>"""

    ORDER_CALLS=[
        (".ORDER", "before", "ORDER", "", {"id": "7"}, False, ".ORDER", ["ORDER"]),
        (".ORDER.ITEM.QTY", "before", "QTY", "3", {}, True, ".ORDER.ITEM.QTY", ["ITEM", "ORDER"]),
        (".ORDER.ITEM", "after", "ITEM", "", {"no": "1"}, False, ".ORDER.ITEM", ["ITEM", "ORDER"]),
        (".ORDER.ITEM.QTY", "before", "QTY", "5", {}, True, ".ORDER.ITEM.QTY", ["ITEM", "ORDER"]),
        (".ORDER.ITEM", "after", "ITEM", "", {"no": "2"}, False, ".ORDER.ITEM", ["ITEM", "ORDER"]),
        (".ORDER", "after", "ORDER", "", {"id": "7"}, False, ".ORDER", ["ORDER"]),
    ]

    def test_xml_read(self):
        api=self._api()

        # one event per element and type, globals shared, path of the closing tag restored
        result=api.xml.read(self.ORDER_XML.encode("utf-8"), "tpa_xml", globals={"start": 1})
        self.assertEqual(self.xml.calls, self.ORDER_CALLS)
        self.assertEqual((result['start'], result['count'], result['path']), (1, 6, ".ORDER"))

        # str works as well, an alias renames a tag in the path
        self.xml.calls.clear()
        api.xml.read(self.ORDER_XML.replace("ORDER", "BESTELLUNG"), "tpa_xml", aliases={"BESTELLUNG": "ORDER"})
        self.assertEqual([c[0:2] for c in self.xml.calls], [c[0:2] for c in self.ORDER_CALLS])

        # another event: no handler
        self.xml.calls.clear()
        api.xml.read(self.ORDER_XML, "tpa_xml_other")
        self.assertEqual(self.xml.calls, [])

        # callback for every element, nested elements with the same tag
        paths=[]
        api.xml.read("<A><B><B><C>1</C></B><C>2</C></B><D/></A>", "tpa_xml_other",
            callback=lambda is_item, element, stack, g: paths.append((g['path'], is_item)))
        self.assertEqual(paths, [(".A", False), (".A.B", False), (".A.B.B", False), (".A.B.C", True),
            (".A.B.C", True), (".A.D", True)])

        with self.assertRaises(Exception):
            api.xml.read("<A><B></A>", "tpa_xml_other")

    def test_xml_generic_import(self):
        # upload of /v1.0/import/tpa_xml: textfileimport2_tpa_xml -> api_xml_generic_import
        folder=Setting.get_value(self.context, 'upload.file.path', '/tmp/')
        with tempfile.NamedTemporaryFile("wb", dir=folder, prefix="restapi_tpa_", suffix=".xml", delete=False) as f:
            f.write(self.ORDER_XML.encode("utf-8"))
        try:
            handler=Plugin(self.context, "textfileimport2_tpa_xml", "post")
            handler.execute("before", {"data": {"file_full_name": f.name, "format": "tpa_xml"}})
        finally:
            os.remove(f.name)
        self.assertEqual(self.xml.calls, self.ORDER_CALLS)

        # invalid XML: the upload fails (raise_exception)
        with tempfile.NamedTemporaryFile("wb", dir=folder, prefix="restapi_tpa_", suffix=".xml", delete=False) as f:
            f.write(b"<ORDER><ITEM></ORDER>")
        try:
            with self.assertRaises(Exception):
                handler.execute("before", {"data": {"file_full_name": f.name, "format": "tpa_xml"}})
        finally:
            os.remove(f.name)

        # missing params
        import api_xml_generic_import
        with self.assertRaises(RestApiBadRequest):
            call_plugin(api_xml_generic_import.execute, self.context, {}, {"data": {"format": "tpa_xml"}})


class TestPluginApiAction(_PluginApiTestCase):
    def test_action_call(self):
        api=self._api()
        output=api.action.call("tpa_echo", {"a": 1})
        self.assertEqual(output['input'], {"a": 1})
        self.assertEqual(output['after'], ['before', 'input'])

        # old form
        self.assertEqual(api.action.call("tpa_old_action", {}), {"old": True})

    def test_action_call_missing(self):
        api=self._api()
        with self.assertRaises(ActionNotRegistered) as cm:
            api.action.call("tpa_missing", {})
        self.assertEqual(cm.exception.action, "tpa_missing")
        self.assertIsNone(api.action.call("tpa_missing", {}, required=False))

        # missing further down the chain: required=False does not catch it
        with self.assertRaises(ActionNotRegistered) as cm:
            api.action.call("tpa_inner", {"cmd": "call", "target": "tpa_missing"}, required=False)
        self.assertEqual(cm.exception.action, "tpa_missing")

    def test_action_call_exceptions(self):
        api=self._api()
        with self.assertRaisesRegex(RestApiNotFound, "device not found"):
            api.action.call("tpa_inner", {"cmd": "call", "target": "tpa_echo", "target_input": {"cmd": "raise_notfound"}})
        with self.assertRaisesRegex(Exception, "secret detail"):
            api.action.call("tpa_echo", {"cmd": "raise_other"})

    def test_action_before_after(self):
        # after is skipped after cancel and after a propagated exception
        Plugin.execute_action(self.context, "tpa_echo", {"cmd": "cancel"})
        self.assertEqual(self.after.calls, [])
        with self.assertRaises(Exception):
            Plugin.execute_action(self.context, "tpa_echo", {"cmd": "raise_other"})
        self.assertEqual(self.after.calls, [])

        # an action with only an after plugin runs
        self.assertEqual(Plugin.execute_action(self.context, "tpa_after_only", {}), {"after": []})


class TestPluginApiEndpoint(_PluginApiTestCase):
    def setUp(self):
        super().setUp()
        from api.action import get_endpoint
        AppInfo.get_api().add_resource(get_endpoint(), "/v1.0/action/<action>")

        context=self.context
        @AppInfo.get_app().before_request
        def before_request():
            g.context=context

        self.client=AppInfo.get_app().test_client()

    def _register(self, url, action, methods=['POST']):
        self._api().endpoint.register(url, action, methods=methods)

    def test_endpoint_register(self):
        self._register("/tpa/v1.0/echo/<device>", "tpa_echo")
        response=self.client.post("/tpa/v1.0/echo/d1?q=2&device=x&q=3", json={"b": 1, "q": 9, "device": "y"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['input'], {"device": "d1", "q": "2", "b": 1})
        self.assertEqual(response.get_json()['after'], ['before', 'input'])

        names=[rule.endpoint for rule in AppInfo.get_app().url_map.iter_rules() if rule.rule.startswith("/tpa/")]
        self.assertEqual(len(names), 1)
        self.assertNotIn(".", names[0].split(".", 1)[1])

    def test_endpoint_errors(self):
        self._register("/tpa/err", "tpa_echo")
        for cmd, status in [("raise_badrequest", 400), ("raise_notallowed", 403), ("raise_notfound", 404),
                ("raise_other", 500), ("get_connection", 500)]:
            for url in ["/tpa/err", "/api/v1.0/action/tpa_echo"]:
                response=self.client.post(url, json={"cmd": cmd})
                self.assertEqual(response.status_code, status, f"{url} {cmd}")
                if status==500:
                    self.assertNotIn("secret detail", response.get_data(as_text=True))
                    self.assertNotIn("get_connection", response.get_data(as_text=True))
                else:
                    self.assertNotIn("Exception", response.get_data(as_text=True))

    def test_endpoint_not_registered(self):
        self._register("/tpa/missing", "tpa_missing")
        self.assertEqual(self.client.post("/tpa/missing", json={}).status_code, 404)
        self.assertEqual(self.client.post("/api/v1.0/action/tpa_missing", json={}).status_code, 404)

        # a missing action called inside is an error of the installation: 500
        self._register("/tpa/inner", "tpa_inner")
        response=self.client.post("/tpa/inner", json={"cmd": "call", "target": "tpa_missing"})
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("tpa_missing", response.get_data(as_text=True))
        response=self.client.post("/tpa/inner", json={"cmd": "call", "target": "tpa_echo", "target_input": {"cmd": "raise_notfound"}})
        self.assertEqual(response.status_code, 404)

    def test_action_endpoint(self):
        # POST /v1.0/action: without json 400, before and after
        self.assertEqual(self.client.post("/api/v1.0/action/tpa_echo", data="x", content_type="text/plain").status_code, 400)
        self.assertEqual(self.client.post("/api/v1.0/action/tpa_echo").status_code, 400)
        response=self.client.post("/api/v1.0/action/tpa_echo", json={"a": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"input": {"a": 1}, "before": True, "after": ['before', 'input']})

    def test_endpoint_body(self):
        self._register("/tpa/body/<device>", "tpa_echo")
        self.assertEqual(self.client.post("/tpa/body/d1", data="[1]", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post("/tpa/body/d1", data="5", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post("/tpa/body/d1", data="{x", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post("/tpa/body/d1", data="x", content_type="text/plain").status_code, 400)
        self.assertEqual(self.new.calls, [])

        response=self.client.post("/tpa/body/d1?q=1")
        self.assertEqual(response.get_json()['input'], {"device": "d1", "q": "1"})

        response=self.client.post("/tpa/body/d1", data={"f": "1", "device": "x"})
        self.assertEqual(response.get_json()['input'], {"device": "d1", "f": "1"})

    def test_request_files(self):
        self._register("/tpa/upload", "tpa_files")
        data={"cmd": "files", "inner": "tpa_inner",
            "file": (io.BytesIO(b"content-123"), "a.txt"), "other": (io.BytesIO(b"x"), "b.txt")}
        response=self.client.post("/tpa/upload", data=data, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 200)
        output=response.get_json()
        self.assertEqual(output['input'] if 'input' in output else None, None)
        self.assertEqual(output['files'], [["a.txt", "content-123"]])
        self.assertEqual(output['inner'], [["a.txt", ""]])

        self.assertTrue(self.new.done.wait(20))
        self.assertEqual(self.new.seen['async_files'], [])
        self.assertIsNone(self.context.get_userdata("$request_files"))
        for log in self._process_logs(900212):
            self.assertNotIn("content-123", log['request_msg'])
            self.assertIn('"cmd": "files"', log['request_msg'])

        # outside of an endpoint: no files
        self.assertEqual(Plugin.execute_action(self.context, "tpa_inner", {"cmd": "files"})['files'], [])

    def test_request_files_reset_on_error(self):
        self._register("/tpa/upload_err", "tpa_echo")
        data={"cmd": "raise_other", "file": (io.BytesIO(b"x"), "a.txt")}
        self.assertEqual(self.client.post("/tpa/upload_err", data=data, content_type="multipart/form-data").status_code, 500)
        self.assertIsNone(self.context.get_userdata("$request_files"))

    def test_endpoint_methods(self):
        self._register("/tpa/m", "tpa_echo", methods=['get'])
        self._register("/tpa/m", "tpa_old_action", methods=['delete'])
        self.assertIn("before", self.client.get("/tpa/m").get_json())
        self.assertEqual(self.client.delete("/tpa/m").get_json(), {"old": True})
        self.assertEqual(self.client.post("/tpa/m").status_code, 405)

        self._register("/tpa/other", "tpa_old_action")
        self.assertEqual(self.client.post("/tpa/other").get_json(), {"old": True})

    def test_endpoint_warning(self):
        api=self._api()
        with mock.patch.object(api.log, 'warning') as warning:
            api.endpoint.register("/tpa/w1", "tpa_noraise")
            self.assertEqual(warning.call_count, 1)
            warning.reset_mock()
            api.endpoint.register("/tpa/w2", "tpa_async_noraise")
            api.endpoint.register("/tpa/w3", "tpa_missing")
            api.endpoint.register("/tpa/w4", "tpa_echo")
            warning.assert_not_called()


if __name__ == '__main__':
    unittest.main()
