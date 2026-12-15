#
# MCP/agent tool query_records (docs/mcp-data-tools.md, 4.1).
# Aufruf über /v1.0/action/api_data_query
#
# params['input']={"table": "<alias>", "fields": [...], "conditions": [{"field", "value", "operator"}],
#                  "filter_type": "and|or", "limit": <n>}
# params['output']={"records": [...], "truncated": true|false}
#
# Reads with the rights of the caller. limit: default core.data_tools.default_limit,
# at most core.data_tools.max_limit (larger values are cut).
#
import api_lib_data_tools as tools

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params['input']
    table=tools.table_name(api, input)
    tools.table_meta(api, table)
    fields=tools.read_fields(api, input)
    conditions=tools.read_conditions(api, input)
    filter_type=tools.read_filter_type(api, input)
    limit=tools.read_limit(api, input)

    tools.check_fields(api, table, fields+[c['field'] for c in conditions])

    rs=api.db.fetchxml(tools.select_xml(table, fields, conditions, filter_type, limit))
    records=rs.get_result() or []
    params['output']['records']=records
    params['output']['truncated']=rs.get_row_count()>len(records)
