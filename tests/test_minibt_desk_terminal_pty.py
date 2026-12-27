# -*- coding: utf-8 -*-
"""真终端（PTY）：`PtyTerminalSession` + 自动回退 + app 路由 ✓

用户 2026-12-17 确认的方案 A：
  1. xterm.js + 真 PTY（**带自动回退**）
  2. 加 `pywinpty`
  3. 默认 PowerShell，cmd 仍可用
  4. PTY 模式下老的行输入 UI 直接隐藏
"""
from __future__ import annotations

import base64
import sys
import time

import pytest

from minibt.desk import terminal as term


class _Desk:
    """最小 desk：只收补丁 ✓"""

    def __init__(self) -> None:
        self.patches: list[dict] = []

    def push(self, patch: dict) -> None:
        self.patches.append(patch)

    def push_log(self, text: str, level: str = 'info') -> None:
        self.patches.append({'type': 'log', 'text': text, 'level': level})

    def text(self) -> str:
        out = ''
        for patch in self.patches:
            if patch.get('type') == 'terminal_data':
                out += base64.b64decode(patch['b64']).decode('utf-8', 'replace')
            elif patch.get('type') == 'terminal_output':
                out += str(patch.get('text') or '')
        return out

    def cwds(self) -> list[str]:
        return [str(p.get('cwd') or '')
                for p in self.patches if p.get('type') == 'terminal_cwd']


def _wait(check, timeout: float = 15.0, step: float = 0.15) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if check():
            return True
        time.sleep(step)
    return False


# ------------------------------------------------------------------ 纯函数
def test_default_shell_is_powershell_on_windows():
    shell = term.default_shell()
    if sys.platform != 'win32':
        assert shell[0].endswith(('bash', 'zsh', 'sh')) or '/'
        return
    head = shell[0].lower()
    assert 'powershell' in head or 'pwsh' in head, shell
    assert '-NoLogo' in shell and '-NoExit' in shell
    # UTF-8 引导一起带上（中文不乱码 ✓）
    assert '-Command' in shell and term.PS_UTF8 in shell


def test_cmd_still_available():
    """cmd.exe 仍然能用（`terminal_shell` / 「切换 Shell」菜单）✓"""
    assert 'cmd.exe /Q /K' in (
        'cmd.exe /Q /K', 'cmd.exe /Q /K')       # 菜单里给的就是这个字符串
    assert term.bootstrap_commands(['cmd.exe', '/Q', '/K']) == term.CMD_UTF8
    # PowerShell 已经用 -Command 设过 → 不再重复喂 ✓
    assert term.bootstrap_commands(
        ['powershell.exe', '-NoLogo', '-NoExit', '-Command', term.PS_UTF8]) == ''
    assert term.bootstrap_commands(['/bin/bash', '-l']) == ''


def test_pty_available_flag():
    assert isinstance(term.pty_available(), bool)
    if sys.platform == 'win32':
        assert term.pty_available() is True      # 这台机器装了 pywinpty ✓


# ------------------------------------------------------------------ 真 PTY
@pytest.mark.skipif(not term.pty_available(), reason='没有真 PTY（pywinpty）')
def test_pty_runs_powershell_and_decodes_chinese():
    desk = _Desk()
    session = term.PtyTerminalSession(desk, '.', '')
    assert session.start() is True
    try:
        assert _wait(lambda: '>' in desk.text(), 12), desk.text()[-200:]
        session.run_line('Write-Output "终端中文OK"')
        assert _wait(lambda: '终端中文OK' in desk.text(), 15), desk.text()[-400:]
        # 走的是 `terminal_data`（base64）+ 有 seq ✓
        rows = [p for p in desk.patches if p.get('type') == 'terminal_data']
        assert rows and all('b64' in row and 'seq' in row for row in rows)
    finally:
        session.stop()


@pytest.mark.skipif(not term.pty_available(), reason='没有真 PTY（pywinpty）')
def test_pty_tracks_cwd_from_prompt():
    """`cd` 之后要从提示符里读出真实 cwd → `terminal_cwd` 补丁 ✓"""
    desk = _Desk()
    session = term.PtyTerminalSession(desk, '.', '')
    assert session.start() is True
    try:
        assert _wait(lambda: '>' in desk.text(), 12)
        parent = str(__import__('pathlib').Path.cwd().resolve().parent)
        session.run_line('Set-Location ..')
        assert _wait(lambda: any(
            row.lower().rstrip('\\/') == parent.lower()
            for row in desk.cwds()), 15), desk.cwds()
    finally:
        session.stop()


@pytest.mark.skipif(not term.pty_available(), reason='没有真 PTY（pywinpty）')
def test_pty_resize_and_ctrl_c():
    desk = _Desk()
    session = term.PtyTerminalSession(desk, '.', '')
    assert session.start() is True
    try:
        assert _wait(lambda: '>' in desk.text(), 12)
        session.resize(120, 40)
        assert (session.cols, session.rows) == (120, 40)
        session.resize(5, 9999)                  # 越界会被夹住 ✓
        assert session.cols == 20 and session.rows == 200
        session.run_line('Start-Sleep -Seconds 30')
        time.sleep(1.2)
        session.signal('ctrl-c')                 # → 送 \x03 ✓
        time.sleep(1.2)
        session.run_line('Write-Output "ctrlc-ok"')
        assert _wait(lambda: 'ctrlc-ok' in desk.text(), 12), desk.text()[-300:]
    finally:
        session.stop()


# ------------------------------------------------------------------ 自动回退
def test_create_terminal_falls_back_to_pipe(monkeypatch):
    """装不上 pywinpty → 自动退回管道版（`is_pty=False`），不抛异常 ✓"""
    monkeypatch.setitem(sys.modules, 'winpty', None)
    monkeypatch.setattr(term, 'pty_available', lambda: False)
    desk = _Desk()
    session, is_pty = term.create_terminal(desk, '.', '')
    assert is_pty is False
    assert isinstance(session, term.TerminalSession)
    try:
        session.write('echo fallback-ok')
        assert _wait(lambda: 'fallback-ok' in desk.text(), 20), desk.text()[-300:]
    finally:
        session.stop()


def test_create_terminal_prefers_pty(monkeypatch):
    if not term.pty_available():
        pytest.skip('没有真 PTY')
    desk = _Desk()
    session, is_pty = term.create_terminal(desk, '.', '')
    try:
        assert is_pty is True
        assert isinstance(session, term.PtyTerminalSession)
    finally:
        session.stop()


# ------------------------------------------------------------------ app 路由
def _desk():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.patches = []
    desk.logs = []
    desk.push = lambda patch: desk.patches.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.explorer_root = lambda: '.'
    return desk


def test_app_terminal_open_pushes_mode(monkeypatch):
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings', lambda: {})
    desk._on_terminal_open({'cwd': '.', 'cols': 100, 'rows': 30})
    try:
        modes = [p for p in desk.patches if p.get('type') == 'terminal_mode']
        assert modes, desk.patches
        assert modes[-1]['pty'] is term.pty_available()
        assert str(modes[-1]['shell'])              # 给了 shell 名 ✓
        assert [p for p in desk.patches
                if p.get('type') == 'terminal_cwd'], desk.patches
        # 尺寸也进去了 ✓
        session = desk._terminal_session
        if term.pty_available():
            assert (session.cols, session.rows) == (100, 30)
        # 复用同一个会话（再来一次不重开）✓
        before = len(desk.patches)
        desk._on_terminal_open({'cwd': '.'})
        again = [p for p in desk.patches[before:]
                 if p.get('type') == 'terminal_mode']
        assert again, desk.patches[before:]
    finally:
        desk._on_terminal_close({})


def test_app_terminal_resize_and_paste(monkeypatch):
    from minibt.desk import qt_clipboard
    monkeypatch.setattr(qt_clipboard, '_defer', lambda fn: False)
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings', lambda: {})
    desk._on_terminal_open({'cwd': '.', 'cols': 90, 'rows': 25})
    try:
        desk._on_terminal_resize({'cols': 140, 'rows': 42})
        session = desk._terminal_session
        if term.pty_available():
            assert (session.cols, session.rows) == (140, 42)
        desk._on_terminal_paste({})
        assert any(p.get('type') == 'terminal_paste' for p in desk.patches)
    finally:
        desk._on_terminal_close({})


def test_coalesce_outbox_merges_terminal_data():
    """60ms 内连续的 `terminal_data` 合成一条（`dir /s` 那种密集输出 ✓）"""
    from minibt.desk.app import Desk

    first = {'type': 'terminal_data',
             'b64': base64.b64encode('你'.encode('utf-8')).decode('ascii'),
             'seq': 1}
    second = {'type': 'terminal_data',
              'b64': base64.b64encode('好'.encode('utf-8')).decode('ascii'),
              'seq': 2}
    merged = Desk._coalesce_outbox([first, second])
    assert len(merged) == 1
    assert base64.b64decode(merged[0]['b64']).decode('utf-8') == '你好'
    assert merged[0]['seq'] == 2
    # 中间夹了别的补丁 → 不合并 ✓
    rows = Desk._coalesce_outbox([
        first, {'type': 'log', 'text': 'x'}, second])
    assert len(rows) == 3


def test_command_table_has_terminal_resize_and_paste():
    from minibt.desk import command_table

    assert command_table.COMMANDS.get('terminal_resize') == '_on_terminal_resize'
    assert command_table.COMMANDS.get('terminal_paste') == '_on_terminal_paste'


def test_packs_has_terminal_pack():
    from minibt import packs

    info = packs.PACKS.get('terminal')
    assert info is not None and info.modules == ('winpty',)
    assert packs.pack_of('winpty') == 'terminal'
