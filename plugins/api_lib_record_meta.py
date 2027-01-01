#
# Helper module (no execute): writes additional data (api_record_meta) of one record.
# Used by api_record_meta_set and api_record_meta_delete (docs/record-meta.md).
#
import xml.etree.ElementTree as ET

import api_lib_data_tools as tools
import api_lib_record

TABLE='api_record_meta'
SCOPES=('user', 'all')


#
# Checks the input (table_alias, id, type_id, scope) and the rights of the caller.
# Returns the key of the entry: table_id, foreign_sys_row_id, user_id (None: for all
# users) and meta_type_id.
#
def entry_key(context, api, input):
    table=api_lib_record.table_alias(api, input)
    id=api_lib_record.record_id(api, input)
    type_id=input.get('type_id')
    if isinstance(type_id, bool) or not isinstance(type_id, int):
        raise api.errors.BadRequest("type_id must be a whole number")
    scope=input.get('scope', 'user')
    if scope not in SCOPES:
        raise api.errors.BadRequest("scope must be 'user' or 'all'")

    meta, permission=api_lib_record.readable_table(api, table)
    if 'sys_row_id' not in tools.field_names(api, table):
        api_lib_record.read_record(api, table, meta, id, [meta['id_field_name']])
        raise api.errors.BadRequest(f"Tabelle '{table}' hat keine Zusatzdaten (sys_row_id fehlt)")
    sys_row_id=api_lib_record.read_record(api, table, meta, id, ['sys_row_id']).get('sys_row_id')
    if not sys_row_id:
        raise api.errors.BadRequest(f"Datensatz '{id}' in '{table}' hat keine sys_row_id")

    if scope=='all' and not permission['update']:
        raise api.errors.NotAllowed(f"Einträge für alle brauchen das Änderungsrecht auf '{table}'")

    xml=tools.select_xml('api_record_meta_type', ['id', 'allow_client_write'], tools.id_condition('id', str(type_id)), limit=1)
    meta_type=api.db.fetchxml(xml, run_as_system=True, fetch_mode=1).get_result()
    if not meta_type:
        raise api.errors.BadRequest(f"Typ {type_id} unbekannt")
    if str(meta_type.get('allow_client_write'))!="-1":
        raise api.errors.NotAllowed(f"Typ {type_id} ist für Clients nicht freigegeben")

    return {
        'table_id': meta['id'],
        'foreign_sys_row_id': sys_row_id,
        'user_id': None if scope=='all' else context.get_user_id(),
        'meta_type_id': type_id,
    }


# same columns as the unique key unique_entry
def _conditions(key):
    user={"field": 'user_id', "value": "", "operator": 'null'}
    if key['user_id']!=None:
        user={"field": 'user_id', "value": str(key['user_id']), "operator": 'eq'}
    return [
        {"field": 'foreign_sys_row_id', "value": key['foreign_sys_row_id'], "operator": 'eq'},
        {"field": 'meta_type_id', "value": str(key['meta_type_id']), "operator": 'eq'},
        user,
    ]


#
# Id of the entry, None if there is none.
#
def find(api, key):
    xml=tools.select_xml(TABLE, ['id'], _conditions(key), limit=1)
    row=api.db.fetchxml(xml, run_as_system=True, fetch_mode=1).get_result()
    return row['id'] if row else None


def _write_xml(type, conditions, values):
    root=ET.Element('restapi', {'type': type})
    ET.SubElement(root, 'table', {'name': TABLE})
    if conditions!=[]:
        flt=ET.SubElement(root, 'filter', {'type': 'and'})
        for c in conditions:
            ET.SubElement(flt, 'condition', c)
    if values!={}:
        fields=ET.SubElement(root, 'fields')
        for name, value in values.items():
            # without the attribute value the parser writes NULL
            attrs={'name': name}
            if value!=None:
                attrs['value']=str(value)
            ET.SubElement(fields, 'field', attrs)
    return ET.tostring(root, encoding='unicode')


def insert(api, key, values):
    return api.db.fetchxml(_write_xml('insert', [], {**key, **values}), run_as_system=True).get_inserted_id()


# by the key and not by the id: also hits an entry another request has just inserted
def update(api, key, values):
    api.db.fetchxml(_write_xml('update', _conditions(key), values), run_as_system=True)


def delete(api, key):
    api.db.fetchxml(_write_xml('delete', _conditions(key), {}), run_as_system=True)
