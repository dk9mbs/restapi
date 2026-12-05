import jinja2
import os
from flask import g

from core import log
from core.plugin import Plugin
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.jinjaenv import JinjaEnvironment
from services.filesystemtools import FileSystemTools

logger=log.create_logger(__name__)

class JinjaTemplate:
    @staticmethod
    def __create_environment(context, loader):
        jenv=JinjaEnvironment(context,loader).get_environment()

        #
        # Every template gets the plugin facade as variable api, so template
        # functions of solutions are called with api instead of context
        # (docs/plugin-api.md, 12.4). context stays for the functions of the
        # restapi itself. A variable api passed to render() has priority.
        #
        if context!=None and Plugin.is_api_registered():
            jenv.globals['api']=Plugin.create_api(context, ContextProxy(context), {}, __name__)

        return jenv


    @staticmethod
    def create_file_template(context, path):
        www_root=AppInfo.get_current_config("ui","wwwroot",exception=True)
        loader=jinja2.FileSystemLoader(www_root)
        jenv=JinjaTemplate.__create_environment(context, loader)

        template=jenv.get_template(path)
        return template

    @staticmethod
    def create_string_template(context, template):
        www_root=AppInfo.get_current_config("ui","wwwroot",exception=True)
        loader=jinja2.FileSystemLoader(www_root)
        jenv=JinjaTemplate.__create_environment(context, loader)

        #jenv=JinjaTemplate.__create_environment(context, loader=jinja2.BaseLoader())

        template=jenv.from_string(template)
        return template

    @staticmethod
    def render_status_template(context, http_status, err_desc):
        www_root=AppInfo.get_current_config("ui","wwwroot",exception=True)

        path=f"templates/error/{http_status}.htm"
        default_template="templates/error/default.htm"

        template=None
        log.create_logger(__name__).info(f"{FileSystemTools.format_path(www_root)}{path}")

        if os.path.isfile(f"{FileSystemTools.format_path(www_root)}{path}"):
            template=JinjaTemplate.create_file_template(context, path).render({"error": http_status, "description": err_desc})
        elif os.path.isfile(f"{FileSystemTools.format_path(www_root)}{default_template}"):
            template=JinjaTemplate.create_file_template(context, default_template).render({"error": http_status, "description": err_desc})
        else:
            template=JinjaTemplate.create_string_template(context,
            """<div>Statuscode_:{{ error }}</div><div>Description:{{ description }}</div>"""
            ).render({"error": http_status, "description": err_desc})

        return template

