#!/usr/bin/python3

import sys
import json
import jinja2
import os
import urllib
from flask import Flask, g, session, redirect, abort,request,Blueprint
from flask import make_response, send_file
from flask_restx import Resource, Api, reqparse

from services.fetchxml import build_fetchxml_by_alias
from services.database import DatabaseServices
from services.httprequest import HTTPRequest
from services.filesystemtools import FileSystemTools
from services.jinjatemplate import JinjaTemplate
from services.httprequest import HTTPRequest

from core.appinfo import AppInfo
from core.fetchxmlparser import FetchXmlParser
from core.jsontools import json_serial
from core import log
from core.exceptions import RestApiNotAllowed, ConfigNotValid

logger=log.create_logger(__name__)

def create_parser():
    parser=reqparse.RequestParser()
    return parser

def read_navigation(context):
    """Apps and navigation items for the tree (sorted by name)."""
    fetch=f"""
    <restapi type="select">
        <table name="api_ui_app" alias="a"/>
        <select>
            <field name="id" table_alias="a"/>
            <field name="name" table_alias="a"/>
            <field name="description" table_alias="a"/>
            <field name="home_url" table_alias="a"/>
        </select>
        <orderby>
            <field name="name" alias="a" sort="ASC"/>
        </orderby>
    </restapi>
    """
    fetch_parser=FetchXmlParser(fetch,context)
    rs_app=DatabaseServices.exec(fetch_parser, context, fetch_mode=0)

    fetch=f"""
    <restapi type="select">
        <table name="api_ui_app_nav_item" alias="a"/>
        <orderby>
            <field name="name" alias="a" sort="ASC"/>
        </orderby>
    </restapi>
    """
    fetch_parser=FetchXmlParser(fetch,context)
    rs_item=DatabaseServices.exec(fetch_parser, context, fetch_mode=0)

    return rs_app.get_result(), rs_item.get_result()

def build_tree(apps, items):
    """Tree for the shell: one node per app, its navigation items as leaves."""
    tree=[]
    for app in apps:
        children=[]
        for item in items:
            if item['app_id']!=app['id']:
                continue
            url=item['url']
            args=[]
            if item.get('query_string'):
                args.append(str(item['query_string']).lstrip('?&'))
            if 'app_id=' not in url and not any('app_id=' in a for a in args):
                args.append(f"app_id={app['id']}")
            if args:
                url=url+('&' if '?' in url else '?')+'&'.join(args)
            children.append({"id": f"item-{item['id']}", "name": item['name'], "url": url})
        tree.append({"id": f"app-{app['id']}", "name": app['name'], "description": app.get('description'),
            "children": children})
    return tree

def render_page(path, build_vars):
    context=g.context
    try:
        logger.info(f"Path: {path}")
        create_parser().parse_args()

        template=JinjaTemplate.create_file_template(context, path)
        apps, items=read_navigation(context)

        response = make_response(template.render(build_vars(context, apps, items)))
        response.headers['content-type'] = 'text/html'
        return response

    except ConfigNotValid as err:
        logger.exception(f"Config not valid {err}")
        return make_response(JinjaTemplate.render_status_template(context, 500, err), 500)
    except jinja2.exceptions.TemplateNotFound as err:
        logger.exception(f"TemplateNotFound: {err}")
        return make_response(JinjaTemplate.render_status_template(context, 404, f"Template not found {err}"), 404)
    except FileNotFoundError as err:
        logger.exception(f"FileNotFound: {err}")
        return make_response(JinjaTemplate.render_status_template(context, 404, f"File not found {err}"), 404)
    except RestApiNotAllowed as err:
        logger.exception(f"RestApiNotAllowed Exception: {err}")
        return redirect(f"/ui/login?redirect={request.url}", code=302)
    except Exception as err:
        logger.exception(f"Exception: {err}")
        return make_response(JinjaTemplate.render_status_template(context, 500, err), 500)

class AppHome(Resource):
    """Shell: navigation tree on the left, lists and forms on the right."""
    api=AppInfo.get_api("ui")

    @api.doc(parser=create_parser())
    def get(self):
        return render_page("templates/base/uishell.htm",
            lambda context, apps, items: {"context": context, "tree": build_tree(apps, items),
                "username": context.get_username()})

class AppStart(Resource):
    """Start page in the content area of the shell (file upload, data import)."""
    api=AppInfo.get_api("ui")

    @api.doc(parser=create_parser())
    def get(self):
        return render_page("templates/base/uistart.htm",
            lambda context, apps, items: {"context": context, "tree": build_tree(apps, items)})

def get_endpoint():
    return AppHome

def get_start_endpoint():
    return AppStart
