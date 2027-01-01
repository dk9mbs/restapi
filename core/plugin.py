import importlib
import inspect
import threading
import uuid
import time
import json
import datetime

from core import log
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.database import Recordset
from core.exceptions import ActionNotRegistered, RestApiBadRequest, RestApiNotAllowed, RestApiNotFound

from core.jsontools import json_serial

logger=log.create_logger(__name__)

# reserved key in params['output'] of an action with async handlers (docs/process-result.md, 4)
ASYNC_KEY="$async"

# errors whose text the caller of an async action may see (public_error_text, docs/process-result.md, 7)
PUBLIC_ERRORS=(RestApiBadRequest, RestApiNotAllowed, RestApiNotFound)
PUBLIC_ERROR_MAX_LEN=1000

#
# True if execute() can be called with four positional arguments
# (context, plugin_context, params, api): new form. Otherwise old form
# with three arguments (see docs/plugin-api.md, 4.2).
#
def is_new_form(fn):
    try:
        inspect.signature(fn).bind(None, None, None, None)
    except (TypeError, ValueError):
        return False

    return True

#
# Calls the plugin function in the old or in the new form.
# context is the real context the plugin runs with.
#
def call_plugin(fn, context, plugin_context, params):
    if not is_new_form(fn):
        return fn(context, plugin_context, params)

    proxy=ContextProxy(context)
    api=Plugin.create_api(context, proxy, plugin_context, fn.__module__)
    return fn(proxy, plugin_context, params, api)

#
# Context of the user with this id, for runs as the caller (docs/ai-agent.md, 4.8.3).
# A missing or disabled user raises RestApiNotAllowed: there is no fallback to system.
#
def login_user(user_id):
    credentials=AppInfo.user_credentials_by_id(user_id)
    session_id=None
    if credentials!=None:
        session_id=AppInfo.login(credentials['username'], credentials['password'])
    if session_id==None:
        raise RestApiNotAllowed(f"user {user_id} not found or disabled")
    return AppInfo.create_context(session_id)

#
# Ends a context of login_user: commit (or rollback) and log off
#
def logoff_user(context, rollback=False):
    if rollback:
        context.close(rollback=True)
    else:
        AppInfo.save_context(context, True)
    AppInfo.logoff(context)

class SyncWrapper(object):
    def __init__(self,fn, context, plugin_context, params, config):
        super().__init__()
        self._fn=fn
        self._context=context
        self._plugin_context=plugin_context
        self._params=params
        self._config=config

    def setDaemon(self, value):
        pass

    def start(self):
        connection=self._context.get_connection()
        cursor=connection.cursor()
        status_id=10

        try:
            call_plugin(self._fn, self._context, self._plugin_context, self._params)
        except Exception as err:
            logger.exception(f"Exception: {err}")
            self._plugin_context['response']['error_text']=str(err)
            status_id=20

            # only in sync implemented. After test it can be implemented into the async part of code
            if self._config.get_value('raise_exception', False)==True:
                # end status first: with is_single_instance the handler would stay RUNNING for ever
                ProcessTools.set_process_status(self._context,self._plugin_context,status_id)
                raise err

        ProcessTools.set_process_status(self._context,self._plugin_context,status_id)

        return status_id

    #
    # True if the plugin asked to cancel the statement.
    # A plugin that failed with an exception cannot cancel.
    #
    @staticmethod
    def is_cancelled(plugin_context, status_id):
        if status_id!=10:
            return False

        return plugin_context.get('cancel', False)==True or plugin_context['response'].get('cancel', False)==True


class AsyncWrapper(threading.Thread):
    def __init__(self,fn, context, plugin_context, params, config):
        super().__init__()
        self._fn=fn
        self._origin__context=context
        self._plugin_context=plugin_context
        self._params=params
        self._config=config
        # caller of the run, read here in the thread of the caller
        self._caller_user_id=ProcessTools._caller_user_id(context, plugin_context)
        credentials=AppInfo.system_credentials()
        session_id=AppInfo.login(credentials['username'],credentials['password'])
        self._context=AppInfo.create_context(session_id)

    #
    # run_as_caller=-1 at the handler: the plugin runs as the caller of the action
    # (api_process_log.user_id) instead of system (docs/ai-agent.md, 4.8.3).
    # Without a caller or with a disabled caller the run fails.
    #
    def _run_as_caller(self):
        return self._plugin_context.get('run_as_caller', 0)==-1 and self._plugin_context['trigger']=="execute"

    def _caller_context(self):
        if self._caller_user_id==None:
            raise RestApiNotAllowed("run_as_caller: the run has no caller")
        return login_user(self._caller_user_id)

    def run(self):
        status_id=10
        public_error_text=None

        try:
            try:
                if not self._run_as_caller():
                    call_plugin(self._fn, self._context, self._plugin_context, self._params)
                else:
                    caller_context=self._caller_context()
                    try:
                        call_plugin(self._fn, caller_context, self._plugin_context, self._params)
                    except Exception:
                        logoff_user(caller_context, rollback=True)
                        raise
                    logoff_user(caller_context)
            except Exception as err:
                logger.exception(f"Exception: {err}")
                self._plugin_context['response']['error_text']=str(err)
                status_id=20
                if isinstance(err, PUBLIC_ERRORS):
                    public_error_text=str(err)
                # the thread has no caller that could get the exception (raise_exception):
                # write the end status instead (docs/process-result.md, 5.1)

            # status and result in one statement: a caller never sees the end status without result
            if self._plugin_context['trigger']=="execute":
                output=self._params.get('output', None) if isinstance(self._params, dict) else None
                ProcessTools.set_process_status(self._context,self._plugin_context,status_id,
                    result=ProcessTools.process_result(output, public_error_text))
            else:
                ProcessTools.set_process_status(self._context,self._plugin_context,status_id)
        finally:
            AppInfo.save_context(self._context, True)
            AppInfo.logoff(self._context)


class Config():
    def __init__(self, module):
        self._module=module
        self._config={}

        try:
            self._config=self._module.config()
        except Exception as err:
            self._config={}

    def get_value(self, key, default_value=''):
        if key in self._config:
            return self._config[key]

        return default_value


class Plugin:
    # class of the plugin facade (services/plugin_api.py), set once at start
    _api_class=None

    #
    # core must not import services, so every entry point that runs plugins
    # registers the facade class after AppInfo.init(): Plugin.register_api(PluginApi)
    #
    @classmethod
    def register_api(cls, api_class):
        cls._api_class=api_class

    #
    # True if an entry point registered the facade class (register_api)
    #
    @classmethod
    def is_api_registered(cls):
        return cls._api_class!=None

    #
    # A new facade object for one plugin run. context is the real context
    # the plugin runs with, proxy the ContextProxy the plugin gets.
    #
    @classmethod
    def create_api(cls, context, proxy, plugin_context, module_name):
        if cls._api_class==None:
            raise Exception("plugin api not registered, call Plugin.register_api(PluginApi)")
        return cls._api_class(context, proxy, plugin_context, module_name)

    #
    # Runs an action: first all before plugins, then all after plugins,
    # with the same params. Returns params['output'].
    # Raises ActionNotRegistered if no plugin is registered for the action.
    # caller_user_id: user stored as caller (api_process_log.user_id) of the
    # async runs instead of the user of the context, e.g. owner_id of a
    # schedule (docs/core-ai-preparation.md, 5).
    #
    # If caller_user_id is another user than the one of the context, the action runs
    # in a context of this user, with its rights (docs/ai-agent.md, 4.8.3). Writes of
    # that context are committed when the action ends, rolled back on an exception.
    #
    @staticmethod
    def execute_action(context, action, input, caller_user_id=None):
        if caller_user_id!=None and str(caller_user_id)!=str(context.get_user_id()):
            caller_context=login_user(caller_user_id)
            try:
                output=Plugin._execute_action(caller_context, action, input, caller_user_id)
            except Exception:
                logoff_user(caller_context, rollback=True)
                raise
            logoff_user(caller_context)
            return output

        return Plugin._execute_action(context, action, input, caller_user_id)

    @staticmethod
    def _execute_action(context, action, input, caller_user_id=None):
        handler=Plugin(context, action, "execute", caller_user_id=caller_user_id)
        if not handler.has_plugins():
            raise ActionNotRegistered(action)

        params={"input": input, "output": {}}
        cancelled=handler.execute('before', params)
        if not cancelled:
            handler.execute('after', params)

        # job ids of the async handlers (queue and thread), docs/process-result.md, 4
        async_runs=handler.get_async_runs()
        if async_runs!=[] and isinstance(params['output'], dict):
            params['output'][ASYNC_KEY]=async_runs

        return params['output']

    def __init__(self,context, publisher, trigger, process_id=None, caller_user_id=None):
        self._context=context
        self._caller_user_id=caller_user_id
        self._publisher=publisher
        self._trigger=trigger
        self._process_id=process_id
        self._plugins=[]
        self._async_runs=[]
        self.read()

    def read(self):
        if self._process_id==None:
            sql=f"""
            select p.plugin_module_name,p.type,
                p.run_async,p.id,p.run_async,p.config,
                null AS process_id, p.run_queue, p.inline_code,p.is_single_instance,
                p.run_as_caller, null AS log_user_id
                from api_event_handler p
                WHERE
                p.publisher=%s AND p.event=%s AND p.is_enabled=-1
                AND (p.is_single_instance=0 OR (p.is_single_instance=-1 AND p.status_id='WAITING'))
                ORDER BY sorting,id
            """
            params=[self._publisher, self._trigger]
        else:
            sql=f"""
            select p.plugin_module_name,p.type,
                p.run_async,p.id,p.run_async,p.config,
                l.id AS process_id, 0 AS run_queue, p.inline_code,p.is_single_instance,
                p.run_as_caller, l.user_id AS log_user_id
                from api_event_handler p
                INNER JOIN api_process_log l ON p.id=l.event_handler_id
                WHERE
                l.id=%s AND p.is_enabled=-1
                AND (p.is_single_instance=0 OR (p.is_single_instance=-1 AND p.status_id='WAITING'))
                ORDER BY sorting,p.id
            """
            params=[self._process_id]

        connection=self._context.get_connection()
        cursor=connection.cursor()
        cursor.execute(sql,params)
        plugins=cursor.fetchall()
        self._plugins=plugins

    #
    # Returns True if at least one enabled plugin (before or after) is registered
    #
    def has_plugins(self):
        return len(self._plugins)>0

    #
    # The enabled plugins (rows of api_event_handler) of publisher and trigger
    #
    def get_plugins(self):
        return list(self._plugins)

    #
    # Async handlers started or queued by execute() (not in the timer service, which
    # runs an existing entry): [{"process_id", "handler", "mode": "queue"|"thread"}]
    #
    def get_async_runs(self):
        return list(self._async_runs)

    #
    # Returns True if a sync plugin of this type set plugin_context['cancel']
    # (or plugin_context['response']['cancel']). All plugins run to the end first.
    # Async and queued plugins cannot cancel.
    #
    # continue_on_error=True (timer service): a handler that fails (module not found,
    # exception of a sync plugin with raise_exception) is logged and the next handler
    # runs. Default False: the exception goes to the caller, e.g. a failing validation
    # plugin stops the insert.
    #
    def execute(self, type, params, continue_on_error=False):
        #logger.info(f"Execute plugin: {self._publisher} {self._trigger} {type}")
        cancelled=False

        for p in self._plugins:
            if p['type']!=type:
                continue

            try:
                if self._run_handler(p, type, params):
                    cancelled=True
            except Exception as err:
                if not continue_on_error:
                    raise
                logger.exception(f"handler {p['id']} ({p['plugin_module_name']}) of {self._publisher}/{self._trigger} failed: {err}")

        return cancelled

    def _run_handler(self, p, type, params):
        cancelled=False
        plugin_context=ProcessTools.create_context(publisher=self._publisher, trigger=self._trigger,
                        type=type, event_handler_id=p['id'], run_async=p['run_async'],
                        plugin_config=p['config'], process_id=p['process_id'],
                        inline_code=p['inline_code'],is_single_instance=p['is_single_instance'])
        if self._caller_user_id!=None:
            plugin_context['caller_user_id']=self._caller_user_id
        # a queued run (timer service): the caller stored with the entry
        if p['log_user_id']!=None:
            plugin_context['caller_user_id']=p['log_user_id']
        plugin_context['run_as_caller']=p['run_as_caller']

        mod=importlib.import_module(p['plugin_module_name'])
        config=Config(mod)

        ProcessTools.create_process(self._context,plugin_context,params)

        if p['run_async']==0:
            task=SyncWrapper(mod.execute, self._context, plugin_context, params, config)
            task.setDaemon(False)
            status_id=task.start()

            if SyncWrapper.is_cancelled(plugin_context, status_id):
                cancelled=True
        else:
            if self._process_id==None:
                self._async_runs.append({"process_id": plugin_context['process_id'],
                    "handler": p['plugin_module_name'],
                    "mode": "queue" if p['run_queue']==-1 else "thread"})

            if p['run_queue']==0:
                task=AsyncWrapper(mod.execute, self._context, plugin_context, params, config)
                task.setDaemon(False)
                task.start()

        return cancelled



class ProcessTools(object):
    #
    # Set a user defined status text.
    # Uses an own short connection, so the transaction of the plugin run
    # is not committed and the text is visible at once.
    #
    @staticmethod
    def set_process_status_info(context, plugin_context, status_info):
        connection=AppInfo.create_connection()
        try:
            cursor=connection.cursor()
            sql=f"""UPDATE api_process_log SET status_info=%s WHERE id=%s"""
            cursor.execute(sql,[status_info, plugin_context['process_id']])
            connection.commit()
            cursor.close()
        finally:
            connection.close()

    #
    # Transcript of an agent run (api_process_log.ai_transcript, docs/ai-agent.md, 4.10):
    # data (dict or list) as json, None clears it. Written after every round, so
    # an own short connection like set_process_status_info: visible at once and
    # kept when the plugin run is rolled back.
    #
    @staticmethod
    def set_process_transcript(context, plugin_context, data):
        value=json.dumps(data, default=json_serial) if data!=None else None
        connection=AppInfo.create_connection()
        try:
            cursor=connection.cursor()
            sql=f"""UPDATE api_process_log SET ai_transcript=%s WHERE id=%s"""
            cursor.execute(sql,[value, plugin_context['process_id']])
            connection.commit()
            cursor.close()
        finally:
            connection.close()

    #
    # Caller of an async action (user_id in api_process_log), None otherwise.
    # Only known here: the timer service and AsyncWrapper run as system.
    #
    @staticmethod
    def _caller_user_id(context, plugin_context):
        if plugin_context['run_async']==0 or plugin_context['trigger']!="execute":
            return None
        if plugin_context.get('caller_user_id', None)!=None:
            return plugin_context['caller_user_id']
        try:
            return context.get_user_id()
        except Exception:
            return None

    @staticmethod
    def create_process(context, plugin_context, params):
        connection=context.get_connection()
        cursor=connection.cursor()
        sql=f"""INSERT INTO api_process_log (id,request_msg,event_handler_id,run_async,config,user_id)
        VALUES (%s,%s,%s,%s,%s,%s)
        ON DUPLICATE KEY UPDATE status_id=status_id, retries=retries+1;
        """
        cursor.execute(sql,[plugin_context['process_id'],
                    json.dumps(params, default=json_serial), plugin_context['event_handler_id'],
                    plugin_context['run_async'], str(plugin_context['config']),
                    ProcessTools._caller_user_id(context, plugin_context)
                ])
        connection.commit()

        if plugin_context['is_single_instance']==0:
            sql=f"""UPDATE api_event_handler SET status_id=%s WHERE id=%s"""
            cursor.execute(sql,["WAITING", plugin_context['event_handler_id']])
        else:
            sql=f"""UPDATE api_event_handler SET status_id=%s WHERE id=%s"""
            cursor.execute(sql,["RUNNING", plugin_context['event_handler_id']])

        connection.commit()
        cursor.close()

    #
    # End status of a plugin run. result: (output_msg, public_error_text) of an async
    # action (process_result), written in the same statement as the status.
    #
    @staticmethod
    def set_process_status(context,plugin_context, status_id, result=None):
        connection=context.get_connection()
        cursor=connection.cursor()

        if str(plugin_context['response']['status_code'])!="0" and str(plugin_context['response']['status_code'])!="200":
            status_id=20

        values=[plugin_context['response']['status_code'],plugin_context['response']['payload'],
                status_id,plugin_context['response']['error_text'],datetime.datetime.now()]
        result_sql=""
        if result!=None:
            result_sql=",output_msg=%s,public_error_text=%s"
            values.extend(result)

        sql=f"""UPDATE api_process_log
        SET response_code=%s,response_msg=%s,status_id=%s,error_text=%s,response_on=NOW(),last_retry_on=%s{result_sql}
        WHERE id=%s"""
        cursor.execute(sql,values+[plugin_context['process_id']])

        connection.commit()
        
        if status_id>=10:
            sql=f"""UPDATE api_event_handler SET status_id=%s WHERE id=%s"""
            cursor.execute(sql,["WAITING", plugin_context['event_handler_id']])

        connection.commit()
        cursor.close()

    #
    # Result of an async action run for api_process_get_result (docs/process-result.md, 5.1):
    # (output_msg, public_error_text) for set_process_status. output_msg is params['output']
    # without the reserved key $async as json.
    #
    @staticmethod
    def process_result(output, public_error_text=None):
        if isinstance(output, dict):
            output={k: v for k, v in output.items() if k!=ASYNC_KEY}

        if public_error_text!=None:
            public_error_text=public_error_text[:PUBLIC_ERROR_MAX_LEN]

        return (json.dumps(output, default=json_serial) if output!=None else None, public_error_text)

    @staticmethod
    def create_context(publisher, trigger, type, event_handler_id, run_async, plugin_config, process_id, inline_code,is_single_instance, **kwargs):
        if process_id==None:
            process_id=str(uuid.uuid4())

        response={}
        response['status_code']="0"
        response['payload']=None
        response['error_text']=None
        response['cancel']=False

        config={}
        if not plugin_config==None and not plugin_config=="":
            config=json.loads(plugin_config)

        return {"publisher":publisher,
                "trigger":trigger,
                "type":type,
                "process_id":process_id,
                "cancel":False,
                "event_handler_id": event_handler_id,
                "run_async": run_async,
                "config": config,
                "created_on": datetime.datetime.now(),
                "response": response,
                "inline_code": inline_code,
                "is_single_instance": is_single_instance }





