"""
Facade for plugins of the new form: execute(context, plugin_context, params, api).

One PluginApi object belongs to exactly one plugin run. It holds the real
context and passes it to core and services, the plugin only sees the
ContextProxy (api.context). Specification: docs/plugin-api.md.

Every public function is part of the interface for plugins in other
repositories: test/test_plugin_api_unit.py (EXPECTED_API) fails on any change.
"""
import hashlib
import importlib
import json
import os
import threading

import jsonschema

from core import log
from core import exceptions
from core.appinfo import AppInfo
from core.fetchxmlparser import FetchXmlParser, escape_xml_value
from core.fetchsqlparser import FetchSqlParser
from core.file import File
from core.file_system_tools import get_file_content
from core.jinjaenv import JinjaEnvironment
from core.jsontools import json_serial, merge
from core.meta import read_table_meta, read_table_field_meta, read_all_table_meta
from core.permission import Permission
from core.plugin import Plugin, ProcessTools, Config
from core.setting import Setting
from core.xml_reader import XmlReader
from services.action_endpoint import ActionEndpoint, REQUEST_FILES_KEY
from services.ai_client import ClaudeClient
from services.database import DatabaseServices
from services.fetchxml import build_fetchxml_by_alias, build_fetchxml_lookup
from services.jinjatemplate import JinjaTemplate
from services.mqtt_client import MqttClient
from services.table_info import TableInfo

logger=log.create_logger(__name__)

# settings only administrators may read through api.setting
SECRET_SETTINGS=['ai.api_key', 'notification.nc_talk.app_password']

# context files of api.ai.context('fs:...'): folder ai/ of the restapi
AI_ROOT=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ai')
AI_CONTEXT_EXTENSIONS=['.md', '.txt']

# fetch modes a plugin may use: 0 all rows as list, 1 one row (dict or None)
ALLOWED_FETCH_MODES=[0, 1]

def _check_fetch_mode(fetch_mode):
    if fetch_mode not in ALLOWED_FETCH_MODES:
        raise exceptions.WrongFetchMode(f"fetch_mode {fetch_mode} not allowed in plugins, use 0 or 1")


class _Db:
    def __init__(self, context):
        self._context=context

    def fetchxml(self, xml, run_as_system=False, fetch_mode=0, page=0, page_size=0):
        _check_fetch_mode(fetch_mode)
        parser=FetchXmlParser(xml, self._context, page, page_size)
        return DatabaseServices.exec(parser, self._context, run_as_system=run_as_system, fetch_mode=fetch_mode)

    def fetchsql(self, sql, run_as_system=False, fetch_mode=0, page=0, page_size=0):
        _check_fetch_mode(fetch_mode)
        parser=FetchSqlParser(sql, self._context, page, page_size)
        return DatabaseServices.exec(parser, self._context, run_as_system=run_as_system, fetch_mode=fetch_mode)

    def by_alias(self, alias, id=None, data=None, type="select", run_as_system=False, fetch_mode=0, **kwargs):
        _check_fetch_mode(fetch_mode)
        xml=build_fetchxml_by_alias(self._context, alias, id=id, data=data, type=type, **kwargs)
        return self.fetchxml(xml, run_as_system=run_as_system, fetch_mode=fetch_mode)

    def lookup(self, alias, filter_field_name=None, filter_value=None, fields_select=[], run_as_system=False, fetch_mode=0, **kwargs):
        _check_fetch_mode(fetch_mode)
        xml=build_fetchxml_lookup(self._context, alias, filter_field_name=filter_field_name,
            filter_value=filter_value, fields_select=list(fields_select), **kwargs)
        return self.fetchxml(xml, run_as_system=run_as_system, fetch_mode=fetch_mode)

    def build_by_alias(self, alias, id=None, data=None, type="select", **kwargs):
        return build_fetchxml_by_alias(self._context, alias, id=id, data=data, type=type, **kwargs)

    def escape(self, value):
        return escape_xml_value(value)

    def objects(self, model):
        return model.objects(self._context)

    def insert(self, entity):
        return entity.insert(self._context)

    def update(self, entity):
        return entity.update(self._context)

    def commit(self):
        self._context.commit()


class _Setting:
    def __init__(self, context):
        self._context=context

    def get_value(self, name, default_value=''):
        if name in SECRET_SETTINGS and not Permission().is_admin(self._context, self._context.get_username()):
            raise exceptions.RestApiNotAllowed(f"setting {name} only for administrators")
        return Setting.get_value(self._context, name, default_value)


class _Meta:
    def __init__(self, context):
        self._context=context

    def table(self, alias=None, table_name=None, table_id=None):
        return read_table_meta(self._context, alias=alias, table_name=table_name, table_id=table_id)

    def fields(self, table_alias=None, table_id=None):
        return read_table_field_meta(self._context, table_alias=table_alias, table_id=table_id)

    def all_tables(self):
        return read_all_table_meta(self._context)

    def table_info(self, table_name=None, table_alias=None, table_id=None):
        return TableInfo(self._context, table_name=table_name, table_alias=table_alias, table_id=table_id)


class _Permission:
    def __init__(self, context):
        self._context=context

    def _username(self, username):
        if username==None:
            return self._context.get_username()
        return username

    def is_admin(self, username=None):
        return Permission().is_admin(self._context, self._username(username))

    def table_permissions(self, username=None):
        return Permission().read_table_permissions(self._context, self._username(username))

    def validate(self, mode, table, username=None):
        return Permission().validate(self._context, mode, self._username(username), table)


class _Action:
    def __init__(self, context):
        self._context=context

    def call(self, name, input, required=True):
        try:
            return Plugin.execute_action(self._context, name, input)
        except exceptions.ActionNotRegistered as err:
            # only the called action may be missing, not one further down the chain
            if not required and err.action==name:
                return None
            raise

    #
    # Like call, but the action runs as the user user_id, with its rights, and async
    # runs store user_id as their caller (api_process_log.user_id), so this user can
    # read the result with api_process_get_result (docs/ai-agent.md, 4.8.3). A missing
    # or disabled user raises NotAllowed. Only for administrators (e.g. system in the
    # timer service, api_scheduler with owner_id of a schedule), otherwise NotAllowed.
    #
    def call_on_behalf(self, name, input, user_id, required=True):
        if not Permission().is_admin(self._context, self._context.get_username()):
            raise exceptions.RestApiNotAllowed("call_on_behalf only for administrators")
        try:
            return Plugin.execute_action(self._context, name, input, caller_user_id=user_id)
        except exceptions.ActionNotRegistered as err:
            if not required and err.action==name:
                return None
            raise


class _Process:
    def __init__(self, context, plugin_context):
        self._context=context
        self._plugin_context=plugin_context

    def set_status_info(self, text):
        ProcessTools.set_process_status_info(self._context, self._plugin_context, text)

    def cancel(self):
        self._plugin_context['cancel']=True

    #
    # Transcript of an agent run (api_process_log.ai_transcript, docs/ai-agent.md, 4.10):
    # replaces the whole transcript (dict or list as JSON, None clears it). Written at
    # once with an own connection, kept when the run fails.
    #
    def set_transcript(self, data):
        ProcessTools.set_process_transcript(self._context, self._plugin_context, data)


class _File:
    def __init__(self, context):
        self._context=context

    def read(self, remote_path):
        return File().read_file(self._context, remote_path)

    def create(self, file, remote_path, **args):
        return File().create_file(self._context, file, remote_path, **args)

    def update(self, file, remote_path, **args):
        return File().update_file(self._context, file, remote_path, **args)

    def exists(self, remote_path):
        return File().exists_file(self._context, remote_path)

    #
    # Text of a file uploaded with /v1.0/import (textfileimport2_<format>:
    # params['data']['file_full_name']), encoding detected. Only files in the
    # upload folder (setting upload.file.path) can be read.
    # binary=True: the bytes as they are (e.g. XML, the parser reads the encoding)
    #
    def read_upload(self, file_full_name, binary=False):
        folder=os.path.realpath(Setting.get_value(self._context, 'upload.file.path', '/tmp/'))
        path=os.path.realpath(file_full_name)
        if os.path.commonpath([folder, path])!=folder or path==folder:
            raise exceptions.RestApiNotAllowed(f"file is not in the upload folder: {file_full_name}")
        if not os.path.isfile(path):
            raise exceptions.RestApiNotFound(f"file not found: {file_full_name}")
        if binary:
            with open(path, 'rb') as f:
                return f.read()
        return get_file_content(path)


class _Xml:
    def __init__(self, context):
        self._context=context

    #
    # Walks through the XML (bytes or str) and fires for every element the
    # event (publisher=path of the element, event, before/after), see
    # docs/xml-import.md. globals is shared by all events, returns it.
    # aliases: {tag: name} for the path, callback: fn(is_item, element, stack, globals)
    #
    def read(self, xml, event, globals=None, aliases=None, callback=None):
        reader=XmlReader(callback, self._context, event, globals if globals!=None else {}, xml)
        for tag, name in (aliases or {}).items():
            reader.add_alias(tag, name)
        return reader.read()


class _Mqtt:
    def __init__(self, context):
        self._context=context

    #
    # Context manager, yields the connected paho client of the broker profile
    # (api_mqtt_broker, docs/mqtt-relay.md 7):
    # with api.mqtt.client() as client: client.publish(...)
    # Unknown or disabled broker: MqttBrokerNotFound
    #
    def client(self, broker="default"):
        return MqttClient(self._context, broker=broker)

    #
    # qos=None: default of the broker profile. Waits until the message is
    # handed over (at most 10 s), with qos>0 until the broker confirmed it.
    #
    def publish(self, topic, payload, retain=False, broker="default", qos=None):
        topic=topic.replace("$instance", AppInfo.get_current_config("instance", "id", "_"))
        mqtt_client=MqttClient(self._context, broker=broker)
        if qos==None:
            qos=mqtt_client.qos

        with mqtt_client as client:
            connected=threading.Event()
            client.on_connect=lambda *args: connected.set()
            client.loop_start()
            try:
                # publish only after the answer of the broker, a message sent
                # right before the disconnect could get lost otherwise
                connected.wait(timeout=10)
                info=client.publish(topic, payload, qos=qos, retain=retain)
                info.wait_for_publish(timeout=10)
            finally:
                # disconnect before loop_stop: it wakes up the network thread,
                # otherwise loop_stop waits up to 1 s for its select()
                client.disconnect()
                client.loop_stop()


class _Template:
    def __init__(self, context):
        self._context=context

    def from_string(self, text):
        return JinjaTemplate.create_string_template(self._context, text)

    def from_file(self, path):
        return JinjaTemplate.create_file_template(self._context, path)

    # changes the jinja environment of the process: only in $app_start
    def register_function(self, alias, fn):
        JinjaEnvironment.register_template_function(alias, fn)

    # changes the jinja environment of the process: only in $app_start
    def register_filter(self, alias, fn):
        JinjaEnvironment.register_filter_function(alias, fn)


class _Endpoint:
    def __init__(self, context, logger):
        self._context=context
        self._logger=logger

    #
    # Connects an url with an action. Only in $app_start plugins (convention, not checked).
    #
    def register(self, url, action, methods=['POST'], blueprint="solution"):
        methods=sorted(m.upper() for m in methods)
        key=f"{action}|{url}|{','.join(methods)}"
        # no dot in the endpoint name: flask splits blueprint and endpoint at the dot
        endpoint="action_"+hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

        self._warn_without_raise_exception(action)

        AppInfo.get_api(blueprint).add_resource(ActionEndpoint, url, methods=methods,
            endpoint=endpoint, resource_class_kwargs={"action": action})

    #
    # Sync plugins behind an endpoint must raise their exceptions,
    # otherwise the client gets 200 with an empty output.
    #
    def _warn_without_raise_exception(self, action):
        handler=Plugin(self._context, action, "execute")
        for p in handler.get_plugins():
            if p['run_async']!=0:
                continue
            try:
                mod=importlib.import_module(p['plugin_module_name'])
            except Exception as err:
                self._logger.warning(f"endpoint for action {action}: cannot import {p['plugin_module_name']}: {err}")
                continue
            if Config(mod).get_value('raise_exception', False)!=True:
                self._logger.warning(f"endpoint for action {action}: plugin {p['plugin_module_name']} "
                    "does not set raise_exception=True, errors are answered with 200")


class _Request:
    def __init__(self, context):
        self._context=context

    #
    # Uploaded files of the request (only in actions behind an endpoint).
    # Each file has filename, content_type and read().
    #
    def files(self, name='file'):
        files=self._context.get_userdata(REQUEST_FILES_KEY) or {}
        return files.get(name, [])


class _Json:
    serial=staticmethod(json_serial)

    def dumps(self, obj):
        return json.dumps(obj, default=json_serial)

    def merge(self, a, b):
        return merge(a, b)


#
# Language model (docs/core-ai-preparation.md, 7). Settings ai.* are read on every
# call, so a changed ai.model works from the next call on. No model name in code.
#
class _Ai:
    def __init__(self, context):
        self._context=context

    def _setting(self, name, default_value=''):
        value=Setting.get_value(self._context, name, default_value)
        return default_value if value is None or value=='' else value

    def _client(self):
        provider=self._setting('ai.provider', 'claude')
        if provider!='claude':
            raise exceptions.AiError(f"unknown ai.provider: {provider}")

        return ClaudeClient(api_key=self._setting('ai.api_key'), model=self._setting('ai.model'),
            max_tokens=int(self._setting('ai.max_tokens', 4096)))

    def _timeout(self, timeout):
        if timeout is None:
            timeout=self._setting('ai.timeout_sec', 60)
        return float(timeout)

    def chat(self, messages, system=None, tools=None, timeout=None):
        return self._client().chat(messages, system=system, tools=tools, timeout=self._timeout(timeout))

    #
    # One call without tools. Without schema: the text. With schema (JSON Schema):
    # a dict checked against the schema, otherwise AiError. No second attempt.
    #
    def complete(self, prompt, system=None, schema=None, timeout=None):
        if schema is not None:
            try:
                jsonschema.validators.validator_for(schema).check_schema(schema)
            except jsonschema.exceptions.SchemaError as err:
                raise exceptions.AiError(f"schema not valid: {err.message}")

            instruction=("Answer only with one JSON value that matches this JSON Schema. "
                "No text before or after it, no code fence.\n"+json.dumps(schema))
            system=f"{system}\n\n{instruction}" if system else instruction

        reply=self.chat([{"role": "user", "content": prompt}], system=system, timeout=timeout)
        if schema is None:
            return reply.text

        text=reply.text.strip()
        if text.startswith("```"):
            text=text.strip("`")
            if text.startswith("json"):
                text=text[4:]
        try:
            result=json.loads(text)
        except ValueError as err:
            raise exceptions.AiError(f"answer is not JSON: {err}")
        try:
            jsonschema.validate(result, schema)
        except jsonschema.exceptions.ValidationError as err:
            raise exceptions.AiError(f"answer does not match the schema: {err.message}")
        return result

    #
    # Context file: db:<remote_path> (api_file, rights of the plugin run) or
    # fs:<path> (below ai/ of the restapi, .md/.txt, at most ai.context_max_bytes)
    #
    def context(self, source):
        if not isinstance(source, str) or ':' not in source:
            raise exceptions.RestApiBadRequest("context source needs a prefix db: or fs:")
        prefix, path=source.split(':', 1)

        if prefix=='db':
            return self._context_db(path)
        if prefix=='fs':
            return self._context_fs(path)
        raise exceptions.RestApiBadRequest(f"unknown context prefix: {prefix}")

    def _context_db(self, remote_path):
        row=File().read_file(self._context, remote_path)
        if row is None:
            raise exceptions.RestApiNotFound(f"context file not found: {remote_path}")
        if row.get('text'):
            return row['text']
        data=row.get('file') or b''
        return data.decode('utf-8') if isinstance(data, (bytes, bytearray)) else str(data)

    def _context_fs(self, path):
        if path=='' or os.path.isabs(path) or '\\' in path or '..' in path.split('/'):
            raise exceptions.RestApiBadRequest(f"context path not allowed: {path}")
        if os.path.splitext(path)[1].lower() not in AI_CONTEXT_EXTENSIONS:
            raise exceptions.RestApiBadRequest(f"context file must end with {' or '.join(AI_CONTEXT_EXTENSIONS)}")

        base=os.path.realpath(AI_ROOT)
        full=os.path.realpath(os.path.join(base, path))
        if os.path.commonpath([base, full])!=base or full==base:
            raise exceptions.RestApiBadRequest(f"context path not allowed: {path}")
        if not os.path.isfile(full):
            raise exceptions.RestApiNotFound(f"context file not found: {path}")

        max_bytes=int(self._setting('ai.context_max_bytes', 65536))
        if os.path.getsize(full)>max_bytes:
            raise exceptions.RestApiBadRequest(f"context file larger than {max_bytes} bytes: {path}")

        with open(full, encoding='utf-8') as f:
            return f.read()


class _Errors:
    NotAllowed=exceptions.RestApiNotAllowed
    BadRequest=exceptions.RestApiBadRequest
    NotFound=exceptions.RestApiNotFound
    ActionNotRegistered=exceptions.ActionNotRegistered
    WrongFetchMode=exceptions.WrongFetchMode
    FileNotFoundInDatabase=exceptions.FileNotFoundInDatabase
    TableMetaDataNotFound=exceptions.TableMetaDataNotFound
    AiError=exceptions.AiError
    AiTimeout=exceptions.AiTimeout
    AiUnavailable=exceptions.AiUnavailable


class PluginApi:
    def __init__(self, context, proxy, plugin_context, module_name):
        self.context=proxy
        self.log=log.create_logger(module_name)
        self.db=_Db(context)
        self.setting=_Setting(context)
        self.meta=_Meta(context)
        self.permission=_Permission(context)
        self.action=_Action(context)
        self.process=_Process(context, plugin_context)
        self.file=_File(context)
        self.mqtt=_Mqtt(context)
        self.template=_Template(context)
        self.xml=_Xml(context)
        self.endpoint=_Endpoint(context, self.log)
        self.request=_Request(context)
        self.json=_Json()
        self.ai=_Ai(context)
        self.errors=_Errors
        self.instance_id=AppInfo.get_current_config("instance", "id", "_")

    def __repr__(self):
        return f"<PluginApi {self.context!r}>"
