# coding: utf-8
"""行为测试：切换本地数据时指标重算放后台，K 线补丁立即下发 ✓

用户 2026-12-28：本地图表切换 CSV 时界面卡死 —— 主线程同步算指标/等 worker
导致 Qt 界面假死。这里验证命令返回前 K 线已推、指标补丁在后台线程到达。
"""
from __future__ import annotations

import json
import threading
import time


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _patches(desk):
    out = []
    for script in desk.sent:
        text = str(script)
        if text.startswith('window.__desk.applyPatch('):
            out.append(json.loads(text[len('window.__desk.applyPatch('):-2]))
    return out


def test_local_switch_returns_before_indicator_compute(tmp_path, monkeypatch):
    monkeypatch.delenv('PYTEST_CURRENT_TEST', raising=False)
    desk = _desk(tmp_path, monkeypatch)
    original = desk._local_indicator_payload
    started = threading.Event()
    release = threading.Event()

    def slow_payload(name, cell=0, errors=None, page=''):
        started.set()
        release.wait(timeout=5.0)
        return original(name, cell, errors=errors, page=page)

    monkeypatch.setattr(desk, '_local_indicator_payload', slow_payload)
    desk._in_command = 'local_switch'
    try:
        desk._on_local_switch({'page': 'local:1', 'from': '',
                               'to': 'test', 'cell': 0})
    finally:
        desk._in_command = ''
    # 命令已经返回：K 线 / 日志已经下发，指标还在后台算 ✓
    patches = _patches(desk)
    assert any(item.get('type') == 'local_kline'
               and item.get('page') == 'local:1' for item in patches)
    assert not any(item.get('type') == 'local_indicator' for item in patches)
    assert started.wait(timeout=3.0), '后台指标线程没有启动'
    release.set()
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        # 后台线程的补丁进发件箱；主线程下一拍 flush_outbox 发出 ✓
        desk.flush_outbox()
        if any(item.get('type') == 'local_indicator'
               and item.get('page') == 'local:1' for item in _patches(desk)):
            break
        time.sleep(0.02)
    items = [item for item in _patches(desk)
             if item.get('type') == 'local_indicator']
    assert items and items[-1].get('page') == 'local:1'
