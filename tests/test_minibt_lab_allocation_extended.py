"""C1 扩展：``minibt.lab.allocation`` 多方法 / 约束 / 自定义 / 快照桥接 ✓"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minibt.desk import lab_api
from minibt.lab import allocation as A
from minibt.lab.ledger import Ledger
from minibt.lab.snapshots import SnapshotStore


def _returns(n=260, seed=3):
    rng = np.random.default_rng(seed)
    dates = pd.date_range('2025-01-01', periods=n, freq='D')
    return pd.DataFrame({
        'low': rng.normal(0.0004, 0.005, n),
        'mid': rng.normal(0.0004, 0.01, n),
        'high': rng.normal(0.0004, 0.02, n),
    }, index=dates)


def test_method_catalog_and_normalize():
    catalog = A.method_catalog()
    assert [item['key'] for item in catalog] == list(A.METHODS)
    assert len(A.METHODS) == 15
    assert A.normalize_method('sharpe') == 'max_sharpe'
    assert A.normalize_method('ERC') == 'risk_parity'
    assert A.normalize_method('custom_file') == 'custom'
    assert next(item for item in catalog
                if item['key'] == 'risk_budget')['needs_budget'] is True
    with pytest.raises(ValueError):
        A.normalize_method('no_such_method')


@pytest.mark.parametrize('method', [m for m in A.METHODS if m != 'custom'])
def test_every_method_runs_and_respects_constraints(method):
    returns = _returns()
    kwargs = {}
    if method == 'risk_budget':
        kwargs['budgets'] = {'low': 0.5, 'mid': 0.3, 'high': 0.2}
    if method == 'benchmark_tracking':
        kwargs['benchmark_weights'] = {'low': 0.5, 'mid': 0.3, 'high': 0.2}
    result = A.allocate(
        returns, method=method, window=60, rebalance=20, cost=0.0005,
        min_weight=0.05, max_weight=0.6, turnover_limit=0.5,
        n_clusters=2, **kwargs)
    weights = result.weights.iloc[-1]
    assert weights.sum() == pytest.approx(1.0)
    assert float(weights.min()) >= 0.05 - 1e-6
    assert float(weights.max()) <= 0.6 + 1e-6
    assert result.method == method
    assert result.metrics['execution'] == 'next_close'
    assert result.metrics['n_strategies'] == 3
    assert result.metrics['effective_n'] >= 1.0
    assert result.constraints['min_weight'] == pytest.approx(0.05)
    assert result.constraints['max_weight'] == pytest.approx(0.6)
    assert np.isfinite(result.net.to_numpy(dtype=float)).all()


def test_bounds_dict_and_list_form():
    returns = _returns()
    result = A.allocate(
        returns, method='equal', window=60, rebalance=20,
        min_weight={'low': 0.4}, max_weight={'high': 0.25})
    weights = result.weights.iloc[-1]
    assert weights.sum() == pytest.approx(1.0)
    assert weights['low'] >= 0.4 - 1e-6
    assert weights['high'] <= 0.25 + 1e-6
    result = A.allocate(
        returns, method='equal', window=60, rebalance=20,
        min_weight=[0.1, 0.1, 0.1], max_weight=[0.6, 0.6, 0.6])
    weights = result.weights.iloc[-1]
    assert np.allclose(weights.to_numpy(dtype=float), 1 / 3, atol=1e-5)


def test_invalid_bounds_and_missing_requirements():
    returns = _returns()
    with pytest.raises(ValueError):
        A.allocate(returns, method='equal', min_weight=0.6, max_weight=0.2)
    with pytest.raises(ValueError):
        A.allocate(returns, method='equal', min_weight=0.5)
    with pytest.raises(ValueError):
        A.allocate(returns, method='equal', max_weight=0.2)
    with pytest.raises(ValueError):
        A.allocate(returns, method='equal',
                   min_weight=[0.1, 0.1], max_weight=0.6)
    with pytest.raises(ValueError, match='budgets'):
        A.allocate(returns, method='risk_budget')
    with pytest.raises(ValueError, match='benchmark'):
        A.allocate(returns, method='benchmark_tracking')


def test_allow_short_enables_negative_weights():
    rng = np.random.default_rng(7)
    n = 120
    frame = pd.DataFrame({
        'up': 0.02 + rng.normal(0, 0.001, n),
        'mid': rng.normal(0, 0.001, n),
        'down': -0.02 + rng.normal(0, 0.001, n),
    }, index=pd.date_range('2025-01-01', periods=n, freq='D'))
    short = A.allocate(
        frame, method='max_return', window=60, rebalance=10,
        min_weight=-0.5, max_weight=1.0, allow_short=True)
    assert short.weights.iloc[-1]['down'] < 0
    assert short.constraints['allow_short'] is True
    long_only = A.allocate(
        frame, method='max_return', window=60, rebalance=10,
        min_weight=-0.5, max_weight=1.0, allow_short=False)
    assert (long_only.weights.dropna().to_numpy(dtype=float) >= -1e-9).all()


def test_turnover_limit_caps_each_rebalance():
    index = pd.date_range('2025-01-01', periods=120, freq='D')
    a = np.concatenate([np.full(60, 0.01), np.full(60, -0.01)])
    b = np.concatenate([np.full(60, -0.01), np.full(60, 0.01)])
    frame = pd.DataFrame({'a': a, 'b': b}, index=index)
    limit = 0.1
    result = A.allocate(
        frame, method='max_return', window=20, rebalance=10,
        turnover_limit=limit)
    weights = result.weights.dropna()
    delta = (weights.diff().iloc[1:] - 0).abs().sum(axis=1) * 0.5
    assert float(delta.max()) <= limit + 1e-6
    assert float(delta.max()) > limit * 0.5
    assert result.metrics['turnover_limit'] == pytest.approx(limit)


def test_benchmark_tracking_approaches_benchmark_weights():
    result = A.allocate(
        _returns(), method='benchmark_tracking', window=60, rebalance=20,
        benchmark_weights={'low': 0.5, 'mid': 0.3, 'high': 0.2})
    weights = result.weights.iloc[-1]
    assert weights['low'] == pytest.approx(0.5, abs=0.02)
    assert weights['mid'] == pytest.approx(0.3, abs=0.02)
    assert weights['high'] == pytest.approx(0.2, abs=0.02)
    single = A.allocate(
        _returns(), method='benchmark_tracking', window=60, rebalance=20,
        benchmark='low')
    assert single.weights.iloc[-1]['low'] > 0.9


def test_custom_allocation_file_and_params(tmp_path):
    path = tmp_path / 'allocation.py'
    path.write_text(
        'def allocate(returns, tilt=1.0, **kwargs):\n'
        "    return {'low': float(tilt), 'mid': 1.0, 'high': 1.0}\n",
        encoding='utf-8')
    result = A.allocate(
        _returns(), method='custom', window=60, rebalance=20,
        custom_file=str(path), custom_params={'tilt': 3.0},
        min_weight=0.1, max_weight=0.8)
    weights = result.weights.iloc[-1]
    assert weights.sum() == pytest.approx(1.0)
    assert weights['low'] == pytest.approx(0.6, abs=1e-4)
    assert weights['mid'] == pytest.approx(0.2, abs=1e-4)
    with pytest.raises(ValueError):
        A.custom_weights(_returns(), str(tmp_path / 'missing.py'))
    broken = tmp_path / 'broken.py'
    broken.write_text('VALUE = 1\n', encoding='utf-8')
    with pytest.raises(ValueError, match='allocate'):
        A.custom_weights(_returns(), str(broken))


def test_allocation_is_point_in_time():
    returns = _returns()
    changed = returns.copy()
    changed.iloc[200:] *= -5.0
    original = A.allocate(returns, method='risk_parity', window=60,
                          rebalance=10, cost=0.0005)
    altered = A.allocate(changed, method='risk_parity', window=60,
                         rebalance=10, cost=0.0005)
    assert np.allclose(original.net.iloc[:200].to_numpy(),
                       altered.net.iloc[:200].to_numpy(), equal_nan=True)


def test_lab_api_allocation_constraints_catalog_and_snapshot(tmp_path):
    index = pd.date_range('2026-01-01', periods=160, freq='D')
    rng = np.random.default_rng(11)
    paths = {}
    for name, drift in (('a', 0.001), ('b', 0.0005), ('c', -0.0005)):
        path = tmp_path / f'{name}.csv'
        pd.Series(drift + rng.normal(0, 0.01, len(index)),
                  index=index).to_csv(path, index_label='datetime')
        paths[name] = str(path)
    result = lab_api.dispatch('lab_allocation', {
        'root': str(tmp_path), 'returns': paths,
        'method': 'max_sharpe', 'window': 40, 'rebalance': 10,
        'cost': 0.0005, 'min_weight': 0.1, 'max_weight': 0.6,
        'turnover_limit': 0.5, 'risk_aversion': 3,
        'rf': 0.01, 'publish': True, 'name': 'c1-snapshot',
    })
    assert result['method'] == 'max_sharpe'
    assert len(result['method_catalog']) == 15
    assert result['constraints']['min_weight'] == pytest.approx(0.1)
    assert result['constraints']['max_weight'] == pytest.approx(0.6)
    assert result['metrics']['execution'] == 'next_close'
    latest = result['weights'][-1]
    assert sum(latest.values()) == pytest.approx(1.0, abs=1e-4)
    assert all(0.1 - 1e-4 <= value <= 0.6 + 1e-4
               for value in latest.values())
    run_id = result['ledger_run_id']
    assert run_id
    record = Ledger(str(tmp_path)).get(run_id)
    assert record is not None
    assert record.stage == 'backtest'
    assert record.strategy == 'allocation'
    assert record.params['turnover_limit'] == pytest.approx(0.5)
    snapshot_id = result['snapshot_id']
    assert snapshot_id
    snapshot = SnapshotStore(str(tmp_path)).get(snapshot_id)
    assert snapshot is not None
    assert snapshot.get('kind') == 'allocation'
    payload = snapshot.get('payload') or {}
    assert payload.get('method') == 'max_sharpe'
    assert payload.get('constraints', {}).get('max_weight') == pytest.approx(0.6)


def test_lab_api_allocation_custom_file(tmp_path):
    index = pd.date_range('2026-01-01', periods=80, freq='D')
    paths = {}
    for name in ('a', 'b'):
        path = tmp_path / f'{name}.csv'
        pd.Series(np.full(len(index), 0.001), index=index).to_csv(
            path, index_label='datetime')
        paths[name] = str(path)
    custom = tmp_path / 'allocation.py'
    custom.write_text(
        'def allocate(returns, overweight="a", **kwargs):\n'
        '    return {col: (3.0 if col == overweight else 1.0)\n'
        '            for col in returns.columns}\n',
        encoding='utf-8')
    result = lab_api.dispatch('lab_allocation', {
        'root': str(tmp_path), 'returns': paths, 'method': 'custom',
        'window': 20, 'rebalance': 5, 'custom_file': str(custom),
        'custom_params': {'overweight': 'a'}, 'record': False,
    })
    assert result['method'] == 'custom'
    assert result['weights'][-1]['a'] == pytest.approx(0.75, abs=1e-4)
    assert result['params']['custom_file'] == str(custom)
    with pytest.raises(ValueError):
        lab_api.dispatch('lab_allocation', {
            'root': str(tmp_path), 'returns': paths,
            'method': 'benchmark_tracking', 'window': 20,
            'rebalance': 5, 'record': False,
        })
