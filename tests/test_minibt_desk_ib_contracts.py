# coding: utf-8
"""IB 期货合约解析（`IB.ESZ2026` / `IB.ES` → 结构化合约）✓

本机没装 `ib_insync` → 用一个假的 `ib_insync` 模块验证 `_contract()` 传到
`Future(...)` / `ContFuture(...)` 上的参数对不对 ✓
"""
from __future__ import annotations

import datetime as _dt
import sys
import types

import pytest

from minibt.desk import ib_contracts, ib_feed


# ------------------------------------------------------------------ 解析
def test_parse_month_code_and_years():
    info = ib_contracts.parse('IB.ESZ2026')
    assert info['ok'] is True
    assert (info['root'], info['year'], info['month']) == ('ES', 2026, 12)
    assert info['last_trade'] == '202612'
    assert info['exchange'] == 'CME' and info['currency'] == 'USD'
    assert info['multiplier'] == 50 and info['tick'] == 0.25
    assert info['continuous'] is False and info['known'] is True
    # 2 位年 / 1 位年 → 同一个合约
    assert ib_contracts.parse('IB.ESZ26')['last_trade'] == '202612'
    assert ib_contracts.parse('IB.ESZ6')['last_trade'] == '202612'
    # 前缀可省（按合约形态直接解析）
    assert ib_contracts.parse('ESZ2026')['last_trade'] == '202612'
    # 2 位年 >= 70 → 19xx
    assert ib_contracts.parse('IB.ESZ98')['year'] == 1998
    # 3 位年 → 明确报错（不猜）
    bad = ib_contracts.parse('IB.ESZ202')
    assert bad['ok'] is False and '1 / 2 / 4 位' in bad['error']


def test_root_ending_with_month_letter_is_not_split_wrong():
    # NQ / ZS / ZC 自己就以「月份码」结尾 → root 必须整体认出来
    assert ib_contracts.parse('IB.NQZ2026')['root'] == 'NQ'
    assert ib_contracts.parse('IB.ZSZ2026')['root'] == 'ZS'
    assert ib_contracts.parse('IB.ZCZ2026')['root'] == 'ZC'
    assert ib_contracts.parse('IB.ZCZ2026')['exchange'] == 'CBOT'
    # 带数字的 root（SR3 = SOFR 3M）
    info = ib_contracts.parse('IB.SR3H2027')
    assert (info['root'], info['last_trade']) == ('SR3', '202703')


def test_continuous_contract_and_unknown_root():
    cont = ib_contracts.parse('IB.ES')
    assert cont['ok'] is True and cont['continuous'] is True
    assert cont['last_trade'] == '' and cont['month'] == 0
    assert cont['exchange'] == 'CME'
    # 表里没有的 root：写了月份就放行（known=False，交易所默认 SMART）
    unknown = ib_contracts.parse('IB.XYZQ2027')
    assert unknown['ok'] is True and unknown['known'] is False
    assert unknown['exchange'] == 'SMART' and unknown['currency'] == 'USD'
    # 既不是已知 root 也没写月份 → 不猜（股票代码走 stock 分支）
    assert ib_contracts.parse('IB.AAPL')['ok'] is False
    assert ib_contracts.parse('IB.EUR.USD')['ok'] is False
    assert ib_contracts.parse('IB.')['ok'] is False


def test_front_month_and_front_symbol():
    today = _dt.date(2026, 12, 26)
    # ES 只有季月（H M U Z）→ 2026-12 还没到期 → 就是它
    assert ib_contracts.front_month('ES', today) == (2026, 12)
    # 过了 12 月 → 2027-03
    assert ib_contracts.front_month('ES', _dt.date(2027, 1, 5)) == (2027, 3)
    assert ib_contracts.front_symbol('ES', today) == 'IB.ESZ2026'
    # CL 每月都有 → 下个月就是 2027-01
    assert ib_contracts.front_month('CL', today) == (2026, 12)
    assert ib_contracts.front_symbol('CL', _dt.date(2027, 1, 3)) \
        == 'IB.CLF2027'
    # 未知 root → None / 空串（不瞎编）
    assert ib_contracts.front_month('AAPL', today) is None
    assert ib_contracts.front_symbol('AAPL', today) == ''


def test_list_symbols_and_describe():
    today = _dt.date(2026, 12, 26)
    rows = ib_contracts.list_symbols(today)
    symbols = [row['symbol'] for row in rows]
    assert 'IB.ESZ2026' in symbols and 'IB.CLZ2026' in symbols
    assert all(row['root'] in ib_contracts.FUTURES_SPECS for row in rows)
    # 只有 popular 的会进清单
    assert 'IB.MESZ2026' in symbols
    assert 'IB.MGCZ2026' not in symbols
    everything = ib_contracts.list_symbols(today, popular_only=False)
    assert len(everything) > len(rows)
    text = ib_contracts.describe('IB.ESZ2026')
    assert '标普 500 期货' in text and '2026-12' in text and 'CME' in text
    assert '连续' in ib_contracts.describe('IB.ES')
    assert ib_contracts.describe('IB.AAPL') == 'IB.AAPL'      # 解析不了原样


# ------------------------------------------------------------------ ib_feed 接线
def test_contract_kind_and_symbol_helpers():
    assert ib_feed.contract_kind('IB.ESZ2026') == 'future'
    assert ib_feed.contract_kind('IB.ES') == 'future'
    assert ib_feed.contract_kind('IB.AAPL') == 'stock'        # 股票不受影响
    assert ib_feed.contract_kind('IB.EUR.USD') == 'cash'
    assert ib_feed.contract_kind('IB.AAPL.USD') == ''
    feed = ib_feed.IbFeed(offline=True)
    try:
        assert feed.valid_symbol('IB.ESZ2026') is True
        assert feed.valid_symbol('IB.AAPL') is True
        assert feed.valid_symbol('ESZ2026') is False          # 没 IB. 前缀
        assert '标普 500' in feed.name_of('IB.ESZ2026')
        assert feed.name_of('IB.AAPL') == 'AAPL'
        listed = feed.contracts('IB_FUT')
        assert 'IB.ESZ2026' in listed and listed == feed.contracts_local(
            'IB_FUT')
        assert feed.contracts('IB_FUT', 'NYMEX') == [
            'IB.CLZ2026', 'IB.NGZ2026']
        exchanges = [code for code, _ in feed.exchanges('IB_FUT')]
        assert 'CME' in exchanges and 'NYMEX' in exchanges
        assert feed.contracts('IB_MKT') == []                 # 股票目录不编
    finally:
        feed.close()


class _FakeContract:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

    def __repr__(self) -> str:                                # pragma: no cover
        return f'Fake{type(self).__name__}({self.args}, {self.kwargs})'


class _FakeFuture(_FakeContract):
    pass


class _FakeContFuture(_FakeContract):
    pass


class _FakeCash(_FakeContract):
    pass


class _FakeStock(_FakeContract):
    pass


@pytest.fixture()
def fake_ib_insync(monkeypatch):
    """没装 ib_insync 也能测 `_contract()` 传参 ✓"""
    module = types.ModuleType('ib_insync')
    module.Future = _FakeFuture                                 # type: ignore
    module.ContFuture = _FakeContFuture                         # type: ignore
    module.Cash = _FakeCash                                     # type: ignore
    module.Stock = _FakeStock                                   # type: ignore
    monkeypatch.setitem(sys.modules, 'ib_insync', module)
    return module


def test_contract_builds_future_with_spec(fake_ib_insync):
    client = ib_feed.IbClient()
    contract = client._contract('IB.ESZ2026')
    assert isinstance(contract, _FakeFuture)
    assert contract.kwargs == {
        'symbol': 'ES', 'lastTradeDateOrContractMonth': '202612',
        'exchange': 'CME', 'currency': 'USD', 'multiplier': '50'}
    # 连续合约 → ContFuture（不带月份）
    cont = client._contract('IB.CL')
    assert isinstance(cont, _FakeContFuture)
    assert cont.kwargs == {'symbol': 'CL', 'exchange': 'NYMEX',
                           'currency': 'USD'}
    # 股票 / 外汇现金照旧
    assert isinstance(client._contract('IB.AAPL'), _FakeStock)
    assert isinstance(client._contract('IB.EUR.USD'), _FakeCash)
    with pytest.raises(ValueError):
        client._contract('IB.AAPL.USD')
