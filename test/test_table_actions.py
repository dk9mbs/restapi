import unittest
from xml.sax.saxutils import escape

from config import CONFIG
from core.appinfo import AppInfo
from core.exceptions import RestApiBadRequest, RestApiNotAllowed, RestApiNotFound
from core.fetchsqlparser import FetchSqlParser
from core.fetchxmlparser import FetchXmlParser
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi

#
# Table actions (docs/table-actions.md): api_table_action_list, api_table_action_execute
# and the checks of api_table_action_validate.
#
# Target action: test_table_action_echo, an inline code handler that returns its input
# and the user. Table dummy_alias (rows 900641..900642) for root, api_table for the
# non-admin user 'mcp' (id 101, basedata.sql: may read api_table, not change it).
# Table actions tta_*.
#
ACTION="test_table_action_echo"
ECHO="params['output']['echo']=dict(params['input']); params['output']['user']=context.get_username()"
TABLE="dummy_alias"
RECORD=900641
MCP_USER_ID=101

class TestTableActions(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._cleanup()
        exec_raw_sql(self.context, """INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,inline_code,solution_id)
            VALUES ('api_exec_inline_code',%s,'execute','before',%s,1)""", [ACTION, ECHO], 0, False)
        for id in (RECORD, RECORD+1):
            exec_raw_sql(self.context, "INSERT INTO dummy_table (id,name) VALUES (%s,%s)", [id, f"tta-{id}"], 0, False)
        self.context.commit()
        self.dummy_id=self._table_id(TABLE)
        self.api_table_id=self._table_id("api_table")

        parser=FetchSqlParser(f"SELECT password FROM api_user WHERE id={MCP_USER_ID}", self.context)
        rs=DatabaseServices.exec(parser, self.context, run_as_system=True, fetch_mode=1)
        self.assertIsNotNone(rs.get_result(), "user 'mcp' (id 101) missing - run install/db/basedata.sql")
        session_id=AppInfo.login("mcp", rs.get_result()['password'])
        self.mcp_context=AppInfo.create_context(session_id)

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.mcp_context, True)
        AppInfo.logoff(self.mcp_context)
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        exec_raw_sql(self.context, "DELETE FROM api_table_action WHERE name LIKE 'tta%%'", [], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_event_handler WHERE publisher=%s", [ACTION], 0, False)
        exec_raw_sql(self.context, "DELETE FROM dummy_table WHERE id IN (%s,%s)", [RECORD, RECORD+1], 0, False)

    def _table_id(self, alias):
        return exec_raw_sql(self.context, "SELECT id FROM api_table WHERE alias=%s", [alias], 1, False)['id']

    def _insert(self, **values):
        values.setdefault('table_id', self.dummy_id)
        values.setdefault('action', ACTION)
        xml='<restapi type="insert"><table name="api_table_action"/><fields>'
        for k, v in values.items():
            xml+=f'<field name="{k}"><value>{escape(str(v))}</value></field>'
        xml+='</fields></restapi>'
        DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)
        self.context.commit()

    def _update(self, name, **values):
        fields=''.join(f'<field name="{k}"><value>{escape(str(v))}</value></field>' for k, v in values.items())
        xml=f"""<restapi type="update"><table name="api_table_action"/><fields>{fields}</fields>
            <filter><condition field="name" value="{name}"/></filter></restapi>"""
        DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)
        self.context.commit()

    def _row(self, name):
        return exec_raw_sql(self.context, "SELECT * FROM api_table_action WHERE name=%s", [name], 1, False)

    def _list(self, table=TABLE, context=None):
        return Plugin.execute_action(context or self.context, "api_table_action_list", {"table_alias": table})

    def _execute(self, name, id=RECORD, table=TABLE, context=None, **input):
        return Plugin.execute_action(context or self.context, "api_table_action_execute",
            {"table_alias": table, "id": id, "name": name, **input})

    # ------------------------------------------------------------------ api_table_action_list
    def test_list_sorted_by_position(self):
        self._insert(name="tta_b", label="B", position=20)
        self._insert(name="tta_a", label="A", position=10, description="erste")
        actions=[a for a in self._list()['actions'] if a['name'].startswith('tta')]
        self.assertEqual([a['name'] for a in actions], ["tta_a", "tta_b"])
        self.assertEqual(actions[0], {"name": "tta_a", "label": "A", "description": "erste",
            "permission": "read", "accept_client_data": False, "position": 10})

    def test_list_skips_disabled_and_missing_handler(self):
        self._insert(name="tta_off", is_enabled=0)
        self._insert(name="tta_on")
        names=[a['name'] for a in self._list()['actions']]
        self.assertIn("tta_on", names)
        self.assertNotIn("tta_off", names)
        exec_raw_sql(self.context, "UPDATE api_event_handler SET is_enabled=0 WHERE publisher=%s", [ACTION], 0, False)
        self.context.commit()
        self.assertNotIn("tta_on", [a['name'] for a in self._list()['actions']])

    def test_list_unknown_table(self):
        with self.assertRaises(RestApiNotFound):
            self._list("tta_unknown")

    def test_list_needs_table_alias(self):
        for input in ({}, {"table": TABLE}, {"table_alias": ""}):
            with self.assertRaises(RestApiBadRequest, msg=str(input)):
                Plugin.execute_action(self.context, "api_table_action_list", input)

    def test_list_without_read_right(self):
        self._insert(name="tta_a")
        with self.assertRaises(RestApiNotFound):
            self._list(context=self.mcp_context)

    def test_list_update_action_needs_update_right(self):
        self._insert(name="tta_read", table_id=self.api_table_id)
        self._insert(name="tta_update", table_id=self.api_table_id, permission="update")
        names=[a['name'] for a in self._list("api_table", self.mcp_context)['actions']]
        self.assertIn("tta_read", names)
        self.assertNotIn("tta_update", names)
        names=[a['name'] for a in self._list("api_table")['actions']]
        self.assertIn("tta_update", names)

    # ------------------------------------------------------------------ api_table_action_execute
    def test_execute_merges_input(self):
        self._insert(name="tta_a", input='{"a": 1, "b": 1}')
        output=self._execute("tta_a", id=str(RECORD), input={"b": 2, "table_alias": "x", "id": 1})
        self.assertEqual(output['echo'], {"a": 1, "b": 2, "table_alias": TABLE, "id": RECORD})
        self.assertEqual(output['user'], "root")

    def test_execute_client_data_accepted(self):
        self._insert(name="tta_a", accept_client_data=-1)
        self.assertTrue([a for a in self._list()['actions'] if a['name']=="tta_a"][0]['accept_client_data'])
        data={"name": "nicht gespeichert", "__virtual": "nur für die Aktion"}
        output=self._execute("tta_a", client_data=data)
        self.assertEqual(output['echo'], {"table_alias": TABLE, "id": RECORD, "client_data": data})
        output=self._execute("tta_a")
        self.assertNotIn("client_data", output['echo'])

    def test_execute_client_data_dropped(self):
        self._insert(name="tta_a")
        output=self._execute("tta_a", client_data={"name": "x"}, input={"client_data": {"name": "y"}})
        self.assertEqual(output['echo'], {"table_alias": TABLE, "id": RECORD})

    def test_execute_client_data_not_object(self):
        self._insert(name="tta_a", accept_client_data=-1)
        with self.assertRaises(RestApiBadRequest):
            self._execute("tta_a", client_data=[1])

    def test_execute_runs_as_caller(self):
        self._insert(name="tta_read", table_id=self.api_table_id)
        output=self._execute("tta_read", id=self.api_table_id, table="api_table", context=self.mcp_context)
        self.assertEqual(output['user'], "mcp")
        self.assertEqual(output['echo']['id'], self.api_table_id)

    def test_execute_update_action_without_update_right(self):
        self._insert(name="tta_update", table_id=self.api_table_id, permission="update")
        with self.assertRaises(RestApiNotAllowed):
            self._execute("tta_update", id=self.api_table_id, table="api_table", context=self.mcp_context)

    def test_execute_without_read_right(self):
        self._insert(name="tta_a")
        with self.assertRaises(RestApiNotFound):
            self._execute("tta_a", context=self.mcp_context)

    def test_execute_unknown_record(self):
        self._insert(name="tta_a")
        with self.assertRaises(RestApiNotFound):
            self._execute("tta_a", id=RECORD+50)

    def test_execute_unknown_or_disabled_action(self):
        self._insert(name="tta_off", is_enabled=0)
        for name in ("tta_off", "tta_unknown"):
            with self.assertRaises(RestApiNotFound):
                self._execute(name)

    def test_execute_action_of_other_table(self):
        self._insert(name="tta_a", table_id=self.api_table_id)
        with self.assertRaises(RestApiNotFound):
            self._execute("tta_a")

    def test_execute_bad_input(self):
        self._insert(name="tta_a")
        with self.assertRaises(RestApiBadRequest):
            self._execute("tta_a", input=[1])
        with self.assertRaises(RestApiBadRequest):
            self._execute("tta_a", id=None)
        with self.assertRaises(RestApiBadRequest):
            Plugin.execute_action(self.context, "api_table_action_execute", {"table_alias": TABLE, "id": RECORD})

    def test_basedata_example(self):
        # row 'echo' on api_user from install/db/basedata.sql
        names=[a['name'] for a in self._list("api_user")['actions']]
        self.assertIn("echo", names, "table action 'echo' missing - run install/db/basedata.sql")
        root_id=exec_raw_sql(self.context, "SELECT id FROM api_user WHERE username='root'", [], 1, False)['id']
        output=self._execute("echo", id=root_id, table="api_user", input={"b": 2}, client_data={"__x": "1"})
        self.assertEqual(output['input'], {"example": True, "b": 2, "table_alias": "api_user", "id": root_id,
            "client_data": {"__x": "1"}})
        self.assertEqual(output['username'], "root")

    # ------------------------------------------------------------------ api_table_action_validate
    def test_insert_defaults(self):
        self._insert(name="tta_a")
        row=self._row("tta_a")
        self.assertEqual(row['label'], "tta_a")
        self.assertEqual(row['permission'], "read")

    def test_insert_checks(self):
        for values in ({"name": "TTA-A"},
                {"name": "tta_a", "action": "tta_not_registered"},
                {"name": "tta_a", "input": "[1]"},
                {"name": "tta_a", "input": "{no json"},
                {"name": "tta_a", "input": '{"id": 1}'},
                {"name": "tta_a", "input": '{"client_data": {}}'},
                {"name": "tta_a", "permission": "delete"}):
            with self.assertRaises(RestApiBadRequest, msg=str(values)):
                self._insert(**values)
        self.assertIsNone(self._row("tta_a"))

    def test_update_checks(self):
        self._insert(name="tta_a")
        with self.assertRaises(RestApiBadRequest):
            self._update("tta_a", permission="all")
        with self.assertRaises(RestApiBadRequest):
            self._update("tta_a", input='{"table_alias": "x"}')
        self._update("tta_a", permission="update", label="Neu")
        row=self._row("tta_a")
        self.assertEqual((row['permission'], row['label']), ("update", "Neu"))


if __name__ == '__main__':
    unittest.main()
