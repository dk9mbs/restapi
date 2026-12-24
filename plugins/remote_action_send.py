#
# Remote action: calls an action of another restapi instance over the relay
# broker and waits for the answer (docs/mqtt-relay.md, 9).
#
# Not registered under its own name, but once per remote action:
#   api_event_handler: plugin_module_name=remote_action_send, publisher=<remote action>,
#                      event=execute, type=before, run_async=0
#   config: {"target": "home", "action": "iot_device_switch", "wait": 25,
#            "permission": {"table": "iot_device", "mode": "update"}}
#
# Output: {"id", "status": done|accepted|error|offline|pending, "output", "error_text"}
# and with accepted additionally "process_id" (9.3).
#
import json
import re
import threading
import time
import uuid

BROKER="relay"
NAME=re.compile(r'^[a-z0-9_]{1,50}$')
MAX_WAIT=25
PRESENCE_WAIT=1
STATUS=("done", "accepted", "error")

def config():
    return {"raise_exception": True}


def _settings(api, plugin_context):
    cfg=plugin_context.get('config') or {}
    target=cfg.get('target')
    action=cfg.get('action')
    if not isinstance(target, str) or not isinstance(action, str) or not NAME.match(target) or not NAME.match(action):
        raise api.errors.BadRequest("Remote-Aktion nicht konfiguriert")

    try:
        wait=float(cfg.get('wait', MAX_WAIT))
    except (TypeError, ValueError):
        raise api.errors.BadRequest("Remote-Aktion nicht konfiguriert")
    wait=min(max(wait, 1), MAX_WAIT)

    permission=cfg.get('permission')
    if permission!=None and (not isinstance(permission, dict)
            or not isinstance(permission.get('table'), str) or not isinstance(permission.get('mode'), str)):
        raise api.errors.BadRequest("Remote-Aktion nicht konfiguriert")

    return target, action, wait, permission


def _check_permission(api, permission):
    if permission==None:
        allowed=api.permission.is_admin()
    else:
        allowed=api.permission.validate(permission['mode'], permission['table'])

    if not allowed:
        raise api.errors.NotAllowed("Keine Berechtigung für diese Remote-Aktion")


def _result(id, status, output=None, error_text=None):
    return {"id": id, "status": status, "output": output, "error_text": error_text}


def _answer(id, response):
    status=response.get('status')
    if status not in STATUS:
        return _result(id, "error", error_text="Ungültige Antwort der Zielinstanz")

    result=_result(id, status, response.get('output'), response.get('error_text') if status=="error" else None)
    if status=="accepted":
        result['process_id']=_process_id(result['output'])
    return result


def _process_id(output):
    runs=output.get('$async') if isinstance(output, dict) else None
    if isinstance(runs, list) and runs!=[] and isinstance(runs[0], dict):
        return runs[0].get('process_id')
    return None


def execute(context, plugin_context, params, api):
    target, action, wait, permission=_settings(api, plugin_context)
    _check_permission(api, permission)

    input=params.get('input')
    if not isinstance(input, dict):
        raise api.errors.BadRequest("Eingabe muss ein JSON-Objekt sein")

    id=uuid.uuid4().hex
    source=api.instance_id
    if not NAME.match(source):
        raise api.errors.BadRequest("Instanz-ID nicht für Remote-Aktionen geeignet")

    status_topic=f"restapi/relay/{target}/status"
    response_topic=f"restapi/relay/{source}/response/{id}"
    request={"v": 1, "id": id, "source": source, "action": action, "input": input,
        "expires": int(time.time()+wait)}

    # local to this call: no state on module level (plugins.md)
    presence=threading.Event()
    answered=threading.Event()
    state={"presence": None, "response": None}

    def on_message(client, userdata, msg):
        try:
            if msg.topic==status_topic:
                state['presence']=msg.payload.decode('utf-8').strip()
                presence.set()
            elif msg.topic==response_topic:
                data=json.loads(msg.payload.decode('utf-8'))
                if isinstance(data, dict) and data.get('id')==id:
                    state['response']=data
                    answered.set()
        except Exception as err:
            api.log.warning(f"remote action {id}: invalid message on {msg.topic}: {err}")

    mqtt_client=api.mqtt.client(broker=BROKER)
    qos=mqtt_client.qos
    with mqtt_client as client:
        client.on_message=on_message
        client.subscribe(status_topic, qos=qos)
        client.subscribe(response_topic, qos=qos)
        client.loop_start()
        try:
            presence.wait(PRESENCE_WAIT)
            if state['presence']=="offline":
                params['output']=_result(id, "offline")
                return

            client.publish(f"restapi/relay/{target}/request", json.dumps(request), qos=qos)
            if answered.wait(wait):
                params['output']=_answer(id, state['response'])
            else:
                api.log.warning(f"remote action {id} ({target}/{action}): no answer within {wait} s")
                params['output']=_result(id, "pending")
        finally:
            # first disconnect: loop_stop alone waits up to 1 s (api.mqtt.publish)
            client.disconnect()
            client.loop_stop()
