"""β价差马丁配对策略（教学版）

与 `martingale_pair.py` 的区别
------------------------------
* 加仓不看浮亏金额，而看 **β价差**向不利方向走了多少 tick；
* 建仓时记录 `entry_spread = y - β · x`；
* β 用滚动回归动态估计，避免固定 `y - x` 在 β 漂移时误判；
* 每走 `add_ticks` 个最小变动单位，加一层（默认 1 手）；
* 加仓前比较两腿**保证金总额**：如果差异已经不小于“较小腿 1 手保证金”，
  就给保证金较小的那边加 2 手，另一边加 1 手，使两腿保证金尽量接近；
* 没有对冲仓；亏损时不平仓，只有**净浮盈（扣手续费）**且信号回归才离场。

示例
----
    # 自动回测
    Bt(auto=False).addstrategy(
        BasisMartingalePairStrategy, auto_trade=True).run(isplot=False)

注意
----
* 这是教学模板，不是稳定盈利系统；
* 默认数据 DCE.pp2701 / DCE.l2701，实盘请换成真实可交易合约；
* 这是跨品种价差，不是同一品种的现货-期货基差；
* 默认最多 6 层，避免无限马丁。
"""
from __future__ import annotations

import os as _os
import sys as _sys

import numpy as np
import pandas as pd

_ROOT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))
if _ROOT not in _sys.path:
    _sys.path.insert(0, _ROOT)

from minibt import *  # noqa: F401,F403


class BasisPairGuide(BtIndicator):
    """β价差 + 滚动 Z-score 指标（不自动交易）✓

    输入 IndFrame 需要 `y_close` / `x_close` 两列。
    输出：

    * `beta`：滚动回归 β = Cov(y, x) / Var(x)
    * `spread`：y - β · x
    * `z_score`：(spread - rolling_mean) / rolling_std
    * `short_entry` / `long_entry`：首次入场参考线
    * `exit_line`：盈利后信号回归参考线
    * `range_ok`：1 = 未突破，可首次开仓
    """

    lines = ('beta', 'spread', 'z_score', 'short_entry', 'long_entry',
             'exit_line', 'range_ok')
    # category = 'overlap'
    overlap = False
    params = dict(
        beta_window=480,
        window=60,
        entry_z=2.0,
        exit_z=0.5,
        breakout_z=4.0,
    )
    isplot = dict(beta=False, spread=True, z_score=True, short_entry=True,
                  long_entry=True, exit_line=True, range_ok=False)
    linestyle = dict(
        beta=LineStyle(line_color='#9C27B0', line_width=1.0),
        spread=LineStyle(line_color='#FF9800', line_width=1.5),
        z_score=LineStyle(line_color='#2962FF', line_width=2.0),
        short_entry=LineStyle(line_color='#EF5350', line_dash=LineDash.dashed),
        long_entry=LineStyle(line_color='#26A69A', line_dash=LineDash.dashed),
        exit_line=LineStyle(line_color='#9E9E9E', line_dash=LineDash.dotted),
    )

    def next(self):
        p = self.params
        window = max(2, int(p.window))
        beta_window = max(2, int(p.beta_window))
        y = np.asarray(self.y_close.values, dtype=np.float64)
        x = np.asarray(self.x_close.values, dtype=np.float64)
        n = min(len(y), len(x))
        y, x = y[:n], x[:n]

        # 动态 β：用**收益率**滚动 Cov / Var，避免直接用价格水平做
        # 短窗口回归时被趋势 / 非平稳性带偏。beta_window 足够前保持
        # NaN（不交易），防止刚开盘用 120 根数据算出一个 0.6 的假 β。
        ly = pd.Series(np.log(y), dtype=np.float64)
        lx = pd.Series(np.log(x), dtype=np.float64)
        ry = ly.diff()
        rx = lx.diff()
        cov = ry.rolling(beta_window, min_periods=beta_window).cov(rx)
        var = rx.rolling(beta_window, min_periods=beta_window).var()
        beta_series = (cov / var.replace(0.0, np.nan))
        beta_series = beta_series.replace([np.inf, -np.inf], np.nan)
        beta_series = beta_series.where(beta_series > 0.0).ffill()
        beta = beta_series.to_numpy(dtype=np.float64)

        spread = y - beta * x
        s = pd.Series(spread, dtype=np.float64)
        mean = s.rolling(window, min_periods=window).mean()
        std = s.rolling(window, min_periods=window).std()
        z = ((s - mean) / std.replace(0.0, np.nan)).to_numpy()

        entry = float(p.entry_z)
        exit_z = float(p.exit_z)
        breakout = float(p.breakout_z)
        short_entry = np.full(n, entry, dtype=np.float64)
        long_entry = np.full(n, -entry, dtype=np.float64)
        exit_line = np.full(n, exit_z, dtype=np.float64)
        range_ok = np.where(
            np.isfinite(z) & (np.abs(z) < breakout), 1.0, 0.0)
        return beta, spread, z, short_entry, long_entry, exit_line, range_ok


class BasisMartingalePairStrategy(Strategy):
    """β价差 tick 加仓 + 保证金差异配平的马丁配对策略 ✓

    参数
    ----
    auto_trade: False = 只画指标；True = 自动交易
    y / x: 两条腿
    beta_window: 动态 β 的滚动窗口
    z_window: β价差 Z-score 窗口
    entry_z / exit_z / breakout_z: 首次入场、盈利离场、震荡过滤
    add_ticks: β价差每向不利方向走多少个最小变动单位加一层
    spread_tick: β价差 1 tick 的大小；默认 1.0（数据缺 price_tick 时也可用）
    max_layers: 最大层数（包含首次建仓，默认 6）
    add_lots: 正常每层每腿手数（默认 1）
    margin_catchup_lots: 保证金落后腿的补脚手数（默认 2）
    """

    params = dict(
        auto_trade=False,
        y='LocalDatas.DCE_pp2701_60',
        x='LocalDatas.DCE_l2701_60',
        beta_window=480,
        z_window=60,
        entry_z=2.0,
        exit_z=0.5,
        breakout_z=4.0,
        add_ticks=20,
        spread_tick=1.0,
        max_layers=6,
        add_lots=1,
        margin_catchup_lots=2,
    )

    def __init__(self):
        p = self.params
        self.data = self.get_kline(self._resolve_data(p.y), height=500)
        self.data1 = self.get_kline(self._resolve_data(p.x), height=500)
        self.data.fixed_commission = 1.0
        self.data1.fixed_commission = 1.0
        self.pair = IndFrame(dict(y_close=self.data.close.values,
                                  x_close=self.data1.close.values))
        self.guide = BasisPairGuide(
            self.pair,
            beta_window=int(p.beta_window),
            window=int(p.z_window),
            entry_z=float(p.entry_z),
            exit_z=float(p.exit_z),
            breakout_z=float(p.breakout_z),
        )
        self._reset_state()
        # `IndSeries.new` 只有 iscustom=True 才可写 ✓
        self.profit = self.data.zeros
        self.profit.iscustom = True

    @staticmethod
    def _resolve_data(value):
        text = str(value or '')
        if text.startswith('LocalDatas.'):
            # ⚠ 返回 DataString（str 子类），不是 `.kline`：
            #   `get_kline()` 接收名字 / DataFrame，KLine 会在内部布尔判断时报
            #   `The truth value of a KLine is ambiguous` ✗
            return getattr(LocalDatas, text.split('.', 1)[1])
        return value

    def _reset_state(self) -> None:
        self._dir = 0
        self._layers = 0
        self._main_y = 0
        self._main_x = 0
        self._entry_spread = np.nan
        self._entry_beta = np.nan

    def _apply(self) -> None:
        self.data.set_target_size(int(self._main_y))
        self.data1.set_target_size(int(self._main_x))

    def _close_all(self) -> None:
        self._main_y = self._main_x = 0
        self._dir = 0
        self._layers = 0
        self._entry_spread = np.nan
        self._entry_beta = np.nan
        self._apply()

    def _spread_tick(self) -> float:
        """β价差 1 tick 的大小

        ★ 默认用显式 `spread_tick=1.0`：用户数据 CSV 经常没带
        `price_tick` 字段，KLine 会退回 0.01；如果直接读 data.price_tick，
        阈值会从 20 变成 0.2，导致每根 K 线都加仓 ✗。
        只有 `spread_tick<=0` 时才自动读两腿 tick（取较小值）。
        """
        try:
            fixed = float(self.params.spread_tick or 0.0)
        except (TypeError, ValueError):
            fixed = 0.0
        if np.isfinite(fixed) and fixed > 0:
            return fixed
        ticks = []
        for data in (self.data, self.data1):
            try:
                tick = abs(float(data.price_tick or 0.0))
            except (TypeError, ValueError):
                tick = 0.0
            if np.isfinite(tick) and tick > 0:
                ticks.append(tick)
        return min(ticks) if ticks else 1.0

    @staticmethod
    def _margin_per_lot(data) -> float:
        """每手保证金（优先 KLine.margin，缺失时按价格 × 保证金率 × 乘数）"""
        try:
            margin = float(data.margin or 0.0)
        except (TypeError, ValueError):
            margin = 0.0
        if np.isfinite(margin) and margin > 0:
            return margin
        try:
            price = float(data.close.new)
            rate = float(data.margin_rate or 0.08)
            multiple = float(data.volume_multiple or 1.0)
        except (TypeError, ValueError):
            return 0.0
        if not np.isfinite(price) or price <= 0:
            return 0.0
        if not np.isfinite(rate) or rate <= 0:
            rate = 0.08
        if not np.isfinite(multiple) or multiple <= 0:
            multiple = 1.0
        return price * rate * multiple

    def _add_lots(self) -> tuple[int, int, float, float]:
        """下一次加仓手数（按两腿总保证金差异自动把落后腿补到 2 手）✓"""
        base = max(1, int(self.params.add_lots or 1))
        catchup = max(base, int(self.params.margin_catchup_lots or 2))
        y_lots = x_lots = base
        my = abs(int(self._main_y)) * self._margin_per_lot(self.data)
        mx = abs(int(self._main_x)) * self._margin_per_lot(self.data1)
        diff = abs(my - mx)
        threshold = min(
            self._margin_per_lot(self.data),
            self._margin_per_lot(self.data1))
        if threshold > 0 and diff >= threshold:
            if my < mx:
                y_lots = catchup
            else:
                x_lots = catchup
        return y_lots, x_lots, diff, threshold

    def _open_pair(self, direction: int, y_lots: int = 1,
                   x_lots: int = 1) -> None:
        y_lots = max(1, int(y_lots))
        x_lots = max(1, int(x_lots))
        if direction > 0:          # 多价差：多 y / 空 x
            self._main_y += y_lots
            self._main_x -= x_lots
        else:                       # 空价差：空 y / 多 x
            self._main_y -= y_lots
            self._main_x += x_lots
        self._dir = direction
        self._layers += 1
        if self._layers == 1:
            self._entry_spread = float(self.guide.spread.new)
            self._entry_beta = float(self.guide.beta.new)
        self._apply()

    def _float_profit(self) -> float:
        total = 0.0
        for data in (self.data, self.data1):
            try:
                total += float(data.position.float_profit or 0.0)
            except Exception:                                # noqa: BLE001
                ...
        return total

    def _round_trip_fee(self) -> float:
        total = 0.0
        for data, lots in (
                (self.data, abs(int(self._main_y))),
                (self.data1, abs(int(self._main_x)))):
            try:
                fee = float(data.fixed_commission or 0.0)
            except (TypeError, ValueError):
                fee = 0.0
            total += lots * fee * 2.0       # 开 + 平
        return total

    def _net_profit(self) -> float:
        return self._float_profit() - self._round_trip_fee()

    def _per_lot_profit(self) -> float:
        lots = max(1, int(round(
            (abs(self._main_y) + abs(self._main_x)) / 2.0)))
        return self._net_profit() / lots

    def next(self):
        auto = bool(getattr(self, 'auto_trade',
                            self.params.get('auto_trade', False)))
        if not auto:
            return
        z = float(self.guide.z_score.new)
        spread = float(self.guide.spread.new)
        if not np.isfinite(z) or not np.isfinite(spread):
            return
        p = self.params
        entry = float(p.entry_z)
        exit_z = float(p.exit_z)
        in_range = bool(float(self.guide.range_ok.new) > 0.5)

        # ---- 空仓：看信号首次开仓，两腿各 1 手 ----
        if not self._dir:
            self.profit.new = 0.0
            if not in_range:
                return
            if z <= -entry:
                self._open_pair(+1, 1, 1)
            elif z >= entry:
                self._open_pair(-1, 1, 1)
            return

        # ---- 只有净浮盈才考虑信号离场 ----
        per_lot = self._per_lot_profit()
        self.profit.new = per_lot
        if per_lot > 0:
            signal_exit = ((self._dir > 0 and z >= -exit_z)
                           or (self._dir < 0 and z <= exit_z))
            if signal_exit:
                self._close_all()
                return

        # ---- β价差向不利方向走 add_ticks × 层数 → 加一层 ----
        entry_spread = float(self._entry_spread)
        entry_beta = float(self._entry_beta)
        if not np.isfinite(entry_spread) or not np.isfinite(entry_beta):
            return
        # ★ 加仓用**开仓时的 β**重算当前价差：如果直接用每根 bar 的
        #   动态 β，β 从 0.86 漂到 0.95 时 spread 会自己“掉”几百点，
        #   看起来像有利/不利行情，实际上价格没动 → 会误加仓 ✗。
        #   β 只用于指标信号；持仓的加仓基准固定为开仓 β。
        try:
            y_now = float(self.data.close.new)
            x_now = float(self.data1.close.new)
            held_spread = y_now - entry_beta * x_now
        except (TypeError, ValueError):
            return
        adverse = (entry_spread - held_spread) if self._dir > 0 else (
            held_spread - entry_spread)
        max_layers = max(1, int(p.max_layers))
        if self._layers >= max_layers:
            return
        threshold = self._spread_tick() * max(1.0, float(p.add_ticks)) * \
            self._layers
        if adverse + 1e-12 >= threshold:
            y_lots, x_lots, diff, min_margin = self._add_lots()
            self._open_pair(self._dir, y_lots, x_lots)
            message = (
                f'价差加仓：第{self._layers}层 持仓价差={held_spread:.4f} '
                f'不利={adverse:.4f} 阈值={threshold:.4f} '
                f'手数 y={y_lots}/x={x_lots} '
                f'保证金差={diff:.2f} (1手较小={min_margin:.2f})')
            try:
                self.logger.info(message)
            except Exception:                                # noqa: BLE001
                print(message, flush=True)


if __name__ == '__main__':
    # 命令行回测：`isplot=False` 跑完退出；要看图改成 True/`run()`
    Bt(auto=False).addstrategy(
        BasisMartingalePairStrategy, auto_trade=True).run(isplot=True)
