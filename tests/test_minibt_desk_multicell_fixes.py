# -*- coding: utf-8 -*-
"""实时多布局指标参数 / 异步并发 / 首屏价格轴 / 切页视口 回归测试。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSLIB = ROOT / 'jslib' / 'src' / 'desk'


def _desk_with_two_cells(monkeypatch):
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.feeds = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.pushed = []
    desk.push_log = lambda *a, **k: None
    desk.saved_indicator_params = lambda key='': {}
    desk.remember_indicator_params = lambda *a, **k: None
    desk.tab_length = lambda info=None: 500
    desk._with_saved_params = lambda items: items
    desk._apply_indicator_styles = lambda payload, items: None
    desk._apply_overlay_override = lambda payload, items: None
    desk._attach_indicator_params = lambda payload, items: None
    tabs = {}
    desk.tabs = tabs
    sym = 'BINANCE.BTCUSDC'
    other = 'BINANCE.ETHUSDC'
    info = {
        'cycle': 60, 'feed': None,
        'layout': {
            'cols': 2, 'rows': 1, 'symbols': [sym, other],
            'cycles': [60, 60],
            'cells': [
                {'symbol': sym, 'indicators': []},
                {'symbol': other, 'indicators': []},
            ],
        },
    }
    tabs[sym] = info
    seen = []

    def fake_cell_payload(symbol, info, index, cell_symbol, indicators,
                          *, errors=None, **kw):
        seen.append({'index': index, 'cell_symbol': cell_symbol,
                     'keys': [item.get('key') for item in indicators],
                     'params': [dict(item.get('params') or {})
                                for item in indicators]})
        return {'type': 'indicator', 'symbol': symbol, 'cell': index,
                'page': kw.get('page', ''),
                'items': [{'key': item.get('key'),
                           'params': dict(item.get('params') or {})}
                          for item in indicators]}

    monkeypatch.setattr(desk, '_cell_indicator_payload', fake_cell_payload)
    return desk, info, sym, other, seen


def test_cell2_update_uses_page_and_only_changes_target_instance(monkeypatch):
    desk, info, sym, other, seen = _desk_with_two_cells(monkeypatch)
    page = f'chart:{sym}'
    # add 3 SMA-like instances on cell 2 via sprite/add path
    for _ in range(3):
        desk._on_add_indicator({'symbol': other, 'key': 'MA', 'cell': 1,
                                'page': page})
    cells = info['layout']['cells'][1]['indicators']
    assert [item['key'] for item in cells] == ['MA', 'MA#2', 'MA#3']
    # update #2 only (grid2 used to lose `page` → fell onto a ghost tab)
    desk._on_add_indicator({'symbol': other, 'key': 'MA', 'cell': 1,
                            'page': page, 'update': True,
                            'instance': 'MA#2', 'params': {'length': 10}})
    cells = info['layout']['cells'][1]['indicators']
    assert cells[0].get('params') == {}
    assert cells[1].get('params') == {'length': 10}
    assert cells[2].get('params') == {}
    assert len(cells) == 3


def test_stale_async_add_recomputes_latest_selection(monkeypatch):
    desk, info, sym, other, seen = _desk_with_two_cells(monkeypatch)
    page = f'chart:{sym}'
    # queue background jobs instead of running immediately
    import minibt.desk.commands_indicator as ci
    import threading as _threading

    queued = []

    class _FakeThread:
        def __init__(self, target=None, name=None, daemon=None):
            queued.append(target)

        def start(self):
            pass

    monkeypatch.setattr(ci.threading, 'Thread', _FakeThread)
    monkeypatch.setenv('MINIBT_DESK_ADD_INDICATOR_ASYNC', '1')
    desk._in_command = 'add_indicator'
    try:
        desk._on_add_indicator({'symbol': other, 'key': 'MA', 'cell': 1,
                                'page': page})
        desk._on_add_indicator({'symbol': other, 'key': 'MA', 'cell': 1,
                                'page': page})
    finally:
        desk._in_command = ''
    assert len(queued) == 2
    # older job (captured only #1) finishes last: must not push stale 1-line payload
    queued[0]()
    patches = [p for p in desk.pushed if p.get('type') == 'indicator']
    assert patches
    assert patches[-1]['items'][-1]['key'] == 'MA#2'
    assert len(patches[-1]['items']) == 2


def test_frontend_fixes_present():
    chart = (JSLIB / 'chart-page.ts').read_text(encoding='utf-8')
    local = (JSLIB / 'local-chart-page.ts').read_text(encoding='utf-8')
    # 1) parameter dialog uses current instance params first (not stale remembered)
    assert "params: { ...remembered, ...(item.params || {}) }" in chart
    assert "params: { ...(item.params || {}), ...remembered }" not in chart
    # 2) grid 2 parameter apply/delete commands carry page id
    assert "instance: item.key, cell,\n                            page: this.pageId || ''" in chart
    # 3) pending matching handles `KAND.SMA:sma#2` vs `KAND.SMA#2`
    assert 'pendingBases.has(baseOf(source))' in chart
    assert "replace(/#[A-Za-z0-9-]+$/, '')" in chart
    # 4) switch page back: full replace must not fit already-established grid1
    assert '(before <= 2 || this.needsFit)' in chart
    # 5) local chart: price axis recalc after initial fit (top margin blank bug)
    assert local.count('_refreshCellPriceScaleAfterCycle(cell);') >= 3
    # 6) custom background result must compare against the FULL cell snapshot,
    #    not custom keys vs all cell keys (that froze grid 2 indicators forever)
    local_back = (ROOT / 'minibt' / 'desk' / 'commands_local.py').read_text(
        encoding='utf-8')
    assert 'initial_entries_sig = entries_sig(cell_entries_now())' in local_back
    assert 'if entries_sig(cell_entries_now()) != initial_entries_sig:' in local_back
    # 7) dirty indicator refresh cannot be skipped by unchanged-Kline fast path
    chart_back = (ROOT / 'minibt' / 'desk' / 'commands_chart.py').read_text(
        encoding='utf-8')
    assert chart_back.count('and not ind_dirty.get(index)') >= 2
    # 8) 布局 / 工作区保存带实例 uid；恢复按整格批量一次推送（不逐个丢同名 / 闪烁）
    assert 'if (entry.uid) out.uid = entry.uid;' in chart
    assert "entries: target.map((row) => ({" in chart
    app = (JSLIB / 'app.ts').read_text(encoding='utf-8')
    assert 'this.send(\'add_indicator\', {\n                symbol: cells[cell] || symbol,\n                cell, page: pageId, restore: true, replace: true,\n                entries,' in app


def test_base_indicator_entries_keeps_same_key_instances():
    from minibt.desk.app import Desk
    # 旧布局：3 个同 key 同参数的 kand.sma 不能去重成 1 个
    out = Desk._base_indicator_entries([
        {'key': 'KAND.SMA', 'params': {'length': 60}},
        {'key': 'KAND.SMA', 'params': {'length': 60}},
        {'key': 'KAND.SMA', 'params': {'length': 60}},
    ])
    assert [item['key'] for item in out] == [
        'KAND.SMA', 'KAND.SMA#2', 'KAND.SMA#3']
    # 新布局：key 基础 + uid 分开存
    out = Desk._base_indicator_entries([
        {'key': 'KAND.SMA', 'params': {'length': 60}},
        {'key': 'KAND.SMA', 'uid': '2', 'params': {'length': 60}},
        {'key': 'KAND.SMA', 'uid': '3', 'params': {'length': 60}},
    ])
    assert [item['key'] for item in out] == [
        'KAND.SMA', 'KAND.SMA#2', 'KAND.SMA#3']
    # 同一个指标的多条线 key 仍然合并成一份
    out = Desk._base_indicator_entries([
        {'key': 'KAND.SMA:fast', 'params': {'length': 10}},
        {'key': 'KAND.SMA:slow', 'params': {'length': 10}},
    ])
    assert [item['key'] for item in out] == ['KAND.SMA']


def test_batch_restore_keeps_duplicate_instances_and_pushes_once(monkeypatch):
    desk, info, sym, other, seen = _desk_with_two_cells(monkeypatch)
    page = f'chart:{sym}'
    desk._on_add_indicator({
        'symbol': other, 'cell': 1, 'page': page,
        'restore': True, 'replace': True,
        'entries': [
            {'key': 'MA', 'params': {'length': 60}},
            {'key': 'MA', 'params': {'length': 60}},
            {'key': 'MA', 'params': {'length': 60}},
        ],
    })
    cells = info['layout']['cells'][1]['indicators']
    assert [item['key'] for item in cells] == ['MA', 'MA#2', 'MA#3']
    patches = [p for p in desk.pushed if p.get('type') == 'indicator']
    # 整格一次批量恢复：只推一次，三个实例一起出现（不会先消失再出现）
    assert len(patches) == 1
    assert [item['key'] for item in patches[-1]['items']] == [
        'MA', 'MA#2', 'MA#3']
    assert all(item['params'] == {'length': 60}
               for item in patches[-1]['items'])
