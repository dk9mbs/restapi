import os
import sys
import tempfile
import unittest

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
# params['data'][<field>]['old_value'] for update plugins without audit log
# (services/database.py): only when the update changes exactly one record.
#
PLUGIN_CODE="""
import copy

calls=[]

def execute(context, plugin_context, params):
    calls.append({"type": plugin_context['type'], "params": copy.deepcopy(params)})
"""

MODULE="test_plugin_old_value_module"
HANDLER_IDS=[900321,900322]
IDS=[900331,900332,900333]

class TestPluginOldValue(unittest.TestCase):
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
            VALUES (%s,%s,'dummy','update',%s,10,0)"""
        for id,type in zip(HANDLER_IDS, ['before','after']):
            exec_raw_sql(self.context, sql, [id, MODULE, type], 0, False)

        self._remove_rows()
        for id in IDS:
            exec_raw_sql(self.context, "INSERT INTO dummy (id,name,Port) VALUES (%s,%s,%s)", [id, f"old_{id}", 4713], 0, False)

        # dummy has the audit log switched on: switch it off for these tests
        row=exec_raw_sql(self.context, "SELECT enable_audit_log FROM api_table WHERE alias='dummy'", [], 1, False)
        self._audit_log=row['enable_audit_log']
        self._set_audit_log(0)
        self.context.commit()

        import test_plugin_old_value_module
        self.module=test_plugin_old_value_module
        self.module.calls.clear()

    def tearDown(self):
        self._remove_rows()
        self._remove_handlers()
        self._set_audit_log(self._audit_log)
        exec_raw_sql(self.context, "DELETE FROM api_audit_log WHERE table_name='dummy' AND record_id BETWEEN '900331' AND '900339'", [], 0, False)
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _set_audit_log(self, value):
        exec_raw_sql(self.context, "UPDATE api_table SET enable_audit_log=%s WHERE alias='dummy'", [value], 0, False)

    def _remove_handlers(self):
        ids=",".join(str(x) for x in HANDLER_IDS)
        exec_raw_sql(self.context, f"DELETE FROM api_process_log WHERE event_handler_id IN ({ids})", [], 0, False)
        exec_raw_sql(self.context, f"DELETE FROM api_event_handler WHERE id IN ({ids})", [], 0, False)

    def _remove_rows(self):
        exec_raw_sql(self.context, "DELETE FROM dummy WHERE id BETWEEN 900331 AND 900339", [], 0, False)

    def _exec(self, xml):
        return DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)

    def _params(self, type):
        return [call['params'] for call in self.module.calls if call['type']==type]

    def test_001_single_record(self):
        self._exec(f"""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="new"/><field name="Port" value="1"/></fields>
            <filter><condition field="id" value="{IDS[0]}"/></filter></restapi>""")
        for type in ('before','after'):
            data=self._params(type)[0]['data']
            self.assertEqual(data['name']['old_value'], f"old_{IDS[0]}")
            self.assertEqual(data['name']['value'], "new")
            self.assertEqual(str(data['Port']['old_value']), "4713")
        row=exec_raw_sql(self.context, "SELECT name FROM dummy WHERE id=%s", [IDS[0]], 1, False)
        self.assertEqual(row['name'], "new")

    def test_002_several_records(self):
        self._exec("""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="new"/></fields>
            <filter><condition field="Port" value="4713"/></filter></restapi>""")
        before=self._params('before')[0]
        self.assertEqual(sorted(before['affected_record_ids']), IDS)
        self.assertIsNone(before['data']['name']['old_value'])

    def test_003_no_match(self):
        self._exec("""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="new"/></fields>
            <filter><condition field="Port" value="-4713"/></filter></restapi>""")
        self.assertIsNone(self._params('before')[0]['data']['name']['old_value'])

    def test_004_single_record_by_filter(self):
        exec_raw_sql(self.context, "UPDATE dummy SET Port=4714 WHERE id=%s", [IDS[1]], 0, False)
        self.context.commit()
        self._exec("""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="new"/></fields>
            <filter><condition field="Port" value="4714"/></filter></restapi>""")
        self.assertEqual(self._params('before')[0]['data']['name']['old_value'], f"old_{IDS[1]}")

    def test_005_fetchsql(self):
        parser=FetchSqlParser(f"UPDATE dummy SET name='new' WHERE id={IDS[2]}", self.context)
        DatabaseServices.exec(parser, self.context)
        self.assertEqual(self._params('before')[0]['data']['name']['old_value'], f"old_{IDS[2]}")

    def test_006_orm(self):
        sql={"where": "id=%s", "fields": "*", "main_table": "dummy", "main_table_alias": "dummy",
            "orderby": "", "data": {"name": "new"}, "sql_type": "UPDATE", "query_vars": [IDS[0]]}
        DatabaseServices.exec(OrmParser(sql, self.context), self.context)
        self.assertEqual(self._params('before')[0]['data']['name']['old_value'], f"old_{IDS[0]}")

    def test_007_audit_log_unchanged(self):
        # with audit log the old values come from the audit log path as before
        self._set_audit_log(-1)
        self.context.commit()
        self._exec(f"""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="new"/></fields>
            <filter><condition field="id" value="{IDS[0]}"/></filter></restapi>""")
        self.assertEqual(self._params('before')[0]['data']['name']['old_value'], f"old_{IDS[0]}")

    def test_008_identifier_check(self):
        parser=FetchXmlParser(f"""<restapi type="update"><table name="dummy"/>
            <fields><field name="name" value="new"/></fields>
            <filter><condition field="id" value="{IDS[0]}"/></filter></restapi>""", self.context)
        with self.assertRaises(NameError):
            parser.get_select_record("id;x")

if __name__ == '__main__':
    unittest.main()
