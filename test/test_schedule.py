import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.exceptions import RestApiBadRequest, RestApiNotAllowed
from core.fetchxmlparser import FetchXmlParser
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi
import api_lib_cron
import api_lib_sun
import api_scheduler

#
# Schedules with cron: api_schedule, api_schedule_validate and api_scheduler
# (docs/core-ai-preparation.md, 5). Test actions tsc_* and schedules tsc_*,
# removed after each test. The time is fixed by replacing api_lib_cron.now.
#
ACTION_CODE="""
calls=[]

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    calls.append(dict(params['input']))
    if params['input'].get('fail'):
        raise ValueError("geplanter Fehler")
"""

MODULE="test_schedule_action"
HANDLER_BASE=900601
MCP_USER_ID=101
# action -> (type, run_async, run_queue)
HANDLERS={
    "tsc_action": ('before', 0, 0),
    "tsc_queue": ('before', -1, -1),
}
TZ=api_lib_cron.timezone("Europe/Berlin")


def local(*args):
    return datetime.datetime(*args, tzinfo=TZ)


class TestSchedule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._dir=tempfile.TemporaryDirectory()
        with open(os.path.join(cls._dir.name, f"{MODULE}.py"), "w") as f:
            f.write(ACTION_CODE)
        sys.path.insert(0, cls._dir.name)

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(cls._dir.name)
        sys.modules.pop(MODULE, None)
        cls._dir.cleanup()

    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._cleanup()
        id=HANDLER_BASE
        for action, (type, run_async, run_queue) in HANDLERS.items():
            exec_raw_sql(self.context, """INSERT INTO api_event_handler
                (id,plugin_module_name,publisher,event,type,sorting,run_async,run_queue)
                VALUES (%s,%s,%s,'execute',%s,10,%s,%s)""", [id, MODULE, action, type, run_async, run_queue], 0, False)
            id+=1
        self.context.commit()

        import test_schedule_action
        self.calls=test_schedule_action.calls
        self.calls.clear()

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        ids=list(range(HANDLER_BASE, HANDLER_BASE+len(HANDLERS)))
        marks=','.join(['%s']*len(ids))
        exec_raw_sql(self.context, f"DELETE FROM api_process_log WHERE event_handler_id IN ({marks})", ids, 0, False)
        exec_raw_sql(self.context, f"DELETE FROM api_event_handler WHERE id IN ({marks})", ids, 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_schedule WHERE name LIKE 'tsc%%'", [], 0, False)

    def _root_id(self):
        return exec_raw_sql(self.context, "SELECT id FROM api_user WHERE username='root'", [], 1, False)['id']

    def _insert(self, name, cron, action="tsc_action", input=None, min_interval=None, owner_id=None, now=None, run_once=False):
        fields=[("name", name), ("cron", cron), ("action", action)]
        if run_once:
            fields.append(("run_once", "-1"))
        if input!=None:
            fields.append(("input", input))
        if min_interval!=None:
            fields.append(("min_interval_minutes", str(min_interval)))
        if owner_id!=None:
            fields.append(("owner_id", str(owner_id)))
        xml='<restapi type="insert"><table name="api_schedule"/><fields>'
        for k, v in fields:
            xml+=f'<field name="{k}"><value>{v}</value></field>'
        xml+='</fields></restapi>'
        with mock.patch.object(api_lib_cron, 'now', return_value=now or local(2027, 1, 13, 18, 0, 20)):
            DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)
        self.context.commit()
        return self._entry(name)

    def _update(self, name, field, value, now):
        xml=f"""<restapi type="update"><table name="api_schedule"/>
            <fields><field name="{field}"><value>{value}</value></field></fields>
            <filter><condition field="name" value="{name}"/></filter></restapi>"""
        with mock.patch.object(api_lib_cron, 'now', return_value=now):
            DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)
        self.context.commit()
        return self._entry(name)

    def _entry(self, name):
        return exec_raw_sql(self.context, "SELECT * FROM api_schedule WHERE name=%s", [name], 1, False)

    def _set_last_run(self, name, value):
        exec_raw_sql(self.context, "UPDATE api_schedule SET last_run_on=%s WHERE name=%s", [value, name], 0, False)
        self.context.commit()

    def _run_scheduler(self, now):
        proxy=ContextProxy(self.context)
        api=PluginApi(self.context, proxy, {}, "api_scheduler")
        with mock.patch.object(api_lib_cron, 'now', return_value=now), \
                mock.patch.object(api_scheduler, '_active_schedules',
                    side_effect=lambda api: [e for e in self._original_active(api) if e['name'].startswith('tsc')]):
            api_scheduler.execute(proxy, {}, {"input": {}, "output": {}}, api)
        self.context.commit()

    _original_active=staticmethod(api_scheduler._active_schedules)

    def test_insert_sets_owner_and_times(self):
        entry=self._insert("tsc_daily", "0 7 * * *", input='{"a": 1}')
        self.assertEqual(entry['owner_id'], self._root_id())
        self.assertEqual(entry['last_run_on'], datetime.datetime(2027, 1, 13, 7, 0))
        self.assertEqual(entry['next_run_on'], datetime.datetime(2027, 1, 14, 7, 0))

    def test_new_entry_does_not_run_at_once(self):
        self._insert("tsc_daily", "0 7 * * *")
        self._run_scheduler(local(2027, 1, 13, 18, 1))
        self.assertEqual(self.calls, [])

    def test_due_entry_runs_once(self):
        self._insert("tsc_daily", "0 7 * * *", input='{"a": 1}')
        self._run_scheduler(local(2027, 1, 14, 7, 0, 3))
        self._run_scheduler(local(2027, 1, 14, 7, 1, 3))
        self._run_scheduler(local(2027, 1, 14, 9, 0, 3))
        self.assertEqual(self.calls, [{"a": 1, "scheduled_for": "2027-01-14T07:00:00"}])
        entry=self._entry("tsc_daily")
        self.assertEqual(entry['last_run_on'], datetime.datetime(2027, 1, 14, 7, 0))
        self.assertEqual(entry['next_run_on'], datetime.datetime(2027, 1, 15, 7, 0))

    def test_skipped_minute_is_made_up(self):
        # the timer did not run at 07:00, the next run at 07:01 starts the action
        self._insert("tsc_daily", "0 7 * * *")
        self._run_scheduler(local(2027, 1, 14, 6, 59, 2))
        self._run_scheduler(local(2027, 1, 14, 7, 1, 2))
        self.assertEqual([c['scheduled_for'] for c in self.calls], ["2027-01-14T07:00:00"])

    def test_many_missed_dates_give_one_run(self):
        self._insert("tsc_five", "*/5 * * * *")
        self._set_last_run("tsc_five", datetime.datetime(2027, 1, 14, 5, 0))
        self._run_scheduler(local(2027, 1, 14, 7, 2, 10))
        self.assertEqual(self.calls, [{"scheduled_for": "2027-01-14T07:00:00"}])

    def test_empty_last_run_is_due(self):
        # e.g. a row of a solution from install.sql, without the before plugin
        self._insert("tsc_daily", "0 7 * * *")
        self._set_last_run("tsc_daily", None)
        self._run_scheduler(local(2027, 1, 14, 6, 0))
        self.assertEqual(self.calls, [{"scheduled_for": "2027-01-13T07:00:00"}])

    def test_disabled_entry_does_not_run(self):
        self._insert("tsc_daily", "0 7 * * *")
        exec_raw_sql(self.context, "UPDATE api_schedule SET is_enabled=0 WHERE name='tsc_daily'", [], 0, False)
        self.context.commit()
        self._run_scheduler(local(2027, 1, 15, 8, 0))
        self.assertEqual(self.calls, [])

    def test_failing_action_does_not_stop_others(self):
        self._insert("tsc_a_fail", "0 7 * * *", input='{"fail": true}')
        self._insert("tsc_b_ok", "0 7 * * *")
        with self.assertLogs("api_scheduler", level="ERROR"):
            self._run_scheduler(local(2027, 1, 14, 7, 0, 5))
        self.assertEqual(len(self.calls), 2)
        # not repeated in the next minute
        self._run_scheduler(local(2027, 1, 14, 7, 1, 5))
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self._entry("tsc_a_fail")['last_run_on'], datetime.datetime(2027, 1, 14, 7, 0))

    def test_owner_is_caller_of_async_run(self):
        self._insert("tsc_queue", "0 7 * * *", action="tsc_queue", owner_id=MCP_USER_ID)
        self.assertEqual(self._entry("tsc_queue")['owner_id'], MCP_USER_ID)
        self._run_scheduler(local(2027, 1, 14, 7, 0, 5))
        row=exec_raw_sql(self.context, "SELECT user_id, status_id FROM api_process_log WHERE event_handler_id=%s",
            [HANDLER_BASE+1], 1, False)
        self.assertEqual(row['user_id'], MCP_USER_ID)
        self.assertEqual(row['status_id'], 0)

    def test_run_once(self):
        entry=self._insert("tsc_once", "30 14 14 1 *", input='{"a": 1}', run_once=True)
        self.assertEqual(entry['run_once'], -1)
        self.assertEqual(entry['next_run_on'], datetime.datetime(2027, 1, 14, 14, 30))
        self._run_scheduler(local(2027, 1, 14, 14, 29, 3))
        self.assertEqual(self.calls, [])
        self._run_scheduler(local(2027, 1, 14, 14, 30, 3))
        self._run_scheduler(local(2027, 1, 14, 14, 31, 3))
        self.assertEqual(self.calls, [{"a": 1, "scheduled_for": "2027-01-14T14:30:00"}])
        entry=self._entry("tsc_once")
        self.assertEqual(entry['is_enabled'], 0)
        self.assertEqual(entry['last_run_on'], datetime.datetime(2027, 1, 14, 14, 30))
        self.assertIsNone(entry['next_run_on'])
        # a recurring expression runs only at its next date as well
        self._run_scheduler(local(2028, 1, 14, 14, 30, 3))
        self.assertEqual(len(self.calls), 1)

    def test_run_once_recurring_expression(self):
        self._insert("tsc_once", "*/5 * * * *", run_once=True)
        self._insert("tsc_every", "*/5 * * * *")
        for minute in (5, 10, 15):
            self._run_scheduler(local(2027, 1, 13, 18, minute, 3))
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self._entry("tsc_once")['is_enabled'], 0)
        self.assertEqual(self._entry("tsc_every")['is_enabled'], -1)

    def test_run_once_failing_action(self):
        self._insert("tsc_once", "0 7 * * *", input='{"fail": true}', run_once=True)
        with self.assertLogs("api_scheduler", level="ERROR"):
            self._run_scheduler(local(2027, 1, 14, 7, 0, 5))
        self._run_scheduler(local(2027, 1, 15, 7, 0, 5))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self._entry("tsc_once")['is_enabled'], 0)

    def test_run_once_switched_on_again(self):
        self._insert("tsc_once", "0 7 * * *", run_once=True)
        self._run_scheduler(local(2027, 1, 14, 7, 0, 5))
        # switched on in the evening: does not run at once, but at the next date
        entry=self._update("tsc_once", "is_enabled", "-1", local(2027, 1, 16, 20, 0))
        self.assertEqual(entry['last_run_on'], datetime.datetime(2027, 1, 16, 7, 0))
        self.assertEqual(entry['next_run_on'], datetime.datetime(2027, 1, 17, 7, 0))
        self._run_scheduler(local(2027, 1, 16, 20, 1))
        self.assertEqual(len(self.calls), 1)
        self._run_scheduler(local(2027, 1, 17, 7, 0, 5))
        self.assertEqual([c['scheduled_for'] for c in self.calls], ["2027-01-14T07:00:00", "2027-01-17T07:00:00"])
        self.assertEqual(self._entry("tsc_once")['is_enabled'], 0)

    def test_invalid_cron(self):
        for cron in ("61 * * * *", "* * * *", "jeden Tag"):
            with self.assertRaises(RestApiBadRequest):
                self._insert("tsc_bad", cron)
            self.context.get_connection().rollback()

    def test_min_interval(self):
        with self.assertRaises(RestApiBadRequest):
            self._insert("tsc_bad", "*/5 * * * *", min_interval=10)
        self.context.get_connection().rollback()
        self.assertEqual(self._insert("tsc_ok", "*/10 * * * *", min_interval=10)['min_interval_minutes'], 10)

    def test_action_and_input(self):
        with self.assertRaises(RestApiBadRequest):
            self._insert("tsc_bad", "0 7 * * *", action="tsc_not_registered")
        self.context.get_connection().rollback()
        for input in ("{kein json", "[1, 2]"):
            with self.assertRaises(RestApiBadRequest):
                self._insert("tsc_bad", "0 7 * * *", input=input)
            self.context.get_connection().rollback()

    def test_update_checks_and_resets_times(self):
        self._insert("tsc_daily", "0 7 * * *")
        with self.assertRaises(RestApiBadRequest):
            self._update("tsc_daily", "cron", "99 * * * *", local(2027, 1, 13, 20, 0))
        self.context.get_connection().rollback()
        with self.assertRaises(RestApiBadRequest):
            self._update("tsc_daily", "min_interval_minutes", "2000", local(2027, 1, 13, 20, 0))
        self.context.get_connection().rollback()

        entry=self._update("tsc_daily", "cron", "0 19 * * *", local(2027, 1, 13, 20, 0))
        self.assertEqual(entry['last_run_on'], datetime.datetime(2027, 1, 13, 19, 0))
        self.assertEqual(entry['next_run_on'], datetime.datetime(2027, 1, 14, 19, 0))

    # sunset at 51.0 N, 10.0 E: 13.01.2027 16:38, 14.01.2027 16:40
    def test_sun_event(self):
        with mock.patch.object(api_lib_sun, 'location', return_value=(51.0, 10.0)):
            entry=self._insert("tsc_sun", "$sunset-30", input='{"a": 1}')
            due=entry['next_run_on']
            self.assertEqual(entry['last_run_on'].date(), datetime.date(2027, 1, 13))
            self.assertEqual(due.date(), datetime.date(2027, 1, 14))
            self.assertEqual(due.hour, 16)

            now=due.replace(tzinfo=TZ)
            self._run_scheduler(now-datetime.timedelta(seconds=1))
            self.assertEqual(self.calls, [])
            self._run_scheduler(now+datetime.timedelta(seconds=3))
            self._run_scheduler(now+datetime.timedelta(seconds=63))
            self._run_scheduler(now+datetime.timedelta(hours=12))
        self.assertEqual(self.calls, [{"a": 1, "scheduled_for": due.isoformat()}])
        entry=self._entry("tsc_sun")
        self.assertEqual(entry['last_run_on'], due)
        self.assertEqual(entry['next_run_on'].date(), datetime.date(2027, 1, 15))

    def test_sun_event_without_location(self):
        with mock.patch.object(api_lib_sun, 'location', side_effect=ValueError("no location")):
            with self.assertRaises(RestApiBadRequest):
                self._insert("tsc_bad", "$sunset")
            self.context.get_connection().rollback()
            # other schedules still run
            self._insert("tsc_daily", "0 7 * * *")
            self._run_scheduler(local(2027, 1, 14, 7, 0, 3))
        self.assertEqual(len(self.calls), 1)

    def test_call_on_behalf_only_for_admins(self):
        mcp=exec_raw_sql(self.context, "SELECT password FROM api_user WHERE id=%s", [MCP_USER_ID], 1, False)
        context=AppInfo.create_context(AppInfo.login("mcp", mcp['password']))
        try:
            api=PluginApi(context, ContextProxy(context), {}, "test_schedule")
            with self.assertRaises(RestApiNotAllowed):
                api.action.call_on_behalf("tsc_action", {}, self._root_id())
        finally:
            AppInfo.save_context(context, True)
            AppInfo.logoff(context)
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
