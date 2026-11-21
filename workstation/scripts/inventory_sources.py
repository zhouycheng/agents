"""Observe global software metadata; never enumerate project dependencies."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET


def now():
    return datetime.now(timezone.utc).isoformat()


def record(kind, name, source, path=None, version=None, **fields):
    result = dict(id='|'.join((source, kind, str(path or name))), kind=kind, name=name,
                  source=source, path=str(path) if path else None, version=version,
                  installed=True, discoverable=None, verified=False)
    result.update(fields)
    return result


def application_records(roots):
    result, issues = [], []
    pending = [Path(root) for root in roots if Path(root).is_dir()]
    while pending:
        base = pending.pop()
        try:
            children = sorted(base.iterdir())
        except OSError:
            issues.append('application_directory_unreadable')
            continue
        for path in children:
            if path.name.startswith('.'):
                continue
            if path.suffix == '.app':
                try:
                    data = plistlib.loads((path / 'Contents/Info.plist').read_bytes())
                    result.append(record('application', path.stem, 'applications', path,
                                         data.get('CFBundleShortVersionString') or data.get('CFBundleVersion'),
                                         bundle_id=data.get('CFBundleIdentifier'),
                                         build=data.get('CFBundleVersion'),
                                         installation_source='macOS' if path.is_relative_to('/System') else 'user'))
                except (OSError, ValueError, TypeError, AttributeError, plistlib.InvalidFileException):
                    issues.append('application_metadata_unreadable')
                    result.append(record('application', path.stem, 'applications', path))
            elif path.is_dir() and not path.is_symlink():
                pending.append(path)
    return result, issues


def collect(packages, run, search_path, repo_root, home=None, app_roots=None):
    home = Path(home) if home is not None else Path.home()
    records, sources = [], {}

    def query(command):
        result = run(list(map(str, command)), timeout=20)
        if result.returncode:
            raise ValueError('command_failed')
        return result.stdout

    def observe(name, action, available=True):
        start = now()
        if not available:
            sources[name] = dict(status='ok', availability='not_installed', observed_at=start, count=0)
            return
        try:
            items, issues = action()
            for item in items:
                item['observed_at'] = now()
                item['collector'] = name
            records.extend(items)
            sources[name] = dict(status='partial' if issues else 'ok', availability='present',
                                 observed_at=now(), started_at=start, count=len(items), errors=issues)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError, TimeoutError) as error:
            sources[name] = dict(status='unknown', availability='present', observed_at=now(),
                                 started_at=start, count=0, errors=[type(error).__name__])
        except subprocess.SubprocessError:
            sources[name] = dict(status='unknown', availability='present', observed_at=now(),
                                 started_at=start, count=0, errors=['command_unavailable'])

    def executable(name):
        return shutil.which(name, path=search_path)

    installed = packages.get('installed', {})
    for item in installed.get('formulae', []):
        records.append(record('package', item['name'], 'homebrew', version=item.get('version'),
                              manager='brew', direct=item.get('direct', False)))
    for name in installed.get('casks', []):
        records.append(record('package', name, 'homebrew', manager='cask', direct=True))
    for item in installed.get('npm', []):
        records.append(record('package', item['name'], 'npm', version=item.get('version'),
                              manager='npm', direct=True))
    sources['homebrew'] = dict(status=packages.get('observation_status', 'unknown'),
                               availability='present' if executable('brew') else 'not_installed',
                               observed_at=now(), count=len(installed.get('formulae', [])) + len(installed.get('casks', [])))
    sources['npm'] = dict(status=packages.get('npm_status', 'unknown'), observed_at=now(),
                         availability='present' if executable('npm') else 'not_installed',
                         count=len(installed.get('npm', [])))

    def homebrew_metadata():
        data = json.loads(query([executable('brew'), 'info', '--json=v2', '--installed']))
        formulae = {item['name']: item for item in records if item.get('manager') == 'brew'}
        for item in data.get('formulae', []):
            if item['name'] in formulae:
                formulae[item['name']].update(package_id=item.get('full_name', item['name']), tap=item.get('tap'))
        by_name = {item['name']: item for item in records if item.get('manager') == 'cask'}
        for item in data.get('casks', []):
            target = by_name.get(item['token'])
            if target is not None:
                target['version'] = item.get('installed') or item.get('version')
                target['applications'] = [str(Path('/Applications') / Path(value).name)
                                          for artifact in item.get('artifacts', []) if isinstance(artifact, dict)
                                          for value in artifact.get('app', []) if isinstance(value, str)]
        return [], []

    observe('homebrew_metadata', homebrew_metadata, bool(executable('brew')))
    observe('applications', lambda: application_records(app_roots or ['/Applications', '/System/Applications', home / 'Applications']))

    def system():
        data = plistlib.loads(Path('/System/Library/CoreServices/SystemVersion.plist').read_bytes())
        return [record('system', 'macOS', 'system', version=data.get('ProductVersion'),
                       build=data.get('ProductBuildVersion'), architecture=os.uname().machine)], []

    observe('system', system, Path('/System/Library/CoreServices/SystemVersion.plist').is_file())
    interpreters = set()

    def runtimes():
        result, issues = [], []
        java_home = None
        for name in ('python3', 'node', 'ruby', 'java', 'javac', 'rustc', 'cargo', 'uv', 'flutter', 'swift'):
            path = executable(name)
            if not path:
                continue
            try:
                runtime_path = Path(path).resolve()
                if name in ('python3', 'swift') and path.startswith('/usr/bin/'):
                    runtime_path = Path(query(['/usr/bin/xcrun', '--find', name]).strip())
                if name == 'javac' and java_home:
                    runtime_path = java_home / 'bin/javac'
                options = ['-XshowSettings:properties', '-version'] if name == 'java' else ['--version']
                output = None if name == 'flutter' else run([path, *options], timeout=10)
                if name == 'java':
                    match_home = re.search(r'^\s*java.home\s*=\s*(.+)$', output.stderr, re.M)
                    if match_home:
                        java_home = Path(match_home.group(1).strip())
                        runtime_path = java_home / 'bin/java'
                resolved = str(runtime_path)
                if resolved.startswith('/opt/homebrew/'):
                    origin = 'homebrew'
                elif str(home / '.cargo') in resolved:
                    origin = 'rustup'
                elif '/Xcode.app/' in resolved:
                    origin = 'Xcode'
                else:
                    origin = 'macOS' if resolved.startswith(('/usr/', '/System/')) else 'user'
                if name == 'flutter':
                    metadata = Path(path).resolve().parent.parent / 'bin/cache/flutter.version.json'
                    version = json.loads(metadata.read_text())['frameworkVersion']
                    result.append(record('runtime', name, 'runtimes', path, version,
                                         discoverable=True, verification='installed_metadata', installation_source=origin))
                    continue
                pattern = r'(?:openjdk|java) version "([^"]+)"' if name == 'java' else r'(?<!\d)(\d+\.\d+(?:\.\d+)?(?:[-+._][\w.-]+)?)'
                match = re.search(pattern, output.stdout or output.stderr)
                result.append(record('runtime', name, 'runtimes', path,
                                     match.group(1) if match else None, discoverable=True,
                                     verification='version_probe' if output.returncode == 0 else 'probe_failed',
                                     installation_source=origin, runtime_path=str(runtime_path)))
                result[-1]['verified'] = output.returncode == 0 and match is not None
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                issues.append('runtime_probe_failed')
            if name == 'python3':
                interpreters.add(str(Path(path).resolve()))
        return result, issues

    observe('runtimes', runtimes)

    def host_runtimes():
        root = home / '.cache/codex-runtimes/codex-primary-runtime/dependencies'
        result, issues = [], []
        for name, relative in [('Python', 'python/bin/python3'), ('Node', 'node/bin/node'),
                               ('pnpm', 'bin/fallback/pnpm')]:
            path = root / relative
            if not path.is_file():
                continue
            try:
                output = query([path, '--version'])
                version = re.search(r'(?<!\d)\d+\.\d+(?:\.\d+)?', output)
                item = record('runtime', name, 'host_runtime', path,
                              version.group() if version else None, owner='Codex', scope='host_runtime',
                              discoverable=False, verification='version_probe')
                item['verified'] = True
                result.append(item)
            except (OSError, ValueError, subprocess.SubprocessError):
                issues.append('host_runtime_probe_failed')
        return result, issues

    observe('host_runtime', host_runtimes)

    def uv_records():
        result = []
        for line in query([executable('uv'), 'python', 'list', '--only-installed']).splitlines():
            fields = line.split(None, 1)
            if len(fields) != 2:
                continue
            path = Path(fields[1].split(' -> ', 1)[-1])
            if not path.is_file() or str(path.resolve()) in interpreters:
                continue
            interpreters.add(str(path.resolve()))
            match = re.search(r'cpython-(\d+\.\d+\.\d+)', fields[0])
            result.append(record('runtime', 'Python', 'uv', path, match.group(1) if match else None,
                                 manager='uv-python', discoverable=any(path.parent == Path(p) for p in search_path.split(os.pathsep))))
        for line in query([executable('uv'), 'tool', 'list']).splitlines():
            match = re.match(r'^(\S+) v(\S+)$', line)
            if match:
                result.append(record('package', match.group(1), 'uv', version=match.group(2), manager='uv-tool', direct=True))
        return result, []

    observe('uv', uv_records, bool(executable('uv')))

    def rust_records():
        result = []
        for line in query([executable('rustup'), 'toolchain', 'list']).splitlines():
            name = line.split()[0]
            path = home / '.rustup/toolchains' / name
            version = re.search(r'(?<!\d)\d+\.\d+(?:\.\d+)?', query([path / 'bin/rustc', '--version']))
            result.append(record('runtime', name, 'rustup', home / '.rustup/toolchains' / name,
                                 version.group() if version else None, manager='rustup', active='active' in line, default='default' in line))
        metadata = home / '.cargo/.crates2.json'
        if metadata.is_file():
            for name, value in json.loads(metadata.read_text()).get('installs', {}).items():
                fields = name.split()
                result.append(record('package', fields[0], 'cargo', version=fields[1],
                                     manager='cargo', direct=True, binaries=value.get('bins', [])))
        return result, []

    observe('rustup', rust_records, bool(executable('rustup')))

    def python_packages():
        result, issues = [], []
        script = ('import importlib.metadata as m,json,site; '
                  'roots=list(dict.fromkeys([str(p) for p in __import__("sys").path if p.endswith("site-packages")]+[site.getusersitepackages()])); '
                  'print(json.dumps([{ "name":d.metadata["Name"],"version":d.version,"path":str(d.locate_file(""))} for d in m.distributions(path=roots)]))')
        for path in sorted(interpreters):
            try:
                for item in json.loads(query([path, '-I', '-c', script])):
                    if item.get('name'):
                        result.append(record('package', item['name'], 'python', item['path'] + '/' + item['name'],
                                             item['version'], manager='pip', interpreter=path, direct=None))
            except (OSError, ValueError, subprocess.SubprocessError):
                issues.append('python_metadata_unavailable')
        return result, issues

    observe('python', python_packages, bool(interpreters))

    def gems():
        result = []
        for line in query([executable('gem'), 'list', '--local']).splitlines():
            match = re.match(r'^(\S+) \(([^)]+)\)', line)
            if match:
                for part in match.group(2).split(','):
                    version = part.strip().removeprefix('default: ').strip()
                    item = record('package', match.group(1), 'gem', version=version,
                                  manager='gem', default=part.strip().startswith('default:'), direct=None)
                    item['id'] += '@' + version
                    result.append(item)
        return result, []

    observe('gem', gems, bool(executable('gem')))

    def sdk_records():
        result, issues = [], []
        sdk = Path(os.environ.get('ANDROID_HOME', home / 'Library/Android/sdk'))
        pending = [(sdk, 0)] if sdk.is_dir() else []
        while pending:
            path, depth = pending.pop()
            metadata = path / 'package.xml'
            if metadata.is_file():
                try:
                    tree = ET.fromstring(metadata.read_bytes())
                    package = next(e for e in tree.iter() if e.tag.split('}')[-1] == 'localPackage')
                    revision = next((e for e in package if e.tag.split('}')[-1] == 'revision'), None)
                    version = '.'.join(e.text or '0' for e in revision) if revision is not None else None
                    result.append(record('sdk', package.attrib['path'], 'android_sdk', path, version,
                                         manager='sdkmanager'))
                except (ValueError, ET.ParseError, StopIteration, KeyError):
                    issues.append('sdk_metadata_unreadable')
            elif depth < 5:
                pending.extend((p, depth + 1) for p in path.iterdir()
                               if p.is_dir() and not p.is_symlink() and not p.name.startswith('.'))
        if executable('xcode-select'):
            developer = Path(query([executable('xcode-select'), '-p']).strip())
            result.append(record('sdk', 'Xcode developer directory', 'xcode', developer))
            for path in developer.glob('Platforms/*.platform/Developer/SDKs/*.sdk'):
                settings = path / 'SDKSettings.json'
                version = json.loads(settings.read_text()).get('Version') if settings.is_file() else None
                result.append(record('sdk', path.stem, 'xcode', path, version))
        return result, issues

    observe('sdks', sdk_records)

    def host_records():
        import importlib.util
        script = Path(repo_root) / 'skills/scripts/sync.py'
        spec = importlib.util.spec_from_file_location('agents_skill_sync', script)
        module = importlib.util.module_from_spec(spec)
        import sys
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        apps = {item['bundle_id'] for item in records if item['kind'] == 'application' and item.get('bundle_id')}
        bundle_ids = {'Codex': 'com.openai.codex', 'TRAE CN': 'cn.trae.app',
                      'Claude': 'com.anthropic.claudefordesktop', 'WorkBuddy': 'com.tencent.workbuddy.mac',
                      'Kimi Work': 'com.moonshot.kimichat'}
        cli_names = {'TRAE CN': 'trae', 'Doubao CLI': 'doubao', 'Kimi Code': 'kimi'}
        skills_source = Path(repo_root) / 'skills'
        sources_by_name = {p.name: p for p in module.discover_skills(skills_source)}
        copy_repo = str(skills_source.resolve())
        result, issues = [], []
        for target in module.agent_targets(home):
            name, root, skills = target.name, target.root, target.skills
            cli = executable(cli_names.get(name, name.casefold())) if name != 'Kimi Work' else None
            app_present = bundle_ids.get(name) in apps
            if not root.is_dir() and not cli and not app_present:
                continue
            host = record('host', name, 'hosts', root, data_root_present=root.is_dir(),
                          application_present=app_present, cli_present=bool(cli),
                          skills_path=str(skills), sync_mode=target.mode, repository_skill_count=len(sources_by_name))
            host['installed'] = app_present or bool(cli)
            result.append(host)
            if not skills.is_dir():
                continue
            copies = {}
            if target.mode == 'copy':
                try:
                    copies = module.read_copy_records(skills, home / module.COPY_STATE)
                except (OSError, ValueError) as error:
                    issues.append(f'{name}: {error}')
            for path in sorted(skills.iterdir()):
                if path.name.startswith('.'):
                    continue
                broken = path.is_symlink() and not path.exists()
                if not broken and not (path / 'SKILL.md').is_file():
                    continue
                expected = sources_by_name.get(path.name)
                managed = expected is not None and (
                    path.resolve() == expected.resolve() if path.is_symlink()
                    else copies.get(path.name, {}).get('repo') == copy_repo
                )
                result.append(record('skill', path.name, 'hosts', path, host=name,
                                     managed=managed, repository_skill=expected is not None, broken_link=broken,
                                     target=str(path.resolve()) if path.is_symlink() else None))
        return result, issues

    observe('hosts', host_records, (Path(repo_root) / 'skills/scripts/sync.py').is_file())

    def commands():
        result, seen, issues = [], set(), []
        versions = {str(Path(item['path']).resolve()): item for item in records
                    if item['kind'] == 'runtime' and item.get('path')}
        for directory in search_path.split(os.pathsep):
            path = Path(directory)
            if not path.is_dir():
                continue
            try:
                children = sorted(path.iterdir())
            except OSError:
                issues.append('command_directory_unreadable')
                continue
            for binary in children:
                try:
                    if not binary.is_file() or not os.access(binary, os.X_OK):
                        continue
                    key = (binary.name, str(binary.resolve()))
                    if key in seen:
                        continue
                    seen.add(key)
                    runtime = versions.get(key[1], {})
                    item = record('command', binary.name, 'path', binary, runtime.get('version'),
                                  discoverable=True, selected=executable(binary.name) == str(binary),
                                  version_source=runtime.get('source'))
                    item['verified'] = runtime.get('verified', False)
                    result.append(item)
                except (OSError, RuntimeError):
                    issues.append('command_entry_unreadable:' + str(binary))
        return result, sorted(set(issues))

    observe('commands', commands)
    for item in records:
        item.setdefault('observed_at', sources.get(item['source'], {}).get('observed_at', now()))
    return dict(sources=sources, records=sorted(records, key=lambda item: (item['kind'], item['name'].casefold(), item['id'])))
