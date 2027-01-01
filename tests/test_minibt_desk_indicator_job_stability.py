# coding: utf-8
"""行为测试：实时图表 `_compute_custom` 不能重复建任务 / 任务必须收尾 ✓

用户 2026-12-28：实时图表通过键盘精灵加载 pta_ha，右下角出现两个
「完整指标库 · 0/1 · 开始计算」且加载很久。原因：
1. 同签名重复调用每次都新建后台线程 + 任务；
2. 后台线程异常时没有 `finally` 收尾，任务永远停在 running。
"""
from __future__ import annotations

import threading
import time

import pytest


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _frame():
    pd = pytest.importorskip('pandas')
    np = pytest.importorskip('numpy')
    rows = 80
    close = 100 + np.arange(rows, dtype=float)
    return pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 1_000_000_000
                     for i in range(rows)],
        'open': close - 1, 'high': close + 2, 'low': close - 2,
        'close': close, 'volume': np.ones(rows),
        'symbol': 'SHFE.demo01', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


def test_duplicate_custom_call_reuses_running_job_and_finishes(
        tmp_path, monkeypatch):
    from minibt.desk import indicator_catalog as cat

    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    started = threading.Event()
    release = threading.Event()

    def slow_compute(frame, keys, params=None, limit=600, errors=None):
        started.set()
        assert release.wait(timeout=5.0)
        return [{'key': f'{keys[0]}:line', 'kind': 'line',
                 'source': keys[0], 'data': [[1, 1.0], [2, 2.0]]}]

    monkeypatch.setattr(cat, 'compute', slow_compute)
    frame = _frame()
    info = {}
    custom = [{'key': 'pta_demo', 'params': {}}]
    payload = {'type': 'indicator', 'symbol': 'SHFE.demo01', 'items': []}
    desk._compute_custom('SHFE.demo01', info, frame, custom, payload)
    assert started.wait(timeout=3.0)
    # 同签名再来一次（模拟刷新/重复入口）→ 不得新建第二个任务 / 线程 ✓
    desk._compute_custom('SHFE.demo01', info, frame, custom, payload)
    active = [job for job in desk.indicator_jobs().active()
              if job.get('kind') == 'catalog']
    assert len(active) == 1, active
    assert active[0].get('status') == 'running'
    release.set()
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        desk.flush_outbox()
        if not desk.indicator_jobs().active() and not info.get('_custom_busy'):
            break
        time.sleep(0.02)
    assert desk.indicator_jobs().active() == []
    jobs = desk.indicator_jobs().snapshot(limit=5)
    catalog_jobs = [job for job in jobs if job.get('kind') == 'catalog']
    assert len(catalog_jobs) == 1
    assert catalog_jobs[0].get('status') == 'done'
    assert info.get('_custom_busy') in ({}, None)
    pushed = [row for row in desk.sent if 'pta_demo' in str(row)]
    assert pushed


def test_custom_worker_crash_still_finishes_job_and_clears_busy(
        tmp_path, monkeypatch):
    from minibt.desk import indicator_catalog as cat

    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    monkeypatch.setattr(
        cat, 'compute',
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError('boom')))
    frame = _frame()
    info = {}
    custom = [{'key': 'pta_demo', 'params': {}}]
    payload = {'type': 'indicator', 'symbol': 'SHFE.demo01', 'items': []}
    desk._compute_custom('SHFE.demo01', info, frame, custom, payload)
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        desk.flush_outbox()
        if info.get('_custom_busy') in ({}, None):
            break
        time.sleep(0.02)
    assert info.get('_custom_busy') in ({}, None)
    assert desk.indicator_jobs().active() == []
