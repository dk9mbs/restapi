import unittest

from core.database import CommandBuilderFactory
from core.database import FetchXmlParser
from config import CONFIG
from core.appinfo import AppInfo
from services.plugin_api import PluginApi
from core.plugin import Plugin

class TestPluginExecution(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def test_clearlog(self):
        from core.context import ContextProxy
        from plugins.api_clear_log import execute

        proxy=ContextProxy(self.context)
        execute(proxy, {}, {}, PluginApi(self.context, proxy, {}, "api_clear_log"))


    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

if __name__ == '__main__':
    unittest.main()
