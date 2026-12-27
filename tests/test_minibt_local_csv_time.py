"""本地 CSV 里存的是**纳秒**时间戳时，回测要能正常跑（用户 2026-11-26）。

场景（因子评估自动生成的策略，`Generated_factor.py`）：

    ValueError: 无法转换时间值: 1.79203416e+18 (类型: <class 'float'>)
    交易笔数 0 / 收益 0 / 夏普 0 …

根因：`~/.minibt/datas/*.csv` 的 `datetime` 列是**纳秒** epoch（`1.7e18` 量级），
而 `StrategyBase.__check_and_add_fileds()` 的逐元素兜底
`_safe_time_conversion()` 里写的是「>1e10 就当**毫秒**」→ 纳秒被当毫秒 →
`OutOfBoundsDatetime` → 整个回测在取第一根 K 线时就抛异常 ✗。

现在：秒 / 毫秒 / 微秒 / **纳秒** 都按量级识别（`_numeric_time_unit()`），
并且数值列**整体向量化**转换（不再逐元素 apply，10 万行也不慢 ✓）。
换算口径 = `minibt.other.time_to_datetime`（**本地时间、naive**）——
和 `LocalDatas.X.kline` / 因子评估页看到的时间一致（同一份 CSV 不能一边
11:16、一边 03:16 ✗）。字符串 / datetime 列一个字节都不动 ✓。
"""
from __future__ import annotations

import pathlib
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from minibt import Bt, Strategy
from minibt.strategy.base import (StrategyBase, _numeric_time_unit,
                                 _numeric_to_datetime)

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE_CSV = ROOT / 'minibt' / 'data' / 'test' / 'l2609_60.csv'

#: 包内样例的第一根：`1776683100000000000` ns ✓
FIRST_NS = 1776683100000000000
#: 期望值 = 同一瞬间在**本地时区**的 naive 时间（与 `time_to_datetime` 一致 ✓）
FIRST_LOCAL = (
    pd.Timestamp(FIRST_NS, unit='ns', tz='UTC')
    .tz_convert(datetime.now().astimezone().tzinfo)
    .tz_localize(None)
)


def _budget():
    obj = StrategyBase.__new__(StrategyBase)
    obj._btklinedataset = type('K', (), {'num': 0})()
    return obj


def _raw(values) -> pd.DataFrame:
    """只给最小必需列（datetime + OHLCV）✓"""
    rows = len(values)
    return pd.DataFrame({
        'datetime': values,
        'open': [1.0] * rows, 'high': [1.0] * rows,
        'low': [1.0] * rows, 'close': [1.0] * rows,
        'volume': [1.0] * rows,
    })


def test_numeric_time_unit_by_magnitude():
    assert _numeric_time_unit(1776683100) == 's'
    assert _numeric_time_unit(1776683100000) == 'ms'
    assert _numeric_time_unit(1776683100000000) == 'us'
    assert _numeric_time_unit(1.79203416e18) == 'ns'      # 用户报错的那个值
    assert _numeric_time_unit(0) == 's'
    assert _numeric_time_unit(None) == 's'


@pytest.mark.parametrize('values', [
    [FIRST_NS, FIRST_NS + 60 * 10 ** 9],                  # 纳秒（本地 CSV ✓）
    [FIRST_NS // 10 ** 3, FIRST_NS // 10 ** 3 + 60 * 10 ** 6],   # 微秒
    [FIRST_NS // 10 ** 6, FIRST_NS // 10 ** 6 + 60 * 1000],      # 毫秒
    [FIRST_NS // 10 ** 9, FIRST_NS // 10 ** 9 + 60],             # 秒
    [float(FIRST_NS), float(FIRST_NS) + 6e10],            # 浮点纳秒（报错原值）
])
def test_check_and_add_fileds_accepts_every_numeric_unit(values):
    data = _budget()._StrategyBase__check_and_add_fileds(_raw(values))
    assert pd.api.types.is_datetime64_any_dtype(data['datetime'])
    assert data['datetime'].iloc[0] == FIRST_LOCAL
    assert data['datetime'].iloc[1] == FIRST_LOCAL + pd.Timedelta(minutes=1)
    assert int(data['duration'].iloc[0]) == 60


def test_safe_time_conversion_handles_nanoseconds():
    """逐元素兜底也不能再抛 `无法转换时间值` ✓"""
    obj = _budget()
    for value in (FIRST_NS, float(FIRST_NS), FIRST_NS // 10 ** 6):
        assert StrategyBase._safe_time_conversion(obj, value) == FIRST_LOCAL


def test_numeric_matches_localdatas_convention():
    """数值纳秒 → 和 ``LocalDatas.X.kline`` 看到的时间**完全一致** ✓

    同一份 CSV（tutorials 里的 `DCE_l2701_60`，真 UTC 纳秒）：
    因子页显示 11:16，回测里也必须是 11:16（不能差 8 小时 ✗）。
    """
    csv = ROOT / 'tutorials' / 'strategies' / 'datas' / 'DCE_l2701_60.csv'
    if not csv.exists():
        pytest.skip('缺少 tutorials/strategies/datas/DCE_l2701_60.csv')
    frame = pd.read_csv(csv)
    ns = pd.to_numeric(frame['datetime'])
    converted = _numeric_to_datetime(ns)
    obj = _budget()
    data = obj._StrategyBase__check_and_add_fileds(frame.copy())
    assert data['datetime'].iloc[0] == converted.iloc[0]
    assert pd.api.types.is_datetime64_any_dtype(data['datetime'])
    # 交易时段（DCE：09:00–11:30 / 13:30–15:00 / 21:00–23:00）✓
    hours = {stamp.hour for stamp in data['datetime'].head(5000)}
    assert hours <= {9, 10, 11, 13, 14, 21, 22}, sorted(hours)


# ---------------------------------------------------------------- 端到端
@pytest.mark.skipif(not BASE_CSV.exists(), reason='缺少包内测试 CSV')
def test_backtest_runs_with_ns_datetime_csv(tmp_path):
    """真的跑一遍 `Bt.run()`：以前这里第一根 K 线就抛 ValueError ✓"""
    frame = pd.read_csv(BASE_CSV)
    frame['datetime'] = pd.to_datetime(frame['datetime']).astype('int64')
    path = tmp_path / 'ns_data.csv'
    frame.to_csv(path, index=False)

    seen: dict[str, object] = {}

    class Mini(Strategy):
        def __init__(self):
            self.data = self.get_kline(str(path))
            seen['first'] = self.data.datetime[0]
            seen['dtype'] = self.data.datetime.dtype

        def next(self):
            index = int(self.data.btindex)
            if index == 100:
                self.data.buy()
            elif index == 150:
                self.data.sell()
            seen['bars'] = index

    Bt(auto=False).addstrategy(Mini).run(isplot=False)

    assert pd.Timestamp(seen['first']) == FIRST_LOCAL
    assert str(seen['dtype']) == 'datetime64[ns]'
    assert int(seen['bars']) > 200, seen
    assert np.isfinite(float(frame['close'].iloc[0]))


def test_helpers_datetime64_not_shifted_by_timezone():
    """KLine / 策略指标线：naive datetime64 不能再走 UTC→本地时区（+8h）✓

    否则策略指标线比本地 CSV K 线晚 8 小时 → 图上出现时间缺口 / 线错位。
    """
    from minibt.indicators.helpers import _fast_time_to_datetime
    series = pd.Series(pd.to_datetime(['2025-04-02 11:15:00']))
    out = _fast_time_to_datetime(series)
    assert str(out.iloc[0]) == '2025-04-02 11:15:00'
