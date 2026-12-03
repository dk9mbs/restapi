import unittest

#from core.database import CommandBuilderFactory
#from core.database import FetchXmlParser
from config import CONFIG
from core.appinfo import AppInfo
from services.plugin_api import PluginApi
from core.plugin import Plugin
from services.table_info import TableInfo

class TestPluginExecution(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def test_by_table_alias(self):
        table_info=TableInfo(self.context, table_alias="dummy_alias")
        self.assertEqual(table_info.table_name, "dummy_table")
        self.assertEqual(table_info.table_alias, "dummy_alias")
        self.assertEqual(table_info.table_id, 999)

    def test_by_table_name(self):
        table_info=TableInfo(self.context, table_name="dummy_table")
        self.assertEqual(table_info.table_name, "dummy_table")
        self.assertEqual(table_info.table_alias, "dummy_alias")
        self.assertEqual(table_info.table_id, 999)

    def test_by_table_id(self):
        table_info=TableInfo(self.context, table_id=999)
        self.assertEqual(table_info.table_name, "dummy_table")
        self.assertEqual(table_info.table_alias, "dummy_alias")
        self.assertEqual(table_info.table_id, 999)

        names=[field['name'] for field in table_info.fields]
        self.assertIn('id', names)
        self.assertIn('name', names)

    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

if __name__ == '__main__':
    unittest.main()
