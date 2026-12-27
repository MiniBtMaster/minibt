"""工作流（``minibt.lab.workflow``）：一条配置跑完研究流水线

**数据 → 特征 → 信号（模型 / 表达式）→ 组合 → 报告 → 台账**。

```python
from minibt.lab import workflow

result = workflow.run({
    'name': 'mom20_top3',
    'data': {'paths': {'pp2701': 'DCE_pp2701_60',
                       'l2701': 'DCE_l2701_60'}},
    'label': 'Ref($close, -2) / Ref($close, -1) - 1',
    'signal': 'CSRank(Ref($close, 20) / $close - 1)',
    'portfolio': {'topk': 3, 'n_drop': 1, 'limit_threshold': 0.095},
    'charts': ['group_cum', 'distribution', 'ic', 'monthly_ic',
               'ic_hist', 'qq', 'autocorr'],
    'ledger': {'root': 'strategy-lab'},
})
print(result.summary)
```

也支持 YAML::

    minibt lab workflow --config strategy-lab/workflows/mom20.yaml

带模型（预测分数 → 组合）::

    'features': {'mom20': 'Ref($close, 20) / $close - 1',
                 'rsi14': 'RSI($close, 14)'},
    'processors': ['robust_zscore', 'cs_rank'],
    'segments': {'train': ['2025-01-01', '2025-09-30'],
                 'test': ['2025-10-01', '2025-12-31']},
    'model': {'kind': 'hist_gradient_boosting', 'params': {'max_iter': 200}},

跑完会：

* 生成因子图表（HTML）到 ``<output>/charts/``；
* 生成组合报告（图 7）到 ``<output>/portfolio.html``；
* 结果 JSON / 信号 / 配置写进 ``<output>/``；
* 指标写进台账（``runs.jsonl``），同一份配置重复跑不会重复写 ✓。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .expr import Expression, register_catalog
from .features import PROCESSORS, FeatureData, FeatureSet
from .ledger import Ledger
from .models import make_model
from .panel import Panel
from .panel_factor import PanelFactorReport, evaluate_panel_factor
from .portfolio import PortfolioResult

__all__ = ['WorkflowResult', 'run', 'load_config', 'describe']


@dataclass
class WorkflowResult:
    """一次工作流的全部产物 ✓"""

    name: str
    config: dict
    panel: Panel
    signal: pd.DataFrame
    feature_data: FeatureData | None = None
    panel_report: PanelFactorReport | None = None
    portfolio: PortfolioResult | None = None
    charts: dict[str, str] = field(default_factory=dict)
    ledger_id: str = ''
    output: str = ''
    summary: dict = field(default_factory=dict)

    def save(self, directory=None) -> list[str]:
        root = Path(directory or self.output)
        root.mkdir(parents=True, exist_ok=True)
        paths = []
        signal_path = root / 'signal.csv'
        self.signal.to_csv(signal_path, encoding='utf-8-sig')
        paths.append(str(signal_path))
        config_path = root / 'config.json'
        config_path.write_text(json.dumps(self.config, ensure_ascii=False,
                                          indent=2, default=str),
                               encoding='utf-8')
        paths.append(str(config_path))
        summary_path = root / 'result.json'
        summary_path.write_text(json.dumps(self.summary, ensure_ascii=False,
                                           indent=2, default=str),
                                encoding='utf-8')
        paths.append(str(summary_path))
        return paths


def load_config(config) -> dict:
    """dict / YAML 路径 / JSON 路径 → 配置字典 ✓"""
    if isinstance(config, dict):
        return dict(config)
    text = str(config).strip()
    if text.startswith('{'):
        payload = json.loads(text)
        if not isinstance(payload, dict):
            raise ValueError('配置 JSON 必须是对象')
        return payload
    path = Path(text)
    if not path.is_file():
        raise FileNotFoundError(f'找不到工作流配置：{config}')
    text = path.read_text(encoding='utf-8')
    if path.suffix.lower() in ('.json',):
        return json.loads(text)
    try:
        import yaml
    except Exception as error:                                   # noqa: BLE001
        raise ImportError('YAML 配置需要 pyyaml：pip install pyyaml') from error
    payload = yaml.safe_load(text)
    if not isinstance(payload, dict):
        raise ValueError('配置文件必须是字典')
    return payload


def _processors(items) -> list:
    processors = []
    for item in items or []:
        if isinstance(item, str):
            key = item.strip().lower()
            if key not in PROCESSORS:
                raise ValueError(f'未知处理器 {item!r}：{list(PROCESSORS)}')
            processors.append(PROCESSORS[key]())
            continue
        if isinstance(item, dict):
            kind = str(item.get('kind') or item.get('name') or '').lower()
            if kind not in PROCESSORS:
                raise ValueError(f'未知处理器 {kind!r}')
            params = {key: value for key, value in item.items()
                      if key not in ('kind', 'name')}
            processors.append(PROCESSORS[kind](**params))
            continue
        processors.append(item)
    return processors


def _segments(config: dict) -> dict[str, tuple]:
    segments = {}
    for name, value in (config.get('segments') or {}).items():
        if isinstance(value, (list, tuple)) and len(value) == 2:
            segments[str(name)] = (value[0], value[1])
        else:
            raise ValueError(f'segments[{name!r}] 必须是 [start, end]')
    return segments


def _model_signal(feature_data: FeatureData, model, segments,
                  name: str = 'model') -> tuple[pd.DataFrame, str]:
    """训练 + 预测 → 宽表信号（dates × instruments）✓"""
    train = 'train' if 'train' in segments else None
    if train is None:
        raise ValueError('用模型时 segments 必须有 train')
    x_train, y_train = feature_data.split('train')
    model.fit(x_train, y_train)
    target = 'test' if 'test' in segments else 'train'
    features, _ = feature_data.split(target)
    if features.empty:
        # 测试段落在数据之外（配置写错 / 数据太短）→ 退回全样本预测，
        # 并在 summary 里由调用方看到 target=train（不静默假装有样本外 ✗）
        target = 'all'
        features = feature_data.features
    prediction = model.predict(features)
    series = pd.Series(prediction, index=features.index, name=name)
    frame = series.unstack('instrument')
    return frame.sort_index(), target


def _data_entries(source) -> list[dict]:
    """数据源 → 台账条目（路径 + sha256）✓"""
    from .ledger import describe_data

    entries = []
    if isinstance(source, dict):
        paths = source.get('paths') or source.get('names')
        if isinstance(paths, dict):
            for name, value in paths.items():
                text = str(value)
                entry = (describe_data(text) if os.path.isfile(text)
                         else {'path': text})
                entry['instrument'] = str(name)
                entries.append(entry)
        elif source.get('path'):
            text = str(source['path'])
            entry = (describe_data(text) if os.path.isfile(text)
                     else {'path': text})
            entries.append(entry)
    elif isinstance(source, str):
        entry = (describe_data(source) if os.path.isfile(source)
                 else {'path': source})
        entries.append(entry)
    return entries


def _metrics_of(result) -> dict:
    """PortfolioResult / AllocationResult → metrics dict ✓"""
    metrics = getattr(result, 'metrics', None)
    if callable(metrics):
        return {key: float(value) for key, value in metrics().items()}
    return dict(metrics or {})


def _report_normal_of(result):
    """PortfolioResult 是属性，AllocationResult 是方法 ✓"""
    normal = getattr(result, 'report_normal', None)
    return normal() if callable(normal) else normal


def _format_string(value, params: dict) -> str:
    if not isinstance(value, str):
        return value
    try:
        return value.format(**params)
    except (KeyError, IndexError, ValueError):
        return value


def _deep_format(value, params: dict):
    """把配置里的 ``{placeholder}`` 用参数替换（递归 dict / list ✓）"""
    if isinstance(value, dict):
        return {key: _deep_format(item, params)
                for key, item in value.items()}
    if isinstance(value, list):
        return [_deep_format(item, params) for item in value]
    if isinstance(value, tuple):
        return tuple(_deep_format(item, params) for item in value)
    if isinstance(value, str):
        return _format_string(value, params)
    return value


def _param_values(value) -> list:
    """参数取值：list = 离散；range / (start, stop, step) = 区间（含 stop）✓"""
    if isinstance(value, range):
        return list(value)
    if isinstance(value, tuple):
        if len(value) == 3 and all(isinstance(item, (int, float))
                                   for item in value):
            start, stop, step = value
            if step == 0:
                raise ValueError('参数步长不能为 0')
            values = []
            current = start
            while (step > 0 and current <= stop + 1e-12) or (step < 0 and current >= stop - 1e-12):
                values.append(current)
                current += step
            return values
        return list(value)
    if isinstance(value, list):
        return list(value)
    return [value]


def _param_grid(params: dict) -> list[dict]:
    """``{'window': [5,10], 'topk': (2,4,1)}`` → 所有组合 ✓"""
    import itertools

    if not params:
        return [{}]
    keys = list(params)
    values = [_param_values(params[key]) for key in keys]
    return [dict(zip(keys, combo)) for combo in itertools.product(*values)]


def _portfolio_spec(spec: dict) -> dict:
    return dict(spec or {})


def _portfolio_result(panel, signal, spec: dict):
    from .portfolio import PortfolioBacktest, PortfolioConfig

    def _number(key, default):
        value = spec.get(key, default)
        return float(default) if value in (None, '') else float(value)

    config = PortfolioConfig(
        topk=int(_number('topk', 5)),
        n_drop=int(_number('n_drop', 1)),
        rebalance=int(_number('rebalance', 1)),
        shift=int(_number('shift', 1)),
        open_cost=_number('open_cost', 0.0005),
        close_cost=_number('close_cost', 0.0015),
        min_cost=_number('min_cost', 0.0),
        limit_threshold=(None if spec.get('limit_threshold') in (None, '')
                         else _number('limit_threshold', 0.095)),
        periods=int(_number('periods', 252)),
    )
    return PortfolioBacktest(config).run(panel, signal)


def _build_signal(panel, config: dict, params: dict):
    formatted = _deep_format(config, params)
    expression = formatted.get('signal')
    if not expression:
        raise ValueError('optimize / walk_forward 需要 signal 表达式')
    return Expression(str(expression)).evaluate(panel)


def _objective_value(metrics: dict, objective: str,
                     maximize=None) -> float:
    if objective not in metrics:
        raise ValueError(f'目标 {objective!r} 不在组合指标里：{list(metrics)}')
    value = float(metrics[objective])
    if maximize is None:
        maximize = objective not in ('max_drawdown', 'cost_total',
                                     'turnover_mean')
    return value if maximize else -value


def _optimize(panel, config: dict):
    """网格搜索（目标 = 组合指标）→ ``(best_params, trials)`` ✓"""
    optimize = dict(config.get('optimize') or {})
    grid = _param_grid(dict(optimize.get('params') or {}))
    if not grid:
        raise ValueError('optimize.params 为空')
    objective = str(optimize.get('objective') or 'sharpe')
    maximize = optimize.get('maximize')
    spec = _portfolio_spec(config.get('portfolio') or {})

    trials = []
    for params in grid:
        signal = _build_signal(panel, config, params)
        result = _portfolio_result(panel, signal, _deep_format(spec, params))
        metrics = result.metrics()
        score = _objective_value(metrics, objective, maximize)
        row = dict(params)
        row['score'] = score
        row.update({key: float(value) for key, value in metrics.items()})
        trials.append(row)
    trials.sort(key=lambda item: item['score'], reverse=True)
    if not trials:
        raise ValueError('optimize 没有产生任何 trial')
    best = {key: trials[0][key] for key in (optimize.get('params') or {})}
    return best, trials


def _series_metrics(net: pd.Series, periods: int = 252) -> dict:
    net = net.dropna()
    n = max(1, len(net))
    total = float((1.0 + net).prod() - 1.0)
    annual = (-1.0 if total <= -1.0
              else (1.0 + total) ** (periods / n) - 1.0)
    std = float(net.std(ddof=1)) if n > 1 else float('nan')
    sharpe = float(net.mean() / std * np.sqrt(periods)
                   ) if std else float('nan')
    equity = (1.0 + net).cumprod()
    mdd = float((equity / equity.cummax() - 1.0).min()) if n else float('nan')
    return {'n_days': int(n), 'total_return': total, 'annual_return': annual,
            'sharpe': sharpe, 'max_drawdown': mdd}


def _walk_forward(panel, config: dict):
    """walk-forward + 每窗网格搜索（返回 summary + 表格 ✓）"""
    from .walkforward import make_windows

    walk = dict(config.get('walk_forward') or {})
    if not walk:
        raise ValueError('walk_forward 配置为空')
    if not (config.get('optimize') or {}).get('params'):
        raise ValueError('walk_forward 需要 optimize.params（每窗选参）')
    if not config.get('portfolio'):
        raise ValueError('walk_forward 需要 portfolio')
    train = int(walk.get('train') or 0)
    test = int(walk.get('test') or 0)
    step = walk.get('step')
    periods = int((config.get('portfolio') or {}).get('periods') or 252)
    dates = panel.dates
    windows = make_windows(len(dates), train=train, test=test, step=step)
    if not windows:
        raise ValueError('数据太短，walk_forward 没有窗口')

    pieces = []
    records = []
    for window in windows:
        train_panel = panel.slice(dates[window.train_start],
                                  dates[window.train_end - 1])
        combined = panel.slice(dates[window.train_start],
                               dates[window.test_end - 1])
        best, trials = _optimize(train_panel, config)
        signal = _build_signal(combined, config, best)
        result = _portfolio_result(combined, signal,
                                   _deep_format(config['portfolio'], best))
        test_dates = dates[window.test_start:window.test_end]
        rows = result.report_normal.reindex(test_dates).dropna(how='all')
        net = rows['return'] - rows['cost']
        pieces.append(net)
        records.append({
            'window': window.index,
            'train_start': str(dates[window.train_start]),
            'train_end': str(dates[window.train_end - 1]),
            'test_start': str(dates[window.test_start]),
            'test_end': str(dates[window.test_end - 1]),
            **{f'param_{key}': value for key, value in best.items()},
            'train_score': float(trials[0]['score']),
            'test_return': float((1.0 + net).prod() - 1.0),
            'test_sharpe': _series_metrics(net, periods)['sharpe'],
        })
    oos = pd.concat(pieces).sort_index()
    oos = oos[~oos.index.duplicated(keep='first')]
    summary = _series_metrics(oos, periods)
    summary.update({
        'n_windows': len(windows),
        'train': train, 'test': test, 'step': step or test,
        'oos': oos,
        'windows': pd.DataFrame(records),
    })
    return summary, {
        'oos': oos.rename('returns').to_frame(),
        'windows': summary['windows'],
    }


def run(config, *, root=None, record: bool = True,
        theme: str = 'dark') -> WorkflowResult:
    """执行工作流 ✓

    Args:
        config: dict 或 YAML/JSON 路径（见模块文档）
        root: 输出 / 台账根目录（默认从配置或当前目录 ``strategy-lab``）
        record: 是否写台账
        theme: 图表主题（dark / light）
    """
    from . import report as lab_report

    config = load_config(config)
    name = str(config.get('name') or 'workflow')
    base = Path(root or config.get('root') or
                Path.cwd() / 'strategy-lab')
    output = Path(config.get('output') or base / 'workflow' / name)
    output.mkdir(parents=True, exist_ok=True)

    # 1) 数据
    source = config.get('data')
    if not source:
        raise ValueError('配置缺少 data')
    panel = Panel.from_source(source)

    # 2) 特征 / 模型 / 信号
    segments = _segments(config)
    try:
        register_catalog(only=(
            'rsi', 'sma', 'ema', 'atr', 'macd', 'bbands', 'cci', 'adx',
            'obv', 'mfi', 'roc', 'stoch', 'willr'))
    except Exception:                                            # noqa: BLE001
        pass

    feature_data = None
    predict_target = None
    effective_config = None
    model = make_model(config.get('model'))
    if model is not None:
        features = config.get('features')
        if not features:
            raise ValueError('用模型时必须给 features')
        if not config.get('label'):
            raise ValueError('用模型时必须给 label（预测目标）')
        feature_set = FeatureSet(
            features=dict(features),
            label=config.get('label'),
            processors=_processors(config.get('processors')))
        fit_range = config.get('fit_range')
        if fit_range and len(fit_range) == 2:
            fit_range = (fit_range[0], fit_range[1])
        else:
            fit_range = segments.get('train')
        feature_data = feature_set.fit_transform(
            panel, fit_range=fit_range, segments=segments)
        signal, predict_target = _model_signal(
            feature_data, model, segments, name='score')
    elif config.get('signals'):
        # 多因子合成：先合成，再走后续流程 ✓
        if config.get('optimize'):
            raise ValueError('signals 多因子合成暂不支持 optimize 段')
        from .allocation import combine_signals

        frames = {}
        for name_, value in dict(config['signals']).items():
            frames[str(name_)] = Expression(str(value)).evaluate(panel)
        signal = combine_signals(frames,
                                 weights=config.get('signal_weights'))
        effective_config = dict(config)
        effective_config['signal'] = f'combine_signals({list(frames)})'
    else:
        initial_config = config
        if config.get('optimize'):
            # 用每个参数的第一个值先算一版信号（只为确定有效日期区间）✓
            defaults = {key: _param_values(value)[0] for key, value in
                        (config['optimize'].get('params') or {}).items()}
            initial_config = _deep_format(config, defaults)
        expression = initial_config.get('signal')
        if not expression:
            raise ValueError('没有 model 时必须给 signal 表达式')
        signal = Expression(str(expression)).evaluate(panel)

    # ★ 信号可能只覆盖一段（模型用 test 段预测）→ 后续分析 / 组合只跑这段，
    #   否则前面几十天「没有信号」会把净值和换手摊薄（看起来像 bug ✗）
    valid_dates = signal.dropna(how='all').index
    if len(valid_dates) == 0:
        raise ValueError('信号全是 NaN（检查表达式 / 模型 segments）')
    panel = panel.slice(valid_dates[0], valid_dates[-1])
    signal = signal.reindex(index=panel.dates, columns=panel.instruments)

    # 2.5) 参数优化 / walk-forward（可选）
    if effective_config is None:
        effective_config = config
    optimize_summary = None
    walkforward_summary = None
    if config.get('optimize'):
        if model is not None:
            raise ValueError('optimize 只支持表达式信号（模型参数请单独调）')
        if not config.get('portfolio'):
            raise ValueError('optimize 需要 portfolio（目标来自组合指标）')
        best_params, trials = _optimize(panel, config)
        effective_config = _deep_format(config, best_params)
        signal = _build_signal(panel, effective_config, {})
        optimize_summary = {
            'best': best_params,
            'objective': str((config.get('optimize') or {}).get('objective')
                             or 'sharpe'),
            'n_trials': len(trials),
            'score': float(trials[0]['score']),
            'table': trials[:30],
        }
        pd.DataFrame(trials).to_csv(output / 'optimization.csv',
                                    encoding='utf-8-sig')
        (output / 'optimization.json').write_text(json.dumps(
            {'best': best_params, 'trials': trials}, ensure_ascii=False,
            indent=2, default=str), encoding='utf-8')

    if config.get('walk_forward'):
        walkforward_summary, frames = _walk_forward(panel, config)
        for name_, frame in frames.items():
            frame.to_csv(output / f'walkforward_{name_}.csv',
                         encoding='utf-8-sig')
        (output / 'walkforward.json').write_text(json.dumps(
            {key: value for key, value in walkforward_summary.items()
             if key not in ('oos', 'windows')},
            ensure_ascii=False, indent=2, default=str), encoding='utf-8')

    # 3) 因子评估（7 张图的数据）
    label = effective_config.get('label')
    if label:
        label_wide = Expression(str(label)).evaluate(panel,
                                                     allow_future=True)
    else:
        label_wide = panel.returns(int(config.get('horizon') or 1))
    panel_report = evaluate_panel_factor(
        signal, label=label_wide, name=name,
        n_groups=int(config.get('n_groups') or 5),
        lag=int(config.get('lag') or 0),
        ic_window=int(config.get('ic_window') or 60))

    # 4) 组合回测（优化后的 effective_config；可选多策略加权 ✓）
    portfolio = None
    allocation_summary = None
    allocation_spec = dict(config.get('allocation') or {})
    strategies = allocation_spec.get('strategies')
    if strategies:
        from .allocation import combine_portfolios

        results = {}
        for item in strategies:
            item = dict(item or {})
            name_ = str(item.get('name') or f'strategy{len(results)}')
            expression_ = item.get('signal') or effective_config.get('signal')
            strategy_signal = (Expression(str(expression_)).evaluate(panel)
                               if expression_ else signal)
            spec = item.get('portfolio') or effective_config.get('portfolio')
            if not spec:
                raise ValueError(f'allocation.strategies[{name_}] 缺 portfolio')
            results[name_] = _portfolio_result(panel, strategy_signal,
                                               dict(spec))
        allocation_kwargs = {
            'method': str(allocation_spec.get('method') or 'equal'),
            'window': int(allocation_spec.get('window') or 60),
            'rebalance': int(allocation_spec.get('rebalance') or 1),
            'cost': float(allocation_spec.get('cost') or 0.0),
            'budgets': allocation_spec.get('budgets'),
            'min_weight': allocation_spec.get(
                'min_weight', allocation_spec.get('asset_min')),
            'max_weight': allocation_spec.get(
                'max_weight', allocation_spec.get('asset_max')),
            'turnover_limit': allocation_spec.get(
                'turnover_limit', allocation_spec.get('max_turnover')),
            'risk_aversion': float(
                allocation_spec.get('risk_aversion') or 2.0),
            'rf': float(allocation_spec.get('rf') or 0.0),
            'allow_short': bool(allocation_spec.get('allow_short')),
            'benchmark': allocation_spec.get('benchmark'),
            'benchmark_weights': allocation_spec.get('benchmark_weights'),
            'custom_file': str(allocation_spec.get('custom_file') or ''),
            'custom_params': allocation_spec.get('custom_params'),
            'n_clusters': allocation_spec.get('n_clusters'),
        }
        portfolio = combine_portfolios(results, **allocation_kwargs)
        allocation_summary = {
            'method': portfolio.method,
            'strategies': list(results),
            'weights': {str(key): float(value)
                        for key, value in portfolio.weights.iloc[-1].items()},
            'metrics': {
                key: (float(value) if isinstance(value, (int, float))
                      and not isinstance(value, bool) else value)
                for key, value in portfolio.metrics.items()
            },
            'constraints': portfolio.constraints,
        }
        pd.DataFrame(allocation_summary['weights'], index=['weight']).T.to_csv(
            output / 'allocation_weights.csv', encoding='utf-8-sig')
    elif effective_config.get('portfolio'):
        portfolio = _portfolio_result(panel, signal,
                                      dict(effective_config['portfolio']))

    # 5) 图表
    charts = {}
    wanted = config.get('charts')
    if wanted is None:
        wanted = ['group_cum', 'distribution', 'ic', 'monthly_ic',
                  'ic_hist', 'qq', 'autocorr']
    if wanted:
        chart_dir = output / 'charts'
        charts = lab_report.save_charts(panel_report, chart_dir,
                                        theme=theme, prefix=name,
                                        include=list(wanted))
    if portfolio is not None:
        chart_path = output / 'portfolio.html'
        lab_report.portfolio_report(_report_normal_of(portfolio)).save_html(
            str(chart_path))
        charts['portfolio'] = str(chart_path)

    # 5.5) RL 仓位研究（可选：训练 / 多 seed / walk-forward）
    rl_summary = None
    rl_cfg = dict(config.get('rl') or {})
    if rl_cfg:
        from . import rl_train
        from .rl_env import PositionEnv, PositionEnvConfig

        instrument = str(rl_cfg.get('instrument')
                         or (panel.instruments[0] if panel.instruments else ''))
        env = PositionEnv.from_panel(
            panel, instrument=instrument,
            features=rl_cfg.get('features'),
            config=PositionEnvConfig(
                window=int(rl_cfg.get('window') or 20),
                positions=tuple(rl_cfg.get('positions') or (0.0, 0.5, 1.0)),
                open_cost=float(rl_cfg.get('open_cost') or 0.0005),
                close_cost=float(rl_cfg.get('close_cost') or 0.0015),
                turnover_penalty=float(rl_cfg.get('turnover_penalty') or 0.0),
                drawdown_penalty=float(rl_cfg.get('drawdown_penalty') or 0.0),
                seed=int(rl_cfg.get('seed') or 0)))
        train_cfg = rl_train.RlTrainConfig(
            horizon=int(rl_cfg.get('horizon') or 256),
            loops=int(rl_cfg.get('loops') or 2),
            net_dims=tuple(rl_cfg.get('net_dims') or (64, 64)),
            seed=int(rl_cfg.get('seed') or 0))
        seeds = tuple(rl_cfg.get('seeds') or (0, 1, 2))
        if rl_cfg.get('walk_forward'):
            walk_cfg = dict(rl_cfg['walk_forward'])
            rl_result = rl_train.walk_forward_rl(
                env, train_cfg,
                train=int(walk_cfg.get('train') or 300),
                test=int(walk_cfg.get('test') or 60),
                step=walk_cfg.get('step'), seeds=seeds)
            rl_result['windows'].to_csv(output / 'rl_windows.csv',
                                        encoding='utf-8-sig')
            rl_result['seeds'].to_csv(output / 'rl_seeds.csv',
                                      encoding='utf-8-sig')
            rl_result['oos_returns'].rename('returns').to_csv(
                output / 'rl_oos.csv', encoding='utf-8-sig')
            rl_summary = {'mode': 'walk_forward',
                          **{key: value for key, value in
                             rl_result['summary'].items()}}
        else:
            rl_result = rl_train.train_multi_seed(
                env, train_cfg, seeds=seeds,
                train_range=tuple(rl_cfg['train_range'])
                if rl_cfg.get('train_range') else None,
                test_range=tuple(rl_cfg['test_range'])
                if rl_cfg.get('test_range') else None)
            rl_result['seeds'].to_csv(output / 'rl_seeds.csv',
                                      encoding='utf-8-sig')
            rl_result['oos_returns'].rename('returns').to_csv(
                output / 'rl_oos.csv', encoding='utf-8-sig')
            rl_summary = {'mode': 'multi_seed',
                          'summary': rl_result['summary']}
        (output / 'rl.json').write_text(json.dumps(
            rl_summary, ensure_ascii=False, indent=2, default=str),
            encoding='utf-8')

    # 6) 台账
    metrics = {}
    if portfolio is not None:
        metrics.update(_metrics_of(portfolio))
    if rl_summary is not None:
        if rl_summary.get('mode') == 'walk_forward':
            metrics.update({
                'rl_oos_sharpe': float(rl_summary.get('sharpe') or 0.0),
                'rl_oos_return': float(rl_summary.get('total_return') or 0.0),
                'rl_n_windows': int(rl_summary.get('n_windows') or 0),
            })
        else:
            summary_ = rl_summary.get('summary') or {}
            total = summary_.get('total_return') or {}
            metrics['rl_seed_mean_return'] = float(total.get('mean') or 0.0)
            metrics['rl_seed_std_return'] = float(total.get('std') or 0.0)
    metrics.update({'ic_mean': float(panel_report.summary.get('ic_mean') or 0.0),
                    'rank_ic_mean': float(
                        panel_report.summary.get('rank_ic_mean') or 0.0)})
    if optimize_summary is not None:
        metrics['optimize_score'] = float(optimize_summary['score'])
    if walkforward_summary is not None:
        metrics.update({
            'wf_oos_sharpe': float(walkforward_summary['sharpe']),
            'wf_oos_return': float(walkforward_summary['total_return']),
            'wf_n_windows': int(walkforward_summary['n_windows']),
        })
    ledger_id = ''
    if record:
        ledger_root = (config.get('ledger') or {}).get('root') or base
        ledger = Ledger(ledger_root)
        record_obj = ledger.record(
            stage=str(config.get('stage') or 'backtest'),
            strategy=name,
            params={'signal': effective_config.get('signal'),
                    'features': config.get('features'),
                    'label': label,
                    'processors': config.get('processors'),
                    'portfolio': effective_config.get('portfolio'),
                    'optimize': config.get('optimize'),
                    'walk_forward': config.get('walk_forward'),
                    'signals': config.get('signals'),
                    'allocation': config.get('allocation'),
                    'rl': config.get('rl'),
                    'model': config.get('model')},
            metrics=metrics,
            data=_data_entries(source),
            artifacts=list(charts.values()),
            tags=['workflow'],
            notes=str(config.get('notes') or ''))
        ledger_id = record_obj.run_id

    summary = {
        'name': name,
        'mode': panel_report.mode,
        'n_instruments': len(panel.instruments),
        'n_dates': len(panel.dates),
        'signal': {'min': float(signal.min().min()),
                   'max': float(signal.max().max())},
        'metrics': metrics,
        'charts': charts,
        'ledger_id': ledger_id,
        'output': str(output),
        'model': getattr(model, 'kind', None) if model is not None else None,
        'predict_target': predict_target,
        'optimize': ({key: value for key, value in optimize_summary.items()
                      if key != 'table'} if optimize_summary else None),
        'walk_forward': ({key: value for key, value in
                          walkforward_summary.items()
                          if key not in ('oos', 'windows')}
                         if walkforward_summary else None),
        'effective_signal': effective_config.get('signal'),
        'effective_portfolio': effective_config.get('portfolio'),
        'allocation': allocation_summary,
        'rl': rl_summary,
    }
    result = WorkflowResult(
        name=name, config=config, panel=panel, signal=signal,
        feature_data=feature_data, panel_report=panel_report,
        portfolio=portfolio, charts=charts, ledger_id=ledger_id,
        output=str(output), summary=summary)
    result.save()
    return result


def describe() -> dict:
    """工作流配置字段说明（desk / 文档共用 ✓）"""
    return {
        'data': "{'paths': {...}} / {'path': ...} / 长表",
        'signal': '因子表达式（没有 model 时必填）',
        'features': '特征表达式字典（用 model 时必填）',
        'label': '标签表达式（默认 Ref($close,-2)/Ref($close,-1)-1）',
        'processors': "['robust_zscore', 'cs_rank']",
        'model': "{'kind': 'hist_gradient_boosting', 'params': {...}}",
        'segments': "{'train': [start, end], 'test': [start, end]}",
        'portfolio': "{'topk': 5, 'n_drop': 1, 'limit_threshold': 0.095}",
        'charts': '要生成的图（默认 7 张 + portfolio）',
        'ledger': "{'root': 'strategy-lab'}",
    }
