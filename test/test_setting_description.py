import os
import re
import unittest

#
# api_setting.description was varchar(50): longer texts from basedata.sql were cut without
# an error (INSERT IGNORE). Now varchar(250).
# The first test needs no DB, the second checks the column in the DB of config.py.
#
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MAX_LENGTH=250
INSERT=re.compile(r"INSERT IGNORE INTO api_setting\s*\(setting,value,description,solution_id\)\s*"
    r"VALUES\s*\('([^']*)','[^']*','([^']*)',1\);")

def _basedata():
    with open(os.path.join(ROOT, "install", "db", "basedata.sql"), encoding="utf-8") as f:
        return f.read()

class TestSettingDescription(unittest.TestCase):
    def test_basedata_descriptions_fit(self):
        rows=INSERT.findall(_basedata())
        self.assertGreater(len(rows), 10)
        for setting, description in rows:
            self.assertLessEqual(len(description), MAX_LENGTH, setting)

    def test_column_length(self):
        try:
            from config import CONFIG
        except ImportError:
            self.skipTest("no config.py")
        from core.appinfo import AppInfo
        from core.sql import exec_raw_sql

        AppInfo.init(__name__, CONFIG['default'])
        context=AppInfo.create_context(AppInfo.login("root", "password"))
        try:
            row=exec_raw_sql(context, "SELECT CHARACTER_MAXIMUM_LENGTH AS size FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='api_setting' AND COLUMN_NAME='description'", [], 1, False)
            self.assertGreaterEqual(row['size'], MAX_LENGTH)
        finally:
            AppInfo.save_context(context, True)
            AppInfo.logoff(context)


if __name__ == '__main__':
    unittest.main()
