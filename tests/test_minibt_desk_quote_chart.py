"""行情报价「图表」视图后端：pandas_ta 指标 + 可见卡片迷你图数据通道 ✓"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from minibt.desk.feeds import BaseFeed
from minibt.desk.quote_chart import (
    QuoteChartHub, get_hub, normalize_config, quote_chart_indicators,
)
from minibt.desk.commands_quote import QuoteCommands


def _frame(count: int = 120, cycle: int = 60) -> pd.DataFrame:
    index = pd.date_range(
        end=pd.Timestamp('2026-12-29 15:00', tz='Asia/Shanghai'),
        periods=count, freq=f'{cycle}min', tz='Asia/Shanghai')
    base = 100.0 + np.cumsum(np.sin(np.arange(count) / 8.0))
    return pd.DataFrame({
        'datetime': index,
        'open': base - 0.3, 'high': base + 0.5,
        'low': base - 0.6, 'close': base,
        'volume': 100.0 + np.arange(count),
    })


class _FakeFeed(BaseFeed):
    kind = 'futures'
    source_id = 'tqsdk'
    channel = 'futures'
    label = 'fake'

    def __init__(self) -> None:
        super().__init__(api=None, name='fake')
        self.frame = _frame()

    def available(self) -> bool:
        return True

    def klines(self, symbol, cycle, length=500):
        frame = self.frame.tail(int(length)).reset_index(drop=True)
        return frame


class _FakeDesk:
    def __init__(self) -> None:
        self.feeds = [_FakeFeed()]
        self.patches = []
        self._last_rows = {'DCE.pp2701': {'decimals': 0}}

    def push(self, patch) -> None:
        self.patches.append(patch)

    def push_log(self, *_args, **_kwargs) -> None:
        pass


def test_quote_chart_indicators_use_pandas_ta():
    pytest.importorskip('pandas_ta')
    import pandas_ta as pta

    frame = _frame(160)
    out = quote_chart_indicators(
        frame, ['sma20', 'ema60', 'macd', 'rsi', 'ebsw'])
    close = frame['close']
    expected_sma = pta.sma(close, length=20).tolist()
    expected_ema = pta.ema(close, length=60).tolist()
    expected_rsi = pta.rsi(close, length=14).tolist()
    expected_ebsw = pta.ebsw(close, length=40, bars=10).tolist()
    expected_macd = pta.macd(close, fast=12, slow=26, signal=9)
    assert len(out['sma20']) == len(frame)
    assert out['sma20'][0] is None
    assert out['sma20'][-1] == pytest.approx(expected_sma[-1], rel=1e-6)
    assert out['ema60'][-1] == pytest.approx(expected_ema[-1], rel=1e-6)
    assert out['rsi'][-1] == pytest.approx(expected_rsi[-1], rel=1e-6)
    assert out['ebsw'][-1] == pytest.approx(expected_ebsw[-1], rel=1e-6)
    macd_col = [c for c in expected_macd.columns if str(c).startswith('MACD_')][0]
    hist_col = [c for c in expected_macd.columns if str(c).startswith('MACDh_')][0]
    sig_col = [c for c in expected_macd.columns if str(c).startswith('MACDs_')][0]
    assert out['macd']['macd'][-1] == pytest.approx(
        expected_macd[macd_col].iloc[-1], rel=1e-6)
    assert out['macd']['signal'][-1] == pytest.approx(
        expected_macd[sig_col].iloc[-1], rel=1e-6)
    assert out['macd']['hist'][-1] == pytest.approx(
        expected_macd[hist_col].iloc[-1], rel=1e-6)
    # 未选指标不计算 ✓
    assert 'ema20' not in out and 'rsi14' not in out


def test_normalize_config_clamps_values():
    default = normalize_config({})
    assert default['length'] == 200
    cfg = normalize_config({
        'cycle': 999, 'length': 456, 'update_rate': 7,
        'indicators': ['SMA20', 'macd', 'volume', 'nope'],
    })
    assert cfg == {
        'cycle': 60, 'length': 500, 'update_rate': 0,
        'indicators': ['sma20', 'macd'],
    }


def test_hub_full_and_tail_payload():
    desk = _FakeDesk()
    hub = QuoteChartHub(desk)
    keys = ['sma20', 'macd', 'rsi', 'ebsw']
    first = hub._fetch_symbol('DCE.pp2701', 60, 100, keys, full=True)
    assert first is not None
    assert first['type'] == 'quote_chart'
    assert first['replace'] is True
    assert len(first['bars']) == 100
    assert first['decimals'] == 0
    assert set(first['indicators']) == {'sma20', 'macd', 'rsi', 'ebsw'}
    assert len(first['indicators']['macd']['signal']) == 100
    # 同一帧再次拉取：无变化不重复推送 ✓
    assert hub._fetch_symbol('DCE.pp2701', 60, 100, keys, full=False) is None
    # 只动最后一根 → 尾部增量补丁（2 根 + 指标尾值）✓
    frame = desk.feeds[0].frame
    frame.loc[frame.index[-1], 'close'] += 1.0
    tail = hub._fetch_symbol('DCE.pp2701', 60, 100, keys, full=False)
    assert tail is not None
    assert tail['replace'] is False
    assert tail['indicator_tail'] == 2
    assert len(tail['bars']) == 2
    assert len(tail['indicators']['sma20']) == 2
    assert len(tail['indicators']['macd']['macd']) == 2
    # 数据源无 K 线：宽限期内不报错，超过宽限推一次错误占位 ✓
    class _NoData(_FakeFeed):
        def klines(self, symbol, cycle, length=500):
            return None
        def ensure_klines(self, symbol, cycle, length=500, timeout=1.0):
            return None

    hub2 = QuoteChartHub(_FakeDesk())
    hub2.desk.feeds = [_NoData()]
    hub2.cache['X'] = {
        'cfg': (60, 100, ()), 'attempted': True, 'attempt_at': 1.0,
        'first_attempt_at': 0.0,
    }
    import minibt.desk.quote_chart as module
    old_grace = module.EMPTY_GRACE_SECONDS
    module.EMPTY_GRACE_SECONDS = 0.0
    try:
        err = hub2._fetch_symbol('X', 60, 100, [], full=True)
    finally:
        module.EMPTY_GRACE_SECONDS = old_grace
    assert err is not None and err.get('error')


def test_quote_chart_config_is_persisted_setting():
    from minibt.desk import user_prefs
    assert 'quote_chart_config' in user_prefs.SETTING_KEYS


def test_quote_chart_command_updates_hub_state():
    class _Dummy:
        feeds = []
        def push(self, _patch):
            pass

    dummy = _Dummy()
    QuoteCommands._on_quote_chart(dummy, {
        'active': False, 'keys': ['DCE.pp2701'],
        'cycle': 300, 'length': 300, 'update_rate': 10,
        'indicators': ['macd', 'rsi'],
    })
    hub = get_hub(dummy)
    state = hub.state()
    assert state['active'] is False
    assert state['keys'] == ['DCE.pp2701']
    assert state['cycle'] == 300 and state['length'] == 300
    assert state['update_rate'] == 10
    assert state['indicators'] == ['macd', 'rsi']
