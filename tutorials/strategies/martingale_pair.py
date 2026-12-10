"""马丁配对交易策略（教学版）—— 基于文章《马丁爆仓那是因为不会用马丁》

核心思想
--------
* 首次开仓看 Kalman 价差 Z-score，只在震荡环境 (`range_ok=1`) 开仓；
* 开仓后**不再按 z_score 加仓**，改用历史最大/最小价差估算潜在亏损空间；
* 潜在亏损按“两个合约各自 1 手”换算成金额，再按 max_layers 分段：
  每手浮亏到一档，就按原方向加一层；亏得越多加得越多（非倍投）；
* **马丁永不止损**：浮亏时不主动平仓，正常最多加满 max_layers；
  若实际每手浮亏超过历史每手亏空间 120%，允许再补 1 层（默认 1 手，
  只补一次），避免历史区间失效时完全没有后续应对；
* 只有整体浮盈 > 0 时，才参考潜在盈利空间 / z_score 信号离场；
* 可选：每手浮亏达到潜在亏损空间一定比例时加反向配对对冲；
* 手动模式只画指标、不下单；自动模式才调用 `set_target_size`。

手动模式
--------
参数 `auto_trade=False`（默认）→ 只把指标挂到图表上，由用户按
`z_score / max_spread / min_spread / short_entry / long_entry /
exit_line / range_ok` 手动在 desk 里交易两条腿。

自动模式
--------
参数 `auto_trade=True` → `next()` 按同一套规则自动下单。

示例
----
    # 手动看指标（加到图表，不自动交易）
    kline = LocalDatas.pp2609_60.kline
    kline.btplot()

    # 自动回测
    if __name__ == "__main__":
        Bt(auto=False).addstrategy(MartingalePairStrategy,
                                   auto_trade=True).run(isplot=False)

注意
----
* 这是**教学/研究模板**，不是保证盈利的实盘系统；
* 实盘前先用回测 / 模拟盘检查参数、滑点、手续费、隔夜和容量；
* 配对交易的两条腿必须同时有行情、能同时下单；
* 默认 `y=LocalDatas.pp2609_60`、`x=LocalDatas.l2609_60`，实盘请改成
  真实可交易合约，并在 desk 的布局里同时打开两条腿。
"""
from __future__ import annotations
import pandas as pd
import numpy as np

import os as _os
import sys as _sys

_ROOT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))
if _ROOT not in _sys.path:
    _sys.path.insert(0, _ROOT)

from minibt import *  # noqa: F401,F403


class MartingalePairGuide(BtIndicator):
    """马丁配对指标：Kalman Z-score + 马丁网格 / 风控线（不自动交易）✓

    输入必须是包含 ``y_close`` / ``x_close`` 两列的 IndFrame：

        pair = IndFrame(dict(y_close=y.close.values,
                             x_close=x.close.values))
        guide = MartingalePairGuide(pair, window=60, entry_z=2.0)

    输出线
    ------
    z_score       : Kalman 价差 Z-score
    state_mean    : 动态对冲比率 β
    spread        : 价差 y - β·x
    max_spread    : 过去 range_lookback 根的最大价差（不含当前 bar）
    min_spread    : 过去 range_lookback 根的最小价差（不含当前 bar）
    short_entry   : 做空价差的初始入场线（+entry_z）
    long_entry    : 做多价差的初始入场线（-entry_z）
    exit_line     : 盈利后回归到该 Z-score 以内可离场（显示为正值）
    range_ok      : 1 = 仍可做马丁（未突破），0 = 暂停首次开仓

    ⚠ 加仓不再看 z_score：策略用 max/min_spread 换算潜在亏损空间，
      再按每 1 手浮亏分层加仓；亏损时永不主动离场。
    """
    lines = ('z_score', 'state_mean', 'spread', 'max_spread',
             'min_spread', 'short_entry', 'long_entry', 'exit_line',
             'range_ok')
    category = 'overlap'
    overlap = False
    params = dict(
        window=60,
        state_var_init=1e-4,
        obs_var=1e-2,
        entry_z=2.0,
        exit_z=0.5,
        breakout_z=4.0,
        range_lookback=500,
    )
    isplot = dict(z_score=True, state_mean=False, spread=False,
                  max_spread=True, min_spread=True, short_entry=True,
                  long_entry=True, exit_line=True, range_ok=False)
    linestyle = dict(
        z_score=LineStyle(line_color='#2962FF', line_width=2.0),
        max_spread=LineStyle(line_color='#D50000', line_dash=LineDash.dotted),
        min_spread=LineStyle(line_color='#00C853', line_dash=LineDash.dotted),
        short_entry=LineStyle(line_color='#EF5350', line_dash=LineDash.dashed),
        long_entry=LineStyle(line_color='#26A69A', line_dash=LineDash.dashed),
        exit_line=LineStyle(line_color='#9E9E9E', line_dash=LineDash.dotted),
    )

    @staticmethod
    def _shift(a, k: int = 1) -> np.ndarray:
        a = np.asarray(a, dtype=np.float64)
        out = np.full(len(a), np.nan, dtype=np.float64)
        if 0 < k < len(a):
            out[k:] = a[:len(a) - k]
        return out

    def next(self):
        p = self.params
        window = max(2, int(p.window))
        state_var_init = float(p.state_var_init)
        obs_var = float(p.obs_var)
        y = np.asarray(self.y_close.values, dtype=np.float64)
        x = np.asarray(self.x_close.values, dtype=np.float64)
        n = min(len(y), len(x))
        y, x = y[:n], x[:n]

        # ---- Kalman 动态对冲比率 β 与价差 ----
        state_mean = np.full(n, np.nan, dtype=np.float64)
        state_var = np.full(n, np.nan, dtype=np.float64)
        spread = np.full(n, np.nan, dtype=np.float64)
        if n:
            state_mean[0] = 0.0
            state_var[0] = 1.0
            for i in range(1, n):
                pred_var = state_var[i - 1] + state_var_init
                k_gain = pred_var / (pred_var * x[i] ** 2 + obs_var)
                state_mean[i] = state_mean[i - 1] + k_gain * (
                    y[i] - state_mean[i - 1] * x[i])
                state_var[i] = (1.0 - k_gain * x[i]) * pred_var
                spread[i] = y[i] - state_mean[i] * x[i]

        s = pd.Series(spread, dtype=np.float64)
        mean = s.rolling(window, min_periods=window).mean()
        std = s.rolling(window, min_periods=window).std()
        z_score = ((s - mean) / std.replace(0.0, np.nan)).to_numpy()

        entry = float(p.entry_z)
        exit_z = float(p.exit_z)
        breakout = float(p.breakout_z)
        lookback = max(2, int(p.range_lookback))
        short_entry = np.full(n, entry, dtype=np.float64)
        long_entry = np.full(n, -entry, dtype=np.float64)
        exit_line = np.full(n, exit_z, dtype=np.float64)
        # 过去 range_lookback 根的最大 / 最小价差（shift(1) = 不含当前 bar）
        max_spread = s.rolling(
            lookback, min_periods=2).max().shift(1).to_numpy()
        min_spread = s.rolling(
            lookback, min_periods=2).min().shift(1).to_numpy()
        range_ok = np.where(np.isfinite(z_score) & (np.abs(z_score) < breakout),
                            1.0, 0.0)
        return (z_score, state_mean, spread, max_spread, min_spread,
                short_entry, long_entry, exit_line, range_ok)


class MartingalePairStrategy(Strategy):
    """马丁配对策略（参数 auto_trade=False 时只画指标，不交易）✓

    重要规则（用户 2026-11-24 明确）
    --------------------------------
    * **只在首次开仓时看交易信号**（Kalman z_score + range_ok）；
    * 之后**不再按 z_score 加仓/离场**：用历史最大/最小价差估算潜在
      亏损空间，并按“每 1 手浮亏”分段；亏到一档就按原方向加一层；
    * **马丁永不止损**：浮亏时绝不主动平仓，正常最多到 max_layers；
      历史区间外允许再补 1 层（extra_layer_ratio=1.2，仅 1 次）；
    * 只有在**整体盈利**时，才参考潜在盈利空间 / Z-score 信号离场；
    * 手数序列默认 `(1,2,3,4)`，不是 1/2/4/8 倍投。

    参数
    ----
    auto_trade: False = 手动看指标；True = 自动下单
    y / x: 两条腿（LocalDatas.xxx 或真实合约代码）
    z_window: Kalman 价差 Z-score 窗口
    entry_z: 首次开仓阈值
    exit_z: 盈利后回归到 ±exit_z 可离场
    breakout_z: 首次开仓的震荡过滤（|z| 超过它暂时不开新仓）
    max_layers: 正常马丁最大层数（永不止损，但不能无限加）
    lot_sequence: 每层主腿手数；默认 (1,2,3,4)
    range_lookback: 历史最大/最小价差回看窗口
    profit_target_ratio: 达到潜在盈利空间的比例即可离场（0~1）
    hedge_enabled: 是否允许“反向配对对冲”（默认 False，见下方说明）
    hedge_after_layers: 主仓达到几层后允许对冲
    hedge_ratio: 对冲腿 / 主腿手数比例
    hedge_at_loss_ratio: 每 1 手浮亏达到潜在亏损空间的该比例时对冲
    extra_layer_enabled: 历史区间外是否允许再补 1 层
    extra_layer_ratio: 每手浮亏达到历史每手亏空间的该比例时补层
        （默认 1.2 = 历史 1000 元，实际 1200 元）
    extra_layer_lots: 额外层的主腿手数（默认 1，避免极端行情放大）
    """
    params = dict(
        auto_trade=False,
        # y='LocalDatas.pp2609_60',
        # x='LocalDatas.l2609_60',
        y='LocalDatas.DCE_pp2701_60',
        x='LocalDatas.DCE_l2701_60',
        z_window=60,
        state_var_init=1e-4,
        obs_var=1e-2,
        entry_z=2.0,
        exit_z=0.5,
        breakout_z=4.0,
        max_layers=4,
        lot_sequence=(1, 2, 3, 4),
        range_lookback=500,
        profit_target_ratio=0.8,
        hedge_enabled=False,
        hedge_after_layers=2,
        hedge_ratio=0.5,
        hedge_at_loss_ratio=0.8,
        # 历史区间外补 1 层：历史不能代表当前行情 ✓
        extra_layer_enabled=True,
        extra_layer_ratio=1.2,
        extra_layer_lots=1,
    )

    def __init__(self):
        p = self.params
        self.data: IndFrame = self._resolve_data(p.y)
        self.data1 = self._resolve_data(p.x)
        self.data.fixed_commission = 1.0
        self.data1.fixed_commission = 1.0
        self.pair = IndFrame(dict(y_close=self.data.close.values,
                                  x_close=self.data1.close.values))
        self.guide = MartingalePairGuide(
            self.pair,
            window=int(p.z_window),
            state_var_init=float(p.state_var_init),
            obs_var=float(p.obs_var),
            entry_z=float(p.entry_z),
            exit_z=float(p.exit_z),
            breakout_z=float(p.breakout_z),
            range_lookback=int(p.range_lookback),
        )
        self._reset_state()
        # ★ 关键：`IndSeries.new` 的 setter 只对 `iscustom=True` 生效；
        #   `self.data.zeros` 默认 iscustom=False，所以之前
        #   `self.profit.new = per_lot` 实际上被静默忽略 ✗。
        #   先登记这条策略指标，再标记为自定义可写序列 ✓。
        self.profit = self.data.zeros
        self.profit.iscustom = True

    @staticmethod
    def _resolve_data(value):
        """``'LocalDatas.pp2609_60'`` → LocalDatas 对象；否则原样返回 ✓"""
        text = str(value or '')
        if text.startswith('LocalDatas.'):
            return getattr(LocalDatas, text.split('.', 1)[1]).kline
        return value

    def _reset_state(self) -> None:
        self._dir = 0                 # +1 多价差 / -1 空价差 / 0 空仓
        self._layers = 0
        self._main_y = 0
        self._main_x = 0
        self._hedge_y = 0
        self._hedge_x = 0
        self._hedge_active = False
        self._entry_spread = np.nan
        self._loss_room_money = 0.0   # 每 1 手潜在亏损空间（金额）
        self._loss_step_money = 0.0   # 分段后每一档
        self._profit_room_money = 0.0  # 每 1 手潜在盈利空间（金额）
        self._profit_target = 0.0     # 每 1 手盈利目标
        self._extra_layer_used = False  # 历史区间外的那 1 层是否已补

    def _leg_lots(self, y_lots: int) -> tuple[int, int]:
        """主腿手数 → 另一腿手数（按 β / 合约乘数）✓"""
        y_lots = max(1, int(y_lots))
        beta = float(self.guide.state_mean.new)
        if not np.isfinite(beta) or beta <= 0:
            return y_lots, 1
        y_mult = float(self.data.volume_multiple)
        x_mult = float(self.data1.volume_multiple)
        ratio = beta * (y_mult / x_mult if x_mult else 1.0)
        x_lots = max(1, int(round(y_lots * ratio)))
        return y_lots, x_lots

    def _apply(self) -> None:
        self.data.set_target_size(int(self._main_y + self._hedge_y))
        self.data1.set_target_size(int(self._main_x + self._hedge_x))

    def _close_all(self) -> None:
        self._main_y = self._main_x = 0
        self._hedge_y = self._hedge_x = 0
        self._hedge_active = False
        self._dir = 0
        self._layers = 0
        self._extra_layer_used = False
        self._apply()

    def _money_per_price(self) -> float:
        """价差每 1 个价格单位 ≈ 主腿 1 手多少钱（含 volume_multiple）✓"""
        return max(1e-9, float(self.data.volume_multiple))

    def _plan_from_entry(self, direction: int) -> None:
        """用历史最大/最小价差估算潜在亏损/盈利空间，并分段 ✓"""
        entry = float(self.guide.spread.new)
        max_s = float(self.guide.max_spread.new)
        min_s = float(self.guide.min_spread.new)
        if not np.isfinite(entry):
            return
        if not np.isfinite(max_s) or not np.isfinite(min_s) or max_s <= min_s:
            span = max(abs(entry) * 0.02,
                       float(self.data.price_tick or 0.01) * 20)
            max_s, min_s = entry + span / 2.0, entry - span / 2.0
        if direction > 0:       # 多价差：跌到 min 是亏损，涨到 max 是盈利
            loss_room = max(0.0, entry - min_s)
            profit_room = max(0.0, max_s - entry)
        else:                   # 空价差：涨到 max 是亏损，跌到 min 是盈利
            loss_room = max(0.0, max_s - entry)
            profit_room = max(0.0, entry - min_s)
        tick_value = float(self.data.price_tick or 0.01) * float(
            self.data.volume_multiple or 1.0)
        span_room = max(abs(max_s - min_s) * 0.5, 0.0)
        money = self._money_per_price()
        self._entry_spread = entry
        self._loss_room_money = max(loss_room * money,
                                    span_room * money * 0.5,
                                    tick_value * 5.0)
        self._profit_room_money = max(profit_room * money,
                                      tick_value * 5.0)
        self._loss_step_money = self._loss_room_money / max(
            1, int(self.params.max_layers))
        ratio = float(self.params.profit_target_ratio or 0.8)
        self._profit_target = self._profit_room_money * \
            min(1.0, max(0.1, ratio))
        extra_ratio = float(self.params.extra_layer_ratio or 1.2)
        extra_at = self._loss_room_money * extra_ratio
        message = (
            f'马丁计划：价差={entry:.4f} 历史[{min_s:.4f}, {max_s:.4f}] '
            f'每手亏空间={self._loss_room_money:.2f} '
            f'每档={self._loss_step_money:.2f} '
            f'每手盈目标={self._profit_target:.2f} '
            f'区间外补层={extra_at:.2f}')
        try:
            self.logger.info(message)
        except Exception:                                    # noqa: BLE001
            print(message, flush=True)

    def _open_layer(self, direction: int, y_lots: int | None = None) -> None:
        # y_lots=None → 按 lot_sequence 正常加层
        # y_lots=1    → 历史区间外的额外层，固定 1 手，避免极端行情放大
        if y_lots is None:
            seq = tuple(self.params.lot_sequence or (1, 2, 3, 4))
            idx = min(self._layers, len(seq) - 1)
            y_lots = int(seq[idx])
        y_lots, x_lots = self._leg_lots(max(1, int(y_lots)))
        if direction > 0:          # 多价差：多 y、空 x
            self._main_y += y_lots
            self._main_x -= x_lots
        else:                       # 空价差：空 y、多 x
            self._main_y -= y_lots
            self._main_x += x_lots
        self._dir = direction
        self._layers += 1
        if self._layers == 1:
            self._plan_from_entry(direction)
        self._apply()

    def _open_hedge(self) -> None:
        """反向配对降低净暴露（⚠ 净持仓账户上等价于部分平仓）

        ★ 重要：KLine/Broker 只有**净持仓**，不分别记多仓/空仓。
          例如主仓多 y 10 手，再“开”空 y 5 手，实际执行是
          **平掉 5 手多单**，会实现这 5 手的盈亏；策略里仍保留
          `_main_y=10 / _hedge_y=-5` 只是账面上的主仓 + 对冲仓。

        所以严格“只有盈利才离场”的策略应默认关闭 `hedge_enabled`：
        否则亏损时对冲会先实现一笔亏损（用户 2026-10-20 22:26 的
        -280、2026-10-23 22:39 的 -598 就是这笔部分平仓，不是手续费）。
        如果确实要“独立多空锁仓”，必须把两腿放到**不同账户**，
        当前单 KLine / 单账户回测做不到。
        """
        if (self._hedge_active or not self._dir
                or not bool(self.params.hedge_enabled)):
            return
        total_y = abs(int(self._main_y))
        y_lots = max(1, int(round(total_y * float(
            self.params.hedge_ratio or 0.5))))
        y_lots, x_lots = self._leg_lots(y_lots)
        if self._dir > 0:
            self._hedge_y = -y_lots
            self._hedge_x = x_lots
        else:
            self._hedge_y = y_lots
            self._hedge_x = -x_lots
        self._hedge_active = True
        # ★ 记录“对冲”真正的已实现盈亏：它其实是部分平仓，不是免费锁仓
        before = sum(float(getattr(data._broker, 'cum_profits', 0.0))
                     for data in (self.data, self.data1))
        self._apply()
        after = sum(float(getattr(data._broker, 'cum_profits', 0.0))
                    for data in (self.data, self.data1))
        realized = after - before
        if abs(realized) > 1e-9:
            message = (f'净仓对冲=部分平仓：已实现盈亏={realized:.2f} '
                       f'（不是独立锁仓）')
            try:
                self.logger.info(message)
            except Exception:                            # noqa: BLE001
                print(message, flush=True)

    def _float_profit(self) -> float:
        total = 0.0
        for data in (self.data, self.data1):
            try:
                total += float(data.position.float_profit or 0.0)
            except Exception:                                # noqa: BLE001
                ...
        return total

    def _round_trip_fee(self) -> float:
        """当前两条腿开仓 + 平仓的估算总手续费 ✓

        修改原因（用户 2026-11-25 反馈 #2）：
        `position.float_profit` 只算价差，不含手续费；旧版直接用
        `_float_profit()` 判断离场，就会出现“账面浮盈 10 元、扣掉开平
        手续费后实际亏钱”却离场。这里按每腿绝对持仓手数 ×
        fixed_commission × 2（开 + 平）估算。
        """
        total = 0.0
        for data, main, hedge in (
                (self.data, self._main_y, self._hedge_y),
                (self.data1, self._main_x, self._hedge_x)):
            # ★ Broker 只认净持仓：main + hedge 才是真实手数；
            #   不能用 abs(main)+abs(hedge) 重复计算对冲腿 ✓
            lots = abs(int(main) + int(hedge))
            try:
                fee = float(data.fixed_commission or 0.0)
            except Exception:                                # noqa: BLE001
                fee = 0.0
            total += lots * fee * 2.0
        return total

    def _net_profit(self) -> float:
        """价差浮盈 - 开平估算手续费 ✓"""
        return self._float_profit() - self._round_trip_fee()

    def _per_lot_profit(self) -> float:
        """**净**浮盈/浮亏 ÷ 两个合约的平均持仓手数（用户要求按各自 1 手算）✓

        修改前：
            return self._float_profit() / lots
        问题：只看价差，手续费没算 → 小盈利被当成盈利离场，实际是亏损。

        修改后：
            return self._net_profit() / lots
        这样 `next()` 里的 `if per_lot > 0` 才是真正扣费后的盈利；
        “只够手续费”的假盈利不会触发离场。
        """
        lots = max(1, int(round(
            (abs(self._main_y) + abs(self._main_x)) / 2.0)))
        return self._net_profit() / lots

    def next(self):
        # ★ 手动模式：只保留指标计算，不自动下单
        auto = bool(getattr(self, 'auto_trade',
                            self.params.get('auto_trade', False)))
        if not auto:
            return
        z = float(self.guide.z_score.new)
        if not np.isfinite(z):
            return
        p = self.params
        entry = float(p.entry_z)
        exit_z = float(p.exit_z)
        in_range = bool(float(self.guide.range_ok.new) > 0.5)

        # ---- 空仓：只有这里看交易信号 ----
        # 注意：持仓期间即使 z 再次到 ±entry_z，也不会“再开一组”；
        # 必须先满足盈利离场，把 _dir 清 0，才会重新检查首次入场。
        if not self._dir:
            # 空仓时每手收益归零（profit 线保持可读；也有利于图上观察 ✓）
            self.profit.new = 0.0
            if not in_range:
                return
            if z <= -entry:
                self._open_layer(+1)       # 多价差：多 y / 空 x
            elif z >= entry:
                self._open_layer(-1)       # 空价差：空 y / 多 x
            return

        # ---- 已持仓：亏损时永不止损，也不按信号离场 ----
        per_lot = self._per_lot_profit()
        self.profit.new = per_lot
        if per_lot > 0:
            hit_target = (self._profit_target > 0
                          and per_lot >= self._profit_target)
            signal_exit = ((self._dir > 0 and z >= -exit_z)
                           or (self._dir < 0 and z <= exit_z))
            if hit_target or signal_exit:
                self._close_all()
                return

        # ---- 亏得越多 → 按“每 1 手浮亏”分段，按原方向加仓 ----
        loss = -per_lot if per_lot < 0 else 0.0
        max_layers = max(1, int(p.max_layers))
        normal_layers_full = self._layers >= max_layers
        if not normal_layers_full and self._loss_step_money > 0:
            next_threshold = self._loss_step_money * self._layers
            if loss >= next_threshold:
                self._open_layer(self._dir)

        # ---- 历史区间外补 1 层：历史最大亏损只代表过去 ----
        # 例：历史每手最大亏损空间 1000，实际每手浮亏到 1200 时补 1 手；
        # 只补一次，手数固定 extra_layer_lots（默认 1），不是继续无限马丁。
        if (normal_layers_full and not self._extra_layer_used
                and bool(p.extra_layer_enabled)
                and self._loss_room_money > 0
                and loss >= self._loss_room_money * float(
                    p.extra_layer_ratio or 1.2)):
            self._extra_layer_used = True
            extra_lots = max(1, int(p.extra_layer_lots or 1))
            self._open_layer(self._dir, y_lots=extra_lots)
            message = (
                f'历史区间外补层：每手浮亏={loss:.2f} >= '
                f'历史每手亏空间={self._loss_room_money:.2f} × '
                f'{float(p.extra_layer_ratio or 1.2):.2f}，补 {extra_lots} 手')
            try:
                self.logger.info(message)
            except Exception:                                # noqa: BLE001
                print(message, flush=True)

        # ---- 对冲也是“亏损管理”，不是止损离场 ----
        if (bool(p.hedge_enabled) and not self._hedge_active
                and self._layers >= int(p.hedge_after_layers)
                and self._loss_room_money > 0
                and loss >= self._loss_room_money * float(
                    p.hedge_at_loss_ratio or 0.8)):
            self._open_hedge()


if __name__ == '__main__':
    # 自动回测：默认 auto_trade=False（手动看指标）；这里显式打开自动交易。
    # 修改：原来 `run(isplot=True)` 在命令行会打开图表并阻塞；文档也写的是
    # `isplot=False`。默认改为 False，跑完就退出；要看图表自己改成 True/`run()`。
    bt = Bt(auto=False)
    # bt.addTqapi(tq_auth=tq_auth('owenhellen', 'owen2553832'))
    # bt.download(["DCE.l2701", "DCE.pp2701"])
    # LocalDatas.add("./datas")
    bt.addstrategy(MartingalePairStrategy,
                   auto_trade=True).run(isplot=True)
    # bt._api.close()
