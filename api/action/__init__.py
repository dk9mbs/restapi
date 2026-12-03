#!/usr/bin/python3

from flask import g
from flask import abort
from flask import request
from flask_restx import Resource, reqparse

from services.action_endpoint import run_action
from core.appinfo import AppInfo
from core import log

logger=log.create_logger(__name__)

def create_parser_post():
    parser=reqparse.RequestParser()
    parser.add_argument('params', type=str, help='Json data',default={}, location='json')
    return parser

#
# POST /v1.0/action/<action>: runs the before and after plugins of the action
# (Plugin.execute_action) and answers like an endpoint of api.endpoint.register.
# The body must be a json object.
#
class Action(Resource):
    api=AppInfo.get_api()

    @api.doc(parser=create_parser_post())
    def post(self,action):
        input=request.get_json(silent=True)
        if not isinstance(input, dict):
            abort(400, f"cannot extract json data in body action:{action}")

        return run_action(g.context, action, input)


def get_endpoint():
    return Action
