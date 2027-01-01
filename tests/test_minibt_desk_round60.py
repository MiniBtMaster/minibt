"""第 60 轮：固定窗口稳态下策略补丁与指标补丁合并保持 + 多页辅助页隔离 ✓"""
from __future__ import annotations

import time

pd = __import__('pytest').importorskip('pandas')


def _frame(rows=120, symbol='DCE.pp2701'):
    close = [100.0 + index * 0.25 for index in range(rows)]
    start_ns = (int(time.time()) - rows * 60) * 1_000_000_000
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
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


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


def _setup_strategy_desk(desk, monkeypatch):
    from minibt.desk import strategy_overlay

    monkeypatch.setenv('MINIBT_DESK_STRATEGY_ASYNC', '0')
    tab = 'DCE.pp2701'
    stamp_ns = int(time.time()) * 1_000_000_000
    info = desk.tabs.setdefault(tab, {})
    info.update({
        'cycle': 60,
        'indicators': [{'key': 'MA', 'params': {'length': 5}}],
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


def _indicator_patches(desk):
    return [patch for patch in desk.sent
            if isinstance(patch, dict)
            and patch.get('type') == 'indicator']


def test_same_bar_pending_strategy_bypasses_indicator_throttle_and_merges(
        tmp_path, monkeypatch):
    """稳态同根 K 线：指标节流未到点，但有暂存策略补丁时也合并成 1 条 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    tab, info, _runner = _setup_strategy_desk(desk, monkeypatch)
    from minibt.desk import protocol

    frame1 = _frame()
    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame1), frame1)
    assert info.get('_ind_full_items')
    desk.sent.clear()

    frame2 = frame1.copy()
    frame2.loc[frame2.index[-1], 'close'] = (
        float(frame2['close'].iloc[-1]) + 1.5)
    desk._update_strategy_items(tab, info, frame2, main_symbol=tab,
                                defer_push=True)
    assert isinstance(info.get('_pending_strategy_payload'), dict)
    # ★ 模拟刚刷新过指标（节流未到点）：有 pending 时必须照常合并，不能提前 return
    info['_ind_at'] = time.monotonic()
    bars2 = [{'time': int(frame2['datetime'].iloc[-1]) // 1_000_000_000,
              'close': float(frame2['close'].iloc[-1])}]
    desk._refresh_indicators(tab, info, bars2, frame2)
    patches = _indicator_patches(desk)
    assert len(patches) == 1, f'节流中同拍仍应只推一条合并补丁，实际 {len(patches)}'
    patch = patches[0]
    assert patch.get('mode') == 'last'
    keys = [item.get('key') for item in patch.get('items') or []]
    assert 'editor:S:line:0' in keys
    assert any(not str(key).startswith('editor:') for key in keys)
    assert '_pending_strategy_payload' not in info
    desk.close()


def test_deferred_flush_holds_pending_while_version_skip_marked(
        tmp_path, monkeypatch):
    """行情版本未变拍：marker 保持 + 有指标页不单独 flush；解除后照常补发 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    tab, info, _runner = _setup_strategy_desk(desk, monkeypatch)
    frame = _frame()
    desk._update_strategy_items(tab, info, frame, main_symbol=tab,
                                defer_push=True)
    assert isinstance(info.get('_pending_strategy_payload'), dict)
    info['_ind_defer_hold'] = True
    desk.sent.clear()
    desk._flush_deferred_indicator_pushes()
    assert _indicator_patches(desk) == [], 'hold 期间不应单独推策略补丁'
    assert isinstance(info.get('_pending_strategy_payload'), dict)

    info['_ind_defer_hold'] = False
    desk._flush_deferred_indicator_pushes()
    patches = _indicator_patches(desk)
    assert len(patches) == 1
    assert '_pending_strategy_payload' not in info

    # 没有指标的页面不能 hold（否则策略线永远不显示）→ 立即补发 ✓
    info['_ind_defer_hold'] = True
    info['indicators'] = []
    info['_pending_strategy_payload'] = {'page': f'chart:{tab}',
                                          'type': 'indicator',
                                          'items': [_strategy_line(3.0)]}
    desk.sent.clear()
    desk._flush_deferred_indicator_pushes()
    assert len(_indicator_patches(desk)) == 1
    assert '_pending_strategy_payload' not in info
    desk.close()


def test_defer_hold_wiring_and_page_key():
    """静态守卫：版本跳过分支置 hold、真实刷新前清 hold、PAGE_KEYS 包含该字段 ✓"""
    from pathlib import Path
    from minibt.desk.commands_account import AccountCommands

    source = Path('minibt/desk/commands_chart.py').read_text(encoding='utf-8')
    assert "info['_ind_defer_hold'] = True" in source
    assert "info['_ind_defer_hold'] = False" in source
    assert '_ind_defer_hold' in AccountCommands._PageInfo.PAGE_KEYS
    assert 'defer_hold' in Path(
        'minibt/desk/commands_strategy.py').read_text(encoding='utf-8')