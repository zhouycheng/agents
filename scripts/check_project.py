#!/usr/bin/env python3
"""Check owned project surfaces; print locations and rule IDs only."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from privacy import HOME_PATH, addresses, text, version_operand


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / 'scripts/privacy-policy.json'


def owned_files(root):
    raw = subprocess.check_output(['git', '-C', str(root), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'])
    return sorted(set(p for p in raw.decode().split('\0') if p))


def findings(content, path, policy):
    result = []
    categories = ('agent-workflows', 'browser-research', 'coding', 'dart-flutter', 'design-media', 'documents', 'tools', 'workstation', 'writing')
    def canonical(value):
        if value == 'scripts/privacy-policy.json':
            return 'macos/manifest/privacy-policy.json'
        value = value.removeprefix('workstation/')
        for category in categories:
            value = value.replace('skills/' + category + '/', 'skills/')
        return value
    allowed = {item['value'] for item in policy.get('public_addresses', [])
               if any(canonical(path) == canonical(approved) for approved in item['paths'])}
    lines = content.splitlines()
    for number, line in enumerate(lines, 1):
        for match in HOME_PATH.finditer(line):
            if match.group() not in ('/Users/User', '/home/User'):
                result.append(dict(file=text(path), line=number, rule='user_directory'))
        for match, address in addresses(line, contextual=True):
            if (version_operand(line, lines[number - 2] if number > 1 else '', path)
                    or re.search(r'["\'](?:[\w_]*version|version_requirement|build)["\']\s*:\s*["\'][^"\']*$', line[:match.start()], re.I)):
                continue
            if str(address) not in allowed:
                result.append(dict(file=text(path), line=number, rule='network_address'))
    return result


def links(content, path, root):
    result, fenced = [], False
    from urllib.parse import unquote
    for number, line in enumerate(content.splitlines(), 1):
        if re.match(r'^\s*(```|~~~)', line):
            fenced = not fenced
            continue
        if fenced:
            continue
        for match in re.finditer(r'!?\[[^]\n]*\]\((<[^>]+>|[^\s)]+)(?:\s+[^)]*)?\)', line):
            target = match.group(1).strip('<>')
            if re.match(r'^[\w+.-]+:', target) or target.startswith('#'):
                continue
            target = unquote(target.split('#', 1)[0])
            if target and not (root / path).parent.joinpath(target).exists():
                result.append(dict(file=text(path), line=number, rule='local_link'))
    return result


def secret_scan(root, files, history=False):
    executable = shutil.which('gitleaks')
    if not executable:
        return [dict(file='project', rule='gitleaks_unavailable')]
    with tempfile.TemporaryDirectory(prefix='agents-privacy-') as temporary:
        base = Path(temporary)
        report = base / 'report.json'
        if history:
            command = [executable, 'git', str(root), '--log-opts=--all']
        else:
            content = base / 'content'
            content.mkdir()
            for relative in files:
                source = root / relative
                if source.is_file() and not source.is_symlink():
                    destination = content / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, destination)
            command = [executable, 'dir', str(content)]
        command += ['--redact=100', '--no-banner', '--no-color', '--report-format=json', '--report-path', str(report)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=180)
        if result.returncode not in (0, 1):
            return [dict(file='project', rule='gitleaks_failed')]
        if not report.exists():
            return [] if result.returncode == 0 else [dict(file='project', rule='gitleaks_report_missing')]
        return [dict(file=text(str(item.get('File', 'project')).removeprefix(str(base / 'content') + '/')),
                     line=item.get('StartLine'), rule='credential:' + item.get('RuleID', 'unknown'))
                for item in json.loads(report.read_text())]


def historical_findings(root, policy):
    objects = subprocess.check_output(['git', '-C', str(root), 'rev-list', '--objects', '--all'], text=True).splitlines()
    result, commits = [], set()
    with subprocess.Popen(['git', '-C', str(root), 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        for line in objects:
            fields = line.split(' ', 1)
            oid = fields[0]
            process.stdin.write((oid + '\n').encode()); process.stdin.flush()
            header = process.stdout.readline().decode().strip().split()
            if len(header) != 3:
                raise ValueError('invalid_git_object')
            size = int(header[2]); data = process.stdout.read(size); process.stdout.read(1)
            if header[1] == 'commit':
                commits.add(oid)
                # Author identities are reviewed separately from public source attribution.
                content = data.decode('utf-8', errors='replace')
                result.extend(findings(content, 'commit_metadata', policy))
                for field in ('author', 'committer'):
                    identity = re.search(r'^' + field + r' (.+?) [-+\d]+ [+-]\d{4}$', content, re.M)
                    if identity and identity.group(1) != 'User <User@example.invalid>':
                        result.append(dict(file='commit_metadata', rule='operator_identity'))
            elif header[1] == 'blob' and b'\0' not in data:
                path = fields[1] if len(fields) > 1 else 'historical_file'
                result.extend(findings(path, path, policy))
                result.extend(findings(data.decode('utf-8', errors='replace'), path, policy))
        process.stdin.close()
    return result, len(commits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--history', action='store_true')
    parser.add_argument('--links', action='store_true')
    parser.add_argument('--skip-gitleaks', action='store_true', help='run only structural rules')
    args = parser.parse_args()
    root = args.root.resolve()
    policy = json.loads(POLICY.read_text())
    files, result = owned_files(root), []
    for path in files:
        source = root / path
        if not source.is_file() or source.is_symlink():
            continue
        data = source.read_bytes()
        if b'\0' in data:
            continue
        content = data.decode('utf-8', errors='replace')
        result.extend(findings(path, path, policy))
        result.extend(findings(content, path, policy))
        if args.links and source.suffix == '.md':
            result.extend(links(content, path, root))
    count = 0
    if args.history:
        more, count = historical_findings(root, policy)
        result.extend(more)
    if not args.skip_gitleaks:
        result.extend(secret_scan(root, files, False))
        if args.history:
            result.extend(secret_scan(root, files, True))
    print(json.dumps(dict(status='FAIL' if result else 'PASS', files_checked=len(files),
                          commits_checked=count, rules=dict(Counter(item['rule'] for item in result)),
                          findings=result), ensure_ascii=False, indent=2))
    return 1 if result else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError):
        print('{"status":"ERROR","rule":"privacy_check_failed"}')
        sys.exit(2)
