#!/usr/bin/env python3
"""Create an Android CLI project with a supported API 37 toolchain."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
SOURCE_URL = 'https://services.gradle.org/distributions/gradle-9.1.0-bin.zip'
TARGET_URL = 'https://services.gradle.org/distributions/gradle-9.7.1-bin.zip'


def upgrade_project(project, lock):
    catalog = project / 'gradle/libs.versions.toml'
    wrapper = project / 'gradle/wrapper/gradle-wrapper.properties'
    if catalog.is_symlink() or wrapper.is_symlink():
        raise ValueError('项目配置包含符号链接，无法安全更新。')
    versions = catalog.read_text()
    properties = wrapper.read_text()
    distributions = {item['url']: item for item in lock['distributions']}
    source, target = distributions[SOURCE_URL], distributions[TARGET_URL]
    old_plugin = 'androidGradlePlugin = "9.0.1"'
    old_url = 'distributionUrl=' + SOURCE_URL.replace('https://', 'https\\://')
    old_checksum = 'distributionSha256Sum=' + source['sha256']
    if any(text.count(item) != 1 for text, item in (
            (versions, old_plugin), (properties, old_url), (properties, old_checksum))):
        raise ValueError('生成的 Android 模板与已核验版本不同，保留项目原样。')
    new_versions = versions.replace(old_plugin, 'androidGradlePlugin = "9.4.0"')
    new_properties = properties.replace(old_url, 'distributionUrl=' + TARGET_URL.replace('https://', 'https\\://'))
    new_properties = new_properties.replace(old_checksum, 'distributionSha256Sum=' + target['sha256'])
    with tempfile.TemporaryDirectory(prefix='.android-new-', dir=project) as directory:
        staged_catalog = Path(directory) / 'versions.toml'
        staged_wrapper = Path(directory) / 'wrapper.properties'
        staged_catalog.write_text(new_versions)
        staged_wrapper.write_text(new_properties)
        staged_catalog.chmod(catalog.stat().st_mode & 0o777)
        staged_wrapper.chmod(wrapper.stat().st_mode & 0o777)
        os.replace(staged_catalog, catalog)
        try:
            os.replace(staged_wrapper, wrapper)
        except OSError:
            staged_catalog.write_text(versions)
            staged_catalog.chmod(catalog.stat().st_mode & 0o777)
            os.replace(staged_catalog, catalog)
            raise


def main():
    parser = argparse.ArgumentParser(description='创建使用 API 37 兼容构建工具的新 Android 项目。')
    parser.add_argument('directory', type=Path, help='尚不存在的新项目目录')
    for option in ('name', 'application-id', 'namespace', 'min-sdk'):
        parser.add_argument('--' + option)
    args = parser.parse_args()
    project = args.directory.expanduser().absolute()
    if project.exists() or project.is_symlink():
        raise ValueError('项目目录已存在，未进行任何修改。')
    sdk = Path(os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT') or
               Path.home() / 'Library/Android/sdk').expanduser()
    if not (sdk / 'platforms/android-37.0/android.jar').is_file():
        raise ValueError('缺少 Android SDK 平台 37.0，请先安装所需平台。')
    lock = json.loads((ROOT / 'distributions.json').read_text())
    template = sdk / 'build/templates/android-project-templates.zip'
    expected = lock['tools']['android_templates_sha256']
    if hashlib.sha256(template.read_bytes()).hexdigest() != expected:
        raise ValueError('Android 模板与工作站记录不一致，请先核验模板。')
    android = shutil.which('android')
    if not android:
        raise ValueError('未找到 Android CLI。')
    version = subprocess.check_output([android, '--version'], text=True).strip()
    if version != lock['tools']['android_cli']:
        raise ValueError('Android CLI 版本与工作站记录不一致，请先核验工具。')
    command = [android, f'--sdk={sdk}', 'create', 'empty-activity', '--output', str(project)]
    for option in ('name', 'application_id', 'namespace', 'min_sdk'):
        value = getattr(args, option)
        if value is not None:
            command.extend(['--' + option.replace('_', '-'), value])
    result = subprocess.run(command, capture_output=True, text=True)
    for output, stream in ((result.stdout, sys.stdout), (result.stderr, sys.stderr)):
        if output:
            stream.write(output.replace(str(Path.home()), '~'))
    if result.returncode:
        return result.returncode
    if hashlib.sha256(template.read_bytes()).hexdigest() != expected:
        raise ValueError('Android CLI 更新了模板，生成的项目保留原样，请先核验模板。')
    upgrade_project(project, lock)
    if 'Package platforms/android-37 not found.' in result.stdout + result.stderr:
        print('本机已安装 Android SDK 37.0，可用于构建该项目。')
    print('已创建项目并设置 AGP 9.4.0 与 Gradle 9.7.1：' + str(project).replace(str(Path.home()), '~'))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print('android_new: ' + str(error).replace(str(Path.home()), '~'), file=sys.stderr)
        sys.exit(2)
