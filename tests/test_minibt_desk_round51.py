"""第 51 轮：内置 fast path 收敛 + 策略/指标合并推送 + 前端单条异常隔离 ✓"""
from __future__ import annotations

import time

pd = __import__('pytest').importorskip('pandas')


def _frame(rows=120, shift=0, last_close=None, symbol='DCE.pp2701'):
    close = [100.0 + index * 0.25 for index in range(rows)]
    if last_close is not None:
        close[-1] = float(last_close)
    start_ns = (int(time.time()) - rows * 60) * 1_000_000_000 \
        + int(shift) * 60_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': symbol, 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 10.0,
    })


def _append_bar(frame, close_delta=1.0):
    row = frame.iloc[-1].copy()
    row['datetime'] = int(row['datetime']) + 60_000_000_000
    row['close'] = float(row['close']) + close_delta
    row['high'] = float(row['high']) + close_delta
    row['low'] = float(row['low']) + close_delta
    return pd.concat([frame, row.to_frame().T], ignore_index=True)


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _indicator_patches(desk):
    return [patch for patch in desk.sent
            if isinstance(patch, dict)
            and patch.get('type') == 'indicator']


def _strategy_line(value, stamp=None):
    if stamp is None:
        stamp = int(time.time()) * 1_000_000_000
    second = int(stamp) // 1_000_000_000
    return {
        'key': 'editor:S:line:0', 'label': 'fast', 'kind': 'line',
        'overlay': True, 'pane': 'main', 'color': '#fff',
        'lineWidth': 2, 'lineStyle': 0, 'source': 'editor:S',
        'strategyOwner': 'S',
        'data': [[second, 1.0], [second + 60, float(value)]],
    }


def test_builtin_new_bar_converges_to_unified_push_and_keeps_baseline(
        tmp_path, monkeypatch):
    """新 K 线 / 窗口滑动首拍不再走尾部近似 fast path，统一 `_push_indicator` ✓"""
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
    frame1 = _frame()
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame1), frame1)
    first_baseline = list(info.get('_ind_full_items') or [])
    assert first_baseline, '首拍应有完整基线'
    calls = {'tail': 0}
    original = desk._refresh_indicator_last

    def spy(*args, **kwargs):
        calls['tail'] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(desk, '_refresh_indicator_last', spy)

    # 追加一根新 K 线：完整重算 + 统一差分（mode=last），基线同步更新 ✓
    desk.sent.clear()
    frame2 = _append_bar(frame1)
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame2), frame2)
    assert calls['tail'] == 0, '新 K 线首拍不能再走内置尾部近似 fast path'
    patches = _indicator_patches(desk)
    assert patches and patches[-1].get('mode') == 'last'
    baseline = info['_ind_full_items']
    assert len(baseline) == len(first_baseline)
    assert all(any(row[0] == int(frame2['datetime'].iloc[-1]) // 1_000_000_000
                   for row in item.get('data') or [])
               for item in baseline)

    # 窗口滑动（丢掉最旧一根）：走 dropBefore 增量，数组不增长、基线不漂移 ✓
    desk.sent.clear()
    frame3 = frame2.iloc[1:].copy().reset_index(drop=True)
    extra = frame2.iloc[-1].copy()
    extra['datetime'] = int(extra['datetime']) + 60_000_000_000
    extra['close'] = float(extra['close']) + 1.0
    extra['high'] = float(extra['high']) + 1.0
    extra['low'] = float(extra['low']) + 1.0
    frame3 = pd.concat([frame3, extra.to_frame().T], ignore_index=True)
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame3), frame3)
    assert calls['tail'] == 0
    patches = _indicator_patches(desk)
    assert patches and patches[-1].get('mode') == 'last'
    first_stamp = int(frame3['datetime'].iloc[0]) // 1_000_000_000
    assert any(int(item.get('dropBefore') or 0) == first_stamp
               for item in patches[-1]['items'])
    baseline = info['_ind_full_items']
    cache_items = (info.get('_ind_cache') or {}).get('items') or []
    assert [len(item.get('data') or []) for item in baseline] == \
        [len(item.get('data') or []) for item in cache_items]
    desk.close()


def _setup_strategy_desk(desk, monkeypatch, with_indicators=True):
    import os
    from minibt.desk import strategy_overlay

    monkeypatch.setenv('MINIBT_DESK_STRATEGY_ASYNC', '0')
    tab = 'DCE.pp2701'
    # ★ 第 60 轮：冻结策略线时间戳（原来每次 `_strategy_line` 取当前秒，跨秒
    #   边界时新旧策略线时间不重叠 → 回退整推，`mode=last` 断言偶发失败）
    stamp_ns = int(time.time()) * 1_000_000_000
    info = desk.tabs.setdefault(tab, {})
    info.update({
        'cycle': 60,
        'indicators': ([{'key': 'MA', 'params': {'length': 5}}]
                       if with_indicators else []),
        'strategy': {'name': 'S', 'path': 's.py', 'params': {},
                     'paramMeta': {}},
        'strategy_items': [_strategy_line(2.0, stamp=stamp_ns)],
        'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                   'cells': [{'symbol': tab, 'indicators': []}]},
    })

    class Runner:
        live = False
        strategy = object()

        def __init__(self):
            self.advanced = 0

        def update_symbols(self):
            return [tab]

        def advance(self, frames=None):
            self.advanced += 1
            return True

    runner = Runner()
    info['strategy_runner'] = runner
    monkeypatch.setattr(desk, '_strategy_update_frames',
                        lambda *args, **kwargs: [])
    monkeypatch.setattr(
        strategy_overlay, 'collect_chart_model',
        lambda *args, **kwargs: {
            'ok': True, 'items': [_strategy_line(9.0, stamp=stamp_ns)],
            'groups': {}, 'params': {}, 'paramMeta': {}})
    return tab, info, runner


def test_strategy_and_indicator_same_tick_push_once(tmp_path, monkeypatch):
    """策略刷新 + 同根指标尾部更新 → 合成一条 mode=last 补丁（含两者）✓"""
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    tab, info, runner = _setup_strategy_desk(desk, monkeypatch, True)
    from minibt.desk import protocol

    frame1 = _frame()
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame1), frame1)
    baseline_keys = [item.get('key') for item in info['_ind_full_items']]
    assert baseline_keys[0] == 'editor:S:line:0'
    assert any(not str(key).startswith('editor:') for key in baseline_keys)
    desk.sent.clear()

    frame2 = frame1.copy()
    frame2.loc[frame2.index[-1], 'close'] = (
        float(frame2['close'].iloc[-1]) + 1.5)
    desk._update_strategy_items(tab, info, frame2, main_symbol=tab,
                                defer_push=True)
    assert not _indicator_patches(desk), '策略补丁应先暂存，不与指标分两次推'
    assert isinstance(info.get('_pending_strategy_payload'), dict)
    info['_ind_at'] = 0
    bars2 = [{'time': int(frame2['datetime'].iloc[-1]) // 1_000_000_000,
              'close': float(frame2['close'].iloc[-1])}]
    desk._refresh_indicators(tab, info, bars2, frame2)
    patches = _indicator_patches(desk)
    assert len(patches) == 1, f'同拍应只推一条指标补丁，实际 {len(patches)}'
    patch = patches[0]
    assert patch.get('mode') == 'last'
    keys = [item.get('key') for item in patch.get('items') or []]
    assert 'editor:S:line:0' in keys
    assert any(not str(key).startswith('editor:') for key in keys)
    assert 'strategy' in patch and patch.get('strategy') == 'S'
    assert '_pending_strategy_payload' not in info
    baseline = info['_ind_full_items']
    assert baseline[0]['data'][-1][1] == 9.0
    assert any(item['data'][-1][0] == bars2[-1]['time']
               for item in baseline[1:])
    desk.close()


def test_deferred_strategy_push_flushes_when_no_indicator_update(
        tmp_path, monkeypatch):
    """没有指标 / 指标没变化的页面：暂存策略补丁仍会补发一次，不丢失 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    tab, info, runner = _setup_strategy_desk(desk, monkeypatch, False)
    frame = _frame()
    desk._update_strategy_items(tab, info, frame, main_symbol=tab,
                                defer_push=True)
    assert not _indicator_patches(desk)
    desk._flush_deferred_indicator_pushes()
    patches = _indicator_patches(desk)
    assert len(patches) == 1
    assert any(item.get('key') == 'editor:S:line:0'
               for item in patches[0].get('items') or [])
    assert '_pending_strategy_payload' not in info
    desk.close()


def test_merged_push_keeps_pages_independent(tmp_path, monkeypatch):
    """同合约多页：只有挂策略的页合并策略线，其它页不会被带出策略线 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    tab, info, runner = _setup_strategy_desk(desk, monkeypatch, True)
    from minibt.desk import protocol

    page2 = desk._page_info(f'chart:{tab}~2', tab)
    frame1 = _frame()
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame1), frame1)
    desk.sent.clear()
    frame2 = frame1.copy()
    frame2.loc[frame2.index[-1], 'close'] = (
        float(frame2['close'].iloc[-1]) + 1.5)
    desk._update_strategy_items(tab, info, frame2, main_symbol=tab,
                                defer_push=True)
    info['_ind_at'] = 0
    page2['_ind_at'] = 0
    bars2 = [{'time': int(frame2['datetime'].iloc[-1]) // 1_000_000_000,
              'close': float(frame2['close'].iloc[-1])}]
    desk._refresh_indicators(tab, info, bars2, frame2)
    patches = _indicator_patches(desk)
    by_page = {str(patch.get('page') or ''): patch for patch in patches}
    canonical = by_page.get(f'chart:{tab}') or {}
    other = by_page.get(f'chart:{tab}~2') or {}
    assert canonical.get('mode') == 'last'
    assert any(str(item.get('key') or '').startswith('editor:')
               for item in canonical.get('items') or [])
    assert not any(str(item.get('key') or '').startswith('editor:')
                   for item in other.get('items') or [])
    assert len(patches) == 2
    assert '_pending_strategy_payload' not in info
    desk.close()
