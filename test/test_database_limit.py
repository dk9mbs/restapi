import unittest

from core.database import CommandBuilderFactory
from core.database import FetchXmlParser
from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.plugin_api import PluginApi
from core.fetchxmlparser import FetchXmlParser
from services.database import DatabaseServices
from core.sql import exec_raw_sql

ROWS=[(900411,'limit',1),(900412,'limit',2),(900413,'limit',3)]

class TestFetchxmlParser(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._remove_rows()
        for id,name,port in ROWS:
            exec_raw_sql(self.context, "INSERT INTO dummy (id,name,Port) VALUES (%s,%s,%s)", [id, name, port], 0, False)
        self.context.commit()

    def _remove_rows(self):
        exec_raw_sql(self.context, "DELETE FROM dummy WHERE id BETWEEN %s AND %s", [ROWS[0][0], ROWS[-1][0]], 0, False)

    def test_exec(self):
        xml=f"""
        <restapi type="select" limit="2" offset="0">
            <table name="dummy" alias="u"/>
            <filter>
                <condition field="name" alias="u" value="limit"/>
            </filter>
            <select>
                <field name="Port" table_alias="u"/>
                <field name="name" table_alias="u"/>
            </select>
            <orderby>
                <field name="id" alias="u" sort="DESC"/>
            </orderby>
        </restapi>
        """
        fetch=FetchXmlParser(xml, self.context)
        rs=DatabaseServices.exec(fetch,self.context, fetch_mode=0)
        list=DatabaseServices.recordset_to_list(self.context, rs, ["Port", "name"])
        self.assertEqual(list['Port'], [3, 2])

    def tearDown(self):
        self._remove_rows()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)


if __name__ == '__main__':
    unittest.main()
