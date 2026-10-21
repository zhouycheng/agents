import json
from pathlib import Path
import subprocess
import unittest
from unittest import mock

import check_project
import inventory
from privacy import clean, expand_path, path_ref
from prepare_history import historical_text, remove_tool_refs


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


if __name__ == '__main__':
    unittest.main()
