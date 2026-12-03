import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.plugin_api import PluginApi
from core.fetchxmlparser import FetchXmlParser
from core.fetchsqlparser import FetchSqlParser
from core.ormparser import OrmParser
from core.baseparser import BaseParser
from core.sql import exec_raw_sql

#
# BaseParser.get_select_ids: primary keys of the records an UPDATE/DELETE matches
#
IDS=[900201,900202,900203]

class TestParserSelectIds(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._remove_records()
        for id in IDS:
            exec_raw_sql(self.context, "INSERT INTO dummy (id,name,Port) VALUES (%s,%s,%s)", [id, f"select_ids_{id}", 4711], 0, False)
        self.context.commit()

    def tearDown(self):
        self._remove_records()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _remove_records(self):
        exec_raw_sql(self.context, f"DELETE FROM dummy WHERE id IN ({','.join(['%s']*len(IDS))})", IDS, 0, False)

    def _read_ids(self, parser, limit=0):
        sql, params=parser.get_select_ids("id", limit)
        self.assertIsNotNone(sql)
        # exec_raw_sql returns None for no rows
        rows=exec_raw_sql(self.context, sql, params, 0, False) or []
        return sorted([row['id'] for row in rows])

    def test_001_fetchxml_update_by_id(self):
        xml=f"""
        <restapi type="update">
            <table name="dummy" alias="d"/>
            <filter><condition field="id" alias="d" value="{IDS[1]}"/></filter>
            <fields><field name="name" value="changed"/></fields>
        </restapi>
        """
        parser=FetchXmlParser(xml, self.context)
        self.assertEqual(self._read_ids(parser), [IDS[1]])

    def test_002_fetchxml_delete_by_filter(self):
        xml="""
        <restapi type="delete">
            <table name="dummy"/>
            <filter><condition field="Port" value="4711"/></filter>
        </restapi>
        """
        parser=FetchXmlParser(xml, self.context)
        self.assertEqual(self._read_ids(parser), IDS)

    def test_003_fetchxml_no_match(self):
        xml="""
        <restapi type="delete">
            <table name="dummy"/>
            <filter><condition field="Port" value="-4711"/></filter>
        </restapi>
        """
        parser=FetchXmlParser(xml, self.context)
        self.assertEqual(self._read_ids(parser), [])

    def test_004_limit(self):
        xml="""
        <restapi type="delete">
            <table name="dummy"/>
            <filter><condition field="Port" value="4711"/></filter>
        </restapi>
        """
        parser=FetchXmlParser(xml, self.context)
        self.assertEqual(len(self._read_ids(parser, 2)), 2)

    def test_005_same_where_as_statement(self):
        # get_sql() after get_select_ids() must not add the record permission twice
        xml=f"""
        <restapi type="delete">
            <table name="dummy"/>
            <filter><condition field="id" value="{IDS[0]}"/></filter>
        </restapi>
        """
        parser=FetchXmlParser(xml, self.context)
        sql_ids, params_ids=parser.get_select_ids("id")
        sql, params=parser.get_sql()
        self.assertEqual(params_ids, params)
        self.assertEqual(sql_ids.split(" WHERE ",1)[1], sql.split(" WHERE ",1)[1])
        self.assertNotIn("api_record_meta", sql_ids)

    def test_006_fetchsql(self):
        parser=FetchSqlParser(f"DELETE FROM dummy WHERE id IN ({IDS[0]},{IDS[2]})", self.context)
        self.assertEqual(self._read_ids(parser), [IDS[0], IDS[2]])

    def test_007_orm(self):
        sql={"where": "Port=%s", "fields": "*", "main_table": "dummy", "main_table_alias": "dummy",
            "orderby": "", "data": {}, "sql_type": "DELETE", "query_vars": [4711]}
        parser=OrmParser(sql, self.context)
        self.assertEqual(self._read_ids(parser), IDS)

    def test_008_invalid_identifier(self):
        xml="""
        <restapi type="delete">
            <table name="dummy"/>
        </restapi>
        """
        parser=FetchXmlParser(xml, self.context)
        with self.assertRaises(NameError):
            parser.get_select_ids("id; drop table dummy")

    def test_009_not_supported(self):
        class Parser(BaseParser):
            def _get_select_ids_source(self):
                return None

        parser=Parser("", self.context)
        self.assertEqual(parser.get_select_ids("id"), (None, []))

if __name__ == '__main__':
    unittest.main()
