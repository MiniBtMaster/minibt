# -*- coding: utf-8 -*-
"""期货主力「M」标记（代码不被修改，只传元数据）回归测试。"""
from __future__ import annotations

from pathlib import Path

from minibt.desk.app import Desk

ROOT = Path(__file__).resolve().parents[1]
JSLIB = ROOT / 'jslib' / 'src'


class _MainFeed:
    kind = 'futures'
    api = object()

    def __init__(self, mains=None):
        self.mains = dict(mains or {
            'SHFE': ['SHFE.ad2702', 'SHFE.ag2702'],
            'DCE': ['DCE.pp2705'],
        })

    def available(self):
        return True

    def contracts_local(self, ins_class, exchange):
        return []

    def contracts(self, ins_class, exchange):
        if ins_class == 'CONT_MAIN':
            return list(self.mains.get(exchange) or [])
        return []

    def name_of(self, symbol):
        return {
            'SHFE.ad2702': '铝合金2702',
            'SHFE.ad2612': '铝合金2612',
            'DCE.pp2705': '聚丙烯2705',
        }.get(str(symbol), '')


def _desk(feed):
    desk = Desk()
    desk.futures = feed
    desk.feeds = [feed]
    desk.symbol_index = lambda: [
        {'symbol': 'SHFE.ad2612', 'name': '铝合金2612',
         'exchange': 'SHFE', 'type': 'CONT_MAIN', 'market': '上期所'},
        {'symbol': 'SHFE.ad2702', 'name': '铝合金2702',
         'exchange': 'SHFE', 'type': 'CONT_MAIN', 'market': '上期所'},
        {'symbol': 'DCE.pp2705', 'name': '聚丙烯2705',
         'exchange': 'DCE', 'type': 'CONT_MAIN', 'market': '大商所'},
    ]
    desk.refresh_symbol_index = lambda *a, **k: None
    desk.search_pool = lambda: []
    desk._name_of = lambda symbol: ''
    desk.push_log = lambda *a, **k: None
    desk._cached_rows = lambda *a, **k: []
    return desk


def test_main_symbols_comes_from_live_cont_quotes():
    feed = _MainFeed()
    desk = _desk(feed)
    assert desk.main_contract_symbols() == {
        'SHFE.ad2702', 'SHFE.ag2702', 'DCE.pp2705'}


def test_main_symbols_patch_pushed_only_when_changed():
    feed = _MainFeed()
    desk = _desk(feed)
    pushes = []
    desk.push = lambda patch: pushes.append(patch)
    desk._refresh_main_symbols_step()
    assert pushes[-1] == {
        'type': 'main_symbols',
        'symbols': ['DCE.pp2705', 'SHFE.ad2702', 'SHFE.ag2702'],
    }
    desk._refresh_main_symbols_step()
    assert len(pushes) == 1
    # 主力换月 → 集合变化 → 再推一次（旧合约移除）✓
    feed.mains['SHFE'] = ['SHFE.ad2703', 'SHFE.ag2702']
    desk._main_symbols_cache = None
    desk._refresh_main_symbols_step()
    assert len(pushes) == 2
    assert 'SHFE.ad2702' not in pushes[-1]['symbols']
    assert 'SHFE.ad2703' in pushes[-1]['symbols']


def test_search_marks_only_live_main_symbols():
    """旧索引里的过期主力不能标 M，当前主力必须标；symbol 原样 ✓"""
    desk = _desk(_MainFeed())
    rows = desk._search_candidates()
    by_symbol = {row['symbol']: row for row in rows}
    assert by_symbol['SHFE.ad2702']['main'] is True
    assert by_symbol['DCE.pp2705']['main'] is True
    assert by_symbol['SHFE.ad2612']['main'] is False
    # 不改合约代码本身（代码里绝不能拼 M）✓
    assert by_symbol['SHFE.ad2702']['symbol'] == 'SHFE.ad2702'


def test_symbol_search_and_sprite_results_carry_main_flag():
    desk = _desk(_MainFeed())
    pushes = []
    desk.push = lambda patch: pushes.append(patch)
    desk._on_symbol_search({'text': 'ad2702'})
    found = [item for item in pushes[-1]['items']
             if item.get('symbol') == 'SHFE.ad2702']
    assert found and found[0]['main'] is True
    # 键盘精灵同样带 main 字段（前端在代码和名称右上角显示 M）✓
    desk._on_sprite_search({'text': 'ad2702'})
    sprite = pushes[-1]
    assert sprite['type'] == 'sprite'
    item = next(item for item in sprite['items']
                if item.get('kind') == 'symbol'
                and item.get('symbol') == 'SHFE.ad2702')
    assert item['main'] is True


def test_quote_main_rows_are_marked_without_renaming_symbol():
    desk = _desk(_MainFeed())
    desk.filter = {'market': 'futures', 'type': 'CONT_MAIN',
                   'exchange': 'SHFE', 'text': ''}
    rows = desk._fetch_rows(desk.futures, bust=True)
    assert rows and all(row.get('main') is True for row in rows)
    assert any(row['symbol'] == 'SHFE.ad2702' for row in rows)


def test_frontend_renders_m_mark_as_separate_sup_element():
    """前端只用独立 <sup> 标记，不改实际代码字符串 ✓"""
    chart = (JSLIB / 'desk' / 'chart-page.ts').read_text(encoding='utf-8')
    app = (JSLIB / 'desk' / 'app.ts').read_text(encoding='utf-8')
    kline = (JSLIB / 'desk' / 'kline-info.ts').read_text(encoding='utf-8')
    sprite = (JSLIB / 'desk' / 'keyboard-sprite.ts').read_text(encoding='utf-8')
    search = (JSLIB / 'panels' / 'symbol-search.ts').read_text(encoding='utf-8')
    grid = (JSLIB / 'panels' / 'data-grid.ts').read_text(encoding='utf-8')
    quote = (JSLIB / 'desk' / 'quote-page.ts').read_text(encoding='utf-8')
    assert "case 'main_symbols':" in app
    assert 'setMainSymbols' in chart
    assert 'desk-main-mark' in chart and 'desk-main-mark' in kline
    assert 'desk-sprite-main-mark' in sprite
    assert 'pylc-ss-main-mark' in search
    assert 'pylc-dg-supmark' in grid
    assert 'supMark: quoteMainMark' in quote
