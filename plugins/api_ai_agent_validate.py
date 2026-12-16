#
# before-Plugin auf api_ai_agent (insert, update), docs/ai-agent.md, 4.8:
# prüft Name, Auftrag, Kontextdateien und max_steps, setzt owner_id beim Anlegen
# auf den angemeldeten Benutzer. owner_id ändern darf nur ein Administrator.
#
import re

import api_lib_ai_agent

NAME_PATTERN=re.compile(r'^[a-z0-9_]{1,100}$')


def config():
    return {"raise_exception": True}


def _value(data, name):
    if name in data and isinstance(data[name], dict):
        return data[name].get('value')
    return None


def _set(data, name, value):
    data[name]={"value": value, "old_value": None}


def _check(api, data, insert):
    if insert or 'name' in data:
        name=_value(data, 'name')
        if not isinstance(name, str) or not NAME_PATTERN.match(name.strip()):
            raise api.errors.BadRequest("name: nur a-z, 0-9 und _ (z. B. sensor_watchdog)")
        _set(data, 'name', name.strip())

    if insert or 'prompt' in data:
        if api_lib_ai_agent.is_empty(_value(data, 'prompt')):
            raise api.errors.BadRequest("Der Auftrag (prompt) darf nicht leer sein")

    if 'context' in data:
        api_lib_ai_agent.parse_context(api, _value(data, 'context'))

    if 'max_steps' in data and not api_lib_ai_agent.is_empty(_value(data, 'max_steps')):
        _set(data, 'max_steps', api_lib_ai_agent.check_max_steps(api, _value(data, 'max_steps')))


def execute(context, plugin_context, params, api):
    data=params['data']
    trigger=plugin_context['trigger']

    if trigger=="insert":
        _check(api, data, True)
        if api_lib_ai_agent.is_empty(_value(data, 'owner_id')) or not api.permission.is_admin():
            _set(data, 'owner_id', context.get_user_id())
        return

    if trigger!="update":
        return

    if 'owner_id' in data and not api.permission.is_admin():
        raise api.errors.NotAllowed("owner_id darf nur ein Administrator ändern")
    _check(api, data, False)
