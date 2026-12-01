import datetime

from flask import make_response
from core import log
from core.context import Context
from core.fetchxmlparser import FetchXmlParser
from services.database import DatabaseServices

logger=log.create_logger(__name__)

class HTTPResponse:
    def __init__(self, context: Context, content):
        self._content=content
        self._headers={}
        self._context=context

        if self._context != None:
            fetch="""
            <restapi type="select">
                <table name="api_http_header" alias="h"/>
                <select>
                    <field name="name" table_alias="h"/>
                    <field name="value" table_alias="h"/>
                </select>
                <filter type="and">
                    <condition field="enabled" table_alias="h" value="1" operator="="/>
                </filter>
            </restapi>
            """
            rs=DatabaseServices.exec(FetchXmlParser(fetch, self._context), self._context, run_as_system=False, fetch_mode=0)
            for header in rs.get_result():
                self._headers[header['name']] = header['value']

    def disable_client_cache(self):
        self._headers['Last-Modified'] = datetime.datetime.now()
        self._headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, post-check=0, pre-check=0, max-age=0'
        self._headers['Pragma'] = 'no-cache'
        self._headers['Expires'] = '-1'

    def add_header(self, key, value):
        self._headers[key]=value

    def create_response(self):
        response=make_response(self._content)

        for key, value in self._headers.items():
            response.headers[key]=value

        return response
