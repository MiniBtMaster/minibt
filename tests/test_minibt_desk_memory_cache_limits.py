"""内存缓存上限回归测试（不改功能，只收紧缓存占用）。

覆盖：
1. `_ind_result_cache`（完整库指标结果）从 128 份收紧到 12 份；
2. `_frame_encode_cache`（worker 整帧编码缓存）从 64 份收紧到 12 份；
3. 退出回放时清空 `_ind_result_cache`。
"""
from __future__ import annotations

import pathlib
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_ind_result_cache_is_bounded_to_small_count():
    from minibt.desk.app import Desk

    desk = SimpleNamespace()
    for index in range(30):
        Desk._ind_cache_store(desk, f'key-{index}', [{'i': index}])
    cache = desk._ind_result_cache
    assert len(cache) == 12
    assert 'key-29' in cache and 'key-18' in cache
    assert 'key-0' not in cache and 'key-17' not in cache


def test_frame_encode_cache_is_bounded(monkeypatch):
    import minibt.desk.worker as worker_mod
    from minibt.desk.app import Desk

    monkeypatch.setattr(worker_mod, 'encode_frame', lambda frame: {'frame': frame})
    obj = SimpleNamespace()
    for index in range(25):
        Desk._encoded_frame(obj, f'key-{index}', index, f'sig-{index}')
    cache = obj._frame_encode_cache
    assert len(cache) <= 12
    assert 'key-24' in cache and 'key-0' not in cache
    # 同 key + 同签名命中缓存，不重新编码 ✓
    cached = Desk._encoded_frame(obj, 'key-24', 999, 'sig-24')
    assert cached == {'frame': 24}


def test_replay_exit_clears_indicator_result_cache():
    source = (ROOT / 'minibt' / 'desk' / 'commands_replay.py').read_text(
        encoding='utf-8')
    body = source.split('def _on_replay_exit', 1)[1]
    body = body.split('def _on_replay_price', 1)[0]
    assert 'result_cache = getattr(self, \'_ind_result_cache\', None)' in body
    assert 'result_cache.clear()' in body
    # 本地回放分支 return 之前也必须清掉（放在 local 分支之前）✓
    assert body.index('result_cache.clear()') < body.index(
        "if payload.get('local'):\n            # 本地图表", 0) or \
        body.index('result_cache.clear()') < body.index('本地图表：没有"实时数据"')
