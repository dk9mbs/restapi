import unittest

import api_exec_inline_code

#
# Names visible in api_event_handler.inline_code (docs/plugins.md, "Inline-Code"),
# no database
#
class TestInlineCode(unittest.TestCase):
    def _run(self, code):
        params={"input": {"id": 63}, "output": {}}
        api_exec_inline_code.execute("context", {"inline_code": code}, params, "api")
        return params['output']

    def test_top_level(self):
        output=self._run("params['output']['x']=[api, context, 'inline_code' in plugin_context]")
        self.assertEqual(output['x'], ["api", "context", True])

    def test_function_sees_names(self):
        output=self._run("""
def check():
    params['output']['x']=[api, context, 'inline_code' in plugin_context]
check()
""")
        self.assertEqual(output['x'], ["api", "context", True])

    def test_function_sees_imports_and_functions(self):
        output=self._run("""
import json
def text(value):
    return json.dumps(value)
def run():
    params['output']['x']=text(params['input'])
run()
""")
        self.assertEqual(output['x'], '{"id": 63}')

    def test_comprehension(self):
        output=self._run("params['output']['x']=[f'{api}{i}' for i in range(2)]")
        self.assertEqual(output['x'], ["api0", "api1"])

    def test_api_as_parameter(self):
        output=self._run("""
def run(api, params):
    params['output']['x']=api
run(api, params)
""")
        self.assertEqual(output['x'], "api")

    def test_runs_are_separate(self):
        self._run("leftover=1")
        with self.assertRaises(NameError):
            self._run("leftover")


if __name__ == '__main__':
    unittest.main()
