# coding: utf-8
"""IB 期货：交易所别名 + qualify 前自检 + qualify 失败时换名重试 ✓

2026-12-26（真机没法连 Gateway 时的**离线可做部分**）：
* IB 各产品的 `exchange` 并不统一：`GLOBEX`≈`CME`、`ECBOT`≈`CBOT`、软商品
  老代码 `NYBOT`、EUREX 里还有 `DTB` → `ib_contracts.EXCHANGE_ALIASES`；
* `ib_contracts.check(symbol)` **qualify 前自检**：root 不在规格表 / 月份不在
  该品种月份循环 / 用了连续合约 / 乘数为 0 → 逐条给 warning；
* `IbClient._resolve()`：期货先 `qualifyContracts`，返回空就按别名依次换 ✓
"""
from __future__ import annotations

import sys
import types

import pytest

from minibt.desk import ib_contracts, ib_feed


# ------------------------------------------------------------------ 别名表
def test_exchange_aliases():
    assert ib_contracts.exchange_candidates('ICEUS') == ['ICEUS', 'NYBOT']
    assert ib_contracts.exchange_candidates('CME') == ['CME', 'GLOBEX']
    assert ib_contracts.exchange_candidates('CBOT') == ['CBOT', 'ECBOT']
    assert ib_contracts.exchange_candidates('EUREX') == ['EUREX', 'DTB']
    assert ib_contracts.exchange_candidates('COMEX') == ['COMEX']
    # 不认识的交易所 → 自己 + SMART 兜底
    assert ib_contracts.exchange_candidates('XYZ') == ['XYZ', 'SMART']
    assert ib_contracts.exchange_candidates('') == ['SMART']
    # 大小写 / 空格不敏感
    assert ib_contracts.exchange_candidates(' iceus ') == ['ICEUS', 'NYBOT']


def test_candidates_lists_variants_per_exchange():
    variants = ib_contracts.candidates('IB.SBZ2026')       # ICE 软商品
    assert [row['exchange'] for row in variants] == ['ICEUS', 'NYBOT']
    assert {row['root'] for row in variants} == {'SB'}
    assert variants[0]['last_trade'] == '202612'
    # 解析不了的代码 → 空表（不瞎给候选）
    assert ib_contracts.candidates('IB.AAPL') == []
    assert ib_contracts.candidates('IB.') == []


# ------------------------------------------------------------------ 自检
def test_check_clean_contract_has_no_warnings():
    out = ib_contracts.check('IB.ESZ2026')
    assert out['ok'] is True and out['warnings'] == []
    assert out['exchanges'] == ['CME', 'GLOBEX']
    assert out['hint'] == '放心 qualify ✓'


def test_check_flags_unknown_root_and_bad_month():
    # root 不在规格表 → 交易所/币种是猜的
    unknown = ib_contracts.check('IB.XYZQ2027')
    assert unknown['ok'] is True
    assert any('不在规格表' in text for text in unknown['warnings'])
    # ES 的月份循环 = H M U Z → 1 月不在里面
    bad = ib_contracts.check('IB.ESF2026')
    assert any('月份循环' in text for text in bad['warnings'])
    assert '1 月' in ' '.join(bad['warnings'])


def test_check_flags_continuous_contract():
    out = ib_contracts.check('IB.ES')
    assert any('连续合约' in text for text in out['warnings'])
    # 形态不对 → ok False（带 error）
    bad = ib_contracts.check('IB.EUR.USD')
    assert bad['ok'] is False and bad['hint']


# ------------------------------------------------------------------ qualify 重试
class _FakeContract:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

    def __repr__(self) -> str:                                # pragma: no cover
        return f'Fake({self.kwargs})'


class _FakeIB:
    """假 IB：`qualifyContracts` 只认某些交易所 ✓"""

    def __init__(self, accept=('NYBOT',)):
        self.accept = set(accept)
        self.qualified: list[str] = []

    def qualifyContracts(self, contract):
        self.qualified.append(str(contract.kwargs.get('exchange')))
        if contract.kwargs.get('exchange') in self.accept:
            return [contract]
        return []


@pytest.fixture()
def fake_ib_insync(monkeypatch):
    module = types.ModuleType('ib_insync')
    module.Future = type('Future', (_FakeContract,), {})       # type: ignore
    module.ContFuture = type('ContFuture', (_FakeContract,), {})  # type: ignore
    module.Cash = type('Cash', (_FakeContract,), {})           # type: ignore
    module.Stock = type('Stock', (_FakeContract,), {})         # type: ignore
    monkeypatch.setitem(sys.modules, 'ib_insync', module)
    return module


def test_resolve_retries_with_exchange_alias(fake_ib_insync):
    client = ib_feed.IbClient()
    client._ib = _FakeIB(accept={'NYBOT'})          # 只认 NYBOT
    contract = client._resolve('IB.SBZ2026')
    assert contract.kwargs['exchange'] == 'NYBOT'   # ★ 换到别名才过 ✓
    assert client._ib.qualified == ['ICEUS', 'NYBOT']
    # 第二次走缓存（不再重复 qualify ✓）
    again = client._resolve('IB.SBZ2026')
    assert again is contract
    assert client._ib.qualified == ['ICEUS', 'NYBOT']


def test_resolve_falls_back_to_primary_when_all_aliases_fail(fake_ib_insync):
    client = ib_feed.IbClient()
    client._ib = _FakeIB(accept=())                 # 谁都不认
    contract = client._resolve('IB.ESZ2026')
    assert contract.kwargs['exchange'] == 'CME'     # 还是回首选（不抛错 ✓）
    assert client._ib.qualified == ['CME', 'GLOBEX']


def test_resolve_leaves_stocks_and_cash_alone(fake_ib_insync):
    client = ib_feed.IbClient()
    client._ib = _FakeIB(accept=())
    stock = client._resolve('IB.AAPL')
    assert getattr(stock, 'args', ()) == ('AAPL', 'SMART', 'USD')
    assert client._ib.qualified == []               # 股票不 qualify ✓
    cash = client._resolve('IB.EUR.USD')
    assert getattr(cash, 'args', ()) == ('EUR', 'USD', 'IDEALPRO')


def test_resolve_survives_missing_qualify_api(fake_ib_insync):
    """老版本 ib_insync / 假对象没有 qualifyContracts → 原样返回 ✓"""
    client = ib_feed.IbClient()
    client._ib = object()
    contract = client._resolve('IB.ESZ2026')
    assert contract.kwargs['exchange'] == 'CME'
