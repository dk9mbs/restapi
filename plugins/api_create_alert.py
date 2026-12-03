import datetime

from shared.model import api_activity

def _validate(params):
    if 'input' not in params:
        return False
    if 'subject' not in params['input']:
        return False
    if 'msg_text' not in params['input']:
        return False
    if 'tag' not in params['input']:
        return False
    if 'status_id' not in params['input']:
        return False

    return True

#
# Legt einen Alarm (Aktivität mit type_id 4) mit diesem Tag und Status an
# oder aktualisiert msg_text eines vorhandenen. Gibt die id zurück.
#
def _create_alert_if_not_exists(api, subject, msg_text, tag, status_id):
    activity=api.db.objects(api_activity).select().where(api_activity.tag==tag) \
        .where(api_activity.status_id==status_id).to_entity()

    if activity==None:
        activity=api_activity()
        activity.tag.value=tag
        activity.status_id.value=status_id
        activity.subject.value=subject
        activity.msg_text.value=msg_text
        activity.type_id.value=4
        activity.due_date.value=datetime.datetime.now()
        return api.db.insert(activity)

    activity.msg_text.value=msg_text
    api.db.update(activity)
    return activity.id.value

def config():
      return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params {params}")
        raise Exception(f"Missings params {params}")
        
    subject=params['input']['subject']
    msg_text=params['input']['msg_text']
    tag=params['input']['tag']
    status_id=params['input']['status_id']

    id=_create_alert_if_not_exists(api,subject,msg_text,tag,status_id)

    params['output']['id']=id
