import argparse
import sys
import json
import os
import subprocess
import shutil

from clientlib import RestApiClient
from architecture import ALL_RULES, check_file, plugin_modules
from config import CONFIG
from core.log import create_logger

logger=create_logger(__name__)

parser = argparse.ArgumentParser(description='Administrate the restapi.')
parser.add_argument('--path','-p', type=str, help='path to the module folder for example: /tmp/demosolution/restapi/')
parser.add_argument('--loglevel','-l', type=str, help='logging if greater 0')
args = parser.parse_args()

path=args.path
db_log_level="" # -vv for every result

if not path.endswith('/'):
    path=f"{path}/"

if not os.path.exists(f"{path}solution.json"):
    print("no solution folder: missing solution.json")
    sys.exit(-9)

if 'loglevel' in args:
    db_loglevel="-vv"

# restapi root
restapi_root=f"{os.path.dirname(os.getcwd())}/"
# pathes
source_db_script_path=f"{path}database/"
source_plugin_path=f"{path}plugins/"
target_plugin_path=f"{restapi_root}plugins/"
source_wwwroot_path=f"{path}wwwroot/"
target_wwwroot_path=f"{restapi_root}wwwroot/"
source_tool_path=f"{path}tools/"
target_tool_path=f"{restapi_root}tools/"

# Database config
db_user=CONFIG['default']['mysql']['user']
db_pwd=CONFIG['default']['mysql']['password']
db_host=CONFIG['default']['mysql']['host']
db_database=CONFIG['default']['mysql']['database']
database_update_cmd=f"mysql -u{db_user} -p{db_pwd} -h{db_host} {db_log_level} {db_database} <{source_db_script_path}install.sql"
# add the system fields (sys_row_id) to the tables the solution registered in api_table
database_prepare_cmd=f"mysql -u{db_user} -p{db_pwd} -h{db_host} {db_log_level} {db_database} -e \"call api_proc_prepare_api_tables();\""

print("")
print(f"=========================================================================================")
print(f"| RestAPI root path.....: {restapi_root}")
print(f"| Source db script......: {source_db_script_path}")
print(f"| Source plugins........: {source_plugin_path}")
print(f"| Source wwwroot........: {source_wwwroot_path}")
print(f"| Target plugins........: {target_plugin_path}")
print(f"| Target wwwroot........: {target_wwwroot_path}")
print(f"| Database..............: {db_database}")
print(f"| DB host...............: {db_host}")
print(f"| DB user...............: {db_user}")
print(f"| DB password...........: *************")
print(f"=========================================================================================")

def update_database(cdatabase_update_cmd):
    print("================================================================")
    print("| updating the database ...                                    |")
    print("================================================================")
    p = subprocess.Popen(database_update_cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for line in p.stdout.readlines():
        print (line.decode('utf8'))

    retval = p.wait()

    if not retval==0:
        print("*** Error in database update process! ***")
        print("- Check the install.sql script")
        print("- Check if the mysql binary in the path variable")
        print("*** Error in database update process! ***")
        sys.exit()

    print(f"Database updated with return value: {retval}")

    print("================================================================")
    print("| Database updated:OK                                          |")
    print("================================================================")

"""
Add the system fields (sys_row_id) to all tables in api_table
"""
def prepare_api_tables(database_prepare_cmd):
    print("================================================================")
    print("| adding the system fields (sys_row_id) ...                    |")
    print("================================================================")
    p = subprocess.Popen(database_prepare_cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for line in p.stdout.readlines():
        print (line.decode('utf8'))

    retval = p.wait()

    if not retval==0:
        print("*** Error while adding the system fields! ***")
        print("- Check if the procedure api_proc_prepare_api_tables exists (install/db/install.sql)")
        print("*** Error while adding the system fields! ***")
        sys.exit(-1)

    print("================================================================")
    print("| system fields added:OK                                       |")
    print("================================================================")

"""
Check the plugins of the solution with all rules (docs/architecture-test.md),
R1 already in the strict form of stage 5 (only shared and plugins).
Violations are only warnings, the import goes on.
For R6 the plugins of the solution and the plugins in <restapi>/plugins/ are known.
"""
def check_plugins(source_plugin_path, target_plugin_path):
    warnings=[]
    if os.path.exists(source_plugin_path):
        files=[]
        for path in [target_plugin_path, source_plugin_path]:
            if os.path.isdir(path):
                files+=[os.path.join(path, f) for f in sorted(os.listdir(path)) if f.endswith('.py')]
        modules=plugin_modules(files)

        for plugin in sorted(os.listdir(source_plugin_path)):
            source_file=os.path.join(source_plugin_path,plugin)
            if plugin.endswith('.py') and os.path.isfile(source_file):
                try:
                    warnings+=check_file('plugins', source_file, path=f"plugins/{plugin}",
                        rules=ALL_RULES, plugin_modules=modules, strict_plugins=True)
                except (OSError, UnicodeDecodeError) as err:
                    warnings.append(f"plugins/{plugin} cannot be read: {err}")

    return [str(w) for w in warnings]

def print_architecture_warnings(warnings):
    print("================================================================")
    if warnings==[]:
        print("| architecture check:OK                                        |")
    else:
        print("| architecture warnings (see docs/architecture-test.md) ...    |")
        print("================================================================")
        for warning in warnings:
            print(warning)
    print("================================================================")

"""
Copy plugins from source to target
"""
def copy_plugins(source_plugin_path, target_plugin_path):
    print("================================================================")
    print("| installing the plugins ...                                   |")
    print("================================================================")
    if os.path.exists(source_plugin_path):
        for plugin in os.listdir(source_plugin_path):
            source_file=os.path.join(source_plugin_path,plugin)
            target_file=f"{target_plugin_path}{plugin}"

            # plugins/ has no subfolders (e.g. __pycache__ from local test runs)
            if os.path.isdir(source_file):
                continue

            print(f"{source_file} -> {target_file}")
            shutil.copyfile(source_file, target_file)

        print("================================================================")
        print("| plugins installed:OK                                         |")
        print("================================================================")
        return True
    else:
        print("================================================================")
        print("| plugin directory in source not found                         |")
        print("================================================================")
        return False

"""
Copy wwwroot files from source to target
"""
def copy_wwwroot(source_wwwroot_path, target_wwwroot_path):
    print("================================================================")
    print("| copying wwwroot files ...                                    |")
    print("================================================================")
    if os.path.exists(source_wwwroot_path):
        for root, dirs, files in os.walk(source_wwwroot_path):
            for name in dirs:
                target_path=os.path.join(root,name).replace(source_wwwroot_path, target_wwwroot_path)
                print(f"scanning: {target_path}")
                if not os.path.exists(target_path):
                    print(f"mkdir: {target_path}")
                    os.mkdir(target_path)

            for name in files:
                target_path=os.path.join(root,name).replace(source_wwwroot_path, target_wwwroot_path)
                source_path=os.path.join(root,name)
                print(f"copyfile: {target_path}")
                shutil.copyfile(source_path, target_path)


        print("================================================================")
        print("| copy wwwroot files:OK                                        |")
        print("================================================================")
        return True
    else:
        print("================================================================")
        print("| wwwroot directory in source not found                        |")
        print("================================================================")
        return False

update_database(database_update_cmd)
prepare_api_tables(database_prepare_cmd)
architecture_warnings=check_plugins(source_plugin_path, target_plugin_path)
copy_plugins(source_plugin_path, target_plugin_path)
copy_wwwroot(source_wwwroot_path, target_wwwroot_path)
print_architecture_warnings(architecture_warnings)


