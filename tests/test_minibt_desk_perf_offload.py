# -*- coding: utf-8 -*-
"""切页卡顿专项（用户 2026-12-26）：重命令**不许再占住主线程** ✓

实测（运行日志）：
* `explorer_list` 1.3 ~ 4.6s（371 个文件逐个 os.stat）
* `home_calendar` 2.3s（首次 import akshare）
* `pi_status` 1.1s（`pi --version` 起子进程）

它们都在 **Qt 主线程**里同步跑 → 事件循环被占住 → 前端 `requestAnimationFrame`
停摆 → 日志里「界面卡顿 3~8s」。现在统一丢后台线程 + 短缓存 ✓
"""
from __future__ import annotations

import json
import time

from minibt.desk import explorer as fs
from minibt.desk import info as info_pkg
from minibt.desk import pi as pi_mod


def _desk(cwd: str = '.'):
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.explorer_root = lambda: cwd
    return desk


def _rows(desk):
    try:
        desk.flush_outbox()
    except Exception:                                            # noqa: BLE001
        pass
    out = []
    for script in desk.sent:
        if script.startswith('window.__desk'):
            try:
                out.append(json.loads(
                    script[len('window.__desk.applyPatch('):-2]))
            except Exception:                                    # noqa: BLE001
                ...
    return out


def _wait(desk, predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate(_rows(desk))
        if value:
            return value
        time.sleep(0.05)
    return None


# ---------------------------------------------------------------- explorer_list
def test_explorer_list_does_not_block_and_is_cached(monkeypatch, tmp_path):
    """列目录：立刻返回（后台算）→ 算完推补丁；2s 内再问走缓存 ✓"""
    monkeypatch.delenv('PYTEST_CURRENT_TEST', raising=False)
    calls = []

    def slow_entries(path='', root=''):
        calls.append(path or root)
        time.sleep(0.4)
        return {'ok': True, 'root': str(tmp_path), 'path': str(tmp_path),
                'items': [], 'parent': ''}

    monkeypatch.setattr(fs, 'entries', slow_entries)
    desk = _desk(str(tmp_path))
    started = time.perf_counter()
    desk._on_explorer_list({})
    spent = time.perf_counter() - started
    assert spent < 0.25, f'列目录又占住主线程了：{spent:.2f}s'
    rows = _wait(desk, lambda items: [r for r in items
                                      if r.get('type') == 'explorer'])
    assert rows, '后台算完要把 explorer 补丁推出来'
    assert len(calls) == 1
    # 2 秒内再列同一个目录 → 走缓存，不再 os.stat 一遍 ✓
    desk._on_explorer_list({})
    assert len(calls) == 1
    assert [r for r in _rows(desk) if r.get('type') == 'explorer']
    # fresh=True（新建 / 删除后）→ 必须重新列 ✓
    monkeypatch.setenv('PYTEST_CURRENT_TEST', '1')
    desk._on_explorer_list({'refresh': True})
    assert len(calls) == 2


def test_explorer_list_sync_under_pytest(monkeypatch, tmp_path):
    """pytest 环境下同步跑（测试要立刻读到补丁；真机走后台线程 ✓）"""
    seen = []

    def fast_entries(path='', root=''):
        seen.append(1)
        return {'ok': True, 'root': str(tmp_path), 'path': str(tmp_path),
                'items': [{'name': 'a.py', 'dir': False, 'py': True}],
                'parent': ''}

    monkeypatch.setattr(fs, 'entries', fast_entries)
    desk = _desk(str(tmp_path))
    desk._on_explorer_list({})
    rows = [r for r in _rows(desk) if r.get('type') == 'explorer']
    assert rows and seen


# ---------------------------------------------------------------- home_calendar
def test_home_calendar_runs_in_background(monkeypatch):
    """首页日历：2.3s 的活不许卡在主线程 ✓"""
    calls = []

    def slow_calendar(limit=500):
        calls.append(1)
        time.sleep(0.35)
        return {'ok': True, 'day': '2026-12-26', 'count': 1,
                'items': [{'time': '09:30', 'text': 'CPI', 'previous': '1.0'}],
                'stale': False, 'installed': True}

    monkeypatch.setattr(info_pkg, 'home_calendar', slow_calendar)
    desk = _desk()
    started = time.perf_counter()
    desk._on_home_calendar({})
    spent = time.perf_counter() - started
    assert spent < 0.25, f'首页日历又占住主线程了：{spent:.2f}s'
    rows = _wait(desk, lambda items: [r for r in items
                                      if r.get('type') == 'home_calendar'])
    assert rows and rows[0]['count'] == 1
    assert len(calls) == 1
    # 2 秒内切回首页 → 走缓存 ✓
    desk._on_home_calendar({})
    assert len(calls) == 1


# ---------------------------------------------------------------- pi_status
def test_pi_status_runs_in_background(monkeypatch):
    """`pi --version` 起子进程 ≈1.1s → 后台跑 ✓"""
    monkeypatch.setattr(pi_mod, 'install_status', lambda force=False: (
        time.sleep(0.35) or {'installed': True, 'command': 'pi',
                             'version': '1.5.0', 'hint': pi_mod.INSTALL_HINT}))
    desk = _desk()
    started = time.perf_counter()
    desk._on_pi_status({})
    spent = time.perf_counter() - started
    assert spent < 0.25, f'pi_status 又占住主线程了：{spent:.2f}s'
    rows = _wait(desk, lambda items: [r for r in items
                                      if r.get('type') == 'pi_status'])
    assert rows and rows[0]['installed'] is True
    assert rows[0]['piVersion'] == '1.5.0'


# ---------------------------------------------------------------- 卡顿日志线索
def test_ui_stall_log_names_the_slow_command():
    """卡顿日志要能直接看出「后端哪个慢命令 + 前端哪种补丁最贵」✓"""
    desk = _desk()
    logs = []
    desk.push_log = lambda text, level='info': logs.append((level, text))
    desk._tick_step = '会话快照'
    desk._slow_commands = [
        (time.monotonic() - 0.5, 'explorer_list', 4.60),
        (time.monotonic() - 4.0, 'editor_add_indicator', 3.25),
    ]
    desk._on_ui_stall({'ms': 8200, 'page': 'tv:cci.py#x',
                       'patches': 'indicator 3200ms×2 / kline 900ms×3'})
    assert logs, '超过 1.5s 必须记一笔'
    line = logs[0][1]
    assert '8.2s' in line and 'tv:cci.py#x' in line
    assert 'explorer_list 4.60s' in line
    assert 'editor_add_indicator 3.25s' in line
    assert 'indicator 3200ms×2' in line
    # 1.5s 以下不报 ✓
    logs.clear()
    desk._on_ui_stall({'ms': 800})
    assert not logs


# ------------------------------------------------- editor_add_indicator 预检
def test_editor_add_indicator_preflight_runs_in_background(monkeypatch,
                                                           tmp_path):
    """预检（import + 合成冒烟，cci.py 实测 3.4s）不许占住主线程 ✓"""
    monkeypatch.delenv('PYTEST_CURRENT_TEST', raising=False)
    from minibt.desk import indicator_preflight as pf

    calls = []

    def slow_preflight(path, **kwargs):
        calls.append(path)
        time.sleep(0.35)
        return {'ok': True}

    monkeypatch.setattr(pf, 'preflight_file', slow_preflight)
    target = tmp_path / 's.py'
    target.write_text('x = 1\n', encoding='utf-8')
    desk = _desk(str(tmp_path))
    started = time.perf_counter()
    desk._on_editor_add_indicator(
        {'path': str(target), 'local': True, 'symbol': 'test'})
    spent = time.perf_counter() - started
    assert spent < 0.25, f'预检又占住主线程了：{spent:.2f}s'
    deadline = time.time() + 3
    queued = []
    while time.time() < deadline:
        queued = list(getattr(desk, '_incoming_commands', []) or [])
        if queued:
            break
        time.sleep(0.05)
    assert queued, '预检通过后要把命令丢回主线程接着做'
    assert queued[0]['cmd'] == 'editor_add_indicator'
    assert queued[0]['payload']['_preflight_done'] is True
    assert calls


def test_editor_add_indicator_preflight_failure_toasts(monkeypatch, tmp_path):
    """预检不通过 → 只弹提示，不往下走（pytest 下同步跑 ✓）"""
    from minibt.desk import indicator_preflight as pf

    monkeypatch.setattr(pf, 'preflight_file', lambda path, **kw: {
        'ok': False, 'error': '语法错误', 'line': 3})
    target = tmp_path / 'bad.py'
    target.write_text('x = 1\n', encoding='utf-8')
    desk = _desk(str(tmp_path))
    rows = []
    desk.push = lambda patch=None: rows.append(patch)
    desk._on_editor_add_indicator(
        {'path': str(target), 'local': True, 'symbol': 'test'})
    kinds = [(r or {}).get('type') for r in rows]
    assert 'toast' in kinds
    assert not list(getattr(desk, '_incoming_commands', []) or [])


# ------------------------------------------------- local_add_indicator 重算
def test_local_add_indicator_compute_runs_in_background(monkeypatch):
    """10k 根 × 多条线的重算（实测 2.3s）不许占住主线程 ✓"""
    monkeypatch.delenv('PYTEST_CURRENT_TEST', raising=False)
    desk = _desk()
    calls = []

    def slow_payload(name, cell=0, errors=None, page=''):
        calls.append((name, cell))
        time.sleep(0.35)
        return {'type': 'local_indicator', 'symbol': name, 'cell': cell,
                'items': [{'key': 'MA'}]}

    monkeypatch.setattr(desk, '_local_indicator_payload', slow_payload)
    desk._in_command = 'local_add_indicator'      # 前端命令进来时才有这个标记
    started = time.perf_counter()
    ok = desk._on_local_add_indicator(
        {'symbol': 'test', 'key': 'MA', 'cell': 0})
    spent = time.perf_counter() - started
    assert ok is True
    assert spent < 0.25, f'指标重算又占住主线程了：{spent:.2f}s'
    rows = _wait(desk, lambda items: [r for r in items
                                      if r.get('type') == 'local_indicator'])
    assert rows and calls


def test_local_add_indicator_stays_sync_for_internal_callers(monkeypatch):
    """内部调用（editor_add_indicator / 工具 / 单测）仍同步返回 bool ✓"""
    desk = _desk()
    calls = []

    def payload(name, cell=0, errors=None, page=''):
        calls.append(name)
        return {'type': 'local_indicator', 'symbol': name, 'cell': cell,
                'items': []}

    monkeypatch.setattr(desk, '_local_indicator_payload', payload)
    desk._in_command = 'editor_add_indicator'
    ok = desk._on_local_add_indicator(
        {'symbol': 'test', 'key': 'MA', 'cell': 0})
    assert ok is True and calls        # 同步：返回时已经算完
