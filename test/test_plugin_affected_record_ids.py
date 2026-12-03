import os
import sys
import tempfile
import unittest
from unittest import mock

from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.plugin_api import PluginApi
from core.fetchxmlparser import FetchXmlParser
from core.fetchsqlparser import FetchSqlParser
from core.ormparser import OrmParser
from core.sql import exec_raw_sql
from services.database import DatabaseServices

#
# params['affected_record_ids'] for update and delete plugins (services/database.py)
#
PLUGIN_CODE="""
import copy

calls=[]

def execute(context, plugin_context, params):
    calls.append({"type": plugin_context['type'], "params": copy.deepcopy(params)})
    data=params.get('data', None)
    if isinstance(data, dict) and 'name' in data and data['name']['value']=='__cancel__':
        plugin_context['cancel']=True
"""

MODULE="test_plugin_affected_record_ids_module"
HANDLER_IDS=[900301,900302,900303,900304]
IDS=[900311,900312,900313]
SETTING="core.plugin.max_affected_record_ids"

class TestPluginAffectedRecordIds(unittest.TestCase):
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

        self._remove_handlers()
        sql="""INSERT INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async)
            VALUES (%s,%s,'dummy',%s,%s,10,0)"""
        handlers=[('update','before'),('update','after'),('delete','before'),('insert','before')]
        for id,(event,type) in zip(HANDLER_IDS, handlers):
            exec_raw_sql(self.context, sql, [id, MODULE, event, type], 0, False)

        self._remove_rows()
        for id in IDS:
            exec_raw_sql(self.context, "INSERT INTO dummy (id,name,Port) VALUES (%s,%s,%s)", [id, f"affected_{id}", 4712], 0, False)

        self._setting=exec_raw_sql(self.context, "SELECT value FROM api_setting WHERE setting=%s", [SETTING], 1, False)
        self.context.commit()

        import test_plugin_affected_record_ids_module
        self.module=test_plugin_affected_record_ids_module
        self.module.calls.clear()

    def tearDown(self):
        self._remove_rows()
        self._remove_handlers()
        self._restore_setting()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _remove_handlers(self):
        ids=",".join(str(x) for x in HANDLER_IDS)
        exec_raw_sql(self.context, f"DELETE FROM api_process_log WHERE event_handler_id IN ({ids})", [], 0, False)
        exec_raw_sql(self.context, f"DELETE FROM api_event_handler WHERE id IN ({ids})", [], 0, False)

    def _remove_rows(self):
        exec_raw_sql(self.context, "DELETE FROM dummy WHERE id BETWEEN 900311 AND 900319", [], 0, False)

    def _set_setting(self, value):
        exec_raw_sql(self.context, """INSERT INTO api_setting (setting,value,description,solution_id) VALUES (%s,%s,'test',1)
            ON DUPLICATE KEY UPDATE value=%s""", [SETTING, value, value], 0, False)

    def _restore_setting(self):
        if self._setting==None:
            exec_raw_sql(self.context, "DELETE FROM api_setting WHERE setting=%s", [SETTING], 0, False)
        else:
            self._set_setting(self._setting['value'])

    def _exec(self, xml):
        return DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)

    def _params(self, type):
        return [call['params'] for call in self.module.calls if call['type']==type]

    def test_001_update_by_id(self):
        self._exec(f"""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="changed"/></fields>
            <filter><condition field="id" value="{IDS[0]}"/></filter></restapi>""")
        before=self._params('before')[0]
        after=self._params('after')[0]
        self.assertEqual(before['affected_record_ids'], [IDS[0]])
        self.assertEqual(before['id_field_name'], 'id')
        self.assertEqual(after['affected_record_ids'], [IDS[0]])
        self.assertNotIn('affected_record_ids_truncated', before)

    def test_002_update_by_filter(self):
        self._exec("""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="changed"/></fields>
            <filter><condition field="Port" value="4712"/></filter></restapi>""")
        self.assertEqual(sorted(self._params('before')[0]['affected_record_ids']), IDS)

    def test_003_update_no_match(self):
        self._exec("""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="changed"/></fields>
            <filter><condition field="Port" value="-4712"/></filter></restapi>""")
        self.assertEqual(self._params('before')[0]['affected_record_ids'], [])

    def test_004_delete_by_id(self):
        self._exec(f"""<restapi type="delete"><table name="dummy"/>
            <filter><condition field="id" value="{IDS[1]}"/></filter></restapi>""")
        before=self._params('before')[0]
        self.assertEqual(before['affected_record_ids'], [IDS[1]])
        self.assertEqual(before['data'], {})
        rows=exec_raw_sql(self.context, "SELECT id FROM dummy WHERE id=%s", [IDS[1]], 0, False)
        self.assertIsNone(rows)

    def test_005_no_plugins(self):
        self._remove_handlers()
        self.context.commit()
        with mock.patch.object(DatabaseServices, '_set_affected_record_ids') as patched:
            self._exec(f"""<restapi type="delete"><table name="dummy"/>
                <filter><condition field="id" value="{IDS[2]}"/></filter></restapi>""")
            patched.assert_not_called()

    def test_006_insert(self):
        self._exec("""<restapi type="insert"><table name="dummy"/><fields>
            <field name="id" value="900314"/><field name="name" value="insert"/><field name="Port" value="1"/>
            </fields></restapi>""")
        self.assertNotIn('affected_record_ids', self._params('before')[0])

    def test_007_truncated(self):
        self._set_setting('2')
        self.context.commit()
        self._exec("""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="changed"/></fields>
            <filter><condition field="Port" value="4712"/></filter></restapi>""")
        before=self._params('before')[0]
        self.assertIsNone(before['affected_record_ids'])
        self.assertTrue(before['affected_record_ids_truncated'])

    def test_008_limit_reached_not_truncated(self):
        self._set_setting('3')
        self.context.commit()
        self._exec("""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="changed"/></fields>
            <filter><condition field="Port" value="4712"/></filter></restapi>""")
        self.assertEqual(sorted(self._params('before')[0]['affected_record_ids']), IDS)

    def test_009_cancel(self):
        self._exec(f"""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="__cancel__"/></fields>
            <filter><condition field="id" value="{IDS[0]}"/></filter></restapi>""")
        self.assertEqual(self._params('before')[0]['affected_record_ids'], [IDS[0]])
        self.assertEqual(self._params('after'), [])

    def test_010_fetchsql(self):
        parser=FetchSqlParser(f"DELETE FROM dummy WHERE id IN ({IDS[0]},{IDS[2]})", self.context)
        DatabaseServices.exec(parser, self.context)
        self.assertEqual(sorted(self._params('before')[0]['affected_record_ids']), [IDS[0], IDS[2]])

    def test_011_orm(self):
        sql={"where": "Port=%s", "fields": "*", "main_table": "dummy", "main_table_alias": "dummy",
            "orderby": "", "data": {}, "sql_type": "DELETE", "query_vars": [4712]}
        DatabaseServices.exec(OrmParser(sql, self.context), self.context)
        self.assertEqual(sorted(self._params('before')[0]['affected_record_ids']), IDS)

if __name__ == '__main__':
    unittest.main()
