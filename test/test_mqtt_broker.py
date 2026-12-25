import unittest

from config import CONFIG
from core.appinfo import AppInfo
from core.exceptions import MqttBrokerNotFound
from core.mqtt_broker import MqttBroker
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.mqtt_client import MqttClient, create_client
from services.plugin_api import PluginApi

#
# Broker profiles in api_mqtt_broker (docs/mqtt-relay.md, 5 and 7).
# All changes run in the transaction of the test context and are rolled back.
#
class TestMqttBroker(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._sql("DELETE FROM api_mqtt_broker WHERE id LIKE 'tmb%%'")
        self._sql("""INSERT INTO api_mqtt_broker (id,name,host,port,use_tls,ca_file,username,password,client_id,
            clean_session,keepalive,qos,status_topic,is_enabled)
            VALUES ('tmbrelay','Relay','relay.example',8883,-1,'',  'home','pw','restapi-home-relay',0,45,1,
            'restapi/relay/$instance/status',-1)""")
        self._sql("INSERT INTO api_mqtt_broker (id,name,host,is_enabled) VALUES ('tmboff','Aus','off.example',0)")

    def tearDown(self):
        self.context.get_connection().rollback()
        AppInfo.save_context(self.context, close_context=True)

    def _sql(self, sql, params=[]):
        exec_raw_sql(self.context, sql, params)

    def test_profile(self):
        profile=MqttBroker.read(self.context, "tmbrelay")
        self.assertEqual(profile['host'], "relay.example")
        self.assertEqual(profile['port'], 8883)
        self.assertTrue(profile['use_tls'])
        self.assertIsNone(profile['ca_file'])
        self.assertEqual(profile['username'], "home")
        self.assertEqual(profile['client_id'], "restapi-home-relay")
        self.assertFalse(profile['clean_session'])
        self.assertEqual(profile['keepalive'], 45)
        self.assertEqual(profile['qos'], 1)
        self.assertEqual(profile['status_topic'], "restapi/relay/$instance/status")

    def test_unknown_and_disabled(self):
        for broker in ("tmbunknown", "tmboff"):
            with self.assertRaises(MqttBrokerNotFound):
                MqttBroker.read(self.context, broker)
            # before any connection is made
            with self.assertRaises(MqttBrokerNotFound):
                MqttClient(self.context, broker=broker)

    def test_default_from_table(self):
        self._sql("UPDATE api_mqtt_broker SET host='table.example', port=1999, qos=0 WHERE id='default'")
        profile=MqttBroker.read(self.context)
        self.assertEqual((profile['host'], profile['port']), ("table.example", 1999))

    def test_default_falls_back_to_settings(self):
        self._sql("INSERT INTO api_setting (setting,value,description) VALUES ('mqtt.host','settings.example','') ON DUPLICATE KEY UPDATE value='settings.example'")
        self._sql("INSERT INTO api_setting (setting,value,description) VALUES ('mqtt.port','','') ON DUPLICATE KEY UPDATE value=''")

        # empty host in the table
        self._sql("UPDATE api_mqtt_broker SET host='' WHERE id='default'")
        profile=MqttBroker.read(self.context)
        self.assertEqual((profile['host'], profile['port']), ("settings.example", 1883))

        # no row (instance without update), message bus entries point to default
        self._sql("SET FOREIGN_KEY_CHECKS=0")
        try:
            self._sql("DELETE FROM api_mqtt_broker WHERE id='default'")
            self.assertEqual(MqttBroker.read(self.context)['host'], "settings.example")
            enabled=[p['id'] for p in MqttBroker.read_enabled(self.context)]
            self.assertEqual(enabled[0], "default")
        finally:
            self._sql("SET FOREIGN_KEY_CHECKS=1")

    def test_read_enabled(self):
        enabled=[p['id'] for p in MqttBroker.read_enabled(self.context)]
        self.assertIn("default", enabled)
        self.assertIn("tmbrelay", enabled)
        self.assertNotIn("tmboff", enabled)

    def test_create_client(self):
        profile=MqttBroker.read(self.context, "tmbrelay")
        profile['ca_file']=None
        client=create_client(profile, client_id=profile['client_id'], clean_session=profile['clean_session'])
        self.assertEqual(client._client_id, b"restapi-home-relay")
        self.assertIsNotNone(client._ssl_context)


class TestMsgserviceMessageBus(unittest.TestCase):
    def test_grouped_by_broker(self):
        import msgservice
        AppInfo.init(__name__, CONFIG['default'])
        context=AppInfo.create_context(AppInfo.login("root","password"))
        try:
            exec_raw_sql(context, "DELETE FROM api_mqtt_broker WHERE id='tmbrelay'")
            exec_raw_sql(context, "INSERT INTO api_mqtt_broker (id,name,host) VALUES ('tmbrelay','Relay','relay.example')")
            exec_raw_sql(context, """INSERT INTO api_mqtt_message_bus (topic,regex,alias,broker_id,payload_regex)
                VALUES ('restapi/relay/home/request','^restapi/relay/home/request$','remote_action/','tmbrelay',NULL),
                ('tmb/filter','^tmb/filter$','','tmbrelay',%s)""", ['"method":\\s*"Notify\\w*"'])
            bus=msgservice.read_message_bus(context)
            self.assertIn({"topic": "restapi/relay/home/request", "regex": "^restapi/relay/home/request$",
                "prefix": "remote_action/", "payload_regex": ""}, bus['tmbrelay'])
            self.assertIn({"topic": "tmb/filter", "regex": "^tmb/filter$", "prefix": "",
                "payload_regex": '"method":\\s*"Notify\\w*"'}, bus['tmbrelay'])
            self.assertNotIn("restapi/relay/home/request", [t['topic'] for t in bus.get('default', [])])
        finally:
            context.get_connection().rollback()
            AppInfo.save_context(context, close_context=True)


if __name__ == '__main__':
    unittest.main()
