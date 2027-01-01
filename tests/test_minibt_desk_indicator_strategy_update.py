# coding: utf-8
"""行为测试：MACD + 完整库指标同时刷新（缓存垫底 / 不重复累积 / 后台收尾）✓

用户 2026-12-29：同时开 MACD 和 pta_macd 后整个程序卡死。
根因：
1. `_compute_custom` 后台线程持有同步 payload 引用（随后被前插策略线 /
   已缓存 custom），后台合并再次前插 → items 每拍 5→8→11… 无限膨胀，
   前端 apply 每次几 MB 全量重绘；
2. 后台完成后 `pending` 没清掉 → `_push_indicator` 永远不更新全量基线，
   每秒都整份重推；
3. 同步 payload 在完整库后台重算期间缺 custom 线，导致无法压成增量。
"""
from __future__ import annotations

import json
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


def _frame(rows: int = 80):
    pd = pytest.importorskip('pandas')
    np = pytest.importorskip('numpy')
    close = 100 + np.arange(rows, dtype=float)
    return pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 1_000_000_000
                     for i in range(rows)],
        'open': close - 1, 'high': close + 2, 'low': close - 2,
        'close': close, 'volume': np.ones(rows),
        'symbol': 'SHFE.demo01', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


def _item(key: str, value: float = 1.0):
    return {'key': key, 'label': key, 'kind': 'line', 'overlay': False,
            'pane': key.split(':')[0], 'color': '#fff', 'lineWidth': 2,
            'lineStyle': 0, 'data': [[1_700_000_000, value],
                                     [1_700_000_060, value]]}


def test_indicator_payload_reuses_cached_custom_without_duplicates(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    from minibt.desk import indicators as _ind

    monkeypatch.setattr(
        _ind, 'known_keys', lambda: {'MACD'})
    monkeypatch.setattr(
        desk, '_compute_builtin',
        lambda *a, **k: {'type': 'indicator', 'symbol': 'SHFE.demo01',
                         'items': [_item('MACD_DIF')]})
    spawned = []
    monkeypatch.setattr(
        desk, '_compute_custom',
        lambda symbol, info, frame, custom, payload, errors=None, **kw:
            spawned.append({'custom': list(custom),
                            'items': [it['key'] for it in payload['items']],
                            'pending': payload.get('pending'),
                            'pending_keys': payload.get('pending_keys')}))
    frame = _frame()
    info = {
        'indicators': [{'key': 'MACD', 'params': {}},
                       {'key': 'pta_macd', 'params': {}}],
        'strategy': {'name': 'S', 'path': 'C:/s.py'},
        'strategy_items': [_item('editor:ma:line:0')],
        '_ind_full_items': [
            _item('editor:ma:line:0'), _item('MACD_DIF'),
            _item('pta_macd:macdx'), _item('pta_macd:macdh'),
        ],
    }
    info['_ind_cache'] = {
        'sig': desk._indicator_sig(info['indicators']),
        'time': desk._frame_stamp(frame),
        'length': len(frame),
        'close': 1.0,
    }
    desk.tabs['SHFE.demo01'] = info
    payload = desk.indicator_payload('SHFE.demo01', frame=frame)
    keys = [item['key'] for item in payload['items']]
    assert payload['pending'] is False
    assert not payload.get('pending_keys')
    assert keys.count('editor:ma:line:0') == 1
    assert keys.count('MACD_DIF') == 1
    assert keys.count('pta_macd:macdx') == 1
    assert len(keys) == len(set(keys))
    # 后台快照只含 builtin/personal；不能带策略线或旧 custom 副本（否则合并重复）
    assert spawned and spawned[-1]['items'] == ['MACD_DIF']
    assert spawned[-1]['pending'] is False

    # 新 K 线（帧时间变了）→ 旧 custom 时间戳过期，不能拿来垫底 ✓
    newer = _frame(81)
    payload2 = desk.indicator_payload('SHFE.demo01', frame=newer)
    assert payload2['pending'] is True
    assert payload2['pending_keys'] == ['pta_macd']
    assert all('pta_macd' not in str(key)
               for key in [it['key'] for it in payload2['items']])


def test_custom_background_marks_pending_false_and_never_accumulates(
        tmp_path, monkeypatch):
    from minibt.desk import indicator_catalog as cat

    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    monkeypatch.setattr(
        cat, 'compute',
        lambda frame, keys, params=None, limit=600, errors=None: [
            _item(f'{keys[0]}:macdx', 2.0),
            _item(f'{keys[0]}:macdh', 3.0),
        ])
    frame = _frame()
    info = {
        'indicators': [{'key': 'MACD', 'params': {}},
                       {'key': 'pta_macd', 'params': {}}],
        'strategy': {'name': 'S', 'path': 'C:/s.py'},
        'strategy_items': [_item('editor:ma:line:0')],
    }
    desk.tabs['SHFE.demo01'] = info
    payload = {
        'type': 'indicator', 'symbol': 'SHFE.demo01', 'page': 'chart:SHFE.demo01',
        'items': [_item('MACD_DIF')],
    }
    custom = [{'key': 'pta_macd', 'params': {}}]

    def run_once():
        desk._compute_custom('SHFE.demo01', info, frame, custom, payload)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            desk.flush_outbox()
            if info.get('_custom_busy') in ({}, None):
                break
            time.sleep(0.02)
        assert info.get('_custom_busy') in ({}, None)

    run_once()
    patches = [row for row in desk.sent if '"type":"indicator"' in str(row)]
    assert patches
    last = json.loads(str(patches[-1])[
        len('window.__desk.applyPatch('):-2])
    keys = [item['key'] for item in last.get('items') or []]
    assert last.get('pending') is False
    assert not last.get('pending_keys')
    assert keys.count('editor:ma:line:0') == 1
    assert keys.count('MACD_DIF') == 1
    assert keys.count('pta_macd:macdx') == 1
    assert len(keys) == len(set(keys))
    assert 'pta_macd:macdx' in [
        item['key'] for item in (info.get('_ind_cache') or {}).get(
            'items', [])]

    # 再跑几拍（模拟实时刷新）：结果没变可静默跳过；有补丁也不能累积
    for _ in range(3):
        desk.sent.clear()
        run_once()
        rows = [row for row in desk.sent if '"type":"indicator"' in str(row)]
        for row in rows:
            data = json.loads(str(row)[len('window.__desk.applyPatch('):-2])
            item_keys = [item['key'] for item in data.get('items') or []]
            assert len(item_keys) == len(set(item_keys))
            assert len(item_keys) <= 4        # strategy + MACD + 2×custom
            assert data.get('pending') is not True
        full = info.get('_ind_full_items') or []
        full_keys = [item['key'] for item in full]
        assert len(full_keys) == len(set(full_keys))
        assert len(full_keys) <= 4
