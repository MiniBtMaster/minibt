"""阶段门槛（gates）与流水线状态（minibt.lab.gates）

把「回测 → 稳健性 → 模拟 → 实盘」做成**硬门槛**：指标不达标就卡住，
不靠"感觉差不多"。门槛是可配置的，默认值是保守起步线。

```text
research ──► backtest ──► robustness ──► papertrade ──► live
   (假设)      (≥30笔/夏普) (样本外/DSR/PBO)  (信号一致率)   (风险预算)
```

用法::

    from minibt.lab import check_stage, Pipeline

    report = check_stage('backtest', {'trades': 52, 'sharpe': 1.1,
                                      'max_drawdown': -0.12,
                                      'profit_factor': 1.4})
    report.passed        # True
    report.to_frame()    # 每条规则的实际值 / 是否通过 / 原因

    pipeline = Pipeline('strategy-lab')
    pipeline.check('backtest', metrics, run_id='BT-...')
    pipeline.can_advance('papertrade')   # 前一步没过 → False + 原因
"""
from __future__ import annotations

import json
import operator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

__all__ = ['STAGE_ORDER', 'Rule', 'DEFAULT_RULES', 'GateReport', 'check_stage',
           'Pipeline']

#: 流水线阶段顺序（research 是"写假设"，没有数值门槛 ✓）
STAGE_ORDER = ('research', 'backtest', 'robustness', 'papertrade', 'live')

_OPERATORS = {
    '>=': operator.ge,
    '<=': operator.le,
    '>': operator.gt,
    '<': operator.lt,
    '==': operator.eq,
}


@dataclass(frozen=True)
class Rule:
    """一条门槛规则：``metric op value`` ✓"""

    metric: str
    op: str
    value: float
    note: str = ''
    optional: bool = False

    def check(self, metrics: dict) -> dict:
        """返回 ``{'metric','op','value','actual','passed','note'}`` ✓"""
        actual = metrics.get(self.metric)
        passed = False
        reason = ''
        if actual is None or (isinstance(actual, float) and not np.isfinite(actual)):
            reason = '指标缺失'
            passed = bool(self.optional)
        elif self.op not in _OPERATORS:
            reason = f'不支持的运算符 {self.op!r}'
        else:
            passed = bool(_OPERATORS[self.op](float(actual), float(self.value)))
            if not passed:
                reason = f'{self.metric}={float(actual):.4g} 未满足 {self.op} {self.value}'
        return {
            'metric': self.metric,
            'op': self.op,
            'value': float(self.value),
            'actual': None if actual is None else float(actual),
            'passed': passed,
            'note': self.note,
            'reason': reason,
        }


#: 默认门槛（保守起步线；按品种 / 资金规模自行调整 ✓）
DEFAULT_RULES: dict[str, list[Rule]] = {
    'research': [],
    'backtest': [
        Rule('trades', '>=', 30, '交易次数太少 → 统计不显著'),
        Rule('sharpe', '>=', 0.8, '年化夏普下限'),
        Rule('max_drawdown', '>=', -0.25, '最大回撤不超过 25%'),
        Rule('profit_factor', '>=', 1.2, '盈亏比下限'),
    ],
    'robustness': [
        Rule('oos_trades', '>=', 30, '样本外交易次数下限'),
        Rule('oos_sharpe', '>=', 0.5, '样本外夏普下限'),
        Rule('dsr', '>=', 0.95, 'Deflated Sharpe 显著性'),
        Rule('pbo', '<=', 0.10, 'PBO 过拟合概率上限'),
        Rule('param_cv', '<=', 0.50, '最优参数变异系数（越稳越好）'),
    ],
    'papertrade': [
        Rule('signal_match', '>=', 0.95, '信号一致率'),
        Rule('missed_rate', '<=', 0.05, '漏单率上限'),
        Rule('position_match', '>=', 0.95, '持仓同步一致率'),
    ],
    'live': [
        Rule('equity_drawdown', '>=', -0.10, '当前回撤未触及警戒线'),
        Rule('risk_usage', '<=', 1.0, '实际风险 / 风险预算'),
    ],
}


@dataclass
class GateReport:
    """一次门槛检查报告 ✓"""

    stage: str
    passed: bool
    results: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    def failures(self) -> list[dict]:
        return [item for item in self.results if not item['passed']]

    def to_frame(self) -> pd.DataFrame:
        frame = pd.DataFrame(self.results)
        if frame.empty:
            return pd.DataFrame(columns=['metric', 'op', 'value', 'actual',
                                         'passed', 'note', 'reason'])
        return frame[['metric', 'op', 'value', 'actual', 'passed', 'note',
                      'reason']]

    def summary(self) -> dict:
        failures = self.failures()
        return {
            'stage': self.stage,
            'passed': bool(self.passed),
            'n_rules': len(self.results),
            'n_failed': len(failures),
            'failures': [item['reason'] for item in failures if item['reason']],
        }

    def save(self, directory, stem: str | None = None) -> list[str]:
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        stem = stem or f'gate_{self.stage}'
        json_path = root / f'{stem}.json'
        json_path.write_text(json.dumps(
            {'summary': self.summary(), 'rules': self.results,
             'metrics': self.metrics},
            ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        csv_path = root / f'{stem}.csv'
        self.to_frame().to_csv(csv_path, index=False, encoding='utf-8-sig')
        return [str(json_path), str(csv_path)]

    def __bool__(self) -> bool:
        return bool(self.passed)


def check_stage(stage: str, metrics: dict,
                rules: dict[str, list[Rule]] | list[Rule] | None = None,
                allow_missing: bool = False) -> GateReport:
    """检查某一阶段是否达标 ✓

    Args:
        stage: ``STAGE_ORDER`` 之一
        metrics: 指标字典（键名见 :data:`DEFAULT_RULES`）
        rules: 自定义规则（``{stage: [Rule]}`` 或直接 ``[Rule]``）；
            不给就用默认门槛
        allow_missing: 缺指标算通过（只对 ``optional=False`` 的规则也生效，
            一般别开——缺指标就该补数据 ✓）

    Returns:
        :class:`GateReport`
    """
    if stage not in STAGE_ORDER:
        raise ValueError(f'stage 必须是 {STAGE_ORDER} 之一，收到 {stage!r}')
    if rules is None:
        selected = list(DEFAULT_RULES.get(stage, []))
    elif isinstance(rules, dict):
        selected = list(rules.get(stage, []))
    else:
        selected = list(rules)

    results = []
    for rule in selected:
        item = rule.check(metrics)
        if allow_missing and item['reason'] == '指标缺失':
            item['passed'] = True
            item['reason'] = '指标缺失（允许通过）'
        results.append(item)
    passed = all(item['passed'] for item in results)
    return GateReport(stage=stage, passed=passed, results=results,
                      metrics=dict(metrics))


class Pipeline:
    """流水线状态（每个阶段是否通过，落盘成 ``pipeline.json`` ✓）"""

    def __init__(self, root=None):
        self.root = Path(root or Path.cwd() / 'strategy-lab')
        self.path = self.root / 'pipeline.json'
        self.state = self._load()

    # ------------------------------------------------------------------
    def _load(self) -> dict:
        if self.path.is_file():
            try:
                payload = json.loads(self.path.read_text(encoding='utf-8'))
                if isinstance(payload, dict) and isinstance(
                        payload.get('stages'), dict):
                    return payload
            except (json.JSONDecodeError, OSError):               # noqa: PERF203
                pass
        return {'stages': {}, 'updated_at': None}

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.state['updated_at'] = datetime.now().isoformat(timespec='seconds')
        self.path.write_text(
            json.dumps(self.state, ensure_ascii=False, indent=2, default=str),
            encoding='utf-8')

    # ------------------------------------------------------------------
    def check(self, stage: str, metrics: dict, run_id: str | None = None,
              rules=None, allow_missing: bool = False) -> GateReport:
        """检查并**记录**该阶段状态 ✓"""
        report = check_stage(stage, metrics, rules=rules,
                             allow_missing=allow_missing)
        self.state.setdefault('stages', {})[stage] = {
            'passed': bool(report.passed),
            'checked_at': datetime.now().isoformat(timespec='seconds'),
            'run_id': run_id,
            'metrics': {key: (None if isinstance(value, float)
                              and not np.isfinite(value) else value)
                        for key, value in metrics.items()},
            'failures': [item['reason'] for item in report.failures()],
        }
        self.save()
        return report

    def stage_state(self, stage: str) -> dict:
        return dict(self.state.get('stages', {}).get(stage) or {})

    def passed(self, stage: str) -> bool:
        return bool(self.stage_state(stage).get('passed', False))

    def blockers(self, target: str) -> list[str]:
        """``target`` 之前**还没过**的阶段 ✓"""
        if target not in STAGE_ORDER:
            raise ValueError(f'target 必须是 {STAGE_ORDER} 之一')
        position = STAGE_ORDER.index(target)
        required = STAGE_ORDER[1:position]      # research 没有数值门槛
        return [stage for stage in required if not self.passed(stage)]

    def can_advance(self, target: str) -> tuple[bool, list[str]]:
        """能不能进入 ``target`` 阶段 → ``(是否可以, 原因列表)`` ✓"""
        blockers = self.blockers(target)
        if not blockers:
            return True, []
        reasons = []
        for stage in blockers:
            failures = self.stage_state(stage).get('failures') or []
            reasons.append(f'{stage} 未通过：' + '；'.join(failures)
                           if failures else f'{stage} 未检查')
        return False, reasons

    def status(self) -> pd.DataFrame:
        """所有阶段一览 ✓"""
        rows = []
        for stage in STAGE_ORDER:
            state = self.stage_state(stage)
            rows.append({
                'stage': stage,
                'passed': bool(state.get('passed', False)),
                'checked_at': state.get('checked_at', ''),
                'run_id': state.get('run_id') or '',
                'failures': '；'.join(state.get('failures') or []),
            })
        return pd.DataFrame(rows)

    def reset(self, stage: str | None = None) -> None:
        """清空某个阶段（或全部）状态 ✓"""
        if stage is None:
            self.state = {'stages': {}, 'updated_at': None}
        else:
            self.state.setdefault('stages', {}).pop(stage, None)
        self.save()

    def __repr__(self) -> str:
        done = [stage for stage in STAGE_ORDER if self.passed(stage)]
        return f'Pipeline({self.root!r}, passed={done})'
