import requests

def _validate(params):
    if 'data' not in params:
        return False
    if 'subject' not in params['data']:
        return False
    if 'msg_text' not in params['data']:
        return False
    if 'type_id' not in params['data']:
        return False

    return True

def config():
      return {"raise_exception": False}

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params {params}")
        return 

    subject=params['data']['subject']['value']
    msg_text=params['data']['msg_text']['value']
    type_id=int(params['data']['type_id']['value'])

    #only in case of alerts!
    if type_id!=4:
        return

    url=api.setting.get_value("ntfy.url","https://ntfy.sh")
    topic=api.setting.get_value("ntfy.topic","mytopic")
    username=api.setting.get_value("ntfy.username","username")
    password=api.setting.get_value("ntfy.password","password")

    #requests.post("https://ntfy.sh/restapi-test", data=f"{subject}".encode(encoding='utf-8'))
    requests.post(f"{url}/{topic}",
    data=f"{msg_text}",
    headers={
        "Title": f"{subject}",
        "Priority": "urgent",
        "Tags": "warning"
    },
    timeout=10)
