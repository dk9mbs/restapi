#
# Writes one additional entry (api_record_meta) of a record: insert or replace
# (docs/record-meta.md). Aufruf über /v1.0/action/api_record_meta_set
#
# params['input']={"table_alias": "<alias>", "id": <record id>, "type_id": <api_record_meta_type.id>,
#     "scope": "user"|"all", "value_int": 1, "value_str": "...", "value_text": "..."}
# params['output']={"id": <api_record_meta.id>, "created": true|false}
#
# scope "user" (default): entry of the caller, needs the read right on the record.
# scope "all": entry for all users, also needs the update right on the table. The type must
# have allow_client_write=-1. Values not given become null. Written as system, so no right on
# api_record_meta is needed; table, sys_row_id and user are always set by the server.
#
from datetime import datetime
import re

import api_lib_record_meta

MAX_STR=100
MAX_TEXT_BYTES=65535
INT_RANGE=(-2147483648, 2147483647)

# not storable: control characters (xml) and characters outside of utf8mb3 (columns)
INVALID_CHARS=re.compile('[^\t\n\r\u0020-\ud7ff\ue000-\ufffd]')
# the parser writes NULL for these texts
NULL_TEXTS=("None", "null")

def config():
    return {"raise_exception": True}

def _text(api, input, name):
    value=input.get(name)
    if value==None or value=="":
        return None
    if not isinstance(value, str):
        raise api.errors.BadRequest(f"{name} must be a text")
    if value in NULL_TEXTS:
        raise api.errors.BadRequest(f"{name}: der Text '{value}' kann nicht gespeichert werden")
    if INVALID_CHARS.search(value):
        raise api.errors.BadRequest(f"{name} enthält nicht speicherbare Zeichen (Steuerzeichen oder Emojis)")
    return value

def _values(api, input):
    value_int=input.get('value_int')
    if value_int!=None:
        if isinstance(value_int, bool) or not isinstance(value_int, int):
            raise api.errors.BadRequest("value_int must be a whole number")
        if not INT_RANGE[0]<=value_int<=INT_RANGE[1]:
            raise api.errors.BadRequest("value_int out of range (32 bit)")
    value_str=_text(api, input, 'value_str')
    if value_str!=None and len(value_str)>MAX_STR:
        raise api.errors.BadRequest(f"value_str: höchstens {MAX_STR} Zeichen, längere Texte in value_text")
    value_text=_text(api, input, 'value_text')
    if value_text!=None and len(value_text.encode('utf-8'))>MAX_TEXT_BYTES:
        raise api.errors.BadRequest(f"value_text: höchstens {MAX_TEXT_BYTES} Bytes")
    return {'value_int': value_int, 'value_str': value_str, 'value_text': value_text}

def execute(context, plugin_context, params, api):
    input=params['input']
    values=_values(api, input)
    key=api_lib_record_meta.entry_key(context, api, input)
    values['created_on']=datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    id=api_lib_record_meta.find(api, key)
    created=id==None
    if created:
        try:
            id=api_lib_record_meta.insert(api, key, values)
        except Exception:
            # unique key: another request was faster, then replace its entry
            api_lib_record_meta.update(api, key, values)
            id=api_lib_record_meta.find(api, key)
            if id==None:
                raise
            created=False
    else:
        api_lib_record_meta.update(api, key, values)

    params['output']['id']=id
    params['output']['created']=created
