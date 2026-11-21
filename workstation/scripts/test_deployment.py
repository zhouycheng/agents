import importlib.machinery
import importlib.util
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('workstation', str(ROOT / 'bin/workstation'))
spec = importlib.util.spec_from_loader(loader.name, loader)
workstation = importlib.util.module_from_spec(spec)
loader.exec_module(workstation)


class DeploymentTests(unittest.TestCase):
    def test_codex_links_use_sibling_module_and_apply_is_repeatable(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with mock.patch.object(workstation, 'HOME', home):
                workstation.apply('codex')
                workstation.apply('codex')
            self.assertEqual((home / '.codex/AGENTS.md').readlink(), ROOT.parent / 'codex/AGENTS.md')
            self.assertEqual((home / '.codex/environment').readlink(), ROOT.parent / 'codex/environment')

    def test_unrelated_link_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            destination = home / 'target'
            unrelated = home / 'user-owned'
            unrelated.write_text('user data')
            destination.symlink_to(unrelated)
            with self.assertRaisesRegex(ValueError, 'refusing unrelated link'):
                workstation.link(ROOT.parent / 'codex/AGENTS.md', destination)
            self.assertEqual(destination.readlink(), unrelated)
            self.assertEqual(unrelated.read_text(), 'user data')

    def test_unrelated_real_file_and_directory_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source'
            source.write_text('managed data')
            file = home / 'file'
            file.write_text('user data')
            directory = home / 'directory'
            directory.mkdir()
            for destination in (file, directory):
                with self.assertRaisesRegex(ValueError, 'refusing existing unverified path'):
                    workstation.link(source, destination)
            self.assertEqual(file.read_text(), 'user data')
            self.assertTrue(directory.is_dir())

    def test_generated_files_do_not_replace_links(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source'
            source.write_text('user data')
            destination = home / 'target'
            destination.symlink_to(source)
            with self.assertRaisesRegex(ValueError, 'refusing unrelated link'):
                workstation.write_owned(destination, b'managed data')
            self.assertEqual(source.read_text(), 'user data')

    def test_launchagents_keep_schedule_and_use_new_paths(self):
        inventory, label = workstation.gui_plist('inventory')
        data = plistlib.loads(inventory)
        self.assertEqual(label, 'com.zhou.workstation.inventory')
        self.assertEqual(data['ProgramArguments'], ['/usr/bin/python3', str(ROOT / 'scripts/inventory.py'), 'refresh'])
        self.assertEqual(data['StartCalendarInterval'], [{'Hour': hour, 'Minute': 0} for hour in (0, 6, 12, 18)])
        flutter, label = workstation.gui_plist('flutter')
        data = plistlib.loads(flutter)
        self.assertEqual(label, 'com.zhou.workstation.flutter-mirrors')
        self.assertEqual(data['ProgramArguments'], ['/bin/sh', str(ROOT / 'macos/manifest/launchagents/set-flutter-mirror-env.sh'), 'mirror'])
        self.assertTrue(data['RunAtLoad'])

    def test_node_ca_is_set_at_login(self):
        content, label = workstation.gui_plist('node')
        data = plistlib.loads(content)
        self.assertEqual(label, 'com.local.workstation.node-ca')
        self.assertEqual(data['ProgramArguments'],
                         ['/bin/launchctl', 'setenv', 'NODE_EXTRA_CA_CERTS', '/etc/ssl/cert.pem'])
        self.assertTrue(data['RunAtLoad'])
        self.assertNotIn('StartCalendarInterval', data)

    def test_android_and_gui_restore_into_the_selected_home(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with mock.patch.object(workstation, 'HOME', home), \
                    mock.patch.object(workstation, 'TEST_MODE', True), \
                    mock.patch.object(workstation, 'run', return_value=0):
                workstation.apply('android')
                workstation.apply('gui')
            self.assertIn(str(home / 'Library/Android/sdk'), (home / '.androidrc').read_text())
            self.assertTrue((home / '.gradle/init.d/10-codex-android-mirrors.init.gradle').is_symlink())
            for kind in ('flutter', 'inventory', 'node'):
                data, label = workstation.gui_plist(kind)
                installed = plistlib.loads((home / 'Library/LaunchAgents' / (label + '.plist')).read_bytes())
                self.assertTrue(installed['StandardOutPath'].startswith(str(home)))


if __name__ == '__main__':
    unittest.main()
