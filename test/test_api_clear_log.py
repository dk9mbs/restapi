import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.plugin_api import PluginApi
import api_clear_log

#
# api_clear_log deletes entries of api_process_log older than one hour, whatever
# their status, except jobs still waiting in the queue (status 0, run_async -1).
# Test entries tcl-* belong to the temporary event handler HANDLER_ID.
#
HANDLER_ID=900621

# id -> (status_id, run_async, hours old, deleted)
ENTRIES={
    "tcl-ok-old": (10, 0, 2, True),
    "tcl-error-old": (20, 0, 2, True),
    "tcl-timeout-old": (30, 0, 2, True),
    "tcl-worker-old": (5, -1, 2, True),
    "tcl-pending-sync-old": (0, 0, 2, True),
    "tcl-thread-pending-old": (0, -1, 2, False),
    "tcl-ok-new": (10, 0, 0, False),
    "tcl-error-new": (20, 0, 0, False),
    "tcl-pending-sync-new": (0, 0, 0, False),
}


class TestApiClearLog(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._cleanup()
        exec_raw_sql(self.context, """INSERT INTO api_event_handler (id,plugin_module_name,publisher,event,type)
            VALUES (%s,'tcl_dummy','tcl_dummy','execute','before')""", [HANDLER_ID], 0, False)
        for id, (status_id, run_async, hours, deleted) in ENTRIES.items():
            exec_raw_sql(self.context, """INSERT INTO api_process_log (id,created_on,status_id,event_handler_id,run_async)
                VALUES (%s, NOW() - INTERVAL %s HOUR, %s, %s, %s)""", [id, hours, status_id, HANDLER_ID, run_async], 0, False)
        self.context.commit()

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        exec_raw_sql(self.context, "DELETE FROM api_process_log WHERE event_handler_id=%s", [HANDLER_ID], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_event_handler WHERE id=%s", [HANDLER_ID], 0, False)

    def test_delete_old_entries(self):
        plugin_context={"process_id": None, "cancel": False}
        api=PluginApi(self.context, ContextProxy(self.context), plugin_context, "api_clear_log")
        api_clear_log.execute(api.context, plugin_context, {}, api)
        self.context.commit()

        rows=exec_raw_sql(self.context, "SELECT id FROM api_process_log WHERE event_handler_id=%s", [HANDLER_ID], 0, False)
        remaining=sorted(row['id'] for row in rows)
        expected=sorted(id for id, entry in ENTRIES.items() if not entry[3])
        self.assertEqual(remaining, expected)


if __name__=='__main__':
    unittest.main()
