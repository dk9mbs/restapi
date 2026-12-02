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

ROWS=[(900401,'case_a',10),(900402,'case_a',20),(900403,'case_b',7)]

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
        <restapi type="select">
            <table name="dummy" alias="d"/>
            <filter>
                <condition field="id" alias="d" operator="geq" value="{ROWS[0][0]}"/>
                <condition field="id" alias="d" operator="leq" value="{ROWS[-1][0]}"/>
            </filter>
            <select>
                <field func="avg" if_condition_field="name" if_condition_value="case_a" name="Port" alias="case_a"/>
                <field func="avg" if_condition_field="name" if_condition_value="case_b" name="Port" alias="case_b"/>
            </select>
        </restapi>
        """
        fetch=FetchXmlParser(xml, self.context)
        rs=DatabaseServices.exec(fetch,self.context, fetch_mode=1)
        self.assertEqual(float(rs.get_result()['case_a']), 15.0)
        self.assertEqual(float(rs.get_result()['case_b']), 7.0)

    def tearDown(self):
        self._remove_rows()
        self.context.commit()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)


if __name__ == '__main__':
    unittest.main()
