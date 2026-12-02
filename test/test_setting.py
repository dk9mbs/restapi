import unittest

from core.database import CommandBuilderFactory
from core.database import FetchXmlParser
from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.plugin_api import PluginApi
from core.fetchxmlparser import FetchXmlParser
from core.setting import Setting
from core.sql import exec_raw_sql

class TestFetchxmlParser(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def test_setting(self):
        exec_raw_sql(self.context, """INSERT INTO api_setting (setting,value,description,solution_id)
            VALUES ('test.setting','test_value','test',1) ON DUPLICATE KEY UPDATE value='test_value'""", [], 0, True)
        try:
            self.assertEqual(Setting.get_value(self.context, 'test.setting'), 'test_value')
        finally:
            exec_raw_sql(self.context, "DELETE FROM api_setting WHERE setting='test.setting'", [], 0, True)

    def test_setting_default_value(self):
        self.assertEqual(Setting.get_value(self.context, 'test.setting.not.existing', 'default'), 'default')


    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

if __name__ == '__main__':
    unittest.main()
