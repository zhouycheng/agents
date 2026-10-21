#!/usr/bin/env python3
"""Prepare an isolated history review without changing the active repository."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import check_project
from privacy import CREDENTIAL, HOME_PATH, PRIVATE_KEY, addresses, text, version_operand


def canonical(path):
    value = path.removeprefix('workstation/')
    for category in ('agent-workflows', 'browser-research', 'coding', 'dart-flutter',
                     'design-media', 'documents', 'workstation', 'writing'):
        value = value.replace('skills/' + category + '/', 'skills/')
    return value


def historical_text(data, filename, policy):
    if b'\0' in data:
        return data
    try:
        value = data.decode('utf-8')
    except UnicodeError:
        return data
    value = HOME_PATH.sub('/Users/User', value)
    allowed = {item['value'] for item in policy['public_addresses']
               if any(canonical(filename) == canonical(path) for path in item['paths'])}
    lines = []
    source_lines = value.splitlines(keepends=True)
    for number, line in enumerate(source_lines):
        for match, address in reversed(list(addresses(line, contextual=True))):
            if str(address) in allowed:
                continue
            if (version_operand(line, source_lines[number - 1] if number else '', filename)
                    or re.search(r'["\'](?:[\w_]*version|version_requirement|build)["\']\s*:\s*["\'][^"\']*$', line[:match.start()], re.I)):
                continue
            replacement = 'default' if '/sbin/route -n get ' in line else '[private-address]'
            line = line[:match.start()] + replacement + line[match.end():]
        lines.append(line)
    return PRIVATE_KEY.sub('[private-key]', CREDENTIAL.sub('[credential]', ''.join(lines))).encode()


def run(command, cwd=None, env=None):
    result = subprocess.run(list(map(str, command)), cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        raise ValueError('history_command_failed:' + str(command[0]))
    return result.stdout


def remove_tool_refs(repository):
    refs = run(['git', 'for-each-ref', '--format=%(refname)', 'refs/codex/'], repository).splitlines()
    for ref in refs:
        run(['git', 'update-ref', '-d', ref], repository)
    return len(refs)


def prepare(root, destination):
    root, destination = root.resolve(), destination.resolve()
    if destination.exists() or destination.is_relative_to(root):
        raise ValueError('history_review_destination_must_be_new_and_external')
    destination.mkdir(parents=True, mode=0o700)
    mirror = destination / 'history.git'
    original_head = run(['git', 'rev-parse', 'HEAD'], root).strip()
    run(['git', 'clone', '--mirror', '--no-local', root, mirror])
    # The local source stays intact; the review copy contains only rewritten refs.
    environment = {**os.environ, 'AGENTS_HISTORY_SOURCE': str(root)}
    file_callback = '''
import os,sys,json
from pathlib import Path
root=Path(os.environ['AGENTS_HISTORY_SOURCE'])
sys.path.insert(0,str(root/'workstation/scripts'))
from prepare_history import historical_text
policy=json.loads((root/'workstation/macos/manifest/privacy-policy.json').read_text())
if mode != b'160000' and blob_id:
    original=value.get_contents_by_identifier(blob_id)
    updated=historical_text(original,filename.decode('utf-8',errors='replace'),policy)
    if updated != original:
        blob_id=value.insert_file_with_contents(updated)
return (filename,mode,blob_id)
'''
    commit_callback = '''
import re,os,sys,json
from pathlib import Path
root=Path(os.environ['AGENTS_HISTORY_SOURCE'])
sys.path.insert(0,str(root/'workstation/scripts'))
from prepare_history import historical_text
policy=json.loads((root/'workstation/macos/manifest/privacy-policy.json').read_text())
for name,email in ((commit.author_name,commit.author_email),(commit.committer_name,commit.committer_email)):
    commit.message=re.sub(rb'(?<![\\w/@])'+re.escape(email)+rb'(?![\\w])',b'User@example.invalid',commit.message)
commit.author_name=commit.committer_name=b'User'
commit.author_email=commit.committer_email=b'User@example.invalid'
commit.message=historical_text(commit.message,'commit_metadata',policy)
'''
    run(['git', 'filter-repo', '--sensitive-data-removal', '--no-fetch',
         '--file-info-callback', file_callback, '--commit-callback', commit_callback], mirror, environment)
    if 'origin' in run(['git', 'remote'], mirror).splitlines():
        run(['git', 'remote', 'remove', 'origin'], mirror)
    removed_refs = remove_tool_refs(mirror)
    run(['git', 'reflog', 'expire', '--expire=now', '--all'], mirror)
    run(['git', 'gc', '--prune=now'], mirror)
    worktree = destination / 'review'
    run(['git', 'clone', '--no-local', mirror, worktree])
    # Overlay the task's current public files so tests cover the implementation.
    for relative in check_project.owned_files(root):
        source, target = root / relative, worktree / relative
        if source.is_file() and not source.is_symlink():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    removed = run(['git', 'diff', '--name-only', '--diff-filter=D'], root).splitlines()
    for relative in removed:
        target = worktree / relative
        if target.is_file():
            target.unlink()
    run(['git', 'config', 'user.name', 'User'], worktree)
    run(['git', 'config', 'user.email', 'User@example.invalid'], worktree)
    payload = dict(prepared_at=datetime.now(timezone.utc).isoformat(),
                   original_head=original_head, rewritten_head=run(['git', 'rev-parse', 'HEAD'], worktree).strip(),
                   commits=int(run(['git', 'rev-list', '--all', '--count'], worktree)),
                   tool_checkpoint_refs_removed=removed_refs,
                   review_directory=text(worktree), active_repository_changed=False,
                   working_changes='current implementation overlaid for review',
                   remote_update='requires separate authorization')
    (destination / 'review.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    return payload


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.root, args.destination), ensure_ascii=False, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError):
        print('{"status":"ERROR","rule":"history_review_failed"}')
        sys.exit(2)
