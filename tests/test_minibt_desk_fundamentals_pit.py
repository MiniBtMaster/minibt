# coding: utf-8
"""point-in-time 财务：按**披露日**过滤报告期（回测别用当时还没公布的财报）✓

2026-12-26：
* 财务摘要（东财 `stock_financial_abstract`）本身没有披露日 → 用巨潮
  「预约披露」表补 `disclosure`（实际披露 / 首次预约 / 法定截止日三档）；
* `apply_as_of()` 只留「披露日 <= as_of」的期次，剔掉的写进 `pit.dropped`；
* `desk_fundamentals{action:'financials', as_of:'2026-06-30'}` 直接给 PIT 口径 ✓
"""
from __future__ import annotations

import json

from minibt.desk import tools
from minibt.desk.info import providers, service


# ------------------------------------------------------------------ 期次 / 截止日
def test_report_period_label_and_deadline():
    assert providers.report_period_label('2026-03-31') == '2026一季'
    assert providers.report_period_label('2026-06-30') == '2026半年报'
    assert providers.report_period_label('2026-09-30') == '2026三季'
    assert providers.report_period_label('2026-12-31') == '2026年报'
    # 东财财务摘要用紧凑写法（20260331）也要认 ✓
    assert providers.report_period_label('20260331') == '2026一季'
    assert providers.report_period_label('乱写') == ''
    assert providers.report_period_label('') == ''
    # 法定披露截止日（年报顺延到次年 4/30）
    assert providers.report_deadline('2026-03-31') == '2026-04-30'
    assert providers.report_deadline('2026-09-30') == '2026-10-31'
    assert providers.report_deadline('2026-12-31') == '2027-04-30'


# ------------------------------------------------------------------ 披露日
def _frame(rows):
    class _F:
        def __len__(self):
            return len(rows)

        def to_dict(self, kind='records'):
            return list(rows)
    return _F()


def test_fetch_disclosure_dates_prefers_actual_then_schedule(monkeypatch):
    providers._DISCLOSURE_ROWS.clear()
    rows = {
        '2026三季': [
            {'股票代码': '600519', '实际披露': '2026-10-31',
             '首次预约': '2026-10-20'},
            {'股票代码': '000001', '实际披露': None, '首次预约': '2026-10-25'},
        ],
    }

    def fake_call(name, *args, **kwargs):
        assert name == 'stock_report_disclosure'
        return _frame(rows.get(str(kwargs.get('period') or ''), []))

    monkeypatch.setattr(providers, '_call', fake_call)
    got = providers.fetch_disclosure_dates(
        '600519', ['2026-09-30', '2026-06-30'])
    # 实际披露日（巨潮）→ 精确 ✓
    assert got['2026-09-30'] == {'date': '2026-10-31', 'estimated': False,
                                 'source': 'cninfo'}
    # 半年报在表里没这条股票 → 退回法定截止日（并标 estimated）
    assert got['2026-06-30'] == {'date': '2026-08-31', 'estimated': True,
                                 'source': 'rule'}
    # 只有「首次预约」→ 用预约日，仍标 estimated ✓
    only_schedule = providers.fetch_disclosure_dates('000001', ['2026-09-30'])
    assert only_schedule['2026-09-30'] == {
        'date': '2026-10-25', 'estimated': True, 'source': 'schedule'}


def test_fetch_disclosure_dates_survives_provider_error(monkeypatch):
    providers._DISCLOSURE_ROWS.clear()

    def boom(name, *args, **kwargs):
        raise providers.ProviderError('巨潮挂了')

    monkeypatch.setattr(providers, '_call', boom)
    got = providers.fetch_disclosure_dates('600519', ['2026-03-31'])
    assert got['2026-03-31']['source'] == 'rule'      # 网络失败也不抛错 ✓
    assert got['2026-03-31']['date'] == '2026-04-30'


# ------------------------------------------------------------------ as_of 过滤
def _payload():
    return {
        'symbol': 'SSE.600519', 'source': 'akshare',
        'periods': ['20260630', '20260331', '20251231', '20250630'],
        'disclosure': {
            '20260630': {'date': '2026-08-15', 'estimated': False,
                         'source': 'cninfo'},
            '20260331': {'date': '2026-04-25', 'estimated': False,
                         'source': 'cninfo'},
            '20251231': {'date': '2026-04-17', 'estimated': True,
                         'source': 'schedule'},
            # 20250630 故意不给披露日 → unknown
        },
        'items': [
            {'name': '营收', 'values': {'20260630': '1', '20260331': '2',
                                       '20251231': '3', '20250630': '4'}},
        ],
    }


def test_apply_as_of_keeps_only_disclosed_periods():
    out = providers.apply_as_of(_payload(), '2026-06-30')
    pit = out['pit']
    assert pit['as_of'] == '2026-06-30'
    assert pit['kept'] == ['20260331', '20251231']
    assert pit['dropped'] == ['20260630']            # 8/15 才披露 → 当时没有 ✓
    assert pit['unknown'] == ['20250630']            # 没披露日 → 不放行 ✓
    assert pit['estimated'] == ['20251231']          # 只有预约日 → 标出来
    assert out['periods'] == ['20260331', '20251231']
    assert out['items'][0]['values'] == {'20260331': '2', '20251231': '3'}
    # 原 payload 不被改（纯函数 ✓）
    assert _payload()['periods'][0] == '20260630'


def test_apply_as_of_boundary_and_empty():
    # 当天披露的算「已披露」（<=）✓
    out = providers.apply_as_of(_payload(), '2026-08-15')
    assert '20260630' in out['pit']['kept']
    # as_of 为空 → 原样返回，不加 pit ✓
    same = providers.apply_as_of(_payload(), '')
    assert 'pit' not in same and len(same['periods']) == 4


# ------------------------------------------------------------------ 串起来
def test_financials_as_of_attaches_disclosure(monkeypatch):
    monkeypatch.setattr(
        providers, 'fetch_stock_financials',
        lambda symbol, limit=8: _payload())
    monkeypatch.setattr(
        providers, 'fetch_disclosure_dates',
        lambda symbol, periods: dict(_payload()['disclosure']))
    out = providers.financials_as_of('600519', as_of='2026-03-31')
    assert out['pit']['kept'] == []                  # 3/31 那天一份财报都没有
    assert out['pit']['dropped'] == ['20260630', '20260331', '20251231']
    # 不传 as_of → 全都要，并带上 disclosure ✓
    full = providers.financials_as_of('600519')
    assert full['periods'] == _payload()['periods']
    assert 'disclosure' in full and 'pit' not in full


def test_service_financials_as_of(monkeypatch):
    monkeypatch.setattr(service, '_stock_piece',
                        lambda desk, symbol, kind, builder: _payload())
    monkeypatch.setattr(
        providers, 'fetch_disclosure_dates',
        lambda symbol, periods: dict(_payload()['disclosure']))
    out = service.financials('600519', as_of='2026-06-30')
    assert out['pit']['kept'] == ['20260331', '20251231']
    # 没有 as_of → 原样（不走巨潮 ✓）
    plain = service.financials('600519')
    assert 'pit' not in plain


def test_desk_fundamentals_tool_applies_as_of(monkeypatch):
    calls: list[str] = []

    def fake_symbol_info(symbol, desk=None):
        return {'kind': 'stock', 'symbol': symbol,
                'financials': _payload(), 'profile': {}, 'notices': {}}

    def fake_financials(symbol, as_of='', limit=8):
        calls.append(as_of)
        return providers.apply_as_of(_payload(), as_of)

    # 工具里拿的是**包属性** `_info.symbol_info` / `_info.financials`
    # （`info/__init__.py` 把它们从 service 里 import 出来了）→ 要打在包上 ✓
    from minibt.desk import info as info_pkg
    monkeypatch.setattr(info_pkg, 'symbol_info', fake_symbol_info)
    monkeypatch.setattr(info_pkg, 'financials', fake_financials)
    text = tools.call('desk_fundamentals',
                      {'action': 'financials', 'symbol': 'SSE.600519',
                       'as_of': '2026-06-30'}, desk=object())
    data = json.loads(text)
    assert calls == ['2026-06-30']
    assert data['data']['pit']['kept'] == ['20260331', '20251231']
    assert data['data']['periods'] == ['20260331', '20251231']
    # 只有 all / financials 会被 as_of 影响 ✓
    assert tools.action_allows_financials({'action': 'all'}) is True
    assert tools.action_allows_financials({'action': 'financials'}) is True
    assert tools.action_allows_financials({'action': 'profile'}) is False
    # 工具描述里要写明 as_of（模型才知道能用）✓
    spec = [item['function'] for item in tools.SPECS
            if item['function']['name'] == 'desk_fundamentals']
    assert spec and 'as_of' in spec[0]['parameters']['properties']
