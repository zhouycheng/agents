#!/usr/bin/env python3
"""Refresh or read this Mac's local, untracked workstation inventory."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import inventory_sources
from privacy import clean, expand_path, text


ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / 'macos/manifest'
STATE = Path(os.environ.get('ENV_STATE_DIR', Path.home() / '.local/state/env'))
SNAPSHOT = STATE / 'inventory.json'
OVERVIEW = STATE / 'overview.md'
MAX_AGE_SECONDS = 12 * 60 * 60
REQUIRED_SECTIONS = {'packages', 'capabilities', 'shell', 'android_flutter'}


def config_digest():
    digest = hashlib.sha256()
    sources = list(MANIFEST.rglob('*')) + list((ROOT / 'scripts').glob('*.py')) + [ROOT / 'bin/workstation']
    for path in sorted(sources):
        if (not path.is_file() or '__pycache__' in path.parts or path.name.startswith('test')
                or path.suffix in {'.md', '.pyc'} or path.name == 'recovery.json'):
            continue
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def run_local(command, timeout=90):
    env = os.environ.copy()
    env['HOMEBREW_NO_AUTO_UPDATE'] = '1'
    env['HOMEBREW_NO_ANALYTICS'] = '1'
    env['UV_OFFLINE'] = '1'
    env['PIP_DISABLE_PIP_VERSION_CHECK'] = '1'
    env['FLUTTER_SUPPRESS_ANALYTICS'] = 'true'
    env['PATH'] = run_path()
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env)


def package_section():
    try:
        result = run_local([str(ROOT / 'scripts/probe.sh'), '--json'])
    except (OSError, subprocess.SubprocessError) as error:
        return {'status': 'unknown', 'error': type(error).__name__}
    try:
        section = json.loads(result.stdout)
        if not isinstance(section, dict) or 'status' not in section:
            raise ValueError('invalid probe result')
    except (ValueError, json.JSONDecodeError):
        return {'status': 'unknown', 'error': 'invalid_package_observation'}
    if result.returncode and section.get('status') != 'unknown':
        section = {'status': 'unknown', 'error': 'package_probe_failed'}
    return section


def command_section(packages, index=None):
    catalog = json.loads((MANIFEST / 'capabilities.json').read_text())
    if catalog.get('schema_version') != 1:
        raise ValueError('unsupported capabilities catalog')
    known_versions = {}
    installed = packages.get('installed', {})
    for item in installed.get('formulae', []) + installed.get('npm', []):
        known_versions[item['name']] = item.get('version')
    commands = {}
    runtimes = {item['path']: item for item in (index or {}).get('records', [])
                if item['kind'] == 'runtime' and item.get('path')}
    for name in catalog['commands']:
        path = shutil.which(name, path=run_path())
        provider = None
        if path:
            parts = Path(path).resolve().parts
            if 'Cellar' in parts:
                provider = parts[parts.index('Cellar') + 1]
            else:
                provider = next((key for key in known_versions if '/node_modules/' + key + '/' in str(Path(path).resolve())), None)
        runtime = runtimes.get(path, {})
        commands[name] = {'present': path is not None, 'path': path,
                          'package_version': known_versions.get(provider),
                          'version': runtime.get('version'), 'verified': runtime.get('verified', False)}
    applications = {}
    for name, path in catalog['applications'].items():
        applications[name] = {'present': Path(path).is_dir(), 'path': path}
    complete = all(item['present'] for item in list(commands.values()) + list(applications.values()))
    return {'status': 'ok' if complete else 'missing', 'commands': commands, 'applications': applications,
            'missing_commands': [name for name, item in commands.items() if not item['present']],
            'missing_applications': [name for name, item in applications.items() if not item['present']]}


def run_path():
    return os.pathsep.join((
        '/opt/homebrew/bin', '/opt/homebrew/sbin', '/usr/local/bin',
        '/usr/bin', '/bin', '/usr/sbin', '/sbin',
        str(Path.home() / '.cargo/bin'), str(Path.home() / '.local/bin'),
        str(Path.home() / '.kimi-code/bin'),
        str(Path.home() / 'Library/Android/sdk/platform-tools'),
        str(Path.home() / 'Library/Android/sdk/emulator'),
        str(Path.home() / 'Library/Android/sdk/cmdline-tools/latest/bin'),
        '/opt/homebrew/opt/openjdk@21/bin', '/opt/homebrew/share/flutter/bin',
    ))


def android_section():
    try:
        result = run_local([sys.executable, str(MANIFEST / 'gradle/android-env.py'), 'check'], timeout=60)
    except (OSError, subprocess.SubprocessError) as error:
        return {'status': 'unknown', 'error': type(error).__name__}
    tools = {}
    distributions = []
    for line in result.stdout.splitlines():
        fields = line.split('\t')
        if len(fields) >= 3 and fields[0] == 'TOOL':
            tools[fields[1]] = fields[2]
        elif len(fields) >= 3 and fields[0] in ('READY', 'MISSING'):
            distributions.append({'ready': fields[0] == 'READY', 'url': fields[1], 'cache': fields[2]})
    stderr = result.stderr.strip()
    issues = []
    for line in stderr.splitlines():
        if line.startswith('Tool/template drift:'):
            issues.append('tool_template_drift')
        elif line.startswith('SDK component missing'):
            issues.append('sdk_component_missing')
        elif 'zsh deployment differs' in line:
            issues.append('shell_configuration_drift')
        elif line.strip():
            issues.append('configuration_drift')
    caches_missing = any(not item['ready'] for item in distributions)
    if result.returncode == 0:
        status = 'ok'
    elif issues:
        status = 'drift'
    elif result.returncode == 1 or 'MISSING\t' in result.stdout:
        status = 'missing'
    else:
        status = 'unknown'
    return {'status': status, 'tools': tools, 'distributions': distributions, 'issues': sorted(set(issues)),
            'tool_status': 'drift' if 'tool_template_drift' in issues else 'ok' if tools else 'unknown',
            'sdk_status': 'missing' if 'sdk_component_missing' in issues else 'ok' if tools else 'unknown',
            'configuration_status': 'drift' if any('configuration' in code for code in issues) else 'ok',
            'cache_status': 'missing' if caches_missing else 'ok' if distributions else 'unknown',
            'error': 'android_check_failed' if result.returncode and not issues and not distributions else None}


def validate_snapshot(result):
    if not isinstance(result, dict) or result.get('schema_version') not in (1, 2):
        raise ValueError('unsupported_inventory_schema')
    if not isinstance(result.get('generated_at'), str) or not isinstance(result.get('config_digest'), str):
        raise ValueError('invalid_inventory_metadata')
    sections = result.get('sections')
    if not isinstance(sections, dict) or set(sections) != REQUIRED_SECTIONS:
        raise ValueError('missing_inventory_sections')
    allowed = {'ok', 'drift', 'missing', 'partial', 'unknown'}
    if any(not isinstance(sections[name], dict) or sections[name].get('status') not in allowed for name in REQUIRED_SECTIONS):
        raise ValueError('invalid_inventory_section')
    if result['schema_version'] == 2:
        index = result.get('index')
        if (not isinstance(index, dict) or not isinstance(index.get('records'), list)
                or not isinstance(index.get('sources'), dict) or not index['sources']):
            raise ValueError('invalid_inventory_index')
        if any(not isinstance(item, dict) or any(not isinstance(item.get(key), str) or not item[key]
               for key in ('id', 'kind', 'name', 'source')) for item in index['records']):
            raise ValueError('invalid_inventory_record')
        if any(not isinstance(source, dict) or source.get('status') not in allowed
               for source in index['sources'].values()):
            raise ValueError('invalid_inventory_source')
    return result


def load_snapshot():
    try:
        result = json.loads(SNAPSHOT.read_text())
        return clean(validate_snapshot(result))
    except (FileNotFoundError, ValueError, OSError) as error:
        raise ValueError('no_usable_local_inventory') from error


def freshness(snapshot):
    try:
        validate_snapshot(snapshot)
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(snapshot['generated_at'])).total_seconds()
        digest_matches = snapshot['config_digest'] == config_digest()
        if snapshot['schema_version'] == 1:
            return 'stale'
    except (KeyError, TypeError, ValueError, OSError):
        return 'unknown'
    return 'fresh' if 0 <= age <= MAX_AGE_SECONDS and digest_matches else 'stale'


def atomic_write(payload):
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.umask(0o077)
    descriptor, temporary = tempfile.mkstemp(prefix='.inventory.', suffix='.tmp', dir=STATE)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(clean(payload), stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, SNAPSHOT)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def refresh():
    packages = package_section()
    try:
        previous = load_snapshot()
    except ValueError:
        previous = None
    payload = {
        'schema_version': 2,
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'config_digest': config_digest(),
        'sections': {'packages': packages},
    }
    payload['index'] = inventory_sources.collect(packages, run_local, run_path(), ROOT.parent)
    payload['sections']['capabilities'] = command_section(packages, payload['index'])
    payload['sections']['shell'] = packages.get('shell', {'status': 'unknown'})
    payload['sections']['android_flutter'] = android_section()
    for section in payload['sections'].values():
        section['observed_at'] = datetime.now(timezone.utc).isoformat()
    if previous:
        for name, section in payload['sections'].items():
            old = previous.get('sections', {}).get(name, {})
            if section.get('status') == 'ok':
                continue
            if old.get('status') == 'ok':
                section['last_successful'] = {
                    'observed_at': previous.get('generated_at'),
                    'result': old,
                }
            elif old.get('last_successful'):
                section['last_successful'] = old['last_successful']
        for name, source in payload['index']['sources'].items():
            old = previous.get('index', {}).get('sources', {}).get(name, {})
            if source['status'] != 'ok' and old:
                source['last_successful_at'] = old.get('observed_at') if old.get('status') == 'ok' else old.get('last_successful_at')
    payload = clean(validate_snapshot(payload))
    atomic_write(payload)
    write_overview(payload)
    print(f'{text(SNAPSHOT)} ({freshness(payload)})')
    return 0 if healthy(payload) else 1


def healthy(snapshot):
    validate_snapshot(snapshot)
    return all(item['status'] == 'ok' for item in snapshot['sections'].values()) and all(
        item['status'] == 'ok' for item in snapshot.get('index', {}).get('sources', {}).values())


def overview(snapshot):
    from collections import Counter
    snapshot = clean(snapshot)
    records = snapshot.get('index', {}).get('records', [])
    counts = Counter(item['kind'] for item in records)
    architecture = next((item.get('architecture') for item in records if item['kind'] == 'system'), 'unknown')
    lines = ['# 本机环境概览', '', f'观察时间：{snapshot["generated_at"]}',
             f'系统架构：{architecture}。新鲜度由 inventory status 实时判断；配置或工具变化后按需刷新。', '',
             '## 覆盖范围', '', ' | '.join(f'{kind}: {count}' for kind, count in sorted(counts.items())), '',
             '## 系统与运行时', '', '| 名称 | 版本 | 来源 | 路径 |', '| --- | --- | --- | --- |']
    for item in records:
        if item['kind'] in ('system', 'runtime'):
            cells = [item['name'], item.get('version') or '未核验', item.get('installation_source', item['source']), item.get('path') or '—']
            lines.append('| ' + ' | '.join(str(cell).replace('|', '\\|').replace('\n', ' ') for cell in cells) + ' |')
    commands = snapshot['sections']['capabilities'].get('commands', {})
    lines += ['', '## 开发能力入口', '', '受管搜索路径已发现：' + '、'.join(name for name, item in commands.items() if item['present']),
              'Android 平台：' + '、'.join(item['name'] for item in records if item['kind'] == 'sdk' and item['name'].startswith('platforms;')),
              '应用：' + '、'.join(Path(item['path']).stem for item in snapshot['sections']['capabilities'].get('applications', {}).values() if item['present'])]
    lines += ['', '## 配置与采集状态', '']
    for name, section in snapshot['sections'].items():
        lines.append(f'- {name}: {section["status"]}')
        if name == 'android_flutter':
            lines.append('  ' + '; '.join(f'{key}: {section.get(key, "unknown")}' for key in
                                         ('tool_status', 'sdk_status', 'configuration_status', 'cache_status')))
    for name, source in snapshot.get('index', {}).get('sources', {}).items():
        if source['status'] != 'ok':
            lines.append(f'- 采集 {name}: {source["status"]}')
    lines += ['', '## Agent 宿主', '']
    for item in records:
        if item['kind'] == 'host':
            skills = [s for s in records if s['kind'] == 'skill' and s.get('host') == item['name']]
            lines.append(f'- {item["name"]}: 应用或 CLI {"已发现" if item["installed"] else "未发现"}；技能 {len(skills)}；仓库技能名称 {sum(s.get("repository_skill", False) for s in skills)}/{item.get("repository_skill_count", "unknown")}；失效链接 {sum(s.get("broken_link", False) for s in skills)}')
    lines += ['', '明细：`bin/workstation inventory find <关键词> --json`',
              '恢复候选：`bin/workstation inventory export`', '恢复步骤：`bin/workstation inventory export --format markdown`', '']
    return '\n'.join(lines)


def write_overview(snapshot):
    content = overview(snapshot)
    descriptor, temporary = tempfile.mkstemp(prefix='.overview.', dir=STATE)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(content)
        os.replace(temporary, OVERVIEW)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def find(snapshot, query):
    needle = query.casefold()
    records = [item for item in snapshot.get('index', {}).get('records', [])
               if needle in ' '.join(str(item.get(key) or '') for key in ('name', 'path', 'source', 'bundle_id')).casefold()]
    current = shutil.which(query)
    if current:
        scope = 'host_runtime' if 'codex-runtimes' in str(Path(current).resolve()) else 'current_process'
        records.append(clean(inventory_sources.record('command', query, scope, current, discoverable=True,
                                                       context='current_process')))
    return dict(generated_at=snapshot['generated_at'], freshness=freshness(snapshot), records=clean(records))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('refresh', 'show', 'status', 'overview', 'find', 'export'))
    parser.add_argument('query', nargs='?')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--format', choices=('json', 'markdown'), default='json')
    args = parser.parse_args()
    if args.command == 'refresh':
        return refresh()
    snapshot = load_snapshot()
    if args.command == 'find':
        if not args.query:
            parser.error('find requires a query')
        result = find(snapshot, args.query)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            for item in result['records']:
                print('\t'.join(str(item.get(key) or '—') for key in ('kind', 'name', 'version', 'source', 'path')))
        return 0
    if args.command == 'overview':
        print(overview(snapshot), end='')
        return 0
    if args.command == 'export':
        from recovery import export, markdown
        result = export(snapshot, MANIFEST)
        print(markdown(result) if args.format == 'markdown' else json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == 'show':
        print(json.dumps(snapshot, ensure_ascii=False, indent=2))
        return 0
    else:
        print(f'{freshness(snapshot)}\t{snapshot["generated_at"]}\t{text(SNAPSHOT)}')
        for name, section in snapshot.get('sections', {}).items():
            print(f'{name}\t{section.get("status", "unknown")}')
            if name == 'shell':
                for path in section.get('insecure_directories', []):
                    print(f'  insecure: {path}')
            if name == 'capabilities':
                for group in ('missing_commands', 'missing_applications'):
                    if section.get(group):
                        print(f'  {group}: {", ".join(section[group])}')
        for name, source in snapshot.get('index', {}).get('sources', {}).items():
            print(f'source:{name}\t{source["status"]}\t{source.get("count", 0)}')
    return 0 if freshness(snapshot) == 'fresh' and healthy(snapshot) else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'inventory: {text(error)}', file=sys.stderr)
        sys.exit(2)
