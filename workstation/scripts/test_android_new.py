import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import inventory


spec = importlib.util.spec_from_file_location('android_new', inventory.MANIFEST / 'gradle/android-new.py')
android_new = importlib.util.module_from_spec(spec)
spec.loader.exec_module(android_new)


class AndroidNewTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.project = Path(self.temporary.name) / 'project'
        (self.project / 'gradle/wrapper').mkdir(parents=True)
        self.catalog = self.project / 'gradle/libs.versions.toml'
        self.wrapper = self.project / 'gradle/wrapper/gradle-wrapper.properties'
        self.lock = json.loads((android_new.ROOT / 'distributions.json').read_text())
        source = next(item for item in self.lock['distributions'] if item['url'] == android_new.SOURCE_URL)
        self.catalog.write_text('[versions]\nandroidGradlePlugin = "9.0.1"\nkotlin = "2.3.20"\n')
        self.wrapper.write_text('distributionUrl=https\\://services.gradle.org/distributions/gradle-9.1.0-bin.zip\n'
                                'distributionSha256Sum=' + source['sha256'] + '\n')

    def test_updates_only_the_expected_plugin_and_verified_wrapper(self):
        android_new.upgrade_project(self.project, self.lock)
        self.assertIn('androidGradlePlugin = "9.4.0"', self.catalog.read_text())
        self.assertIn('kotlin = "2.3.20"', self.catalog.read_text())
        target = next(item for item in self.lock['distributions'] if item['url'] == android_new.TARGET_URL)
        self.assertIn('gradle-9.7.1-bin.zip', self.wrapper.read_text())
        self.assertIn(target['sha256'], self.wrapper.read_text())

    def test_unexpected_template_leaves_both_files_unchanged(self):
        self.wrapper.write_text('distributionUrl=https\\://example.invalid/gradle.zip\n')
        before = self.catalog.read_bytes(), self.wrapper.read_bytes()
        with self.assertRaises(ValueError):
            android_new.upgrade_project(self.project, self.lock)
        self.assertEqual((self.catalog.read_bytes(), self.wrapper.read_bytes()), before)

    def test_failed_wrapper_update_restores_the_catalog(self):
        before = self.catalog.read_bytes(), self.wrapper.read_bytes()
        replace = android_new.os.replace
        def fail_wrapper(source, target):
            if Path(target) == self.wrapper:
                raise OSError('simulated wrapper failure')
            return replace(source, target)
        with mock.patch.object(android_new.os, 'replace', side_effect=fail_wrapper):
            with self.assertRaises(OSError):
                android_new.upgrade_project(self.project, self.lock)
        self.assertEqual((self.catalog.read_bytes(), self.wrapper.read_bytes()), before)

    def test_symbolic_linked_configuration_is_not_modified(self):
        original = self.catalog.read_bytes()
        target = self.project / 'outside.toml'
        target.write_bytes(original)
        self.catalog.unlink()
        self.catalog.symlink_to(target)
        with self.assertRaises(ValueError):
            android_new.upgrade_project(self.project, self.lock)
        self.assertEqual(target.read_bytes(), original)

    def test_existing_project_is_never_overwritten(self):
        with mock.patch('sys.argv', ['android-new', str(self.project)]), \
                mock.patch.object(android_new.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, '已存在'):
                android_new.main()
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
