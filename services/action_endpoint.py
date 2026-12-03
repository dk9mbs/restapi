"""
Generic flask_restx Resource for endpoints of plugins (api.endpoint.register):
an endpoint is a second address of an action (see docs/plugin-api.md, 8.6).

run_action() is also used by POST /v1.0/action/<action> (api/action/__init__.py),
so both answer the same way.
"""
import json
from flask import g, request, abort, make_response
from flask_restx import Resource

from core import log
from core.exceptions import RestApiBadRequest, RestApiNotAllowed, RestApiNotFound, ActionNotRegistered
from core.jsontools import json_serial
from core.plugin import Plugin

logger=log.create_logger(__name__)

# userdata key of the uploaded files, read by api.request.files()
REQUEST_FILES_KEY="$request_files"

# message of 500: details only in the log and in api_process_log
INTERNAL_ERROR_MESSAGE="internal error while executing the action"

FORM_MIMETYPES=['multipart/form-data', 'application/x-www-form-urlencoded']

#
# input of the action from path, query and body.
# Path wins over query, query wins over body. Raises RestApiBadRequest.
#
def read_input(path_args):
    input={}

    # form data first: get_data() would read a whole upload into memory
    if request.mimetype in FORM_MIMETYPES:
        input.update({name: request.form.get(name) for name in request.form})
    elif len(request.get_data(cache=True))>0:
        if request.mimetype!='application/json':
            raise RestApiBadRequest(f"content type not supported: {request.mimetype}")

        body=request.get_json(silent=True)
        if not isinstance(body, dict):
            raise RestApiBadRequest("body must be a json object")
        input.update(body)

    input.update({name: request.args.get(name) for name in request.args})
    input.update(path_args)

    return input

#
# Runs the action and returns the response. Errors are answered with
# 400, 403, 404 (text of the exception) or 500 (general message).
#
def run_action(context, action, input, files=None):
    try:
        context.set_userdata(REQUEST_FILES_KEY, files)
        try:
            output=Plugin.execute_action(context, action, input)
        finally:
            context.set_userdata(REQUEST_FILES_KEY, None)

    except RestApiBadRequest as err:
        abort(400, str(err))
    except RestApiNotAllowed as err:
        abort(403, str(err))
    except RestApiNotFound as err:
        abort(404, str(err))
    except ActionNotRegistered as err:
        if err.action==action:
            abort(404, str(err))
        logger.exception(f"action {action}: {err}")
        abort(500, INTERNAL_ERROR_MESSAGE)
    except Exception as err:
        logger.exception(f"action {action}: {err}")
        abort(500, INTERNAL_ERROR_MESSAGE)

    response=make_response(json.dumps(output, default=json_serial), 200)
    response.mimetype='application/json'
    return response


class ActionEndpoint(Resource):
    def __init__(self, api=None, *args, action=None, **kwargs):
        super().__init__(api, *args, **kwargs)
        self._action=action

    def _execute(self, path_args):
        try:
            input=read_input(path_args)
        except RestApiBadRequest as err:
            abort(400, str(err))

        files={name: request.files.getlist(name) for name in request.files}
        return run_action(g.context, self._action, input, files)

    def get(self, **path_args):
        return self._execute(path_args)

    def post(self, **path_args):
        return self._execute(path_args)

    def put(self, **path_args):
        return self._execute(path_args)

    def delete(self, **path_args):
        return self._execute(path_args)
