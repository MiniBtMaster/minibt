"""RL 仓位训练 / 对照（``minibt.lab.rl_train``）

把 :mod:`minibt.lab.rl_env` 接到 ``elegantrl`` 的 DQN，并提供
「规则基线 vs 随机 vs DQN」的同一套指标对照。

```python
from minibt.lab import rl_env, rl_train

env = rl_env.PositionEnv.from_panel(panel, instrument='pp2701')
result = rl_train.train_dqn(env, rl_train.RlTrainConfig(loops=8))
result['metrics']            # DQN 贪心策略的指标
result['table']              # flat / buy&hold / random / dqn 对照表
result['history']            # 每次探索的平均奖励 / 损失
```

结论只看一件事：**DQN 是否稳定赢过 buy & hold 和规则基线（扣成本）**。
赢不了就先别调网络，去检查特征 / 奖励 / 成本。
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from .metrics import max_drawdown, sharpe_ratio
from .rl_env import (BuyAndHoldPolicy, FlatPolicy, PositionEnv, RandomPolicy,
                     SignalPolicy, as_elegantrl, evaluate_policy)

__all__ = ['RlTrainConfig', 'GreedyPolicy', 'train_dqn', 'compare_policies',
           'train_and_compare', 'train_multi_seed', 'walk_forward_rl',
           'seed_summary']


@dataclass
class RlTrainConfig:
    """DQN 训练配置（小数据够用，不追求 SOTA ✓）"""

    #: 每次探索多少步（elegantrl 的 horizon）
    horizon: int = 512
    #: 探索多少次（总步数 ≈ horizon × loops）
    loops: int = 8
    net_dims: tuple[int, ...] = (128, 128)
    learning_rate: float = 1e-3
    batch_size: int = 64
    buffer_size: int = 200_000
    gamma: float = 0.99
    seed: int = 0
    #: 每次更新网络前至少要有多少样本
    warmup: int = 512
    #: 是否在训练后跑一次贪心评估
    evaluate: bool = True


class GreedyPolicy:
    """DQN 贪心策略（evaluation 用 ✓）"""

    name = 'dqn'

    def __init__(self, agent):
        self.agent = agent

    def __call__(self, observation, env) -> int:
        import torch as th

        state = th.as_tensor(np.asarray(observation, dtype=np.float32),
                             dtype=th.float32).unsqueeze(0)
        with th.no_grad():
            values = self.agent.act(state)
        return int(values.reshape(-1).argmax().item())


def _make_agent(env: PositionEnv, config: RlTrainConfig):
    from functools import partial

    import torch as th
    from torch import nn

    from ..elegantrl.agents import AgentDQN
    from ..elegantrl.train import Config

    args = Config()
    args.Activation = nn.ReLU
    args.Optim = partial(th.optim.Adam)
    args.learning_rate = float(config.learning_rate)
    args.gamma = float(config.gamma)
    args.batch_size = int(config.batch_size)
    args.if_discrete = True
    return AgentDQN(list(config.net_dims), env.state_dim, env.action_dim,
                    args=args)


def train_dqn(env: PositionEnv, config: RlTrainConfig | None = None,
              eval_env: PositionEnv | None = None):
    """训练 DQN → ``{agent, metrics, history, table, policy}`` ✓"""
    import torch as th

    from ..elegantrl.train import ReplayBuffer

    config = config or RlTrainConfig()
    if config.loops < 1 or config.horizon < 8:
        raise ValueError('loops / horizon 太小')

    np.random.seed(config.seed)
    th.manual_seed(config.seed)
    agent = _make_agent(env, config)
    buffer = ReplayBuffer(max_size=int(config.buffer_size),
                          state_dim=env.state_dim,
                          action_dim=env.action_dim,
                          if_discrete=True)
    adapter = as_elegantrl(env)

    observation, _ = env.reset(seed=config.seed)
    agent.last_state = th.as_tensor(observation, dtype=th.float32).unsqueeze(0)
    history = []
    for loop in range(int(config.loops)):
        trajectory = agent.explore_env(adapter, horizon_len=int(config.horizon))
        buffer.update(trajectory)
        objective = None
        if buffer.cur_size >= max(int(config.warmup), int(config.batch_size) * 2):
            objective = agent.update_net(buffer)
        rewards = trajectory[2].detach().cpu().numpy().reshape(-1)
        history.append({
            'loop': loop + 1,
            'steps': int(len(rewards)),
            'reward_mean': float(np.mean(rewards)),
            'reward_sum': float(np.sum(rewards)),
            'buffer': int(buffer.cur_size),
            'objective': (float(objective[0]) if objective else float('nan')),
        })

    policy = GreedyPolicy(agent)
    target_env = eval_env or env
    metrics = (evaluate_policy(target_env, policy)
               if config.evaluate else {})
    table = compare_policies(target_env, [
        FlatPolicy(), BuyAndHoldPolicy(), RandomPolicy(config.seed), policy,
    ])
    return {
        'agent': agent,
        'policy': policy,
        'metrics': metrics,
        'history': pd.DataFrame(history),
        'table': table,
    }


def compare_policies(env: PositionEnv, policies) -> pd.DataFrame:
    """同一环境上跑多个策略 → 指标表 ✓"""
    rows = []
    for policy in policies:
        metrics = evaluate_policy(env, policy)
        row = {key: value for key, value in metrics.items()
               if key != 'episode'}
        row['policy'] = getattr(policy, 'name', type(policy).__name__)
        rows.append(row)
    frame = pd.DataFrame(rows)
    columns = ['policy', 'total_return', 'annual_return', 'sharpe',
               'max_drawdown', 'turnover_mean', 'cost_total', 'avg_position',
               'n_days']
    return frame[[column for column in columns if column in frame.columns]]


def train_and_compare(env: PositionEnv, config: RlTrainConfig | None = None,
                      signal: pd.Series | None = None):
    """训练 + 规则基线对照（可选信号策略）✓"""
    config = config or RlTrainConfig()
    result = train_dqn(env, config)
    policies = [FlatPolicy(), BuyAndHoldPolicy(), RandomPolicy(config.seed)]
    if signal is not None:
        policies.append(SignalPolicy(signal))
    result['table'] = compare_policies(env, policies + [result['policy']])
    return result


# ---------------------------------------------------------------------------
# 多 seed / walk-forward（防"某一次运气" ✓）
# ---------------------------------------------------------------------------
def _returns_metrics(net: pd.Series, periods: int = 252) -> dict:
    net = pd.Series(net).dropna()
    n = max(1, len(net))
    total = float((1.0 + net).prod() - 1.0)
    annual = (-1.0 if total <= -1.0
              else (1.0 + total) ** (periods / n) - 1.0)
    return {
        'n_days': int(n),
        'total_return': total,
        'annual_return': annual,
        'sharpe': float(sharpe_ratio(net, periods=periods)),
        'max_drawdown': float(max_drawdown(net)),
    }


def seed_summary(frame: pd.DataFrame, columns=('total_return', 'annual_return',
                                               'sharpe', 'max_drawdown')) -> dict:
    """多 seed 指标 → 均值 / 标准差 / 胜率（相对 0）✓"""
    summary = {}
    for column in columns:
        if column not in frame.columns:
            continue
        values = pd.to_numeric(frame[column], errors='coerce').dropna()
        summary[column] = {
            'mean': float(values.mean()) if len(values) else float('nan'),
            'std': float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            'min': float(values.min()) if len(values) else float('nan'),
            'max': float(values.max()) if len(values) else float('nan'),
            'positive_ratio': float((values > 0).mean()) if len(values)
            else float('nan'),
            'n': int(len(values)),
        }
    return summary


def train_multi_seed(env: PositionEnv, config: RlTrainConfig | None = None,
                     seeds=(0, 1, 2, 3, 4), train_range=None,
                     test_range=None) -> dict:
    """同一配置跑多个 seed，在 ``test_range`` 上评估 ✓

    Args:
        train_range: ``(start, end)``（不给 = 全样本）
        test_range: 测试区间；不给就在训练区间上评估（会偏乐观）

    Returns:
        ``{'seeds': DataFrame, 'summary': dict, 'oos_returns': Series,
        'policies': [...], 'agents': [...]}``
    """
    config = config or RlTrainConfig()
    seeds = tuple(int(item) for item in seeds)
    if not seeds:
        raise ValueError('seeds 不能为空')

    if train_range:
        env.set_range(*train_range)
    rows = []
    pieces = []
    policies = []
    agents = []
    for seed in seeds:
        result = train_dqn(env, replace(config, seed=seed, evaluate=False))
        policies.append(result['policy'])
        agents.append(result['agent'])
        if test_range:
            env.set_range(*test_range)
        metrics = evaluate_policy(env, result['policy'])
        row = {key: value for key, value in metrics.items() if key != 'episode'}
        row['seed'] = seed
        rows.append(row)
        episode = metrics.get('episode')
        if episode is not None and not episode.empty:
            single = episode.set_index('datetime')['net_return']
            single.name = f'seed_{seed}'
            pieces.append(single)
        if test_range and train_range:
            env.set_range(*train_range)

    env.set_range(None, None)
    frame = pd.DataFrame(rows)
    oos = (pd.concat(pieces, axis=1).mean(axis=1).sort_index()
           if pieces else pd.Series(dtype=float))
    return {
        'seeds': frame,
        'summary': seed_summary(frame),
        'oos_returns': oos.rename('returns'),
        'policies': policies,
        'agents': agents,
        'config': config,
    }


def walk_forward_rl(env: PositionEnv, config: RlTrainConfig | None = None,
                    train: int = 300, test: int = 60, step: int | None = None,
                    seeds=(0, 1, 2), periods: int = 252) -> dict:
    """RL walk-forward：每窗重新训练，测试段拼接样本外 ✓"""
    from .walkforward import make_windows

    config = config or RlTrainConfig()
    dates = env.prices.index
    windows = make_windows(len(dates), train=train, test=test, step=step)
    if not windows:
        raise ValueError('数据太短，walk_forward_rl 没有窗口')

    rows = []
    seed_rows = []
    pieces = []
    for window in windows:
        train_range = (dates[window.train_start], dates[window.train_end - 1])
        test_range = (dates[window.test_start], dates[window.test_end - 1])
        result = train_multi_seed(env, config, seeds=seeds,
                                  train_range=train_range,
                                  test_range=test_range)
        frame = result['seeds']
        row = {
            'window': window.index,
            'train_start': str(train_range[0]),
            'train_end': str(train_range[1]),
            'test_start': str(test_range[0]),
            'test_end': str(test_range[1]),
            'test_return': float(frame['total_return'].mean()),
            'test_sharpe': float(frame['sharpe'].dropna().mean())
            if frame['sharpe'].notna().any() else float('nan'),
            'seed_return_std': float(frame['total_return'].std(ddof=1))
            if len(frame) > 1 else 0.0,
        }
        rows.append(row)
        frame = frame.copy()
        frame['window'] = window.index
        seed_rows.append(frame)
        if not result['oos_returns'].empty:
            pieces.append(result['oos_returns'])

    oos = (pd.concat(pieces).sort_index() if pieces
           else pd.Series(dtype=float))
    oos = oos[~oos.index.duplicated(keep='first')]
    summary = _returns_metrics(oos, periods)
    summary.update({
        'n_windows': len(windows),
        'train': int(train), 'test': int(test), 'step': int(step or test),
        'seeds': list(seeds),
    })
    return {
        'summary': summary,
        'windows': pd.DataFrame(rows),
        'seeds': pd.concat(seed_rows, ignore_index=True) if seed_rows
        else pd.DataFrame(),
        'oos_returns': oos.rename('returns'),
    }
