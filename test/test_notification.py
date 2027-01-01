import unittest
from unittest import mock

import requests

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.plugin_api import PluginApi
import api_notification_nc_talk

#
# Notifications (docs/notification.md): plugin api_notification_nc_talk sends the open
# messages of channel nc_talk. Nextcloud is replaced by a mock of requests.post.
# Test rows: message starts with PREFIX, other channel 'tn_other' only for the test.
#
PREFIX="test_notification "
OTHER_CHANNEL="tn_other"
SETTINGS={"notification.nc_talk.url": "cloud.example.org/",
    "notification.nc_talk.username": "bot",
    "notification.nc_talk.app_password": "secret",
    "notification.nc_talk.room_token": "room1",
    "notification.nc_talk.max_attempts": "3"}

class FakeResponse:
    def __init__(self, status_code, text=""):
        self.status_code=status_code
        self.text=text

class TestNotification(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._cleanup()
        exec_raw_sql(self.context, "INSERT INTO api_notification_channel (id,name) VALUES (%s,%s)",
            [OTHER_CHANNEL, "Test"], 0, False)
        self.context.commit()

    def tearDown(self):
        self._cleanup()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        exec_raw_sql(self.context, "DELETE FROM api_notification WHERE message LIKE %s", [PREFIX+"%"], 0, False)
        exec_raw_sql(self.context, "DELETE FROM api_notification_channel WHERE id=%s", [OTHER_CHANNEL], 0, False)

    def _add(self, text, channel=None, status="new", attempts=0):
        sql="INSERT INTO api_notification (message,status_id,attempts) VALUES (%s,%s,%s)"
        values=[PREFIX+text, status, attempts]
        if channel!=None:
            sql="INSERT INTO api_notification (message,status_id,attempts,channel_id) VALUES (%s,%s,%s,%s)"
            values.append(channel)
        exec_raw_sql(self.context, sql, values, 0, False)
        self.context.commit()
        return exec_raw_sql(self.context, "SELECT max(id) AS id FROM api_notification", [], 1, False)['id']

    def _row(self, id):
        self.context.commit()
        return exec_raw_sql(self.context, "SELECT * FROM api_notification WHERE id=%s", [id], 1, False)

    def _run(self, post, settings=SETTINGS):
        proxy=ContextProxy(self.context)
        api=PluginApi(self.context, proxy, {}, "api_notification_nc_talk")
        values=lambda name, default='': settings.get(name, default)
        with mock.patch.object(api.setting, "get_value", side_effect=values), \
                mock.patch.object(api_notification_nc_talk.requests, "post", side_effect=post) as posted:
            api_notification_nc_talk.execute(proxy, {}, {"input": {}, "output": {}}, api)
        return posted

    def test_defaults(self):
        row=self._row(self._add("default"))
        self.assertEqual(row['channel_id'], "nc_talk")
        self.assertEqual(row['status_id'], "new")
        self.assertEqual(row['attempts'], 0)
        self.assertTrue(row['sys_row_id'])

    def test_sent(self):
        id=self._add("ok")
        posted=self._run(lambda *a, **kw: FakeResponse(201))
        sent=[c for c in posted.call_args_list if c.kwargs['json']['message']==PREFIX+"ok"]
        self.assertEqual(len(sent), 1)
        args, kwargs=sent[0].args, sent[0].kwargs
        self.assertEqual(args[0], "https://cloud.example.org/ocs/v2.php/apps/spreed/api/v1/chat/room1")
        self.assertEqual(kwargs['auth'], ("bot", "secret"))
        self.assertEqual(kwargs['headers']['OCS-APIRequest'], "true")
        row=self._row(id)
        self.assertEqual((row['status_id'], row['attempts'], row['last_error']), ("sent", 1, None))
        self.assertIsNotNone(row['sent_on'])

        # sent: not again
        posted=self._run(lambda *a, **kw: FakeResponse(201))
        self.assertNotIn(PREFIX+"ok", [c.kwargs['json']['message'] for c in posted.call_args_list])

    def test_failed_and_max_attempts(self):
        id=self._add("error")
        for attempt in (1, 2, 3):
            self._run(lambda *a, **kw: FakeResponse(500, "kaputt"))
            row=self._row(id)
            self.assertEqual((row['status_id'], row['attempts']), ("failed", attempt))
            self.assertIn("500", row['last_error'])
        # max_attempts 3 reached: no fourth try
        posted=self._run(lambda *a, **kw: FakeResponse(201))
        self.assertNotIn(PREFIX+"error", [c.kwargs['json']['message'] for c in posted.call_args_list])
        self.assertEqual(self._row(id)['attempts'], 3)

    def test_failed_is_retried(self):
        id=self._add("retry", status="failed", attempts=1)
        self._run(lambda *a, **kw: FakeResponse(200))
        row=self._row(id)
        self.assertEqual((row['status_id'], row['attempts']), ("sent", 2))

    def test_not_reachable(self):
        def post(*args, **kwargs):
            raise requests.exceptions.ConnectionError("no route")
        id=self._add("offline")
        self._run(post)
        row=self._row(id)
        self.assertEqual(row['status_id'], "failed")
        self.assertIn("nicht erreichbar", row['last_error'])

    def test_other_channel_untouched(self):
        id=self._add("other", channel=OTHER_CHANNEL)
        posted=self._run(lambda *a, **kw: FakeResponse(201))
        self.assertNotIn(PREFIX+"other", [c.kwargs['json']['message'] for c in posted.call_args_list])
        row=self._row(id)
        self.assertEqual((row['status_id'], row['attempts']), ("new", 0))

    def test_without_settings(self):
        id=self._add("no settings")
        posted=self._run(lambda *a, **kw: FakeResponse(201), settings={})
        posted.assert_not_called()
        self.assertEqual(self._row(id)['status_id'], "new")

    def test_long_error_cut(self):
        id=self._add("long error")
        self._run(lambda *a, **kw: FakeResponse(500, "x"*1000))
        self.assertEqual(len(self._row(id)['last_error']), api_notification_nc_talk.MAX_ERROR_LEN)

    def test_record_meta(self):
        # origin of a message (e.g. Agent Config of IoTSensorNet) as api_record_meta; core type 2000 here
        id=self._add("meta")
        table_id=exec_raw_sql(self.context, "SELECT id FROM api_table WHERE alias='api_notification'", [], 1, False)['id']
        exec_raw_sql(self.context, """INSERT INTO api_record_meta (table_id,foreign_sys_row_id,user_id,meta_type_id,value_int)
            VALUES (%s,%s,NULL,2000,%s)""", [table_id, self._row(id)['sys_row_id'], 42], 0, False)
        self.context.commit()
        try:
            items=Plugin.execute_action(self.context, "api_record_meta_list", {"table_alias": "api_notification", "id": id})['items']
            self.assertEqual([(i['type_id'], i['value_int']) for i in items], [(2000, 42)])
        finally:
            exec_raw_sql(self.context, "DELETE FROM api_record_meta WHERE foreign_sys_row_id=%s", [self._row(id)['sys_row_id']], 0, False)
            self.context.commit()

    def test_handler_registered(self):
        handler=exec_raw_sql(self.context, """SELECT run_async,is_single_instance,type FROM api_event_handler
            WHERE publisher='$timer_every_minute' AND plugin_module_name='api_notification_nc_talk'""", [], 1, False)
        self.assertIsNotNone(handler, "handler missing - run install/db/basedata.sql")
        self.assertEqual((handler['run_async'], handler['is_single_instance'], handler['type']), (-1, -1, "after"))

if __name__ == '__main__':
    unittest.main()
