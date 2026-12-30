import json
import unittest
from unittest import mock

import jsonschema

from config import CONFIG
from core.appinfo import AppInfo
from core.exceptions import RestApiBadRequest, RestApiNotFound
from core.fetchsqlparser import FetchSqlParser
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi
import api_record_meta_list

#
# Additional data of a record (docs/record-meta.md): action api_record_meta_list.
#
# Record 900651 in dummy_alias for root, record 10 of api_table for the non-admin
# user 'mcp' (id 101, basedata.sql: may read api_table, not dummy_alias).
# Entries in api_record_meta: general ones (user_id empty) and some for root and mcp.
#
TABLE="dummy_alias"
RECORD=900651
EMPTY_RECORD=900652
API_TABLE_RECORD=10
MCP_USER_ID=101
TYPE_READ=1000
# not 1001 (Lesen Bestätigt): FetchXmlParser hides records with such an entry (_only_unreaded)
TYPE_CREATED_BY=3
TYPE_LAST_STATE=2000

class TestRecordMeta(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self.root_id=exec_raw_sql(self.context, "SELECT id FROM api_user WHERE username='root'", [], 1, False)['id']
        self.dummy_id=self._table_id(TABLE)
        self.api_table_id=self._table_id("api_table")

        self._cleanup_rows()
        for id in (RECORD, EMPTY_RECORD):
            exec_raw_sql(self.context, "INSERT INTO dummy_table (id,name) VALUES (%s,%s)", [id, f"trm-{id}"], 0, False)
        self.context.commit()
        self.row_id=self._sys_row_id("dummy_table", RECORD)
        self.api_table_row_id=self._sys_row_id("api_table", API_TABLE_RECORD)
        self._cleanup_meta()

        self._meta(self.dummy_id, self.row_id, None, TYPE_LAST_STATE, value_text='{"temp": 21.5}')
        self._meta(self.dummy_id, self.row_id, None, TYPE_READ, value_int=1)
        self._meta(self.dummy_id, self.row_id, self.root_id, TYPE_CREATED_BY, value_str="ja")
        self._meta(self.dummy_id, self.row_id, MCP_USER_ID, TYPE_READ, value_int=7)
        self._meta(self.api_table_id, self.api_table_row_id, None, TYPE_LAST_STATE, value_str="allgemein")
        self._meta(self.api_table_id, self.api_table_row_id, MCP_USER_ID, TYPE_READ, value_int=2)
        self._meta(self.api_table_id, self.api_table_row_id, self.root_id, TYPE_READ, value_int=3)
        self.context.commit()

        parser=FetchSqlParser(f"SELECT password FROM api_user WHERE id={MCP_USER_ID}", self.context)
        rs=DatabaseServices.exec(parser, self.context, run_as_system=True, fetch_mode=1)
        self.assertIsNotNone(rs.get_result(), "user 'mcp' (id 101) missing - run install/db/basedata.sql")
        session_id=AppInfo.login("mcp", rs.get_result()['password'])
        self.mcp_context=AppInfo.create_context(session_id)

    def tearDown(self):
        self._cleanup_meta()
        self._cleanup_rows()
        self.context.commit()
        AppInfo.save_context(self.mcp_context, True)
        AppInfo.logoff(self.mcp_context)
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _table_id(self, alias):
        return exec_raw_sql(self.context, "SELECT id FROM api_table WHERE alias=%s", [alias], 1, False)['id']

    def _sys_row_id(self, table_name, id):
        return exec_raw_sql(self.context, f"SELECT sys_row_id FROM {table_name} WHERE id=%s", [id], 1, False)['sys_row_id']

    def _cleanup_rows(self):
        exec_raw_sql(self.context, "DELETE FROM dummy_table WHERE id IN (%s,%s)", [RECORD, EMPTY_RECORD], 0, False)

    def _cleanup_meta(self):
        exec_raw_sql(self.context, "DELETE FROM api_record_meta WHERE foreign_sys_row_id IN (%s,%s)",
            [self.row_id, self.api_table_row_id], 0, False)

    def _meta(self, table_id, row_id, user_id, type_id, value_int=None, value_str=None, value_text=None):
        exec_raw_sql(self.context, """INSERT INTO api_record_meta
            (table_id,foreign_sys_row_id,user_id,meta_type_id,value_int,value_str,value_text)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            [table_id, row_id, user_id, type_id, value_int, value_str, value_text], 0, False)

    def _list(self, table=TABLE, id=RECORD, context=None):
        return Plugin.execute_action(context or self.context, "api_record_meta_list", {"table_alias": table, "id": id})

    def test_general_and_own_entries(self):
        output=self._list()
        self.assertFalse(output['truncated'])
        items=output['items']
        self.assertEqual([(i['type_id'], i['user_id']) for i in items],
            [(TYPE_CREATED_BY, self.root_id), (TYPE_READ, None), (TYPE_LAST_STATE, None)])
        self.assertEqual(items[1]['type'], "Gelesen")
        self.assertEqual(items[1]['value_int'], 1)
        self.assertEqual(items[0]['user'], "root")
        self.assertEqual(items[0]['value_str'], "ja")
        self.assertIsNone(items[0]['value_int'])
        self.assertEqual(items[2]['value_text'], '{"temp": 21.5}')
        self.assertIsNone(items[2]['user'])
        self.assertIn('created_on', items[2])
        self.assertTrue(items[2]['type_description'])

    def test_other_user_sees_own_entries(self):
        items=self._list("api_table", API_TABLE_RECORD, self.mcp_context)['items']
        self.assertEqual([(i['type_id'], i['user_id'], i['value_int']) for i in items],
            [(TYPE_READ, MCP_USER_ID, 2), (TYPE_LAST_STATE, None, None)])
        items=self._list("api_table", API_TABLE_RECORD)['items']
        self.assertEqual([i['user_id'] for i in items], [self.root_id, None])

    def test_without_read_right(self):
        with self.assertRaises(RestApiNotFound):
            self._list(context=self.mcp_context)

    def test_unknown_table_or_record(self):
        with self.assertRaises(RestApiNotFound):
            self._list("trm_unknown")
        with self.assertRaises(RestApiNotFound):
            self._list(id=RECORD+50)

    def test_record_without_entries(self):
        self.assertEqual(self._list(id=EMPTY_RECORD), {"items": [], "truncated": False})

    def test_bad_input(self):
        for input in ({"id": RECORD}, {"table_alias": TABLE}, {"table_alias": TABLE, "id": ""}):
            with self.assertRaises(RestApiBadRequest, msg=str(input)):
                Plugin.execute_action(self.context, "api_record_meta_list", input)

    def test_mcp_tool(self):
        # tool get_record_meta from basedata.sql: action, input and output schema fit the action
        tool=exec_raw_sql(self.context, "SELECT * FROM api_mcp_tool WHERE name='get_record_meta'", [], 1, False)
        self.assertIsNotNone(tool, "tool get_record_meta missing - run install/db/basedata.sql")
        self.assertEqual(tool['action'], "api_record_meta_list")
        self.assertEqual(tool['is_read_only'], -1)
        input={"table_alias": TABLE, "id": RECORD}
        jsonschema.validate(input, json.loads(tool['input_schema']))
        output=json.loads(json.dumps(self._list(), default=str))
        jsonschema.validate(output, json.loads(tool['output_schema']))

    def test_truncated(self):
        with mock.patch.object(api_record_meta_list, 'MAX_ITEMS', 2):
            output=self._list()
        self.assertEqual(len(output['items']), 2)
        self.assertTrue(output['truncated'])


if __name__ == '__main__':
    unittest.main()
