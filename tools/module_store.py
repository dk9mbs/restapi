"""
Module store: GitHub and files, without database (see docs/module-store.md, 7.1.1).

Only the standard library is used: no config, no core, no AppInfo.
Network access only in resolve_commit, default_branch and download. They get the
function that loads a URL as parameter fetch (default: http_fetch with urllib),
the tests pass a function that returns a local archive.
"""
import io
import json
import os
import re
import subprocess
import tarfile
import urllib.error
import urllib.parse
import urllib.request

GITHUB='https://github.com'
GITHUB_API='https://api.github.com'
GITHUB_CODELOAD='https://codeload.github.com'

TIMEOUT=30
MAX_ARCHIVE_SIZE=50*1024*1024
MAX_API_RESPONSE=1024*1024

_NAME=re.compile(r'^[A-Za-z0-9_.-]+$')
_SHA=re.compile(r'^[0-9a-f]{40}$')
_REF=re.compile(r'^[A-Za-z0-9_./+-]+$')

STATUS_AVAILABLE='AVAILABLE'
STATUS_INSTALLED='INSTALLED'
STATUS_UPDATE='UPDATE'
STATUS_LOCAL='LOCAL'
STATUS_ERROR='ERROR'

SOURCE_GITHUB='github'


class StoreError(Exception):
    pass


class FetchError(StoreError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status=status


"""
Load url and return the body as bytes. Raises FetchError.
"""
def http_fetch(url, headers=None, limit=MAX_ARCHIVE_SIZE):
    request=urllib.request.Request(url, headers=dict(headers or {}))
    request.add_header('User-Agent', 'restapi-module-store')
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            length=response.headers.get('Content-Length')
            if length!=None and length.isdigit() and int(length)>limit:
                raise FetchError(f"{url}: response larger than {limit} bytes")

            data=response.read(limit+1)
            if len(data)>limit:
                raise FetchError(f"{url}: response larger than {limit} bytes")
            return data
    except urllib.error.HTTPError as err:
        message=f"{url}: HTTP {err.code}"
        if err.code==403 or err.code==429:
            message=f"{message} (rate limit of the GitHub API without login: 60 requests per hour)"
        raise FetchError(message, err.code)
    except urllib.error.URLError as err:
        raise FetchError(f"{url}: {err.reason}")
    except OSError as err:
        raise FetchError(f"{url}: {err}")


"""
Raise StoreError if sub_path is not a relative path inside the repository.
Returns the normalized path ('' for the root folder).
"""
def check_sub_path(sub_path):
    if sub_path==None:
        return ''

    sub_path=sub_path.strip()
    if sub_path in ('', '.', '/'):
        return ''

    if sub_path.startswith('/') or '\\' in sub_path or '\0' in sub_path:
        raise StoreError(f"sub_path must be a relative path: {sub_path}")

    parts=[p for p in sub_path.strip('/').split('/') if p not in ('', '.')]
    if '..' in parts:
        raise StoreError(f"sub_path must not contain '..': {sub_path}")

    return '/'.join(parts)


"""
Raise StoreError if ref is not a plain branch or tag name.
"""
def check_ref(ref):
    if ref==None or ref=='' or not _REF.match(ref) or '..' in ref or ref.startswith(('/', '-')) or ref.endswith('/'):
        raise StoreError(f"invalid ref (branch or tag): {ref}")
    return ref


"""
Return (owner, repo) of https://github.com/<owner>/<repo>, raise StoreError otherwise.
"""
def split_repo_url(repo_url):
    repo_url, _, _=parse_github_url(repo_url)
    owner, repo=repo_url[len(GITHUB)+1:].split('/')
    return (owner, repo)


"""
Split a link to GitHub into (repo_url, ref, sub_path) (docs/module-store.md, 4.4).

https://github.com/dk9mbs/IoTSensorNet/tree/master/restapi
    -> ('https://github.com/dk9mbs/IoTSensorNet', 'master', 'restapi')
https://github.com/dk9mbs/restapi.bank
    -> ('https://github.com/dk9mbs/restapi.bank', None, '')

ref is None if the link does not name one (the default branch of the repository).
A branch with '/' cannot be told apart from the folder: the first part after
tree/ is the ref, the rest the folder. Give ref and sub_path separately then.
"""
def parse_github_url(link):
    if link==None:
        raise StoreError("missing link to GitHub")

    link=link.strip()
    parsed=urllib.parse.urlsplit(link)
    if parsed.scheme!='https' or parsed.netloc.lower() not in ('github.com', 'www.github.com'):
        raise StoreError(f"only links to https://github.com/<owner>/<repo> are allowed: {link}")

    if parsed.query!='' or parsed.fragment!='' or parsed.username!=None or parsed.port!=None:
        raise StoreError(f"only links to https://github.com/<owner>/<repo> are allowed: {link}")

    parts=[p for p in parsed.path.split('/') if p!='']
    if len(parts)<2:
        raise StoreError(f"missing owner or repository in link: {link}")

    owner=parts[0]
    repo=parts[1]
    if repo.endswith('.git'):
        repo=repo[:-4]

    for name in (owner, repo):
        if not _NAME.match(name) or name in ('.', '..'):
            raise StoreError(f"invalid owner or repository in link: {link}")

    ref=None
    sub_path=''
    rest=parts[2:]
    if rest!=[]:
        if rest[0]!='tree' or len(rest)<2:
            raise StoreError(f"link must point to a repository or a folder (tree/<ref>/<folder>): {link}")
        ref=check_ref(urllib.parse.unquote(rest[1]))
        sub_path=check_sub_path(urllib.parse.unquote('/'.join(rest[2:])))

    return (f"{GITHUB}/{owner}/{repo}", ref, sub_path)


def _api_get(url, accept, fetch):
    try:
        return fetch(url, {'Accept': accept}, MAX_API_RESPONSE)
    except FetchError as err:
        if err.status==404 or err.status==422:
            raise StoreError(f"not found on GitHub: {url}")
        raise


"""
Return the latest commit (full SHA) of ref (docs/module-store.md, 5, step 1).
"""
def resolve_commit(repo_url, ref, fetch=http_fetch):
    owner, repo=split_repo_url(repo_url)
    check_ref(ref)
    url=f"{GITHUB_API}/repos/{owner}/{repo}/commits/{urllib.parse.quote(ref, safe='/')}"
    sha=_api_get(url, 'application/vnd.github.sha', fetch).decode('utf-8', 'replace').strip()

    if not _SHA.match(sha):
        raise StoreError(f"GitHub returned no commit for {repo_url} {ref}")

    return sha


"""
Return the default branch of the repository (for add without ref).
"""
def default_branch(repo_url, fetch=http_fetch):
    owner, repo=split_repo_url(repo_url)
    url=f"{GITHUB_API}/repos/{owner}/{repo}"
    try:
        data=json.loads(_api_get(url, 'application/vnd.github+json', fetch).decode('utf-8'))
        ref=data['default_branch']
    except (ValueError, KeyError, TypeError):
        raise StoreError(f"GitHub returned no default branch for {repo_url}")

    return check_ref(ref)


"""
Return the path of a tar entry below <top>/<sub_path>/ relative to that folder,
None for entries outside of it and for entries that are not allowed
(absolute paths, '..', links, devices: docs/module-store.md, 5).
"""
def _member_target(member, prefix):
    name=member.name
    if name.startswith('/') or '\\' in name or '\0' in name:
        return None

    parts=[p for p in name.split('/') if p not in ('', '.')]
    if '..' in parts:
        return None

    if not (member.isfile() or member.isdir()):
        return None

    if parts[:len(prefix)]!=prefix:
        return None

    return parts[len(prefix):]


"""
Load the archive of commit sha and extract only sub_path into target
(docs/module-store.md, 5, steps 2 and 3). Returns the number of files.
"""
def download(repo_url, sha, sub_path, target, fetch=http_fetch):
    owner, repo=split_repo_url(repo_url)
    if sha==None or not _SHA.match(sha):
        raise StoreError(f"invalid commit: {sha}")
    sub_path=check_sub_path(sub_path)

    url=f"{GITHUB_CODELOAD}/{owner}/{repo}/tar.gz/{sha}"
    data=fetch(url, {}, MAX_ARCHIVE_SIZE)
    if len(data)>MAX_ARCHIVE_SIZE:
        raise StoreError(f"archive larger than {MAX_ARCHIVE_SIZE} bytes: {url}")

    return extract(data, sub_path, target)


"""
Extract the folder sub_path of a tar.gz archive of GitHub (one top folder
<repo>-<sha>/) into target. Returns the number of files.
"""
def extract(data, sub_path, target):
    sub_path=check_sub_path(sub_path)
    target=os.path.realpath(target)
    os.makedirs(target, exist_ok=True)

    try:
        archive=tarfile.open(fileobj=io.BytesIO(data), mode='r:gz')
    except (tarfile.TarError, OSError, EOFError) as err:
        raise StoreError(f"archive cannot be read: {err}")

    files=0
    found=False
    with archive:
        try:
            members=archive.getmembers()
        except (tarfile.TarError, OSError, EOFError) as err:
            raise StoreError(f"archive cannot be read: {err}")

        tops=set([m.name.split('/')[0] for m in members if m.name.split('/')[0] not in ('', '.')])
        if len(tops)!=1:
            raise StoreError("archive has no single top folder")

        prefix=[tops.pop()]+([p for p in sub_path.split('/')] if sub_path!='' else [])

        for member in members:
            relative=_member_target(member, prefix)
            if relative==None:
                continue

            found=True
            if relative==[]:
                continue

            # python >= 3.12 (and backports): the data filter of tarfile on top of the own rules
            if hasattr(tarfile, 'data_filter'):
                try:
                    tarfile.data_filter(member, target)
                except tarfile.FilterError:
                    continue

            path=os.path.join(target, *relative)
            if os.path.commonpath([target, os.path.realpath(path)])!=target:
                continue

            if member.isdir():
                os.makedirs(path, exist_ok=True)
                continue

            os.makedirs(os.path.dirname(path), exist_ok=True)
            source=archive.extractfile(member)
            if source==None:
                continue
            with source, open(path, 'wb') as out:
                while True:
                    chunk=source.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
            os.chmod(path, 0o755 if member.mode & 0o111 else 0o644)
            files+=1

    if not found:
        raise StoreError(f"folder not found in the archive: {sub_path or '/'}")

    return files


"""
Read solution.json of a module folder (docs/module-store.md, 6).
Returns (solution_id, solution_name), raises StoreError.
"""
def read_solution_json(folder):
    file_name=os.path.join(folder, 'solution.json')
    if not os.path.isfile(file_name):
        raise StoreError(f"no module folder: missing solution.json in {folder}")

    try:
        with open(file_name, 'r', encoding='utf-8') as f:
            data=json.load(f)
    except (ValueError, OSError) as err:
        raise StoreError(f"solution.json is not valid JSON: {err}")

    if not isinstance(data, dict):
        raise StoreError("solution.json must contain an object")

    if not 'solution_id' in data:
        if 'solition_id' in data:
            raise StoreError("solution.json: 'solition_id' is misspelled, the key is 'solution_id'")
        raise StoreError("solution.json: missing solution_id")

    solution_id=data['solution_id']
    if isinstance(solution_id, bool) or not isinstance(solution_id, int):
        raise StoreError(f"solution.json: solution_id must be a number: {solution_id}")

    name=data.get('solution_name')
    if not isinstance(name, str) or name.strip()=='':
        raise StoreError("solution.json: missing solution_name")

    return (solution_id, name.strip())


_SOLUTION_KEY=re.compile(r'^[a-z0-9_]{1,50}$')

#
# solution_key from solution.json: short name of the folder <restapi>/ai/<solution_key>/
# for the context files of the solution (docs/core-ai-preparation.md, 6). Only needed
# if the module has a folder ai/. Raises StoreError.
#
def read_solution_key(folder):
    read_solution_json(folder)
    with open(os.path.join(folder, 'solution.json'), 'r', encoding='utf-8') as f:
        data=json.load(f)

    key=data.get('solution_key')
    if key==None:
        raise StoreError("solution.json: missing solution_key, needed for the folder ai/ "
            "(only a-z, 0-9 and _, e.g. \"solution_key\": \"iotsensornet\")")
    if not isinstance(key, str) or not _SOLUTION_KEY.match(key):
        raise StoreError(f"solution.json: solution_key may only contain a-z, 0-9 and _: {key}")
    return key


def _git(folder, *args):
    try:
        result=subprocess.run(['git', '-C', folder]+list(args), stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode!=0:
        return None
    return result.stdout.decode('utf-8', 'replace')


"""
State of a folder in a git working copy (docs/module-store.md, 7.3):
(sha, branch, dirty), None without git. dirty means changes or untracked
files inside the folder.
"""
def local_commit(folder):
    sha=_git(folder, 'rev-parse', 'HEAD')
    if sha==None or not _SHA.match(sha.strip()):
        return None

    branch=_git(folder, 'rev-parse', '--abbrev-ref', 'HEAD')
    status=_git(folder, 'status', '--porcelain', '--', '.')
    dirty=status==None or status.strip()!=''

    return (sha.strip(), branch.strip() if branch!=None else None, dirty)


"""
Status of a module in the catalog (docs/module-store.md, 7.4 and 7.3).
installed: there is a row in api_solution.
"""
def status_for(installed_commit, latest_commit, installed_from, installed=True):
    if not installed:
        return STATUS_AVAILABLE

    if installed_commit==None or installed_commit=='':
        return STATUS_LOCAL

    if latest_commit==None or latest_commit=='':
        return STATUS_INSTALLED if installed_from==SOURCE_GITHUB else STATUS_LOCAL

    if installed_commit==latest_commit:
        return STATUS_INSTALLED

    return STATUS_UPDATE
