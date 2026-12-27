"""比较商品：不能添加自身合约；切换比较商品命令后端兜底校验 ✓"""
from __future__ import annotations

import os
import pytest

os.environ.setdefault('MINIBT_DESK_NO_INDEX', '1')


def _desk(monkeypatch, tmp_path):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk.push_log = lambda *a, **k: None
    desk._booted = True
    desk.offline = False
    desk.feeds = []
    desk.tabs['SHFE.rb2610'] = {
        'cycle': 60, 'indicators': [],
        'layout': {'cols': 2, 'rows': 1,
                   'symbols': ['SHFE.rb2610', 'SHFE.hc2610'],
                   'cycles': [60, 60],
                   'cells': [{'symbol': 'SHFE.rb2610', 'indicators': []},
                             {'symbol': 'SHFE.hc2610', 'indicators': []}]},
    }
    return desk, appmod


def _toasts(desk):
    return [item for item in desk.sent
            if isinstance(item, dict) and item.get('type') == 'toast']


def test_compare_load_rejects_self_symbol_cell0(monkeypatch, tmp_path):
    desk, _appmod = _desk(monkeypatch, tmp_path)
    desk._on_compare_load({
        'symbol': 'SHFE.rb2610', 'page': 'chart:SHFE.rb2610',
        'cell': 0, 'cycle': 60, 'mode': 'price',
    })
    assert not getattr(desk, '_compare_watch', {})
    assert not getattr(desk, '_compare_pending', {})
    toasts = _toasts(desk)
    assert toasts and '不能选择当前图表合约自身' in toasts[-1].get('text', '')


def test_compare_load_rejects_self_symbol_cell1(monkeypatch, tmp_path):
    desk, _appmod = _desk(monkeypatch, tmp_path)
    # 第 2 格主合约是 SHFE.hc2610：也不能把它自己当比较商品 ✓
    desk._on_compare_load({
        'symbol': 'SHFE.hc2610', 'page': 'chart:SHFE.rb2610',
        'cell': 1, 'cycle': 60, 'mode': 'price',
    })
    assert not getattr(desk, '_compare_watch', {})
    assert not getattr(desk, '_compare_pending', {})
    assert any('不能选择当前图表合约自身' in item.get('text', '')
               for item in _toasts(desk))


def test_compare_load_rejects_self_symbol_from_payload_main(
        monkeypatch, tmp_path):
    desk, _appmod = _desk(monkeypatch, tmp_path)
    # 本地图表没有 tabs 布局 → 用前端携带的 main_symbol ✓
    desk._on_compare_load({
        'symbol': 'rb2610_60.csv', 'main_symbol': 'rb2610_60.csv',
        'page': 'local:rb2610_60.csv', 'cell': 0, 'local': True,
    })
    assert any('不能选择当前图表合约自身' in item.get('text', '')
               for item in _toasts(desk))


def test_compare_load_allows_other_and_switch_replaces_watch(
        monkeypatch, tmp_path):
    desk, _appmod = _desk(monkeypatch, tmp_path)
    monkeypatch.setattr(desk, '_compare_realtime_bars',
                        lambda symbol, cycle: [])
    desk._on_compare_load({
        'symbol': 'DCE.i2609', 'page': 'chart:SHFE.rb2610',
        'cell': 0, 'cycle': 60, 'mode': 'price',
    })
    assert desk._compare_watch['chart:SHFE.rb2610|0']['symbol'] == 'DCE.i2609'
    # 切换比较商品 → 同一格的 watch / pending 被新合约替换 ✓
    desk._on_compare_load({
        'symbol': 'SHFE.ag2612', 'page': 'chart:SHFE.rb2610',
        'cell': 0, 'cycle': 60, 'mode': 'candles',
    })
    watch = desk._compare_watch['chart:SHFE.rb2610|0']
    assert watch['symbol'] == 'SHFE.ag2612'
    assert watch['mode'] == 'candles'
    assert desk._compare_pending['chart:SHFE.rb2610|0']['symbol'] == 'SHFE.ag2612'
