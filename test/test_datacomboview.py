import os
import unittest

import jinja2
from flask import g

from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin
from core.sql import exec_raw_sql
from services.plugin_api import PluginApi
import jinjainit

#
# Dropdown of a reference field (datacomboview, macro data_select in
# templates/base/uitools.htm): uses the SELECTVIEW of the referenced table
# with the view name of the form if it exists, otherwise id and
# desc_field_name of the table. Uses the test table dummy (id, name, Port).
#
WWWROOT=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'wwwroot')
PREFIX="tdc_"
VIEW_GROUP=f"{PREFIX}group"
VIEW_BROKEN=f"{PREFIX}broken"


class TestDatacomboOptions(unittest.TestCase):
    def test_id_and_name_unchanged(self):
        self.assertEqual(jinjainit._datacombo_options([{"id": 1, "name": "a"}]),
            [{"id": 1, "name": "a", "group": ""}])

    def test_text_from_all_columns_with_group(self):
        rows=[{"id": 5, "group_name": "Flur EG II", "channel": "Kanal 2", "name": "Treppe"}]
        self.assertEqual(jinjainit._datacombo_options(rows),
            [{"id": 5, "name": "Kanal 2 · Treppe", "group": "Flur EG II"}])

    def test_group_from_all_group_columns(self):
        rows=[{"id": 5, "group_name": "Bad OG", "channel": "Kanal 0", "group_device": "shellyplusi4-d48a", "name": "Licht"}]
        self.assertEqual(jinjainit._datacombo_options(rows),
            [{"id": 5, "name": "Kanal 0 · Licht", "group": "Bad OG · shellyplusi4-d48a"}])

    def test_empty_group_column_is_skipped(self):
        rows=[{"id": 5, "group_name": "Bad OG", "group_device": None, "name": "Licht"}]
        self.assertEqual(jinjainit._datacombo_options(rows)[0]['group'], "Bad OG")

    def test_generated_and_empty_columns_are_skipped(self):
        rows=[{"id": 1, "name": "UPDATE", "category_id@name": "Tanke", "category_id@url": "/x",
            "__name@formatted_value": "UPDATE", "remark": ""}]
        self.assertEqual(jinjainit._datacombo_options(rows)[0]['name'], "UPDATE")

    def test_no_rows(self):
        self.assertEqual(jinjainit._datacombo_options(None), [])


class TestDatacomboview(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self._delete()

        for id, name, port in ((990001, "b", 2), (990002, "a", 1), (990003, "c", 1)):
            exec_raw_sql(self.context, "INSERT INTO dummy (id, name, Port) VALUES (%s, %s, %s)", [id, f"{PREFIX}{name}", port], 0, False)

        self._view(VIEW_GROUP, f"""<restapi type="select">
            <table name="dummy" alias="d"/>
            <filter><condition field="name" alias="d" value="{PREFIX}%" operator="like"/></filter>
            <orderby>
                <field name="Port" alias="d" sort="ASC"/>
                <field name="name" alias="d" sort="ASC"/>
            </orderby>
            <select>
                <field name="id" table_alias="d" alias="id"/>
                <field name="Port" table_alias="d" alias="group_name" func="concat" string_before="Port "/>
                <field name="Port" table_alias="d" alias="port"/>
                <field name="name" table_alias="d" alias="name"/>
            </select>
        </restapi>""")
        self._view(VIEW_BROKEN, """<restapi type="select"><table name="dummy" alias="d"/>
            <select><field name="no_such_field" table_alias="d" alias="name"/></select></restapi>""")
        self.context.commit()

        self.request=AppInfo.get_app().test_request_context()
        self.request.push()
        g.context=self.context

    def tearDown(self):
        self.request.pop()
        self._delete()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _view(self, name, fetch_xml):
        exec_raw_sql(self.context, """INSERT INTO api_table_view (name,type_id,table_id,id_field_name,fetch_xml,solution_id)
            SELECT %s,'SELECTVIEW',id,'id',%s,1 FROM api_table WHERE alias='dummy'""", [name, fetch_xml], 0, False)

    def _delete(self):
        exec_raw_sql(self.context, "DELETE FROM api_table_view WHERE name LIKE %s", [f"{PREFIX}%"], 0, False)
        exec_raw_sql(self.context, "DELETE FROM dummy WHERE name LIKE %s", [f"{PREFIX}%"], 0, False)
        self.context.commit()

    def _mine(self, options):
        return [o for o in options if str(o['name']).find(PREFIX)>=0]

    def test_without_selectview_uses_desc_field(self):
        options=self._mine(jinjainit._datacomboview("dummy", f"{PREFIX}missing", "%"))
        self.assertEqual(sorted(o['name'] for o in options), [f"{PREFIX}a", f"{PREFIX}b", f"{PREFIX}c"])
        self.assertTrue(all(o['group']=="" for o in options))

    def test_selectview_with_group_and_order(self):
        options=jinjainit._datacomboview("dummy", VIEW_GROUP, "%")
        self.assertEqual([(o['group'], o['name']) for o in options], [
            ("Port 1", f"1 · {PREFIX}a"), ("Port 1", f"1 · {PREFIX}c"), ("Port 2", f"2 · {PREFIX}b")])

    def test_broken_selectview_falls_back(self):
        options=self._mine(jinjainit._datacomboview("dummy", VIEW_BROKEN, "%"))
        self.assertEqual(len(options), 3)


class TestDataSelectTemplate(unittest.TestCase):
    def _render(self, options, value, args=""):
        env=jinja2.Environment(loader=jinja2.FileSystemLoader(WWWROOT), autoescape=False)
        env.filters['value_from_json']=jinjainit._filter_value_from_json
        env.globals['datacomboview']=lambda table_alias, view_name, query: options
        env.globals['get_context']=lambda: None
        # debug output of the macro off
        env.globals['get_debug_level']=lambda *args, **kwargs: 99
        template=env.from_string("""{% import "templates/base/uitools.htm" as forms -%}
            {% call forms.data_select("f", "", value, "dummy", "default", "%"ARGS) %}{% endcall %}""".replace("ARGS", args))
        return " ".join(template.render(value=value).split())

    def test_optgroups(self):
        html=self._render([
            {"id": 1, "name": "a", "group": "G1"}, {"id": 2, "name": "b", "group": "G1"},
            {"id": 3, "name": "c", "group": "G2"}, {"id": 4, "name": "d", "group": ""}], 3)
        self.assertEqual(html.count("<optgroup"), 2)
        self.assertEqual(html.count("</optgroup>"), 2)
        self.assertIn('<optgroup label="G1"> <option value="1">a</option> <option value="2">b</option> </optgroup>', html)
        self.assertIn('<optgroup label="G2"> <option selected value="3">c</option> </optgroup> <option value="4">d</option>', html)

    def test_without_group_no_optgroup(self):
        html=self._render([{"id": 1, "name": "a & b", "group": ""}], 0)
        self.assertNotIn("optgroup", html)
        self.assertIn('<option value="1">a &amp; b</option>', html)

    def test_stored_value_missing_in_list_is_kept(self):
        options=[{"id": "A", "name": "a", "group": ""}]
        html=self._render(options, 'X"<1')
        self.assertIn('<option selected value="X&#34;&lt;1">X&#34;&lt;1 (nicht in der Liste)</option>', html)
        self.assertEqual(html.count("<option selected"), 1)

    def test_no_extra_option_without_value_or_with_known_value(self):
        options=[{"id": "A", "name": "a", "group": ""}]
        for value in (None, "", 0, "A"):
            self.assertNotIn("nicht in der Liste", self._render(options, value))

    def test_search_only_adds_the_attribute(self):
        options=[{"id": 1, "name": "a", "group": "G1"}, {"id": 2, "name": "b", "group": ""}]
        plain=self._render(options, 2)
        search=self._render(options, 2, ", search=true")
        self.assertNotIn("data-restapi-combobox", plain)
        self.assertEqual(search.count('data-restapi-combobox="1" '), 1)
        self.assertEqual(search.replace('data-restapi-combobox="1" ', ''), plain)


if __name__=='__main__':
    unittest.main()
