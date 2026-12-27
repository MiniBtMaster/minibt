"""参数扫描结果分析：平原 / 尖峰判定（minibt.lab.scan）

参数优化的结果**不能只看最优那一行**：

* 最优参数孤零零一个好，周围立刻崩 = **尖峰** = 过拟合 ✗
* 最优参数附近一片都还行 = **平原** = 相对可信 ✓

这个模块只管「拿到 CSV 之后怎么判断」，不负责跑优化
（跑优化用 ``Bt.optstrategy`` / ``OptimizeConfig`` ✓）。

用法::

    from minibt.lab import ScanTable

    table = ScanTable.from_csv('strategy-lab/optimization/001.csv',
                               param_cols=['length1', 'length2'],
                               objective='sharpe')
    table.plateau()
    # {'best_params': {...}, 'ratio': 0.82, 'verdict': 'plateau', ...}
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

__all__ = ['ScanTable']

#: 常见绩效列（扫描 CSV 里除了参数和目标的这些列，不参与"相邻"判断 ✓）
METRIC_COLUMNS = frozenset({
    'sharpe', 'sortino', 'calmar', 'max_drawdown', 'mdd', 'profit_ratio',
    'profit_factor', 'win_rate', 'trades', 'trade_count', 'total_return',
    'annual_return', 'calmar_ratio', 'avg_return', 'payoff_ratio', 'score',
    'fitness', 'objective', 'value', 'gain', 'loss', 'equity', 'benchmark',
})


def _cell_value(value):
    if value is None:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        if np.isnan(value) or np.isinf(value):
            return None
        if value.is_integer():
            return int(value)
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def _grid_key(value):
    number = pd.to_numeric(pd.Series([value]), errors='coerce').iloc[0]
    if pd.notna(number) and np.isfinite(number):
        return ('num', float(number))
    return ('str', str(value))


def _sorted_unique(values) -> list:
    unique = []
    seen = set()
    for value in values:
        cell = _cell_value(value)
        if cell is None:
            continue
        key = str(cell)
        if key in seen:
            continue
        seen.add(key)
        unique.append(cell)

    def sort_key(item):
        number = pd.to_numeric(pd.Series([item]), errors='coerce').iloc[0]
        if pd.notna(number) and np.isfinite(number):
            return (0, float(number), '')
        return (1, 0.0, str(item))

    return sorted(unique, key=sort_key)


class ScanTable:
    """参数扫描结果表（一行 = 一组参数 + 若干绩效指标 ✓）"""

    def __init__(self, frame: pd.DataFrame, param_cols=None,
                 objective: str | None = None, maximize: bool = True):
        if not isinstance(frame, pd.DataFrame):
            frame = pd.DataFrame(frame)
        if frame.empty:
            raise ValueError('扫描结果为空')
        self.frame = frame.reset_index(drop=True)
        self.objective = objective or self._guess_objective()
        if self.objective not in self.frame.columns:
            raise ValueError(f'目标列 {self.objective!r} 不在表里：'
                             f'{list(self.frame.columns)}')
        self.maximize = bool(maximize)
        self.param_cols = list(param_cols) if param_cols else self._guess_params()
        for column in self.param_cols:
            if column not in self.frame.columns:
                raise ValueError(f'参数列 {column!r} 不在表里')

    # ------------------------------------------------------------------
    @classmethod
    def from_csv(cls, path, **kwargs) -> 'ScanTable':
        """从 ``Bt`` / Optuna 导出的 CSV 读取 ✓"""
        return cls(pd.read_csv(Path(path)), **kwargs)

    def _guess_objective(self) -> str:
        for candidate in ('sharpe', 'score', 'fitness', 'objective',
                          'profit_ratio', 'total_return'):
            if candidate in self.frame.columns:
                return candidate
        raise ValueError('无法推断目标列，请显式传 objective=...')

    def _guess_params(self) -> list[str]:
        params = []
        for column in self.frame.columns:
            if column == self.objective or column in METRIC_COLUMNS:
                continue
            series = self.frame[column]
            if pd.api.types.is_numeric_dtype(series) and series.nunique() <= 50:
                params.append(column)
        if not params:
            raise ValueError('推断不出参数列，请显式传 param_cols=[...]')
        return params

    # ------------------------------------------------------------------
    @property
    def _signed(self) -> pd.Series:
        """统一成"越大越好"的分数（``maximize=False`` 时取负 ✓）"""
        values = pd.to_numeric(self.frame[self.objective], errors='coerce')
        return values if self.maximize else -values

    def best(self) -> pd.Series:
        """目标最好的一行 ✓"""
        index = self._signed.idxmax()
        return self.frame.loc[index]

    def top(self, k: int = 10) -> pd.DataFrame:
        """按目标排序的前 k 行（**保留原表下标**，方便和网格位置对照 ✓）"""
        order = self._signed.sort_values(ascending=False).index[:int(k)]
        return self.frame.loc[order]

    def _grid_positions(self) -> pd.DataFrame:
        """每个参数值 → 网格下标（用排序后的唯一值，容忍不连续网格 ✓）"""
        positions = {}
        for column in self.param_cols:
            values = sorted(pd.unique(self.frame[column].dropna()))
            mapping = {value: index for index, value in enumerate(values)}
            positions[column] = self.frame[column].map(mapping)
        return pd.DataFrame(positions)

    def neighbors(self, distance: int = 1) -> pd.DataFrame:
        """与最优行在**每个参数上相差不超过 distance 个网格点**的行 ✓"""
        best = self.best()
        positions = self._grid_positions()
        best_pos = {column: positions.at[best.name, column]
                    for column in self.param_cols}
        if any(pd.isna(value) for value in best_pos.values()):
            return self.frame.iloc[0:0]
        mask = pd.Series(True, index=positions.index)
        for column in self.param_cols:
            delta = (positions[column] - best_pos[column]).abs()
            mask &= delta.fillna(np.inf) <= int(distance)
        mask.loc[best.name] = False
        return self.frame.loc[mask]

    def plateau(self, distance: int = 1, top_k: int = 5,
                plateau_ratio: float = 0.5,
                spike_ratio: float = 0.3) -> dict:
        """平原 / 尖峰判定 ✓

        Args:
            distance: 相邻定义（各参数网格距离 <= distance）
            top_k: 前 k 名的「邻居占比」——都在最优附近说明是同一片平原
            plateau_ratio: ``邻居均值 / 最优值 >= plateau_ratio`` → 平原
            spike_ratio: ``< spike_ratio`` → 尖峰

        Returns:
            dict：``verdict``（``'plateau'`` / ``'medium'`` / ``'spike'`` /
            ``'unknown'``）、``ratio``、``neighbor_mean``、``best_params`` 等
        """
        best = self.best()
        best_value = float(pd.to_numeric(pd.Series([best[self.objective]]),
                                        errors='coerce').iloc[0])
        neighbors = self.neighbors(distance=distance)
        result = {
            'objective': self.objective,
            'maximize': self.maximize,
            'best_params': {column: best[column] for column in self.param_cols},
            'best_value': best_value,
            'n_rows': int(len(self.frame)),
            'n_neighbors': int(len(neighbors)),
            'neighbor_mean': float('nan'),
            'ratio': float('nan'),
            'top_k_neighbor_ratio': float('nan'),
            'verdict': 'unknown',
        }
        if neighbors.empty:
            result['verdict'] = 'spike' if len(self.frame) > 1 else 'unknown'
            return result

        neighbor_values = pd.to_numeric(neighbors[self.objective], errors='coerce')
        result['neighbor_mean'] = float(neighbor_values.mean())
        if best_value > 0:
            ratio = result['neighbor_mean'] / best_value
        else:  # 目标为负（如最大回撤）时用相对差距，避免除法爆掉 ✓
            span = float(self._signed.max() - self._signed.min())
            ratio = float('nan') if span == 0 else (
                (neighbor_values.mean() - best_value) / span + 1.0)
        result['ratio'] = float(ratio)

        top = self.top(top_k)
        if not top.empty and self.param_cols:
            positions = self._grid_positions()
            best_pos = {column: positions.at[best.name, column]
                        for column in self.param_cols}
            near = 0
            for index in top.index:
                ok = True
                for column in self.param_cols:
                    delta = abs(positions.at[index, column] - best_pos[column])
                    if not (delta <= distance):
                        ok = False
                        break
                near += int(ok)
            result['top_k_neighbor_ratio'] = near / len(top)

        if np.isfinite(ratio):
            if ratio >= plateau_ratio:
                result['verdict'] = 'plateau'
            elif ratio < spike_ratio:
                result['verdict'] = 'spike'
            else:
                result['verdict'] = 'medium'
        return result

    # ------------------------------------------------------------------
    def grid(self) -> dict:
        """二维扫描网格（前两个参数 + 目标值；单格带原始行号）✓"""
        base = {
            'x': None, 'y': None, 'xs': [], 'ys': [], 'values': [],
            'cells': [], 'objective': self.objective,
            'maximize': bool(self.maximize),
            'dimensions': list(self.param_cols),
        }
        if not self.param_cols:
            return base
        x_name = self.param_cols[0]
        y_name = self.param_cols[1] if len(self.param_cols) > 1 else None
        xs = _sorted_unique(self.frame[x_name].tolist())
        ys = (_sorted_unique(self.frame[y_name].tolist()) if y_name
              else [None])
        x_map = {_grid_key(item): index for index, item in enumerate(xs)}
        y_map = {_grid_key(item): index for index, item in enumerate(ys)}
        objective = pd.to_numeric(self.frame[self.objective], errors='coerce')
        values = [[None for _ in xs] for _ in ys]
        cells = []
        for row_index in self.frame.index:
            row = self.frame.loc[row_index]
            x_value = _cell_value(row[x_name])
            y_value = _cell_value(row[y_name]) if y_name else None
            number = objective.loc[row_index]
            value = (float(number) if pd.notna(number)
                     and np.isfinite(number) else None)
            cell = {
                'index': int(row_index), 'x': x_value, 'y': y_value,
                'value': value,
                'params': {str(column): _cell_value(row[column])
                           for column in self.param_cols},
            }
            cells.append(cell)
            xi = x_map.get(_grid_key(x_value))
            yi = y_map.get(_grid_key(y_value))
            if xi is not None and yi is not None and value is not None:
                values[yi][xi] = value
        best = self.best()
        best_number = pd.to_numeric(
            pd.Series([best[self.objective]]), errors='coerce').iloc[0]
        base.update({
            'x': x_name, 'y': y_name,
            'xs': [_cell_value(item) for item in xs],
            'ys': [_cell_value(item) for item in ys],
            'values': values, 'cells': cells,
            'best_params': {str(column): _cell_value(best[column])
                            for column in self.param_cols},
            'best_index': int(best.name),
            'best_value': (float(best_number)
                           if pd.notna(best_number)
                           and np.isfinite(best_number) else None),
        })
        return base

    def find(self, params: dict) -> int | None:
        """按参数组合查原始行号（找得到 → int，否则 None）✓"""
        if not isinstance(params, dict) or not params:
            return None
        mask = pd.Series(True, index=self.frame.index)
        for key, value in params.items():
            if key not in self.frame.columns:
                return None
            column = self.frame[key]
            target = _cell_value(value)
            numeric_target = pd.to_numeric(
                pd.Series([target]), errors='coerce').iloc[0]
            numeric_column = pd.to_numeric(column, errors='coerce')
            if pd.notna(numeric_target) and numeric_column.notna().any():
                difference = (numeric_column - float(numeric_target)).abs()
                mask &= difference <= 1e-9
            else:
                mask &= column.astype(str) == str(target)
        hits = self.frame.index[mask]
        return int(hits[0]) if len(hits) else None

    def expand(self, index: int | None = None, params: dict | None = None,
               distance: int = 1) -> dict:
        """展开单格分析：该行全部指标 + 排名 + 邻居统计 ✓"""
        resolved = None
        if index is not None:
            try:
                candidate = int(index)
            except (TypeError, ValueError):
                candidate = None
            if candidate is not None and candidate in self.frame.index:
                resolved = candidate
        if resolved is None and params:
            resolved = self.find(params)
        if resolved is None:
            raise ValueError('找不到对应参数组合')
        row = self.frame.loc[resolved]
        number = pd.to_numeric(
            pd.Series([row[self.objective]]), errors='coerce').iloc[0]
        signed = self._signed
        rank = int((signed > signed.loc[resolved]).sum() + 1)
        positions = self._grid_positions()
        mask = pd.Series(True, index=positions.index)
        for column in self.param_cols:
            delta = (positions[column]
                     - positions.at[resolved, column]).abs()
            mask &= delta.fillna(np.inf) <= int(distance)
        mask.loc[resolved] = False
        neighbors = self.frame.loc[mask]
        neighbor_values = pd.to_numeric(
            neighbors[self.objective], errors='coerce')
        metrics = {}
        for column in self.frame.columns:
            if column in self.param_cols:
                continue
            metrics[str(column)] = _cell_value(row[column])
        return {
            'index': int(resolved),
            'params': {str(column): _cell_value(row[column])
                       for column in self.param_cols},
            'metrics': metrics,
            'objective': self.objective,
            'value': (float(number) if pd.notna(number)
                      and np.isfinite(number) else None),
            'rank': rank,
            'n_rows': int(len(self.frame)),
            'distance': int(distance),
            'neighbor_count': int(len(neighbors)),
            'neighbor_mean': (float(neighbor_values.mean())
                              if len(neighbors)
                              and neighbor_values.notna().any() else None),
            'row': {str(column): _cell_value(row[column])
                    for column in self.frame.columns},
        }

    def to_frame(self) -> pd.DataFrame:
        return self.frame.copy()

    def save(self, path) -> str:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.frame.to_csv(path, index=False, encoding='utf-8-sig')
        return str(path)
