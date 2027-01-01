import time
import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.plugin_api import PluginApi
import timerservice

#
# Robust timer service: a failing handler must not stop the other handlers or the
# timer thread.
# - Plugin.execute(..., continue_on_error=True): handler with a missing module or a
#   sync plugin that raises is logged, the next handler runs
# - default (False): the exception goes to the caller, as before
# - a sync plugin with raise_exception and is_single_instance gets its end status,
#   so it is not left RUNNING
# - Wait keeps calling its callback after an exception
#
PUBLISHER="$test_timer_robust"
MISSING="trb_missing_module"
OK_CODE='params["output"]["ran"]=params["output"].get("ran", 0)+1\n'
ERROR_CODE='raise ValueError("trb error")\n'

class TestTimerRobust(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._cleanup()

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        # one id after the other: uses the index on event_handler_id (the log can be big)
        for row in exec_raw_sql(self.context, "SELECT id FROM api_event_handler WHERE publisher=%s", [PUBLISHER], 0, False) or []:
            exec_raw_sql(self.context, "DELETE FROM api_process_log WHERE event_handler_id=%s", [row['id']], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_event_handler WHERE publisher=%s", [PUBLISHER], 0, False)
        self.context.commit()

    def _handler(self, module, sorting, code=None, single_instance=0):
        exec_raw_sql(self.context, """INSERT INTO api_event_handler
            (plugin_module_name,publisher,event,type,inline_code,sorting,is_single_instance,status_id,solution_id)
            VALUES (%s,%s,'execute','after',%s,%s,%s,'WAITING',1)""",
            [module, PUBLISHER, code, sorting, single_instance], 0, False)
        self.context.commit()
        return exec_raw_sql(self.context, "SELECT max(id) AS id FROM api_event_handler WHERE publisher=%s",
            [PUBLISHER], 1, False)['id']

    def _execute(self, continue_on_error):
        params={"input": {}, "output": {}}
        Plugin(self.context, PUBLISHER, 'execute').execute('after', params, continue_on_error=continue_on_error)
        return params['output']

    def test_missing_module_default_raises(self):
        self._handler(MISSING, 1)
        self._handler('api_exec_inline_code', 2, OK_CODE)
        with self.assertRaises(ModuleNotFoundError):
            self._execute(False)

    def test_missing_module_continue(self):
        self._handler(MISSING, 1)
        self._handler('api_exec_inline_code', 2, OK_CODE)
        self.assertEqual(self._execute(True), {"ran": 1})

    def test_raising_plugin_continue(self):
        self._handler('api_exec_inline_code', 1, ERROR_CODE)
        self._handler('api_exec_inline_code', 2, OK_CODE)
        with self.assertRaises(ValueError):
            self._execute(False)
        self.assertEqual(self._execute(True), {"ran": 1})

    def test_single_instance_not_left_running(self):
        id=self._handler('api_exec_inline_code', 1, ERROR_CODE, single_instance=-1)
        with self.assertRaises(ValueError):
            self._execute(False)
        self.context.commit()
        status=exec_raw_sql(self.context, "SELECT status_id FROM api_event_handler WHERE id=%s", [id], 1, False)['status_id']
        self.assertEqual(status, "WAITING")
        # so it runs again in the next minute
        self.assertEqual(len(Plugin(self.context, PUBLISHER, 'execute')._plugins), 1)

    def test_wait_survives_exception(self):
        calls=[]
        def callback(session_id):
            calls.append(session_id)
            if len(calls)==1:
                raise RuntimeError("first call fails")

        wait=timerservice.Wait(0.05, "sid", callback)
        wait.start()
        try:
            deadline=time.time()+5
            while len(calls)<3 and time.time()<deadline:
                time.sleep(0.05)
            self.assertTrue(wait.is_alive())
        finally:
            wait.kill()
            wait.join()
        self.assertGreaterEqual(len(calls), 3)
        self.assertEqual(set(calls), {"sid"})

if __name__ == '__main__':
    unittest.main()
