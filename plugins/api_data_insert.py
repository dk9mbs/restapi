#
# MCP/agent tool insert_record (docs/mcp-data-tools.md, 4.3).
# Aufruf über /v1.0/action/api_data_insert
#
# params['input']={"table": "<alias>", "values": {"<field>": "<value>", ...}}
# params['output']={"rows_affected": <n>, "inserted_id": <id>}
#
# sys_row_id is ignored, '{now}' sets the current time (parser). Writes with the rights of the caller.
#
import api_lib_data_tools as tools

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params['input']
    table=tools.table_name(api, input)
    tools.table_meta(api, table)
    values=tools.read_values(api, input, [tools.SYS_ROW_ID])
    tools.check_fields(api, table, list(values.keys()))

    rs=api.db.fetchxml(tools.insert_xml(table, values))
    params['output']['rows_affected']=tools.rows_affected(rs)
    params['output']['inserted_id']=rs.get_inserted_id()
