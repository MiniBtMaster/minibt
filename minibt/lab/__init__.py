"""``minibt.lab`` —— 指标 / 策略开发流水线工具（研究端）

把业界那一套「防止自欺」的方法论做成可直接调用的零件：

| 模块 | 解决什么问题 |
| --- | --- |
| :mod:`minibt.lab.metrics` | 夏普显著吗？试了 N 次还算数吗？（PSR / DSR / PBO / bootstrap） |
| :mod:`minibt.lab.factor` | 这个指标有预测力吗？（IC / ICIR / 分层 / 衰减 / 换手） |
| :mod:`minibt.lab.walkforward` | 样本外还成立吗？（滚动切窗 + 参数稳定性） |
| :mod:`minibt.lab.scan` | 最优参数是平原还是尖峰？（过拟合的直观检查） |
| :mod:`minibt.lab.ledger` | 这次回测用了什么数据 / 参数 / 结果？（台账 + sha256） |
| :mod:`minibt.lab.gates` | 能不能进下一步？（阶段门槛 + 流水线状态） |

一分钟上手::

    import minibt

    report = minibt.lab.evaluate_factor(df['rsi14'], price=df['close'])
    report.summary()
    minibt.lab.check_stage('backtest', {'trades': 52, 'sharpe': 1.1,
                                        'max_drawdown': -0.12,
                                        'profit_factor': 1.4}).passed

依赖只有 numpy / pandas（不拖 scipy、不拖绘图库 ✓），
所以研究脚本、desk、CI 里都能直接用。
"""
from __future__ import annotations

from .factor import (FactorReport, evaluate_factor, factor_correlation,
                     forward_returns, quantile_turnover)
from .features import (CSRankNorm, CSZScoreNorm, FeatureData, FeatureSet,
                       Fillna, MinMaxNorm, PROCESSORS, ProcessInf, Processor,
                       RobustZScoreNorm, ZScoreNorm)
from .panel import (DEFAULT_FIELDS, FactorFrame, Panel, instruments_to_codes)
from .panel_factor import PanelFactorReport, evaluate_panel_factor
from .portfolio import (PortfolioBacktest, PortfolioConfig, PortfolioResult,
                        TopkDropoutStrategy, WeightStrategy, build_report_data)
from .gates import (DEFAULT_RULES, STAGE_ORDER, GateReport, Pipeline, Rule,
                    check_stage)
from .ledger import (STAGES, Ledger, RunRecord, describe_data,
                     metrics_from_stats, sha256_file, strategy_returns)
from .lookahead import (DEFAULT_CUT_FRACTION, MIN_BARS, run_lookahead_check,
                        truncate_frames)
from .snapshots import SnapshotStore, snapshot_summary
from .metrics import (bootstrap_ci, cumulative_returns, deflated_sharpe_ratio,
                      equity_to_returns, expected_max_sharpe, max_drawdown,
                      normal_cdf, normal_ppf, pbo_cscv,
                      probabilistic_sharpe_ratio, sharpe_ratio)
from . import expr
from .expr import Expression, register_catalog
from .scan import ScanTable
from .signal import (SignalReport, combine_factor_frames, evaluate_signal,
                     formula_signal, long_short_portfolio, split_bounds,
                     time_splits)
from .walkforward import (WalkForwardResult, Window, make_windows, walk_forward,
                          walk_forward_optimize)

__all__ = [
    # metrics
    'normal_cdf', 'normal_ppf', 'equity_to_returns', 'cumulative_returns',
    'max_drawdown', 'sharpe_ratio', 'probabilistic_sharpe_ratio',
    'expected_max_sharpe', 'deflated_sharpe_ratio', 'pbo_cscv', 'bootstrap_ci',
    # factor
    'forward_returns', 'quantile_turnover', 'factor_correlation',
    'FactorReport', 'evaluate_factor',
    # panel / features / expression
    'Panel', 'FactorFrame', 'DEFAULT_FIELDS', 'instruments_to_codes',
    'FeatureSet', 'FeatureData', 'Processor', 'Fillna', 'ProcessInf',
    'ZScoreNorm', 'RobustZScoreNorm', 'MinMaxNorm', 'CSRankNorm',
    'CSZScoreNorm', 'PROCESSORS',
    'expr', 'Expression', 'register_catalog',
    'PanelFactorReport', 'evaluate_panel_factor',
    # portfolio
    'PortfolioConfig', 'PortfolioBacktest', 'PortfolioResult',
    'TopkDropoutStrategy', 'WeightStrategy', 'build_report_data',
    # walkforward
    'Window', 'make_windows', 'WalkForwardResult', 'walk_forward',
    'walk_forward_optimize',
    # scan
    'ScanTable',
    # signal workbench
    'SignalReport', 'time_splits', 'split_bounds', 'combine_factor_frames',
    'long_short_portfolio', 'evaluate_signal', 'formula_signal',
    # ledger
    'STAGES', 'sha256_file', 'describe_data', 'strategy_returns',
    'metrics_from_stats', 'RunRecord', 'Ledger',
    # lookahead
    'DEFAULT_CUT_FRACTION', 'MIN_BARS', 'truncate_frames',
    'run_lookahead_check',
    # snapshots
    'SnapshotStore', 'snapshot_summary',
    # gates
    'STAGE_ORDER', 'Rule', 'DEFAULT_RULES', 'GateReport', 'check_stage',
    'Pipeline',
]
