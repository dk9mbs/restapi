#
# Helper module of the data tools (docs/mcp-data-tools.md): actions api_data_query,
# api_data_get, api_data_insert and api_data_update. No execute(): plugins import it
# directly (rule R6 in docs/architecture-test.md).
#
# All statements run with the rights of the caller, never with run_as_system.
# Errors the model should see are raised as api.errors.BadRequest/NotFound/NotAllowed.
#
import xml.etree.ElementTree as ET

# operators of core/fetchxmlparser.py the data tools accept
OPERATORS=[
    "eq", "neq", "geq", "leq", "=", "<>", ">=", "<=",
    "null", "notnull", "like", "startsWith", "endsWith", "contains",
    "lastXminutes", "lastXhours", "lastXdays", "lastXmonth", "lastXyears",
    "olderThenXMinutes", "olderThenXHours",
]
FILTER_TYPES=["and", "or"]

# rows of query_records (docs/mcp-data-tools.md, 4.1)
SETTING_DEFAULT_LIMIT="core.data_tools.default_limit"
SETTING_MAX_LIMIT="core.data_tools.max_limit"
DEFAULT_LIMIT=100
MAX_LIMIT=1000

# never written by the data tools
SYS_ROW_ID="sys_row_id"


def _is_scalar(value):
    return isinstance(value, (str, int, float, bool))


def _text(value):
    if isinstance(value, bool):
        return "-1" if value else "0"
    return str(value)


def table_name(api, input):
    table=input.get('table')
    if not isinstance(table, str) or table.strip()=="":
        raise api.errors.BadRequest("table missing")
    return table


def table_meta(api, table):
    try:
        return api.meta.table(alias=table)
    except api.errors.TableMetaDataNotFound:
        raise api.errors.NotFound(f"Tabelle '{table}' unbekannt") from None


def field_names(api, table):
    return [f['name'] for f in api.meta.fields(table_alias=table)]


def check_fields(api, table, names):
    # without field metadata (cache not built) the parser decides
    known=field_names(api, table)
    if known==[]:
        return
    unknown=[n for n in names if n not in known]
    if unknown!=[]:
        raise api.errors.BadRequest(f"Unbekannte Felder in '{table}': {', '.join(unknown)}. describe_table liefert die Feldnamen.")


def record_id(api, input):
    value=input.get('record_id')
    if not _is_scalar(value) or isinstance(value, bool) or str(value).strip()=="":
        raise api.errors.BadRequest("record_id missing")
    return str(value)


def read_fields(api, input):
    fields=input.get('fields')
    if fields==None or fields==[]:
        return []
    if not isinstance(fields, list) or not all(isinstance(f, str) and f!="" for f in fields):
        raise api.errors.BadRequest("fields must be a list of field names")
    return fields


def read_conditions(api, input):
    conditions=input.get('conditions')
    if conditions==None or conditions==[]:
        return []
    if not isinstance(conditions, list):
        raise api.errors.BadRequest("conditions must be a list")

    result=[]
    for c in conditions:
        if not isinstance(c, dict) or not isinstance(c.get('field'), str) or c.get('field')=="":
            raise api.errors.BadRequest("every condition needs a field")
        operator=c.get('operator', "eq")
        if operator not in OPERATORS:
            raise api.errors.BadRequest(f"Operator '{operator}' nicht erlaubt. Erlaubt: {', '.join(OPERATORS)}")
        value=c.get('value', "")
        if value==None:
            value=""
        if not _is_scalar(value):
            raise api.errors.BadRequest(f"value of condition '{c['field']}' must be a text or a number")
        result.append({"field": c['field'], "value": _text(value), "operator": operator})
    return result


def read_filter_type(api, input):
    filter_type=input.get('filter_type', "and")
    if filter_type==None or filter_type=="":
        filter_type="and"
    if filter_type not in FILTER_TYPES:
        raise api.errors.BadRequest("filter_type muss 'and' oder 'or' sein.")
    return filter_type


def read_values(api, input, ignore):
    values=input.get('values')
    if not isinstance(values, dict):
        raise api.errors.BadRequest("values must be an object of field names and values")

    result={}
    for name, value in values.items():
        if name in ignore:
            continue
        if value==None:
            value=""
        if not _is_scalar(value):
            raise api.errors.BadRequest(f"value of '{name}' must be a text or a number")
        result[name]=_text(value)

    if result=={}:
        raise api.errors.BadRequest("values contains no field to write")
    return result


def _setting_int(api, name, default):
    value=api.setting.get_value(name, str(default))
    try:
        number=int(str(value).strip())
    except ValueError:
        number=0
    if number<1:
        api.log.warning(f"{name}={value!r} is not a whole number of at least 1, using {default}")
        number=default
    return number


def read_limit(api, input):
    max_limit=_setting_int(api, SETTING_MAX_LIMIT, MAX_LIMIT)
    limit=input.get('limit')
    if limit==None:
        limit=_setting_int(api, SETTING_DEFAULT_LIMIT, DEFAULT_LIMIT)
    elif isinstance(limit, bool) or not isinstance(limit, int) or limit<1:
        raise api.errors.BadRequest("limit must be a whole number of at least 1")
    return min(limit, max_limit)


def _add_filter(parent, conditions, filter_type="and"):
    if conditions==[]:
        return
    flt=ET.SubElement(parent, "filter", type=filter_type)
    for c in conditions:
        ET.SubElement(flt, "condition", field=c['field'], value=c['value'], operator=c['operator'])


def _to_xml(root):
    # ElementTree escapes every attribute value (&, <, ", ...)
    return ET.tostring(root, encoding="unicode")


def select_xml(table, fields, conditions, filter_type="and", limit=0):
    root=ET.Element("restapi", type="select")
    if limit>0:
        root.set("limit", str(limit))
    ET.SubElement(root, "table", name=table, alias="a")
    if fields!=[]:
        # without <select> the parser returns all fields
        sel=ET.SubElement(root, "select")
        for f in fields:
            ET.SubElement(sel, "field", name=f, table_alias="a")
    _add_filter(root, conditions, filter_type)
    return _to_xml(root)


def insert_xml(table, values):
    root=ET.Element("restapi", type="insert")
    ET.SubElement(root, "table", name=table)
    flds=ET.SubElement(root, "fields")
    for name, value in values.items():
        ET.SubElement(flds, "field", name=name, value=value)
    return _to_xml(root)


def update_xml(table, id_field, id, values):
    root=ET.Element("restapi", type="update")
    ET.SubElement(root, "table", name=table)
    _add_filter(root, id_condition(id_field, id))
    flds=ET.SubElement(root, "fields")
    for name, value in values.items():
        ET.SubElement(flds, "field", name=name, value=value)
    return _to_xml(root)


def id_condition(id_field, id):
    return [{"field": id_field, "value": id, "operator": "eq"}]


def rows_affected(rs):
    return getattr(rs.get_cursor(), 'rowcount', 0) or 0
