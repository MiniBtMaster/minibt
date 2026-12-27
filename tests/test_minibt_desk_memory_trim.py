# coding: utf-8
"""内存收一收：共享行情窗口封顶 + 换合约放旧窗口 + 在线帧独立副本 ✓

用户 2026-12-26：「内存有没有优化空间（不能牺牲性能 / 功能）」+「本地图表加载
实时数据后拖动图表闪退」。

* `feed_windows` 的条目只有「没人引用」才释放，而 `local-online` 的 owner 从不
  release → 每点一个新合约就多留一份 10000 行的 DataFrame（~1MB）常驻 ✗
  → 加 LRU 上限 + 换合约前 `release_owner(owner)`；
* `FuturesFeed._kline_raw` 128 → 32（各 1 万行，只用来判脏）；
* 在线帧是 tqsdk serial 的**浅拷贝**（共享 numpy 数组）→ 后台泵线程原地改写时
  这边同时在读 → access violation 闪退（fatal.log 崩在
  `tqsdk/api.py::_process_serial_extra_array`）→ 转 bars 前先做**独立副本**（在
  tqsdk 的 `api_lock` 里拷，和行情泵互斥）✓
"""
from __future__ import annotations

import pandas as pd

from minibt.desk import commands_local
from minibt.desk.feed_windows import FeedWindowRegistry


def test_feed_window_registry_has_lru_cap():
    registry = FeedWindowRegistry()
    assert registry.max_entries >= 16          # 有个上限 ✓
    for index in range(registry.max_entries + 20):
        registry.acquire('owner', f'SYM{index}', 60, 'w',
                         lambda: list(range(10)))
    assert len(registry._entries) <= registry.max_entries


def test_feed_window_registry_evicts_oldest_unreferenced():
    registry = FeedWindowRegistry(max_entries=3)
    for name in ('A', 'B', 'C', 'D', 'E'):
        registry.acquire('owner', name, 60, 'w', lambda: list(range(3)))
    kept = sorted(key[0] for key in registry._entries)
    assert kept == ['C', 'D', 'E']            # 最久没用的 A / B 被淘汰 ✓


def test_own_frame_returns_independent_copy():
    """★ 行情源的 frame 是 serial 的浅拷贝 → 我们要**自己的**一份 ✓"""
    source = pd.DataFrame({'close': [1.0, 2.0, 3.0]})
    mine = commands_local._own_frame(source, None)
    assert mine is not source
    assert float(mine['close'].iloc[0]) == 1.0
    source.loc[0, 'close'] = 99.0               # 原表被行情泵改了
    assert float(mine['close'].iloc[0]) == 1.0  # 我们的副本不受影响 ✓


def test_own_frame_handles_none():
    assert commands_local._own_frame(None, None) is None


def test_kline_raw_cap_lowered():
    from pathlib import Path

    text = Path('minibt/desk/feeds.py').read_text(encoding='utf-8')
    assert 'while len(raw_map) > 32:' in text
    assert 'while len(raw_map) > 128:' not in text


def test_local_online_releases_previous_window_before_acquire():
    from pathlib import Path

    text = Path('minibt/desk/commands_local.py').read_text(encoding='utf-8')
    at = text.index('def _fetch_frame(_plan):')
    block = text[at:at + 2200]
    assert 'release_owner(owner)' in block
    assert "owner = f'{page or \"local\"}#{cell}:local-online'" in block


def test_local_online_frame_is_copied_before_bars():
    from pathlib import Path

    text = Path('minibt/desk/commands_local.py').read_text(encoding='utf-8')
    at = text.index('frame = _own_frame(frame, feed)')
    assert 'bars = _protocol.bars_from_frame(frame)' in text[at:at + 200]
    assert 'def _own_frame(' in text
    # ★ 走项目规定的 `api_locked`（主线程禁阻塞审计要求：feeds 之外不许裸 api_lock）
    assert 'from .feeds import api_locked' in text
    assert 'api_locked(api, timeout=' in text
    assert 'api_lock(api)' not in text.replace('api_locked(api', '')
