"""C2 Signal 因子研究工作台 ✓"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minibt import safe_formula
from minibt.desk import lab_api
from minibt.lab import signal as S
from minibt.lab.ledger import Ledger
from minibt.lab.panel import Panel
from minibt.lab.snapshots import SnapshotStore


def _panel(n=180, count=5, seed=5):
    rng = np.random.default_rng(seed)
    dates = pd.date_range('2026-01-01', periods=n, freq='D')
    frames = {}
    for index in range(count):
        close = 100.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.01, n)))
        frames[f'i{index}'] = pd.DataFrame({
            'open': close,
            'high': close * 1.01,
            'low': close * 0.99,
            'close': close,
            'volume': rng.integers(1000, 5000, n).astype(float),
        }, index=dates)
    return Panel.from_frames(frames)


def test_safe_formula_shared_core_and_guard():
    matcher = safe_formula.compile_formula(
        'pct > 0 and abs(volume) >= 1e6',
        variables={'chg_pct', 'volume'}, aliases={'pct': 'chg_pct'})
    assert matcher({'chg_pct': 1.2, 'volume': 2_000_000})
    assert not matcher({'chg_pct': -1.0, 'volume': 2_000_000})
    assert not matcher({'chg_pct': None, 'volume': 2_000_000})
    with pytest.raises(ValueError, match='未知公式函数'):
        safe_formula.compile_formula(
            'open("x")', variables={'volume'})
    with pytest.raises(ValueError, match='未知公式变量'):
        safe_formula.compile_formula('secret > 1', variables={'volume'})
    with pytest.raises(ValueError, match='公式无法解析'):
        safe_formula.compile_formula('last.__class__', variables={'last'})
    with pytest.raises(ValueError, match='公式不能为空'):
        safe_formula.compile_formula('   ')
    variables = safe_formula.formula_variables(
        'pct > 0 and volume > 1 and other > 2',
        variables={'chg_pct', 'volume'}, aliases={'pct': 'chg_pct'})
    assert variables == {'chg_pct', 'volume'}


def test_time_splits_are_ordered_and_purged():
    dates = pd.date_range('2026-01-01', periods=100, freq='D')
    splits = S.time_splits(dates, ratios=(0.6, 0.2, 0.2), horizon=3,
                           purge=True)
    train, valid, test = splits['train'], splits['valid'], splits['test']
    assert len(train) > 0 and len(valid) > 0 and len(test) > 0
    assert train.max() < valid.min() < valid.max() < test.min()
    assert len(train) == 60 - 3
    assert len(valid) == 20 - 3
    assert len(test) == 20
    unpurged = S.time_splits(dates, ratios=(0.6, 0.2, 0.2), horizon=3,
                             purge=False)
    assert len(unpurged['train']) == 60
    assert len(unpurged['valid']) == 20
    bounds = S.split_bounds(splits, horizon=3)
    assert [item['name'] for item in bounds] == ['train', 'valid', 'test']
    assert all(item['purge'] == 3 for item in bounds)
    with pytest.raises(ValueError, match='太短'):
        S.time_splits(dates[:4])
    with pytest.raises(ValueError, match='ratios'):
        S.time_splits(dates, ratios=(0.6, 0.4))


def test_evaluate_signal_cross_section_rank_ic_groups_and_portfolio():
    rng = np.random.default_rng(9)
    n = 180
    dates = pd.date_range('2026-01-01', periods=n, freq='D')
    columns = ['a', 'b', 'c', 'd', 'e']
    factor = pd.DataFrame(rng.normal(0, 1, (n, len(columns))),
                          index=dates, columns=columns)
    label = factor * 0.01 + pd.DataFrame(
        rng.normal(0, 0.0005, (n, len(columns))), index=dates,
        columns=columns)
    report = S.evaluate_signal(
        factor, label=label, horizon=1, n_groups=5,
        ratios=(0.6, 0.2, 0.2), purge=True, cost=0.001, name='planted')
    assert report.mode == 'cross-section'
    assert report.direction == 1
    assert set(report.splits) == {'train', 'valid', 'test', 'all'}
    for name in ('train', 'valid', 'test', 'all'):
        assert report.splits[name]['n_dates'] > 0
        assert report.splits[name]['rank_ic_mean'] > 0.5
        assert report.splits[name]['rank_icir'] > 0.5
    assert report.summary['rank_ic_mean'] > 0.5
    assert report.groups['test']['Group1'] > report.groups['test']['Group5']
    assert report.verdict['passed'] is True
    assert report.verdict['split'] == 'test'
    for column in ('long_short_net', 'long_net', 'turnover', 'cost'):
        assert column in report.portfolio.columns
    assert report.portfolio['long_short_net'].dropna().mean() > 0
    assert report.latest['long'] and report.latest['short']
    assert len(report.split_bounds) == 3
    assert report.values.shape == factor.shape


def test_evaluate_signal_single_instrument_and_direction_auto():
    rng = np.random.default_rng(13)
    n = 200
    dates = pd.date_range('2026-01-01', periods=n, freq='D')
    factor = pd.DataFrame({'only': rng.normal(0, 1, n)}, index=dates)
    label = factor * 0.01 + pd.DataFrame(
        {'only': rng.normal(0, 0.0005, n)}, index=dates)
    report = S.evaluate_signal(
        factor, label=label, horizon=1, n_groups=5, direction=1,
        timing_window=20, name='timing')
    assert report.mode == 'time-series'
    assert report.summary['rank_ic_mean'] > 0.3
    assert report.groups['all']
    assert report.portfolio['long_short_net'].notna().any()
    auto = S.evaluate_signal(
        factor, label=-label, horizon=1, n_groups=5,
        direction='auto', timing_window=20, name='auto')
    assert auto.direction == -1
    assert auto.summary['rank_ic_mean'] > 0
    with pytest.raises(ValueError, match='direction'):
        S.evaluate_signal(factor, label=label, direction=2)


def test_combine_factor_frames_weights_use_train_only():
    rng = np.random.default_rng(21)
    n = 160
    dates = pd.date_range('2026-01-01', periods=n, freq='D')
    columns = ['a', 'b', 'c']
    good = pd.DataFrame(rng.normal(0, 1, (n, 3)), index=dates,
                        columns=columns)
    noise = pd.DataFrame(rng.normal(0, 1, (n, 3)), index=dates,
                         columns=columns)
    label = good * 0.01 + pd.DataFrame(
        rng.normal(0, 0.0005, (n, 3)), index=dates, columns=columns)
    splits = S.time_splits(dates, horizon=1)
    combined, weights, ics = S.combine_factor_frames(
        {'good': good, 'noise': noise}, label, splits['train'], method='ic')
    assert combined.shape == good.shape
    assert weights['good'] > weights['noise']
    assert pytest.approx(sum(abs(item) for item in weights.values())) == 1.0
    assert ics['good']['rank_ic_mean'] > ics['noise']['rank_ic_mean']
    assert ics['good']['n'] > 0
    changed = label.copy()
    changed.iloc[-20:] *= -100.0
    _, weights_after, _ = S.combine_factor_frames(
        {'good': good, 'noise': noise}, changed, splits['train'],
        method='ic')
    assert weights_after == pytest.approx(weights)
    equal, equal_weights, _ = S.combine_factor_frames(
        {'good': good, 'noise': noise}, label, splits['train'],
        method='equal')
    assert equal.notna().any().any()
    assert equal_weights == {'good': 0.5, 'noise': 0.5}
    _, custom_weights, _ = S.combine_factor_frames(
        {'good': good, 'noise': noise}, label, splits['train'],
        weights={'good': 2.0, 'noise': 1.0})
    assert custom_weights == {'good': 2.0, 'noise': 1.0}
    with pytest.raises(ValueError, match='combine'):
        S.combine_factor_frames(
            {'good': good, 'noise': noise}, label, splits['train'],
            method='nope')


def test_formula_signal_guard_and_causal_no_lookahead():
    panel = _panel(n=160, count=4)
    factor, name = S.formula_signal(
        panel, 'CSRank(Ref($close, 5) / $close - 1)')
    assert factor.shape == panel['close'].shape
    assert name == 'CSRank(Ref($close, 5) / $close - 1)'
    with pytest.raises(ValueError, match='未来'):
        S.formula_signal(panel, 'Ref($close, -1) / $close - 1')
    with pytest.raises(ValueError):
        S.formula_signal(panel, 'NoSuch($close)')
    with pytest.raises(ValueError, match='表达式不能为空'):
        S.formula_signal(panel, '   ')

    original = S.evaluate_signal(
        factor, panel=panel, horizon=1, n_groups=2,
        ratios=(0.6, 0.2, 0.2), purge=True, direction=1)
    frames = {name_: frame.copy() for name_, frame in panel.fields.items()}
    dates = panel.dates
    test_start = S.time_splits(dates, ratios=(0.6, 0.2, 0.2),
                               horizon=1, purge=False)['test'][0]
    for frame in frames.values():
        frame.loc[frame.index >= test_start] *= 1.5
    future_panel = Panel.from_frames({
        name_: pd.DataFrame({
            field: frames[field][name_] for field in frames
        }) for name_ in panel.instruments})
    changed_factor, _ = S.formula_signal(
        future_panel, 'CSRank(Ref($close, 5) / $close - 1)')
    altered = S.evaluate_signal(
        changed_factor, panel=future_panel, horizon=1, n_groups=2,
        ratios=(0.6, 0.2, 0.2), purge=True, direction=1)
    for split in ('train', 'valid'):
        for key in ('rank_ic_mean', 'long_short_mean', 'n_dates'):
            left = original.splits[split].get(key)
            right = altered.splits[split].get(key)
            if isinstance(left, float) and np.isnan(left):
                assert np.isnan(right)
            else:
                assert left == pytest.approx(right)
        assert original.groups[split] == pytest.approx(
            altered.groups[split])


def test_long_short_portfolio_cost_and_turnover():
    rng = np.random.default_rng(31)
    n = 120
    dates = pd.date_range('2026-01-01', periods=n, freq='D')
    columns = ['a', 'b', 'c', 'd']
    factor = pd.DataFrame(rng.normal(0, 1, (n, 4)), index=dates,
                          columns=columns)
    label = factor * 0.01
    free = S.long_short_portfolio(factor, label, n_groups=2, cost=0.0)
    paid = S.long_short_portfolio(factor, label, n_groups=2, cost=0.01)
    assert free['turnover'].gt(0).any()
    assert (free['long_short_net'] >= paid['long_short_net'] - 1e-12).all()
    assert paid['cost'].sum() > 0
    single = S.long_short_portfolio(
        factor[['a']], label[['a']], n_groups=5, cost=0.001,
        timing_window=20)
    assert single['long_short_net'].notna().any()


def test_signal_report_save_and_load(tmp_path):
    rng = np.random.default_rng(41)
    n = 140
    dates = pd.date_range('2026-01-01', periods=n, freq='D')
    factor = pd.DataFrame(rng.normal(0, 1, (n, 3)), index=dates,
                          columns=['a', 'b', 'c'])
    label = factor * 0.01
    report = S.evaluate_signal(factor, label=label, n_groups=2, name='saved')
    paths = report.save(tmp_path, prefix='signal')
    names = {Path(path).name for path in paths}
    assert {'signal.json', 'signal_ic.csv', 'signal_portfolio.csv',
            'signal_values.csv', 'signal_groups.csv'} <= names
    saved = json.loads((tmp_path / 'signal.json').read_text(encoding='utf-8'))
    assert saved['name'] == 'saved'
    assert saved['splits']['test']['n_dates'] > 0
    assert 'train' in saved['groups']


def _write_panel_csvs(tmp_path, panel):
    paths = {}
    for name in panel.instruments:
        path = tmp_path / f'{name}.csv'
        frame = pd.DataFrame({
            field: panel[field][name] for field in panel.fields
        })
        frame.to_csv(path, index_label='datetime')
        paths[name] = str(path)
    return paths


def test_lab_api_signal_study_snapshot_and_files(tmp_path):
    panel = _panel(n=160, count=3)
    paths = _write_panel_csvs(tmp_path, panel)
    result = lab_api.dispatch('lab_signal_study', {
        'root': str(tmp_path),
        'data': {'paths': paths},
        'expression': 'CSRank(Ref($close, 5) / $close - 1)',
        'horizon': 1, 'n_groups': 2,
        'ratios': [0.6, 0.2, 0.2], 'purge': True,
        'direction': 'auto', 'cost': 0.0005,
        'publish': True, 'name': 'c2-snapshot',
    })
    assert result['name'] == 'c2-snapshot'
    assert result['mode'] == 'cross-section'
    assert result['direction'] in (-1, 1)
    assert len(result['split_bounds']) == 3
    assert set(result['splits']) == {'train', 'valid', 'test', 'all'}
    assert 'rank_ic_mean' in result['summary']
    assert result['portfolio']
    assert result['portfolio'][-1].get('datetime') or result['portfolio'][-1].get('index')
    for path in (result['files'] or []):
        assert Path(path).is_file()
    assert Path(result['values_file']).is_file()
    assert Path(result['ic_file']).is_file()
    assert Path(result['portfolio_file']).is_file()
    run_id = result['ledger_run_id']
    assert run_id
    record = Ledger(str(tmp_path)).get(run_id)
    assert record is not None
    assert record.stage == 'research'
    assert record.params['purge'] is True
    snapshot_id = result['snapshot_id']
    assert snapshot_id
    snapshot = SnapshotStore(str(tmp_path)).get(snapshot_id)
    assert snapshot is not None
    assert snapshot.get('kind') == 'signal'
    payload = snapshot.get('payload') or {}
    assert payload.get('mode') == 'cross-section'
    assert payload.get('splits', {}).get('test', {}).get('n_dates', 0) > 0


def test_lab_api_signal_study_multi_factor_and_errors(tmp_path):
    panel = _panel(n=140, count=3)
    paths = _write_panel_csvs(tmp_path, panel)
    result = lab_api.dispatch('lab_signal_study', {
        'root': str(tmp_path),
        'data': {'paths': paths},
        'factors': [
            {'kind': 'expression', 'name': 'mom',
             'expression': 'CSRank(Ref($close, 5) / $close - 1)'},
            {'kind': 'expression', 'name': 'vol',
             'expression': 'CSRank(Mean($volume, 5))'},
        ],
        'combine': 'ic', 'horizon': 1, 'n_groups': 2,
        'train_ratio': 0.6, 'publish': False,
    })
    assert set(result['weights']) == {'mom', 'vol'}
    assert set(result['factor_ics']) == {'mom', 'vol'}
    assert result['name'] == 'combine_ic'
    assert result['snapshot_id'] == ''
    with pytest.raises(ValueError, match='data'):
        lab_api.dispatch('lab_signal_study', {'root': str(tmp_path)})
    with pytest.raises(ValueError, match='method'):
        lab_api.dispatch('lab_signal_study', {
            'root': str(tmp_path), 'data': {'paths': paths},
            'expression': 'CSRank($close)', 'method': 'bad',
        })
    with pytest.raises(ValueError, match='未来'):
        lab_api.dispatch('lab_signal_study', {
            'root': str(tmp_path), 'data': {'paths': paths},
            'expression': 'Ref($close, -1) / $close - 1',
        })
    with pytest.raises(ValueError, match='direction'):
        lab_api.dispatch('lab_signal_study', {
            'root': str(tmp_path), 'data': {'paths': paths},
            'expression': 'CSRank($close)', 'direction': 3,
        })
    with pytest.raises(ValueError, match='ratios'):
        lab_api.dispatch('lab_signal_study', {
            'root': str(tmp_path), 'data': {'paths': paths},
            'expression': 'CSRank($close)', 'ratios': [0.6, 0.4],
        })
