"""外部编辑器桥接（Open in VS Code）测试 ✓ 2026-12-24"""
from __future__ import annotations

import os

from minibt.desk import external_editor


def test_build_location_uses_1_based_line_and_column(tmp_path):
    target = tmp_path / '策略 a.py'
    target.write_text('print(1)\n', encoding='utf-8')
    location = external_editor.build_location(str(target), 0, -3)
    assert location == f'{os.path.abspath(target)}:1:1'
    assert external_editor.build_location(str(target), 12, 4).endswith(
        ':12:4')


def test_open_in_vscode_spawns_code_with_goto_flag(tmp_path):
    target = tmp_path / 'demo.py'
    target.write_text('x = 1\n', encoding='utf-8')
    calls: list[list[str]] = []

    def fake_which(name: str):
        return '/usr/bin/code' if name == 'code' else None

    def fake_popen(command, **kwargs):
        calls.append(list(command))
        assert kwargs.get('shell') is False
        return object()

    result = external_editor.open_in_vscode(
        str(target), 7, 3, which=fake_which, popen=fake_popen)
    assert result['ok'] is True
    assert result['app'] == 'code'
    assert len(calls) == 1
    assert calls[0][0] == '/usr/bin/code'
    assert calls[0][1] == '-g'
    assert calls[0][2].endswith(':7:3')


def test_open_in_vscode_not_found_when_no_cli(tmp_path):
    target = tmp_path / 'demo.py'
    target.write_text('x = 1\n', encoding='utf-8')
    result = external_editor.open_in_vscode(
        str(target), which=lambda name: None,
        popen=lambda *a, **k: (_ for _ in ()).throw(AssertionError('不应启动')))
    assert result['ok'] is False
    assert result['code'] == 'not_found'


def test_open_in_vscode_missing_file(tmp_path):
    result = external_editor.open_in_vscode(
        str(tmp_path / 'missing.py'), which=lambda name: '/usr/bin/code',
        popen=lambda *a, **k: None)
    assert result['ok'] is False
    assert result['code'] == 'missing_file'


def test_open_in_vscode_spawn_failure_is_reported(tmp_path):
    target = tmp_path / 'demo.py'
    target.write_text('x = 1\n', encoding='utf-8')

    def boom(*args, **kwargs):
        raise OSError('nope')

    result = external_editor.open_in_vscode(
        str(target), which=lambda name: '/usr/bin/code' if name == 'code'
        else None, popen=boom)
    assert result['ok'] is False
    assert result['code'] == 'spawn_failed'
    assert '启动 VS Code 失败' in result['message']
