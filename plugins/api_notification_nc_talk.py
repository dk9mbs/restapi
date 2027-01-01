#
# Sends the open notifications of channel nc_talk (api_notification) to a
# Nextcloud Talk room (docs/notification.md).
# api_event_handler: publisher=$timer_every_minute, event=execute, type=after,
# run_async=-1 (own thread), is_single_instance=-1 (no second run while one runs)
#
# Open: channel_id='nc_talk', status_id not 'sent', fewer than max_attempts attempts,
# oldest first, at most MAX_PER_RUN per run. Every message is written back at once
# (status_id, attempts, last_error, sent_on) and committed, so a message is not sent
# twice when the run ends early.
#
# Access in api_setting notification.nc_talk.*: url, username, app_password (an app
# password, not the normal one), room_token, max_attempts (default 5).
# Without url, username, app_password or room_token the plugin does nothing.
#
import datetime
import xml.etree.ElementTree as ET

import requests

CHANNEL='nc_talk'
CHAT_PATH="/ocs/v2.php/apps/spreed/api/v1/chat/{token}"
DEFAULT_MAX_ATTEMPTS=5
MAX_PER_RUN=20
TIMEOUT_SEC=10
MAX_ERROR_LEN=250

def config():
    return {"raise_exception": False}

def _settings(api):
    def value(name, default=''):
        return str(api.setting.get_value(f"notification.{CHANNEL}.{name}", default) or '').strip()

    settings={name: value(name) for name in ('url', 'username', 'app_password', 'room_token')}
    url=settings['url'].rstrip('/')
    if url and not url.startswith(("http://", "https://")):
        url=f"https://{url}"
    settings['url']=url

    try:
        settings['max_attempts']=max(1, int(value('max_attempts', DEFAULT_MAX_ATTEMPTS)))
    except ValueError:
        settings['max_attempts']=DEFAULT_MAX_ATTEMPTS
    return settings

def _complete(settings):
    return all(settings[name] for name in ('url', 'username', 'app_password', 'room_token'))

def _open_notifications(api, max_attempts):
    root=ET.Element('restapi', {'type': 'select', 'limit': str(MAX_PER_RUN), 'offset': '0'})
    ET.SubElement(root, 'table', {'name': 'api_notification', 'alias': 'n'})
    select=ET.SubElement(root, 'select')
    for field in ('id', 'message', 'attempts'):
        ET.SubElement(select, 'field', {'name': field, 'table_alias': 'n'})
    flt=ET.SubElement(root, 'filter', {'type': 'and'})
    ET.SubElement(flt, 'condition', {'field': 'channel_id', 'alias': 'n', 'value': CHANNEL, 'operator': 'eq'})
    ET.SubElement(flt, 'condition', {'field': 'status_id', 'alias': 'n', 'value': 'sent', 'operator': 'neq'})
    ET.SubElement(flt, 'condition', {'field': 'attempts', 'alias': 'n', 'value': str(max_attempts-1), 'operator': 'leq'})
    order=ET.SubElement(root, 'orderby')
    ET.SubElement(order, 'field', {'name': 'id', 'alias': 'n', 'sort': 'ASC'})

    rs=api.db.fetchxml(ET.tostring(root, encoding='unicode'), run_as_system=True)
    try:
        rows=rs.get_result() or []
    finally:
        rs.close()
    return [rows] if isinstance(rows, dict) else rows

#
# Sends one message. Returns (ok, error text). JSON body: only then the Talk app
# shows a push notification on the phone.
#
def send(settings, text):
    url=settings['url']+CHAT_PATH.format(token=settings['room_token'])
    try:
        response=requests.post(url, auth=(settings['username'], settings['app_password']),
            headers={"OCS-APIRequest": "true", "Accept": "application/json", "Content-Type": "application/json"},
            json={"message": text}, timeout=TIMEOUT_SEC)
    except requests.exceptions.RequestException as err:
        return False, f"Nextcloud Talk nicht erreichbar: {err}"

    if response.status_code in (200, 201):
        return True, None
    return False, f"Nextcloud Talk antwortete mit Status {response.status_code}: {response.text}"

def _save(api, id, data):
    rs=api.db.by_alias('api_notification', id=id, type='update', run_as_system=True, data=data)
    rs.close()
    api.db.commit()

def execute(context, plugin_context, params, api):
    settings=_settings(api)
    if not _complete(settings):
        return

    sent=failed=0
    for row in _open_notifications(api, settings['max_attempts']):
        attempts=int(row.get('attempts') or 0)+1
        ok, error=send(settings, str(row.get('message') or ''))
        if ok:
            sent+=1
            _save(api, row['id'], {"status_id": "sent", "attempts": attempts, "last_error": None,
                "sent_on": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
        else:
            failed+=1
            _save(api, row['id'], {"status_id": "failed", "attempts": attempts, "last_error": error[:MAX_ERROR_LEN]})
            api.log.warning(f"notification {row['id']}: not sent (attempt {attempts}/{settings['max_attempts']}): {error}")

    if sent or failed:
        api.log.info(f"nc_talk: {sent} sent, {failed} failed")
