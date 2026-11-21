import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest import mock

import check_project
import inventory
import inventory_sources
from privacy import clean, expand_path, path_ref, text
import recovery
from prepare_history import historical_text, remove_tool_refs


def snapshot():
    return dict(schema_version=2, generated_at=inventory.inventory_sources.now(), config_digest='digest',
                sections={name: {'status': 'ok'} for name in inventory.REQUIRED_SECTIONS},
                index={'records': [], 'sources': {'applications': {'status': 'ok', 'count': 0}}})


class PrivacyTests(unittest.TestCase):
    def test_history_tool_references_are_removed_by_namespace(self):
        with mock.patch('prepare_history.run', side_effect=['refs/codex/checkpoint\n', '']) as run:
            self.assertEqual(remove_tool_refs(Path('review')), 1)
        self.assertEqual(run.call_args_list[-1].args[0], ['git', 'update-ref', '-d', 'refs/codex/checkpoint'])

    def test_paths_credentials_and_connections_are_removed_recursively(self):
        private_path = '/'.join(('', 'Users', 'Account', 'tools', 'python'))
        address = '.'.join(('10', '42', '7', '11'))
        token = 'ghp_' + 'a' * 36
        version = '.'.join(('21', '0', '12', '1'))
        value = clean(dict(path=private_path, diagnostic='https://person:password@' + address,
                           previous={'access': token}, version=version, version_requirement=version))
        encoded = json.dumps(value)
        for forbidden in (private_path, address, token, 'person:password'):
            self.assertNotIn(forbidden, encoded)
        self.assertEqual(value['path'], '/Users/User/tools/python')
        self.assertEqual(value['version'], version)
        self.assertEqual(value['version_requirement'], version)

    def test_portable_paths_expand_for_the_new_account(self):
        with mock.patch.object(Path, 'home', return_value=Path('/temporary/account')):
            self.assertEqual(expand_path('/Users/User/.agents'), Path('/temporary/account/.agents'))
            self.assertEqual(expand_path('${HOME}/.agents'), Path('/temporary/account/.agents'))
        self.assertEqual(path_ref('/Users/User/.agents'), '${HOME}/.agents')

    def test_command_output_and_exit_status_are_preserved(self):
        path = '/'.join(('', 'Users', 'Account', 'tool'))
        command = ['python3', '-c', 'import sys; print(sys.argv[1]); sys.exit(7)', path]
        result = subprocess.run(['python3', str(inventory.ROOT / 'scripts/privacy.py'), '--run', *command],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout.strip(), '/Users/User/tool')

    def test_network_rules_distinguish_syntax_and_scoped_protocol_exceptions(self):
        policy = json.loads(check_project.POLICY.read_text())
        self.assertEqual(check_project.findings('q[0::2]; module a::b', 'example.py', policy), [])
        address = next(item['value'] for item in policy['public_addresses'] if '回环' in item['purpose'])
        self.assertEqual(check_project.findings('host="' + address + '"',
                                               'skills/design-media/chatgpt-imagegen/chatgpt-imagegen', policy), [])
        result = check_project.findings('host="' + address + '"', 'new_configuration.py', policy)
        self.assertEqual(result[0]['rule'], 'network_address')
        self.assertNotIn(address, json.dumps(result))
        ipv6 = ':'.join(('fd42', 'abcd', '', '1'))
        result = check_project.findings('endpoint ' + ipv6, 'new_configuration.txt', policy)
        self.assertEqual(result[0]['rule'], 'network_address')
        self.assertNotIn(ipv6, json.dumps(result))

    def test_recovery_version_operands_are_scoped_to_the_manifest(self):
        policy = json.loads(check_project.POLICY.read_text())
        version = '.'.join(('0', '6', '4', '1'))
        payload = json.dumps({'command': ['gem', 'install', 'example', '--version', version]}, indent=2)
        path = 'workstation/macos/manifest/recovery.json'
        self.assertEqual(check_project.findings(payload, path, policy), [])
        self.assertEqual(historical_text(payload.encode(), path, policy).decode(), payload)
        self.assertEqual(check_project.findings(payload, 'new_configuration.json', policy)[0]['rule'],
                         'network_address')
        bare = json.dumps({'endpoint': version}, indent=2)
        self.assertEqual(check_project.findings(bare, path, policy)[0]['rule'], 'network_address')

    def test_history_normalization_keeps_protocol_constants_and_hides_device_data(self):
        policy = json.loads(check_project.POLICY.read_text())
        home = '/'.join(('', 'Users', 'Account', 'project'))
        device = '.'.join(('10', '42', '7', '11'))
        public = policy['public_addresses'][0]['value']
        payload = ('path="' + home + '"\nhost="' + device + '"\ncallback="http://' + public + '/cb"\n').encode()
        result = historical_text(payload, 'skills/chatgpt-imagegen/chatgpt-imagegen', policy).decode()
        self.assertNotIn(home, result)
        self.assertNotIn(device, result)
        self.assertIn(public, result)


class InventorySchemaTests(unittest.TestCase):
    def test_empty_or_incomplete_sections_are_invalid(self):
        value = snapshot()
        value['sections'] = {}
        with self.assertRaisesRegex(ValueError, 'missing_inventory_sections'):
            inventory.validate_snapshot(value)
        self.assertEqual(inventory.freshness(value), 'unknown')

    def test_malformed_source_metadata_is_rejected(self):
        for sources in ([], {'applications': None}):
            value = snapshot()
            value['index']['sources'] = sources
            with self.assertRaises(ValueError):
                inventory.validate_snapshot(value)

    def test_old_snapshot_is_readable_and_requires_refresh(self):
        value = snapshot()
        value['schema_version'] = 1
        with mock.patch.object(inventory, 'config_digest', return_value='digest'):
            self.assertEqual(inventory.freshness(value), 'stale')

    def test_failed_source_prevents_healthy_status(self):
        value = snapshot()
        value['index']['sources']['applications']['status'] = 'unknown'
        self.assertFalse(inventory.healthy(value))

    def test_current_command_context_is_separate_from_snapshot(self):
        value = snapshot()
        original = json.dumps(value)
        with mock.patch.object(inventory.shutil, 'which', return_value='/host/codex-runtimes/dependencies/pnpm'), \
                mock.patch.object(inventory, 'freshness', return_value='fresh'):
            result = inventory.find(value, 'pnpm')
        self.assertEqual(result['records'][0]['source'], 'host_runtime')
        self.assertEqual(json.dumps(value), original)

    def test_refresh_sanitizes_previous_values_and_writes_matching_overview(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            previous = snapshot()
            previous['sections']['shell']['diagnostic'] = str(Path.home() / 'private-file')
            packages = dict(status='ok', observation_status='ok', npm_status='ok',
                            shell={'status': 'drift'}, installed={})
            with mock.patch.object(inventory, 'STATE', state), \
                    mock.patch.object(inventory, 'SNAPSHOT', state / 'inventory.json'), \
                    mock.patch.object(inventory, 'OVERVIEW', state / 'overview.md'), \
                    mock.patch.object(inventory, 'load_snapshot', return_value=previous), \
                    mock.patch.object(inventory, 'package_section', return_value=packages), \
                    mock.patch.object(inventory, 'command_section', return_value={'status': 'ok'}), \
                    mock.patch.object(inventory, 'android_section', return_value={'status': 'ok'}), \
                    mock.patch.object(inventory.inventory_sources, 'collect', return_value=previous['index']), \
                    mock.patch.object(inventory, 'config_digest', return_value='digest'), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(inventory.refresh(), 1)
            payload = json.loads((state / 'inventory.json').read_text())
            self.assertNotIn(str(Path.home()), (state / 'inventory.json').read_text())
            self.assertIn('last_successful', payload['sections']['shell'])
            self.assertEqual((state / 'overview.md').read_text(), inventory.overview(payload))
            self.assertEqual((state / 'inventory.json').stat().st_mode & 0o777, 0o600)

    def test_android_configuration_and_cache_are_distinct(self):
        output = 'TOOL\tflutter\t1.2.3\nMISSING\thttps://example.invalid/gradle.zip\t/cache\n'
        result = subprocess.CompletedProcess([], 2, output, 'zsh deployment differs; run configuration deployment')
        with mock.patch.object(inventory, 'run_local', return_value=result):
            section = inventory.android_section()
        self.assertEqual(section['tool_status'], 'ok')
        self.assertEqual(section['sdk_status'], 'ok')
        self.assertEqual(section['configuration_status'], 'drift')
        self.assertEqual(section['cache_status'], 'missing')

    def test_android_sdk_checks_support_physical_device_only(self):
        spec = importlib.util.spec_from_file_location('android_env', inventory.MANIFEST / 'gradle/android-env.py')
        android_env = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(android_env)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, gradle, prefix = root / 'sdk', root / 'gradle', root / 'brew'
            components = ('platform-tools/adb', 'platforms/android-36/android.jar',
                          'platforms/android-37.0/android.jar', 'build-tools/36.0.0/aapt2',
                          'ndk/28.2.13676358/source.properties', 'cmake/3.22.1/bin/cmake')
            for component in components:
                path = sdk / component
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            java = prefix / 'opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin/java'
            java.parent.mkdir(parents=True)
            java.touch()
            target = gradle / 'init.d/10-codex-android-mirrors.init.gradle'
            target.parent.mkdir(parents=True)
            target.write_bytes((android_env.ROOT / 'codex-android-mirrors.init.gradle').read_bytes())
            (gradle / 'gradle.properties').write_text(
                f'org.gradle.java.installations.paths={prefix}/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home,'
                f'{prefix}/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home\n')
            gui = {'PUB_HOSTED_URL': 'https://pub.flutter-io.cn',
                   'FLUTTER_STORAGE_BASE_URL': 'https://storage.flutter-io.cn'}
            def launchctl(command, **kwargs):
                return subprocess.CompletedProcess(command, 0, gui[command[-1]])
            with mock.patch.object(android_env, 'HOME', root), \
                    mock.patch.object(android_env, 'BREW_PREFIX', prefix), \
                    mock.patch.dict(os.environ, {'ANDROID_HOME': str(sdk)}), \
                    mock.patch.object(android_env, 'matches', return_value=True), \
                    mock.patch.object(android_env.subprocess, 'run', side_effect=launchctl):
                self.assertEqual(android_env.configuration(gradle, False), [])
                (sdk / 'platform-tools/adb').unlink()
                self.assertTrue(any('platform-tools/adb' in issue for issue in android_env.configuration(gradle, False)))


class SourceTests(unittest.TestCase):
    def test_java_launcher_reports_the_runtime_installation_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'java'
            binary.write_text('#!/bin/sh\n')
            binary.chmod(0o755)
            version = '.'.join(('21', '0', '12', '1'))
            def run(command, **kwargs):
                return subprocess.CompletedProcess(command, 0, '',
                    'Property settings:\n    java.home = /opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home\nopenjdk version "' + version + '"\n')
            with mock.patch.dict(os.environ, {'ANDROID_HOME': str(root / 'sdk')}):
                result = inventory_sources.collect({}, run, str(root), root, home=root, app_roots=[root / 'Applications'])
            java = next(item for item in result['records'] if item['kind'] == 'runtime' and item['name'] == 'java')
            self.assertEqual(java['installation_source'], 'homebrew')
            self.assertEqual(java['version'], version)
            self.assertTrue(java['verified'])

    def test_application_bundle_identity_survives_name_variant(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / 'FreeCAD Weekly.app/Contents'
            app.mkdir(parents=True)
            (app / 'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleIdentifier='org.freecad.FreeCAD',
                                                                  CFBundleShortVersionString='27.1.0')))
            records, errors = inventory_sources.application_records([root])
            self.assertEqual(errors, [])
            self.assertEqual(records[0]['bundle_id'], 'org.freecad.FreeCAD')
            self.assertEqual(records[0]['name'], 'FreeCAD Weekly')

    def test_host_inventory_uses_sync_paths_and_distinguishes_runtime_from_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / 'repo'
            source = repo / 'skills/scripts/sync.py'
            source.parent.mkdir(parents=True)
            source.write_bytes((inventory.ROOT.parent / 'skills/scripts/sync.py').read_bytes())
            applications = root / 'Applications'
            for app, info in (('Unknown', {}), ('Kimi', {'CFBundleIdentifier': 'com.moonshot.kimichat'})):
                plist = applications / (app + '.app') / 'Contents/Info.plist'
                plist.parent.mkdir(parents=True)
                plist.write_bytes(plistlib.dumps(info))

            binaries = root / 'bin'
            binaries.mkdir()
            for command in ('kimi', 'doubao'):
                binary = binaries / command
                binary.write_text('#!/bin/sh\n')
                binary.chmod(0o755)
            kimi_code = root / 'custom-kimi'
            kimi_work = root / 'Library/Application Support/kimi-desktop/daimon-share/daimon/skills'
            doubao = root / 'Doubao/skills'
            codebuddy = root / '.codebuddy/skills'
            for path in (kimi_code, kimi_work, doubao, codebuddy):
                path.mkdir(parents=True)
            demo = doubao / 'example/SKILL.md'
            demo.parent.mkdir()
            demo.write_text('Example skill')

            def run(command, **kwargs):
                return subprocess.CompletedProcess(command, 0, '', '')

            with mock.patch('platform.system', return_value='Darwin'), mock.patch.dict(os.environ, {
                'KIMI_CODE_HOME': str(kimi_code),
                'ANDROID_HOME': str(root / 'sdk'),
            }):
                result = inventory_sources.collect({}, run, str(binaries), repo, home=root,
                                                   app_roots=[applications])

            hosts = {item['name']: item for item in result['records'] if item['kind'] == 'host'}
            self.assertEqual(set(hosts), {'Kimi Code', 'Kimi Work', 'Doubao CLI', 'CodeBuddy'})
            self.assertEqual(hosts['Kimi Code']['skills_path'], str(kimi_code / 'skills'))
            self.assertEqual(hosts['Kimi Code']['sync_mode'], 'link')
            self.assertTrue(hosts['Kimi Code']['cli_present'])
            self.assertEqual(hosts['Kimi Work']['skills_path'], str(kimi_work))
            self.assertEqual(hosts['Kimi Work']['sync_mode'], 'copy')
            self.assertTrue(hosts['Kimi Work']['application_present'])
            self.assertTrue(hosts['Doubao CLI']['cli_present'])
            self.assertTrue(hosts['CodeBuddy']['data_root_present'])
            self.assertFalse(hosts['CodeBuddy']['installed'])
            skills = [item for item in result['records'] if item['kind'] == 'skill']
            self.assertEqual([(item['host'], item['name']) for item in skills], [('Doubao CLI', 'example')])

    def test_source_timeout_does_not_discard_other_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binaries = root / 'bin'
            binaries.mkdir()
            uv = binaries / 'uv'
            uv.write_text('#!/bin/sh\n')
            uv.chmod(0o755)
            app = root / 'Applications/Example.app/Contents'
            app.mkdir(parents=True)
            (app / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': 'org.example.app'}))
            def run(command, **kwargs):
                raise subprocess.TimeoutExpired('probe', 20)
            with mock.patch.dict(os.environ, {'ANDROID_HOME': str(root / 'sdk')}):
                result = inventory_sources.collect({}, run, str(binaries), root, home=root,
                                                   app_roots=[root / 'Applications'])
            self.assertEqual(result['sources']['uv']['status'], 'unknown')
            self.assertEqual(result['sources']['applications']['status'], 'ok')
            self.assertTrue(any(item['kind'] == 'application' for item in result['records']))


class RecoveryTests(unittest.TestCase):
    def test_candidates_preserve_intent_versions_and_stage_order(self):
        value = snapshot()
        gem_version = '.'.join(('0', '6', '4', '1'))
        value['sections']['packages']['declared'] = [{'type': 'brew', 'name': 'node'},
                                                     {'type': 'cask', 'name': 'android-cli'}]
        value['index']['records'] = [
            inventory_sources.record('package', 'node', 'homebrew', version='26.9.0', manager='brew', direct=True),
            inventory_sources.record('package', 'android-cli', 'homebrew', version='1.0.16406183', manager='cask'),
            inventory_sources.record('package', 'extra', 'homebrew', version='1.0.0', manager='brew', direct=True),
            inventory_sources.record('package', 'dependency', 'homebrew', manager='brew', direct=False),
            inventory_sources.record('runtime', 'Python', 'uv', version='3.12.14', manager='uv-python'),
            inventory_sources.record('runtime', 'stable', 'rustup', version='1.98.1', manager='rustup', default=True),
            inventory_sources.record('package', 'global-tool', 'npm', version='1.0.0', manager='npm'),
            inventory_sources.record('package', 'example-gem', 'gem', version=gem_version, manager='gem'),
            inventory_sources.record('application', 'Manual App', 'applications', '/Applications/Manual App.app'),
        ]
        result = recovery.export(value, inventory.MANIFEST)
        by_name = {item['name']: item for item in result['items']}
        self.assertTrue(by_name['node']['confirmed'])
        self.assertEqual(by_name['node']['stage'], recovery.STAGES[1])
        self.assertEqual(by_name['node']['version_requirement'], '26.9.0')
        self.assertTrue(by_name['android-cli']['confirmed'])
        self.assertEqual(by_name['android-cli']['version_requirement'], '1.0.16406183')
        self.assertEqual(by_name['android-cli']['stage'], recovery.STAGES[1])
        self.assertFalse(by_name['extra']['confirmed'])
        self.assertNotIn('dependency', by_name)
        self.assertEqual(by_name['Python']['command'], ['uv', 'python', 'install', '3.12.14'])
        self.assertEqual(by_name['stable']['post_commands'], [['rustup', 'default', '1.98.1']])
        self.assertEqual(by_name['example-gem']['command'], ['gem', 'install', 'example-gem', '--version', gem_version])
        self.assertEqual(by_name['Manual App']['status'], '安装来源待补充')
        self.assertLess(result['items'].index(by_name['node']), result['items'].index(by_name['global-tool']))
        self.assertLess(result['items'].index(by_name['Python']), result['items'].index(by_name['global-tool']))
        document = recovery.markdown(result)
        positions = [document.index('## ' + stage) for stage in recovery.STAGES]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(document.index('xcode-select --install'), document.index('brew install extra'))
        self.assertLess(document.index('语言工具安装入口'), document.index('uv python install'))

    def test_recovery_component_runs_with_an_isolated_home(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / '.agents').symlink_to(inventory.ROOT.parent, target_is_directory=True)
            environment = {**os.environ, 'HOME': str(home), 'WORKSTATION_TEST_MODE': '1'}
            command = [str(home / '.agents/workstation/bin/workstation'), 'apply', 'codex']
            result = subprocess.run(command, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertTrue((home / '.codex/environment').is_symlink())
            self.assertTrue((home / '.codex/AGENTS.md').is_symlink())


if __name__ == '__main__':
    unittest.main()
