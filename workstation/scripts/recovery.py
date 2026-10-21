"""Export reviewed installation intent alongside portable recovery candidates."""

import json
import shlex

from privacy import clean, path_ref


STAGES = ['基础工具', '语言运行时与 SDK', '受管配置', '宿主与技能', '定向验证']


def export(snapshot, manifest):
    snapshot = clean(snapshot)
    requirements = json.loads((manifest / 'gradle/distributions.json').read_text())['tools']
    pinned = {'flutter': requirements['flutter'], 'android-studio': requirements['studio'],
              'android-commandlinetools': requirements['android_cli']}
    declared = {(item['type'], item['name']) for item in snapshot['sections']['packages'].get('declared', [])}
    records = snapshot.get('index', {}).get('records', [])
    managed_apps = {path for item in records if item.get('manager') == 'cask' for path in item.get('applications', [])}
    items = []
    for item in records:
        manager, name, version = item.get('manager'), item['name'], item.get('version')
        runtime = name in {'node', 'ruby', 'rust', 'rustup', 'uv', 'flutter', 'android-studio', 'android-commandlinetools'} or name.startswith(('python@', 'openjdk'))
        command, status, stage, confirmed = None, '需要人工操作', 1, False
        if item['kind'] == 'package':
            if manager == 'brew':
                if not item.get('direct'):
                    continue
                command, stage = ['brew', 'install', item.get('package_id', name)], 0
                confirmed = ('brew', name) in declared
            elif manager == 'cask':
                command, stage = ['brew', 'install', '--cask', name], 3
                confirmed = ('cask', name) in declared
            elif manager == 'npm':
                command = ['npm', 'install', '-g', name + ('@' + version if version else '')]
                confirmed = ('npm', name) in declared
            elif manager == 'uv-tool':
                command = ['uv', 'tool', 'install', name + ('==' + version if version else '')]
            elif manager == 'cargo':
                command = ['cargo', 'install', name] + (['--version', version] if version else [])
            elif manager == 'gem':
                if item.get('default'):
                    continue
                command = ['gem', 'install', name] + (['--version', version] if version else [])
            elif manager == 'pip':
                interpreter = item.get('interpreter', '')
                if '/.local/share/uv/python/' in interpreter:
                    command = ['uv', 'pip', 'install', '--python', path_ref(interpreter), name + ('==' + version if version else '')]
            if command:
                status = '可自动恢复'
        elif manager == 'uv-python' and version:
            command, status = ['uv', 'python', 'install', version], '可自动恢复'
        elif manager == 'rustup':
            command, status = ['rustup', 'toolchain', 'install', version or name], '可自动恢复'
        elif item['kind'] == 'sdk' and manager == 'sdkmanager':
            command, status = ['sdkmanager', name], '可自动恢复'
        elif item['kind'] == 'application':
            if item.get('path') in managed_apps or item.get('installation_source') == 'macOS':
                continue
            status, stage = '安装来源待补充', 3
        elif item['kind'] == 'host':
            continue
        else:
            continue
        if runtime:
            stage = 1
        version_requirement = pinned.get(name) or (version if runtime or item['kind'] in ('runtime', 'sdk') else None)
        items.append(dict(name=name, kind=item['kind'], source=item['source'], observed_version=version,
                          path=path_ref(item['path']) if item.get('path') else None,
                          version_policy='安装后核对版本' if version_requirement else '安装渠道' if manager in ('brew', 'cask') else '观察版本',
                          version_requirement=version_requirement,
                          stage=STAGES[stage], status=status, confirmed=confirmed, command=command,
                          install_order=0 if manager in ('brew', 'cask') else 1 if manager in ('uv-python', 'rustup') else 3 if manager == 'sdkmanager' else 2))
        if manager == 'rustup':
            items[-1]['default'] = item.get('default', False)
            if items[-1]['default']:
                items[-1]['post_commands'] = [['rustup', 'default', version or name]]
    items.sort(key=lambda item: (STAGES.index(item['stage']), item['install_order'], item['name'].casefold()))
    for item in items:
        del item['install_order']
    steps = [dict(stage=STAGES[0], name='基础安装入口', status='需要人工操作',
                  commands=[['xcode-select', '--install']],
                  instruction='先确认 Command Line Tools 与 Homebrew；安装来源见项目恢复说明。'),
             dict(stage=STAGES[1], name='语言工具安装入口', status='需要人工操作', commands=[],
                  instruction='按恢复说明安装 uv 与 rustup，再执行已选择的运行时条目。')]
    for component in ('codex', 'shell', 'android', 'gui'):
        steps.append(dict(stage=STAGES[2], name=component, status='可自动恢复',
                          commands=[['${HOME}/.agents/workstation/bin/workstation', 'apply', component]],
                          instruction='模板从当前账号展开路径；按已确认组件执行。'))
    steps += [dict(stage=STAGES[3], name='技能同步', status='需要人工操作',
                   commands=[['python3', '${HOME}/.agents/skills/scripts/sync.py']],
                   instruction='安装宿主后在交互式终端选择目标。'),
              dict(stage=STAGES[4], name='配置与环境验证', status='可自动恢复',
                   commands=[['${HOME}/.agents/workstation/bin/workstation', 'verify'],
                             ['${HOME}/.agents/workstation/bin/workstation', 'inventory', 'refresh']],
                   instruction='核对对应组件行为和采集结果；登录与授权在本机完成。')]
    return dict(schema_version=1, generated_at=snapshot['generated_at'],
                      observation_digest=snapshot['config_digest'], purpose='开发环境恢复候选',
                      stages=STAGES, items=items, steps=steps,
                      private_configuration='${HOME}/.config/agents/private.json')


def command_text(command):
    return ' '.join('"' + token + '"' if token.startswith('${HOME}/') else shlex.quote(token) for token in command)


def markdown(payload):
    lines = ['# 开发环境恢复步骤', '', f'观察时间：{payload["generated_at"]}',
             '先审阅恢复候选，选择需要恢复的软件与组件。清单中的命令用于明确执行步骤。', '']
    def append_steps(stage):
        for step in payload['steps']:
            if step['stage'] != stage:
                continue
            lines.extend(['- ' + step['name'] + '：' + step['instruction'], ''])
            if step['commands']:
                lines.extend(['```sh'] + [command_text(command) for command in step['commands']] + ['```', ''])
    for stage in payload['stages']:
        lines += ['## ' + stage, '']
        if stage in STAGES[:2]:
            append_steps(stage)
        for item in payload['items']:
            if item['stage'] != stage:
                continue
            lines.append('- ' + item['name'] + '：' + item['status'] +
                         ('；版本 ' + str(item['observed_version']) if item.get('observed_version') else '') +
                         ('；要求 ' + str(item['version_requirement']) if item.get('version_requirement') else '') +
                         ('；已确认声明' if item['confirmed'] else '；待审阅候选'))
            if item['command']:
                lines += ['', '```sh', command_text(item['command'])] + [command_text(command) for command in item.get('post_commands', [])] + ['```', '']
        if stage not in STAGES[:2]:
            append_steps(stage)
    return '\n'.join(lines)
