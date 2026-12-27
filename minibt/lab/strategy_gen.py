"""根据因子分析结果生成 minibt ``Strategy`` 源码。

目标是让「因子分析 → 策略回测 → 参数优化」不再手写模板：

* 单合约：一个 KLine，因子时序信号；
* 多合约：多个 KLine，共用同一个 Strategy 账户；
* 因子 / 信号只在 ``__init__`` **计算一次**，``next()`` 只读预计算目标仓位；
* 默认期货多空、股票只做多；方向可覆盖；
* 自动生成 ``op_config`` 参数范围，也允许调用方覆盖。

生成的文件可直接 ``Bt().addstrategy(path).run()``。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

__all__ = ['StrategySpec', 'generate_source', 'write_strategy']


def _literal(value: Any) -> str:
    return repr(value)


class StrategySpec:
    """生成策略所需的最小描述（可被配置覆盖）"""

    def __init__(self, payload: dict | None = None):
        data = dict(payload or {})
        self.name = str(data.get('name') or 'GeneratedFactorStrategy')
        self.instruments = dict(data.get('instruments') or {})
        if not self.instruments:
            source = str(data.get('source') or data.get('path') or '')
            if source:
                self.instruments = {'data': source}
        self.factor = dict(data.get('factor') or {})
        self.horizon = max(1, int(data.get('horizon') or 1))
        self.n_groups = max(2, int(data.get('n_groups') or 5))
        self.price = str(data.get('price') or 'close')
        self.long_short = bool(data.get('long_short', True))
        self.direction = int(data.get('direction') or 1)
        self.signal = str(data.get('signal') or 'quantile')
        self.topk = max(1, int(data.get('topk') or 1))
        self.bottomk = max(1, int(data.get('bottomk') or 1))
        self.rebalance = max(1, int(data.get('rebalance') or self.horizon))
        self.params_override = dict(data.get('params') or {})
        self.optimize_override = data.get('optimize')
        self.manual_overrides = dict(data.get('overrides') or {})
        self.contract_settings = {
            str(key): dict(value) for key, value in
            (data.get('contract_settings') or {}).items()
            if isinstance(value, dict)}
        self.strategy_config = dict(data.get('config') or {})
        self.signal_file = str(data.get('signal_file') or '')

    @property
    def names(self) -> list[str]:
        return [str(name) for name in self.instruments]

    @property
    def sources(self) -> list[str]:
        return [str(value) for value in self.instruments.values()]

    @property
    def factor_kind(self) -> str:
        return str(self.factor.get('kind') or 'expression')

    def factor_params(self) -> dict:
        return dict(self.factor.get('params') or {})

    def generated_params(self) -> dict:
        params = dict(self.factor_params())
        params.update({
            'horizon': self.horizon,
            'direction': self.direction,
            'long_short': self.long_short,
            'n_groups': self.n_groups,
            'topk': self.topk,
            'bottomk': self.bottomk,
            'rebalance': self.rebalance,
        })
        params.update(self.params_override)
        return params

    def config_overrides(self) -> dict:
        """只保留与 Config 默认值不同的设置 ✓"""
        if not self.strategy_config:
            return {}
        try:
            from minibt import Config
            default = Config()
            return {key: value for key, value in self.strategy_config.items()
                    if hasattr(default, key)
                    and getattr(default, key) != value}
        except Exception:                                    # noqa: BLE001
            return dict(self.strategy_config)

    def op_config(self) -> dict:
        if self.manual_overrides.get('op_config'):
            return dict(self.manual_overrides['op_config'])
        optimize = self.optimize_override
        if not isinstance(optimize, dict):
            optimize = {}
        ranges: dict[str, list] = {}
        for key, value in self.generated_params().items():
            if key in ('direction', 'long_short'):
                continue
            if isinstance(value, bool):
                continue
            if isinstance(value, int):
                low = max(1, int(value * 0.5))
                high = max(low + 1, int(value * 1.5))
                ranges[key] = sorted(set([low, value, high]))
            elif isinstance(value, float):
                low = max(0.0, value * 0.5)
                high = value * 1.5
                ranges[key] = sorted(set([round(low, 6), value,
                                          round(high, 6)]))
        if isinstance(optimize.get('params'), dict):
            ranges = dict(optimize['params'])
        target = optimize.get('target') or 'sharpe'
        if isinstance(target, (list, tuple)):
            target = [str(item) for item in target]
        else:
            target = str(target)
        weights = optimize.get('weights')
        if isinstance(weights, (list, tuple)):
            weights = [float(item) for item in weights]
        elif weights is not None:
            weights = float(weights)
        method = str(optimize.get('method') or 'grid')
        if method not in ('grid', 'optuna'):
            method = 'grid'
        return {
            'target': target,
            'params': ranges,
            'method': method,
            'weights': weights,
            'config': dict(optimize.get('config')
                           or optimize.get('opconfig') or {}),
            'n_jobs': int(optimize.get('n_jobs') or 1),
        }


def _indicator_parts(key: str) -> tuple[str, str]:
    """目录 key → (KLine 访问器, 方法名)"""
    from minibt.desk.indicator_catalog import ACCESSOR_OF

    for prefix in sorted(ACCESSOR_OF, key=len, reverse=True):
        if key.startswith(prefix + '_'):
            return ACCESSOR_OF[prefix], key[len(prefix) + 1:]
    if '_' in key:
        prefix, method = key.split('_', 1)
        return prefix, method
    return '', key


def _source_expr(value: str, name: str = '') -> str:
    """数据源 → Python 表达式：本地名用 LocalDatas.xxx，路径保留字符串 ✓"""
    text = str(value)
    # ★ 真实路径优先：连续合约 / 临时 CSV 不一定登记在 LocalDatas 里。
    #   （`hasattr(LocalDatas, 任意名字)` 永远为 True → 以前会生成
    #    `LocalDatas.连续_xxx`，运行时找不到 CSV ✗）
    if Path(text).is_file():
        return repr(text)
    try:
        from minibt.data.tools import list_csv_names
        names = set(list_csv_names())
        # 优先用 instrument 名（本地数据名）→ WF 可以按名字 patch 窗口 ✓
        if name and str(name) in names:
            return f'LocalDatas.{name}'
        if text in names:
            return f'LocalDatas.{text}'
    except Exception:                                            # noqa: BLE001
        pass
    return repr(text)


def generate_source(spec: StrategySpec) -> str:
    """生成可直接运行的策略源码字符串 ✓"""
    names = spec.names
    sources = spec.sources
    if not names:
        raise ValueError('策略至少需要一个合约 / 数据源')
    factor = spec.factor
    if spec.factor_kind == 'indicator':
        key = str(factor.get('key') or '')
        accessor, method = _indicator_parts(key)
        line = str(factor.get('line') or '')
        factor_kind = 'indicator'
        expression = ''
        factor_keys = list(spec.factor_params())
    else:
        accessor = method = line = ''
        factor_kind = 'expression'
        expression = str(factor.get('expression') or factor.get('expr') or '')
        if not expression:
            raise ValueError('表达式因子缺少 expression')
        factor_keys = []

    params = spec.generated_params()
    op_config = spec.op_config()
    source_exprs = ', '.join(_source_expr(item, name)
                             for name, item in zip(names, sources))
    source = f'''"""自动生成的 minibt 因子策略（由因子分析结果生成）。

生成后可以：
    Bt(auto=False).addstrategy(__file__).run()

⚠ 因子 / 信号只在 __init__ 计算一次；next() 只读预计算目标仓位。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from minibt import *  # noqa: F401,F403
from minibt.lab.panel import Panel
from minibt.lab.expr import Expression

NAMES = {_literal(names)}
SOURCES = [{source_exprs}]
CONTRACT_SETTINGS = {_literal(spec.contract_settings)}
CONFIG_OVERRIDES = {_literal(spec.config_overrides())}
SIGNAL_FILE = {_literal(spec.signal_file)}
FACTOR_KIND = {_literal(factor_kind)}
EXPRESSION = {_literal(expression)}
ACCESSOR = {_literal(accessor)}
METHOD = {_literal(method)}
LINE = {_literal(line)}
FACTOR_KEYS = {_literal(factor_keys)}
FACTOR_PARAMS = {_literal(spec.factor_params())}
BOOL_KEYS = {_literal([key for key, value in spec.factor_params().items()
                       if isinstance(value, bool)])}
HORIZON = {spec.horizon}
N_GROUPS = {spec.n_groups}
LONG_SHORT = {spec.long_short}
DIRECTION = {spec.direction}
TOPK = {spec.topk}
BOTTOM_K = {spec.bottomk}
REBALANCE = {spec.rebalance}


def _frame(kline):
    """KLine → DataFrame（index=datetime）✓"""
    data = kline.pandas_object.copy()
    if 'datetime' in data.columns:
        data = data.copy()
        data.index = pd.to_datetime(data['datetime'])
        data = data.drop(columns=['datetime'])
    return data.sort_index()


def _indicator_wide(klines, names, accessor, method, line, params):
    """一次性计算每个合约的指标因子；返回 dates × instruments ✓"""
    columns = {{}}
    for name, kline in zip(names, klines):
        library = getattr(kline, accessor)
        result = getattr(library, method)(**params)
        data = getattr(result, 'pandas_object', result)
        if hasattr(data, 'columns'):
            data = data[line] if line else data.iloc[:, 0]
        series = pd.Series(np.asarray(data, dtype=float),
                           index=pd.to_datetime(kline.datetime))
        series = series[~series.index.duplicated(keep='last')].sort_index()
        columns[name] = series
    return pd.DataFrame(columns)


def _normalize_bool_params(params):
    """参数优化用字符串 True/False 表示布尔常量 → 运行前转回 bool ✓"""
    out = dict(params)
    for key in BOOL_KEYS:
        value = out.get(key)
        if isinstance(value, str):
            out[key] = value.strip().lower() in ('true', '1', 'yes', 'on')
    return out


def _make_factor(klines):
    """因子只算一次：指标走 KLine 访问器；表达式走 Panel ✓"""
    if SIGNAL_FILE:
        data = pd.read_csv(SIGNAL_FILE, index_col=0, parse_dates=True)
        data.index = pd.to_datetime(data.index)
        return data.sort_index()
    self_params = _normalize_bool_params(self_params)
    if FACTOR_KIND == 'indicator':
        values = {{key: self_params[key] for key in FACTOR_KEYS}}
        return _indicator_wide(klines, NAMES, ACCESSOR, METHOD, LINE, values)
    panel = Panel.from_frames(
        {{name: _frame(kline) for name, kline in zip(NAMES, klines)}})
    return Expression(EXPRESSION).evaluate(panel)


def _make_targets(factor_wide, target_index=None, params=None):
    """把因子宽表变成一个一次算好的目标仓位表（0 / +1 / -1）✓"""
    params = params or {{}}
    horizon = int(params.get('horizon', HORIZON))
    n_groups = int(params.get('n_groups', N_GROUPS))
    topk = int(params.get('topk', TOPK))
    bottomk = int(params.get('bottomk', BOTTOM_K))
    rebalance = int(params.get('rebalance', REBALANCE))
    direction = int(params.get('direction', DIRECTION))
    long_short = bool(params.get('long_short', LONG_SHORT))
    factor_wide = factor_wide.dropna(how='all').sort_index()
    frames = {{name: factor_wide[name] for name in NAMES
               if name in factor_wide.columns}}
    if not frames:
        result = pd.DataFrame(index=factor_wide.index)
    elif len(frames) == 1:
        series = next(iter(frames.values()))
        window = max(60, horizon * 20)
        min_periods = max(20, window // 2)
        high = series.rolling(window, min_periods=min_periods).quantile(
            1.0 - 1.0 / n_groups)
        low = series.rolling(window, min_periods=min_periods).quantile(
            1.0 / n_groups)
        high_signal = series > high
        low_signal = series < low
        if direction > 0:
            long_signal, short_signal = high_signal, low_signal
        else:
            long_signal, short_signal = low_signal, high_signal
        target = long_signal.astype(float)
        if long_short:
            target = target - short_signal.astype(float)
        result = target.to_frame(next(iter(frames))).shift(1)
    else:
        rank = factor_wide.rank(axis=1, ascending=False, method='first')
        counts = factor_wide.notna().sum(axis=1)
        target = pd.DataFrame(0.0, index=factor_wide.index,
                              columns=list(frames))
        for date in factor_wide.index:
            count = int(counts.get(date, 0))
            if count < 2:
                continue
            top_n = min(topk, count)
            bottom_n = min(bottomk, count)
            top = rank.loc[date].nsmallest(top_n).index
            bottom = rank.loc[date].nlargest(bottom_n).index
            target.loc[date, top] = float(direction)
            if long_short:
                target.loc[date, bottom] = -float(direction)
        if rebalance > 1:
            target = target.iloc[::rebalance].reindex(target.index,
                                                       method='ffill')
        result = target.shift(1)
    if target_index is not None:
        index = pd.DatetimeIndex(pd.to_datetime(target_index))
        source = pd.DatetimeIndex(pd.to_datetime(result.index))
        if getattr(index, 'tz', None) is not None:
            index = index.tz_localize(None)
        if getattr(source, 'tz', None) is not None:
            source = source.tz_localize(None)
        result.index = source
        result = result.reindex(index).fillna(0.0)
    return result


class {spec.name}(Strategy):
    params = {_literal(params)}
    op_config = {_literal(op_config)}

    def __init__(self):
        self.min_start_length = max(60, HORIZON * 20)
        for index, source in enumerate(SOURCES):
            kline = self.get_kline(source)
            for key, value in CONTRACT_SETTINGS.get(NAMES[index], {{}}).items():
                setattr(kline, key, value)
            setattr(self, f'kline{{index + 1}}', kline)
        if CONFIG_OVERRIDES:
            self.config = Config(**CONFIG_OVERRIDES)
        self.factor_wide = _make_factor(self.klines, self.params)
        targets = _make_targets(self.factor_wide,
                                self.klines[0].datetime, self.params)
        if targets.empty or not targets.shape[1]:
            self.targets = None
        else:
            self.targets = IndFrame(
                targets.fillna(0.0),
                overlap=False, isindicator=False)
            self.targets._plotinfo.isplot = {{
                str(name): False for name in targets.columns}}

    def next(self):
        if self.targets is None or not len(self.klines):
            return
        values = np.atleast_1d(self.targets.new)
        for position, kline in enumerate(self.klines):
            if position >= len(values):
                continue
            target = int(np.nan_to_num(values[position], nan=0.0))
            kline.set_target_size(target)


class {spec.name}Indicator(BtIndicator):
    """单合约信号类：给 signal_backtest(optimize=...) 用 Cython 快速优化 ✓"""

    lines = ('long_signal', 'short_signal',
             'exitlong_signal', 'exitshort_signal')
    isplot = dict(long_signal=False, short_signal=False,
                  exitlong_signal=False, exitshort_signal=False)
    params = {_literal(params)}

    def next(self):
        # 本地图表里用户可能改参数 / 改代码；指标信号每次按当前 params 重算 ✓
        factor = _make_factor([self], self.params)
        targets = _make_targets(factor, self.datetime, self.params)
        if targets.empty:
            empty = np.zeros(len(self), dtype=bool)
            return empty, empty, empty, empty
        target = targets.iloc[:, 0].to_numpy()
        # signal_backtest 用 long - short 计算 entries；必须是数值 0/1，
        # 不能是 bool（pandas 不允许 boolean subtract ✗）
        long_signal = (target > 0).astype(float)
        short_signal = (target < 0).astype(float)
        exitlong = (target <= 0).astype(float)
        exitshort = (target >= 0).astype(float)
        return long_signal, short_signal, exitlong, exitshort
'''
    # 生成的 _make_factor 需要读取策略实例的 params：把 self_params
    # 作为参数传入，避免在模块级引用 self。
    source = source.replace(
        'self.factor_wide = _make_factor(self.klines)',
        'self.factor_wide = _make_factor(self.klines, self.params)')
    source = source.replace('def _make_factor(klines):',
                            'def _make_factor(klines, self_params):')
    return source


def write_strategy(root: str, spec: StrategySpec) -> str:
    """生成并写入 ``<root>/<name>.py``，返回路径 ✓"""
    folder = Path(root)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{spec.name}.py'
    path.write_text(generate_source(spec), encoding='utf-8')
    spec_path = folder / f'{spec.name}.json'
    spec_path.write_text(json.dumps({
        'name': spec.name,
        'instruments': spec.instruments,
        'factor': spec.factor,
        'horizon': spec.horizon,
        'n_groups': spec.n_groups,
        'price': spec.price,
        'long_short': spec.long_short,
        'direction': spec.direction,
        'params': spec.generated_params(),
        'op_config': spec.op_config(),
        'contract_settings': spec.contract_settings,
        'config': spec.strategy_config,
        'signal_file': spec.signal_file,
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    return str(path)
