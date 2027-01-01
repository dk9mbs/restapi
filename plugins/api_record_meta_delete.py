#
# Deletes one additional entry (api_record_meta) of a record (docs/record-meta.md).
# Aufruf über /v1.0/action/api_record_meta_delete
#
# params['input']={"table_alias": "<alias>", "id": <record id>, "type_id": <api_record_meta_type.id>,
#     "scope": "user"|"all"}
# params['output']={"deleted": true|false}, false: there was no entry
#
# Same checks as api_record_meta_set.
#
import api_lib_record_meta

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    key=api_lib_record_meta.entry_key(context, api, params['input'])
    found=api_lib_record_meta.find(api, key)!=None
    if found:
        api_lib_record_meta.delete(api, key)
    params['output']['deleted']=found
