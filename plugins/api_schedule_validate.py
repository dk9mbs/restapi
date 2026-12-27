#
# before plugin on api_schedule (insert, update), docs/core-ai-preparation.md, 5:
# checks cron expression, action, input and minimum interval, sets owner_id on
# insert and last_run_on/next_run_on, so a new, changed or switched-on entry does not
# run at once.
#
import json
import xml.etree.ElementTree as ET

import api_lib_cron

CHECKED=('cron', 'action', 'input', 'min_interval_minutes')

# schedules of AI agents: at least ai.min_schedule_minutes apart (docs/ai-agent.md, 4.8.4)
AGENT_ACTION="api_ai_agent_execute"
SETTING_AGENT_MINIMUM="ai.min_schedule_minutes"
DEFAULT_AGENT_MINIMUM=5

def config():
    return {"raise_exception": True}


def _value(data, name):
    if name in data and isinstance(data[name], dict):
        return data[name].get('value')
    return None


def _set(data, name, value):
    data[name]={"value": value, "old_value": None}


def _empty(value):
    return value==None or (isinstance(value, str) and value.strip()=="")


def _action_registered(api, action):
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


def _read(api, id):
    rs=api.db.by_alias('api_schedule', id=id, run_as_system=True)
    try:
        result=rs.get_result()
    finally:
        rs.close()
    return result[0] if result else None


def _agent_minimum(api):
    value=api.setting.get_value(SETTING_AGENT_MINIMUM, '')
    try:
        return int(value) if value not in (None, '') else DEFAULT_AGENT_MINIMUM
    except (TypeError, ValueError):
        return DEFAULT_AGENT_MINIMUM


#
# Checks one entry (values after the change). Raises BadRequest.
#
def _validate(api, entry):
    cron=entry.get('cron')
    if not isinstance(cron, str) or not api_lib_cron.is_valid(cron.strip()):
        raise api.errors.BadRequest(f"Ungültiger Cron-Ausdruck: {cron}")
    cron=cron.strip()

    action=entry.get('action')
    if _empty(action) or not _action_registered(api, str(action).strip()):
        raise api.errors.BadRequest(f"Aktion nicht registriert: {action}")

    input=entry.get('input')
    if not _empty(input):
        try:
            parsed=json.loads(input) if isinstance(input, str) else input
        except ValueError:
            raise api.errors.BadRequest("input ist kein gültiges JSON")
        if not isinstance(parsed, dict):
            raise api.errors.BadRequest("input muss ein JSON-Objekt sein")

    minimum=entry.get('min_interval_minutes')
    if not _empty(minimum):
        try:
            minimum=int(minimum)
        except (TypeError, ValueError):
            raise api.errors.BadRequest("min_interval_minutes muss eine Zahl sein")
    if str(action).strip()==AGENT_ACTION:
        minimum=max(minimum if not _empty(minimum) else 0, _agent_minimum(api))
    if not _empty(minimum):
        interval=api_lib_cron.min_interval_minutes(cron)
        if minimum>0 and interval!=None and interval<minimum:
            raise api.errors.BadRequest(
                f"Abstand des Zeitplans ({interval} Minuten) kleiner als min_interval_minutes ({minimum})")

    return cron


def _set_times(api, data, cron):
    tz=api_lib_cron.instance_timezone(api)
    now=api_lib_cron.now(tz)
    try:
        location=api_lib_cron.location(api, cron)
        last_run=api_lib_cron.prev(cron, now, location)
        next_run=api_lib_cron.next(cron, now, location)
    except ValueError as err:
        # sun event: location not set or without sunrise/sunset
        raise api.errors.BadRequest(f"Termin für {cron} nicht berechenbar: {err}")
    _set(data, 'last_run_on', api_lib_cron.to_db(last_run))
    _set(data, 'next_run_on', api_lib_cron.to_db(next_run))


def _switched_on(data):
    value=_value(data, 'is_enabled')
    return value!=None and str(value).strip()=="-1"


#
# A schedule that is switched on does not run at once either, e.g. an inactive
# example from basedata.sql (last_run_on empty) or one that was off for days:
# last_run_on/next_run_on are set from now, as on insert. Only rows that were off
# count, and only if they share one cron expression (the values apply to all rows).
#
def _times_on_enable(api, data, ids):
    if not ids:
        return
    crons=set()
    for id in ids:
        row=_read(api, id)
        if row==None or str(row.get('is_enabled'))=="-1":
            continue
        crons.add(row.get('cron'))
    if len(crons)==1:
        cron=crons.pop()
        if api_lib_cron.is_valid(cron):
            _set_times(api, data, cron)


def execute(context, plugin_context, params, api):
    data=params['data']
    trigger=plugin_context['trigger']

    if trigger=="insert":
        entry={name: _value(data, name) for name in CHECKED}
        cron=_validate(api, entry)
        _set(data, 'cron', cron)
        if _empty(_value(data, 'owner_id')) or not api.permission.is_admin():
            _set(data, 'owner_id', context.get_user_id())
        _set_times(api, data, cron)
        return

    if trigger!="update":
        return

    if 'owner_id' in data and not api.permission.is_admin():
        raise api.errors.NotAllowed("owner_id darf nur ein Administrator ändern")

    if 'cron' not in data and _switched_on(data):
        _times_on_enable(api, data, params.get('affected_record_ids'))

    if not any(name in data for name in CHECKED):
        return

    ids=params.get('affected_record_ids')
    if ids==None:
        raise api.errors.BadRequest("Zu viele Zeitpläne in einer Änderung")

    for id in ids:
        row=_read(api, id)
        if row==None:
            continue
        entry={name: (_value(data, name) if name in data else row.get(name)) for name in CHECKED}
        cron=_validate(api, entry)

    if 'cron' in data and ids!=[]:
        _set(data, 'cron', cron)
        _set_times(api, data, cron)
