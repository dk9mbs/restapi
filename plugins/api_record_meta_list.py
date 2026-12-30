#
# Additional data (api_record_meta) of one record, read only (docs/record-meta.md).
# Aufruf über /v1.0/action/api_record_meta_list
#
# params['input']={"table_alias": "<alias>", "id": <record id>}
# params['output']={"items": [{"id", "type_id", "type", "type_description", "user_id", "user",
#     "value_int", "value_str", "value_text", "created_on"}], "truncated": false}
#
# The caller must be able to read the record (else NotFound). The entries are read as
# system, so no right on api_record_meta is needed: general entries (user_id empty) and
# the caller's own ones, sorted by type and date, at most MAX_ITEMS.
#
import xml.etree.ElementTree as ET

import api_lib_record

MAX_ITEMS=100

def config():
    return {"raise_exception": True}

def _field(select, name, table_alias, alias=None):
    attrs={'name': name, 'table_alias': table_alias}
    if alias!=None:
        attrs['alias']=alias
    ET.SubElement(select, 'field', attrs)

def _items_xml(sys_row_id, user_id):
    root=ET.Element('restapi', {'type': 'select', 'limit': str(MAX_ITEMS+1), 'offset': '0'})
    ET.SubElement(root, 'table', {'name': 'api_record_meta', 'alias': 'm'})
    joins=ET.SubElement(root, 'joins')
    ET.SubElement(joins, 'join', {'table': 'api_record_meta_type', 'alias': 't', 'type': 'left', 'condition': 't.id=m.meta_type_id'})
    ET.SubElement(joins, 'join', {'table': 'api_user', 'alias': 'u', 'type': 'left', 'condition': 'u.id=m.user_id'})
    select=ET.SubElement(root, 'select')
    _field(select, 'id', 'm')
    _field(select, 'meta_type_id', 'm', 'type_id')
    _field(select, 'name', 't', 'type')
    _field(select, 'description', 't', 'type_description')
    _field(select, 'user_id', 'm')
    _field(select, 'username', 'u', 'user')
    for name in ('value_int', 'value_str', 'value_text', 'created_on'):
        _field(select, name, 'm')
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    ET.SubElement(flt, 'condition', {'field': 'foreign_sys_row_id', 'alias': 'm', 'value': str(sys_row_id), 'operator': 'eq'})
    users=ET.SubElement(flt, 'filter', {'type': 'or'})
    ET.SubElement(users, 'condition', {'field': 'user_id', 'alias': 'm', 'operator': 'null'})
    ET.SubElement(users, 'condition', {'field': 'user_id', 'alias': 'm', 'value': str(user_id), 'operator': 'eq'})
    order=ET.SubElement(root, 'orderby')
    ET.SubElement(order, 'field', {'name': 'meta_type_id', 'alias': 'm'})
    ET.SubElement(order, 'field', {'name': 'created_on', 'alias': 'm'})
    return ET.tostring(root, encoding='unicode')

def execute(context, plugin_context, params, api):
    input=params['input']
    table=api_lib_record.table_alias(api, input)
    id=api_lib_record.record_id(api, input)
    meta, permission=api_lib_record.readable_table(api, table)

    params['output']['items']=[]
    params['output']['truncated']=False

    # tables without sys_row_id can not have additional data
    if 'sys_row_id' not in [f['name'] for f in api.meta.fields(table_alias=table)]:
        api_lib_record.read_record(api, table, meta, id, [meta['id_field_name']])
        return

    record=api_lib_record.read_record(api, table, meta, id, ['sys_row_id'])
    if not record.get('sys_row_id'):
        return

    rs=api.db.fetchxml(_items_xml(record['sys_row_id'], context.get_user_id()), run_as_system=True)
    try:
        items=rs.get_result() or []
    finally:
        rs.close()
    if isinstance(items, dict):
        items=[items]

    # empty values come back as "" from the recordset: null in the answer
    items=[{key: (None if value=="" else value) for key, value in item.items()} for item in items]
    params['output']['items']=items[:MAX_ITEMS]
    params['output']['truncated']=len(items)>MAX_ITEMS
