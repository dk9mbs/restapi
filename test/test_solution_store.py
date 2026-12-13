"""
Module store with database (see docs/module-store.md, 9): Catalog from
tools/module_catalog.py directly, update, install <module> with a fake
download (local archive instead of GitHub) and install -p from a folder.

Test module: solution 990100 'storetest'. Its rows in api_solution_store and
api_solution are removed after each test. The plugins are copied into a
temporary restapi root (with a link to config.py), not into plugins/.
Needs the mysql client in the PATH (install.sql of the test module).
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

TOOLS=os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'tools'))
ROOT=os.path.dirname(TOOLS)
if not TOOLS in sys.path:
    sys.path.insert(0, TOOLS)

from config import CONFIG
from core.appinfo import AppInfo
from core.fetchxmlparser import FetchXmlParser
from core.plugin import Plugin
from services.database import DatabaseServices
from services.plugin_api import PluginApi

import module_store
import solution
from module_catalog import Catalog

ID=990100
NAME='storetest'
SHA1='1111111111111111111111111111111111111111'
SHA2='2222222222222222222222222222222222222222'
REPO='https://github.com/example/storetest'

INSTALL_SQL=f"""
INSERT IGNORE INTO api_solution(id,name) VALUES ({ID},'{NAME}');
"""


def module_files(solution_id=ID):
    return {
        'solution.json': json.dumps({"solution_id": solution_id, "solution_name": NAME}),
        'database/install.sql': INSTALL_SQL,
        'plugins/storetest_plugin.py': "def execute(context, plugin_context, params, api):\n    pass\n",
        'wwwroot/templates/storetest/a.htm': "<p/>",
    }


def write_folder(folder, files):
    for name, content in files.items():
        path=os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            f.write(content)


def build_archive(files, sha):
    import tarfile
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        for name, content in files.items():
            data=content.encode('utf-8')
            info=tarfile.TarInfo(f"storetest-{sha}/restapi/{name}")
            info.size=len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class FakeGithub:
    def __init__(self, sha, files=None):
        self.sha=sha
        self.files=files if files!=None else module_files()

    def __call__(self, url, headers=None, limit=None):
        if '/commits/' in url:
            return self.sha.encode('ascii')
        if url.startswith('https://codeload.github.com/'):
            return build_archive(self.files, self.sha)
        raise module_store.FetchError(f"{url}: HTTP 404", 404)


class TestSolutionStore(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login('root', 'password')
        self.context=AppInfo.create_context(session_id)
        self.catalog=Catalog(self.context)
        if not self.catalog.available():
            AppInfo.save_context(self.context, True)
            AppInfo.logoff(self.context)
            self.skipTest('tables of the module store missing (install.sql/basedata.sql)')
        self._cleanup()

        self.root=tempfile.mkdtemp()
        os.symlink(os.path.join(ROOT, 'config.py'), os.path.join(self.root, 'config.py'))
        self.folder=tempfile.mkdtemp()

    def tearDown(self):
        if hasattr(self, 'root'):
            shutil.rmtree(self.root)
            shutil.rmtree(self.folder)
        self._cleanup()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _exec(self, fetch):
        rs=DatabaseServices.exec(FetchXmlParser(fetch, self.context), self.context, run_as_system=True, fetch_mode=0)
        result=rs.get_result()
        rs.close()
        return result

    def _cleanup(self):
        for table in ('api_solution_store', 'api_solution'):
            self._exec(f'<restapi type="delete"><table name="{table}"/><filter>'
                f'<condition field="id" value="{ID}"/></filter></restapi>')
        self.context.commit()

    def _create_solution(self):
        self._exec(f'<restapi type="insert"><table name="api_solution"/><fields>'
            f'<field name="id" value="{ID}"/><field name="name" value="{NAME}"/></fields></restapi>')

    def _main(self, argv, fetch=None):
        # the command line has its own connection: release the locks of this one
        self.context.commit()
        stdout=io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stdout):
            rc=solution.main(argv+['--root', self.root, '--yes'], fetch=fetch)
        self.context.commit()
        return rc, stdout.getvalue()

    # ------------------------------------------------------------------ Catalog

    def test_catalog(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')
        self.assertEqual(self.catalog.find(NAME.upper())['id'], ID)
        self.assertEqual(self.catalog.find(str(ID))['name'], NAME)
        self.assertEqual(self.catalog.find('storetest-unknown'), None)

        row=self.catalog.get(ID)
        self.assertEqual((row['repo_url'], row['ref'], row['sub_path'], row['status_id'], row['solution_id']),
            (REPO, 'main', 'restapi', 'AVAILABLE', 2))
        self.assertTrue(row['is_enabled'])

        self.catalog.save(ID, latest_commit=SHA1, status_id='ERROR', status_info='a\nb')
        row=self.catalog.get(ID)
        self.assertEqual((row['latest_commit'], row['status_id'], row['status_info']), (SHA1, 'ERROR', 'a\nb'))

        with self.assertRaises(ValueError):
            self.catalog.save(ID, unknown=1)

        self.assertEqual(self.catalog.installed(ID), None)
        self._create_solution()
        self.catalog.set_installed(ID, SHA1, 'github')
        installed=self.catalog.installed(ID)
        self.assertEqual((installed['installed_commit'], installed['installed_from']), (SHA1, 'github'))
        self.assertNotEqual(installed['installed_on'], None)

    def test_catalog_root_folder(self):
        self.catalog.add(ID, NAME, REPO, 'main', '')
        self.assertIn(self.catalog.get(ID)['sub_path'], (None, ''))

    # ------------------------------------------------------------------ update

    def test_update(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')
        rc, out=self._main(['update', NAME], FakeGithub(SHA1))
        self.assertEqual(rc, 0, out)
        row=self.catalog.get(ID)
        self.assertEqual((row['latest_commit'], row['status_id']), (SHA1, 'AVAILABLE'))
        self.assertNotEqual(row['checked_on'], None)

        self._create_solution()
        self.catalog.set_installed(ID, SHA1, 'github')
        rc, out=self._main(['update', NAME], FakeGithub(SHA2))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.catalog.get(ID)['status_id'], 'UPDATE')
        self.assertIn('upgrade', out)

    def test_update_error(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')

        def fetch(url, headers=None, limit=None):
            raise module_store.FetchError(f"{url}: HTTP 403", 403)

        rc, out=self._main(['update', NAME], fetch)
        self.assertEqual(rc, 1, out)
        row=self.catalog.get(ID)
        self.assertEqual(row['status_id'], 'ERROR')
        self.assertIn('403', row['status_info'])

    # ------------------------------------------------------------------ install <module>

    def test_install_from_store(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')
        rc, out=self._main(['install', NAME], FakeGithub(SHA1))
        self.assertEqual(rc, 0, out)

        installed=self.catalog.installed(ID)
        self.assertEqual((installed['installed_commit'], installed['installed_from']), (SHA1, 'github'))
        row=self.catalog.get(ID)
        self.assertEqual((row['latest_commit'], row['status_id']), (SHA1, 'INSTALLED'))
        self.assertTrue(os.path.isfile(os.path.join(self.root, 'plugins', 'storetest_plugin.py')))
        self.assertTrue(os.path.isfile(os.path.join(self.root, 'wwwroot', 'templates', 'storetest', 'a.htm')))

        # upgrade after a new commit
        rc, out=self._main(['update', NAME], FakeGithub(SHA2))
        self.assertEqual(self.catalog.get(ID)['status_id'], 'UPDATE')
        rc, out=self._main(['upgrade', NAME], FakeGithub(SHA2))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.catalog.installed(ID)['installed_commit'], SHA2)
        self.assertEqual(self.catalog.get(ID)['status_id'], 'INSTALLED')

    def test_install_short_form_dry_run(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')
        rc, out=self._main(['-s', str(ID), '--dry-run'], FakeGithub(SHA1))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.catalog.installed(ID), None)
        self.assertFalse(os.path.exists(os.path.join(self.root, 'plugins')))

    def test_install_wrong_solution_id(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')
        rc, out=self._main(['install', NAME], FakeGithub(SHA1, module_files(ID+1)))
        self.assertEqual(rc, 1, out)
        row=self.catalog.get(ID)
        self.assertEqual(row['status_id'], 'ERROR')
        self.assertIn('solution_id', row['status_info'])
        self.assertEqual(self.catalog.installed(ID), None)

    def test_install_unknown_module(self):
        rc, out=self._main(['install', 'storetest-unknown'], FakeGithub(SHA1))
        self.assertEqual(rc, 1, out)
        self.assertIn('add', out)

    # ------------------------------------------------------------------ install -p

    def test_install_path_with_catalog(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')
        write_folder(self.folder, module_files())
        rc, out=self._main(['-p', self.folder])
        self.assertEqual(rc, 0, out)

        installed=self.catalog.installed(ID)
        self.assertEqual(installed['installed_from'], os.path.realpath(self.folder))
        # NULL in the database, Recordset.get_result() returns NULL as ''
        self.assertEqual(installed['installed_commit'], '')
        row=self.catalog.get(ID)
        self.assertEqual(row['status_id'], 'LOCAL')
        self.assertIn('lokal installiert', row['status_info'])

    def test_install_path_without_catalog(self):
        write_folder(self.folder, module_files())
        rc, out=self._main(['install', '-p', self.folder])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.catalog.installed(ID)['installed_from'], os.path.realpath(self.folder))
        self.assertEqual(self.catalog.get(ID), None)

    # ------------------------------------------------------------------ add

    def test_add(self):
        rc, out=self._main(['add', f"{REPO}/tree/main/restapi"], FakeGithub(SHA1))
        self.assertEqual(rc, 0, out)
        row=self.catalog.get(ID)
        self.assertEqual((row['name'], row['repo_url'], row['ref'], row['sub_path'], row['status_id'], row['solution_id']),
            (NAME, REPO, 'main', 'restapi', 'AVAILABLE', 2))

        # new address of the same module
        rc, out=self._main(['add', REPO, '--ref', 'features/x', '--sub-path', 'restapi'], FakeGithub(SHA1))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.catalog.get(ID)['ref'], 'features/x')

    def test_list_and_show(self):
        self.catalog.add(ID, NAME, REPO, 'main', 'restapi')
        rc, out=self._main(['list'])
        self.assertEqual(rc, 0, out)
        self.assertIn(NAME, out)
        rc, out=self._main(['show', NAME])
        self.assertEqual(rc, 0, out)
        self.assertIn(REPO, out)
        rc, out=self._main(['show', 'storetest-unknown'])
        self.assertEqual(rc, 1, out)


if __name__=='__main__':
    unittest.main()
