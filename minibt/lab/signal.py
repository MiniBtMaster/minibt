"""Signal 因子研究工作台（``minibt.lab.signal``）

把「一条因子公式 / 多个因子 → 时间切分 → Rank IC / ICIR / 分位收益 / 多空组合」
收成一套可复现的研究流程：

* 公式模式复用 :mod:`minibt.lab.expr` 的安全 AST 表达式（禁止未来函数）；
* 训练 / 验证 / 测试按时间顺序切分，切分处按 label 持有期 purge，避免
  label 与下一段重叠（``time_splits``）；
* 多因子权重（IC / ICIR）**只在训练段计算**，再应用到全段；
* 报告含 Rank IC / ICIR、分位组收益、简单多空组合（含换手 / 成本 / 净值）
  以及可落盘的 JSON / CSV；可直接发布为快照。
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from .metrics import max_drawdown, sharpe_ratio
from .panel import FactorFrame
from .panel_factor import evaluate_panel_factor

__all__ = [
    'time_splits', 'split_bounds', 'combine_factor_frames',
    'long_short_portfolio', 'SignalReport', 'evaluate_signal',
    'formula_signal',
]

SPLIT_NAMES = ('train', 'valid', 'test')


# ---------------------------------------------------------------------------
# 基础
# ---------------------------------------------------------------------------
def _as_wide(value: Any, name: str = 'signal') -> pd.DataFrame:
    if isinstance(value, FactorFrame):
        return value.values.astype(float)
    if isinstance(value, pd.Series):
        return value.to_frame(name=name).astype(float)
    if isinstance(value, pd.DataFrame):
        return value.astype(float)
    raise TypeError(f'需要宽表 / Series，收到 {type(value).__name__}')


def _clean(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.astype(float).replace([np.inf, -np.inf], np.nan)


def _finite(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def _json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.ndarray):
        return [_json_ready(item) for item in value.tolist()]
    if isinstance(value, pd.Series):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, pd.DataFrame):
        return [_json_ready(row) for row in value.to_dict(orient='records')]
    return _finite(value)


def _slug(text: str) -> str:
    cleaned = re.sub(r'[^0-9A-Za-z_\-\u4e00-\u9fff]+', '_',
                     str(text or 'signal')).strip('_')
    return cleaned[:60] or 'signal'


def _row_corr(left: pd.DataFrame, right: pd.DataFrame, method: str = 'spearman',
              min_obs: int = 2) -> pd.Series:
    left, right = left.align(right, join='inner')
    mask = left.notna() & right.notna()
    left = left.where(mask)
    right = right.where(mask)
    if method == 'spearman':
        left = left.rank(axis=1)
        right = right.rank(axis=1)
    elif method != 'pearson':
        raise ValueError("method 只能是 'spearman' 或 'pearson'")
    count = mask.sum(axis=1)
    left_mean = left.mean(axis=1)
    right_mean = right.mean(axis=1)
    left_dev = left.sub(left_mean, axis=0)
    right_dev = right.sub(right_mean, axis=0)
    cov = (left_dev * right_dev).sum(axis=1)
    left_var = (left_dev * left_dev).sum(axis=1)
    right_var = (right_dev * right_dev).sum(axis=1)
    denominator = np.sqrt(left_var * right_var)
    corr = cov / denominator.replace(0.0, np.nan)
    return corr.where(count >= int(min_obs)).replace(
        [np.inf, -np.inf], np.nan)


def _default_window(length: int) -> int:
    return max(5, min(60, max(5, int(length) // 4)))


def _ic_series(factor: pd.DataFrame, label: pd.DataFrame,
               method: str = 'spearman', window: int = 60) -> pd.Series:
    """Rank IC / IC 序列：多标的按日截面，单标的按滚动窗口 ✓"""
    if factor.shape[1] > 1:
        min_obs = max(2, min(5, factor.shape[1]))
        return _row_corr(factor, label, method, min_obs)
    series = factor.iloc[:, 0]
    target = label.iloc[:, 0]
    pair = pd.concat([series, target], axis=1).dropna()
    if len(pair) < 5:
        return pd.Series(dtype=float)
    left, right = pair.iloc[:, 0], pair.iloc[:, 1]
    if method == 'spearman':
        left, right = left.rank(), right.rank()
    width = max(5, min(int(window or 60), len(pair)))
    min_periods = max(3, min(width, max(5, len(pair) // 2)))
    return left.rolling(width, min_periods=min_periods).corr(right).replace(
        [np.inf, -np.inf], np.nan)


def _series_metrics(values: pd.Series, periods: int = 252) -> dict:
    clean = pd.Series(values).replace([np.inf, -np.inf], np.nan).dropna()
    n = int(clean.size)
    if n == 0:
        return {'n': 0, 'mean': float('nan'), 'std': float('nan'),
                'sharpe': float('nan'), 'ir': float('nan'),
                'total_return': float('nan'), 'max_drawdown': float('nan'),
                'win_rate': float('nan')}
    mean = float(clean.mean())
    std = float(clean.std(ddof=1)) if n > 1 else float('nan')
    return {
        'n': n,
        'mean': mean,
        'std': std,
        'sharpe': (float(sharpe_ratio(clean, periods=periods))
                   if n > 1 else float('nan')),
        'ir': mean / std if std and math.isfinite(std) and std > 0
        else float('nan'),
        'total_return': float((1.0 + clean).prod() - 1.0),
        'max_drawdown': float(max_drawdown(clean)),
        'win_rate': float((clean > 0).mean()),
    }


# ---------------------------------------------------------------------------
# 时间切分（训练 / 验证 / 测试 + purge）
# ---------------------------------------------------------------------------
def time_splits(index: Any, ratios: Mapping[str, float] | list | tuple
                = (0.6, 0.2, 0.2), horizon: int = 1,
                purge: bool = True) -> dict[str, pd.Index]:
    """按时间顺序切分，并在前两段末尾去掉 ``horizon`` 根（防 label 越界）✓

    Args:
        index: 日期 / 时间索引
        ratios: ``(train, valid, test)`` 比例
        horizon: label 的持有期（bar 数）
        purge: 是否在 train / valid 末尾去掉 horizon 根（默认 True）

    Returns:
        ``{'train': Index, 'valid': Index, 'test': Index}``
    """
    dates = pd.Index(index)
    if not dates.is_monotonic_increasing:
        dates = dates.sort_values()
    dates = dates.drop_duplicates()
    n = len(dates)
    if n < 6:
        raise ValueError('时间序列太短（至少 6 个周期才能切分训练/验证/测试）')
    if isinstance(ratios, Mapping):
        values = [float(ratios.get(name, 0.0))
                  for name in ('train', 'valid', 'test')]
    else:
        values = [float(item) for item in list(ratios)]
    if len(values) != 3:
        raise ValueError('ratios 需要 3 个比例（train / valid / test）')
    if any(not math.isfinite(item) or item < 0 for item in values):
        raise ValueError('ratios 不能为负或非数值')
    total = sum(values)
    if total <= 0:
        raise ValueError('ratios 之和必须 > 0')
    values = [item / total for item in values]
    train_end = max(1, min(n - 2, int(round(n * values[0]))))
    valid_end = max(train_end + 1,
                    min(n - 1, int(round(n * (values[0] + values[1])))))
    train = dates[:train_end]
    valid = dates[train_end:valid_end]
    test = dates[valid_end:]
    gap = max(0, int(horizon)) if purge else 0
    if gap:
        def trim(part: pd.Index) -> pd.Index:
            if len(part) <= 1:
                return part
            return part[:max(1, len(part) - gap)]
        train = trim(train)
        valid = trim(valid)
    return {'train': train, 'valid': valid, 'test': test}


def split_bounds(splits: Mapping[str, pd.Index],
                 horizon: int = 1) -> list[dict]:
    """切分区间摘要（JSON 友好；不含索引数组）✓"""
    rows = []
    for name in SPLIT_NAMES:
        part = pd.Index(splits.get(name, pd.Index([])))
        rows.append({
            'name': name,
            'start': str(part[0]) if len(part) else None,
            'end': str(part[-1]) if len(part) else None,
            'n_dates': int(len(part)),
            'purge': int(horizon),
        })
    return rows


# ---------------------------------------------------------------------------
# 多因子合成（权重只用训练段）
# ---------------------------------------------------------------------------
def combine_factor_frames(
    factors: Mapping[str, Any],
    label: Any | None,
    train_dates: Any | None,
    *,
    method: str = 'equal',
    weights: Mapping[str, float] | None = None,
) -> tuple[pd.DataFrame, dict[str, float], dict[str, dict]]:
    """多个因子宽表 → 合成分数（训练段算 IC / ICIR 权重）✓"""
    frames: dict[str, pd.DataFrame] = {}
    for name, value in factors.items():
        frames[str(name)] = _clean(_as_wide(value, str(name)))
    if not frames:
        raise ValueError('factors 不能为空')
    label_wide = (_clean(_as_wide(label, 'label'))
                  if label is not None else None)
    train_index = pd.Index(train_dates) if train_dates is not None else None
    factor_ics: dict[str, dict] = {}
    for name, frame in frames.items():
        clean_ic = pd.Series(dtype=float)
        if label_wide is not None and train_index is not None \
                and len(train_index):
            dates = frame.index.intersection(train_index)
            seg_factor = frame.loc[dates]
            seg_label = label_wide.reindex(
                index=dates, columns=frame.columns)
            window = _default_window(len(dates))
            clean_ic = _ic_series(
                seg_factor, seg_label, 'spearman', window).dropna()
        mean = float(clean_ic.mean()) if len(clean_ic) else 0.0
        std = (float(clean_ic.std(ddof=1)) if len(clean_ic) > 1
               else 0.0)
        factor_ics[name] = {
            'rank_ic_mean': mean,
            'rank_icir': mean / std if std and math.isfinite(std) else 0.0,
            'n': int(len(clean_ic)),
        }
    if weights is not None:
        weight_map = {str(key): float(value)
                      for key, value in dict(weights).items()}
    else:
        key = str(method or 'equal').lower()
        if key == 'equal':
            raw = {name: 1.0 for name in frames}
        elif key == 'ic':
            raw = {name: factor_ics[name]['rank_ic_mean']
                   for name in frames}
        elif key in ('icir', 'icir_weight'):
            raw = {name: factor_ics[name]['rank_icir']
                   for name in frames}
        else:
            raise ValueError("combine 方法只能是 equal / ic / icir / weights")
        total = sum(abs(value) for value in raw.values())
        if total <= 1e-12:
            weight_map = {name: 1.0 / len(frames) for name in frames}
        else:
            weight_map = {name: float(value) / total
                          for name, value in raw.items()}
    common_index = None
    common_columns = None
    for frame in frames.values():
        common_index = (frame.index if common_index is None
                        else common_index.intersection(frame.index))
        common_columns = (frame.columns if common_columns is None
                          else common_columns.intersection(frame.columns))
    combined = None
    for name, frame in frames.items():
        aligned = frame.reindex(index=common_index, columns=common_columns)
        if common_columns is not None and len(common_columns) > 1:
            ranked = aligned.rank(axis=1, pct=True) - 0.5
        else:
            ranked = aligned.rank(pct=True) - 0.5
        piece = ranked * float(weight_map.get(name, 0.0))
        combined = piece if combined is None else combined.add(
            piece, fill_value=0.0)
    return combined, weight_map, factor_ics


# ---------------------------------------------------------------------------
# 多空组合
# ---------------------------------------------------------------------------
def _timing_quantiles(series: pd.Series, n_groups: int,
                      window: int) -> tuple[pd.Series, pd.Series]:
    width = max(5, min(int(window or 60), max(5, len(series))))
    min_periods = max(3, min(width, max(5, len(series) // 2)))
    high = series.rolling(width, min_periods=min_periods).quantile(
        1.0 - 1.0 / max(2, int(n_groups)))
    low = series.rolling(width, min_periods=min_periods).quantile(
        1.0 / max(2, int(n_groups)))
    return high, low


def long_short_portfolio(
    factor: Any,
    label: Any,
    *,
    n_groups: int = 5,
    cost: float = 0.0,
    long_short: bool = True,
    timing_window: int = 60,
) -> pd.DataFrame:
    """简单多空组合（截面取头尾分组；单标的用滚动分位择时）✓

    组合权重在 t 日用截至 t 的因子决定，收益用 t 日 label（t→t+h），
    因此不依赖未来因子。返回列：
    ``long_gross / short_gross / long_short_gross / turnover / cost /
    long_short_net / long_net``。
    """
    wide = _clean(_as_wide(factor, 'signal'))
    target = _clean(_as_wide(label, 'label'))
    columns = [item for item in wide.columns if item in target.columns]
    dates = wide.index.intersection(target.index)
    wide = wide.reindex(index=dates, columns=columns)
    target = target.reindex(index=dates, columns=columns)
    if not len(dates) or not columns:
        raise ValueError('因子 / label 没有共同数据')
    n_groups = max(2, int(n_groups))
    rate = float(cost or 0.0)
    if len(columns) > 1:
        groups = FactorFrame(wide, name='signal').quantile_groups(
            min(n_groups, len(columns)))
        group_max = groups.max().max()
        used_groups = max(int(group_max) if pd.notna(group_max) else 2, 2)
        long_mask = groups == 1
        long_counts = long_mask.sum(axis=1).replace(0, np.nan)
        long_weights = long_mask.astype(float).div(long_counts, axis=0)
        short_mask = groups == used_groups
        short_counts = short_mask.sum(axis=1).replace(0, np.nan)
        short_weights = short_mask.astype(float).div(short_counts, axis=0)
        long_gross = (long_weights * target).sum(axis=1)
        short_gross = (short_weights * target).sum(axis=1)
        long_short_gross = (long_gross - short_gross if long_short
                            else long_gross)
        weights = long_weights.fillna(0.0)
        if long_short:
            weights = weights - short_weights.fillna(0.0)
        turnover = weights.diff().abs().sum(axis=1)
        if len(turnover):
            turnover.iloc[0] = float(weights.iloc[0].abs().sum())
        costs = turnover.fillna(0.0) * rate
        return pd.DataFrame({
            'long_gross': long_gross,
            'short_gross': short_gross,
            'long_short_gross': long_short_gross,
            'turnover': turnover.fillna(0.0),
            'cost': costs,
            'long_short_net': long_short_gross - costs,
            'long_net': long_gross - (0.5 * costs if long_short else costs),
        }, index=dates)
    series = wide.iloc[:, 0]
    target_series = target.iloc[:, 0]
    high, low = _timing_quantiles(series, n_groups, timing_window)
    long_pos = (series > high).astype(float)
    short_pos = ((series < low).astype(float) if long_short
                 else pd.Series(0.0, index=series.index))
    long_pos = long_pos.where(series.notna(), 0.0)
    short_pos = short_pos.where(series.notna(), 0.0)
    long_gross = long_pos * target_series
    short_gross = short_pos * target_series
    long_short_gross = long_gross - short_gross if long_short else long_gross
    position = long_pos - short_pos if long_short else long_pos
    turnover = position.diff().abs()
    if len(turnover):
        turnover.iloc[0] = float(abs(position.iloc[0]))
    costs = turnover.fillna(0.0) * rate
    return pd.DataFrame({
        'long_gross': long_gross,
        'short_gross': short_gross,
        'long_short_gross': long_short_gross,
        'turnover': turnover.fillna(0.0),
        'cost': costs,
        'long_short_net': long_short_gross - costs,
        'long_net': long_gross - (0.5 * costs if long_short else costs),
    }, index=dates)


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------
@dataclass
class SignalReport:
    """Signal 研究报告（切分指标 + 分组收益 + 多空组合）✓"""

    name: str
    mode: str
    direction: int
    horizon: int
    n_groups: int
    summary: dict = field(default_factory=dict)
    splits: dict = field(default_factory=dict)
    split_bounds: list = field(default_factory=list)
    groups: dict = field(default_factory=dict)
    verdict: dict = field(default_factory=dict)
    latest: dict = field(default_factory=dict)
    ic: pd.DataFrame = field(default_factory=pd.DataFrame)
    portfolio: pd.DataFrame = field(default_factory=pd.DataFrame)
    values: pd.DataFrame = field(default_factory=pd.DataFrame)
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'mode': self.mode,
            'direction': int(self.direction),
            'horizon': int(self.horizon),
            'n_groups': int(self.n_groups),
            'summary': _json_ready(self.summary),
            'splits': _json_ready(self.splits),
            'split_bounds': _json_ready(self.split_bounds),
            'groups': _json_ready(self.groups),
            'verdict': _json_ready(self.verdict),
            'latest': _json_ready(self.latest),
            'meta': _json_ready(self.meta),
        }

    def save(self, directory: Any, prefix: str | None = None) -> list[str]:
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        stem = prefix or 'signal'
        paths: list[str] = []
        json_path = root / f'{stem}.json'
        json_path.write_text(json.dumps(
            self.to_dict(), ensure_ascii=False, indent=2,
            default=str), encoding='utf-8')
        paths.append(str(json_path))
        for suffix, frame in (
                ('ic', self.ic), ('portfolio', self.portfolio),
                ('values', self.values)):
            if frame is None or frame.empty:
                continue
            path = root / f'{stem}_{suffix}.csv'
            frame.to_csv(path, encoding='utf-8-sig')
            paths.append(str(path))
        group_rows = []
        for split_name, mapping in (self.groups or {}).items():
            for group, value in (mapping or {}).items():
                group_rows.append({
                    'split': split_name, 'group': group,
                    'mean_return': value,
                })
        if group_rows:
            path = root / f'{stem}_groups.csv'
            pd.DataFrame(group_rows).to_csv(path, index=False,
                                             encoding='utf-8-sig')
            paths.append(str(path))
        return paths


def _segment_metrics(
    factor: pd.DataFrame, label: pd.DataFrame, portfolio: pd.DataFrame,
    *,
    name: str, horizon: int, n_groups: int, method: str,
    ic_window: int | None, periods: int,
) -> tuple[dict, dict, Any]:
    dates = factor.index
    window = (int(ic_window) if ic_window else _default_window(len(dates)))
    report = evaluate_panel_factor(
        factor, label=label, panel=None, horizon=horizon,
        n_groups=n_groups, ic_window=window, name=name)
    summary = dict(report.summary or {})
    rank_ic = report.rank_ic.dropna()
    summary['rank_ic_std'] = (float(rank_ic.std(ddof=1))
                              if len(rank_ic) > 1 else float('nan'))
    summary['positive_rank_ic_ratio'] = (float((rank_ic > 0).mean())
                                         if len(rank_ic) else float('nan'))
    summary['n_dates'] = int(len(dates))
    summary['start'] = str(dates[0]) if len(dates) else None
    summary['end'] = str(dates[-1]) if len(dates) else None
    layered = report.layered.dropna() if hasattr(report, 'layered') else pd.Series(dtype=float)
    groups = {str(key): _finite(float(value))
              for key, value in layered.items()}
    port = portfolio.reindex(dates) if portfolio is not None else pd.DataFrame()
    if port is not None and not port.empty:
        ls = _series_metrics(port.get('long_short_net', pd.Series(dtype=float)),
                             periods=periods)
        lo = _series_metrics(port.get('long_net', pd.Series(dtype=float)),
                             periods=periods)
        summary.update({
            'long_short_mean': ls['mean'],
            'long_short_ir': ls['ir'],
            'long_short_sharpe': ls['sharpe'],
            'long_short_total_return': ls['total_return'],
            'long_short_max_drawdown': ls['max_drawdown'],
            'long_short_win_rate': ls['win_rate'],
            'long_mean': lo['mean'],
            'long_sharpe': lo['sharpe'],
            'long_total_return': lo['total_return'],
            'long_max_drawdown': lo['max_drawdown'],
            'turnover_mean': (float(port['turnover'].dropna().mean())
                              if 'turnover' in port else float('nan')),
            'cost_total': (float(port['cost'].dropna().sum())
                           if 'cost' in port else float('nan')),
        })
    return summary, groups, report


def _monotonicity(groups: Mapping[str, Any]) -> float:
    keys = [key for key in groups if str(key).startswith('Group')]
    if len(keys) < 2:
        return float('nan')
    keys.sort(key=lambda key: int(re.sub(r'\D', '', str(key)) or 0))
    values = []
    for key in keys:
        value = groups.get(key)
        if value is None or not math.isfinite(float(value)):
            return float('nan')
        values.append(float(value))
    if len(set(values)) == 1:
        return 0.0
    # Group1 = 因子值最高；有效信号应逐组递减 → 用反向序号使好因子得 +1 ✓
    return float(pd.Series(values).corr(
        pd.Series(np.arange(len(values) - 1, -1, -1, dtype=float)),
        method='spearman'))


def _latest_signal(effective: pd.DataFrame, n_groups: int,
                   long_short: bool, timing_window: int) -> dict:
    valid_rows = effective.dropna(how='all')
    if valid_rows.empty:
        return {'date': None, 'values': {}, 'long': [], 'short': []}
    date = valid_rows.index[-1]
    row = valid_rows.iloc[-1].dropna()
    values = {str(key): _finite(float(value)) for key, value in row.items()}
    if len(effective.columns) > 1:
        groups = FactorFrame(effective, name='signal').quantile_groups(
            max(2, min(int(n_groups), len(effective.columns))))
        last_groups = groups.ffill().loc[date]
        long_names = [str(key) for key, value in last_groups.items()
                      if value == 1]
        short_names = ([str(key) for key, value in last_groups.items()
                        if value == last_groups.max()] if long_short else [])
        if len(effective.columns) <= 2 or float(last_groups.max()) < 2:
            short_names = []
    else:
        series = effective.iloc[:, 0]
        high, low = _timing_quantiles(series, n_groups, timing_window)
        last_value = row.iloc[0] if len(row) else float('nan')
        high_value = float(high.iloc[-1]) if len(high) else float('nan')
        low_value = float(low.iloc[-1]) if len(low) else float('nan')
        instrument = str(effective.columns[0])
        long_names = ([instrument] if last_value > high_value else [])
        short_names = ([instrument] if long_short
                       and last_value < low_value else [])
    return {'date': str(date), 'values': values,
            'long': long_names, 'short': short_names}


def evaluate_signal(
    factor: Any,
    label: Any | None = None,
    panel: Any | None = None,
    *,
    horizon: int = 1,
    n_groups: int = 5,
    ratios: Mapping[str, float] | list | tuple = (0.6, 0.2, 0.2),
    purge: bool = True,
    method: str = 'spearman',
    ic_window: int | None = None,
    cost: float = 0.0,
    direction: int | str = 1,
    long_short: bool = True,
    timing_window: int = 60,
    periods: int = 252,
    name: str = 'signal',
) -> SignalReport:
    """评估一个 Signal 因子（时间切分 + Rank IC / 分位 / 多空组合）✓"""
    wide = _clean(_as_wide(factor, name))
    if label is None:
        if panel is None:
            raise ValueError('label 和 panel 至少给一个')
        label_wide = _clean(_as_wide(panel.returns(int(horizon)), 'label'))
    else:
        label_wide = _clean(_as_wide(label, 'label'))
    columns = [item for item in wide.columns if item in label_wide.columns]
    dates = wide.index.intersection(label_wide.index)
    if len(dates) < 6 or not columns:
        raise ValueError('因子与 label 有效数据太少（至少 6 个周期）')
    wide = wide.reindex(index=dates, columns=columns)
    label_wide = label_wide.reindex(index=dates, columns=columns)
    if isinstance(direction, str) and direction.strip().lower() == 'auto':
        initial_splits = time_splits(
            dates, ratios=ratios, horizon=horizon, purge=purge)
        train_dates = initial_splits['train']
        train_ic = _ic_series(
            wide.loc[train_dates], label_wide.loc[train_dates],
            method, _default_window(len(train_dates)))
        clean_ic = train_ic.dropna()
        sign = float(clean_ic.mean()) if len(clean_ic) else 0.0
        resolved = -1 if sign < 0 else 1
    else:
        try:
            resolved = int(direction)
        except (TypeError, ValueError) as error:
            raise ValueError('direction 只能是 1 / -1 / auto') from error
        if resolved not in (1, -1):
            raise ValueError('direction 只能是 1 / -1 / auto')
    splits = time_splits(dates, ratios=ratios, horizon=horizon, purge=purge)
    effective = wide * float(resolved)
    portfolio = long_short_portfolio(
        effective, label_wide, n_groups=n_groups, cost=cost,
        long_short=long_short, timing_window=timing_window)
    split_metrics: dict[str, dict] = {}
    split_groups: dict[str, dict] = {}
    overall_report = None
    for split_name in ('train', 'valid', 'test', 'all'):
        if split_name == 'all':
            segment = dates
        else:
            segment = splits[split_name]
        if len(segment) == 0:
            split_metrics[split_name] = {
                'n_dates': 0, 'rank_ic_mean': None, 'rank_icir': None,
            }
            split_groups[split_name] = {}
            continue
        summary, groups, report = _segment_metrics(
            effective.loc[segment], label_wide.loc[segment],
            portfolio.loc[segment], name=name, horizon=int(horizon),
            n_groups=int(n_groups), method=method,
            ic_window=ic_window, periods=periods)
        split_metrics[split_name] = summary
        split_groups[split_name] = groups
        if split_name == 'all':
            overall_report = report
    monotonicity = _monotonicity(split_groups.get('test', {}))
    eval_split = 'test'
    eval_stats = split_metrics.get('test', {})
    if not eval_stats.get('n_dates') or not math.isfinite(
            float(eval_stats.get('rank_ic_mean') or float('nan'))):
        eval_split = 'valid'
        eval_stats = split_metrics.get('valid', {})
    if not eval_stats.get('n_dates') or not math.isfinite(
            float(eval_stats.get('rank_ic_mean') or float('nan'))):
        eval_split = 'all'
        eval_stats = split_metrics.get('all', {})
    rank_ic = float(eval_stats.get('rank_ic_mean') or 0.0)
    rank_icir = float(eval_stats.get('rank_icir') or 0.0)
    reasons: list[str] = []
    if abs(rank_ic) < 0.03:
        reasons.append(f'|Rank IC|={rank_ic:.4f} < 0.03')
    if abs(rank_icir) < 0.3:
        reasons.append(f'|Rank ICIR|={rank_icir:.4f} < 0.3')
    if not math.isfinite(monotonicity) or monotonicity < 0.6:
        reasons.append(f'分层单调性={monotonicity:.3f} < 0.6')
    verdict = {
        'passed': not reasons,
        'split': eval_split,
        'rank_ic': rank_ic,
        'rank_icir': rank_icir,
        'monotonicity': monotonicity,
        'reasons': reasons,
        'thresholds': {'min_abs_rank_ic': 0.03, 'min_rank_icir': 0.3,
                       'min_monotonic': 0.6},
    }
    ic_frame = (overall_report.to_frame() if overall_report is not None
                else pd.DataFrame(columns=['ic', 'rank_ic']))
    latest = _latest_signal(effective, n_groups, long_short, timing_window)
    meta = {
        'n_instruments': int(len(columns)),
        'n_dates': int(len(dates)),
        'horizon': int(horizon),
        'n_groups': int(n_groups),
        'ratios': [float(item) for item in
                   ([ratios.get(name, 0.0) for name in
                     ('train', 'valid', 'test')]
                    if isinstance(ratios, Mapping) else list(ratios))],
        'purge': bool(purge),
        'method': method,
        'ic_window': (int(ic_window) if ic_window else None),
        'cost': float(cost),
        'long_short': bool(long_short),
        'timing_window': int(timing_window),
        'instruments': list(columns),
    }
    return SignalReport(
        name=name,
        mode='cross-section' if len(columns) > 1 else 'time-series',
        direction=resolved,
        horizon=int(horizon),
        n_groups=int(n_groups),
        summary=dict(split_metrics.get('all', {})),
        splits=split_metrics,
        split_bounds=split_bounds(splits, int(horizon)),
        groups=split_groups,
        verdict=verdict,
        latest=latest,
        ic=ic_frame,
        portfolio=portfolio,
        values=wide,
        meta=meta,
    )


def formula_signal(panel: Any, expression: str, *,
                   name: str | None = None) -> tuple[pd.DataFrame, str]:
    """用安全表达式在 Panel 上求值 → (宽表, 名称)；拒绝未来函数 ✓"""
    from . import expr

    text = str(expression or '').strip()
    if not text:
        raise ValueError('表达式不能为空')
    wide = expr.Expression(text).evaluate(panel)
    return wide.astype(float), str(name or text)
