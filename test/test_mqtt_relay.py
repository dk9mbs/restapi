import json
import logging
import time
import unittest
import unittest.mock

from core import exceptions
import remote_action_send
import remote_action_receive

#
# Remote actions over the relay broker (docs/mqtt-relay.md, 17), without a
# MQTT broker and without a database: an in-memory broker connects the send
# plugin (instance prod) with the receive plugin (instance home).
#

class FakeBroker:
    def __init__(self):
        self.retained={}
        self.clients=[]
        self.listeners={}
        self.published=[]

    def publish(self, topic, payload, retain=False):
        self.published.append(topic)
        if retain:
            self.retained[topic]=payload
        for client in list(self.clients):
            client.deliver(topic, payload)
        if topic in self.listeners:
            self.listeners[topic](payload)


class FakeMessage:
    def __init__(self, topic, payload):
        self.topic=topic
        self.payload=payload.encode('utf-8')


class FakePublishInfo:
    def wait_for_publish(self, timeout=None):
        pass


class FakePaho:
    def __init__(self, broker):
        self._broker=broker
        self._subscriptions=[]
        self.on_message=None
        self.loop_running=False

    def subscribe(self, topic, qos=0):
        self._subscriptions.append(topic)
        if topic in self._broker.retained:
            self.deliver(topic, self._broker.retained[topic])

    def deliver(self, topic, payload):
        if topic in self._subscriptions and self.on_message!=None:
            self.on_message(self, None, FakeMessage(topic, payload))

    def publish(self, topic, payload, qos=0, retain=False):
        self._broker.publish(topic, payload, retain=retain)
        return FakePublishInfo()

    def loop_start(self):
        self.loop_running=True

    def disconnect(self):
        pass

    def loop_stop(self):
        self.loop_running=False


class FakeMqttClient:
    def __init__(self, broker):
        self.qos=1
        self._paho=FakePaho(broker)
        self._broker=broker

    def __enter__(self):
        self._broker.clients.append(self._paho)
        return self._paho

    def __exit__(self, *args):
        self._broker.clients.remove(self._paho)


class FakeMqtt:
    def __init__(self, broker):
        self._broker=broker
        self.brokers=[]

    def client(self, broker="default"):
        self.brokers.append(broker)
        return FakeMqttClient(self._broker)

    def publish(self, topic, payload, retain=False, broker="default", qos=None):
        self.brokers.append(broker)
        self._broker.publish(topic, payload, retain=retain)


class FakePermission:
    def __init__(self, admin=True, allowed=()):
        self._admin=admin
        self._allowed=allowed
        self.validated=[]

    def is_admin(self, username=None):
        return self._admin

    def validate(self, mode, table, username=None):
        self.validated.append((mode, table))
        return (mode, table) in self._allowed


class FakeAction:
    def __init__(self, actions):
        self._actions=actions
        self.calls=[]

    def call(self, name, input, required=True):
        self.calls.append((name, input))
        return self._actions[name](input)


class FakeErrors:
    NotAllowed=exceptions.RestApiNotAllowed
    BadRequest=exceptions.RestApiBadRequest
    NotFound=exceptions.RestApiNotFound


class FakeApi:
    def __init__(self, broker, instance_id, permission=None, actions=None):
        self.instance_id=instance_id
        self.mqtt=FakeMqtt(broker)
        self.permission=permission or FakePermission()
        self.action=FakeAction(actions or {})
        self.errors=FakeErrors
        self.log=logging.getLogger(f"test_mqtt_relay.{instance_id}")


class TestRemoteAction(unittest.TestCase):
    def setUp(self):
        self.broker=FakeBroker()
        self.home=None

    def _home(self, actions, allowed, online=True):
        self.home=FakeApi(self.broker, "home", actions=actions)
        plugin_context={"config": {"allowed_actions": allowed}}

        def on_request(payload):
            remote_action_receive.execute(None, plugin_context, {"data": json.loads(payload)}, self.home)

        self.broker.listeners["restapi/relay/home/request"]=on_request
        if online!=None:
            self.broker.retained["restapi/relay/home/status"]="online" if online else "offline"

    def _send(self, input, config=None, permission=None):
        prod=FakeApi(self.broker, "prod", permission=permission)
        cfg={"target": "home", "action": "iot_device_switch"} if config==None else config
        params={"input": input, "output": {}}
        remote_action_send.execute(None, {"config": cfg}, params, prod)
        return params['output'], prod

    def test_done(self):
        self._home({"iot_device_switch": lambda i: {"state": i['command']}}, ["iot_device_switch"])
        output, prod=self._send({"device": "d1", "command": "on"})
        self.assertEqual(output['status'], "done")
        self.assertEqual(output['output'], {"state": "on"})
        self.assertIsNone(output['error_text'])
        self.assertEqual(len(output['id']), 32)
        self.assertEqual(self.home.action.calls, [("iot_device_switch", {"device": "d1", "command": "on"})])
        self.assertEqual(prod.mqtt.brokers, ["relay"])
        self.assertEqual(self.home.mqtt.brokers, ["relay"])
        self.assertIn(f"restapi/relay/prod/response/{output['id']}", self.broker.published)

    def test_accepted(self):
        runs=[{"process_id": "p-4711", "handler": "x", "mode": "queue"}]
        self._home({"iot_device_switch": lambda i: {"$async": runs}}, ["iot_device_switch"])
        output, prod=self._send({"device": "d1", "command": "on"})
        self.assertEqual(output['status'], "accepted")
        self.assertEqual(output['process_id'], "p-4711")
        self.assertEqual(output['output'], {"$async": runs})

    def test_get_result_as_remote_action(self):
        result={"process_id": "p-4711", "status": "done", "output": {"x": 1}, "error_text": None}
        self._home({"api_process_get_result": lambda i: dict(result)}, ["api_process_get_result"])
        output, prod=self._send({"process_id": "p-4711"}, config={"target": "home", "action": "api_process_get_result"})
        self.assertEqual(output['status'], "done")
        self.assertEqual(output['output'], result)

    def test_offline(self):
        self._home({"iot_device_switch": lambda i: {}}, ["iot_device_switch"], online=False)
        output, prod=self._send({"device": "d1", "command": "on"})
        self.assertEqual(output['status'], "offline")
        self.assertNotIn("restapi/relay/home/request", self.broker.published)
        self.assertEqual(self.home.action.calls, [])

    def test_pending(self):
        # nobody listens on the request topic, no presence message
        started=time.time()
        output, prod=self._send({"device": "d1"}, config={"target": "home", "action": "iot_device_switch", "wait": 1})
        self.assertEqual(output['status'], "pending")
        self.assertLess(time.time()-started, 5)

    def test_not_on_whitelist(self):
        self._home({"iot_device_switch": lambda i: {}}, ["other_action"])
        output, prod=self._send({"device": "d1", "command": "on"})
        self.assertEqual(output['status'], "error")
        self.assertEqual(output['error_text'], "Aktion nicht erlaubt")
        self.assertEqual(self.home.action.calls, [])

    def test_public_error(self):
        def fail(input):
            raise exceptions.RestApiNotFound("Gerät d1 nicht gefunden")
        self._home({"iot_device_switch": fail}, ["iot_device_switch"])
        output, prod=self._send({"device": "d1", "command": "on"})
        self.assertEqual(output['status'], "error")
        self.assertEqual(output['error_text'], "Gerät d1 nicht gefunden")

    def test_other_error(self):
        def fail(input):
            raise Exception("secret detail")
        self._home({"iot_device_switch": fail}, ["iot_device_switch"])
        with self.assertLogs("test_mqtt_relay.home", level="ERROR"):
            output, prod=self._send({"device": "d1", "command": "on"})
        self.assertEqual(output['status'], "error")
        self.assertEqual(output['error_text'], remote_action_receive.GENERIC_ERROR)

    def test_not_configured(self):
        for cfg in ({}, {"target": "home"}, {"action": "x"}, {"target": "Home!", "action": "x"},
                {"target": "home", "action": "x", "permission": "iot_device"}):
            with self.assertRaises(exceptions.RestApiBadRequest):
                self._send({}, config=cfg)

    def test_input_must_be_object(self):
        with self.assertRaises(exceptions.RestApiBadRequest):
            self._send([1, 2])

    def test_permission(self):
        self._home({"iot_device_switch": lambda i: {}}, ["iot_device_switch"])
        # without permission in the config: admins only
        with self.assertRaises(exceptions.RestApiNotAllowed):
            self._send({}, permission=FakePermission(admin=False))

        cfg={"target": "home", "action": "iot_device_switch", "permission": {"table": "iot_device", "mode": "update"}}
        with self.assertRaises(exceptions.RestApiNotAllowed):
            self._send({}, config=cfg, permission=FakePermission(admin=False))

        permission=FakePermission(admin=False, allowed=[("update", "iot_device")])
        output, prod=self._send({}, config=cfg, permission=permission)
        self.assertEqual(output['status'], "done")
        self.assertEqual(permission.validated, [("update", "iot_device")])


class TestRemoteActionReceive(unittest.TestCase):
    def setUp(self):
        self.broker=FakeBroker()
        self.api=FakeApi(self.broker, "home", actions={"a": lambda i: {"ok": True}})
        self.plugin_context={"config": {"allowed_actions": ["a"]}}

    def _request(self, **kwargs):
        data={"v": 1, "id": "0"*32, "source": "prod", "action": "a", "input": {}, "expires": int(time.time())+20}
        data.update(kwargs)
        return data

    def _receive(self, data):
        with self.assertLogs("test_mqtt_relay.home", level="WARNING"):
            remote_action_receive.execute(None, self.plugin_context, {"data": data}, self.api)

    def test_expired(self):
        self._receive(self._request(expires=int(time.time())-1))
        self.assertEqual(self.api.action.calls, [])
        self.assertEqual(self.broker.published, [])

    def test_invalid_requests_are_dropped(self):
        for data in ("text", self._request(id="xyz"), self._request(source="../x"), self._request(source=None),
                self._request(expires="soon")):
            self._receive(data)
        self.assertEqual(self.api.action.calls, [])
        self.assertEqual(self.broker.published, [])

    def test_reply_topic_from_source_and_id(self):
        self.broker.clients.append(FakePaho(self.broker))
        remote_action_receive.execute(None, self.plugin_context, {"data": self._request(id="a"*32)}, self.api)
        self.assertEqual(self.broker.published, ["restapi/relay/prod/response/"+"a"*32])


class TestMsgserviceTopics(unittest.TestCase):
    def test_no_double_prefix(self):
        import msgservice
        topics=[{"topic": "a/+", "regex": "^a/.*$", "prefix": "x/"},
            {"topic": "a/b", "regex": "^a/b$", "prefix": "y/"},
            {"topic": "c", "regex": "^c$", "prefix": ""}]
        self.assertEqual(msgservice.match_topics(topics, "a/b"), ["x/a/b", "y/a/b"])
        self.assertEqual(msgservice.match_topics(topics, "c"), ["c"])
        self.assertEqual(msgservice.match_topics(topics, "d"), [])

    # one topic, two entries: the payload decides (docs/mqtt-relay.md, 6.4)
    def test_payload_regex(self):
        import msgservice
        fast=r'"method":\s*"Notify\w*".*"(output|events)":'
        topics=[{"topic": "+/events/rpc", "regex": "/events/rpc$", "prefix": "fast/", "payload_regex": fast},
            {"topic": "+/events/rpc", "regex": "/events/rpc$", "prefix": "slow/", "payload_regex": f"^(?!.*{fast})"},
            {"topic": "+/events/rpc", "regex": "/events/rpc$", "prefix": "all/", "payload_regex": ""}]
        head='{"src":"shellypro4pm-1","dst":"shellypro4pm-1/events",'
        messages={
            head+'"method":"NotifyStatus","params":{"ts":1.2,"switch:3":{"output":true,"source":"MQTT"}}}': "fast",
            head+'"method":"NotifyEvent","params":{"ts":1.2,"events":[{"component":"input:0","event":"single_push"}]}}': "fast",
            head+'"method": "NotifyFullStatus",\n"params":{"switch:0":{"id":0,\n"output":false}}}': "fast",
            head+'"method":"NotifyStatus","params":{"ts":1.2,"switch:0":{"aenergy":{"total":5.1}}}}': "slow",
            '{"id":"Shelly.GetStatus","src":"s","dst":"s/events","result":{"switch:0":{"output":false}}}': "slow",
        }
        for payload, lane in messages.items():
            self.assertEqual(msgservice.match_topics(topics, "s/events/rpc", payload),
                [f"{lane}/s/events/rpc", "all/s/events/rpc"], payload)

    def test_invalid_regex_only_drops_the_entry(self):
        import msgservice
        good={"topic": "a", "regex": "^a$", "prefix": "", "payload_regex": ""}
        with self.assertLogs("msgservice_test", "ERROR") as log:
            result=msgservice.valid_topics([good, {**good, "topic": "b", "payload_regex": "(x"},
                {**good, "topic": "c", "regex": "*"}], logging.getLogger("msgservice_test"))
        self.assertEqual(result, [good])
        self.assertEqual(len(log.output), 2)

    # an unwanted message must not open a context (database)
    def test_no_context_for_unwanted_message(self):
        import msgservice
        profile={"id": "t", "qos": 0, "client_id": None, "clean_session": True, "status_topic": None,
            "host": "h", "port": 1, "keepalive": 60}
        worker=msgservice.MqttWorker("sid", profile, [{"topic": "a", "regex": "^a$", "prefix": "", "payload_regex": '"x":'}])
        client=unittest.mock.MagicMock()
        with unittest.mock.patch.object(msgservice, "create_client", return_value=client), \
                unittest.mock.patch.object(msgservice, "AppInfo") as app_info, \
                unittest.mock.patch.object(msgservice.Setting, "get_value", return_value=1), \
                unittest.mock.patch.object(worker, "_execute_plugin") as execute:
            worker.start()
            client.on_message(client, None, FakeMessage("a", '{"y":1}'))
            app_info.create_context.assert_not_called()
            client.on_message(client, None, FakeMessage("a", '{"x":1}'))
            app_info.create_context.assert_called_once()
            execute.assert_called_with(unittest.mock.ANY, "a", {"data": {"x": 1}, "topic": "a"})


if __name__ == '__main__':
    unittest.main()
