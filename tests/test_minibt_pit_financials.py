# coding: utf-8
"""`minibt.pit` —— point-in-time 统一入口（行情切帧 + 基本面披露日）✓

2026-12-26：
* `pit.financials(symbol)` = **PIT 财务摘要**（`as_of` 自动 = 当前 bar 的日期）；
* 回测里 `Bt` 在策略循环开始处 `pit.bind(策略)`（线程本地，每 bar 零开销），
  `next()` 里直接调就行，不会看到「当时还没披露」的财报 ✓；
* 不在回测里又不给 `as_of` → **不过滤**，但会带 `pit_warning`（不默默当已做 PIT）；
* 行情那套 `as_of_frame / frame_time_bounds / assert_no_future` 从
  `minibt.data.pit` 一起 re-export → `minibt.pit` 是唯一入口 ✓
"""
from __future__ import annotations

import datetime as dt
import pathlib

import pytest

import minibt
from minibt import pit
from minibt.data import pit as data_pit
from minibt.desk.info import providers

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE_CSV = ROOT / 'minibt' / 'data' / 'test' / 'l2609_60.csv'


# ------------------------------------------------------------------ 基础
def test_pit_is_lazy_submodule_and_reexports_frame_helpers():
    assert minibt.pit is pit
    for name in ('as_of_frame', 'frame_time_bounds', 'assert_no_future'):
        assert getattr(pit, name) is getattr(data_pit, name)


def test_day_of_handles_many_shapes():
    assert pit.day_of('2026-06-30') == '2026-06-30'
    assert pit.day_of('2026-06-30T00:00:00.000000000') == '2026-06-30'
    assert pit.day_of(dt.datetime(2026, 6, 30, 9, 30)) == '2026-06-30'
    assert pit.day_of(dt.date(2026, 6, 30)) == '2026-06-30'
    # 数值时间（秒）→ 本地日期
    stamp = dt.datetime(2026, 6, 30, 12, 0).timestamp()
    assert pit.day_of(stamp) == '2026-06-30'
    for bad in ('', '乱写', None, 'nan', float('nan')):
        assert pit.day_of(bad) == '', bad


def test_clock_and_bind():
    pit.unbind()
    assert pit.active() is None and pit.clock() == ''

    class _Stub:
        def _pit_now(self):
            return '2026-04-20'

    pit.bind(_Stub())
    assert pit.clock() == '2026-04-20'
    pit.unbind()
    assert pit.clock() == ''


def test_clock_is_thread_local():
    import threading
    pit.unbind()

    class _Stub:
        def _pit_now(self):
            return '2026-04-20'

    other: dict = {}

    def work():
        other['before'] = pit.clock()
        pit.bind(_Stub())
        other['after'] = pit.clock()

    pit.bind(object())                     # 主线程绑一个「没有 _pit_now」的
    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    assert other == {'before': '', 'after': '2026-04-20'}
    assert pit.clock() == ''               # 主线程不受影响 ✓
    pit.unbind()


# ------------------------------------------------------------------ 财务
def test_financials_uses_explicit_as_of(monkeypatch):
    seen: list[dict] = []

    def fake(symbol, as_of='', limit=8):
        seen.append({'symbol': symbol, 'as_of': as_of, 'limit': limit})
        return {'symbol': symbol, 'periods': ['20260331'], 'items': []}

    monkeypatch.setattr(providers, 'financials_as_of', fake)
    out = pit.financials('SSE.600519', as_of='2026-06-30', limit=4)
    assert seen == [{'symbol': 'SSE.600519', 'as_of': '2026-06-30',
                     'limit': 4}]
    assert 'pit_warning' not in out


def test_financials_uses_clock_when_bound(monkeypatch):
    seen: list[dict] = []
    monkeypatch.setattr(
        providers, 'financials_as_of',
        lambda symbol, as_of='', limit=8: seen.append(as_of) or {})

    class _Stub:
        def _pit_now(self):
            return '2026-04-20'

    pit.bind(_Stub())
    try:
        pit.financials('SSE.600519')
    finally:
        pit.unbind()
    assert seen == ['2026-04-20']          # 用了回测时钟 ✓


def test_financials_without_clock_warns_but_does_not_filter(monkeypatch):
    seen: list[dict] = []

    def fake(symbol, as_of='', limit=8):
        seen.append(as_of)
        return {'symbol': symbol, 'periods': ['20260630'], 'items': []}

    monkeypatch.setattr(providers, 'financials_as_of', fake)
    pit.unbind()
    out = pit.financials('SSE.600519')
    assert seen == ['']                    # 不过滤
    assert 'point-in-time' in out['pit_warning']
    # 显式给 as_of → 就不会有 warning ✓
    assert 'pit_warning' not in pit.financials('SSE.600519',
                                               as_of='2026-01-05')


def test_disclosure_uses_financial_periods(monkeypatch):
    asked: list[list[str]] = []
    monkeypatch.setattr(
        providers, 'fetch_stock_financials',
        lambda symbol, limit=8: {'symbol': symbol,
                                 'periods': ['20260630', '20260331']})
    monkeypatch.setattr(
        providers, 'fetch_disclosure_dates',
        lambda symbol, periods: asked.append(list(periods)) or {
            '20260630': {'date': '2026-08-15', 'estimated': False,
                         'source': 'cninfo'}})
    out = pit.disclosure('600519')
    assert asked == [['20260630', '20260331']]
    assert out['20260630']['date'] == '2026-08-15'
    # 直接给 periods → 不去查财务摘要 ✓
    pit.disclosure('600519', periods=['20251231'])
    assert asked[-1] == ['20251231']


# ------------------------------------------------------------------ 回测联动
@pytest.mark.skipif(not BASE_CSV.exists(), reason='缺少包内测试 CSV')
def test_backtest_binds_pit_clock_to_bar_date(monkeypatch):
    from minibt import Bt, Config, Strategy

    captured: list[dict] = []

    def fake(symbol, as_of='', limit=8):
        captured.append({'symbol': symbol, 'as_of': as_of})
        return {'symbol': symbol, 'periods': [], 'items': [], 'pit':
                {'as_of': as_of}}

    monkeypatch.setattr(providers, 'financials_as_of', fake)
    seen: dict = {}

    class Probe(Strategy):
        # 显式独立 Config：避免其他用例修改共享默认 Config 影响回测长度 / 触发 ✓
        config = Config(islog=False, min_start_length=0, on_close=False)

        def __init__(self):
            self.data = self.get_kline(str(BASE_CSV))

        def next(self):
            index = int(self.data.btindex)
            if index == 120:
                seen['bar'] = str(self.data.datetime[index])[:10]
                seen['clock'] = pit.clock()
                self.pit_financials('SSE.600519')          # 策略内 helper ✓
                pit.financials('SSE.600519')               # 模块级调用 ✓
            if index == 200:
                seen['bar2'] = str(self.data.datetime[index])[:10]
                seen['clock2'] = pit.clock()

    Bt(auto=False).addstrategy(Probe).run(isplot=False)

    assert seen['clock'] == seen['bar']            # ★ 时钟 = 当前 bar 日期 ✓
    assert seen['clock2'] == seen['bar2']          # 下一根也跟着走 ✓
    assert [row['as_of'] for row in captured] == [seen['bar'], seen['bar']]
    assert {row['symbol'] for row in captured} == {'SSE.600519'}
    # 回测跑完不再绑着（别让后面的代码误用旧时钟）
    assert pit.active() is None or pit.clock() == ''
