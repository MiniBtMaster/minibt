"""A4：共享行情窗口 / feed 生命周期（按 symbol + cycle + window 复用）✓"""
from __future__ import annotations

import time

import pandas as pd
import pytest

from minibt.desk.feed_windows import FeedWindowRegistry, make_window_key


def _frame(rows: int = 3):
    return pd.DataFrame({
        'datetime': list(range(rows)),
        'close': [10.0 + index for index in range(rows)],
    })


def test_key_and_acquire_shared_between_owners():
    registry = FeedWindowRegistry(release_delay=5.0)
    calls = []

    def loader():
        calls.append(1)
        return _frame()

    first, info1 = registry.acquire(
        'chart:A#0', 'A', 60, 'latest:1000', loader)
    second, info2 = registry.acquire(
        'chart:A#0', 'A', 60, 'latest:1000', loader)
    third, info3 = registry.acquire(
        'local:1#0', 'A', 60, 'latest:1000', loader)

    assert len(calls) == 1
    assert first is second is third
    assert info1['cache_hit'] is False and info2['cache_hit'] is True
    assert info2['shared'] is True
    assert info3['refs'] == 2
    stats = registry.stats()
    assert len(stats) == 1
    assert stats[0]['key'] == ['A', 60, 'latest:1000']
    assert stats[0]['owners'] == ['chart:A#0', 'local:1#0']
    assert stats[0]['hits'] == 2
    assert stats[0]['misses'] == 1


def test_different_window_and_cycle_do_not_collide():
    registry = FeedWindowRegistry(release_delay=0.0)
    loader = _frame
    a, _ = registry.acquire('p1', 'A', 60, 'latest:1000', loader)
    b, _ = registry.acquire('p1', 'A', 300, 'latest:1000', loader)
    c, _ = registry.acquire('p1', 'A', 60, 'hist:2000', loader)
    assert a is not b and a is not c and b is not c
    assert make_window_key('A', 60, 'latest:1000') != make_window_key(
        'A', 60, 'hist:2000')
    assert len(registry.stats()) == 3


def test_release_and_delayed_drop():
    registry = FeedWindowRegistry(release_delay=0.05)
    value, _ = registry.acquire('p1', 'A', 60, 'latest:1000', _frame)
    assert registry.get('A', 60, 'latest:1000') is value
    # 还有一个 owner → 释放不删除
    registry.acquire('p2', 'A', 60, 'latest:1000', _frame)
    registry.release('p1', 'A', 60, 'latest:1000')
    assert registry.get('A', 60, 'latest:1000') is value
    # 最后一个 owner 释放 → 延迟后回收
    registry.release('p2', 'A', 60, 'latest:1000')
    assert registry.get('A', 60, 'latest:1000') is value
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline \
            and registry.get('A', 60, 'latest:1000') is not None:
        time.sleep(0.01)
    assert registry.get('A', 60, 'latest:1000') is None
    assert registry.stats() == []


def test_release_delay_zero_immediate_and_zero_clock_sweep():
    registry = FeedWindowRegistry(release_delay=0.0)
    registry.acquire('p1', 'A', 60, 'latest:1000', _frame)
    registry.release('p1', 'A', 60, 'latest:1000')
    assert registry.get('A', 60, 'latest:1000') is None

    now = [100.0]
    registry = FeedWindowRegistry(release_delay=5.0, clock=lambda: now[0])
    registry.acquire('p1', 'A', 60, 'latest:1000', _frame)
    registry.release('p1', 'A', 60, 'latest:1000')
    assert len(registry.stats()) == 1          # 5s 后才释放
    now[0] = 104.0
    assert registry.sweep() == 0
    now[0] = 106.0
    assert registry.sweep() == 1
    assert registry.get('A', 60, 'latest:1000') is None


def test_release_owner_prefix_only_removes_matching_owners():
    registry = FeedWindowRegistry(release_delay=0.0)
    registry.acquire('chart:A#0', 'A', 60, 'latest:1000', _frame)
    registry.acquire('chart:A#1', 'A', 60, 'latest:1000', _frame)
    registry.acquire('chart:AB#0', 'A', 60, 'latest:1000', _frame)
    registry.acquire('chart:A#0', 'A', 60, 'hist:2000', _frame)
    removed = registry.release_owner_prefix('chart:A')
    assert removed == 3
    stats = {tuple(row['key']): row for row in registry.stats()}
    assert stats[('A', 60, 'latest:1000')]['owners'] == ['chart:AB#0']
    assert ('A', 60, 'hist:2000') not in stats
    # 新 owner 再次注册仍可命中已有缓存（ABA 场景）
    registry.acquire('chart:A#0', 'A', 60, 'latest:1000', _frame)
    assert registry.release_owner('chart:A#0') == 1
    assert registry.release_owner_prefix('chart:') == 1
    assert registry.stats() == []


def test_replace_name_replaces_older_history_window_for_same_owner():
    registry = FeedWindowRegistry(release_delay=0.0)
    old, _ = registry.acquire('chart:A#0', 'A', 60, 'hist:1500', _frame)
    new, _ = registry.acquire(
        'chart:A#0', 'A', 60, 'hist:2000', _frame,
        replace_name='hist:')
    keys = {tuple(row['key']) for row in registry.stats()}
    assert keys == {('A', 60, 'hist:2000')}
    assert registry.get('A', 60, 'hist:1500') is None
    assert registry.get('A', 60, 'hist:2000') is new and new is not old


def test_clear_and_stats_fields():
    registry = FeedWindowRegistry(release_delay=5.0)
    registry.acquire('p1', 'A', 60, 'latest:1000', _frame)
    row = registry.stats()[0]
    assert row['symbol'] == 'A'
    assert row['cycle'] == 60
    assert row['window'] == 'latest:1000'
    assert row['rows'] == 3
    assert row['refs'] == 1
    assert row['release_in'] is None
    registry.clear()
    assert registry.stats() == []
    assert registry.get('A', 60, 'latest:1000') is None


def test_loader_failure_does_not_leave_broken_entry():
    registry = FeedWindowRegistry(release_delay=0.0)

    def boom():
        raise RuntimeError('feed down')

    with pytest.raises(RuntimeError):
        registry.acquire('p1', 'A', 60, 'latest:1000', boom)
    assert registry.stats() == []
    value, info = registry.acquire('p1', 'A', 60, 'latest:1000', _frame)
    assert info['cache_hit'] is False
    assert len(value) == 3
