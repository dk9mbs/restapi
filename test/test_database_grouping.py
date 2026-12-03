import unittest

from core.database import CommandBuilderFactory
from core.database import FetchXmlParser
from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.plugin_api import PluginApi
from core.fetchxmlparser import FetchXmlParser
from services.database import DatabaseServices

class TestFetchxmlParser(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def test_exec(self):
        xml=f"""
        <restapi type="select">
            <table name="dummy" alias="d"/>
            <select>
                <field name="id" func="count"/>
                <field name="name" grouping="y"/>
            </select>
            <filter>
                <condition field="id" value="99" operator="geq" alias="d"/>
            </filter>
        </restapi>
        """
        #print(xml)
        fetch=FetchXmlParser(xml, self.context)
        dummy=DatabaseServices.exec(fetch,self.context, fetch_mode=1)
        #self.assertIsNone(dummy.get_result())
        #print(dummy)

    # grouping without matching rows: the count query has no row either
    def test_grouping_without_rows(self):
        xml=f"""
        <restapi type="select">
            <table name="dummy" alias="d"/>
            <select>
                <field name="name" table_alias="d" grouping="y"/>
                <field name="id" table_alias="d" func="count" alias="cnt"/>
            </select>
            <filter>
                <condition field="name" alias="d" value="__no_such_dummy__" operator="="/>
            </filter>
        </restapi>
        """
        rs=DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context, fetch_mode=0)
        self.assertTrue(rs.get_eof())

    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)


if __name__ == '__main__':
    unittest.main()
