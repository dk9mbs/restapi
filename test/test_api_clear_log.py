import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.plugin_api import PluginApi
import api_clear_log

#
# api_clear_log deletes entries of api_process_log older than the hours in
# api_setting core.process_log.keep_hours (default 1), whatever their status,
# except jobs still waiting in the queue (status 0, run_async -1).
# Test entries tcl-* belong to the temporary event handler HANDLER_ID.
#
HANDLER_ID=900621
SETTING="core.process_log.keep_hours"

# id -> (status_id, run_async, hours old)
ENTRIES={
    "tcl-ok-2h": (10, 0, 2),
    "tcl-error-2h": (20, 0, 2),
    "tcl-timeout-2h": (30, 0, 2),
    "tcl-worker-2h": (5, -1, 2),
    "tcl-pending-sync-2h": (0, 0, 2),
    "tcl-waiting-2h": (0, -1, 2),
    "tcl-ok-4h": (10, 0, 4),
    "tcl-error-4h": (20, 0, 4),
    "tcl-waiting-4h": (0, -1, 4),
    "tcl-ok-new": (10, 0, 0),
    "tcl-error-new": (20, 0, 0),
    "tcl-pending-sync-new": (0, 0, 0),
}


def expected_remaining(keep_hours):
    return sorted(id for id, (status_id, run_async, hours) in ENTRIES.items()
        if hours<keep_hours or (status_id==0 and run_async==-1))


class TestApiClearLog(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        row=exec_raw_sql(self.context, "SELECT value FROM api_setting WHERE setting=%s", [SETTING], 1, False)
        self.setting_before=None if row==None else row['value']

        self._cleanup()
        exec_raw_sql(self.context, """INSERT INTO api_event_handler (id,plugin_module_name,publisher,event,type)
            VALUES (%s,'tcl_dummy','tcl_dummy','execute','before')""", [HANDLER_ID], 0, False)
        for id, (status_id, run_async, hours) in ENTRIES.items():
            exec_raw_sql(self.context, """INSERT INTO api_process_log (id,created_on,status_id,event_handler_id,run_async)
                VALUES (%s, NOW() - INTERVAL %s HOUR, %s, %s, %s)""", [id, hours, status_id, HANDLER_ID, run_async], 0, False)
        self.context.commit()

    def tearDown(self):
        self._cleanup()
        self._set(self.setting_before)
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        exec_raw_sql(self.context, "DELETE FROM api_process_log WHERE event_handler_id=%s", [HANDLER_ID], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_event_handler WHERE id=%s", [HANDLER_ID], 0, False)

    # None: setting missing
    def _set(self, value):
        exec_raw_sql(self.context, "DELETE FROM api_setting WHERE setting=%s", [SETTING], 0, False)
        if value!=None:
            exec_raw_sql(self.context, """INSERT INTO api_setting (setting,value,description,solution_id)
                VALUES (%s,%s,'test',1)""", [SETTING, value], 0, False)
        self.context.commit()

    def _run(self):
        plugin_context={"process_id": None, "cancel": False}
        api=PluginApi(self.context, ContextProxy(self.context), plugin_context, "api_clear_log")
        api_clear_log.execute(api.context, plugin_context, {}, api)
        self.context.commit()

        rows=exec_raw_sql(self.context, "SELECT id FROM api_process_log WHERE event_handler_id=%s", [HANDLER_ID], 0, False)
        return sorted(row['id'] for row in rows)

    def test_default_one_hour(self):
        self._set("1")
        self.assertEqual(self._run(), expected_remaining(1))

    def test_setting_missing(self):
        self._set(None)
        self.assertEqual(self._run(), expected_remaining(1))

    def test_own_value(self):
        self._set("3")
        self.assertEqual(self._run(), expected_remaining(3))
        self.assertIn("tcl-error-2h", self._run())
        self.assertNotIn("tcl-error-4h", self._run())

    def test_invalid_value(self):
        for value in ["", "abc", "0", "-5", "1.5"]:
            self._set(value)
            with self.assertLogs("api_clear_log", level="WARNING"):
                self.assertEqual(self._run(), expected_remaining(1), value)


if __name__=='__main__':
    unittest.main()
