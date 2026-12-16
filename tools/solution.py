"""
Package manager for solutions (modules) of the restapi (see docs/module-store.md, 7
and docs/solutions.md).

    python tools/solution.py list
    python tools/solution.py show <module>
    python tools/solution.py update [<module> ...]
    python tools/solution.py install <module> [...]      (short: -s <module>)
    python tools/solution.py install -p <folder>         (short: -p <folder>)
    python tools/solution.py upgrade [<module> ...]
    python tools/solution.py add <github-link> [--ref <ref>] [--sub-path <path>]

Return value: 0 OK, 1 error, 2 wrong call. Warnings of the architecture check
do not change the return value.
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

TOOLS_DIR=os.path.dirname(os.path.realpath(__file__))
ROOT_DIR=os.path.dirname(TOOLS_DIR)
for _path in (ROOT_DIR, TOOLS_DIR):
    if not _path in sys.path:
        sys.path.insert(0, _path)

import module_store
from module_store import StoreError
from architecture import ALL_RULES, check_file, plugin_modules

COMMANDS=['list', 'show', 'update', 'install', 'upgrade', 'add']

# core rows of api_solution (restapi, customizing, system), not shown by list
CORE_SOLUTIONS=[1, 2, 3]

RC_OK=0
RC_ERROR=1
RC_USAGE=2


class InstallError(Exception):
    pass


class UsageError(Exception):
    pass


def line(char='='):
    print(char*80)


def short(sha):
    if sha==None or sha=='':
        return '-'
    return sha[:10]


"""
Ask like apt, --yes answers yes. Without terminal input the answer is no.
"""
def confirm(args, question):
    if args.yes:
        return True
    try:
        answer=input(f"{question} [y/N] ")
    except EOFError:
        print("")
        return False
    return answer.strip().lower() in ('y', 'yes', 'j', 'ja')


# ------------------------------------------------------------------ installation from a folder (7.1.3)

"""
Check the plugins of the solution with all rules (docs/architecture-test.md),
plugins import only shared and plugins (R1, stage 5 of docs/plugin-api.md).
Violations are only warnings, the import goes on.
For R6 the plugins of the solution and the plugins in <restapi>/plugins/ are known.
"""
def check_plugins(source_plugin_path, target_plugin_path):
    warnings=[]
    if os.path.isdir(source_plugin_path):
        files=[]
        for path in [target_plugin_path, source_plugin_path]:
            if os.path.isdir(path):
                files+=[os.path.join(path, f) for f in sorted(os.listdir(path)) if f.endswith('.py')]
        modules=plugin_modules(files)

        for plugin in sorted(os.listdir(source_plugin_path)):
            source_file=os.path.join(source_plugin_path, plugin)
            if plugin.endswith('.py') and os.path.isfile(source_file):
                try:
                    warnings+=check_file('plugins', source_file, path=f"plugins/{plugin}",
                        rules=ALL_RULES, plugin_modules=modules)
                except (OSError, UnicodeDecodeError) as err:
                    warnings.append(f"plugins/{plugin} cannot be read: {err}")

    return [str(w) for w in warnings]


"""
Steps 1 and 2 of install_folder: solution.json and architecture check.
Returns (solution_id, solution_name, warnings), raises InstallError.
Changes nothing (used by --dry-run).
"""
def check_folder(path, root):
    try:
        solution_id, name=module_store.read_solution_json(path)
        # a folder ai/ needs solution_key (docs/core-ai-preparation.md, 6)
        if os.path.isdir(os.path.join(path, 'ai')):
            module_store.read_solution_key(path)
    except StoreError as err:
        raise InstallError(str(err))

    warnings=check_plugins(os.path.join(path, 'plugins'), os.path.join(root, 'plugins'))
    return (solution_id, name, warnings)


def _option_value(value):
    value=str(value)
    if '\n' in value or '\r' in value:
        raise InstallError("database credentials in config.py contain a line break")
    value=value.replace('\\', '\\\\')
    if not '"' in value:
        return f'"{value}"'
    if not "'" in value:
        return f"'{value}'"
    raise InstallError("database password contains both kinds of quotes, the mysql client cannot read it from an option file")


"""
Run the mysql client. The credentials come from a temporary option file
(--defaults-extra-file, readable only by the user, deleted afterwards),
not from the command line.
"""
def run_mysql(mysql_config, arguments, stdin_file=None, verbose=False):
    fd, option_file=tempfile.mkstemp(prefix='restapi-mysql-', suffix='.cnf')
    try:
        with os.fdopen(fd, 'w') as f:
            f.write("[client]\n")
            f.write(f"user={_option_value(mysql_config['user'])}\n")
            f.write(f"password={_option_value(mysql_config['password'])}\n")
            f.write(f"host={_option_value(mysql_config['host'])}\n")
            if 'port' in mysql_config:
                f.write(f"port={int(mysql_config['port'])}\n")

        command=['mysql', f"--defaults-extra-file={option_file}"]
        if verbose:
            command.append('-vv')
        command+=arguments+[mysql_config['database']]

        stdin=open(stdin_file, 'rb') if stdin_file!=None else subprocess.DEVNULL
        try:
            result=subprocess.run(command, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as err:
            raise InstallError(f"mysql client cannot be started (is it in the PATH?): {err}")
        finally:
            if stdin_file!=None:
                stdin.close()

        output=result.stdout.decode('utf-8', 'replace').strip()
        if output!='':
            print(output)
        return result.returncode
    finally:
        os.unlink(option_file)


def copy_plugins(source_plugin_path, target_plugin_path):
    if not os.path.isdir(source_plugin_path):
        print("plugin directory in source not found")
        return False

    os.makedirs(target_plugin_path, exist_ok=True)
    for plugin in sorted(os.listdir(source_plugin_path)):
        source_file=os.path.join(source_plugin_path, plugin)
        # plugins/ has no subfolders (e.g. __pycache__ from local test runs)
        if os.path.isdir(source_file):
            continue
        target_file=os.path.join(target_plugin_path, plugin)
        print(f"{source_file} -> {target_file}")
        shutil.copyfile(source_file, target_file)

    return True


def copy_wwwroot(source_wwwroot_path, target_wwwroot_path):
    if not os.path.isdir(source_wwwroot_path):
        print("wwwroot directory in source not found")
        return False

    for folder, dirs, files in os.walk(source_wwwroot_path):
        relative=os.path.relpath(folder, source_wwwroot_path)
        target_folder=os.path.normpath(os.path.join(target_wwwroot_path, relative))
        os.makedirs(target_folder, exist_ok=True)
        for name in sorted(files):
            target_file=os.path.join(target_folder, name)
            print(f"copyfile: {target_file}")
            shutil.copyfile(os.path.join(folder, name), target_file)

    return True


"""
Context files of a solution (docs/core-ai-preparation.md, 6): ai/ of the module
replaces <restapi>/ai/<solution_key>/ completely (delete, then copy), so files
removed in the module are removed here too. Other solutions are not touched.
Only regular files are copied, symbolic links are skipped.
Returns the target folder, None without ai/.
"""
def copy_ai(source_ai_path, target_ai_root, solution_key):
    if not os.path.isdir(source_ai_path):
        return None

    target_ai_root=os.path.realpath(target_ai_root)
    target=os.path.join(target_ai_root, solution_key)
    if os.path.dirname(os.path.realpath(target))!=target_ai_root:
        raise InstallError(f"ai/{solution_key} is not a folder below {target_ai_root}")

    if os.path.islink(target):
        os.unlink(target)
    elif os.path.isdir(target):
        shutil.rmtree(target)
    os.makedirs(target)

    for folder, dirs, files in os.walk(source_ai_path):
        dirs[:]=[d for d in sorted(dirs) if not os.path.islink(os.path.join(folder, d))]
        relative=os.path.relpath(folder, source_ai_path)
        target_folder=os.path.normpath(os.path.join(target, relative))
        os.makedirs(target_folder, exist_ok=True)
        for name in sorted(files):
            source_file=os.path.join(folder, name)
            if os.path.islink(source_file) or not os.path.isfile(source_file):
                print(f"skipped (no regular file): {source_file}")
                continue
            target_file=os.path.join(target_folder, name)
            print(f"copyfile: {target_file}")
            shutil.copyfile(source_file, target_file)

    return target


"""
Install a module folder (docs/module-store.md, 7.1.3):
1. check solution.json, 2. architecture check, 3. install.sql with the mysql client,
4. api_proc_prepare_api_tables(), 5. copy plugins and wwwroot, 6. ai/ to ai/<solution_key>/.
warn gets every warning of the architecture check.
Returns (solution_id, solution_name, warnings), raises InstallError.
"""
def install_folder(path, root, warn=None, mysql_config=None, verbose=False):
    path=os.path.realpath(path)
    solution_id, name, warnings=check_folder(path, root)
    if warn!=None:
        for warning in warnings:
            warn(warning)

    install_sql=os.path.join(path, 'database', 'install.sql')
    if not os.path.isfile(install_sql):
        raise InstallError(f"missing database/install.sql in {path}")

    if mysql_config==None:
        mysql_config=load_config(root)['mysql']

    line()
    print("| updating the database ...")
    line()
    if run_mysql(mysql_config, [], install_sql, verbose)!=0:
        raise InstallError("error in database/install.sql (see the output of the mysql client above)")

    # add the system fields (sys_row_id) to the tables the solution registered in api_table.
    # With a folder ai/ also store solution_key, AI agents of the solution read
    # ai/<solution_key>/CLAUDE.md (docs/ai-agent.md, 4.5). Both values were checked
    # by check_folder (int, a-z0-9_).
    statement='call api_proc_prepare_api_tables();'
    if os.path.isdir(os.path.join(path, 'ai')):
        key=module_store.read_solution_key(path)
        statement+=f" UPDATE api_solution SET solution_key='{key}' WHERE id={int(solution_id)};"
    line()
    print("| adding the system fields (sys_row_id) ...")
    line()
    if run_mysql(mysql_config, ['-e', statement], None, verbose)!=0:
        raise InstallError("error while adding the system fields (procedure api_proc_prepare_api_tables)")

    line()
    print("| installing the plugins and wwwroot files ...")
    line()
    copy_plugins(os.path.join(path, 'plugins'), os.path.join(root, 'plugins'))
    copy_wwwroot(os.path.join(path, 'wwwroot'), os.path.join(root, 'wwwroot'))

    if os.path.isdir(os.path.join(path, 'ai')):
        line()
        print("| installing the context files (ai/) ...")
        line()
        try:
            key=module_store.read_solution_key(path)
        except StoreError as err:
            raise InstallError(str(err))
        copy_ai(os.path.join(path, 'ai'), os.path.join(root, 'ai'), key)

    return (solution_id, name, warnings)


def print_architecture_warnings(warnings):
    line()
    if warnings==[]:
        print("| architecture check:OK")
    else:
        print("| architecture warnings (see docs/architecture-test.md) ...")
        line()
        for warning in warnings:
            print(warning)
    line()


def print_next_steps():
    print("")
    print("Next steps:")
    print("  python tools/metadata.py -u <restapi_user> -p <restapi_password>   (if tables or fields changed)")
    print("  ./services.sh restart")


# ------------------------------------------------------------------ database session

"""
config.py of the restapi in root
"""
def load_config(root):
    file_name=os.path.join(root, 'config.py')
    if not os.path.isfile(file_name):
        raise InstallError(f"missing config.py in {root}")
    spec=importlib.util.spec_from_file_location('restapi_config', file_name)
    config=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    return config.CONFIG['default']


"""
System login with a context, catalog of the module store (7.1.2).
Committed and logged off by close().
"""
class Session:
    def __init__(self, root):
        from core.appinfo import AppInfo
        from core.plugin import Plugin
        from services.plugin_api import PluginApi
        from module_catalog import Catalog

        self._appinfo=AppInfo
        AppInfo.init('solution', load_config(root))
        Plugin.register_api(PluginApi)
        user=AppInfo.system_credentials()
        if user==None:
            raise InstallError("system user not found")
        session_id=AppInfo.login(user['username'], user['password'])
        if session_id==None:
            raise InstallError("login of the system user failed")
        self.context=AppInfo.create_context(session_id)
        self.catalog=Catalog(self.context)

    def close(self, commit=True):
        try:
            self.context.close(rollback=not commit)
        finally:
            self._appinfo.logoff(self.context)


def open_session(root):
    try:
        return Session(root)
    except InstallError:
        raise
    except Exception as err:
        raise InstallError(f"cannot connect to the database: {err}")


# ------------------------------------------------------------------ commands

"""
list: catalog and installed solutions
"""
def cmd_list(args, session, fetch=None):
    catalog=session.catalog
    catalog.check()

    rows=[]
    ids=[]
    installed={row['id']: row for row in catalog.installed_all()}
    for row in catalog.all():
        ids.append(row['id'])
        solution=installed.get(row['id'])
        rows.append((row['id'], row['name'], row['status_id'],
            short(solution['installed_commit']) if solution else '-',
            short(row['latest_commit']),
            (solution['installed_from'] or '-') if solution else '-'))

    for id, solution in installed.items():
        if id in ids or id in CORE_SOLUTIONS:
            continue
        rows.append((id, solution['name'], '-', short(solution['installed_commit']), '-',
            solution['installed_from'] or '-'))

    print(f"{'ID':>6}  {'Name':<20} {'Status':<10} {'Installed':<11} {'Latest':<11} Source")
    for row in sorted(rows, key=lambda r: r[0]):
        print(f"{row[0]:>6}  {row[1]:<20} {row[2]:<10} {row[3]:<11} {row[4]:<11} {row[5]}")

    return RC_OK


def _find_installed(catalog, module):
    module=str(module).strip()
    for row in catalog.installed_all():
        if (module.isdigit() and int(module)==row['id']) or row['name'].lower()==module.lower():
            return row
    return None


"""
show: details of modules
"""
def cmd_show(args, session, fetch=None):
    catalog=session.catalog
    catalog.check()

    rc=RC_OK
    for module in args.modules:
        row=catalog.find(module)
        solution=catalog.installed(row['id']) if row!=None else _find_installed(catalog, module)
        if row==None and solution==None:
            print(f"{module}: unknown module (neither in the catalog nor installed)")
            rc=RC_ERROR
            continue

        line()
        if row!=None:
            print(f"Module..........: {row['name']} ({row['id']})")
            print(f"Description.....: {row['description'] or ''}")
            print(f"Repository......: {row['repo_url']}")
            print(f"Ref.............: {row['ref']}")
            print(f"Sub path........: {row['sub_path'] or ''}")
            print(f"Latest commit...: {row['latest_commit'] or '-'}")
            print(f"Checked on......: {row['checked_on'] or '-'}")
            print(f"Status..........: {row['status_id']}")
            print(f"Enabled.........: {'yes' if row['is_enabled'] else 'no'}")
            print(f"Catalog row of..: solution {row['solution_id']}")
            if row['status_info']:
                print(f"Info............: {row['status_info']}")
        else:
            print(f"Module..........: {solution['name']} ({solution['id']}), not in the catalog")

        if solution!=None:
            print(f"Installed commit: {solution['installed_commit'] or '-'}")
            print(f"Installed on....: {solution['installed_on'] or '-'}")
            print(f"Installed from..: {solution['installed_from'] or '-'}")
        else:
            print("Installed.......: no")

    return rc


def _rows_for(catalog, modules, only_enabled=True):
    if modules==None or modules==[]:
        return [row for row in catalog.all() if (row['is_enabled'] or not only_enabled)]

    rows=[]
    for module in modules:
        row=catalog.find(module)
        if row==None:
            raise InstallError(f"{module}: not in the catalog (add it with: solution.py add <github-link>)")
        rows.append(row)
    return rows


"""
update: latest commits from GitHub, installs nothing (7.4)
"""
def cmd_update(args, session, fetch=module_store.http_fetch):
    catalog=session.catalog
    catalog.check()

    from module_catalog import now
    rc=RC_OK
    updates=0
    for row in _rows_for(catalog, args.modules):
        id=row['id']
        try:
            sha=module_store.resolve_commit(row['repo_url'], row['ref'], fetch=fetch)
        except StoreError as err:
            catalog.save(id, checked_on=now(), status_id=module_store.STATUS_ERROR, status_info=str(err))
            catalog.commit()
            print(f"{row['name']:<20} ERROR      {err}")
            rc=RC_ERROR
            continue

        solution=catalog.installed(id)
        status=module_store.status_for(solution['installed_commit'] if solution else None, sha,
            solution['installed_from'] if solution else None, solution!=None)
        values={'latest_commit': sha, 'checked_on': now(), 'status_id': status}
        if status!=module_store.STATUS_LOCAL:
            values['status_info']=''
        catalog.save(id, **values)
        catalog.commit()

        if status==module_store.STATUS_UPDATE:
            updates+=1
        print(f"{row['name']:<20} {status:<10} {short(sha)}")

    print("")
    if updates>0:
        print(f"{updates} module(s) with an update: python tools/solution.py upgrade")
    else:
        print("no updates")
    return rc


"""
install <module> from the store (7.2). Returns the return value.
"""
def install_from_store(args, session, row, fetch=module_store.http_fetch):
    from module_catalog import now
    catalog=session.catalog
    id=row['id']

    line()
    print(f"| {row['name']} ({id}) from {row['repo_url']} ref {row['ref']} folder {row['sub_path'] or '/'}")
    line()

    temp=tempfile.mkdtemp(prefix='restapi-store-')
    try:
        folder=os.path.join(temp, 'module')
        try:
            sub_path=module_store.check_sub_path(row['sub_path'])
            sha=module_store.resolve_commit(row['repo_url'], row['ref'], fetch=fetch)
            module_store.download(row['repo_url'], sha, sub_path, folder, fetch=fetch)
            solution_id, name, warnings=check_folder(folder, args.root)
            if solution_id!=id:
                raise InstallError(f"solution_id {solution_id} in solution.json differs from the id {id} "
                    "of the module in the catalog")

            print(f"Module..........: {name} ({solution_id})")
            print(f"Source..........: {row['repo_url']} ({row['ref']})")
            print(f"Commit..........: {sha}")
            if args.dry_run:
                print_architecture_warnings(warnings)
                print("dry run: nothing installed")
                return RC_OK

            if not confirm(args, f"Install {name} ({short(sha)})?"):
                print("aborted")
                return RC_ERROR

            # no open transaction while the mysql client changes the database
            catalog.commit()
            install_folder(folder, args.root, verbose=args.loglevel!=None)
        except (StoreError, InstallError) as err:
            catalog.save(id, status_id=module_store.STATUS_ERROR, status_info=str(err))
            catalog.commit()
            print(f"*** {row['name']}: {err}")
            return RC_ERROR

        if catalog.installed(id)==None:
            message=f"install.sql of the module created no row {id} in api_solution, state not saved"
            catalog.save(id, latest_commit=sha, checked_on=now(), status_id=module_store.STATUS_ERROR,
                status_info=message)
            catalog.commit()
            print(f"*** {row['name']}: {message}")
            return RC_ERROR

        catalog.set_installed(id, sha, module_store.SOURCE_GITHUB)
        catalog.save(id, latest_commit=sha, checked_on=now(), status_id=module_store.STATUS_INSTALLED,
            status_info='\n'.join(warnings))
        catalog.commit()
        print_architecture_warnings(warnings)
        print(f"{row['name']} {short(sha)} installed")
        return RC_OK
    finally:
        shutil.rmtree(temp, ignore_errors=True)


"""
install -p <folder> from the file system (7.3)
"""
def install_path(args):
    folder=os.path.realpath(args.path)
    try:
        solution_id, name, warnings=check_folder(folder, args.root)
    except InstallError as err:
        print(f"*** {err}")
        return RC_ERROR

    local=module_store.local_commit(folder)
    line()
    print(f"| RestAPI root path.....: {args.root}")
    print(f"| Module................: {name} ({solution_id})")
    print(f"| Source................: {folder}")
    if local==None:
        print("| Commit................: - (no git working copy)")
    else:
        sha, branch, dirty=local
        print(f"| Commit................: {sha} ({branch}{', uncommitted changes' if dirty else ''})")
    line()

    if args.dry_run:
        print_architecture_warnings(warnings)
        print("dry run: nothing installed")
        return RC_OK

    # no question: install -p works like the call before the module store (decided on 06.12.2026)
    try:
        install_folder(folder, args.root, verbose=args.loglevel!=None)
    except InstallError as err:
        print(f"*** {err}")
        return RC_ERROR

    print_architecture_warnings(warnings)
    save_local_state(args.root, solution_id, folder, local)
    print_next_steps()
    return RC_OK


def _local_info(local):
    if local==None:
        return "lokal installiert, kein Git-Arbeitsordner"
    sha, branch, dirty=local
    info=f"lokal installiert, Branch {branch}"
    if dirty:
        info=f"{info}, Änderungen nicht committet"
    return info


"""
Installed state of a module from the file system in api_solution and,
if the module is in the catalog, status LOCAL (7.3).
Opened only after install.sql: an older restapi without the store just gets a hint.
"""
def save_local_state(root, solution_id, folder, local):
    try:
        session=open_session(root)
    except InstallError as err:
        print(f"hint: installed state not saved: {err}")
        return

    commit=False
    try:
        catalog=session.catalog
        if not catalog.available():
            print("hint: installed state not saved, the tables of the module store are missing "
                "(install the restapi again with install.sh)")
            return

        if catalog.installed(solution_id)==None:
            print(f"hint: installed state not saved, install.sql created no row {solution_id} in api_solution")
            return

        sha=None
        if local!=None and not local[2]:
            sha=local[0]
        catalog.set_installed(solution_id, sha, folder)
        if catalog.get(solution_id)!=None:
            catalog.save(solution_id, status_id=module_store.STATUS_LOCAL, status_info=_local_info(local))
        commit=True
    finally:
        session.close(commit)


def cmd_install(args, session, fetch=module_store.http_fetch):
    catalog=session.catalog
    catalog.check()

    rows=_rows_for(catalog, args.modules)
    rc=RC_OK
    for row in rows:
        rc=max(rc, install_from_store(args, session, row, fetch))

    if rc==RC_OK and not args.dry_run:
        print_next_steps()
    return rc


"""
upgrade: installed modules with status UPDATE (LOCAL only with install <module>)
"""
def cmd_upgrade(args, session, fetch=module_store.http_fetch):
    catalog=session.catalog
    catalog.check()

    explicit=args.modules!=None and args.modules!=[]
    rows=[]
    for row in _rows_for(catalog, args.modules):
        if row['status_id']==module_store.STATUS_UPDATE:
            rows.append(row)
        elif explicit:
            hints={
                module_store.STATUS_INSTALLED: "up to date",
                module_store.STATUS_AVAILABLE: "not installed, use: solution.py install",
                module_store.STATUS_LOCAL: "installed from the file system, use: solution.py install",
                module_store.STATUS_ERROR: "last check failed, run: solution.py update",
            }
            print(f"{row['name']}: {hints.get(row['status_id'], row['status_id'])}")

    if rows==[]:
        print("nothing to upgrade (run solution.py update first)")
        return RC_OK

    rc=RC_OK
    for row in rows:
        rc=max(rc, install_from_store(args, session, row, fetch))

    if rc==RC_OK and not args.dry_run:
        print_next_steps()
    return rc


"""
add <github-link>: new row in api_solution_store or new address of a row
"""
def cmd_add(args, session, fetch=module_store.http_fetch):
    from module_catalog import now
    catalog=session.catalog
    catalog.check()

    try:
        repo_url, ref, sub_path=module_store.parse_github_url(args.link)
        if args.ref!=None:
            ref=module_store.check_ref(args.ref)
        if args.sub_path!=None:
            sub_path=module_store.check_sub_path(args.sub_path)
    except StoreError as err:
        raise UsageError(str(err))

    temp=tempfile.mkdtemp(prefix='restapi-store-')
    try:
        try:
            if ref==None:
                ref=module_store.default_branch(repo_url, fetch=fetch)
            sha=module_store.resolve_commit(repo_url, ref, fetch=fetch)
            folder=os.path.join(temp, 'module')
            module_store.download(repo_url, sha, sub_path, folder, fetch=fetch)
            solution_id, name=module_store.read_solution_json(folder)
        except StoreError as err:
            print(f"*** {err}")
            return RC_ERROR
    finally:
        shutil.rmtree(temp, ignore_errors=True)

    print(f"Module..........: {name} ({solution_id})")
    print(f"Repository......: {repo_url}")
    print(f"Ref.............: {ref}")
    print(f"Sub path........: {sub_path or ''}")
    print(f"Latest commit...: {sha}")

    row=catalog.get(solution_id)
    other=catalog.find(name)
    if other!=None and other['id']!=solution_id:
        print(f"*** the name {name} is already used by module {other['id']} in the catalog")
        return RC_ERROR

    if row==None:
        if args.dry_run:
            print("dry run: catalog unchanged")
            return RC_OK
        solution=catalog.installed(solution_id)
        status=module_store.STATUS_LOCAL if solution!=None else module_store.STATUS_AVAILABLE
        catalog.add(solution_id, name, repo_url, ref, sub_path, status_id=status)
        catalog.save(solution_id, latest_commit=sha, checked_on=now())
        catalog.commit()
        print(f"{name} added to the catalog with status {status}")
        return RC_OK

    if (row['repo_url'], row['ref'], row['sub_path'] or '')==(repo_url, ref, sub_path):
        print(f"{name} is already in the catalog with this address")
        return RC_OK

    print(f"Catalog now.....: {row['repo_url']} ref {row['ref']} folder {row['sub_path'] or '/'}")
    if args.dry_run:
        print("dry run: catalog unchanged")
        return RC_OK
    if not confirm(args, f"Replace the address of {row['name']}?"):
        print("aborted")
        return RC_ERROR

    catalog.save(solution_id, repo_url=repo_url, ref=ref, sub_path=sub_path)
    catalog.commit()
    print(f"address of {row['name']} changed")
    return RC_OK


# ------------------------------------------------------------------ command line (7.1.4)

"""
Short forms: -p <folder> -> install -p <folder>, -s <module> -> install <module>
"""
def translate_shortcuts(argv):
    argv=list(argv)
    if argv==[] or argv[0] in COMMANDS or argv[0] in ('-h', '--help'):
        return argv

    if any(a in ('-p', '--path') or a.startswith('--path=') for a in argv):
        return ['install']+argv

    if any(a in ('-s', '--store') or a.startswith('--store=') for a in argv):
        result=['install']
        for a in argv:
            if a in ('-s', '--store'):
                continue
            if a.startswith('--store='):
                a=a.split('=', 1)[1]
            result.append(a)
        return result

    return argv


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def build_parser():
    common=argparse.ArgumentParser(add_help=False)
    common.add_argument('--root', type=str, default=None,
        help='restapi folder (default: the folder above tools/)')
    common.add_argument('--yes', '-y', action='store_true', help='do not ask')
    common.add_argument('--dry-run', action='store_true', help='only show what would happen')
    common.add_argument('--loglevel', '-l', type=str, default=None, help='verbose output of the mysql client')

    parser=_Parser(prog='solution.py', description='Install and update solutions (modules) of the restapi.')
    commands=parser.add_subparsers(dest='command', parser_class=_Parser)

    commands.add_parser('list', parents=[common], help='catalog and installed solutions')

    p=commands.add_parser('show', parents=[common], help='details of modules')
    p.add_argument('modules', nargs='+', metavar='module', help='name or id')

    p=commands.add_parser('update', parents=[common], help='query the latest commits on GitHub, installs nothing')
    p.add_argument('modules', nargs='*', metavar='module', help='name or id (default: all enabled)')

    p=commands.add_parser('install', parents=[common], help='install modules from the store or a folder')
    p.add_argument('modules', nargs='*', metavar='module', help='name or id in the catalog')
    p.add_argument('--path', '-p', type=str, default=None,
        help='module folder, for example /tmp/demosolution/restapi/')

    p=commands.add_parser('upgrade', parents=[common], help='reinstall installed modules with status UPDATE')
    p.add_argument('modules', nargs='*', metavar='module', help='name or id (default: all enabled)')

    p=commands.add_parser('add', parents=[common], help='add a module on GitHub to the catalog')
    p.add_argument('link', help='https://github.com/<owner>/<repo>[/tree/<ref>/<folder>]')
    p.add_argument('--ref', type=str, default=None, help='branch or tag')
    p.add_argument('--sub-path', type=str, default=None, help='folder of the module in the repository')

    return parser


"""
Parse argv. Returns args, raises UsageError.
"""
def parse_args(argv):
    args=build_parser().parse_args(translate_shortcuts(argv))
    if args.command==None:
        raise UsageError(f"missing command: {', '.join(COMMANDS)}")

    if args.command=='install':
        if args.path!=None and args.modules!=[]:
            raise UsageError("install: either modules or -p <folder>, not both")
        if args.path==None and args.modules==[]:
            raise UsageError("install: missing module or -p <folder>")

    args.root=os.path.realpath(args.root if args.root!=None else ROOT_DIR)
    return args


HANDLERS={
    'list': cmd_list,
    'show': cmd_show,
    'update': cmd_update,
    'install': cmd_install,
    'upgrade': cmd_upgrade,
    'add': cmd_add,
}


def main(argv=None, fetch=None):
    if argv==None:
        argv=sys.argv[1:]

    try:
        args=parse_args(argv)
    except UsageError as err:
        print(f"solution.py: {err}", file=sys.stderr)
        print("usage: solution.py {list|show|update|install|upgrade|add} ... (solution.py -h)", file=sys.stderr)
        return RC_USAGE
    except SystemExit as err:
        # -h/--help
        return err.code if isinstance(err.code, int) else RC_USAGE

    if args.command=='install' and args.path!=None:
        return install_path(args)

    if fetch==None:
        fetch=module_store.http_fetch

    try:
        session=open_session(args.root)
    except InstallError as err:
        print(f"*** {err}")
        return RC_ERROR

    commit=False
    try:
        rc=HANDLERS[args.command](args, session, fetch)
        commit=True
        return rc
    except UsageError as err:
        print(f"solution.py: {err}", file=sys.stderr)
        return RC_USAGE
    except InstallError as err:
        print(f"*** {err}")
        return RC_ERROR
    except Exception as err:
        from module_catalog import CatalogNotAvailable
        if isinstance(err, CatalogNotAvailable):
            print(f"*** {err}")
            return RC_ERROR
        raise
    finally:
        session.close(commit)


if __name__=='__main__':
    sys.exit(main())
