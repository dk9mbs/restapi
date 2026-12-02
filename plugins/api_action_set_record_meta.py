from shared.model import *

# vendor -> action that switches the device (api_event_handler: publisher=<action>, event=execute)
VENDOR_ACTIONS={
    'tuya': 'iot_action_gw',
    'shelly': 'iot_action_shelly_mqtt',
    'dk9mbs': 'iot_action_dk9mbs_mqtt',
}

def __validate(params):
    if 'input' not in params:
        return False
    if 'session_id' not in params['input']:
        return False
    if 'command' not in params['input']:
        return False
    if 'value' not in params['input']:
        return False
    if 'device' not in params['input']:
        return False

    return True

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    if not __validate(params):
        api.log.warning(f"Missings params")
        return

    routing=api.db.objects(iot_device_routing).select().where(iot_device_routing.internal_device_id==params['input']['device']). \
        to_entity()

    if routing==None:
        raise Exception(f"Routing not found for device: {params['input']['device']}")
    device=api.db.objects(iot_device).select().where(iot_device.id==routing.external_device_id.value).to_entity()

    action=VENDOR_ACTIONS.get(device.vendor_id.value)
    if action!=None:
        output=api.action.call(action, params['input'])
        params['output'].update(output or {})

