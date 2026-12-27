"""随机 K 线生成（从 StrategyBase.kline_random 拆出，保持可复现与接口不变 ✓）。"""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd


def kline_random(self, *,
                 symbol: str = "symbol",
                 duration_seconds: int = 60,
                 data_length: int | None = 1000,
                 price_tick: float = 1e-2,
                 volume_multiple: float = 1.,
                 base_price: float = 100.0,
                 base_volume: float = 1000.0,
                 volatility: float = 0.02,
                 seed: int | None = 42):
    rng = np.random.default_rng(seed)
    count = max(1, int(data_length or 1000))
    # 波动率按「时间的平方根」缩放（1 分钟比 1 小时的波动小得多 ✓）
    step = volatility * np.sqrt(duration_seconds / 3600.0)

    # ---- 1. 趋势段：随机长度 + 随机方向，段内漂移恒定 ----
    drift = np.zeros(count)
    index = 0
    while index < count:
        length = int(rng.integers(20, 60))
        direction = 0.0
        if rng.random() < 0.45:                    # 45% 的段是趋势段
            direction = (float(rng.choice([-1.0, 1.0]))
                         * rng.uniform(0.3, 1.0))
        drift[index:index + length] = direction
        index += length

    # ---- 2. 收盘价：对数收益 = 漂移 + 噪声（2% 概率跳一下 ✓）----
    shocks = rng.normal(0.0, step, count)
    jumps = rng.random(count) < 0.02
    if jumps.any():
        shocks[jumps] *= rng.uniform(2.0, 3.5, int(jumps.sum()))
    levels = np.cumsum(drift * step * 0.3 + shocks)
    # ★ 限制总波动幅度（|对数偏移| ≤ 0.7 ≈ 0.5x~2x 区间）：
    #   否则长趋势段会复利到离谱的价格（实测 200 根日线上涨 19 倍 ✗）
    peak = float(np.max(np.abs(levels))) or 1.0
    if peak > 0.7:
        levels *= 0.7 / peak
    close = base_price * np.exp(levels)

    # ---- 3. 开 / 高 / 低：开盘跳空 + 上下影线 ----
    prev_close = np.concatenate(([base_price], close[:-1]))
    open_ = prev_close * (1.0 + rng.normal(0.0, step * 0.2, count))
    body_high = np.maximum(open_, close)
    body_low = np.minimum(open_, close)
    shadow = np.abs(close - open_) * rng.uniform(0.2, 1.2, count)
    high = body_high + shadow * rng.uniform(0.3, 1.0, count)
    low = np.maximum(body_low - shadow * rng.uniform(0.3, 1.0, count),
                     price_tick)

    # ---- 4. 成交量：实体越大越活跃，再加随机扰动 ----
    move = np.abs(close - open_) / np.maximum(open_, price_tick)
    volume = np.maximum(
        base_volume * (1.0 + move * 15.0) * rng.uniform(0.7, 1.3, count),
        1.0)

    # ---- 5. 时间轴：从「现在」往前推（与旧版一致 ✓）----
    end = datetime.now().replace(microsecond=0)
    times = pd.date_range(end=end, periods=count,
                          freq=f'{int(duration_seconds)}s')
    data = pd.DataFrame({
        'datetime': times,
        'open': open_.round(4),
        'high': np.maximum(high, body_high).round(4),
        'low': np.minimum(low, body_low).round(4),
        'close': close.round(4),
        'volume': volume.astype('int64'),
    })
    data['symbol'] = symbol
    data['duration'] = duration_seconds
    data['price_tick'] = price_tick
    data['volume_multiple'] = volume_multiple
    return self.kline_from_dataframe(data)
