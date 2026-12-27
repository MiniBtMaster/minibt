"""M6：个人指标 / 策略包（zip + manifest / 安全解压 / 启停 / 卸载）✓"""
from __future__ import annotations

import hashlib
import json
import zipfile

from minibt.desk import packages as pkg
from minibt.desk import personal as personal
from minibt.desk import tools as desk_tools
from minibt.desk.app import Desk


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _make_zip(path, files, manifest=None, *, prefix=''):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(prefix + name,
                        content.encode('utf-8')
                        if isinstance(content, str) else content)
        if manifest is not None:
            zf.writestr(prefix + 'manifest.json',
                        json.dumps(manifest, ensure_ascii=False))


def _manifest(**extra):
    source = 'def my_indicator(frame, length=20):\n    return frame["close"]\n'
    manifest = {
        'type': 'indicator',
        'name': 'demo-pack',
        'version': '1.0.0',
        'entry': 'my_indicator.py',
        'description': '测试包',
        'files': {'my_indicator.py': _sha(source)},
    }
    manifest.update(extra)
    return manifest, source


def test_install_list_enable_disable_export_uninstall(tmp_path, monkeypatch):
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'personal' / 'config.json'))
    root = str(tmp_path / 'pkgs')
    manifest, source = _manifest()
    zip_path = tmp_path / 'demo.zip'
    _make_zip(zip_path, {'my_indicator.py': source}, manifest)

    inspected = pkg.inspect_package(str(zip_path))
    assert inspected['ok'] is True
    assert inspected['package']['name'] == 'demo-pack'
    assert inspected['package']['entry'] == 'my_indicator.py'

    dry = pkg.install_package(str(zip_path), dry_run=True, root=root)
    assert dry['ok'] is True and dry['dry_run'] is True
    assert not (tmp_path / 'pkgs' / 'demo-pack').exists()

    installed = pkg.install_package(str(zip_path), root=root)
    assert installed['ok'] is True
    record = installed['package']
    assert record['name'] == 'demo-pack'
    target = tmp_path / 'pkgs' / 'demo-pack'
    assert (target / 'my_indicator.py').is_file()
    assert (target / 'manifest.json').is_file()
    listed = pkg.list_packages(root=root)
    assert listed['total'] == 1
    assert listed['items'][0]['enabled'] is True
    # 已登记进个人目录 → 菜单能扫到
    dirs = personal.load_config()['directories']
    assert any(item['path'] == str(target) for item in dirs)
    assert any(item['kind'] == 'indicator' and 'demo-pack' in item['category']
               for item in dirs)

    disabled = pkg.disable_package('demo-pack', root=root)
    assert disabled['ok'] is True
    dirs = personal.load_config()['directories']
    assert not any(item['path'] == str(target) for item in dirs)
    enabled = pkg.enable_package('demo-pack', root=root)
    assert enabled['ok'] is True
    dirs = personal.load_config()['directories']
    assert any(item['path'] == str(target) for item in dirs)

    exported = pkg.export_package('demo-pack',
                                  str(tmp_path / 'exported.zip'), root=root)
    assert exported['ok'] is True
    again = pkg.inspect_package(str(tmp_path / 'exported.zip'))
    assert again['ok'] is True
    assert again['package']['name'] == 'demo-pack'
    assert 'my_indicator.py' in again['package']['files_sha']

    # 重复安装默认拒绝；overwrite 允许
    dup = pkg.install_package(str(zip_path), root=root)
    assert dup['ok'] is False and dup.get('exists') is True
    overwrite = pkg.install_package(str(zip_path), overwrite=True, root=root)
    assert overwrite['ok'] is True

    removed = pkg.uninstall_package('demo-pack', root=root)
    assert removed['ok'] is True
    assert not target.exists()
    assert pkg.list_packages(root=root)['total'] == 0


def test_rejects_traversal_symlink_and_unsupported_files(tmp_path):
    root = str(tmp_path / 'pkgs')
    # 目录穿越
    evil = tmp_path / 'evil.zip'
    manifest, source = _manifest()
    _make_zip(evil, {'../evil.py': source, 'my_indicator.py': source},
              manifest)
    result = pkg.install_package(str(evil), root=root)
    assert result['ok'] is False
    assert '不安全' in result['error']

    # 绝对路径
    absolute = tmp_path / 'abs.zip'
    _make_zip(absolute, {'/abs.py': source, 'my_indicator.py': source},
              manifest)
    assert pkg.install_package(str(absolute), root=root)['ok'] is False

    # 符号链接
    symlink = tmp_path / 'sym.zip'
    with zipfile.ZipFile(symlink, 'w') as zf:
        info = zipfile.ZipInfo('link.py')
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, 'x')
        zf.writestr('manifest.json', json.dumps(manifest))
    result = pkg.install_package(str(symlink), root=root)
    assert result['ok'] is False and '符号链接' in result['error']

    # 不支持的文件类型
    binary = tmp_path / 'bin.zip'
    _make_zip(binary, {'tool.exe': b'MZ', 'my_indicator.py': source},
              manifest)
    result = pkg.install_package(str(binary), root=root)
    assert result['ok'] is False and '不支持' in result['error']

    # 缺少 manifest
    missing = tmp_path / 'nomani.zip'
    _make_zip(missing, {'my_indicator.py': source})
    assert pkg.install_package(str(missing), root=root)['ok'] is False

    # 类型 / 名称不合法
    bad_type = tmp_path / 'badtype.zip'
    m2, s2 = _manifest(type='package')
    _make_zip(bad_type, {'my_indicator.py': s2}, m2)
    assert pkg.install_package(str(bad_type), root=root)['ok'] is False
    bad_name = tmp_path / 'badname.zip'
    m3, s3 = _manifest(name='../demo')
    _make_zip(bad_name, {'my_indicator.py': s3}, m3)
    assert pkg.install_package(str(bad_name), root=root)['ok'] is False


def test_manifest_sha_and_entry_validation(tmp_path):
    root = str(tmp_path / 'pkgs')
    manifest, source = _manifest(
        files={'my_indicator.py': 'deadbeef' * 8})
    bad = tmp_path / 'badsha.zip'
    _make_zip(bad, {'my_indicator.py': source}, manifest)
    result = pkg.install_package(str(bad), root=root)
    assert result['ok'] is False and '校验失败' in result['error']

    manifest2, source2 = _manifest(entry='missing.py')
    missing_entry = tmp_path / 'missing.zip'
    _make_zip(missing_entry, {'my_indicator.py': source2}, manifest2)
    result = pkg.install_package(str(missing_entry), root=root)
    assert result['ok'] is False and '入口' in result['error']

    # 允许单层目录（zip 里再套一个文件夹）
    manifest3, source3 = _manifest(name='nested-pack')
    nested = tmp_path / 'nested.zip'
    _make_zip(nested, {'my_indicator.py': source3}, manifest3,
              prefix='nested-pack/')
    installed = pkg.install_package(str(nested), root=root)
    assert installed['ok'] is True
    assert (tmp_path / 'pkgs' / 'nested-pack' / 'my_indicator.py').is_file()


def test_personal_package_command(tmp_path, monkeypatch):
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'personal' / 'config.json'))
    root = str(tmp_path / 'pkgs')
    manifest, source = _manifest()
    zip_path = tmp_path / 'cmd.zip'
    _make_zip(zip_path, {'my_indicator.py': source}, manifest)

    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk._on_personal_package({'action': 'install', 'path': str(zip_path),
                               'root': root})
    assert any(row.get('type') == 'personal_package'
               and row.get('total') == 1 for row in desk.pushed)
    desk._on_personal_package({'action': 'list', 'root': root})
    assert any(row.get('type') == 'personal_package'
               and row['items'][0]['name'] == 'demo-pack'
               for row in desk.pushed)
    desk._on_personal_package({'action': 'disable', 'name': 'demo-pack',
                               'root': root})
    listed = [row for row in desk.pushed
              if row.get('type') == 'personal_package'][-1]
    assert listed['items'][0]['enabled'] is False
    desk._on_personal_package({'action': 'enable', 'name': 'demo-pack',
                               'root': root})
    listed = [row for row in desk.pushed
              if row.get('type') == 'personal_package'][-1]
    assert listed['items'][0]['enabled'] is True
    desk._on_personal_package({'action': 'uninstall', 'name': 'demo-pack',
                               'root': root})
    listed = [row for row in desk.pushed
              if row.get('type') == 'personal_package'][-1]
    assert listed['total'] == 0


def test_personal_package_tool(tmp_path, monkeypatch):
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'personal' / 'config.json'))
    monkeypatch.setattr(desk_tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    manifest, source = _manifest(name='tool-pack')
    zip_path = tmp_path / 'tool.zip'
    _make_zip(zip_path, {'my_indicator.py': source}, manifest)
    assert 'desk_personal_package' in desk_tools.NAMES

    desk = object()
    inspected = json.loads(desk_tools.call('desk_personal_package', {
        'action': 'inspect', 'path': str(zip_path)}, desk, 't1'))
    assert inspected['ok'] is True
    assert inspected['package']['name'] == 'tool-pack'
    installed = json.loads(desk_tools.call('desk_personal_package', {
        'action': 'install', 'path': str(zip_path),
        'confirm': True}, desk, 't1'))
    assert installed['ok'] is True
    listed = json.loads(desk_tools.call('desk_personal_package', {
        'action': 'list'}, desk, 't1'))
    assert listed['ok'] is True and listed['total'] == 1
    disabled = json.loads(desk_tools.call('desk_personal_package', {
        'action': 'disable', 'name': 'tool-pack'}, desk, 't1'))
    assert disabled['ok'] is True
    removed = json.loads(desk_tools.call('desk_personal_package', {
        'action': 'uninstall', 'name': 'tool-pack',
        'confirm': True}, desk, 't1'))
    assert removed['ok'] is True
    listed = json.loads(desk_tools.call('desk_personal_package', {
        'action': 'list'}, desk, 't1'))
    assert listed['total'] == 0
