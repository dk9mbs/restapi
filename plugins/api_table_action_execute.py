#
# Runs a table action for one record (docs/table-actions.md).
# Aufruf über /v1.0/action/api_table_action_execute
#
# params['input']={"table_alias": "<alias>", "id": <record id>, "name": "<action key>", "input": {...},
#     "client_data": {...}}
# params['output']=output of the action (with $async for async handlers)
#
# Checks: table and record visible for the caller (else NotFound), the action exists,
# is enabled and has an enabled handler (else NotFound), permission=update needs the
# update right on the table (else NotAllowed). Input of the action: static input of the
# row, then input of the caller, then table_alias and id (always set here). client_data (data
# of the client, e.g. the fields of the form, saved or not) is passed on as client_data only
# if the row has accept_client_data=-1, otherwise it is dropped. The action runs with the
# rights of the caller.
#
import json

import api_lib_action
import api_lib_data_tools as tools

def config():
    return {"raise_exception": True}

def _name(api, input):
    name=input.get('name')
    if not isinstance(name, str) or name.strip()=="":
        raise api.errors.BadRequest("name missing")
    return name.strip()

def _id(api, input):
    value=input.get('id')
    if value==None or isinstance(value, (bool, dict, list)) or str(value).strip()=="":
        raise api.errors.BadRequest("id missing")
    return str(value)

def _static_input(row):
    value=row.get('input')
    if value==None or (isinstance(value, str) and value.strip()==""):
        return {}
    parsed=json.loads(value) if isinstance(value, str) else value
    if not isinstance(parsed, dict):
        raise ValueError(f"input of table action {row.get('id')} is not a json object")
    return parsed

def _record(api, table, meta, id):
    id_field=meta['id_field_name']
    xml=tools.select_xml(table, [id_field], tools.id_condition(id_field, id), limit=1)
    record=api.db.fetchxml(xml, fetch_mode=1).get_result()
    if record==None or record=={}:
        raise api.errors.NotFound(f"Datensatz '{id}' in '{table}' nicht gefunden")
    return record[id_field]

def execute(context, plugin_context, params, api):
    input=params['input']
    table=api_lib_action.table_alias(api, input)
    name=_name(api, input)
    id=_id(api, input)
    extra=input.get('input')
    if extra==None:
        extra={}
    if not isinstance(extra, dict):
        raise api.errors.BadRequest("input must be a json object")
    client_data=input.get('client_data')
    if client_data!=None and not isinstance(client_data, dict):
        raise api.errors.BadRequest("client_data must be a json object")

    meta=tools.table_meta(api, table)
    permission=api_lib_action.table_permission(api, meta['id'])
    if permission==None:
        raise api.errors.NotFound(f"Tabelle '{table}' unbekannt oder keine Leseberechtigung")

    rows=api_lib_action.read_table_actions(api, meta['id'], name=name)
    if rows==[] or not api_lib_action.action_registered(api, rows[0]['action']):
        raise api.errors.NotFound(f"Tabellenaktion '{name}' für '{table}' nicht gefunden")
    row=rows[0]
    if not api_lib_action.allowed(row, permission):
        raise api.errors.NotAllowed(f"Tabellenaktion '{name}' braucht das Änderungsrecht auf '{table}'")

    record_id=_record(api, table, meta, id)

    action_input=_static_input(row)
    action_input.update(extra)
    action_input['table_alias']=table
    action_input['id']=record_id
    # client_data only from the key client_data and only if the row accepts it
    action_input.pop('client_data', None)
    if client_data!=None and str(row.get('accept_client_data'))=="-1":
        action_input['client_data']=client_data

    output=api.action.call(row['action'], action_input)
    if output:
        params['output'].update(output)
