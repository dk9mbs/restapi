#
# Table actions of one table (docs/table-actions.md).
# Aufruf über /v1.0/action/api_table_action_list
#
# params['input']={"table_alias": "<alias>"}
# params['output']={"table_alias": "<alias>", "actions": [{"name", "label", "description", "permission",
#     "accept_client_data", "position"}]}
#
# Only enabled actions with an enabled handler, that the caller may run: read right on
# the table, for permission=update also the update right. Without read right on the
# table NotFound, as for an unknown table.
#
import api_lib_action
import api_lib_data_tools as tools

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    table=api_lib_action.table_alias(api, params['input'])
    meta=tools.table_meta(api, table)
    permission=api_lib_action.table_permission(api, meta['id'])
    if permission==None:
        raise api.errors.NotFound(f"Tabelle '{table}' unbekannt oder keine Leseberechtigung")

    actions=[]
    for row in api_lib_action.read_table_actions(api, meta['id']):
        if not api_lib_action.allowed(row, permission):
            continue
        if not api_lib_action.action_registered(api, row['action']):
            continue
        actions.append({
            "name": row['name'],
            "label": row['label'] or row['name'],
            "description": row.get('description'),
            "permission": row['permission'],
            "accept_client_data": str(row.get('accept_client_data'))=="-1",
            "position": row['position']
        })

    params['output']['table_alias']=table
    params['output']['actions']=actions
