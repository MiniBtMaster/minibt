"""仓位管理环境（``minibt.lab.rl_env``）

RL 在 minibt 里的定位：**仓位 / 执行**，不猜方向（与 qlib 的 RL 场景一致）。
这是一个单标的、bar 级的 gym 环境：

```text
状态 = 最近 window 根特征 + 当前仓位 + 当前回撤
动作 = 目标仓位档位（0 / 0.5 / 1.0，可配置；可含负仓位）
奖励 = 净收益 − 换手惩罚 − 回撤惩罚
```

```python
from minibt import lab
from minibt.lab import rl_env

panel = lab.Panel.from_local({'pp2701': 'DCE_pp2701_60',
                              'l2701': 'DCE_l2701_60'})
env = rl_env.PositionEnv.from_panel(panel, instrument='pp2701')

# 规则基线（先有对照，再上 RL）
flat = rl_env.evaluate_policy(env, rl_env.FlatPolicy())
hold = rl_env.evaluate_policy(env, rl_env.BuyAndHoldPolicy())
signal = lab.expr.evaluate('CSRank(Ref($close, 20) / $close - 1)', panel)
threshold = rl_env.evaluate_policy(
    env, rl_env.SignalPolicy(signal['pp2701'], threshold=0.5))

# elegantrl：用 `as_elegantrl(env)` 得到 4 元组接口的包装
wrapped = rl_env.as_elegantrl(env)
```

注意事项：

* 环境只吃**因果特征**（默认用过去 window 的滚动 z-score，不偷看未来）；
* 奖励含成本，训练出来的仓位不会靠高频换手刷分；
* 这是研究环境，不参与实盘撮合（实盘走 ``Bt`` / desk）。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .metrics import max_drawdown, sharpe_ratio

__all__ = ['PositionEnvConfig', 'PositionEnv', 'evaluate_policy',
           'as_elegantrl', 'FlatPolicy', 'BuyAndHoldPolicy', 'SignalPolicy',
           'RandomPolicy', 'default_features', 'episode_metrics']


@dataclass
class PositionEnvConfig:
    """仓位环境配置 ✓"""

    window: int = 20
    #: 可选的仓位档位（0 = 空仓，1 = 满仓；可含负数 = 做空）
    positions: tuple[float, ...] = (0.0, 0.5, 1.0)
    open_cost: float = 0.0005
    close_cost: float = 0.0015
    min_cost: float = 0.0
    turnover_penalty: float = 0.0
    drawdown_penalty: float = 0.0
    periods: int = 252
    instrument: str = ''
    #: 特征标准化：'zscore'（滚动）/ None
    normalize: str | None = 'zscore'
    seed: int = 0
    random_start: bool = False

    def __post_init__(self) -> None:
        if not self.positions:
            raise ValueError('positions 不能为空')
        if self.window < 2:
            raise ValueError('window 至少 2')
        self.positions = tuple(float(item) for item in self.positions)


def default_features(prices: pd.Series, window: int = 20) -> pd.DataFrame:
    """默认特征：1 根收益 / 均线偏离 / 滚动波动（全部因果 ✓）"""
    series = pd.Series(prices).astype(float)
    returns = series.pct_change()
    ma = series.rolling(window, min_periods=window).mean()
    vol = returns.rolling(window, min_periods=window).std(ddof=1)
    return pd.DataFrame({
        'ret1': returns,
        'ma_gap': series / ma - 1.0,
        'vol': vol,
    }).replace([np.inf, -np.inf], np.nan)


def _rolling_zscore(frame: pd.DataFrame, window: int) -> pd.DataFrame:
    mean = frame.rolling(window, min_periods=max(2, window // 2)).mean()
    std = frame.rolling(window, min_periods=max(2, window // 2)).std(ddof=1)
    return frame.sub(mean).div(std.replace(0.0, np.nan)).clip(-5.0, 5.0)


class PositionEnv:
    """单标的仓位环境（gymnasium 接口 ✓）"""

    metadata = {'render_modes': []}
    _time_based = True

    def __init__(self, prices: pd.Series, features: pd.DataFrame | None = None,
                 config: PositionEnvConfig | None = None):
        from gymnasium import spaces

        self.config = config or PositionEnvConfig()
        self.prices = pd.Series(prices).astype(float).dropna()
        if self.prices.empty:
            raise ValueError('价格序列为空')
        frame = (features if features is not None
                 else default_features(self.prices, self.config.window))
        frame = frame.reindex(self.prices.index).astype(float)
        if self.config.normalize == 'zscore':
            frame = _rolling_zscore(frame, self.config.window)
        self.features = frame.fillna(0.0)
        self.n_features = int(self.features.shape[1])
        self.window = int(self.config.window)
        self.positions = np.asarray(self.config.positions, dtype=float)
        self.action_dim = int(len(self.positions))
        self.if_discrete = True
        self.state_dim = self.window * self.n_features + 2
        self.action_space = spaces.Discrete(self.action_dim)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, shape=(self.state_dim,), dtype=np.float64)
        self._rng = np.random.default_rng(self.config.seed)
        self._start = self.window - 1
        self._end = len(self.prices) - 2
        if self._end <= self._start:
            raise ValueError('数据太短：至少 window + 2 根')
        self.max_step = int(self._end - self._start)
        self._index = self._start
        self._position = 0.0
        self._equity = 1.0
        self._peak = 1.0
        self._drawdown = 0.0
        self._records: list[dict] = []

    # ------------------------------------------------------------------
    @classmethod
    def from_panel(cls, panel, instrument: str | None = None,
                   features: dict | None = None,
                   signal: pd.DataFrame | None = None,
                   config: PositionEnvConfig | None = None) -> 'PositionEnv':
        """从 :class:`~minibt.lab.panel.Panel` 建环境 ✓"""
        from .expr import Expression

        target = instrument or (panel.instruments[0] if panel.instruments
                                else '')
        prices = panel['close'][target].dropna()
        frame = None
        if features:
            columns = {}
            for name, value in features.items():
                if isinstance(value, str):
                    wide = Expression(value).evaluate(panel)
                elif isinstance(value, pd.DataFrame):
                    wide = value
                else:
                    wide = pd.DataFrame(value)
                if target in wide.columns:
                    columns[name] = wide[target]
            if columns:
                frame = pd.DataFrame(columns)
        if frame is None and signal is not None:
            wide = signal if isinstance(signal, pd.DataFrame) else None
            if wide is not None and target in wide.columns:
                frame = wide[[target]].rename(columns={target: 'signal'})
        return cls(prices, features=frame, config=config)

    # ------------------------------------------------------------------
    def _state(self) -> np.ndarray:
        end = self._index + 1
        start = end - self.window
        block = self.features.iloc[start:end].to_numpy(dtype=float).reshape(-1)
        return np.concatenate([block, [self._position, self._drawdown]])

    def reset(self, *, seed: int | None = None, options=None):
        if seed is not None:
            self._rng = np.random.default_rng(seed)
        if self.config.random_start:
            high = max(self._start + 1, self._end - self.max_step // 2)
            self._index = int(self._rng.integers(self._start, high))
        else:
            self._index = self._start
        self._position = 0.0
        self._equity = 1.0
        self._peak = 1.0
        self._drawdown = 0.0
        self._records = []
        return self._state(), {}

    # ------------------------------------------------------------------
    def step(self, action):
        if not 0 <= int(action) < self.action_dim:
            raise ValueError(f'动作越界：{action}（共 {self.action_dim} 档）')
        target = float(self.positions[int(action)])
        index = self._index
        date = self.prices.index[index]
        price_now = float(self.prices.iloc[index])
        price_next = float(self.prices.iloc[index + 1])
        if not np.isfinite(price_now) or not np.isfinite(price_next):
            raise ValueError(f'{date} 价格无效')

        market_return = price_next / price_now - 1.0
        delta = target - self._position
        cost = 0.0
        if delta > 0:
            cost += delta * float(self.config.open_cost)
        elif delta < 0:
            cost += (-delta) * float(self.config.close_cost)
        if abs(delta) > 1e-12 and self.config.min_cost:
            cost += float(self.config.min_cost)
        gross = target * market_return
        net = gross - cost

        self._equity *= (1.0 + net)
        self._peak = max(self._peak, self._equity)
        self._drawdown = self._equity / self._peak - 1.0

        reward = (net
                  - float(self.config.turnover_penalty) * abs(delta)
                  - float(self.config.drawdown_penalty) * max(0.0,
                                                              -self._drawdown))
        self._records.append({
            'datetime': date, 'position': target, 'delta': delta,
            'market_return': market_return, 'cost': cost, 'net_return': net,
            'equity': self._equity, 'drawdown': self._drawdown,
        })
        self._position = target
        self._index += 1
        terminated = self._index >= self._end
        observation = self._state() if not terminated else self._state()
        return observation, float(reward), bool(terminated), False, {
            'date': date, 'position': target, 'equity': self._equity}

    # ------------------------------------------------------------------
    def set_range(self, start=None, end=None) -> 'PositionEnv':
        """限定 episode 区间（训练 / 测试分段用 ✓）"""
        index = self.prices.index
        start_index = self.window - 1
        if start is not None:
            start_index = max(
                start_index,
                int(index.searchsorted(pd.Timestamp(start), side='left')))
        end_index = len(self.prices) - 2
        if end is not None:
            end_index = min(
                end_index,
                int(index.searchsorted(pd.Timestamp(end), side='right')) - 1)
        if end_index <= start_index:
            raise ValueError(f'区间太短：{start} ~ {end}')
        self._start = start_index
        self._end = end_index
        self.max_step = int(self._end - self._start)
        return self

    def range_dates(self) -> tuple:
        """当前 episode 区间的起止日期 ✓"""
        return (self.prices.index[self._start],
                self.prices.index[self._end])

    @property
    def date(self):
        return self.prices.index[min(self._index, len(self.prices) - 1)]

    @property
    def index(self) -> int:
        return self._index

    def episode_data(self) -> pd.DataFrame:
        return pd.DataFrame(self._records)

    def __repr__(self) -> str:
        return (f'PositionEnv({len(self.prices)} 根, window={self.window}, '
                f'features={self.n_features}, actions={self.action_dim})')


# ---------------------------------------------------------------------------
# 规则基线（先有对照，再上 RL ✓）
# ---------------------------------------------------------------------------
class FlatPolicy:
    """永远空仓（收益 0；作为下限对照）"""

    name = 'flat'

    def __call__(self, observation, env) -> int:
        return int(np.argmin(np.abs(env.positions)))


class BuyAndHoldPolicy:
    """一直满仓（上限对照；成本只在第一次产生）"""

    name = 'buy_and_hold'

    def __call__(self, observation, env) -> int:
        return int(np.argmax(env.positions))


class RandomPolicy:
    """随机仓位（训练前的随机基线 ✓）"""

    name = 'random'

    def __init__(self, seed: int = 0):
        self.rng = np.random.default_rng(seed)

    def __call__(self, observation, env) -> int:
        return int(self.rng.integers(0, env.action_dim))


class SignalPolicy:
    """信号阈值 → 仓位档位 ✓

    ``signal`` 是价格索引上的 Series；``threshold`` 之上用
    ``positions[long_index]``，之下一档用 ``positions[flat_index]``。
    """

    name = 'signal'

    def __init__(self, signal: pd.Series, threshold: float = 0.0,
                 long_index: int | None = None, flat_index: int | None = None):
        self.signal = pd.Series(signal).astype(float)
        self.threshold = float(threshold)
        self.long_index = long_index
        self.flat_index = flat_index

    def __call__(self, observation, env) -> int:
        long_index = (env.action_dim - 1 if self.long_index is None
                      else int(self.long_index))
        flat_index = (int(np.argmin(np.abs(env.positions)))
                      if self.flat_index is None else int(self.flat_index))
        date = env.date
        try:
            value = float(self.signal.loc[date])
        except KeyError:
            return flat_index
        if not np.isfinite(value):
            return flat_index
        return long_index if value > self.threshold else flat_index


# ---------------------------------------------------------------------------
# 评估 / elegantrl 适配
# ---------------------------------------------------------------------------
def episode_metrics(frame: pd.DataFrame,
                    periods: int = 252) -> dict:
    """仓位 episode → 指标（净收益 / 夏普 / 回撤 / 换手）✓"""
    if frame is None or frame.empty:
        return {'n_days': 0}
    net = frame['net_return'].astype(float)
    total = float((1.0 + net).prod() - 1.0)
    annual = (-1.0 if total <= -1.0
              else (1.0 + total) ** (periods / max(1, len(net))) - 1.0)
    return {
        'n_days': int(len(net)),
        'total_return': total,
        'annual_return': annual,
        'sharpe': float(sharpe_ratio(net, periods=periods)),
        'max_drawdown': float(max_drawdown(net)),
        'turnover_mean': float(frame['delta'].abs().mean()),
        'cost_total': float(frame['cost'].sum()),
        'avg_position': float(frame['position'].mean()),
    }


def evaluate_policy(env: PositionEnv, policy,
                    reset: bool = True) -> dict:
    """跑一个 episode → 指标 + ``episode`` 明细 ✓"""
    observation, _ = env.reset() if reset else (env._state(), {})
    done = False
    while not done:
        action = policy(observation, env)
        observation, _, terminated, truncated, _ = env.step(action)
        done = bool(terminated or truncated)
    frame = env.episode_data()
    metrics = episode_metrics(frame, env.config.periods)
    metrics['episode'] = frame
    return metrics


class ElegantRLAdapter:
    """elegantrl 的 ``EnvBase`` 兼容包装（4 元组 step ✓）"""

    def __init__(self, env: PositionEnv):
        self.env = env
        self.state_dim = env.state_dim
        self.action_dim = env.action_dim
        self.if_discrete = env.if_discrete
        self.max_step = env.max_step
        self.target_return = None

    def reset(self) -> np.ndarray:
        observation, _ = self.env.reset()
        return observation

    def step(self, action):
        # ★ elegantrl 的 `_explore_one_env` 要 **5 元组**（terminal / truncate 分开）✗
        observation, reward, terminated, truncated, info = self.env.step(action)
        return observation, reward, bool(terminated), bool(truncated), info

    def __repr__(self) -> str:
        return f'ElegantRLAdapter({self.env!r})'


def as_elegantrl(env: PositionEnv) -> ElegantRLAdapter:
    """→ elegantrl 兼容包装 ✓"""
    return ElegantRLAdapter(env)
