"""
Architecture test for the layering (see docs/architecture-test.md).
Needs no database, no config.py and no AppInfo.
"""
import contextlib
import io
import os
import tempfile
import unittest

from tools.architecture import check_source, check_tree, main

ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


class TestArchitecture(unittest.TestCase):
    def test_repository(self):
        violations=check_tree(ROOT)
        if violations!=[]:
            self.fail("architecture violations:\n"+"\n".join([str(v) for v in violations]))

    def _rules(self, layer, source, path=None):
        if path==None:
            path=f"{layer}/test.py"
        return [v.rule for v in check_source(layer, path, source)]

    def test_detection(self):
        # R1
        self.assertEqual(self._rules('core', "from services.x import y\n"), ['R1'])
        self.assertEqual(self._rules('core', "import services.x\n"), ['R1'])
        self.assertEqual(self._rules('core', "import os, shared.model\n"), ['R1'])
        self.assertEqual(self._rules('core', "def f():\n    from services.x import y\n"), ['R1'])
        self.assertEqual(self._rules('services', "from shared.model import x\n"), ['R1'])
        self.assertEqual(self._rules('services', "import shared.model\n"), ['R1'])

        # R2
        self.assertEqual(self._rules('plugins', "from api.data import x\n"), ['R2'])
        self.assertEqual(self._rules('services', "import plugins.x\n"), ['R2'])
        self.assertEqual(self._rules('core', "from ui.core import portal\n"), ['R2'])

        # R3
        self.assertEqual(self._rules('plugins', "context.get_connection()\n"), ['R3'])
        self.assertEqual(self._rules('plugins', "c=context\nc.get_connection().cursor()\n"), ['R3', 'R3'])
        self.assertEqual(self._rules('plugins', "exec_raw_sql(context, 'x')\n"), ['R3'])
        self.assertEqual(self._rules('api', "sql.exec_raw_sql(context, 'x')\n"), ['R3'])

        # R4
        self.assertEqual(self._rules('ui', "from flaskext.mysql import MySQL\n"), ['R4'])
        self.assertEqual(self._rules('ui', "from flaskext import mysql\n"), ['R4'])
        self.assertEqual(self._rules('plugins', "import pymysql\n"), ['R4'])
        self.assertEqual(self._rules('api', "from pymysql.cursors import DictCursor\n"), ['R4'])

        # no violation
        self.assertEqual(self._rules('core', "# from services.x import y\n"), [])
        self.assertEqual(self._rules('plugins', "x=\"get_connection()\"\n"), [])
        self.assertEqual(self._rules('services', "from .expression import x\n", path='services/orm/f.py'), [])
        self.assertEqual(self._rules('plugins', "import bank_lib_x\nfrom plugins.x import y\n"), [])
        self.assertEqual(self._rules('api', "from api.data import x\n"), [])
        self.assertEqual(self._rules('shared', "from services.orm import x\n"), [])
        self.assertEqual(self._rules('shared', "from core.context import Context\n"), [])
        self.assertEqual(self._rules('core', "import pymysql\nconnection.cursor()\n"), [])
        self.assertEqual(self._rules('services', "context.get_connection()\n"), [])

    def test_syntax_error(self):
        self.assertEqual(self._rules('plugins', "def f(:\n"), ['SYNTAX'])

    def test_message(self):
        violations=check_source('core', 'core/jinjaenv.py', "import os\n\nfrom services.filesystemtools import x\n")
        self.assertEqual([str(v) for v in violations],
            ["R1 core/jinjaenv.py:3 imports services.filesystemtools (core may import: core)"])

        violations=check_source('plugins', 'plugins/foo.py', "connection=context.get_connection()\n")
        self.assertEqual([str(v) for v in violations],
            ["R3 plugins/foo.py:1 calls get_connection() (no direct SQL in plugins, use DatabaseServices.exec)"])

    def test_only_rules(self):
        source="from api.data import x\nimport pymysql\ncontext.get_connection()\n"
        rules=[v.rule for v in check_source('plugins', 'plugins/foo.py', source, rules=['R3', 'R4'])]
        self.assertEqual(rules, ['R4', 'R3'])

    def _main(self, argv):
        out=io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code=main(argv)
            except SystemExit as err:
                code=err.code
        return (code, out.getvalue())

    def test_cli(self):
        self.assertEqual(self._main(['--root', ROOT]), (0, "architecture check:OK\n"))

        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'p.py'), 'w') as f:
                f.write("import pymysql\nx=context.get_connection()\n")

            code, out=self._main(['--root', ROOT, '--layer', 'plugins', tmp])
            self.assertEqual(code, 1)
            self.assertEqual([line.split(' ')[0] for line in out.splitlines()], ['R4', 'R3'])

            code, out=self._main(['--root', ROOT, '--layer', 'plugins', '--rules', 'r3', '-q', tmp])
            self.assertEqual((code, out), (1, ""))

            # unknown layer outside the root, unknown rule
            self.assertEqual(self._main(['--root', ROOT, tmp])[0], 2)
            self.assertEqual(self._main(['--root', ROOT, '--rules', 'R9'])[0], 2)


if __name__ == '__main__':
    unittest.main()
