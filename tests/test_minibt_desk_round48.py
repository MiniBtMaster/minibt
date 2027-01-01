"""第 48 轮：滑动窗口指标增量（dropBefore）避免每根新 K 线推全量 ✓"""
from __future__ import annotations


pd = __import__('pytest').importorskip('pandas')


def _frame(rows=20, shift=0, symbol='DCE.pp2701'):
    close = [100.0 + index * 0.5 for index in range(rows)]
    start_ns = 1_700_100_000_000_000_000 + int(shift) * 60_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': symbol, 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 10.0,
    })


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


def test_ind_last_patch_window_slide_emits_drop_before(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    prev = [{
        'key': 'MA3', 'kind': 'line', 'color': '#fff',
        'data': [[1, 10.0], [2, 20.0], [3, 30.0]],
    }]
    payload = {
        'type': 'indicator', 'symbol': 'X',
        'items': [{
            'key': 'MA3', 'kind': 'line', 'color': '#fff',
            'data': [[2, 20.0], [3, 30.0], [4, 40.0]],
        }],
    }
    patch = desk._ind_last_patch(prev, payload)
    assert patch['mode'] == 'last'
    item = patch['items'][0]
    assert item['dropBefore'] == 2
    assert item['data'] == [[4, 40.0]]
    # 多根滑出（窗口一次推进 2 根）也能压成 dropBefore + 2 根尾巴 ✓
    prev2 = [{
        'key': 'MA3', 'kind': 'line', 'color': '#fff',
        'data': [[1, 10.0], [2, 20.0], [3, 30.0], [4, 40.0]],
    }]
    payload2 = {
        'type': 'indicator', 'symbol': 'X',
        'items': [{
            'key': 'MA3', 'kind': 'line', 'color': '#fff',
            'data': [[3, 30.0], [4, 40.0], [5, 50.0], [6, 60.0]],
        }],
    }
    patch2 = desk._ind_last_patch(prev2, payload2)
    assert patch2['items'][0]['dropBefore'] == 3
    assert patch2['items'][0]['data'] == [[5, 50.0], [6, 60.0]]
    desk.close()


def test_refresh_indicators_window_slide_pushes_incremental_drop(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    from minibt.desk import protocol

    tab = 'DCE.pp2701'
    info = desk.tabs.setdefault(tab, {})
    info.update({
        'cycle': 60,
        'indicators': [{'key': 'MACD', 'params': {}}],
        'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                   'cells': [{'symbol': tab, 'indicators': []}]},
    })
    desk.patch_sender = desk.sent.append
    frame1 = _frame(20)
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame1), frame1)
    desk.sent.clear()
    # 窗口滑动一根（长度保持 20，首尾时间都变）→ 不再推 500KB 全量 ✓
    frame2 = frame1.iloc[1:].copy().reset_index(drop=True)
    new_row = frame1.iloc[-1].copy()
    new_row['datetime'] = int(frame1['datetime'].iloc[-1]) + 60_000_000_000
    new_row['close'] = 110.0
    new_row['high'] = 110.5
    new_row['low'] = 109.5
    frame2 = pd.concat([frame2, new_row.to_frame().T], ignore_index=True)
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame2), frame2)
    patches = [p for p in desk.sent
               if isinstance(p, dict) and p.get('type') == 'indicator']
    assert patches, '应推送指标增量补丁'
    patch = patches[-1]
    assert patch.get('mode') == 'last'
    assert patch.get('items')
    first_stamp = int(frame2['datetime'].iloc[0]) // 1_000_000_000
    assert any(int(item.get('dropBefore') or 0) == first_stamp
               for item in patch['items'])
    for item in patch['items']:
        assert len(item.get('data') or []) <= 4
    desk.close()
