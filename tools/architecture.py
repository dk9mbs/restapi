"""
Architecture check for the layering of the restapi (see docs/architecture-test.md).

Used by test/test_architecture.py (all rules on the repository) and by
tools/solution.py (all rules on the plugins of a solution, R1 already in the
strict form of stage 5, as warnings).

Only the standard library is used: no config, no core, no AppInfo.
"""
import ast
import os
import subprocess
import sys
import warnings

# layer -> top level directory
LAYERS=['core', 'services', 'shared', 'plugins', 'api', 'ui']

# layer -> layers it may import from (R1, R2)
ALLOWED_IMPORTS={
    'core': ['core'],
    'services': ['core', 'services'],
    'shared': ['core', 'services'],
    'plugins': ['core', 'services', 'shared', 'plugins'],
    'api': ['core', 'services', 'shared', 'api'],
    'ui': ['core', 'services', 'shared', 'ui'],
}

# R1 for plugins/ in the strict form (stage 5 of docs/plugin-api.md): plugins use the
# facade api instead of core and services. Used with strict_plugins=True, e.g. by
# tools/solution.py, until stage 5 makes it the default.
STRICT_PLUGIN_IMPORTS=['shared', 'plugins']

# layers nobody else may import from (R2)
PROTECTED_LAYERS={
    'api': 'only restapi.py may import api',
    'ui': 'only restapi.py may import ui',
    'plugins': 'plugins are loaded dynamically by core/plugin.py',
}

# layers without direct SQL (R3, R4)
NO_SQL_LAYERS=['plugins', 'api', 'ui']

# R3: method names (obj.<name>(...)) and function names (<name>(...) or obj.<name>(...))
FORBIDDEN_METHODS=['get_connection', 'cursor']
FORBIDDEN_FUNCTIONS=['exec_raw_sql']

# R4: database packages
FORBIDDEN_PACKAGES=['pymysql', 'flaskext.mysql']

# R5: layers a plugin of the new form (execute with four arguments) must not import
FACADE_LAYERS=['core', 'services']

ALL_RULES=['R1', 'R2', 'R3', 'R4', 'R5', 'R6']


class Violation:
    def __init__(self, rule, path, line, message):
        self.rule=rule
        self.path=path
        self.line=line
        self.message=message

    def sort_key(self):
        return (self.path, self.line, self.rule)

    def __str__(self):
        return f"{self.rule} {self.path}:{self.line} {self.message}"

    def __repr__(self):
        return f"Violation({str(self)!r})"


def _is_forbidden_package(module):
    for package in FORBIDDEN_PACKAGES:
        if module==package or module.startswith(f"{package}."):
            return True
    return False


def _imported_modules(node):
    """
    Returns (modules, r4_modules) of an import node with absolute module names.
    modules: the imported modules, checked against the layers (R1, R2)
    r4_modules: additionally 'flaskext.mysql' for 'from flaskext import mysql' (R4)
    Relative imports (level>0) stay in their own package and are ignored.
    """
    if isinstance(node, ast.Import):
        modules=[alias.name for alias in node.names]
        return (modules, modules)

    if isinstance(node, ast.ImportFrom):
        if node.level>0 or node.module==None:
            return ([], [])
        modules=[node.module]
        return (modules, modules+[f"{node.module}.{alias.name}" for alias in node.names if alias.name!='*'])

    return ([], [])


def plugin_form(tree):
    """
    Returns the form of a module in plugins/ (docs/plugin-api.md, 4.2 and 8.5):
    None: helper module (no execute() at the top level)
    'new': execute() can be called with four positional arguments
    'old': any other execute()
    """
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name=='execute':
            args=node.args
            positional=len(args.posonlyargs)+len(args.args)
            required=positional-len(args.defaults)
            kwonly_required=[d for d in args.kw_defaults if d==None]
            if required<=4 and (positional>=4 or args.vararg!=None) and kwonly_required==[]:
                return 'new'
            return 'old'

    return None


def _plugin_names(node):
    """
    Returns the module names of an import node that could be modules in plugins/:
    'import x', 'from x import y' and 'from plugins.x import y' -> x, 'from plugins import x' -> x
    """
    if isinstance(node, ast.Import):
        modules=[alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom) and node.level==0 and node.module!=None:
        if node.module=='plugins':
            return [alias.name for alias in node.names if alias.name!='*']
        modules=[node.module]
    else:
        return []

    names=[]
    for module in modules:
        parts=module.split('.')
        if parts[0]=='plugins':
            parts=parts[1:]
        if parts!=[]:
            names.append(parts[0])
    return names


def _check_plugin_import(path, node, rules, form, plugin_modules):
    result=[]

    if 'R5' in rules and form=='new':
        modules, r4_modules=_imported_modules(node)
        for module in modules:
            if module.split('.')[0] in FACADE_LAYERS:
                result.append(Violation('R5', path, node.lineno,
                    f"imports {module} (a plugin with execute(context, plugin_context, params, api) uses api instead)"))

    if 'R6' in rules and plugin_modules!=None:
        for name in _plugin_names(node):
            if plugin_modules.get(name)==True:
                result.append(Violation('R6', path, node.lineno,
                    f"imports plugin {name} (call it with api.action.call, only helper modules without execute() may be imported)"))

    return result


def _allowed_imports(layer, strict_plugins):
    if layer=='plugins' and strict_plugins:
        return STRICT_PLUGIN_IMPORTS
    return ALLOWED_IMPORTS[layer]


def _check_import(layer, path, node, rules, strict_plugins=False, form=None):
    result=[]
    modules, r4_modules=_imported_modules(node)
    allowed_layers=_allowed_imports(layer, strict_plugins)

    for module in modules:
        target=module.split('.')[0]
        if target not in LAYERS or target in allowed_layers:
            continue

        # a plugin of the new form already gets R5 for this import
        if form=='new' and 'R5' in rules and target in FACADE_LAYERS:
            continue

        if target in PROTECTED_LAYERS:
            if 'R2' in rules:
                result.append(Violation('R2', path, node.lineno,
                    f"imports {module} ({PROTECTED_LAYERS[target]})"))
        elif 'R1' in rules:
            allowed=", ".join(allowed_layers)
            if allowed_layers is STRICT_PLUGIN_IMPORTS:
                result.append(Violation('R1', path, node.lineno,
                    f"imports {module} (plugins may import: {allowed}, use api instead; stage 5 of docs/plugin-api.md)"))
            else:
                result.append(Violation('R1', path, node.lineno,
                    f"imports {module} ({layer} may import: {allowed})"))

    if 'R4' in rules and layer in NO_SQL_LAYERS:
        for module in r4_modules:
            if _is_forbidden_package(module):
                result.append(Violation('R4', path, node.lineno,
                    f"imports {module} (the database connection belongs to core and services)"))
                break

    return result


def _check_call(layer, path, node, rules):
    if 'R3' not in rules or layer not in NO_SQL_LAYERS:
        return []

    func=node.func
    name=None
    if isinstance(func, ast.Attribute) and func.attr in FORBIDDEN_METHODS+FORBIDDEN_FUNCTIONS:
        name=func.attr
    elif isinstance(func, ast.Name) and func.id in FORBIDDEN_FUNCTIONS:
        name=func.id

    if name==None:
        return []

    return [Violation('R3', path, node.lineno,
        f"calls {name}() (no direct SQL in {layer}, use DatabaseServices.exec)")]


def check_source(layer, path, source, rules=ALL_RULES, plugin_modules=None, strict_plugins=False):
    """
    Checks the source code of one file of the given layer.
    layer: one of LAYERS
    path: file name used in the messages (relative to the restapi root)
    plugin_modules: module name -> True if the module in plugins/ defines execute()
        (see plugin_modules()). Without it, R6 is not checked.
    strict_plugins: R1 for plugins/ in the strict form of stage 5 (STRICT_PLUGIN_IMPORTS)
    Returns a list of Violation, sorted by line.
    """
    if layer not in ALLOWED_IMPORTS:
        raise ValueError(f"unknown layer: {layer}")

    try:
        # warnings such as invalid escape sequences belong to the checked code, not to the check
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            tree=ast.parse(source, filename=path)
    except SyntaxError as err:
        return [Violation('SYNTAX', path, err.lineno or 0, f"syntax error: {err.msg}")]

    form=plugin_form(tree) if layer=='plugins' else None

    result=[]
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            result+=_check_import(layer, path, node, rules, strict_plugins=strict_plugins, form=form)
            if layer=='plugins':
                result+=_check_plugin_import(path, node, rules, form, plugin_modules)
        elif isinstance(node, ast.Call):
            result+=_check_call(layer, path, node, rules)

    return sorted(result, key=Violation.sort_key)


def check_file(layer, file_name, path=None, rules=ALL_RULES, plugin_modules=None, strict_plugins=False):
    """
    Reads and checks one file. path is the name used in the messages (default: file_name).
    """
    if path==None:
        path=file_name

    with open(file_name, 'r', encoding='utf-8') as f:
        source=f.read()

    return check_source(layer, path, source, rules=rules, plugin_modules=plugin_modules, strict_plugins=strict_plugins)


def plugin_modules(file_names):
    """
    Returns module name -> True if the file defines execute() (plugin) or False
    (helper module) for the given *.py files of plugins/. Unreadable files and
    files with syntax errors are left out.
    """
    result={}
    for file_name in file_names:
        name=os.path.splitext(os.path.basename(file_name))[0]
        try:
            with open(file_name, 'r', encoding='utf-8') as f:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    tree=ast.parse(f.read(), filename=file_name)
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue
        result[name]=plugin_form(tree)!=None
    return result


def _list_files_git(root):
    try:
        output=subprocess.run(['git', 'ls-files', '-z', '--']+LAYERS, cwd=root,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None

    files=[f for f in output.decode('utf-8').split('\0') if f.endswith('.py')]
    if files==[]:
        return None
    return files


def _list_files_walk(root):
    files=[]
    for layer in LAYERS:
        for dir_name, dirs, names in os.walk(os.path.join(root, layer)):
            dirs[:]=[d for d in dirs if d!='__pycache__']
            for name in names:
                if name.endswith('.py'):
                    files.append(os.path.relpath(os.path.join(dir_name, name), root))
    return files


def list_files(root):
    """
    Returns the *.py files of all layers relative to root.
    Only files under version control are returned, so plugins copied into
    plugins/ by tools/solution.py are not part of the check. Without git
    the directories are scanned instead.
    """
    files=_list_files_git(root)
    if files==None:
        files=_list_files_walk(root)

    return sorted([f.replace(os.sep, '/') for f in files if os.path.exists(os.path.join(root, f))])


def check_tree(root, rules=ALL_RULES, strict_plugins=False):
    """
    Checks all files of all layers below root. Returns a sorted list of Violation.
    """
    files=list_files(root)
    modules=plugin_modules([os.path.join(root, f) for f in files if f.startswith('plugins/')])

    result=[]
    for path in files:
        layer=path.split('/')[0]
        result+=check_file(layer, os.path.join(root, path), path=path, rules=rules, plugin_modules=modules,
            strict_plugins=strict_plugins)

    return sorted(result, key=Violation.sort_key)


def _collect_files(path):
    """
    Returns the *.py files of path (a file or a directory, recursively, without __pycache__).
    """
    if os.path.isfile(path):
        return [path]

    files=[]
    for dir_name, dirs, names in os.walk(path):
        dirs[:]=sorted([d for d in dirs if d!='__pycache__'])
        for name in sorted(names):
            if name.endswith('.py'):
                files.append(os.path.join(dir_name, name))
    return files


def _layer_of(root, file_name):
    """
    Returns the layer of a file below root (first directory), otherwise None.
    """
    rel=os.path.relpath(os.path.abspath(file_name), root).replace(os.sep, '/')
    layer=rel.split('/')[0]
    if rel.startswith('../') or layer not in LAYERS:
        return None
    return layer


def check_paths(root, paths, layer=None, rules=ALL_RULES, strict_plugins=False):
    """
    Checks the given files and directories. Without layer, the layer is taken
    from the first directory below root (e.g. plugins/foo.py -> plugins).
    Raises ValueError for a file without a known layer.
    """
    for path in paths:
        if not os.path.exists(path):
            raise ValueError(f"not found: {path}")

    # R6: the checked plugins and the plugins of the restapi
    checked=[f for path in paths for f in _collect_files(path)]
    restapi_plugins=[os.path.join(root, f) for f in list_files(root) if f.startswith('plugins/')]
    modules=plugin_modules(restapi_plugins)
    modules.update(plugin_modules([f for f in checked if (layer or _layer_of(root, f))=='plugins']))

    result=[]
    for path in paths:
        for file_name in _collect_files(path):
            file_layer=layer or _layer_of(root, file_name)
            if file_layer==None:
                raise ValueError(f"unknown layer for {file_name}, use --layer")

            rel=os.path.relpath(os.path.abspath(file_name), root).replace(os.sep, '/')
            name=file_name if rel.startswith('../') else rel
            result+=check_file(file_layer, file_name, path=name, rules=rules, plugin_modules=modules,
                strict_plugins=strict_plugins)

    return sorted(result, key=Violation.sort_key)


def main(argv=None):
    import argparse

    default_root=os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

    parser=argparse.ArgumentParser(
        description='Checks the layering of the restapi (see docs/architecture-test.md).',
        epilog='Without paths, all git-tracked files of all layers are checked. Exit code: 0 OK, 1 violations, 2 usage error.')
    parser.add_argument('paths', nargs='*', help='files or directories to check (default: the whole repository)')
    parser.add_argument('--root', '-r', type=str, default=default_root, help=f'restapi root (default: {default_root})')
    parser.add_argument('--layer', '-L', type=str, choices=LAYERS, help='layer of the given paths, needed for files outside the root (e.g. plugins of a solution)')
    parser.add_argument('--rules', type=str, default=",".join(ALL_RULES), help='comma separated rules (default: %(default)s)')
    parser.add_argument('--strict-plugins', '-s', action='store_true', help='R1 for plugins in the strict form of stage 5: only shared and plugins')
    parser.add_argument('--quiet', '-q', action='store_true', help='print nothing, only set the exit code')
    args=parser.parse_args(argv)

    rules=[r.strip().upper() for r in args.rules.split(',') if r.strip()!='']
    unknown=[r for r in rules if r not in ALL_RULES]
    if unknown!=[] or rules==[]:
        parser.error(f"unknown rules: {', '.join(unknown) or args.rules} (allowed: {', '.join(ALL_RULES)})")

    root=os.path.abspath(args.root)

    try:
        if args.paths==[]:
            if args.layer!=None:
                parser.error('--layer needs paths')
            violations=check_tree(root, rules=rules, strict_plugins=args.strict_plugins)
        else:
            violations=check_paths(root, args.paths, layer=args.layer, rules=rules, strict_plugins=args.strict_plugins)
    except ValueError as err:
        parser.error(str(err))

    if not args.quiet:
        for violation in violations:
            print(violation)
        if violations==[]:
            print("architecture check:OK")
        else:
            print(f"architecture check: {len(violations)} violation(s)", file=sys.stderr)

    return 0 if violations==[] else 1


if __name__ == '__main__':
    sys.exit(main())
