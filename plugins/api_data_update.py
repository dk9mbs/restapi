#
# MCP/agent tool update_record (docs/mcp-data-tools.md, 4.4).
# Aufruf über /v1.0/action/api_data_update
#
# params['input']={"table": "<alias>", "record_id": "<id>", "values": {"<field>": "<value>", ...}}
# params['output']={"rows_affected": <n>}
#
# The id field comes from api_table.id_field_name; it and sys_row_id are ignored in values.
# Writes with the rights of the caller. No such record: NotFound.
#
import api_lib_data_tools as tools

def config():
    return {"raise_exception": True}

def _exists(api, table, id_field, id):
    xml=tools.select_xml(table, [id_field], tools.id_condition(id_field, id), limit=1)
    try:
        return api.db.fetchxml(xml, fetch_mode=1).get_result() not in (None, {})
    except api.errors.NotAllowed:
        # may write but not read: the record exists as far as we can tell
        return True

def execute(context, plugin_context, params, api):
    input=params['input']
    table=tools.table_name(api, input)
    id_field=tools.table_meta(api, table)['id_field_name']
    id=tools.record_id(api, input)
    values=tools.read_values(api, input, [id_field, tools.SYS_ROW_ID])
    tools.check_fields(api, table, list(values.keys()))

    rs=api.db.fetchxml(tools.update_xml(table, id_field, id, values))
    count=tools.rows_affected(rs)
    # MariaDB counts changed rows only: 0 also for a record with the same values
    if count==0 and not _exists(api, table, id_field, id):
        raise api.errors.NotFound(f"Datensatz '{id}' in '{table}' nicht gefunden")
    params['output']['rows_affected']=count
