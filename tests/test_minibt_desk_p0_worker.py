"""P0-1：重计算搬出 GUI 进程（worker 子进程 + 50ms 合帧）。"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_worker_runs_in_child_process_and_computes_indicator():
    pytest.importorskip('pandas')
    pytest.importorskip('numpy')
    import numpy as np
    import pandas as pd

    from minibt.desk.worker import encode_frame, shared_worker

    rows = 80
    close = 100 + np.arange(rows, dtype=float)
    frame = pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                     for i in range(rows)],
        'open': close - 1, 'high': close + 2, 'low': close - 2,
        'close': close, 'volume': np.ones(rows),
        'symbol': 'SHFE.demo01', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })
    worker = shared_worker('compute')
    assert worker.pid and worker.pid != os.getpid()
    result = worker.call('catalog_compute', {
        'frame': encode_frame(frame),
        'keys': ['pta_sma'],
        'params': {'pta_sma': {'length': 10}},
        'limit': rows,
    }, timeout=60)
    items = result.get('items') or []
    assert items, result
    assert any(str(item.get('key') or '').startswith('pta_sma')
               for item in items)
    data = next(item for item in items
                if str(item.get('key') or '').startswith('pta_sma'))['data']
    assert len(data) > 10


def test_patch_batcher_holds_high_frequency_events_until_interval():
    from minibt.desk.worker import PatchBatcher

    emitted = []
    batcher = PatchBatcher(emitted.append, interval=0.05)
    batcher.push({'type': 'strategy_progress', 'id': 's', 'current': 1})
    batcher.push({'type': 'strategy_progress', 'id': 's', 'current': 2})
    batcher.push({'type': 'strategy_log', 'id': 's', 'line': 'hi'})
    assert emitted == [], '高频日志 / 进度应等 50ms 窗口后再发'
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and len(emitted) < 2:
        time.sleep(0.01)
    assert len(emitted) == 2
    # 同一会话只保留最新进度（旧进度没有意义）
    assert emitted[0]['type'] == 'strategy_progress'
    assert emitted[0]['current'] == 2
    # 里程碑事件立即 flush（不迟到）
    emitted.clear()
    batcher.push({'type': 'strategy_log', 'id': 's', 'line': 'pending'})
    batcher.push({'type': 'strategy_result', 'id': 's'})
    assert [item['type'] for item in emitted] == ['strategy_log',
                                                 'strategy_result']
    batcher.close()


def test_strategy_lab_offloads_backtest_to_worker():
    from minibt.desk.strategy_lab import StrategyLab

    class _Desk:
        def __init__(self):
            self.patches = []

        def push(self, patch):
            self.patches.append(patch)

    desk = _Desk()
    lab = StrategyLab(desk, 'p0-worker')
    lab.start({'file': str(ROOT / 'tutorials/strategies/cmo.py'),
               'mode': 'backtest'})
    deadline = time.time() + 90
    while time.time() < deadline and lab.status in ('idle', 'running'):
        time.sleep(0.05)
    assert lab.status == 'ready', lab.error
    assert lab._worker is not None
    assert lab._worker.pid != os.getpid()
    deadline = time.time() + 3.0
    while time.time() < deadline and not any(
            p.get('type') == 'strategy_result' for p in desk.patches):
        time.sleep(0.02)
    assert any(p.get('type') == 'strategy_result' for p in desk.patches)


def test_desk_can_offload_full_indicator_catalog():
    from minibt.desk.app import Desk

    assert Desk._can_offload('minibt.desk.indicator_catalog') is True
    assert Desk._can_offload('minibt.desk.indicators') is True
