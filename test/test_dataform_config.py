import os
import re
import unittest
from unittest import mock

from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.plugin_api import PluginApi

#
# Default form $default_ui (templates/base/dataform.htm) with the control_config
# options "hidden" (field not in the form) and "default" (value of a BOOLEAN
# field in a new record), using the form of api_schedule (table 60).
#
# the templates of this repository, independent of ui.wwwroot of the instance (CI: empty folder)
WWWROOT=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'wwwroot')+os.sep
AUTH_HEADERS={"restapi-username": "root", "restapi-password": "password"}
NAME="tsc_dataform"


class TestDataformConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import restapi
        cls.client=restapi.app.test_client()

    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._delete()

        wwwroot=mock.patch.dict(CONFIG['default']['ui'], {"wwwroot": WWWROOT})
        wwwroot.start()
        self.addCleanup(wwwroot.stop)

    def tearDown(self):
        self._delete()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _delete(self):
        exec_raw_sql(self.context, "DELETE FROM api_schedule WHERE name=%s", [NAME], 0, False)
        self.context.commit()

    def _get(self, url):
        response=self.client.get(url, headers=AUTH_HEADERS)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:500])
        return response.get_data(as_text=True)

    def _selected(self, html, name):
        select=re.search(rf'<select[^>]*id="{name}".*?</select>', html, re.S)
        self.assertIsNotNone(select, f"no select {name}")
        return re.search(r'<option selected value="([^"]*)"', select.group(0)).group(1)

    def test_new_record(self):
        html=self._get("/api/v1.0/data/api_schedule?view=$default_ui&app_id=1")
        self.assertIn('id="name"', html)
        self.assertNotIn('id="sys_row_id"', html)
        self.assertEqual(self._selected(html, "is_enabled"), "-1")

    def test_existing_record_keeps_value(self):
        exec_raw_sql(self.context, """INSERT INTO api_schedule (name,cron,action,is_enabled)
            VALUES (%s,'0 7 * * *','api_mcp_demo',0)""", [NAME], 0, False)
        self.context.commit()
        id=exec_raw_sql(self.context, "SELECT id FROM api_schedule WHERE name=%s", [NAME], 1, False)['id']

        html=self._get(f"/api/v1.0/data/api_schedule/{id}?view=$default_ui&app_id=1")
        self.assertNotIn('id="sys_row_id"', html)
        self.assertEqual(self._selected(html, "is_enabled"), "0")

    def test_other_tables_unchanged(self):
        # without "hidden" the field stays in the form
        html=self._get("/api/v1.0/data/api_setting?view=$default_ui&app_id=1")
        self.assertIn('id="sys_row_id"', html)


if __name__=='__main__':
    unittest.main()
