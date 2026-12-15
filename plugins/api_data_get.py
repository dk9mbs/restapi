#
# MCP/agent tool get_record (docs/mcp-data-tools.md, 4.2).
# Aufruf über /v1.0/action/api_data_get
#
# params['input']={"table": "<alias>", "record_id": "<id>"}
# params['output']={"record": {...}}
#
# The id field comes from api_table.id_field_name. Reads with the rights of the caller.
#
import api_lib_data_tools as tools

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params['input']
    table=tools.table_name(api, input)
    meta=tools.table_meta(api, table)
    id=tools.record_id(api, input)

    xml=tools.select_xml(table, [], tools.id_condition(meta['id_field_name'], id), limit=1)
    record=api.db.fetchxml(xml, fetch_mode=1).get_result()
    if record==None or record=={}:
        raise api.errors.NotFound(f"Datensatz '{id}' in '{table}' nicht gefunden")
    params['output']['record']=record
