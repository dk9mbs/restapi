import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.plugin_api import PluginApi
from core.fetchxmlparser import FetchXmlParser
from core.fetchsqlparser import FetchSqlParser
from services.database import DatabaseServices

"""
Tables whose api_table alias differs from the sql table name
(basedata: alias dummy_alias, table dummy_table, id 999).
"""
class TestTableAlias(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def tearDown(self):
        AppInfo.logoff(self.context)
        self.context.close()

    def test_fetchxml_select(self):
        parser=FetchXmlParser("""<restapi type="select"><table name="dummy_alias"/></restapi>""", self.context)
        self.assertEqual(parser.get_table_by_alias("dummy_table")['meta']['id'], 999)
        rs=DatabaseServices.exec(parser, self.context, fetch_mode=0)
        self.assertIsInstance(rs.get_result(), list)

    def test_fetchxml_join(self):
        parser=FetchXmlParser("""<restapi type="select"><table name="api_table"/>
            <joins><join table="dummy_alias" alias="d" type="LEFT" condition="d.id=api_table.id"/></joins>
            </restapi>""", self.context)
        self.assertEqual(parser.get_table_by_alias("d")['meta']['id'], 999)
        DatabaseServices.exec(parser, self.context, fetch_mode=0)

    def test_fetchsql_select(self):
        parser=FetchSqlParser("SELECT id, name FROM dummy_alias", self.context)
        self.assertEqual(parser.get_table_by_alias("dummy_table")['meta']['id'], 999)
        DatabaseServices.exec(parser, self.context, fetch_mode=0)

    def _sql_exec(self, xml):
        parser=FetchXmlParser(xml, self.context)
        sql=parser.get_sql()[0]
        DatabaseServices.exec(parser, self.context, fetch_mode=0)
        return sql

    # references by the api alias, the sql uses the table name
    def test_fetchxml_references_with_api_alias(self):
        sql=self._sql_exec("""<restapi type="select"><table name="dummy_alias"/>
            <select><field name="name" table_alias="dummy_alias"/></select>
            <filter><condition field="id" alias="dummy_alias" value="1"/></filter>
            <orderby><field name="name" alias="dummy_alias"/></orderby></restapi>""")
        self.assertNotIn("dummy_alias", sql)
        self.assertIn("dummy_table.name", sql)

    def test_fetchxml_join_condition_with_api_alias(self):
        sql=self._sql_exec("""<restapi type="select"><table name="api_table"/>
            <joins><join table="dummy_alias" type="LEFT" condition="dummy_alias.id=api_table.id"/></joins>
            <select><field name="name" table_alias="dummy_alias"/></select></restapi>""")
        self.assertNotIn("dummy_alias", sql)
        self.assertIn("dummy_table.id=api_table.id", sql)

    def test_fetchxml_own_alias_wins(self):
        sql=self._sql_exec("""<restapi type="select"><table name="dummy_alias" alias="d"/>
            <select><field name="name" table_alias="d"/></select></restapi>""")
        self.assertIn("d.name", sql)
        with self.assertRaises(Exception):
            FetchXmlParser("""<restapi type="select"><table name="dummy_alias" alias="d"/>
                <select><field name="name" table_alias="dummy_alias"/></select></restapi>""", self.context).get_sql()

    # columns qualified with the api alias, the sql uses the table name
    def test_fetchsql_qualified_with_api_alias(self):
        parser=FetchSqlParser("SELECT dummy_alias.name FROM dummy_alias WHERE dummy_alias.id=1 ORDER BY dummy_alias.name", self.context)
        sql=parser.get_sql()[0]
        self.assertIn("dummy_table.name", sql)
        self.assertNotIn("dummy_alias", sql)
        DatabaseServices.exec(parser, self.context, fetch_mode=0)

    def test_fetchsql_own_alias_wins(self):
        with self.assertRaises(Exception):
            FetchSqlParser("SELECT dummy_alias.name FROM dummy_alias d", self.context).get_sql()

if __name__ == '__main__':
    unittest.main()
