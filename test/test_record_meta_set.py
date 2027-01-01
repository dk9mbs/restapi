import unittest
from unittest import mock

from config import CONFIG
from core.appinfo import AppInfo
from core.exceptions import RestApiBadRequest, RestApiNotAllowed, RestApiNotFound
from core.fetchsqlparser import FetchSqlParser
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi
import api_lib_record_meta

#
# Writing additional data of a record (docs/record-meta.md): actions api_record_meta_set
# and api_record_meta_delete.
#
# Record 900661 in dummy_alias for root, record 11 of api_table for the non-admin user
# 'mcp' (id 101, basedata.sql: may read api_table, not change it, no right on dummy_alias).
# Own types 900661 (clients may write) and 900662 (they may not).
#
TABLE="dummy_alias"
RECORD=900661
API_TABLE_RECORD=11
MCP_USER_ID=101
TYPE_OPEN=900661
TYPE_LOCKED=900662

class TestRecordMetaSet(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        self.context=AppInfo.create_context(AppInfo.login("root","password"))
        self._cleanup()
        exec_raw_sql(self.context, "INSERT INTO dummy_table (id,name) VALUES (%s,%s)", [RECORD, "trms"], 0, False)
        for id, allow in ((TYPE_OPEN, -1), (TYPE_LOCKED, None)):
            exec_raw_sql(self.context, "INSERT INTO api_record_meta_type (id,name,allow_client_write) VALUES (%s,%s,%s)",
                [id, f"trms-{id}", allow], 0, False)
        self.context.commit()

        rs=DatabaseServices.exec(FetchSqlParser(f"SELECT password FROM api_user WHERE id={MCP_USER_ID}", self.context),
            self.context, run_as_system=True, fetch_mode=1)
        self.mcp_context=AppInfo.create_context(AppInfo.login("mcp", rs.get_result()['password']))

    def tearDown(self):
        self.context.get_connection().rollback()
        self._cleanup()
        self.context.commit()
        for context in (self.mcp_context, self.context):
            AppInfo.save_context(context, True)
            AppInfo.logoff(context)

    def _cleanup(self):
        types=[TYPE_OPEN, TYPE_LOCKED]
        exec_raw_sql(self.context, "DELETE FROM api_record_meta WHERE meta_type_id IN (%s,%s)", types, 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_record_meta_type WHERE id IN (%s,%s)", types, 0, False)
        exec_raw_sql(self.context, "DELETE FROM dummy_table WHERE id=%s", [RECORD], 0, False)

    def _call(self, action, context=None, **input):
        input={"table_alias": TABLE, "id": RECORD, "type_id": TYPE_OPEN, **input}
        return Plugin.execute_action(context or self.context, action, input)

    def _set(self, context=None, **input):
        return self._call("api_record_meta_set", context, **input)

    def _delete(self, context=None, **input):
        return self._call("api_record_meta_delete", context, **input)

    def _items(self, context=None, **input):
        items=self._call("api_record_meta_list", context, **input)['items']
        return [i for i in items if i['type_id'] in (TYPE_OPEN, TYPE_LOCKED)]

    def test_insert_and_replace(self):
        for scope in ("user", "all"):
            first=self._set(scope=scope, value_int=5, value_str="alt")
            self.assertTrue(first['created'])
            text='{"a": "<ä & \\"x\\">"}\n\tEnde {now}'
            second=self._set(scope=scope, value_text=text)
            self.assertEqual(second, {"id": first['id'], "created": False})
            item=[i for i in self._items() if i['id']==first['id']][0]
            self.assertEqual(item['value_text'], text)
            self.assertIsNone(item['value_int'])
            self.assertIsNone(item['value_str'])
            self.assertEqual(item['user'], "root" if scope=="user" else None)
        self.assertEqual(len(self._items()), 2)

    def test_default_scope_and_server_fields(self):
        # scope user by default, a user_id of the client is ignored
        self._set(user_id=MCP_USER_ID, value_int=1)
        self.assertEqual([i['user'] for i in self._items()], ["root"])

    def test_without_value(self):
        self._set()
        self.assertIsNone(self._items()[0]['value_int'])

    def test_read_right_only(self):
        record={"table_alias": "api_table", "id": API_TABLE_RECORD}
        self.assertTrue(self._set(self.mcp_context, value_int=1, **record)['created'])
        self.assertEqual(self._items(self.mcp_context, **record)[0]['user_id'], MCP_USER_ID)
        for action in (self._set, self._delete):
            with self.assertRaises(RestApiNotAllowed):
                action(self.mcp_context, scope="all", **record)
        self.assertTrue(self._delete(self.mcp_context, **record)['deleted'])

    def test_record_not_visible(self):
        for action in (self._set, self._delete):
            with self.assertRaises(RestApiNotFound):
                action(self.mcp_context)
            with self.assertRaises(RestApiNotFound):
                action(id=RECORD+50)
            with self.assertRaises(RestApiNotFound):
                action(table_alias="trms_unknown")

    def test_type(self):
        for action in (self._set, self._delete):
            with self.assertRaises(RestApiNotAllowed):
                action(type_id=TYPE_LOCKED)
            with self.assertRaises(RestApiBadRequest):
                action(type_id=900669)

    def test_bad_input(self):
        for input in ({"type_id": None}, {"type_id": "1"}, {"type_id": True}, {"scope": "x"}, {"scope": None}, {"scope": []},
                {"id": ""}, {"value_int": "1"}, {"value_int": True}, {"value_int": 2**31}, {"value_str": 1},
                {"value_str": "x"*101}, {"value_text": {"a": 1}}, {"value_text": "ä"*32768},
                {"value_text": "a\x00b"}, {"value_str": "\U0001F600"}, {"value_text": "null"}):
            with self.assertRaises(RestApiBadRequest, msg=str(input)[:60]):
                self._set(**input)
        self.assertEqual(self._items(), [])

    def test_limits(self):
        self._set(value_int=-2**31, value_str="ä"*100, value_text="x"*65535)
        item=self._items()[0]
        self.assertEqual((item['value_int'], item['value_str'], len(item['value_text'])), (-2**31, "ä"*100, 65535))

    def test_delete(self):
        self._set(value_int=1)
        self._set(scope="all", value_int=2)
        self.assertEqual(self._delete(), {"deleted": True})
        self.assertEqual([i['user_id'] for i in self._items()], [None])
        self.assertEqual(self._delete(), {"deleted": False})
        self.assertEqual(self._delete(scope="all"), {"deleted": True})
        self.assertEqual(self._items(), [])

    def test_concurrent_insert(self):
        # another request inserts between find and insert: the unique key also holds for general entries
        first=self._set(scope="all", value_int=1)
        find=api_lib_record_meta.find
        with mock.patch.object(api_lib_record_meta, 'find', side_effect=[None, first['id']]) as patched:
            self.assertEqual(self._set(scope="all", value_int=2), {"id": first['id'], "created": False})
            self.assertEqual(patched.call_count, 2)
        self.assertIs(api_lib_record_meta.find, find)
        self.assertEqual([i['value_int'] for i in self._items()], [2])

    def test_core_types(self):
        rows=exec_raw_sql(self.context, "SELECT id FROM api_record_meta_type WHERE id<=2000 AND allow_client_write=-1", [], 0, False)
        self.assertEqual([r['id'] for r in rows], [1000])


if __name__ == '__main__':
    unittest.main()
