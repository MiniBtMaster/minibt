"""实验 / 回测台账（minibt.lab.ledger）

流水线里最容易被跳过、但最重要的一步：**记录**。

每次回测 / 优化 / 模拟 / 实盘都写一条记录，字段固定：

```text
run_id | stage | strategy | params | metrics | data(路径+校验和) |
cost | artifacts | tags | notes | created_at
```

落盘形式（都在 ``strategy-lab/`` 下，方便 git 管理 ✓）：

* ``runs.jsonl``  —— 追加式，一行一条，**永远不重写**
* ``runs.csv``    —— 由 jsonl 重新生成的索引，给人看 / 给 Excel 看
* ``data_manifest.json`` —— 数据快照的 sha256（结果能回溯到"哪份数据" ✓）

用法::

    from minibt.lab import Ledger

    ledger = Ledger('strategy-lab')
    ledger.record(stage='backtest', strategy='001_pp_trend',
                  params={'length1': 20}, metrics={'sharpe': 1.2},
                  data=['tutorials/strategies/datas/DCE_pp2701_60.csv'])
    ledger.to_frame()          # 所有实验一览
    ledger.compare(['BT-...']) # 两条记录逐项对比
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import equity_to_returns, max_drawdown, sharpe_ratio

__all__ = ['STAGES', 'sha256_file', 'describe_data', 'metrics_from_stats',
           'strategy_returns', 'RunRecord', 'Ledger']

#: 流水线的阶段（与 strategy_pipeline.md 的 A~G 对应 ✓）
STAGES = ('research', 'backtest', 'robustness', 'papertrade', 'live')


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def sha256_file(path, chunk_size: int = 1 << 20) -> str:
    """文件 sha256（大文件分块读，不占内存 ✓）"""
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def describe_data(path, root=None) -> dict:
    """数据文件 → 台账条目（路径 + sha256 + 行数 + 起止时间 ✓）

    CSV 会顺手读首列 / 索引推断起止时间；读不了就只记路径 + 校验和
    （不因为一个奇怪文件把整条台账写失败 ✓）。
    """
    path = Path(path)
    root = Path(root) if root else None
    try:
        shown = str(path.resolve().relative_to(root.resolve())) if root else str(path)
    except (ValueError, OSError):
        shown = str(path)
    entry = {'path': shown, 'exists': path.is_file()}
    if not path.is_file():
        return entry
    entry['sha256'] = sha256_file(path)
    entry['size'] = path.stat().st_size
    if path.suffix.lower() in ('.csv', '.txt'):
        try:
            frame = pd.read_csv(path)
            entry['rows'] = int(len(frame))
            for column in ('datetime', 'date', 'time', 'tradetime', 'id'):
                if column in frame.columns:
                    values = frame[column].astype(str)
                    entry['start'] = values.iloc[0]
                    entry['end'] = values.iloc[-1]
                    break
            entry['columns'] = list(frame.columns)
        except Exception:                                        # noqa: BLE001
            pass
    return entry


def strategy_returns(strategy) -> pd.Series:
    """从策略实例取**单期收益率**（``profits`` 是净值 → pct_change ✓）"""
    equity = getattr(strategy, 'profits', None)
    if equity is None:
        raise ValueError('策略没有 profits（先 run() 出回测结果 ✓）')
    series = equity if isinstance(equity, pd.Series) else pd.Series(equity)
    return equity_to_returns(series)


def metrics_from_stats(stats, periods: int = 252) -> dict:
    """从 ``Strategy.stats`` 提取常用绩效（取不到的就跳过，不报错 ✓）"""
    if stats is None:
        return {}
    metrics: dict = {}
    picks = (
        ('sharpe', lambda: stats.sharpe(periods=periods)),
        ('sortino', lambda: stats.sortino(periods=periods)),
        ('calmar', lambda: stats.calmar()),
        ('max_drawdown', lambda: stats.max_drawdown()),
        ('win_rate', lambda: stats.win_rate()),
        ('profit_factor', lambda: stats.profit_factor()),
        ('profit_ratio', lambda: stats.profit_ratio()),
        ('payoff_ratio', lambda: stats.payoff_ratio()),
        ('volatility', lambda: stats.volatility(periods=periods)),
        ('cagr', lambda: stats.cagr()),
        ('total_return', lambda: stats.result() if hasattr(stats, 'result') else np.nan),
    )
    for name, getter in picks:
        try:
            value = float(getter())
        except Exception:                                        # noqa: BLE001
            continue
        if np.isfinite(value):
            metrics[name] = value
    return metrics


# ---------------------------------------------------------------------------
# 记录
# ---------------------------------------------------------------------------
def _json_safe(value):
    """把 numpy / pandas 类型转成 JSON 能写的类型 ✓"""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


@dataclass
class RunRecord:
    """一条实验记录 ✓"""

    run_id: str
    stage: str
    strategy: str
    created_at: str
    params: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    data: list = field(default_factory=list)
    cost: dict = field(default_factory=dict)
    artifacts: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    notes: str = ''

    @classmethod
    def create(cls, stage: str, strategy: str = '', params=None, metrics=None,
               data=None, cost=None, artifacts=None, tags=None, notes: str = '',
               run_id: str | None = None) -> 'RunRecord':
        """新建记录（``run_id`` 自动生成，形如 ``BT-20261126-101530-ab12`` ✓）"""
        if stage not in STAGES:
            raise ValueError(f'stage 必须是 {STAGES} 之一，收到 {stage!r}')
        now = datetime.now()
        prefix = {'research': 'RS', 'backtest': 'BT', 'robustness': 'RB',
                  'papertrade': 'PT', 'live': 'LV'}[stage]
        identifier = run_id or (
            f'{prefix}-{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}')
        return cls(
            run_id=identifier,
            stage=stage,
            strategy=str(strategy),
            created_at=now.isoformat(timespec='seconds'),
            params=dict(params or {}),
            metrics=dict(metrics or {}),
            data=list(data or []),
            cost=dict(cost or {}),
            artifacts=[str(item) for item in (artifacts or [])],
            tags=[str(item) for item in (tags or [])],
            notes=str(notes or ''),
        )

    def to_dict(self) -> dict:
        return _json_safe({
            'run_id': self.run_id,
            'stage': self.stage,
            'strategy': self.strategy,
            'created_at': self.created_at,
            'params': self.params,
            'metrics': self.metrics,
            'data': self.data,
            'cost': self.cost,
            'artifacts': self.artifacts,
            'tags': self.tags,
            'notes': self.notes,
        })

    @classmethod
    def from_dict(cls, payload: dict) -> 'RunRecord':
        return cls(
            run_id=payload.get('run_id', ''),
            stage=payload.get('stage', ''),
            strategy=payload.get('strategy', ''),
            created_at=payload.get('created_at', ''),
            params=dict(payload.get('params') or {}),
            metrics=dict(payload.get('metrics') or {}),
            data=list(payload.get('data') or []),
            cost=dict(payload.get('cost') or {}),
            artifacts=list(payload.get('artifacts') or []),
            tags=list(payload.get('tags') or []),
            notes=payload.get('notes', ''),
        )


# ---------------------------------------------------------------------------
# 台账
# ---------------------------------------------------------------------------
class Ledger:
    """实验台账（``runs.jsonl`` + ``runs.csv`` + ``data_manifest.json`` ✓）"""

    def __init__(self, root=None):
        self.root = Path(root or Path.cwd() / 'strategy-lab')
        self.jsonl_path = self.root / 'runs.jsonl'
        self.index_path = self.root / 'runs.csv'
        self.manifest_path = self.root / 'data_manifest.json'

    # ------------------------------------------------------------------
    def records(self) -> list[RunRecord]:
        """读出全部记录（文件不存在 → 空列表 ✓）"""
        if not self.jsonl_path.is_file():
            return []
        items = []
        for line in self.jsonl_path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                items.append(RunRecord.from_dict(json.loads(line)))
            except json.JSONDecodeError:                          # noqa: PERF203
                continue
        return items

    def add(self, record: RunRecord) -> RunRecord:
        """追加一条记录（幂等：同一 run_id 不重复写 ✓）"""
        self.root.mkdir(parents=True, exist_ok=True)
        existing = {item.run_id for item in self.records()}
        if record.run_id in existing:
            return record
        with open(self.jsonl_path, 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + '\n')
        self._rewrite_index()
        return record

    def record(self, stage: str, strategy: str = '', params=None, metrics=None,
               data=None, cost=None, artifacts=None, tags=None, notes: str = '',
               **kwargs) -> RunRecord:
        """快捷写法：``ledger.record('backtest', ...)`` ✓

        ``data`` 里每一项如果是**路径**（str / Path），会自动补
        sha256 / 行数 / 起止时间；已经是 dict 的原样保留 ✓。
        """
        entries = []
        for item in (data or []):
            entries.append(item if isinstance(item, dict)
                           else describe_data(item, root=Path.cwd()))
        record = RunRecord.create(
            stage=stage, strategy=strategy, params=params, metrics=metrics,
            data=entries, cost=cost, artifacts=artifacts, tags=tags,
            notes=notes, **kwargs)
        return self.add(record)

    def record_backtest(self, result=None, equity=None, returns=None,
                        stage: str = 'backtest', name: str = '', metrics=None,
                        **kwargs):
        """从回测结果直接落一条记录（收益率 / 指标自动算 ✓）

        Args:
            result: 策略实例（有 ``profits`` / ``stats`` 就直接用 ✓）
            equity: 也可以直接给净值序列
            returns: 或者直接给收益率序列
            stage: 默认 ``'backtest'``
            name: 策略名（默认取 ``type(result).__name__``）
            metrics: 额外指标（与自动算的合并，自动算的不覆盖手填 ✓）
            其余参数原样交给 :meth:`record`（params / data / notes ...）
        """
        meta = dict(metrics or {})
        if returns is None:
            if equity is None:
                if result is None:
                    raise ValueError('result / equity / returns 至少给一个')
                equity = getattr(result, 'profits', None)
                if equity is None:
                    raise ValueError('策略没有 profits（先 run() 出回测结果 ✓）')
            returns = equity_to_returns(
                equity if isinstance(equity, pd.Series) else pd.Series(equity))
        returns = pd.Series(returns).astype(float).replace([np.inf, -np.inf], np.nan)
        returns = returns.dropna()

        if result is not None:
            for key, value in metrics_from_stats(
                    getattr(result, 'stats', None)).items():
                meta.setdefault(key, value)
        meta.setdefault('sharpe', sharpe_ratio(returns))
        meta.setdefault('max_drawdown', max_drawdown(returns))
        meta.setdefault('total_return',
                        float(np.prod(1.0 + returns.to_numpy()) - 1.0))
        meta.setdefault('n_obs', int(returns.size))

        if not name and result is not None:
            name = type(result).__name__
        return self.record(stage=stage, strategy=name, metrics=meta, **kwargs)

    # ------------------------------------------------------------------
    def to_frame(self, params: bool = True, metrics: bool = True) -> pd.DataFrame:
        """平铺成表：``params_*`` / ``metrics_*`` 前缀（指标可 json 展开 ✓）"""
        records = self.records()
        if not records:
            return pd.DataFrame()
        rows = []
        for item in records:
            row = {'run_id': item.run_id, 'stage': item.stage,
                   'strategy': item.strategy, 'created_at': item.created_at,
                   'tags': ','.join(item.tags), 'notes': item.notes,
                   'n_data': len(item.data), 'artifacts': len(item.artifacts)}
            if params:
                for key, value in item.params.items():
                    row[f'param_{key}'] = value
            if metrics:
                for key, value in item.metrics.items():
                    row[f'metric_{key}'] = value
            rows.append(row)
        return pd.DataFrame(rows)

    def get(self, run_id: str) -> RunRecord | None:
        for item in self.records():
            if item.run_id == run_id:
                return item
        return None

    def filter(self, stage: str | None = None, strategy: str | None = None,
               tag: str | None = None) -> list[RunRecord]:
        items = self.records()
        if stage:
            items = [item for item in items if item.stage == stage]
        if strategy:
            items = [item for item in items if strategy in item.strategy]
        if tag:
            items = [item for item in items if tag in item.tags]
        return items

    def compare(self, run_ids) -> pd.DataFrame:
        """逐项对比（行 = 记录，列 = 参数 / 指标并集 ✓）"""
        records = [item for item in (self.get(rid) for rid in run_ids) if item]
        if not records:
            return pd.DataFrame()
        rows = {}
        for item in records:
            row = {}
            row.update({f'param_{key}': value for key, value in item.params.items()})
            row.update({f'metric_{key}': value for key, value in item.metrics.items()})
            rows[item.run_id] = row
        return pd.DataFrame(rows).T

    def best(self, metric: str = 'sharpe', stage: str | None = None,
             maximize: bool = True) -> RunRecord | None:
        """某个指标最好的一条（找不到 → None ✓）"""
        candidates = [item for item in self.records()
                      if (stage is None or item.stage == stage)
                      and metric in item.metrics]
        if not candidates:
            return None
        key = lambda item: item.metrics[metric]                      # noqa: E731
        return (max if maximize else min)(candidates, key=key)

    # ------------------------------------------------------------------
    def manifest(self, paths=None) -> dict:
        """数据快照清单（不给 ``paths`` 就用已有记录里的数据 ✓）"""
        if paths is None:
            paths = []
            for item in self.records():
                for entry in item.data:
                    if entry.get('path'):
                        paths.append(entry['path'])
        paths = list(dict.fromkeys(str(item) for item in paths))
        entries = [describe_data(path, root=Path.cwd()) for path in paths]
        payload = {'updated_at': datetime.now().isoformat(timespec='seconds'),
                   'files': entries}
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        return payload

    def _rewrite_index(self) -> None:
        frame = self.to_frame()
        if frame.empty:
            return
        frame.to_csv(self.index_path, index=False, encoding='utf-8-sig')

    def __repr__(self) -> str:
        return f'Ledger({os.fspath(self.root)!r}, runs={len(self.records())})'
