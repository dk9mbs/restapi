import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

TOOLS=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
if not TOOLS in sys.path:
    sys.path.insert(0, TOOLS)

import module_store
import solution

#
# Folder ai/ of a solution (docs/core-ai-preparation.md, 6). No database: the mysql
# client is replaced, the restapi root is a temporary folder.
#
class TestSolutionAi(unittest.TestCase):
    def setUp(self):
        self._tmp=tempfile.TemporaryDirectory()
        self.root=os.path.join(self._tmp.name, 'restapi')
        for folder in ('plugins', 'wwwroot', 'ai'):
            os.makedirs(os.path.join(self.root, folder))
        with open(os.path.join(self.root, 'ai', 'CLAUDE.md'), 'w') as f:
            f.write("core")

    def tearDown(self):
        self._tmp.cleanup()

    def _module(self, name, files, data=None):
        folder=os.path.join(self._tmp.name, name)
        os.makedirs(os.path.join(folder, 'database'), exist_ok=True)
        with open(os.path.join(folder, 'database', 'install.sql'), 'w') as f:
            f.write("SELECT 1;\n")
        with open(os.path.join(folder, 'solution.json'), 'w') as f:
            json.dump(data if data!=None else {"solution_id": 4711, "solution_name": "Test", "solution_key": "testsol"}, f)
        for path, text in files.items():
            full=os.path.join(folder, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w') as f:
                f.write(text)
        return folder

    def _install(self, folder):
        with mock.patch.object(solution, 'run_mysql', return_value=0) as mysql, \
                contextlib.redirect_stdout(io.StringIO()):
            result=solution.install_folder(folder, self.root, mysql_config={"user": "x"})
        self.assertEqual(mysql.call_count, 2)
        return result

    def _ai(self, *path):
        return os.path.join(self.root, 'ai', *path)

    def _read(self, *path):
        with open(self._ai(*path)) as f:
            return f.read()

    def test_copies_into_own_folder(self):
        folder=self._module("m1", {"ai/CLAUDE.md": "regeln", "ai/sub/sensoren.md": "sensoren"})
        self.assertEqual(self._install(folder)[:2], (4711, "Test"))
        self.assertEqual(self._read("testsol", "CLAUDE.md"), "regeln")
        self.assertEqual(self._read("testsol", "sub", "sensoren.md"), "sensoren")
        # the core context is not touched
        self.assertEqual(self._read("CLAUDE.md"), "core")

    def test_second_import_removes_deleted_files(self):
        folder=self._module("m1", {"ai/CLAUDE.md": "regeln", "ai/alt.md": "alt"})
        self._install(folder)
        os.remove(os.path.join(folder, "ai", "alt.md"))
        with open(os.path.join(folder, "ai", "CLAUDE.md"), "w") as f:
            f.write("neu")
        self._install(folder)
        self.assertFalse(os.path.exists(self._ai("testsol", "alt.md")))
        self.assertEqual(self._read("testsol", "CLAUDE.md"), "neu")

    def test_other_solutions_untouched(self):
        self._install(self._module("m1", {"ai/a.md": "a"}))
        other={"solution_id": 4712, "solution_name": "Andere", "solution_key": "other"}
        self._install(self._module("m2", {"ai/b.md": "b"}, other))
        self._install(self._module("m1", {"ai/a.md": "a2"}))
        self.assertEqual(self._read("other", "b.md"), "b")
        self.assertEqual(self._read("testsol", "a.md"), "a2")

    def test_missing_solution_key(self):
        data={"solution_id": 4711, "solution_name": "Test"}
        folder=self._module("m1", {"ai/CLAUDE.md": "regeln"}, data)
        with mock.patch.object(solution, 'run_mysql', return_value=0) as mysql:
            with self.assertRaisesRegex(solution.InstallError, "solution_key"):
                solution.install_folder(folder, self.root, mysql_config={"user": "x"})
            # stops before the database is changed
            mysql.assert_not_called()
        self.assertFalse(os.path.exists(self._ai("testsol")))

    def test_invalid_solution_key(self):
        for key in ("Test", "../x", "a-b", "", 5):
            data={"solution_id": 4711, "solution_name": "Test", "solution_key": key}
            folder=self._module(f"m_{abs(hash(str(key)))}", {"ai/CLAUDE.md": "x"}, data)
            with self.assertRaisesRegex(solution.InstallError, "solution_key"):
                solution.check_folder(folder, self.root)

    def test_without_ai_unchanged(self):
        # no solution_key needed, nothing below ai/
        data={"solution_id": 4711, "solution_name": "Test"}
        self._install(self._module("m1", {"plugins/x_helper.py": "X=1\n"}, data))
        self.assertEqual(sorted(os.listdir(self._ai())), ["CLAUDE.md"])
        self.assertTrue(os.path.isfile(os.path.join(self.root, 'plugins', 'x_helper.py')))

    def test_symlinks_are_skipped(self):
        secret=os.path.join(self._tmp.name, "secret.txt")
        with open(secret, "w") as f:
            f.write("geheim")
        folder=self._module("m1", {"ai/CLAUDE.md": "regeln"})
        os.symlink(secret, os.path.join(folder, "ai", "link.md"))
        self._install(folder)
        self.assertFalse(os.path.exists(self._ai("testsol", "link.md")))
        self.assertEqual(self._read("testsol", "CLAUDE.md"), "regeln")

    def test_read_solution_key(self):
        folder=self._module("m1", {})
        self.assertEqual(module_store.read_solution_key(folder), "testsol")


if __name__ == '__main__':
    unittest.main()
