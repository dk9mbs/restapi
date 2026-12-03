import unittest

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

    def test_001_create_activity_by_tag(self):
        # Alarme legt die Aktion api_create_alert an (früher services/activity.py)
        params={"input": {"subject": "IOT Sensor Fehler (Watchdog)",
            "msg_text": "Wohnzimmer01 liefert keine Daten (Watchdogtime)",
            "tag": "iot-sensoer-watchdog-error", "status_id": 1}, "output": {}}
        Plugin(self.context, "api_create_alert", "execute").execute('before', params)
        self.assertIn('id', params['output'])

        # gleicher Tag und Status: der vorhandene Alarm wird aktualisiert, kein neuer angelegt
        id=params['output']['id']
        params['output']={}
        Plugin(self.context, "api_create_alert", "execute").execute('before', params)
        self.assertEqual(str(params['output']['id']), str(id))

    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

if __name__ == '__main__':
    unittest.main()
