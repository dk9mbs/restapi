#
# MQTT message service: one MqttWorker per broker profile (api_mqtt_broker)
# that has at least one enabled entry in api_mqtt_message_bus.
# docs/mqtt-relay.md, 6
#
import time
import json
import signal
import traceback
import re
import xml.etree.ElementTree as ET

from core.appinfo import AppInfo
from core.plugin import Plugin
from core.log import create_logger
from config import CONFIG
from core.fetchxmlparser import FetchXmlParser
from services.database import DatabaseServices
from core.setting import Setting
from core.mqtt_broker import MqttBroker
from services.mqtt_client import create_client
from services.plugin_api import PluginApi


class Session:
    def __init__(self, name="default", init_timer=True, user=None):
        self._init_timer=init_timer
        self._name=name

        if user==None:
            user=AppInfo.system_credentials()

        self.username=user['username']
        self.session_id=AppInfo.login(user['username'],user['password'])
        if self.session_id==None:
            create_logger(__name__).info("username / password wrong or user is disaled")

        context=AppInfo.create_context(self.session_id)
        if init_timer==True:
            context.get_session_values()['timer_interval']=0
            context.get_session_values()['timer_unit']='m'

        AppInfo.save_context(context)


    def __del__(self):
        print(f"bye bye to restapi context: {self._name}")


#
# The topic of every entry that matches, with the prefix (alias) of that
# entry. Each entry builds its own topic from the original one, so two
# matching entries do not stack their prefixes (6.2).
# payload_regex (6.4) looks at the text of the payload, empty: every payload.
#
def match_topics(topics, msg_topic, payload=""):
    result=[]
    for t in topics:
        if t['regex']=="" or t['regex']==None:
            continue
        if not re.search(t['regex'], msg_topic):
            continue
        if t.get('payload_regex') and not re.search(t['payload_regex'], payload, re.DOTALL):
            continue
        result.append(f"{t['prefix'] or ''}{msg_topic}")
    return result


#
# Entries without an invalid regular expression. One wrong entry must not
# stop the others, it is reported once at the start and not on every message.
#
def valid_topics(topics, logger):
    result=[]
    for t in topics:
        try:
            re.compile(t['regex'] or "")
            re.compile(t.get('payload_regex') or "")
            result.append(t)
        except re.error as err:
            logger.error(f"api_mqtt_message_bus: entry {t['topic']} is ignored, invalid regex: {err}")
    return result


#
# Enabled entries of api_mqtt_message_bus, grouped by broker_id
#
def read_message_bus(context):
    root=ET.Element('restapi', {'type': 'select'})
    ET.SubElement(root, 'table', {'name': 'api_mqtt_message_bus', 'alias': 'b'})
    select=ET.SubElement(root, 'select')
    for field in ('topic', 'regex', 'alias', 'broker_id', 'payload_regex'):
        ET.SubElement(select, 'field', {'name': field, 'table_alias': 'b'})
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    ET.SubElement(flt, 'condition', {'field': 'is_enabled', 'value': '-1', 'operator': 'eq'})

    parser=FetchXmlParser(ET.tostring(root, encoding='unicode'), context)
    rs=DatabaseServices.exec(parser, context, run_as_system=True, fetch_mode=0)
    try:
        rows=rs.get_result()
    finally:
        rs.close()

    result={}
    for row in rows:
        broker_id=row['broker_id'] or 'default'
        result.setdefault(broker_id, []).append({"topic": row['topic'], "regex": row['regex'], "prefix": row['alias'] or "",
            "payload_regex": row['payload_regex'] or ""})
    return result


def status_topic(profile):
    if profile['status_topic']==None:
        return None
    return profile['status_topic'].replace("$instance", AppInfo.get_current_config("instance", "id", "_"))


class MqttWorker():
    def __init__(self, session_id, profile, topics):
        self._run=True
        self._session_id=session_id
        self._profile=profile
        self._status_topic=status_topic(profile)
        self._client=None
        self._logger=create_logger(f"{__name__}.{profile['id']}")
        self._topics=valid_topics(topics, self._logger)

    def kill(self):
        self._run=False
        if self._client==None:
            return

        if self._status_topic!=None:
            try:
                info=self._client.publish(self._status_topic, "offline", qos=self._profile['qos'], retain=True)
                info.wait_for_publish(timeout=5)
            except Exception as err:
                self._logger.warning(f"offline status not sent: {err}")

        self._client.disconnect()
        self._client.loop_stop()

    def _execute_plugin(self,context, publisher, params):
        plugin=Plugin(context, publisher, 'mqtt_message')
        plugin.execute('after', params)

    def start(self):
        profile=self._profile
        qos=profile['qos']

        def on_connect(client, userdata, flags, rc):
            self._logger.info(f"MQTT Connect ({profile['id']}) with result code:{str(rc)}")
            if rc!=0:
                return

            for t in self._topics:
                self._logger.info(f"Subscribing topic: {t['topic']} regex:{t['regex']}")
                client.subscribe(t['topic'], qos=qos)

            if self._status_topic!=None:
                client.publish(self._status_topic, "online", qos=qos, retain=True)

            self._logger.info("connected!")

        def on_message(client, userdata, msg):
            try:
                # before the context: an unwanted message costs no database access
                payload=msg.payload.decode('utf-8')
                topics=match_topics(self._topics, msg.topic, payload)
                if topics==[]:
                    return

                context=AppInfo.create_context(self._session_id)
                try:
                    params={"data": json.loads(payload), "topic": msg.topic}

                    for topic in topics:
                        if int(Setting.get_value(context, "core.debug.level", 0))==0:
                            self._logger.info(f"Match: {topic}")
                            self._logger.info(f"{params}")

                        self._execute_plugin(context, topic.split("/")[0],params )
                        self._execute_plugin(context, topic, params )
                finally:
                    AppInfo.save_context(context)
            except Exception as e:
                self._logger.error(f"{msg.topic}: {e}")
                traceback.print_exc()

        client=create_client(profile, client_id=profile['client_id'], clean_session=profile['clean_session'])
        client.on_connect = on_connect
        client.on_message = on_message

        if self._status_topic!=None:
            # last will: sent by the broker if the connection breaks off (6.1)
            client.will_set(self._status_topic, "offline", qos=qos, retain=True)

        # connect in the network thread: an unreachable broker does not stop
        # the other workers, paho reconnects by itself
        client.connect_async(profile['host'], profile['port'], profile['keepalive'])
        self._client=client
        client.loop_start()


def _user_of(profile):
    if profile['run_as_user_id'] in (None, ''):
        return None

    user=AppInfo.user_credentials_by_id(profile['run_as_user_id'])
    if user==None:
        raise Exception(f"run_as_user_id {profile['run_as_user_id']} of broker {profile['id']} not found")
    return user


def main():
    AppInfo.init(__name__, CONFIG['default'])
    Plugin.register_api(PluginApi)

    session={}
    session['mqtt']=Session(name="mqtt", init_timer=False)
    create_logger(__name__).info(f"msgservice logged in as system with sessionid: {session['mqtt'].session_id}")

    context=AppInfo.create_context(session['mqtt'].session_id)
    try:
        brokers=MqttBroker.read_enabled(context)
        message_bus=read_message_bus(context)
    finally:
        AppInfo.save_context(context)

    workers=[]
    for profile in brokers:
        topics=message_bus.get(profile['id'], [])
        if topics==[]:
            create_logger(__name__).info(f"broker {profile['id']}: no topics, no worker")
            continue

        user=_user_of(profile)
        if user==None:
            session_id=session['mqtt'].session_id
        else:
            session[profile['id']]=Session(name=f"mqtt.{profile['id']}", init_timer=False, user=user)
            session_id=session[profile['id']].session_id
            create_logger(__name__).info(f"broker {profile['id']}: plugins run as {user['username']}")

        worker=MqttWorker(session_id, profile, topics)
        worker.start()
        workers.append(worker)

    for broker_id in message_bus:
        if broker_id not in [p['id'] for p in brokers]:
            create_logger(__name__).warning(f"topics of unknown or disabled broker {broker_id} are ignored")

    # systemd stops the service with SIGTERM: shut down cleanly (offline status)
    def on_term(signum, frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, on_term)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt as err:
        create_logger(__name__).info("Waiting for shutdown threads...")

    for worker in workers:
        worker.kill()


if __name__=="__main__":
    main()
