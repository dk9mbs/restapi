#
# Scheduler for api_schedule (docs/core-ai-preparation.md, 5; docs/ai-agent.md, 4.8.4).
# api_event_handler: publisher=$timer_every_minute, event=execute, type=after,
# run_async=0, is_single_instance=-1
#
# An entry is due if last_run_on is empty or older than the latest date of its
# cron expression or sun event ($sunrise, $sunset). Several missed dates give one run. last_run_on/next_run_on
# are written before the action runs, so a failing action is not repeated.
# A one-time schedule (run_once=-1) is switched off in the same update
# (is_enabled=0, next_run_on empty): it runs at its next date only.
#
import json
import xml.etree.ElementTree as ET

import api_lib_cron


def _now(tz):
    return api_lib_cron.now(tz)


def _active_schedules(api):
    root=ET.Element('restapi', {'type': 'select'})
    ET.SubElement(root, 'table', {'name': 'api_schedule', 'alias': 's'})
    select=ET.SubElement(root, 'select')
    for field in ('id', 'name', 'cron', 'action', 'input', 'owner_id', 'run_once', 'last_run_on'):
        ET.SubElement(select, 'field', {'name': field, 'table_alias': 's'})
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    ET.SubElement(flt, 'condition', {'field': 'is_enabled', 'value': '-1', 'operator': 'eq'})
    order=ET.SubElement(root, 'orderby')
    ET.SubElement(order, 'field', {'name': 'id', 'alias': 's', 'sort': 'ASC'})

    rs=api.db.fetchxml(ET.tostring(root, encoding='unicode'), run_as_system=True)
    try:
        return rs.get_result() or []
    finally:
        rs.close()


def _run_once(entry):
    return str(entry.get('run_once')).strip()=="-1"


def _mark_scheduled(api, id, due, next_run, once=False):
    data={"last_run_on": due, "next_run_on": next_run}
    if once:
        data.update({"next_run_on": None, "is_enabled": 0})
    rs=api.db.by_alias('api_schedule', id=id, type='update', run_as_system=True, data=data)
    rs.close()


def _run(api, entry, now):
    location=api_lib_cron.location(api, entry['cron'])
    due=api_lib_cron.to_db(api_lib_cron.prev(entry['cron'], now, location))
    last=api_lib_cron.from_db(entry['last_run_on'])
    if last!=None and last>=due:
        return False

    once=_run_once(entry)
    next_run=None if once else api_lib_cron.to_db(api_lib_cron.next(entry['cron'], now, location))
    _mark_scheduled(api, entry['id'], due, next_run, once)

    input=json.loads(entry['input']) if entry['input'] not in (None, '') else {}
    input['scheduled_for']=due.isoformat()
    owner=entry['owner_id'] if entry['owner_id'] not in (None, '') else None
    api.action.call_on_behalf(entry['action'], input, owner)
    return True


def execute(context, plugin_context, params, api):
    tz=api_lib_cron.instance_timezone(api)
    now=_now(tz)

    for entry in _active_schedules(api):
        try:
            if _run(api, entry, now):
                api.log.info(f"schedule {entry['name']}: started {entry['action']}")
        except Exception as err:
            api.log.exception(f"schedule {entry['name']} ({entry['action']}): {err}")
