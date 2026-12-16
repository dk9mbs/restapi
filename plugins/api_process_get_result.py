#
# Status und Ergebnis einer asynchron gestarteten Aktion (docs/process-result.md, 6).
# Aufruf über /v1.0/action/api_process_get_result
#
# params['input']={"process_id": "<process_id aus $async>"}
#
# Lesen darf nur der Aufrufer der Aktion (api_process_log.user_id) oder ein Administrator.
# Alles andere ist NotFound, damit fremde IDs nicht erraten werden können.
#
# Bei Agenten-Läufen kommt der Verlauf (api_process_log.ai_transcript) als
# 'transcript' dazu (docs/ai-agent.md, 4.10). Andere Läufe haben keinen Verlauf,
# ihre Ausgabe bleibt unverändert.
#
import json
import xml.etree.ElementTree as ET

STATUS={0: "waiting", 5: "running", 10: "done", 20: "error", 30: "error"}
GENERIC_ERROR="Job fehlgeschlagen, Details im Protokoll"

def config():
    return {"raise_exception": True}

def _read(api, process_id):
    root=ET.Element('restapi', {'type': 'select'})
    ET.SubElement(root, 'table', {'name': 'api_process_log', 'alias': 'l'})
    select=ET.SubElement(root, 'select')
    for field in ('id', 'status_id', 'user_id', 'output_msg', 'ai_transcript', 'error_text', 'public_error_text', 'run_async'):
        ET.SubElement(select, 'field', {'name': field, 'table_alias': 'l'})
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    ET.SubElement(flt, 'condition', {'field': 'id', 'value': process_id, 'operator': 'eq'})

    rs=api.db.fetchxml(ET.tostring(root, encoding='unicode'), run_as_system=True)
    try:
        result=rs.get_result()
    finally:
        rs.close()

    return result[0] if result else None

def _error_text(api, row, is_admin):
    if is_admin and row['error_text']:
        return row['error_text']
    if row['public_error_text']:
        return row['public_error_text']
    return GENERIC_ERROR

def execute(context, plugin_context, params, api):
    process_id=params['input'].get('process_id') if isinstance(params['input'], dict) else None
    if not isinstance(process_id, str) or process_id.strip()=="" or len(process_id)>36:
        raise api.errors.BadRequest("process_id fehlt")

    row=_read(api, process_id.strip())
    is_admin=api.permission.is_admin()

    # only async entries have a user_id (get_result returns NULL as '')
    if row==None or row['user_id'] in (None, ''):
        raise api.errors.NotFound(f"Job {process_id} nicht gefunden")
    if not is_admin and str(row['user_id'])!=str(context.get_user_id()):
        raise api.errors.NotFound(f"Job {process_id} nicht gefunden")

    status=STATUS.get(int(row['status_id']), "error")

    output=None
    if row['output_msg'] not in (None, ''):
        output=json.loads(row['output_msg'])

    params['output']['process_id']=row['id']
    params['output']['status']=status
    params['output']['output']=output
    params['output']['error_text']=_error_text(api, row, is_admin) if status=="error" else None

    if row['ai_transcript'] not in (None, ''):
        params['output']['transcript']=json.loads(row['ai_transcript'])
