import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.plugin import Plugin
from services.plugin_api import PluginApi

#
# api.ai against the test database (docs/core-ai-preparation.md, 7.5 and 7.6):
# the settings ai.* from basedata.sql exist, and a short complete() with the real
# model. The model call only runs if ai.api_key is set in the test database,
# otherwise it is skipped (it costs money and needs network).
#
AI_SETTINGS=['ai.provider', 'ai.model', 'ai.api_key', 'ai.max_tokens', 'ai.timeout_sec', 'ai.context_max_bytes']


class TestAiLive(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self.api=PluginApi(self.context, ContextProxy(self.context), {"process_id": None, "cancel": False}, __name__)

    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def test_settings_exist(self):
        missing=[name for name in AI_SETTINGS if self.api.setting.get_value(name, None) is None]
        self.assertEqual(missing, [], "run basedata.sql")
        self.assertNotEqual(self.api.setting.get_value('ai.provider'), '')
        self.assertGreater(int(self.api.setting.get_value('ai.max_tokens')), 0)

    def test_complete_with_real_model(self):
        if not self.api.setting.get_value('ai.api_key') or not self.api.setting.get_value('ai.model'):
            self.skipTest("ai.api_key or ai.model not set in the test database")

        text=self.api.ai.complete("Sag Hallo. Antworte mit einem Wort.", timeout=60)
        self.assertIsInstance(text, str)
        self.assertNotEqual(text.strip(), "")


if __name__=='__main__':
    unittest.main()
