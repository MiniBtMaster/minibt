"""P0-1/P0-2：内置指标走 compute worker + 父进程帧增量发送缓存。"""
from __future__ import annotations

import numpy as np
import pytest

from minibt.desk import worker as _worker


def _frame(rows: int = 40, close_base: float = 100.0):
    pd = pytest.importorskip('pandas')
    close = close_base + np.arange(rows, dtype=float)
    return pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                     for i in range(rows)],
        'open': close - 1, 'high': close + 2, 'low': close - 2,
        'close': close, 'volume': np.ones(rows),
        'symbol': 'SHFE.demo01', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


def test_worker_resolve_frame_delta_unchanged_and_miss():
    frame = _frame(40)
    key = 'test-frame-cache-key'
    _worker._FRAME_CACHE.pop(key, None)
    full = _worker.encode_frame(frame)
    assert _worker.resolve_frame({
        'frame': full, 'frame_key': key, 'frame_sig': 'sig-1',
    }).equals(frame)
    # 尾部增量：最后一根改价 + 追加一根新 K 线
    pd = pytest.importorskip('pandas')
    updated = frame.copy()
    updated.loc[updated.index[-1], 'close'] = 999.0
    new_row = updated.iloc[[-1]].copy()
    new_row['datetime'] = new_row['datetime'] + 60 * 10 ** 9
    updated = pd.concat([updated, new_row], ignore_index=True)
    tail = updated.iloc[39:].reset_index(drop=True)
    merged = _worker.resolve_frame({
        'frame_key': key, 'frame_base': 'sig-1', 'frame_base_rows': 39,
        'frame_tail': _worker.encode_frame(tail), 'frame_sig': 'sig-2',
    })
    assert merged is not _worker._FRAME_CACHE_MISS
    assert len(merged) == len(updated) == 41
    assert float(merged['close'].iloc[-2]) == 999.0
    assert int(merged['datetime'].iloc[-1]) == int(
        updated['datetime'].iloc[-1])
    # 帧未变化：直接用缓存里的 DataFrame
    same = _worker.resolve_frame({
        'frame_key': key, 'frame_base': 'sig-2',
        'frame_unchanged': True, 'frame_sig': 'sig-3',
    })
    assert same is not _worker._FRAME_CACHE_MISS
    assert len(same) == 41
    # base 不匹配 / 缓存清空 → miss
    assert _worker.resolve_frame({
        'frame_key': key, 'frame_base': 'wrong', 'frame_unchanged': True,
        'frame_sig': 'sig-4',
    }) is _worker._FRAME_CACHE_MISS
    _worker._FRAME_CACHE.pop(key, None)
    assert _worker.resolve_frame({
        'frame_key': key, 'frame_base': 'sig-3', 'frame_base_rows': 40,
        'frame_tail': _worker.encode_frame(tail), 'frame_sig': 'sig-5',
    }) is _worker._FRAME_CACHE_MISS


def test_parent_sends_frame_delta_and_retries_full_on_cache_miss():
    from minibt.desk.app import Desk

    frame = _frame(40)
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    key = 'test-parent-frame-key'
    calls = []

    class _FakeWorker:
        pid = 424242

        def call_readonly(self, op, args, timeout=60.0, on_event=None):
            calls.append(dict(args))
            frame_out = _worker.resolve_frame(args)
            if frame_out is _worker._FRAME_CACHE_MISS:
                return {'ok': False, 'cache_miss': True}
            if len(calls) == 1:
                return {'ok': True, 'value': 'first',
                        'rows': len(frame_out)}
            return {'ok': True, 'rows': len(frame_out)}

    client = _FakeWorker()
    _worker._FRAME_CACHE.pop(key, None)
    first = desk._worker_frame_call(
        client, 'indicator_compute', frame, {'symbol': 'X'},
        frame_key=key)
    assert first['value'] == 'first'
    assert 'frame' in calls[0]
    assert 'frame_tail' not in calls[0]

    # 同一帧再次发送 → 帧未变化快速路径（不传整帧）
    second = desk._worker_frame_call(
        client, 'indicator_compute', frame, {'symbol': 'X'},
        frame_key=key)
    assert second['rows'] == 40
    assert 'frame' not in calls[1]
    assert calls[1].get('frame_unchanged') is True
    assert calls[1].get('frame_key') == key

    # 最后一根变化 → 只发尾部增量
    changed = frame.copy()
    changed.loc[changed.index[-1], 'close'] = 888.0
    third = desk._worker_frame_call(
        client, 'indicator_compute', changed, {'symbol': 'X'},
        frame_key=key)
    assert third['rows'] == 40
    assert 'frame' not in calls[2]
    assert calls[2].get('frame_base_rows') == 39
    assert 'frame_tail' in calls[2]

    # worker 重启丢了缓存 → 返回 cache_miss → 自动整帧重试一次
    _worker._FRAME_CACHE.pop(key, None)
    fourth = desk._worker_frame_call(
        client, 'indicator_compute', changed, {'symbol': 'X'},
        frame_key=key)
    assert fourth['rows'] == 40
    assert calls[-1].get('frame_key') == key
    assert 'frame' in calls[-1]


def test_frame_delta_can_be_disabled_by_env(monkeypatch):
    from minibt.desk.app import Desk

    monkeypatch.setenv('MINIBT_DESK_FRAME_DELTA', '0')
    frame = _frame(20)
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    key = 'test-parent-frame-key-disabled'
    calls = []

    class _FakeWorker:
        def call_readonly(self, op, args, timeout=60.0, on_event=None):
            calls.append(dict(args))
            return {'ok': True}

    client = _FakeWorker()
    desk._worker_frame_call(client, 'indicator_compute', frame, {},
                            frame_key=key)
    desk._worker_frame_call(client, 'indicator_compute', frame, {},
                            frame_key=key)
    assert all('frame' in args for args in calls)
    assert all('frame_tail' not in args for args in calls)


def test_compute_builtin_uses_worker_and_falls_back(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import indicators as _ind

    frame = _frame(30)
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    seen = []

    class _Worker:
        def call_readonly(self, op, args, timeout=60.0, on_event=None):
            seen.append((op, dict(args)))
            return {
                'ok': True,
                'payload': {'type': 'indicator', 'symbol': 'X',
                            'items': [{'key': 'MA20'}]},
                'errors': {'MACD': 'boom'},
            }

    monkeypatch.setattr(desk, '_compute_worker_client', lambda: _Worker())
    errors = {}
    payload = desk._compute_builtin(
        'X', frame, [{'key': 'MA', 'params': {'length': 20}}],
        limit=30, errors=errors, frame_key='test-builtin')
    assert payload['items'] == [{'key': 'MA20'}]
    assert errors['MACD'] == 'boom'
    assert seen and seen[0][0] == 'indicator_compute'
    assert seen[0][1]['selected'][0]['key'] == 'MA'

    # worker 抛错 → 回退进程内原实现
    class _Broken:
        def call_readonly(self, *args, **kwargs):
            raise RuntimeError('worker down')

    monkeypatch.setattr(desk, '_compute_worker_client', lambda: _Broken())
    fallback = desk._compute_builtin(
        'X', frame, [{'key': 'MA', 'params': {'length': 20}}],
        limit=30, frame_key='test-builtin-fallback')
    assert any(item.get('key') == 'MA20'
               for item in (fallback.get('items') or []))

    # indicators.compute 被 monkeypatch → 不进 worker，直接进程内
    called = []

    def fake_compute(symbol, frame, selected, limit=600, errors=None):
        called.append(symbol)
        return {'type': 'indicator', 'symbol': symbol,
                'items': [{'key': 'FAKE'}]}

    monkeypatch.setattr(_ind, 'compute', fake_compute)
    monkeypatch.setattr(desk, '_compute_worker_client',
                        lambda: pytest.fail('monkeypatch 后不应走 worker'))
    out = desk._compute_builtin(
        'X', frame, [{'key': 'MA'}], limit=30)
    assert out['items'] == [{'key': 'FAKE'}]
    assert called == ['X']
