import datetime
import json
import os
import re
import unittest
from unittest import mock

from config import CONFIG
from core.appinfo import AppInfo
from core.fetchxmlparser import FetchXmlParser
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.database import DatabaseServices
from services.plugin_api import PluginApi
import api_lib_cron

#
# Switching a schedule on does not run it at once (api_schedule_validate): an
# inactive entry inserted with SQL (last_run_on empty, like the example in
# basedata.sql) or one that was off for days gets last_run_on/next_run_on from now.
# Uses the core action api_process_get_result as target, schedules tse_*.
#
TZ=api_lib_cron.timezone("Europe/Berlin")
ACTION="api_process_get_result"


def local(*args):
    return datetime.datetime(*args, tzinfo=TZ)


class TestScheduleEnable(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._cleanup()
        self.context.commit()

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        exec_raw_sql(self.context, "DELETE FROM api_schedule WHERE name LIKE 'tse%%'", [], 0, False)

    def _insert_sql(self, name, cron, is_enabled=0, last_run_on=None):
        exec_raw_sql(self.context, """INSERT INTO api_schedule(name,cron,action,input,is_enabled,last_run_on)
            VALUES (%s,%s,%s,'{}',%s,%s)""", [name, cron, ACTION, is_enabled, last_run_on], 0, False)
        self.context.commit()

    def _update(self, values, now, name=None):
        fields=''.join(f'<field name="{k}"><value>{v}</value></field>' for k, v in values.items())
        cond=f'<condition field="name" value="{name}"/>' if name else '<condition field="name" value="tse%" operator="like"/>'
        xml=f"""<restapi type="update"><table name="api_schedule"/><fields>{fields}</fields>
            <filter>{cond}</filter></restapi>"""
        with mock.patch.object(api_lib_cron, 'now', return_value=now):
            DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context)
        self.context.commit()

    def _entry(self, name):
        return exec_raw_sql(self.context, "SELECT * FROM api_schedule WHERE name=%s", [name], 1, False)

    def test_switch_on_sets_times(self):
        self._insert_sql("tse_example", "45 6 * * *")
        self._update({"is_enabled": "-1"}, local(2027, 1, 13, 18, 0), "tse_example")
        entry=self._entry("tse_example")
        self.assertEqual(entry['is_enabled'], -1)
        self.assertEqual(entry['last_run_on'], datetime.datetime(2027, 1, 13, 6, 45))
        self.assertEqual(entry['next_run_on'], datetime.datetime(2027, 1, 14, 6, 45))

    def test_switch_on_after_days_off(self):
        self._insert_sql("tse_old", "45 6 * * *", last_run_on=datetime.datetime(2027, 1, 1, 6, 45))
        self._update({"is_enabled": "-1"}, local(2027, 1, 13, 18, 0), "tse_old")
        self.assertEqual(self._entry("tse_old")['last_run_on'], datetime.datetime(2027, 1, 13, 6, 45))

    def test_already_enabled_keeps_times(self):
        last=datetime.datetime(2027, 1, 12, 6, 45)
        self._insert_sql("tse_on", "45 6 * * *", is_enabled=-1, last_run_on=last)
        self._update({"is_enabled": "-1"}, local(2027, 1, 13, 18, 0), "tse_on")
        self.assertEqual(self._entry("tse_on")['last_run_on'], last)

    def test_switch_off_keeps_times(self):
        last=datetime.datetime(2027, 1, 12, 6, 45)
        self._insert_sql("tse_off", "45 6 * * *", is_enabled=-1, last_run_on=last)
        self._update({"is_enabled": "0"}, local(2027, 1, 13, 18, 0), "tse_off")
        entry=self._entry("tse_off")
        self.assertEqual((entry['is_enabled'], entry['last_run_on']), (0, last))

    def test_switch_on_with_new_cron_uses_new_cron(self):
        self._insert_sql("tse_cron", "45 6 * * *")
        self._update({"is_enabled": "-1", "cron": "0 12 * * *"}, local(2027, 1, 13, 18, 0), "tse_cron")
        entry=self._entry("tse_cron")
        self.assertEqual(entry['last_run_on'], datetime.datetime(2027, 1, 13, 12, 0))
        self.assertEqual(entry['next_run_on'], datetime.datetime(2027, 1, 14, 12, 0))

    def test_switch_on_many_with_same_cron(self):
        self._insert_sql("tse_a", "45 6 * * *")
        self._insert_sql("tse_b", "45 6 * * *")
        self._update({"is_enabled": "-1"}, local(2027, 1, 13, 18, 0))
        for name in ("tse_a", "tse_b"):
            self.assertEqual(self._entry(name)['last_run_on'], datetime.datetime(2027, 1, 13, 6, 45))

    def test_switch_on_many_with_different_cron_keeps_times(self):
        # the values of an update apply to all rows: no common date, nothing is set
        self._insert_sql("tse_c", "45 6 * * *")
        self._insert_sql("tse_d", "0 12 * * *")
        self._update({"is_enabled": "-1"}, local(2027, 1, 13, 18, 0))
        for name in ("tse_c", "tse_d"):
            entry=self._entry(name)
            self.assertEqual((entry['is_enabled'], entry['last_run_on']), (-1, None))


#
# The inactive example agent and schedule in basedata.sql
#
class TestExampleAgent(unittest.TestCase):
    def setUp(self):
        path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "install", "db", "basedata.sql")
        with open(path, encoding="utf-8") as f:
            self.sql=f.read()

    def test_example_rows_in_basedata(self):
        agent=re.search(r"INSERT IGNORE INTO api_ai_agent\(([^)]*)\)\s*VALUES \(1,'example_process_errors'", self.sql)
        schedule=re.search(r"INSERT IGNORE INTO api_schedule\(([^)]*)\)\s*VALUES \(1,'([^']*)','([^']*)','api_ai_agent_execute',\s*'([^']*)',1,0,1\);", self.sql)
        self.assertIsNotNone(agent)
        self.assertIsNotNone(schedule)
        self.assertEqual(json.loads(schedule.group(4)), {"agent": "example_process_errors"})
        self.assertTrue(api_lib_cron.is_valid(schedule.group(3)))
        self.assertGreaterEqual(api_lib_cron.min_interval_minutes(schedule.group(3)), 5)

    def test_example_after_users(self):
        # owner_id 1 (root) must exist before the rows (foreign key on a new database)
        self.assertLess(self.sql.index("VALUES (1,'root',"), self.sql.index("INTO api_ai_agent(id,"))
        self.assertLess(self.sql.index("VALUES (1,'root',"), self.sql.index("INTO api_schedule(id,"))

    def test_example_in_db_inactive(self):
        AppInfo.init(__name__, CONFIG['default'])
        context=AppInfo.create_context(AppInfo.login("root","password"))
        try:
            agent=exec_raw_sql(context, "SELECT * FROM api_ai_agent WHERE name='example_process_errors'", [], 1, False)
            schedule=exec_raw_sql(context, "SELECT * FROM api_schedule WHERE id=1", [], 1, False)
        finally:
            AppInfo.logoff(context)
        self.assertIsNotNone(agent, "example agent missing - run install/db/basedata.sql")
        self.assertEqual((agent['is_enabled'], agent['allow_write'], agent['owner_id']), (0, 0, 1))
        self.assertIsNotNone(schedule)
        self.assertEqual(schedule['is_enabled'], 0)
        self.assertEqual(json.loads(schedule['input'])['agent'], agent['name'])


if __name__=='__main__':
    unittest.main()
