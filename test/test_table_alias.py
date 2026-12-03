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

if __name__ == '__main__':
    unittest.main()
