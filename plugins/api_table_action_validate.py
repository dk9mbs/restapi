#
# before plugin on api_table_action (insert, update), docs/table-actions.md:
# checks name, action, input and permission, sets label to name if it is empty.
#
import json
import re

import api_lib_action

CHECKED=('name', 'action', 'input', 'permission')
NAME=re.compile(r'^[a-z0-9_]+$')

def config():
    return {"raise_exception": True}


def _value(data, name):
    if name in data and isinstance(data[name], dict):
        return data[name].get('value')
    return None


def _set(data, name, value):
    data[name]={"value": value, "old_value": None}


def _empty(value):
    return value==None or (isinstance(value, str) and value.strip()=="")


def _read(api, id):
    rs=api.db.by_alias('api_table_action', id=id, run_as_system=True)
    try:
        result=rs.get_result()
    finally:
        rs.close()
    return result[0] if result else None


#
# Checks one entry (values after the change). Raises BadRequest.
#
def _validate(api, entry):
    name=entry.get('name')
    if not isinstance(name, str) or not NAME.match(name):
        raise api.errors.BadRequest(f"Ungültiger Name (nur a-z, 0-9 und _): {name}")

    action=entry.get('action')
    if _empty(action) or not api_lib_action.action_registered(api, str(action).strip()):
        raise api.errors.BadRequest(f"Aktion nicht registriert: {action}")

    input=entry.get('input')
    if not _empty(input):
        try:
            parsed=json.loads(input) if isinstance(input, str) else input
        except ValueError:
            raise api.errors.BadRequest("input ist kein gültiges JSON")
        if not isinstance(parsed, dict):
            raise api.errors.BadRequest("input muss ein JSON-Objekt sein")
        reserved=[key for key in api_lib_action.RESERVED_INPUT if key in parsed]
        if reserved:
            raise api.errors.BadRequest(f"input darf {', '.join(reserved)} nicht enthalten (setzt der Server)")

    permission=entry.get('permission')
    if permission not in api_lib_action.PERMISSIONS:
        raise api.errors.BadRequest(f"permission muss {' oder '.join(api_lib_action.PERMISSIONS)} sein: {permission}")


def execute(context, plugin_context, params, api):
    data=params['data']
    trigger=plugin_context['trigger']

    if trigger=="insert":
        entry={name: _value(data, name) for name in CHECKED}
        if _empty(entry['permission']):
            entry['permission']='read'
            _set(data, 'permission', 'read')
        _validate(api, entry)
        if _empty(_value(data, 'label')):
            _set(data, 'label', entry['name'])
        return

    if trigger!="update" or not any(name in data for name in CHECKED):
        return

    ids=params.get('affected_record_ids')
    if ids==None:
        raise api.errors.BadRequest("Zu viele Tabellenaktionen in einer Änderung")

    for id in ids:
        row=_read(api, id)
        if row==None:
            continue
        entry={name: (_value(data, name) if name in data else row.get(name)) for name in CHECKED}
        _validate(api, entry)
