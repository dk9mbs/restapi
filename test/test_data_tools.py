import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.exceptions import RestApiBadRequest, RestApiNotAllowed, RestApiNotFound
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.plugin_api import PluginApi
from core.fetchsqlparser import FetchSqlParser
from services.database import DatabaseServices

#
# Data tools as core actions (docs/mcp-data-tools.md): api_data_query, api_data_get,
# api_data_insert and api_data_update, called like an MCP tool or an agent does
# (Plugin.execute_action, rights of the caller).
#
# Test table dummy_alias (table dummy_table, no plugins), rows 900631..900635.
# The non-admin user is 'mcp' (id 101, basedata.sql): reads api_table and api_mcp_tool only.
#
TABLE="dummy_alias"
ROWS=[(900631,'tdt-a'),(900632,'tdt-b'),(900633,'tdt-c'),(900634,'tdt-d'),(900635,'tdt-e')]
FIRST=ROWS[0][0]
LAST=900699
MCP_USER_ID=101
SETTINGS=["core.data_tools.default_limit", "core.data_tools.max_limit"]

class TestDataTools(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._remove_rows()
        for id,name in ROWS:
            exec_raw_sql(self.context, "INSERT INTO dummy_table (id,name) VALUES (%s,%s)", [id, name], 0, False)
        self.settings={}
        for name in SETTINGS:
            self.settings[name]=exec_raw_sql(self.context, "SELECT value FROM api_setting WHERE setting=%s", [name], 1, False)
        self.context.commit()

        parser=FetchSqlParser(f"SELECT password FROM api_user WHERE id={MCP_USER_ID}", self.context)
        rs=DatabaseServices.exec(parser, self.context, run_as_system=True, fetch_mode=1)
        self.assertIsNotNone(rs.get_result(), "user 'mcp' (id 101) missing - run install/db/basedata.sql")
        session_id=AppInfo.login("mcp", rs.get_result()['password'])
        self.mcp_context=AppInfo.create_context(session_id)

    def tearDown(self):
        self._remove_rows()
        exec_raw_sql(self.context, "UPDATE api_table SET id_field_name='id' WHERE alias=%s", [TABLE], 0, False)
        for name, row in self.settings.items():
            if row==None:
                exec_raw_sql(self.context, "DELETE FROM api_setting WHERE setting=%s", [name], 0, False)
            else:
                self._set_setting(name, row['value'])
        self.context.commit()
        AppInfo.save_context(self.mcp_context, True)
        AppInfo.logoff(self.mcp_context)
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _remove_rows(self):
        exec_raw_sql(self.context, "DELETE FROM dummy_table WHERE id BETWEEN %s AND %s OR name LIKE 'tdt-%%'",
            [FIRST, LAST], 0, False)

    def _set_setting(self, name, value):
        exec_raw_sql(self.context, "INSERT INTO api_setting(setting,value,description,solution_id) VALUES (%s,%s,'test',1) "
            "ON DUPLICATE KEY UPDATE value=%s", [name, value, value], 0, False)
        self.context.commit()

    def _call(self, action, input, context=None):
        return Plugin.execute_action(context or self.context, action, input)

    def _query(self, **input):
        input.setdefault("table", TABLE)
        input.setdefault("conditions", [{"field": "name", "value": "tdt-", "operator": "startsWith"}])
        return self._call("api_data_query", input)

    # ------------------------------------------------------------------ api_data_query
    def test_query_all_fields(self):
        output=self._query()
        self.assertEqual(sorted(r['name'] for r in output['records']), [n for i,n in ROWS])
        self.assertIn("id", output['records'][0])
        self.assertIn("__name@formatted_value", output['records'][0])
        self.assertFalse(output['truncated'])

    def test_query_fields(self):
        output=self._query(fields=["name"])
        self.assertEqual(len(output['records']), len(ROWS))
        self.assertNotIn("id", output['records'][0])
        self.assertIn("name", output['records'][0])

    def test_query_and_or(self):
        conditions=[{"field": "name", "value": "tdt-a"}, {"field": "name", "value": "tdt-b"}]
        self.assertEqual(self._query(conditions=conditions)['records'], [])
        output=self._query(conditions=conditions, filter_type="or")
        self.assertEqual(sorted(r['name'] for r in output['records']), ["tdt-a", "tdt-b"])

    def test_query_value_as_number(self):
        output=self._query(conditions=[{"field": "id", "value": FIRST}])
        self.assertEqual([r['name'] for r in output['records']], ["tdt-a"])

    def test_query_operator_not_allowed(self):
        with self.assertRaisesRegex(RestApiBadRequest, "Operator 'in' nicht erlaubt"):
            self._query(conditions=[{"field": "name", "value": "x", "operator": "in"}])

    def test_query_filter_type_not_allowed(self):
        with self.assertRaises(RestApiBadRequest):
            self._query(filter_type="xor")

    def test_query_unknown_table(self):
        with self.assertRaisesRegex(RestApiNotFound, "unbekannt"):
            self._query(table="this_table_does_not_exist")

    def test_query_unknown_field(self):
        with self.assertRaisesRegex(RestApiBadRequest, "no_such_field"):
            self._query(fields=["name", "no_such_field"])
        with self.assertRaisesRegex(RestApiBadRequest, "no_such_field"):
            self._query(conditions=[{"field": "no_such_field", "value": "x"}])

    def test_query_without_read_permission(self):
        with self.assertRaises(RestApiNotAllowed):
            self._call("api_data_query", {"table": TABLE}, self.mcp_context)

    def test_query_with_read_permission(self):
        output=self._call("api_data_query", {"table": "api_mcp_tool", "fields": ["name"],
            "conditions": [{"field": "name", "value": "query_records"}]}, self.mcp_context)
        self.assertEqual([r['name'] for r in output['records']], ["query_records"])

    def test_query_limit_default(self):
        self._set_setting("core.data_tools.default_limit", "2")
        output=self._query()
        self.assertEqual(len(output['records']), 2)
        self.assertTrue(output['truncated'])

    def test_query_limit_own_value(self):
        output=self._query(limit=3)
        self.assertEqual(len(output['records']), 3)
        self.assertTrue(output['truncated'])
        output=self._query(limit=len(ROWS))
        self.assertEqual(len(output['records']), len(ROWS))
        self.assertFalse(output['truncated'])

    def test_query_limit_cut_to_maximum(self):
        self._set_setting("core.data_tools.max_limit", "4")
        output=self._query(limit=100)
        self.assertEqual(len(output['records']), 4)
        self.assertTrue(output['truncated'])

    def test_query_limit_invalid(self):
        for limit in [0, -1, "5", 1.5, True]:
            with self.assertRaises(RestApiBadRequest, msg=repr(limit)):
                self._query(limit=limit)

    def test_query_limit_invalid_setting(self):
        self._set_setting("core.data_tools.default_limit", "abc")
        with self.assertLogs(level="WARNING"):
            output=self._query()
        self.assertEqual(len(output['records']), len(ROWS))

    # ------------------------------------------------------------------ api_data_get
    def test_get(self):
        output=self._call("api_data_get", {"table": TABLE, "record_id": str(FIRST)})
        self.assertEqual(output['record']['name'], "tdt-a")
        output=self._call("api_data_get", {"table": TABLE, "record_id": FIRST})
        self.assertEqual(output['record']['name'], "tdt-a")

    def test_get_not_found(self):
        with self.assertRaises(RestApiNotFound):
            self._call("api_data_get", {"table": TABLE, "record_id": str(LAST)})

    def test_get_other_id_field(self):
        exec_raw_sql(self.context, "UPDATE api_table SET id_field_name='name' WHERE alias=%s", [TABLE], 0, False)
        self.context.commit()
        output=self._call("api_data_get", {"table": TABLE, "record_id": "tdt-c"})
        self.assertEqual(output['record']['id'], ROWS[2][0])

    def test_get_without_read_permission(self):
        with self.assertRaises(RestApiNotAllowed):
            self._call("api_data_get", {"table": TABLE, "record_id": str(FIRST)}, self.mcp_context)

    def test_get_record_id_missing(self):
        with self.assertRaises(RestApiBadRequest):
            self._call("api_data_get", {"table": TABLE})

    # ------------------------------------------------------------------ api_data_insert
    def test_insert(self):
        output=self._call("api_data_insert", {"table": TABLE, "values": {"name": "tdt-new", "sys_row_id": "x"}})
        self.assertEqual(output['rows_affected'], 1)
        row=exec_raw_sql(self.context, "SELECT name,sys_row_id FROM dummy_table WHERE id=%s", [output['inserted_id']], 1, False)
        self.assertEqual(row['name'], "tdt-new")
        self.assertNotEqual(row['sys_row_id'], "x")

    def test_insert_unknown_field(self):
        with self.assertRaisesRegex(RestApiBadRequest, "no_such_field"):
            self._call("api_data_insert", {"table": TABLE, "values": {"name": "tdt-x", "no_such_field": "1"}})

    def test_insert_without_values(self):
        with self.assertRaises(RestApiBadRequest):
            self._call("api_data_insert", {"table": TABLE, "values": {"sys_row_id": "x"}})
        with self.assertRaises(RestApiBadRequest):
            self._call("api_data_insert", {"table": TABLE, "values": "name=x"})

    def test_insert_without_permission(self):
        with self.assertRaises(RestApiNotAllowed):
            self._call("api_data_insert", {"table": "api_mcp_tool", "values": {"name": "tdt-x"}}, self.mcp_context)

    # ------------------------------------------------------------------ api_data_update
    def test_update(self):
        output=self._call("api_data_update", {"table": TABLE, "record_id": str(FIRST),
            "values": {"name": "tdt-changed", "id": "1", "sys_row_id": "x"}})
        self.assertEqual(output['rows_affected'], 1)
        row=exec_raw_sql(self.context, "SELECT name,sys_row_id FROM dummy_table WHERE id=%s", [FIRST], 1, False)
        self.assertEqual(row['name'], "tdt-changed")
        self.assertNotEqual(row['sys_row_id'], "x")

    def test_update_same_values(self):
        output=self._call("api_data_update", {"table": TABLE, "record_id": str(FIRST), "values": {"name": "tdt-a"}})
        self.assertEqual(output['rows_affected'], 0)

    def test_update_not_found(self):
        with self.assertRaises(RestApiNotFound):
            self._call("api_data_update", {"table": TABLE, "record_id": str(LAST), "values": {"name": "tdt-x"}})

    def test_update_other_id_field(self):
        exec_raw_sql(self.context, "UPDATE api_table SET id_field_name='name' WHERE alias=%s", [TABLE], 0, False)
        self.context.commit()
        # the id field (now name) in values is ignored, nothing else to write
        with self.assertRaises(RestApiBadRequest):
            self._call("api_data_update", {"table": TABLE, "record_id": "tdt-b", "values": {"name": "tdt-x"}})
        output=self._call("api_data_update", {"table": TABLE, "record_id": "tdt-b", "values": {"id": str(LAST)}})
        self.assertEqual(output['rows_affected'], 1)
        row=exec_raw_sql(self.context, "SELECT id FROM dummy_table WHERE name='tdt-b'", [], 1, False)
        self.assertEqual(row['id'], LAST)

    def test_update_without_permission(self):
        with self.assertRaises(RestApiNotAllowed):
            self._call("api_data_update", {"table": "api_mcp_tool", "record_id": "1", "values": {"description": "x"}},
                self.mcp_context)


if __name__ == '__main__':
    unittest.main()
