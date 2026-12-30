#
# Helper module (no execute): checks around actions, used by api_schedule_validate,
# api_table_action_validate and api_table_action_list/_execute.
#
import xml.etree.ElementTree as ET


#
# True if the action has at least one enabled execute handler in api_event_handler.
#
def action_registered(api, action):
    root=ET.Element('restapi', {'type': 'select'})
    ET.SubElement(root, 'table', {'name': 'api_event_handler', 'alias': 'h'})
    select=ET.SubElement(root, 'select')
    ET.SubElement(select, 'field', {'name': 'id', 'table_alias': 'h'})
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    ET.SubElement(flt, 'condition', {'field': 'publisher', 'value': action, 'operator': 'eq'})
    ET.SubElement(flt, 'condition', {'field': 'event', 'value': 'execute', 'operator': 'eq'})
    ET.SubElement(flt, 'condition', {'field': 'is_enabled', 'value': '-1', 'operator': 'eq'})
    rs=api.db.fetchxml(ET.tostring(root, encoding='unicode'), run_as_system=True)
    try:
        return rs.get_result() not in (None, [])
    finally:
        rs.close()


# ------------------------------------------------------------------ table actions (docs/table-actions.md)
PERMISSIONS=('read', 'update')

# set by api_table_action_execute, a row or caller can not change them
RESERVED_INPUT=('table_alias', 'id', 'client_data')


#
# Enabled rows of api_table_action for one table (api_table.id), optionally only the
# one with this name. Read as system: the caller filters by the rights of the user.
#
def read_table_actions(api, table_id, name=None):
    root=ET.Element('restapi', {'type': 'select'})
    ET.SubElement(root, 'table', {'name': 'api_table_action', 'alias': 'a'})
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    ET.SubElement(flt, 'condition', {'field': 'table_id', 'value': str(table_id), 'operator': 'eq'})
    ET.SubElement(flt, 'condition', {'field': 'is_enabled', 'value': '-1', 'operator': 'eq'})
    if name!=None:
        ET.SubElement(flt, 'condition', {'field': 'name', 'value': name, 'operator': 'eq'})
    rs=api.db.fetchxml(ET.tostring(root, encoding='unicode'), run_as_system=True)
    try:
        rows=rs.get_result() or []
    finally:
        rs.close()
    if isinstance(rows, dict):
        rows=[rows]
    return sorted(rows, key=lambda r: (r.get('position') or 0, r.get('name') or ''))


#
# Rights of the caller on the table (api.permission.table_permissions), None without read right.
#
def table_permission(api, table_id):
    permission=api.permission.table_permissions().get(table_id)
    if permission==None or not permission['read']:
        return None
    return permission


def allowed(row, permission):
    if row.get('permission')=='update':
        return permission['update']
    return permission['read']


#
# Alias of the table (api_table.alias) from params['input']['table_alias'].
#
def table_alias(api, input):
    alias=input.get('table_alias')
    if not isinstance(alias, str) or alias.strip()=="":
        raise api.errors.BadRequest("table_alias missing")
    return alias.strip()
