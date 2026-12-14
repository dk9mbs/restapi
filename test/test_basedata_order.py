"""
install/db/basedata.sql without database: core rows (solution_id 1) of tables that
basedata.sql first empties with DELETE ... WHERE solution_id=1 must be inserted
after that DELETE, otherwise every run of install.sh deletes them again.
"""
import os
import re
import unittest

BASEDATA=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'install', 'db', 'basedata.sql')


class TestBasedataOrder(unittest.TestCase):
    def setUp(self):
        with open(BASEDATA, encoding='utf-8') as f:
            self.sql=f.read()

    def _line(self, pos):
        return self.sql.count('\n', 0, pos)+1

    def test_inserts_after_delete(self):
        deletes=list(re.finditer(r"^DELETE FROM (\w+)\s+WHERE solution_id=1;", self.sql, re.M))
        self.assertNotEqual(deletes, [])

        for delete in deletes:
            table=delete.group(1)
            early=[self._line(m.start()) for m in
                re.finditer(rf"^INSERT IGNORE INTO {table}\s*\(", self.sql, re.M) if m.start()<delete.start()]
            self.assertEqual(early, [],
                f"INSERT INTO {table} before DELETE FROM {table} (line {self._line(delete.start())})")

    def test_default_view_for_new_tables(self):
        for table_id in [58, 59, 60]:
            self.assertRegex(self.sql, rf"\n\d+,'LISTVIEW','default',{table_id},'id',1,")


if __name__=='__main__':
    unittest.main()
