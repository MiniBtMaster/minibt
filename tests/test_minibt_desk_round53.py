"""第 53 轮：多页策略逐拍推进 / 多页指标归属与恢复去重 / 策略线窗口滑动 ✓"""
from __future__ import annotations

import pandas as pd
import pytest


def _frame(rows=120, last_close=100.0, symbol='SHFE.ag2612'):
    close = [100.0 + index * 0.05 for index in range(rows)]
    close[-1] = float(last_close)
    return pd.DataFrame({
        'datetime': pd.date_range('2026-01-01 09:00', periods=rows,
                                  freq='min'),
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': [symbol] * rows,
        'duration': [60] * rows, 'price_tick': [0.1] * rows,
        'volume_multiple': [15.0] * rows,
    })


class _Feed:
    kind = 'futures'
    api = None

    def __init__(self, frame):
        self.frame = frame

    def available(self):
        return True

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def klines(self, symbol, cycle, length=1000):
        return self.frame


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs

    monkeypatch.setenv('MINIBT_DESK_INPROCESS', '1')
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_update_strategy_pages_fans_out_each_page_with_page_id(
        tmp_path, monkeypatch):
    """同合约 `chart:X` / `chart:X~2`：每页都推进一次，且带正确的 page ✓"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol = 'SHFE.ag2612'
        frame = _frame()
        canonical = desk.tabs.setdefault(symbol, {})
        canonical.update({
            'cycle': 60, 'layout': {'cells': [{'symbol': symbol}]},
            'strategy_runner': object(),
        })
        page2 = desk._page_info(f'chart:{symbol}~2', symbol)
        page2['layout'] = {'cells': [{'symbol': symbol}]}
        page2['strategy_runner'] = object()
        page3 = desk._page_info(f'chart:{symbol}~3', symbol)
        page3['layout'] = {'cells': [{'symbol': symbol}]}  # 无 runner → 跳过

        calls = []

        def fake_update(sym, info, fr, main_symbol='', defer_push=False,
                        page=''):
            calls.append((sym, info, fr, main_symbol, defer_push, page))

        monkeypatch.setattr(desk, '_update_strategy_items', fake_update)
        desk._update_strategy_pages(
            symbol, canonical, frame, {}, main_symbol=symbol,
            defer_push=True)

        assert [call[5] for call in calls] == [
            f'chart:{symbol}', f'chart:{symbol}~2']
        assert calls[0][1] is canonical
        assert calls[1][1] is page2
        assert all(call[2] is frame and call[3] == symbol
                   and call[4] is True for call in calls)
    finally:
        desk.close()


def test_strategy_refresh_result_and_payload_keep_page(tmp_path,
                                                       monkeypatch):
    """策略补丁（暂存 / 多格 / 轻量载荷）都带对应 page，不落到规范页 ✗"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol = 'SHFE.ag2612'
        page = f'chart:{symbol}~2'
        info = {'strategy': {'name': 'Demo', 'path': '/tmp/demo.py'},
                'strategy_contracts': [symbol],
                '_ind_full_items': [
                    {'key': 'MA', 'kind': 'line', 'data': [[1, 2]]},
                    {'key': 'editor:demo', 'kind': 'line',
                     'data': [[1, 3]]},
                ]}
        tagged = [{'key': 'editor:demo', 'kind': 'line',
                   'data': [[1, 3]]}]
        payload = desk._strategy_refresh_payload(
            symbol, info, tagged, page=page)
        assert payload is not None
        assert payload['page'] == page
        assert [item['key'] for item in payload['items']] == [
            'editor:demo', 'MA']

        seen = {}

        def fake_payload(sym, inf, tag, page=''):
            seen['payload_page'] = page
            return {'type': 'indicator', 'page': page, 'items': []}

        monkeypatch.setattr(desk, '_strategy_refresh_payload', fake_payload)
        pushed = []
        monkeypatch.setattr(
            desk, '_push_strategy_cells',
            lambda sym, inf, groups=None, page='': pushed.append(page))
        info2 = {'strategy': {'name': 'Demo'}}
        desk._apply_strategy_refresh_result(
            symbol, info2, object(), {'items': tagged, 'groups': {}},
            _frame(), symbol, tagged_funcs=(lambda items, name: items,
                                            lambda groups, name: groups),
            defer_push=True, page=page)
        assert seen['payload_page'] == page
        assert info2['_pending_strategy_payload']['page'] == page
        assert pushed == [page]
    finally:
        desk.close()


def test_push_strategy_cells_includes_page(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol = 'SHFE.ag2612'
        page = f'chart:{symbol}~2'
        info = {
            'layout': {'cells': [{'symbol': symbol}, {'symbol': symbol}]},
            'strategy': {'name': 'Demo'},
            'strategy_contracts': [symbol],
        }
        sent = []
        monkeypatch.setattr(desk, 'push', sent.append)
        desk._push_strategy_cells(
            symbol, info, groups={symbol: [{'key': 'editor:demo'}]},
            page=page)
        assert len(sent) == 1
        assert sent[0]['cell'] == 1
        assert sent[0]['page'] == page
    finally:
        desk.close()


def test_add_indicator_restore_multipage_dedupes_and_keeps_page(
        tmp_path, monkeypatch):
    """同合约双页恢复同一指标：共享列表不重复加 #2，布局按页归属 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol = 'SHFE.ag2612'
        frame = _frame()
        feed = _Feed(frame)
        desk.futures = feed
        desk.feeds = [feed]
        desk.offline = False
        desk.tabs[symbol] = {
            'feed': feed, 'cycle': 60,
            'indicators': [{'key': 'MA', 'params': {'length': 5}}],
            'layout': {
                'cols': 2, 'rows': 1, 'symbols': [symbol, symbol],
                'cells': [
                    {'symbol': symbol, 'indicators': [
                        {'key': 'MA', 'params': {'length': 5}}]},
                    {'symbol': symbol, 'indicators': []},
                ],
            },
        }
        page2 = f'chart:{symbol}~2'
        page2_info = desk._page_info(page2, symbol)
        page2_info['layout'] = {
            'cols': 2, 'rows': 1, 'symbols': [symbol, symbol],
            'cells': [
                {'symbol': symbol, 'indicators': []},
                {'symbol': symbol, 'indicators': []},
            ],
        }
        desk.sent.clear()

        # 第 1 页（规范页）恢复 MA → 不重复加 #2
        assert desk._on_add_indicator({
            'symbol': symbol, 'key': 'MA', 'params': {'length': 5},
            'cell': 0, 'page': f'chart:{symbol}', 'restore': True,
        }) is True
        assert [item['key'] for item in
                desk.tabs[symbol]['indicators']] == ['MA']

        # 第 2 页恢复同一 MA（cell 0，共享列表）→ 仍然只有一条 MA
        desk.sent.clear()
        assert desk._on_add_indicator({
            'symbol': symbol, 'key': 'MA', 'params': {'length': 5},
            'cell': 0, 'page': page2, 'restore': True,
        }) is True
        assert [item['key'] for item in
                desk.tabs[symbol]['indicators']] == ['MA']
        patches = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'indicator']
        assert patches and patches[-1].get('page') == page2

        # 第 2 页 cell 1 加 MACD → 只写第 2 页 layout，不污染规范页
        assert desk._on_add_indicator({
            'symbol': symbol, 'key': 'MACD', 'params': {},
            'cell': 1, 'page': page2,
        }) is True
        page2_cells = page2_info['layout']['cells']
        assert [item['key'] for item in
                page2_cells[1]['indicators']] == ['MACD']
        assert desk.tabs[symbol]['layout']['cells'][1]['indicators'] == []
        patches = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'indicator']
        assert patches and patches[-1].get('page') == page2
        assert patches[-1].get('cell') == 1

        # 用户主动再加一次（非 restore）→ 仍然允许新实例 MA#2 ✓
        assert desk._on_add_indicator({
            'symbol': symbol, 'key': 'MA', 'params': {'length': 5},
            'cell': 0, 'page': page2,
        }) is True
        assert [item['key'] for item in
                desk.tabs[symbol]['indicators']] == ['MA', 'MA#2']
    finally:
        desk.close()


def test_strategy_rolling_window_uses_drop_before_only_when_safe(
        tmp_path, monkeypatch):
    """editor: 策略线窗口滑动：重叠完全一致才裁剪 + 追加，否则整推 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        old_item = {
            'key': 'editor:demo', 'source': 'editor:demo', 'kind': 'line',
            'color': '#fff', 'overlay': True,
            'data': [[1, 10], [2, 20], [3, 30], [4, 40]],
        }
        sliding = {
            **old_item,
            'data': [[2, 20], [3, 30], [4, 40], [5, 50]],
        }
        patch = desk._ind_last_patch(
            [old_item], {'symbol': 'SHFE.ag2612',
                         'page': 'chart:SHFE.ag2612~2',
                         'items': [sliding]})
        assert patch and patch['mode'] == 'last'
        assert patch['page'] == 'chart:SHFE.ag2612~2'
        row = patch['items'][0]
        assert row['dropBefore'] == 2
        assert row['data'] == [[5, 50]]

        # 重叠区数值漂移（累计 / 递归型）→ 不能裁剪，回退整推 ✓
        drifted = {
            **old_item,
            'data': [[2, 99], [3, 30], [4, 40], [5, 50]],
        }
        assert desk._ind_last_patch(
            [old_item], {'symbol': 'SHFE.ag2612', 'items': [drifted]}) is None

        # 非 editor 策略线不走这个宽松规则 ✓
        plain_old = {**old_item, 'key': 'custom:x', 'source': 'custom'}
        plain_new = {**plain_old,
                     'data': [[2, 99], [3, 30], [4, 40], [5, 50]]}
        assert desk._ind_last_patch(
            [plain_old], {'symbol': 'SHFE.ag2612',
                          'items': [plain_new]}) is None
    finally:
        desk.close()