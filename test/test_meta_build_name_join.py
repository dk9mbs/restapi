import unittest

from core.database import CommandBuilderFactory
from core.database import FetchXmlParser
from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.plugin_api import PluginApi
#from core.meta import build_table_fields_meta
from core.meta_builder import build_table_fields_meta
class TestBuildMeta(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def test_add_all_new(self):
        #
        # Add new
        #
        print("inserting ...")
        #cursor=self.context.get_connection().cursor()
        #cursor.execute("TRUNCATE api_table_field;")
        #cursor.close()
        build_table_fields_meta(self.context)
        print("insert ok")

    def test_update_all(self):
        #
        # Update all fields
        #
        print("updating ...")
        build_table_fields_meta(self.context)
        print("update ok")

    def test_field_name_is_set(self):
        # without field_name every select on the table fails ("Unknown column 'dummy.None'")
        cursor=self.context.get_connection().cursor()
        cursor.execute("SELECT f.id, f.name FROM api_table_field f INNER JOIN api_table t ON t.id=f.table_id WHERE t.alias='dummy' AND f.is_virtual=0")
        fields=cursor.fetchall()
        self.assertGreater(len(fields), 1)

        # one field is new, another one was read by an older version
        cursor.execute("DELETE FROM api_table_field WHERE id=%s", [fields[0]['id']])
        cursor.execute("UPDATE api_table_field SET field_name=NULL WHERE id=%s", [fields[1]['id']])
        build_table_fields_meta(self.context)

        cursor.execute("SELECT f.name, f.field_name FROM api_table_field f INNER JOIN api_table t ON t.id=f.table_id WHERE t.alias='dummy' AND f.is_virtual=0")
        result={row['name']: row['field_name'] for row in cursor.fetchall()}
        cursor.close()
        self.assertEqual(result, {field['name']: field['name'] for field in fields})
        self.context.get_connection().rollback()

    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)


if __name__ == '__main__':
    unittest.main()
