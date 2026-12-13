#
# Aktionen der aktiven MCP-Tools (api_mcp_tool), die mindestens einen aktiven
# asynchronen Handler haben (run_async=-1). mcpservice.py hängt an die Beschreibung
# dieser Tools einen Hinweis zum Abholen des Ergebnisses an (docs/process-result.md, 6.1).
# Aufruf über /v1.0/action/api_mcp_async_actions
#
# params['input']={}   -> params['output']={"actions": ["<action>", ...]}
#
# Nur für Benutzer, die api_mcp_tool lesen dürfen. api_event_handler liest die Aktion
# als system, der Aufrufer braucht dafür kein Recht und sieht nur die Namen.
#
import xml.etree.ElementTree as ET

def config():
    return {"raise_exception": True}

def _select(api, table, alias, field, conditions):
    root=ET.Element('restapi', {'type': 'select'})
    ET.SubElement(root, 'table', {'name': table, 'alias': alias})
    select=ET.SubElement(root, 'select')
    ET.SubElement(select, 'field', {'name': field, 'table_alias': alias})
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    for name, value in conditions:
        ET.SubElement(flt, 'condition', {'field': name, 'value': value, 'operator': 'eq'})

    rs=api.db.fetchxml(ET.tostring(root, encoding='unicode'), run_as_system=True)
    try:
        result=rs.get_result()
    finally:
        rs.close()
    return {row[field] for row in result or []}

def execute(context, plugin_context, params, api):
    if not api.permission.validate('read', 'api_mcp_tool'):
        raise api.errors.NotAllowed("kein Leserecht auf api_mcp_tool")

    tool_actions=_select(api, 'api_mcp_tool', 't', 'action', [('is_enabled', '-1')])
    async_actions=_select(api, 'api_event_handler', 'h', 'publisher',
        [('event', 'execute'), ('run_async', '-1'), ('is_enabled', '-1')])

    params['output']['actions']=sorted(tool_actions & async_actions)
