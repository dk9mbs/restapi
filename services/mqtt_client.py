#
# paho clients for the broker profiles in api_mqtt_broker (docs/mqtt-relay.md, 7).
#
# create_client() is shared by msgservice and MqttClient. Only named
# parameters for mqtt.Client(): runs the same with paho 1.x and 2.x (7a).
#
import paho.mqtt.client as mqtt

from core.mqtt_broker import MqttBroker, DEFAULT


#
# Unconnected paho client for the profile. client_id=None: random id.
#
def create_client(profile, client_id=None, clean_session=True):
    client=mqtt.Client(client_id=client_id or "", clean_session=clean_session)

    if profile['username']!=None:
        client.username_pw_set(username=profile['username'], password=profile['password'])

    if profile['use_tls']:
        # certificate and host name are checked (CERT_REQUIRED is the default)
        client.tls_set(ca_certs=profile['ca_file'])

    return client


#
# Context manager for plugins: connected client of the profile, always with a
# random client id and a clean session. The fixed client id of the table
# belongs to msgservice, a second connection with it would take its session over.
#
class MqttClient(object):
    def __init__(self, context, broker=DEFAULT):
        self._context=context
        self._profile=MqttBroker.read(context, broker)
        self._client=None
        self._create_client()

    # QoS default of the profile (api.mqtt.publish with qos=None, remote actions)
    @property
    def qos(self):
        return self._profile['qos']

    def __enter__(self):
        return self._client

    def __exit__(self, *args):
        self._client.disconnect()

    def _create_client(self):
        self._client=create_client(self._profile)
        self._client.connect(self._profile['host'], self._profile['port'], self._profile['keepalive'])
