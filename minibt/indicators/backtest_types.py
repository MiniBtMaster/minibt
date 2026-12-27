# -*- coding: utf-8 -*-
"""信号回测结果 / 优化配置类型（P2-1 从 indicators/core.py 拆出）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Optional, Union

import pandas as pd

if TYPE_CHECKING:
    from ..typing_ import OPTTargetType
    from .core import KLine


@dataclass
class OptimizeConfig:
    """## 信号回测参数优化配置（DataClass）

    用于配置 :meth:`IndFrame.signal_backtest` 的参数优化模式。
    将实例传入 ``optimize`` 参数即可启用优化：``ind.signal_backtest(optimize=config)``。

    ### 参数说明：
    - ``params``：**必需**。待优化参数与取值范围，字典格式。
    - ``target``：优化目标指标名（默认 ``'sharpe'``）。
    - ``method``：优化方法 ``'grid'`` 或 ``'optuna'``（默认）。
    - ``weights``：优化目标权重（>0 最大化，<0 最小化）。不设置则最大化所有目标。
    - ``config``：优化器详细配置，见下表。
    - ``n_jobs``：并行线程数，-1 使用全部核心。
    - ``output_dir``：CSV 结果导出目录。

    ### ``params`` 格式说明：
    | 优化方法 | 格式 | 示例 | 说明 |
    |----------|------|------|------|
    | grid / optuna | ``(low, high)`` | ``(5, 30)`` | 仅两个整数 → 推断为 **int** 类型 |
    | grid / optuna | ``(low, high, step)`` | ``(5, 30, 2)`` | 三个数且均为整数 → 推断为 **int** 类型 |
    | grid / optuna | ``(low, high, step)`` | ``(1.5, 3.0, 0.5)`` | 含小数 → 推断为 **float** 类型 |
    | grid / optuna | ``[opt1, opt2, ...]`` | ``['a', 'b']`` | 列表（含字符串）→ **类别型** |

    > **类型推断规则**：当 ``low``、``high`` 及 ``step``（如有）全部为整数或等价于整数的浮点数（如 ``5.0``）时，参数类型自动推断为 ``int``；否则为 ``float``。因此 ``(5, 30)`` 会被正确识别为整数搜索区间，避免均线周期等参数出现小数。

    ### ``config`` 支持参数：
    | 参数 | 类型 | 默认值 | 适用方法 | 说明 |
    |------|------|--------|----------|------|
    | ``n_trials`` | ``int`` | ``100`` | optuna | 贝叶斯优化试验次数 |
    | ``sampler`` | ``str`` | ``'NSGAIISampler'`` | optuna | 采样器名称，可选 ``BaseSampler``、``GridSampler``、``RandomSampler``、``TPESampler``、``CmaEsSampler``、``PartialFixedSampler``、``NSGAIISampler``（多目标推荐，默认）、``NSGAIIISampler``、``MOTPESampler``、``QMCSampler``、``BruteForceSampler``、``IntersectionSearchSpace``、``intersection_search_space`` |
    | ``pruner`` | ``str`` / ``None`` | ``'HyperbandPruner'`` | optuna | 剪枝器名称，可选 ``BasePruner``、``MedianPruner``、``NopPruner``、``PatientPruner``、``PercentilePruner``、``SuccessiveHalvingPruner``、``HyperbandPruner``（默认）、``ThresholdPruner``；设为 ``None`` 关闭剪枝 |
    | ``verbose`` | ``bool`` | ``True`` | optuna | 是否输出 Optuna 详细日志 |
    | ``show_progress_bar`` | ``bool`` | ``True`` | optuna | 是否显示优化进度条 |
    | ``n_jobs`` | ``int`` | ``1`` | 通用 | 并行线程数；当 ``OptimizeConfig.n_jobs`` 为 ``1`` 时，优先取此值 |

    ### 使用示例：::

        # 网格搜索 + 单目标
        config = OptimizeConfig(
            params={'length1': (5, 30, 1), 'length2': (30, 60, 1)},
            target='sharpe', method='grid', n_jobs=4, output_dir='./results',
        )
        result = ind.signal_backtest(optimize=config)

        # Optuna 多目标 + 权重
        config = OptimizeConfig(
            params={'length1': (5, 30), 'length2': (30, 60)},
            target=['sharpe', 'max_drawdown'], weights=(1.0, -1.0),
            config={'n_trials': 100, 'sampler': 'TPESampler'},
        )
        result = ind.signal_backtest(optimize=config)
    """

    params: dict = field(default_factory=lambda: {})     # 待优化参数范围
    target: str | list[str] | OPTTargetType = 'sharpe'   # 优化目标指标
    method: Literal['grid', 'optuna'] = 'optuna'         # 'grid' | 'optuna'
    weights: float | tuple[float] | None = None         # 优化权重
    config: dict[str,] | None = None                    # 优化器配置
    n_jobs: int = 1                                     # 并行线程数
    output_dir: str = ''                                # CSV 输出目录

class OptimizationResult:
    """## 信号回测优化结果容器

    用于存储 optimize=True 模式下的参数优化结果（网格搜索 / Optuna 贝叶斯优化）。
    通过 :meth:`IndFrame.signal_backtest` 方法在 optimize=True 时创建，无需手动实例化。

    ### 核心属性：
    - ``best_params``: 最优参数字典 (dict)
    - ``best_score``: 最优参数对应的主目标值 (float)
    - ``best_metrics``: 最优参数完整指标字典 (dict)
    - ``all_results``: 所有试验结果列表 (list[dict])，仅 grid 模式
    - ``study``: Optuna Study 对象，仅 optuna 模式
    - ``method``: 'grid' | 'optuna'
    - ``target``: 优化目标指标名（单目标时为 str，多目标时为 list[str]）
    - ``result``: 最优参数的 SignalBacktestResult 对象（可选）

    ### 分析接口：
    - ``.pprint()``: 格式化打印最优参数与指标
    - ``.to_dataframe()``: 返回试验结果 DataFrame（grid 模式）或 Optuna trials DataFrame
    - ``.plot_optuna()``: 绘制 Optuna 优化历史图表（仅 optuna 模式）
    """

    def __init__(self, best_params: dict, best_score, best_metrics: dict = None,
                 all_results: list = None, study=None, method: str = 'optuna',
                 target=None, weights=None, result=None):
        self.best_params = best_params
        self.best_score = best_score
        self.best_metrics = best_metrics or {}
        self.all_results = all_results or []
        self.study = study
        self.method = method
        self.target = target
        self.weights = weights
        self.result = result

    def pprint(self):
        """格式化打印最优参数与指标（类似 Strategy.pprint）"""
        from ..other import format_3col_report
        print(f"\n{'='*60}")
        target_str = self.target
        if self.weights is not None:
            if isinstance(self.target, (list, tuple)) and isinstance(self.weights, (list, tuple)):
                w_strs = [f"{t}({'max' if w >= 0 else 'min'},|w|={abs(w):.1f})"
                          for t, w in zip(self.target, self.weights)]
                target_str = f"[{', '.join(w_strs)}]"
            elif isinstance(self.weights, (float, int)):
                target_str = f"{self.target}({'max' if self.weights >= 0 else 'min'},|w|={abs(self.weights):.1f})"
        print(f" 优化方法: {self.method.upper()}  |  目标: {target_str}")
        print(f"{'='*60}")
        print(" 最优参数:")
        for k, v in self.best_params.items():
            print(f"   {k}: {v}")
        print(f"{'='*60}")
        if self.best_metrics:
            display_metrics = {}
            for mk, mv in self.best_metrics.items():
                if mk in ('params', 'trial', 'equity', 'returns', 'error'):
                    continue
                if isinstance(mv, (int, float)):
                    display_metrics[mk] = mv
            if display_metrics:
                metrics_list = [(k, v, "{:.4f}")
                                for k, v in display_metrics.items()]
                print(format_3col_report(metrics_list, "OptimizationResult"))
        elif self.best_score is not None:
            print(f" 加权最优值: {self.best_score:.4f}")
        print(f"{'='*60}")

    def to_dataframe(self) -> 'pd.DataFrame':
        """返回试验结果 DataFrame"""
        if self.study is not None:
            df = self.study.trials_dataframe(
                attrs=('number', 'value', 'params'))
            value_cols = [c for c in df.columns if 'value' in c]
            df.sort_values(by=value_cols, ascending=False,
                           inplace=True, ignore_index=True)
            return df
        elif self.all_results:
            rows = []
            for r in self.all_results:
                row = {}
                if isinstance(self.target, (list, tuple)):
                    for t in self.target:
                        row[t] = r.get(t)
                else:
                    row[self.target] = r.get(self.target)
                row.update({k: v for k, v in r.get('params', {}).items()})
                rows.append(row)
            return pd.DataFrame(rows)
        return pd.DataFrame()

    def plot_optuna(self):
        """绘制 Optuna 优化历史图表（仅 optuna 模式有效）"""
        if self.method != 'optuna' or self.study is None:
            print("仅 Optuna 模式支持绘制优化图表")
            return
        try:
            import optuna.visualization
            if isinstance(self.target, (list, tuple)):
                optuna.visualization.plot_pareto_front(self.study).show()
            else:
                optuna.visualization.plot_optimization_history(
                    self.study).show()
                optuna.visualization.plot_param_importances(self.study).show()
        except Exception as e:
            print(f"Optuna 图表绘制失败: {e}")

    def __repr__(self):
        params_str = ', '.join(f'{k}={v}' for k, v in list(
            self.best_params.items())[:5])
        if len(self.best_params) > 5:
            params_str += '...'
        return (f"OptimizationResult(method={self.method}, target={self.target}, "
                f"best_score={self.best_score}, params={{{params_str}}})")

class SignalBacktestResult:
    """## 信号回测结果容器

    提供统计分析、格式化打印、绘图报告等功能，完全独立于 Strategy/Bt 框架。
    通过 :meth:`IndFrame.signal_backtest` 方法创建，无需手动实例化。

    ### 核心属性：
    - ``profits``: 权益曲线（pd.Series，已对齐时间索引）
    - ``result_df``: 逐笔回测明细 DataFrame（含持仓、盈亏、手续费等）
    - ``init_cash`` / ``total_fee`` / ``total_profit``: 初始资金 / 总手续费 / 总收益
    - ``kline``: 关联的KLine对象
    - ``params``: 回测参数字典

    ### 分析接口：
    - ``.stats``: 返回 :class:`Stats` 统计分析对象
    - ``.qs_plots``: 返回 :class:`QSPlots` 绘图对象
    - ``.pprint()``: 格式化打印核心统计指标（类似 Strategy.pprint）
    - ``.plot()``: 返回 QSPlots 用于绘制收益曲线
    - ``.report(output, show)``: 生成 QuantStats HTML 分析报告
    """

    def __init__(self,
                 result_df: pd.DataFrame,
                 profits: pd.Series,
                 init_cash: float,
                 total_fee: float,
                 total_profit: float,
                 kline: KLine,
                 params: dict):
        self.result_df = result_df
        self.profits = profits
        self.init_cash = init_cash
        self.total_fee = total_fee
        self.total_profit = total_profit
        self.kline = kline
        self.params = params
        self._stats_obj = None
        self._qs_plots_obj = None
        self._net_worth_cache = None
        self._net_worth()
        self.qs_plots()
        self.stats()

    def _net_worth(self):
        """日度收益率序列（QuantStats 标准输入格式）"""
        if self._net_worth_cache is None:
            nw = self.profits.pct_change()
            nw.iloc[0] = 0.
            index = pd.Index(self.kline.datetime.values)
            nw.index = index
            self._net_worth_cache = nw
        return self._net_worth_cache

    def stats(self):
        """获取 :class:`Stats` 统计分析对象，可调用多种指标方法"""
        if self._stats_obj is None:
            from ..strategy.stats import Stats
            self._stats_obj = Stats(
                self.profits,
                index=self.profits.index,
                name='profit',
                available=self.init_cash,
            )
        return self._stats_obj

    def qs_plots(self):
        """获取 :class:`QSPlots` 绘图对象"""
        if self._qs_plots_obj is None:
            from ..strategy.qs_plots import QSPlots
            self._qs_plots_obj = QSPlots(
                self.profits,
                index=self.profits.index,
                name='net_worth',
            )
        return self._qs_plots_obj

    def pprint(self):
        """## 格式化打印回测核心统计指标（类似 ``Strategy.pprint``）

        基于 quantstats 库计算15项核心指标并通过 :func:`format_3col_report` 格式化输出：
        - 收益相关：final return, commission, compounded
        - 风险相关：sharpe, risk, risk/return, max_drawdown
        - 质量相关：profit_factor, profit_ratio, win_rate
        - 频率/幅度：wins, losses, avg_return, avg_win, avg_loss

        若收益曲线无变化（可能无交易发生），输出提示信息。
        """
        # 兼容不同版本的 quantstats API
        try:
            from quantstats import stats as qs_stats  # quantstats >= 1.0
        except ImportError:
            import quantstats as qs_stats  # 旧版回退

        profits = pd.Series(self.profits).diff().fillna(0.)
        returns = self._net_worth()

        if len(profits.unique()) <= 1:
            print("无有效收益数据（收益曲线无变化），回测可能无交易发生")
            return

        final_return = profits.sum()
        comm = self.total_fee
        compounded = qs_stats.comp(returns)
        sharpe = qs_stats.sharpe(returns)
        max_dd = qs_stats.max_drawdown(returns)
        value_at_risk = qs_stats.value_at_risk(returns)
        risk_return_ratio = qs_stats.risk_return_ratio(returns)
        profit_factor = qs_stats.profit_factor(returns)
        profit_ratio = qs_stats.profit_ratio(returns)
        win_rate = qs_stats.win_rate(returns)
        wins = len(profits[profits > 0.])
        losses = len(profits[profits < 0.])
        avg_return = qs_stats.avg_return(profits)
        avg_win = qs_stats.avg_win(profits)
        avg_loss = qs_stats.avg_loss(profits)

        from ..other import format_3col_report

        metrics = [
            ("final return", final_return, "{:.2f}"),
            ("commission", comm, "{:.2f}"),
            ("compounded", compounded, "{:.2%}"),
            ("sharpe", sharpe, "{:.4f}"),
            ("risk", value_at_risk, "{:.4f}"),
            ("risk/return", risk_return_ratio, "{:.4f}"),
            ("max_drawdown", abs(max_dd), "{:.4%}"),
            ("profit_factor", profit_factor, "{:.4f}"),
            ("profit_ratio", profit_ratio, "{:.4f}"),
            ("win_rate", win_rate, "{:.4%}"),
            ("wins", wins, "{:d}"),
            ("losses", losses, "{:d}"),
            ("avg_return", avg_return, "{:.6f}"),
            ("avg_win", avg_win, "{:.6f}"),
            ("avg_loss", avg_loss, "{:.6f}"),
        ]
        print(format_3col_report(metrics, "SignalBacktest"))

    def plot(self):
        """## 返回QSPlots绘图对象

        可调用该对象上的 quantstats 绘图方法：
        - ``.returns()``: 收益率曲线
        - ``.drawdown()``: 回撤曲线
        - ``.histogram()``: 收益率分布直方图
        - ``.monthly_heatmap()``: 月度收益热力图
        - ``.rolling_sharpe()``: 滚动夏普比率
        - ``.yearly_returns()``: 年度收益率
        - ``.distribution()``: 收益分布图

        Returns:
            QSPlots: quantstats 绘图对象
        """
        return self.qs_plots

    def report(self, output=None, show=False):
        """## 生成 QuantStats HTML 分析报告

        基于 quantstats 库生成完整的量化分析报告（HTML格式），包含：
        - 收益表现分析
        - 风险指标分析
        - 交易行为分析
        - 可视化图表（收益曲线、回撤曲线等）

        Args:
            output (str, optional): 输出文件路径。默认保存至当前目录的 ``signal_backtest_report.html``
            show (bool): 生成后是否在浏览器中自动打开。默认 False
        """
        import os

        if output is None:
            output = os.path.join(os.getcwd(), 'signal_backtest_report.html')

        out_dir = os.path.dirname(output)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        import quantstats.reports as qs_reports
        qs_reports.html(self._net_worth, output=output)

        print(f"报告已保存至: {output}")

        if show:
            import webbrowser
            webbrowser.open(f"file://{output}")

    def __repr__(self):
        return (
            f"SignalBacktestResult(\n"
            f"  init_cash={self.init_cash:,.0f},\n"
            f"  final_equity={self.total_profit:,.2f},\n"
            f"  total_return={self.total_profit - self.init_cash:,.2f}, "
            f"({(self.total_profit / self.init_cash - 1) * 100:.2f}%),\n"
            f"  total_fee={self.total_fee:,.2f},\n"
            f"  n_bars={len(self.profits)}\n"
            f")"
        )

