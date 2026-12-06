"""
Module store without database and without network (see docs/module-store.md, 9).
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

TOOLS=os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'tools'))
if not TOOLS in sys.path:
    sys.path.insert(0, TOOLS)

import module_store
from module_store import StoreError
import solution

SHA='0123456789abcdef0123456789abcdef01234567'


def build_archive(entries, top=f"IoTSensorNet-{SHA}"):
    """
    entries: list of (name, kind, data) with kind 'file', 'dir', 'symlink', 'hardlink', 'fifo'.
    The name is used as given (top is not added) when it starts with '!'.
    """
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        info=tarfile.TarInfo(top)
        info.type=tarfile.DIRTYPE
        info.mode=0o755
        archive.addfile(info)
        for name, kind, data in entries:
            name=name[1:] if name.startswith('!') else f"{top}/{name}"
            info=tarfile.TarInfo(name)
            if kind=='file':
                content=data.encode('utf-8')
                info.size=len(content)
                info.mode=0o644
                archive.addfile(info, io.BytesIO(content))
                continue
            if kind=='dir':
                info.type=tarfile.DIRTYPE
                info.mode=0o755
            elif kind=='symlink':
                info.type=tarfile.SYMTYPE
                info.linkname=data
            elif kind=='hardlink':
                info.type=tarfile.LNKTYPE
                info.linkname=data
            elif kind=='fifo':
                info.type=tarfile.FIFOTYPE
            archive.addfile(info)
    return buffer.getvalue()


def module_entries(sub='restapi', solution_id=10000):
    prefix=f"{sub}/" if sub!='' else ''
    return [
        (f"{prefix}solution.json", 'file', json.dumps({"solution_id": solution_id, "solution_name": "IoTSensorNet"})),
        (f"{prefix}database/install.sql", 'file', "SELECT 1;\n"),
        (f"{prefix}plugins/iot_test.py", 'file', "def execute(context, plugin_context, params, api):\n    pass\n"),
        (f"{prefix}wwwroot/templates/iot/a.htm", 'file', "<p/>"),
        ("firmware/main.c", 'file', "int main(){}"),
    ]


class FakeFetch:
    def __init__(self, archive=None, sha=SHA, default_branch='main'):
        self.archive=archive
        self.sha=sha
        self.default_branch=default_branch
        self.urls=[]

    def __call__(self, url, headers=None, limit=None):
        self.urls.append(url)
        if url.startswith('https://api.github.com/') and '/commits/' in url:
            return self.sha.encode('ascii')
        if url.startswith('https://api.github.com/repos/'):
            return json.dumps({"default_branch": self.default_branch}).encode('utf-8')
        if url.startswith('https://codeload.github.com/'):
            return self.archive
        raise module_store.FetchError(f"{url}: HTTP 404", 404)


class TestParseGithubUrl(unittest.TestCase):
    def test_tree_link(self):
        self.assertEqual(module_store.parse_github_url('https://github.com/dk9mbs/IoTSensorNet/tree/master/restapi'),
            ('https://github.com/dk9mbs/IoTSensorNet', 'master', 'restapi'))

    def test_tree_link_deep_folder(self):
        self.assertEqual(module_store.parse_github_url('https://github.com/dk9mbs/x/tree/v1.0/a/b/'),
            ('https://github.com/dk9mbs/x', 'v1.0', 'a/b'))

    def test_tree_link_without_folder(self):
        self.assertEqual(module_store.parse_github_url('https://github.com/dk9mbs/x/tree/main'),
            ('https://github.com/dk9mbs/x', 'main', ''))

    def test_repository(self):
        self.assertEqual(module_store.parse_github_url('https://github.com/dk9mbs/restapi.bank'),
            ('https://github.com/dk9mbs/restapi.bank', None, ''))
        self.assertEqual(module_store.parse_github_url('https://github.com/dk9mbs/restapi.bank/'),
            ('https://github.com/dk9mbs/restapi.bank', None, ''))

    def test_git_suffix(self):
        self.assertEqual(module_store.parse_github_url('https://github.com/dk9mbs/tuxlog.git'),
            ('https://github.com/dk9mbs/tuxlog', None, ''))

    def test_invalid(self):
        for link in ['http://github.com/dk9mbs/x', 'https://gitlab.com/dk9mbs/x', 'https://github.com/dk9mbs',
                'https://github.com.evil.org/dk9mbs/x', 'https://user@github.com/dk9mbs/x',
                'https://github.com/dk9mbs/x/tree/master/../etc', 'https://github.com/dk9mbs/x/blob/master/a',
                'https://github.com/dk9mbs/x?a=1', 'https://github.com/dk 9mbs/x', 'https://github.com/../x',
                'https://github.com/dk9mbs/x/tree/master/a/%2e%2e/b', 'ftp://github.com/dk9mbs/x', None]:
            with self.assertRaises(StoreError, msg=link):
                module_store.parse_github_url(link)

    def test_sub_path(self):
        self.assertEqual(module_store.check_sub_path(None), '')
        self.assertEqual(module_store.check_sub_path(''), '')
        self.assertEqual(module_store.check_sub_path('./restapi/'), 'restapi')
        for path in ['/restapi', '../x', 'a/../../b', 'a\\b']:
            with self.assertRaises(StoreError, msg=path):
                module_store.check_sub_path(path)

    def test_ref(self):
        self.assertEqual(module_store.check_ref('features/plugin-api'), 'features/plugin-api')
        for ref in ['', None, '../x', '-x', 'a b', 'a;b']:
            with self.assertRaises(StoreError, msg=ref):
                module_store.check_ref(ref)


class TestGithub(unittest.TestCase):
    def test_resolve_commit(self):
        fetch=FakeFetch()
        self.assertEqual(module_store.resolve_commit('https://github.com/dk9mbs/x', 'features/a', fetch=fetch), SHA)
        self.assertEqual(fetch.urls, ['https://api.github.com/repos/dk9mbs/x/commits/features/a'])

    def test_resolve_commit_invalid_answer(self):
        with self.assertRaises(StoreError):
            module_store.resolve_commit('https://github.com/dk9mbs/x', 'main', fetch=FakeFetch(sha='<html>'))

    def test_resolve_commit_not_found(self):
        def fetch(url, headers=None, limit=None):
            raise module_store.FetchError("HTTP 404", 404)
        with self.assertRaises(StoreError):
            module_store.resolve_commit('https://github.com/dk9mbs/x', 'main', fetch=fetch)

    def test_default_branch(self):
        self.assertEqual(module_store.default_branch('https://github.com/dk9mbs/x', fetch=FakeFetch()), 'main')


class TestExtract(unittest.TestCase):
    def setUp(self):
        self.target=tempfile.mkdtemp()
        self.outside=tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.target)
        shutil.rmtree(self.outside)

    def files(self):
        result=[]
        for folder, dirs, files in os.walk(self.target):
            for name in files:
                result.append(os.path.relpath(os.path.join(folder, name), self.target))
        return sorted(result)

    def test_sub_path_only(self):
        fetch=FakeFetch(build_archive(module_entries()))
        count=module_store.download('https://github.com/dk9mbs/IoTSensorNet', SHA, 'restapi', self.target, fetch=fetch)
        self.assertEqual(count, 4)
        self.assertEqual(self.files(), ['database/install.sql', 'plugins/iot_test.py', 'solution.json',
            'wwwroot/templates/iot/a.htm'])
        self.assertEqual(fetch.urls, [f"https://codeload.github.com/dk9mbs/IoTSensorNet/tar.gz/{SHA}"])

    def test_root_folder(self):
        module_store.extract(build_archive(module_entries('')), '', self.target)
        self.assertIn('solution.json', self.files())
        self.assertIn('firmware/main.c', self.files())

    def test_missing_sub_path(self):
        with self.assertRaises(StoreError):
            module_store.extract(build_archive(module_entries()), 'other', self.target)

    def test_unsafe_entries(self):
        entries=module_entries()+[
            ("restapi/../../escape.txt", 'file', "x"),
            ("!/tmp/absolute.txt", 'file', "x"),
            ("restapi/plugins/link.py", 'symlink', "/etc/passwd"),
            ("restapi/plugins/hard.py", 'hardlink', "/etc/passwd"),
            ("restapi/plugins/fifo", 'fifo', None),
        ]
        archive=build_archive(entries)
        module_store.extract(archive, 'restapi', self.target)
        self.assertEqual(self.files(), ['database/install.sql', 'plugins/iot_test.py', 'solution.json',
            'wwwroot/templates/iot/a.htm'])
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.target), 'escape.txt')))

    def test_absolute_entry(self):
        top=f"IoTSensorNet-{SHA}"
        archive=build_archive(module_entries()+[(f"!/{top}/restapi/plugins/absolute.py", 'file', "x"),
            ("!/tmp/absolute.txt", 'file', "x")], top=top)
        module_store.extract(archive, 'restapi', self.target)
        self.assertNotIn('plugins/absolute.py', self.files())
        self.assertIn('plugins/iot_test.py', self.files())

    def test_invalid_archive(self):
        with self.assertRaises(StoreError):
            module_store.extract(b"no archive", 'restapi', self.target)

    def test_invalid_sha(self):
        with self.assertRaises(StoreError):
            module_store.download('https://github.com/dk9mbs/x', 'master', '', self.target, fetch=FakeFetch(b''))


class TestSolutionJson(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.folder)

    def write(self, text):
        with open(os.path.join(self.folder, 'solution.json'), 'w') as f:
            f.write(text)

    def test_valid(self):
        self.write('{"solution_id": 10001, "solution_name": "tuxlog"}')
        self.assertEqual(module_store.read_solution_json(self.folder), (10001, 'tuxlog'))

    def test_misspelled(self):
        self.write('{"solition_id": 10001, "solution_name": "tuxlog"}')
        with self.assertRaisesRegex(StoreError, 'solution_id'):
            module_store.read_solution_json(self.folder)

    def test_missing_file(self):
        with self.assertRaisesRegex(StoreError, 'missing solution.json'):
            module_store.read_solution_json(self.folder)

    def test_invalid_json(self):
        self.write('{"solution_id": ')
        with self.assertRaises(StoreError):
            module_store.read_solution_json(self.folder)

    def test_id_no_number(self):
        for value in ['"10001"', 'true', '1.5', 'null']:
            self.write('{"solution_id": %s, "solution_name": "tuxlog"}' % value)
            with self.assertRaises(StoreError, msg=value):
                module_store.read_solution_json(self.folder)

    def test_missing_name(self):
        self.write('{"solution_id": 10001}')
        with self.assertRaises(StoreError):
            module_store.read_solution_json(self.folder)


class TestStatus(unittest.TestCase):
    def test_status(self):
        s=module_store.status_for
        self.assertEqual(s(None, SHA, None, installed=False), 'AVAILABLE')
        self.assertEqual(s(None, SHA, 'github'), 'LOCAL')
        self.assertEqual(s('', SHA, '/src/x'), 'LOCAL')
        self.assertEqual(s(SHA, SHA, 'github'), 'INSTALLED')
        self.assertEqual(s(SHA, SHA, '/src/x'), 'INSTALLED')
        self.assertEqual(s(SHA, 'f'*40, 'github'), 'UPDATE')
        self.assertEqual(s(SHA, None, 'github'), 'INSTALLED')
        self.assertEqual(s(SHA, None, '/src/x'), 'LOCAL')


class TestLocalCommit(unittest.TestCase):
    def test_no_git(self):
        folder=tempfile.mkdtemp()
        try:
            self.assertEqual(module_store.local_commit(folder), None)
        finally:
            shutil.rmtree(folder)

    @unittest.skipIf(shutil.which('git')==None, 'git not installed')
    def test_git(self):
        folder=tempfile.mkdtemp()
        try:
            env=dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.org',
                GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.org')
            def git(*args):
                subprocess.run(['git', '-C', folder]+list(args), check=True, env=env,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            git('init', '-q', '-b', 'main')
            os.mkdir(os.path.join(folder, 'restapi'))
            with open(os.path.join(folder, 'restapi', 'solution.json'), 'w') as f:
                f.write('{}')
            git('add', '.')
            git('commit', '-q', '-m', 'x')

            sha, branch, dirty=module_store.local_commit(os.path.join(folder, 'restapi'))
            self.assertEqual(len(sha), 40)
            self.assertEqual(branch, 'main')
            self.assertFalse(dirty)

            # changes outside the module folder do not count
            with open(os.path.join(folder, 'other.txt'), 'w') as f:
                f.write('x')
            self.assertFalse(module_store.local_commit(os.path.join(folder, 'restapi'))[2])

            with open(os.path.join(folder, 'restapi', 'new.py'), 'w') as f:
                f.write('x')
            self.assertTrue(module_store.local_commit(os.path.join(folder, 'restapi'))[2])
        finally:
            shutil.rmtree(folder)


class TestCommandLine(unittest.TestCase):
    def test_shortcuts(self):
        t=solution.translate_shortcuts
        self.assertEqual(t(['-p', '/x/restapi']), ['install', '-p', '/x/restapi'])
        self.assertEqual(t(['--path=/x']), ['install', '--path=/x'])
        self.assertEqual(t(['-p', '/x', '--yes']), ['install', '-p', '/x', '--yes'])
        self.assertEqual(t(['-s', 'tuxlog']), ['install', 'tuxlog'])
        self.assertEqual(t(['-s', 'tuxlog', '-s', '10000', '-y']), ['install', 'tuxlog', '10000', '-y'])
        self.assertEqual(t(['--store=tuxlog']), ['install', 'tuxlog'])
        self.assertEqual(t(['list']), ['list'])
        self.assertEqual(t(['install', '-p', '/x']), ['install', '-p', '/x'])

    def test_parse(self):
        args=solution.parse_args(['-p', '/x/restapi'])
        self.assertEqual((args.command, args.path, args.modules), ('install', '/x/restapi', []))
        self.assertFalse(args.yes)

        args=solution.parse_args(['-s', 'tuxlog', '--yes', '--dry-run', '--root', '/opt/restapi'])
        self.assertEqual((args.command, args.modules, args.yes, args.dry_run, args.root),
            ('install', ['tuxlog'], True, True, '/opt/restapi'))

        args=solution.parse_args(['update'])
        self.assertEqual((args.command, args.modules), ('update', []))
        self.assertEqual(args.root, os.path.dirname(TOOLS))

        args=solution.parse_args(['add', 'https://github.com/dk9mbs/x', '--ref', 'main', '--sub-path', 'restapi'])
        self.assertEqual((args.link, args.ref, args.sub_path), ('https://github.com/dk9mbs/x', 'main', 'restapi'))

        args=solution.parse_args(['upgrade', 'tuxlog', '10000'])
        self.assertEqual(args.modules, ['tuxlog', '10000'])

    def test_usage_errors(self):
        for argv in [[], ['bogus'], ['install'], ['install', 'tuxlog', '-p', '/x'], ['show'], ['add'],
                ['list', '--unknown'], ['-x']]:
            stderr=io.StringIO()
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(solution.main(argv), 2, msg=argv)

    def test_help(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(solution.main(['-h']), 0)

    def test_install_path_dry_run(self):
        root=tempfile.mkdtemp()
        folder=tempfile.mkdtemp()
        try:
            module_store.extract(build_archive(module_entries()), 'restapi', folder)
            with open(os.path.join(folder, 'plugins', 'iot_bad.py'), 'w') as f:
                f.write("from core.appinfo import AppInfo\n")
            stdout=io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(solution.main(['-p', folder, '--dry-run', '--root', root]), 0)
            self.assertIn('IoTSensorNet (10000)', stdout.getvalue())
            self.assertIn('plugins/iot_bad.py', stdout.getvalue())
            # nothing copied
            self.assertEqual(os.listdir(root), [])
        finally:
            shutil.rmtree(root)
            shutil.rmtree(folder)

    def test_install_path_invalid_folder(self):
        folder=tempfile.mkdtemp()
        try:
            with open(os.path.join(folder, 'solution.json'), 'w') as f:
                f.write('{"solition_id": 10000, "solution_name": "x"}')
            stdout=io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(solution.main(['-p', folder, '--yes', '--root', folder]), 1)
            self.assertIn('solution_id', stdout.getvalue())
        finally:
            shutil.rmtree(folder)

    def test_install_folder_copies(self):
        root=tempfile.mkdtemp()
        folder=tempfile.mkdtemp()
        try:
            module_store.extract(build_archive(module_entries()), 'restapi', folder)
            os.mkdir(os.path.join(folder, 'plugins', '__pycache__'))
            calls=[]
            original=solution.run_mysql
            solution.run_mysql=lambda config, arguments, stdin_file=None, verbose=False: calls.append((arguments, stdin_file)) or 0
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    result=solution.install_folder(folder, root, mysql_config={})
            finally:
                solution.run_mysql=original
            self.assertEqual(result[:2], (10000, 'IoTSensorNet'))
            self.assertEqual(calls, [([], os.path.join(os.path.realpath(folder), 'database', 'install.sql')),
                (['-e', 'call api_proc_prepare_api_tables();'], None)])
            self.assertEqual(os.listdir(os.path.join(root, 'plugins')), ['iot_test.py'])
            self.assertTrue(os.path.isfile(os.path.join(root, 'wwwroot', 'templates', 'iot', 'a.htm')))
        finally:
            shutil.rmtree(root)
            shutil.rmtree(folder)

    def test_install_folder_mysql_error(self):
        root=tempfile.mkdtemp()
        folder=tempfile.mkdtemp()
        try:
            module_store.extract(build_archive(module_entries()), 'restapi', folder)
            original=solution.run_mysql
            solution.run_mysql=lambda config, arguments, stdin_file=None, verbose=False: 1
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(solution.InstallError):
                        solution.install_folder(folder, root, mysql_config={})
            finally:
                solution.run_mysql=original
            # nothing copied after an error in install.sql
            self.assertFalse(os.path.exists(os.path.join(root, 'plugins')))
        finally:
            shutil.rmtree(root)
            shutil.rmtree(folder)

    def test_option_value(self):
        self.assertEqual(solution._option_value('pa ss'), '"pa ss"')
        self.assertEqual(solution._option_value('pa"ss'), "'pa\"ss'")
        self.assertEqual(solution._option_value('a\\b'), '"a\\\\b"')
        with self.assertRaises(solution.InstallError):
            solution._option_value('a"\'b')


if __name__=='__main__':
    unittest.main()
