#
# MQTT broker profiles from api_mqtt_broker (docs/mqtt-relay.md, 5).
#
# The table holds passwords and has no group permissions, so the core reads it
# directly (like core/setting.py), independent of the caller's table rights.
#
# Transition (5.1): if the profile "default" is missing or has no host, the
# old settings mqtt.host/port/username/password are used.
#
from core.setting import Setting
from core.exceptions import MqttBrokerNotFound

DEFAULT="default"

_FIELDS=("id", "name", "host", "port", "use_tls", "ca_file", "username", "password",
    "client_id", "clean_session", "keepalive", "qos", "run_as_user_id", "status_topic", "is_enabled")


class MqttBroker(object):

    #
    # Returns the profile as dict. Raises MqttBrokerNotFound for an unknown or
    # disabled profile (except "default", see above).
    #
    @classmethod
    def read(cls, context, broker=DEFAULT):
        row=cls._select(context, "WHERE id=%s", [broker])
        row=row[0] if row else None

        if broker==DEFAULT and (row==None or (row['host'] or '')==''):
            return cls._from_settings(context, row)

        if row==None or int(row['is_enabled'])!=-1:
            raise MqttBrokerNotFound(broker)

        return cls._normalize(row)

    #
    # All enabled profiles (msgservice). "default" is always part of the
    # list (from the settings if the row is missing).
    #
    @classmethod
    def read_enabled(cls, context):
        result=[]
        has_default=False
        for row in cls._select(context, "WHERE is_enabled=-1 ORDER BY id", []):
            if row['id']==DEFAULT:
                has_default=True
                result.append(cls.read(context, DEFAULT))
            else:
                result.append(cls._normalize(row))

        if not has_default and cls._select(context, "WHERE id=%s", [DEFAULT])==[]:
            result.insert(0, cls._from_settings(context, None))

        return result

    @classmethod
    def _select(cls, context, where, params):
        sql=f"SELECT {','.join(_FIELDS)} FROM api_mqtt_broker {where}"
        cursor=context.get_connection().cursor()
        try:
            cursor.execute(sql, params)
            return list(cursor.fetchall())
        finally:
            cursor.close()

    @classmethod
    def _from_settings(cls, context, row):
        profile=cls._normalize(row) if row!=None else cls._normalize({"id": DEFAULT, "name": "Standard"})
        profile['host']=Setting.get_value(context, "mqtt.host", "")
        port=Setting.get_value(context, "mqtt.port", "")
        profile['port']=int(port) if str(port).strip()!="" else 1883
        profile['username']=Setting.get_value(context, "mqtt.username", "") or None
        profile['password']=Setting.get_value(context, "mqtt.password", "") or None
        return profile

    @classmethod
    def _normalize(cls, row):
        def value(name, default=None):
            v=row.get(name, None)
            return default if v==None else v

        return {
            "id": value("id"),
            "name": value("name", ""),
            "host": value("host", ""),
            "port": int(value("port", 1883)),
            "use_tls": int(value("use_tls", 0))==-1,
            "ca_file": value("ca_file") or None,
            "username": value("username") or None,
            "password": value("password") or None,
            "client_id": value("client_id") or None,
            "clean_session": int(value("clean_session", -1))!=0,
            "keepalive": int(value("keepalive", 60)),
            "qos": int(value("qos", 0)),
            "run_as_user_id": value("run_as_user_id"),
            "status_topic": value("status_topic") or None,
        }
