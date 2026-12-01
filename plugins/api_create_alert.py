import datetime

from core import log
from shared.model import api_activity

logger=log.create_logger(__name__)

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
def _create_alert_if_not_exists(context, subject, msg_text, tag, status_id):
    activity=api_activity.objects(context).select().where(api_activity.tag==tag) \
        .where(api_activity.status_id==status_id).to_entity()

    if activity==None:
        activity=api_activity()
        activity.tag.value=tag
        activity.status_id.value=status_id
        activity.subject.value=subject
        activity.msg_text.value=msg_text
        activity.type_id.value=4
        activity.due_date.value=datetime.datetime.now()
        return activity.insert(context)

    activity.msg_text.value=msg_text
    activity.update(context)
    return activity.id.value

def config():
      return {"raise_exception": True}

def execute(context, plugin_context, params):
    if not _validate(params):
        logger.warning(f"Missings params {params}")
        raise Exception(f"Missings params {params}")
        
    subject=params['input']['subject']
    msg_text=params['input']['msg_text']
    tag=params['input']['tag']
    status_id=params['input']['status_id']

    id=_create_alert_if_not_exists(context,subject,msg_text,tag,status_id)

    params['output']['id']=id
