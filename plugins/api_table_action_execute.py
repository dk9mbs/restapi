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
import api_lib_record

def config():
    return {"raise_exception": True}

def _name(api, input):
    name=input.get('name')
    if not isinstance(name, str) or name.strip()=="":
        raise api.errors.BadRequest("name missing")
    return name.strip()

def _static_input(row):
    value=row.get('input')
    if value==None or (isinstance(value, str) and value.strip()==""):
        return {}
    parsed=json.loads(value) if isinstance(value, str) else value
    if not isinstance(parsed, dict):
        raise ValueError(f"input of table action {row.get('id')} is not a json object")
    return parsed

def execute(context, plugin_context, params, api):
    input=params['input']
    table=api_lib_record.table_alias(api, input)
    name=_name(api, input)
    id=api_lib_record.record_id(api, input)
    extra=input.get('input')
    if extra==None:
        extra={}
    if not isinstance(extra, dict):
        raise api.errors.BadRequest("input must be a json object")
    client_data=input.get('client_data')
    if client_data!=None and not isinstance(client_data, dict):
        raise api.errors.BadRequest("client_data must be a json object")

    meta, permission=api_lib_record.readable_table(api, table)

    rows=api_lib_action.read_table_actions(api, meta['id'], name=name)
    if rows==[] or not api_lib_action.action_registered(api, rows[0]['action']):
        raise api.errors.NotFound(f"Tabellenaktion '{name}' für '{table}' nicht gefunden")
    row=rows[0]
    if not api_lib_action.allowed(row, permission):
        raise api.errors.NotAllowed(f"Tabellenaktion '{name}' braucht das Änderungsrecht auf '{table}'")

    id_field=meta['id_field_name']
    record_id=api_lib_record.read_record(api, table, meta, id, [id_field])[id_field]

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
