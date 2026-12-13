#
# Receives remote action requests from the relay broker, runs the action and
# publishes the answer (docs/mqtt-relay.md, 10).
#
#   api_mqtt_message_bus: topic=restapi/relay/<instance>/request,
#                         regex=^restapi/relay/<instance>/request$, alias=remote_action/, broker_id=relay
#   api_event_handler:    plugin_module_name=remote_action_receive, publisher=remote_action,
#                         event=mqtt_message, type=after, run_async=0
#   config: {"allowed_actions": ["iot_device_switch", "api_process_get_result"]}
#
# Runs as run_as_user_id of the broker relay (msgservice).
#
import json
import re
import time

BROKER="relay"
ID=re.compile(r'^[0-9a-f]{32}$')
NAME=re.compile(r'^[a-z0-9_]{1,50}$')
SLOW=20
GENERIC_ERROR="Aktion fehlgeschlagen, Details im Protokoll der Zielinstanz"
NOT_ALLOWED="Aktion nicht erlaubt"


def _answer(id, status, output=None, error_text=None):
    return {"v": 1, "id": id, "status": status, "output": output, "error_text": error_text}


def _run(api, action, input):
    try:
        output=api.action.call(action, input)
    except (api.errors.BadRequest, api.errors.NotAllowed, api.errors.NotFound) as err:
        return "error", None, str(err)
    except Exception as err:
        api.log.exception(f"remote action {action} failed: {err}")
        return "error", None, GENERIC_ERROR

    if isinstance(output, dict) and "$async" in output:
        return "accepted", output, None
    return "done", output, None


def execute(context, plugin_context, params, api):
    data=params.get('data')
    if not isinstance(data, dict):
        api.log.warning("remote action: request is not a JSON object, dropped")
        return

    id=data.get('id')
    source=data.get('source')
    if not isinstance(id, str) or not ID.match(id) or not isinstance(source, str) or not NAME.match(source):
        api.log.warning("remote action: invalid id or source, dropped")
        return

    reply_topic=f"restapi/relay/{source}/response/{id}"
    action=data.get('action')

    expires=data.get('expires')
    if not isinstance(expires, (int, float)) or expires<time.time():
        api.log.warning(f"remote action {id} ({source}/{action}): expired, not executed")
        return

    allowed=(plugin_context.get('config') or {}).get('allowed_actions', [])
    input=data.get('input', {})
    if not isinstance(action, str) or not NAME.match(action) or action not in allowed:
        answer=_answer(id, "error", error_text=NOT_ALLOWED)
    elif not isinstance(input, dict):
        answer=_answer(id, "error", error_text="Eingabe muss ein JSON-Objekt sein")
    else:
        started=time.time()
        status, output, error_text=_run(api, action, input)
        runtime=time.time()-started
        if runtime>SLOW:
            api.log.warning(f"remote action {id} ({source}/{action}) took {runtime:.1f} s")
        answer=_answer(id, status, output, error_text)

    api.mqtt.publish(reply_topic, json.dumps(answer, default=str), broker=BROKER)
