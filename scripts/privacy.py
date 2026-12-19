"""Format portable workstation data and keep diagnostics free of private values."""

import ipaddress
import re
from pathlib import Path


HOME_PATH = re.compile(r'/(?:Users|home)/[^/\s<>"\'`),;\]}]+')
ADDRESS = re.compile(r'(?<![\w.:])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])|'
                     r'(?<![\w:])(?:[a-fA-F0-9]{0,4}:){2,}[a-fA-F0-9:.]+(?![\w:])')
CREDENTIAL = re.compile(r'\b(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|'
                        r'sk-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16})\b')
PRIVATE_KEY = re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----.*?'
                         r'-----END (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----', re.S)


def addresses(value, contextual=False):
    for match in ADDRESS.finditer(value):
        try:
            address = ipaddress.ip_address(match.group())
        except ValueError:
            continue
        if contextual and address.version == 6:
            before = value[:match.start()]
            literal = before.endswith(('"', "'", '`', '://['))
            network = re.search(r'(?i)\b(?:host|address|ipv6|proxy|no_proxy)\b', value)
            if not literal and not network and re.fullmatch(r'[a-fA-F0-9]::[a-fA-F0-9]', match.group()):
                continue
        yield match, address


def version_operand(line, previous_line, path):
    return (path.removeprefix('workstation/') == 'macos/manifest/recovery.json'
            and previous_line.strip() == '"--version",'
            and re.fullmatch(r'\s*"\d+(?:\.\d+){1,3}(?:[-+._][\w.-]+)?",?\s*', line) is not None)


def text(value):
    value = HOME_PATH.sub('/Users/User', str(value))
    value = PRIVATE_KEY.sub('[private-key]', value)
    value = CREDENTIAL.sub('[credential]', value)
    value = re.sub(r'(?i)(\b(?:password|access_token|api_key|client_secret)\s*[:=]\s*)[^\s,;]+',
                   r'\1[private-value]', value)
    value = re.sub(r'(?i)(https?://)[^/\s@]+:[^/\s@]+@[^/\s]+', '[private-connection]', value)
    value = re.sub(r'(?i)([?&](?:token|key|password|secret|access_token)=)[^&\s]+',
                   r'\1[private-value]', value)
    for match, _ in reversed(list(addresses(value))):
        value = value[:match.start()] + '[address]' + value[match.end():]
    return value


def clean(value):
    if isinstance(value, dict):
        return {text(key): item if key in ('version', 'package_version', 'build', 'observed_version', 'version_requirement')
                and isinstance(item, str) and re.fullmatch(r'[\w.+() -]{1,128}', item)
                and any(c.isdigit() for c in item) and not CREDENTIAL.search(item)
                else clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    if isinstance(value, (str, Path)):
        return text(value)
    return value


def expand_path(value):
    value = str(value)
    for prefix in ('/Users/User', '/home/User', '${HOME}', '$HOME', '~'):
        if value == prefix or value.startswith(prefix + '/'):
            return Path.home() / value[len(prefix):].lstrip('/')
    return Path(value)


def path_ref(value):
    value = text(value)
    return '${HOME}' + value[len('/Users/User'):] if value.startswith('/Users/User') else value


if __name__ == '__main__':
    import json
    import os
    import subprocess
    import sys
    if sys.argv[1:2] == ['--run']:
        command = sys.argv[2:]
        result = subprocess.run(command, capture_output=True, text=True,
                                env={**os.environ, 'WORKSTATION_PUBLIC_OUTPUT': command[0]})
        try:
            output = json.dumps(clean(json.loads(result.stdout)), ensure_ascii=False) + '\n' if '--json' in command else text(result.stdout)
        except ValueError:
            output = text(result.stdout)
        print(output, end='')
        print(text(result.stderr), end='', file=sys.stderr)
        sys.exit(result.returncode)
    value = sys.stdin.read()
    if '--json' in sys.argv:
        print(json.dumps(clean(json.loads(value)), ensure_ascii=False))
    else:
        print(text(value), end='')
