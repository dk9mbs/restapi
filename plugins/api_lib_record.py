#
# Helper module (no execute): one record of any table, read with the rights of the
# caller. Used by api_table_action_list/_execute (docs/table-actions.md) and
# api_record_meta_list (docs/record-meta.md).
#
import api_lib_data_tools as tools


#
# Alias of the table (api_table.alias) from input['table_alias'].
#
def table_alias(api, input):
    alias=input.get('table_alias')
    if not isinstance(alias, str) or alias.strip()=="":
        raise api.errors.BadRequest("table_alias missing")
    return alias.strip()


#
# Id of the record from input['id'] as text.
#
def record_id(api, input):
    value=input.get('id')
    if value==None or isinstance(value, (bool, dict, list)) or str(value).strip()=="":
        raise api.errors.BadRequest("id missing")
    return str(value)


#
# Rights of the caller on the table (api.permission.table_permissions), None without read right.
#
def table_permission(api, table_id):
    permission=api.permission.table_permissions().get(table_id)
    if permission==None or not permission['read']:
        return None
    return permission


#
# Metadata and rights of a table the caller may read: (meta, permission).
# Unknown table or no read right: NotFound (same answer for both).
#
def readable_table(api, table):
    meta=tools.table_meta(api, table)
    permission=table_permission(api, meta['id'])
    if permission==None:
        raise api.errors.NotFound(f"Tabelle '{table}' unbekannt oder keine Leseberechtigung")
    return meta, permission


#
# Reads the fields of one record with the rights of the caller, NotFound if the caller
# can not see it.
#
def read_record(api, table, meta, id, fields):
    xml=tools.select_xml(table, fields, tools.id_condition(meta['id_field_name'], id), limit=1)
    record=api.db.fetchxml(xml, fetch_mode=1).get_result()
    if record==None or record=={}:
        raise api.errors.NotFound(f"Datensatz '{id}' in '{table}' nicht gefunden")
    return record
