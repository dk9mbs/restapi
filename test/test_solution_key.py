import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

TOOLS=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
if not TOOLS in sys.path:
    sys.path.insert(0, TOOLS)

import solution

#
# tools/solution.py stores solution_key in api_solution, so AI agents of the
# solution find ai/<solution_key>/CLAUDE.md (docs/ai-agent.md, 4.5). No database:
# the mysql client is replaced.
#
class TestSolutionKey(unittest.TestCase):
    def setUp(self):
        self._tmp=tempfile.TemporaryDirectory()
        self.root=os.path.join(self._tmp.name, 'restapi')
        for folder in ('plugins', 'wwwroot', 'ai'):
            os.makedirs(os.path.join(self.root, folder))

    def tearDown(self):
        self._tmp.cleanup()

    def _module(self, with_ai):
        folder=os.path.join(self._tmp.name, 'module')
        os.makedirs(os.path.join(folder, 'database'))
        with open(os.path.join(folder, 'database', 'install.sql'), 'w') as f:
            f.write("SELECT 1;\n")
        with open(os.path.join(folder, 'solution.json'), 'w') as f:
            json.dump({"solution_id": 4711, "solution_name": "Test", "solution_key": "testsol"}, f)
        if with_ai:
            os.makedirs(os.path.join(folder, 'ai'))
            with open(os.path.join(folder, 'ai', 'CLAUDE.md'), 'w') as f:
                f.write("regeln")
        return folder

    def _statements(self, folder):
        with mock.patch.object(solution, 'run_mysql', return_value=0) as mysql, \
                contextlib.redirect_stdout(io.StringIO()):
            solution.install_folder(folder, self.root, mysql_config={"user": "x"})
        return [call.args[1] for call in mysql.call_args_list]

    def test_with_ai_folder(self):
        statements=self._statements(self._module(True))
        self.assertEqual(statements[1], ['-e', "call api_proc_prepare_api_tables(); "
            "UPDATE api_solution SET solution_key='testsol' WHERE id=4711;"])

    def test_without_ai_folder(self):
        statements=self._statements(self._module(False))
        self.assertEqual(statements[1], ['-e', 'call api_proc_prepare_api_tables();'])


if __name__ == '__main__':
    unittest.main()
