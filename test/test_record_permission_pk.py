import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from core.fetchxmlparser import FetchXmlParser
from core.fetchsqlparser import FetchSqlParser
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi

#
# Record permission with a primary key column not named 'id' (issue #167).
# The table dummy gets enable_record_permission and another id_field_name
# for the test, both are restored afterwards.
#
TABLE_ID=1
IDS=[900411,900412,900413]
PORT_GRANTED=94711
PORT_OTHER=94712
REC_PERMISSION_ID=900401
ROOT_GROUP_ID=1

class TestRecordPermissionPk(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._meta=exec_raw_sql(self.context,
            "SELECT id_field_name,id_field_type,enable_record_permission FROM api_table WHERE id=%s", [TABLE_ID], 1, False)
        self._cleanup()
        for id, port in zip(IDS, [PORT_GRANTED, PORT_GRANTED, PORT_OTHER]):
            exec_raw_sql(self.context, "INSERT INTO dummy (id,name,Port) VALUES (%s,%s,%s)",
                [id, f"recperm_{id}", port], 0, False)
        exec_raw_sql(self.context, """INSERT INTO api_group_rec_permission
            (id,type_id,group_id,table_id,record_id_int,mode_read,mode_update,mode_delete)
            VALUES (%s,1,%s,%s,%s,-1,-1,-1)""", [REC_PERMISSION_ID, ROOT_GROUP_ID, TABLE_ID, PORT_GRANTED], 0, False)
        self.context.commit()

    def tearDown(self):
        exec_raw_sql(self.context,
            "UPDATE api_table SET id_field_name=%s,id_field_type=%s,enable_record_permission=%s WHERE id=%s",
            [self._meta['id_field_name'], self._meta['id_field_type'], self._meta['enable_record_permission'], TABLE_ID],
            0, False)
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        exec_raw_sql(self.context, f"DELETE FROM dummy WHERE id IN ({','.join(['%s']*len(IDS))})", IDS, 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_group_rec_permission WHERE id=%s", [REC_PERMISSION_ID], 0, False)

    def _set_pk(self, id_field_name, id_field_type):
        exec_raw_sql(self.context,
            "UPDATE api_table SET id_field_name=%s,id_field_type=%s,enable_record_permission=-1 WHERE id=%s",
            [id_field_name, id_field_type, TABLE_ID], 0, False)
        self.context.commit()

    def _select_ids(self, parser):
        rs=DatabaseServices.exec(parser, self.context, fetch_mode=0)
        result=rs.get_result()
        rs.close()
        return sorted([row['id'] for row in result])

    def _select_xml(self):
        return FetchXmlParser(f"""
            <restapi type="select">
                <table name="dummy" alias="d"/>
                <select><field name="id"/></select>
                <filter type="or">
                    {''.join([f'<condition field="id" value="{id}"/>' for id in IDS])}
                </filter>
            </restapi>""", self.context)

    def test_001_int_pk_select(self):
        self._set_pk('Port', 'int')
        parser=self._select_xml()
        sql, params=parser.get_sql()
        self.assertIn("api_fn_rec_permission('root','dummy',d.Port, 'READ')", sql)
        self.assertEqual(self._select_ids(self._select_xml()), IDS[:2])

    def test_002_int_pk_fetchsql(self):
        self._set_pk('Port', 'int')
        parser=FetchSqlParser(f"SELECT d.id FROM dummy d WHERE d.id IN ({','.join([str(id) for id in IDS])})",
            self.context)
        self.assertEqual(self._select_ids(parser), IDS[:2])

    def test_003_int_pk_update_delete(self):
        self._set_pk('Port', 'int')
        # update and delete only reach the records the record permission allows
        parser=FetchXmlParser(f"""
            <restapi type="update">
                <table name="dummy" alias="d"/>
                <fields><field name="name" value="recperm_updated"/></fields>
                <filter type="or">
                    {''.join([f'<condition field="id" value="{id}"/>' for id in IDS])}
                </filter>
            </restapi>""", self.context)
        DatabaseServices.exec(parser, self.context, fetch_mode=0).close()
        rows=exec_raw_sql(self.context, f"SELECT id,name FROM dummy WHERE id IN ({','.join(['%s']*len(IDS))}) ORDER BY id",
            IDS, 0, False)
        self.assertEqual([row['name'] for row in rows], ['recperm_updated', 'recperm_updated', f"recperm_{IDS[2]}"])

        parser=FetchXmlParser(f"""
            <restapi type="delete">
                <table name="dummy" alias="d"/>
                <filter type="or">
                    {''.join([f'<condition field="id" value="{id}"/>' for id in IDS])}
                </filter>
            </restapi>""", self.context)
        DatabaseServices.exec(parser, self.context, fetch_mode=0).close()
        rows=exec_raw_sql(self.context, f"SELECT id FROM dummy WHERE id IN ({','.join(['%s']*len(IDS))})",
            IDS, 0, False)
        self.assertEqual([row['id'] for row in rows], [IDS[2]])

    def test_004_string_pk(self):
        # string primary key: the statement runs without SQL error
        self._set_pk('name', 'string')
        parser=self._select_xml()
        sql, params=parser.get_sql()
        self.assertIn("api_fn_rec_permission('root','dummy',d.name, 'READ')", sql)
        self.assertEqual(self._select_ids(self._select_xml()), [])

    def test_006_select_ids_int_pk(self):
        # affected_record_ids (docs/core-plugin-record-ids.md, 10.12): same clause in get_select_ids
        self._set_pk('Port', 'int')
        parser=FetchXmlParser(f"""
            <restapi type="delete">
                <table name="dummy" alias="d"/>
                <filter type="or">
                    {''.join([f'<condition field="id" value="{id}"/>' for id in IDS])}
                </filter>
            </restapi>""", self.context)
        sql, params=parser.get_select_ids('Port')
        self.assertIn("d.Port", sql)
        rows=exec_raw_sql(self.context, sql, params, 0, False)
        self.assertEqual([row['Port'] for row in rows], [PORT_GRANTED, PORT_GRANTED])

    def test_005_id_pk_unchanged(self):
        self._set_pk('id', 'int')
        sql, params=self._select_xml().get_sql()
        self.assertIn("api_fn_rec_permission('root','dummy',d.id, 'READ')", sql)


if __name__ == '__main__':
    unittest.main()
