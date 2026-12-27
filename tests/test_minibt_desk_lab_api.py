"""策略实验室桥接层（M1/M2）：`minibt.desk.lab_api` + desk 命令表 ✓

M1 = 纯函数（JSON in → JSON out，不启动窗口也能调）
M2 = desk 命令注册 + `minibt desk --check` / `api_snapshot` 能看到端点
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minibt.desk import lab_api
from minibt.desk.app import Desk
from minibt.desk import protocol


# ---------------------------------------------------------------------------
# 端点表 / 数据装载
# ---------------------------------------------------------------------------
def test_endpoints_match_the_plan():
    names = lab_api.names()
    assert names == ['lab_factor', 'lab_factor_corr', 'lab_factor_combine',
                     'lab_allocation', 'lab_apply_run', 'lab_signal_study',
                     'lab_columns',
                     'lab_local_data', 'lab_local_tdx', 'lab_job_start',
                     'lab_job_status', 'lab_job_cancel', 'lab_job_queue',
                     'lab_notebook', 'lab_contract_info',
                     'lab_indicator_catalog', 'lab_indicator_probe',
                     'lab_overfit', 'lab_scan', 'lab_walkforward',
                     'lab_lookahead', 'lab_snapshot',
                     'lab_gate', 'lab_pipeline', 'lab_ledger', 'lab_wizard',
                     'lab_charts', 'lab_analyze', 'lab_summary',
                     'lab_strategy_backtest', 'lab_strategy_optimize',
                     'lab_optimize_options', 'lab_roll', 'lab_library',
                     'lab_signal',
                     'lab_candidates', 'lab_templates',
                     'lab_gpg', 'lab_report', 'lab_reproduce', 'lab_batch', 'lab_verdict',
                     'lab_portfolio', 'lab_workflow']
    for item in lab_api.describe():
        assert item['label'] and item['doc']
        assert isinstance(item['fields'], list)


def test_load_frame_accepts_path_name_rows_and_time_column(tmp_path):
    path = tmp_path / 'data.csv'
    pd.DataFrame({'datetime': ['2026-01-01 09:00', '2026-01-01 09:01'],
                  'close': [1.0, 2.0]}).to_csv(path, index=False)

    by_path = lab_api.load_frame(str(path))
    assert list(by_path.index) == list(pd.to_datetime(
        ['2026-01-01 09:00', '2026-01-01 09:01']))
    assert by_path.index.name == 'datetime'

    by_dict = lab_api.load_frame({'path': str(path)})
    assert by_dict.shape == by_path.shape

    by_rows = lab_api.load_frame({'rows': [{'close': 1.0}, {'close': 2.0}]})
    assert list(by_rows['close']) == [1.0, 2.0]

    with pytest.raises(FileNotFoundError):
        lab_api.load_frame('no-such-file.csv')


def test_series_of_accepts_list_dict_and_column(tmp_path):
    frame = pd.DataFrame({'close': [1.0, 2.0], 'rsi': [30.0, 70.0]})
    assert lab_api.series_of([1, 2, 3]).tolist() == [1.0, 2.0, 3.0]
    assert lab_api.series_of({'values': [4, 5]}).tolist() == [4.0, 5.0]
    assert lab_api.series_of('rsi', frame=frame).tolist() == [30.0, 70.0]
    with pytest.raises(ValueError):
        lab_api.series_of({'column': 'close'}, frame=frame)


# ---------------------------------------------------------------------------
# 1) 因子
# ---------------------------------------------------------------------------
@pytest.fixture()
def market_csv(tmp_path):
    rng = np.random.default_rng(7)
    n = 800
    returns = rng.normal(0.0002, 0.01, n)
    price = 100.0 * np.exp(np.cumsum(returns))
    future = pd.Series(price).shift(-1) / pd.Series(price) - 1.0
    good = future.fillna(0.0).to_numpy() + rng.normal(0.0, 0.004, n)
    frame = pd.DataFrame({
        'datetime': pd.date_range('2025-01-01', periods=n, freq='h'),
        'close': price, 'rsi14': good, 'noise': rng.normal(0.0, 1.0, n),
    })
    path = tmp_path / 'market.csv'
    frame.to_csv(path, index=False)
    return path


def test_factor_eval_flags_predictive_and_noise(market_csv):
    good = lab_api.factor_eval({'data': str(market_csv), 'factor': 'rsi14',
                                'price': 'close', 'horizons': [1, 5]})
    assert good['summary']['passed'] is True
    assert [item['horizon'] for item in good['ic']] == [1, 5]
    assert set(good['layered']) == {1, 5}
    assert good['turnover']

    noise = lab_api.factor_eval({'data': str(market_csv), 'factor': 'noise',
                                 'price': 'close'})
    assert noise['summary']['passed'] is False
    assert noise['summary']['reasons']


def test_factor_eval_with_returns_column(market_csv):
    frame = pd.read_csv(market_csv)
    frame['fwd'] = frame['close'].shift(-1) / frame['close'] - 1.0
    path = market_csv.parent / 'with_returns.csv'
    frame.to_csv(path, index=False)
    payload = lab_api.factor_eval({'data': str(path), 'factor': 'rsi14',
                                   'returns': 'fwd'})
    assert payload['summary']['primary_horizon'] == 1


@pytest.fixture()
def kline_csv(tmp_path):
    rng = np.random.default_rng(11)
    n = 600
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n)))
    frame = pd.DataFrame({
        'datetime': pd.date_range('2025-01-01', periods=n, freq='h'),
        'open': close * (1 + rng.normal(0, 0.0005, n)),
        'high': close * 1.01,
        'low': close * 0.99,
        'close': close,
        'volume': rng.integers(100, 1000, n).astype(float),
    })
    path = tmp_path / 'kline.csv'
    frame.to_csv(path, index=False)
    return path


def test_local_data_lists_csv_items():
    payload = lab_api.local_data({})
    assert isinstance(payload['items'], list)
    assert isinstance(payload['folders'], list)
    assert 'periods' in payload['tdx']
    if payload['items']:
        row = payload['items'][0]
        assert {'key', 'name', 'path', 'source', 'rows'} <= set(row)


def test_local_tdx_lists_periods():
    payload = lab_api.local_tdx({'period': 'day', 'limit': 2})
    assert payload['type'] == 'local_tdx'
    assert payload['period'] == 'day'
    assert isinstance(payload['items'], list)
    for row in payload['items']:
        assert {'key', 'path', 'period', 'label'} <= set(row)


def test_indicator_catalog_lists_builtins_with_params():
    payload = lab_api.indicator_catalog({})
    assert payload['total'] > 100
    keys = {item['key'] for item in payload['items']}
    assert 'pta_rsi' in keys and 'tqta_BOLL' in keys
    assert not any(key.startswith(('pair_', 'factor_', 'ts_')) for key in keys)
    rsi = next(item for item in payload['items'] if item['key'] == 'pta_rsi')
    assert rsi['section'] == 'pta'
    assert any(param['name'] == 'length' for param in rsi['params'])
    assert payload['groups'][0]['sections'][0]['key'] == 'all'


def test_indicator_probe_series_and_frame(kline_csv):
    series = lab_api.indicator_probe({'data': str(kline_csv),
                                      'key': 'pta_rsi'})
    assert series['kind'] == 'series'
    assert series['lines'][0]['name'] == 'rsi'
    assert series['params']['length'] == 14

    frame = lab_api.indicator_probe({'data': str(kline_csv),
                                     'key': 'tqta_BOLL'})
    assert frame['kind'] == 'frame'
    assert len(frame['lines']) == 3
    assert {'mid', 'top', 'bottom'} == {
        line['name'] for line in frame['lines']}

    with pytest.raises(ValueError):
        lab_api.indicator_probe({'data': str(kline_csv),
                                 'key': 'no_such_indicator'})


def test_factor_eval_uses_indicator_series_and_params(kline_csv):
    payload = lab_api.factor_eval({
        'data': str(kline_csv), 'price': 'close', 'horizons': [1, 5],
        'factors': [{'key': 'pta_rsi', 'label': 'RSI',
                     'params': {'length': 14}}]})
    assert payload['name'].startswith('RSI')
    assert [row['horizon'] for row in payload['ic']] == [1, 5]
    assert payload['summary']['passed'] in (True, False)

    other = lab_api.factor_eval({
        'data': str(kline_csv), 'price': 'close',
        'factors': [{'key': 'pta_rsi', 'label': 'RSI',
                     'params': {'length': 7}}]})
    assert other['name'] != payload['name'] or other['meta']['n_obs'] > 0


def test_factor_eval_defaults_price_to_close(kline_csv):
    # 因子页没选价格列（下拉未填）→ 后端默认 close，不能直接失败 ✓
    payload = lab_api.factor_eval({
        'data': str(kline_csv),
        'factors': [{'key': 'pta_rsi', 'label': 'RSI',
                     'params': {'length': 14}}]})
    assert payload['name'].startswith('RSI')
    assert payload['summary']['primary_horizon'] == 1


def test_factor_eval_reuses_same_indicator_params(kline_csv, monkeypatch):
    calls = []
    original = lab_api._indicator_result

    def counting(frame, key, params=None):
        calls.append((key, dict(params or {})))
        return original(frame, key, params)

    monkeypatch.setattr(lab_api, '_indicator_result', counting)
    payload = lab_api.factor_eval({
        'data': str(kline_csv), 'price': 'close',
        'factors': [
            {'key': 'tqta_BOLL', 'label': 'BOLL', 'line': 'top'},
            {'key': 'tqta_BOLL', 'label': 'BOLL', 'line': 'mid'},
            {'key': 'tqta_BOLL', 'label': 'BOLL', 'line': 'bottom'},
        ]})
    assert len(payload['factors']) == 3
    # 同指标 + 同参数只算一次 BOLL，再取 3 条线 ✓
    assert [key for key, _params in calls] == ['tqta_BOLL']


def test_factor_eval_recomputes_when_params_differ(kline_csv, monkeypatch):
    calls = []
    original = lab_api._indicator_result

    def counting(frame, key, params=None):
        calls.append((key, dict(params or {})))
        return original(frame, key, params)

    monkeypatch.setattr(lab_api, '_indicator_result', counting)
    lab_api.factor_eval({
        'data': str(kline_csv), 'price': 'close',
        'factors': [
            {'key': 'pta_rsi', 'label': 'RSI', 'params': {'length': 7}},
            {'key': 'pta_rsi', 'label': 'RSI', 'params': {'length': 14}},
        ]})
    assert len(calls) == 2


def test_factor_eval_multi_indicator_and_correlation(kline_csv):
    payload = lab_api.factor_eval({
        'data': str(kline_csv), 'price': 'close',
        'factors': [
            {'key': 'pta_rsi', 'label': 'RSI', 'params': {'length': 14}},
            {'key': 'tqta_BOLL', 'label': 'BOLL', 'line': 'top'},
            {'key': 'tqta_BOLL', 'label': 'BOLL', 'line': 'bottom'},
        ]})
    assert payload['kind'] == 'multi'
    assert len(payload['factors']) == 3
    labels = payload['correlation']['labels']
    assert len(labels) == 3
    assert len(payload['correlation']['matrix']) == 3
    # 必须是 list-of-list（不是 numpy 数组 / str）：前端要 matrix.map ✓
    assert isinstance(payload['correlation']['matrix'], list)
    assert isinstance(payload['correlation']['matrix'][0], list)


def test_factor_corr_includes_price_and_factors(kline_csv):
    payload = lab_api.factor_corr({
        'data': str(kline_csv), 'price': 'close', 'price_name': 'close',
        'factors': [
            {'key': 'pta_rsi', 'label': 'RSI', 'params': {'length': 14}},
            {'key': 'tqta_BOLL', 'label': 'BOLL', 'line': 'top'},
        ]})
    assert payload['labels'][0] == 'close'
    assert len(payload['labels']) == 3
    assert isinstance(payload['matrix'], list)
    assert len(payload['matrix']) == 3


def test_factor_corr_accepts_selected_indicators(kline_csv):
    payload = lab_api.factor_corr({
        'data': str(kline_csv),
        'factors': [
            {'key': 'pta_rsi', 'label': 'RSI', 'params': {'length': 14}},
            {'key': 'tqta_BOLL', 'label': 'BOLL', 'line': 'top'},
        ]})
    assert len(payload['labels']) == 2
    assert len(payload['matrix']) == 2
    assert isinstance(payload['matrix'], list)
    assert isinstance(payload['matrix'][0], list)


def test_columns_probe(market_csv):
    payload = lab_api.columns({'data': {'path': str(market_csv)}})
    assert payload['columns'] == ['close', 'rsi14', 'noise']
    assert payload['numeric'] == ['close', 'rsi14', 'noise']
    assert payload['rows'] == 800
    assert payload['index'] == 'datetime'
    assert payload['start'] and payload['end']


def test_factor_corr_builds_matrix(market_csv):
    payload = lab_api.factor_corr({'data': str(market_csv),
                                   'columns': ['rsi14', 'noise']})
    assert payload['labels'] == ['rsi14', 'noise']
    assert len(payload['matrix']) == 2
    assert payload['threshold'] == 0.8


# ---------------------------------------------------------------------------
# 2) 过拟合
# ---------------------------------------------------------------------------
def test_overfit_dsr_and_pbo(tmp_path):
    rng = np.random.default_rng(3)
    returns = rng.normal(0.0015, 0.01, 900)
    perf = pd.DataFrame(rng.normal(0.0, 0.01, (400, 4)))
    perf_path = tmp_path / 'perf.csv'
    perf.to_csv(perf_path, index=False)

    payload = lab_api.overfit({
        'returns': returns.tolist(),
        'trial_sharpes': rng.normal(0.0, 0.05, 60).tolist(),
        'perf': {'path': str(perf_path)},
        'bootstrap': {'n_boot': 120, 'seed': 3, 'block_size': 10},
    })
    assert payload['n_obs'] == 900
    assert payload['dsr']['n_trials'] == 60
    assert payload['pbo']['n_trials'] == 4
    assert payload['risk'] in ('低', '中', '高')
    assert payload['ci']['low'] < payload['ci']['estimate'] < payload['ci']['high']


def test_overfit_marks_random_noise_as_high_risk():
    rng = np.random.default_rng(11)
    payload = lab_api.overfit({
        'returns': rng.normal(0.0, 0.01, 500).tolist(),
        'n_trials': 500, 'var_sr': 0.0025})
    assert payload['dsr']['significant'] is False
    assert payload['risk'] == '高'


# ---------------------------------------------------------------------------
# 3) 参数扫描
# ---------------------------------------------------------------------------
def test_scan_plateau_detects_plateau_and_spike(tmp_path):
    rows = [{'length1': a, 'length2': b,
             'sharpe': 1.0 - 0.05 * (abs(a - 2) + abs(b - 2))}
            for a in range(5) for b in range(5)]
    frame = pd.DataFrame(rows)
    path = tmp_path / 'scan.csv'
    frame.to_csv(path, index=False)

    payload = lab_api.scan_plateau({'scan': str(path)})
    assert payload['plateau']['verdict'] == 'plateau'
    assert payload['param_cols'] == ['length1', 'length2']
    assert payload['objective'] == 'sharpe'
    assert payload['best']['length1'] == 2
    assert len(payload['top']) == 5
    # 整张表带回去给前端画热力图 ✓
    assert len(payload['rows']) == 25
    assert set(payload['rows'][0]) >= {'length1', 'length2', 'sharpe'}
    assert payload['grid']['best_params'] == {'length1': 2, 'length2': 2}
    assert len(payload['grid']['cells']) == 25
    cell = lab_api.scan_plateau({'scan': str(path), 'row': 12})
    assert cell['cell']['params'] == {'length1': 2, 'length2': 2}
    assert cell['cell']['rank'] == 1
    assert cell['cell']['metrics']['sharpe'] == pytest.approx(1.0)

    spike = frame.copy()
    spike['sharpe'] = 0.3
    spike.loc[spike.index[12], 'sharpe'] = 2.0
    spike_path = tmp_path / 'spike.csv'
    spike.to_csv(spike_path, index=False)
    assert lab_api.scan_plateau({'scan': str(spike_path)})['plateau']['verdict'] \
        == 'spike'


# ---------------------------------------------------------------------------
# 4) Walk-forward
# ---------------------------------------------------------------------------
def test_walkforward_returns_mode():
    rng = np.random.default_rng(5)
    payload = lab_api.walkforward({
        'returns': rng.normal(0.0005, 0.01, 200).tolist(),
        'train': 100, 'test': 20, 'step': 20})
    assert payload['mode'] == 'returns'
    assert payload['summary']['n_windows'] == 5
    assert len(payload['oos']) == 100
    assert payload['windows'][0]['test_start'] == 100


def test_walkforward_strategy_mode_with_injected_runner(market_csv):
    def runner(file, data, params, name):
        assert len(data) > 0 and name == 'market'
        return pd.Series(np.where(data['close'].diff() > 0, 0.001, -0.0005),
                         index=data.index)

    payload = lab_api.dispatch(
        'lab_walkforward',
        {'mode': 'strategy', 'file': 'demo.py',
         'data': {'market': {'path': str(market_csv)}},
         'train': 300, 'test': 50, 'step': 50},
        runner=runner)
    assert payload['mode'] == 'strategy'
    assert payload['summary']['n_windows'] >= 1
    assert payload['windows'][0]['params'] == {}


def test_walkforward_strategy_mode_uses_research_runner(market_csv, monkeypatch):
    """默认 runner 走 `research.run_strategy_slice(..., with_returns=True)` ✓"""
    from minibt.desk import research

    captured = {}

    def fake_slice(file, frames, params=None, metrics=None, with_returns=False):
        captured['file'] = file
        captured['with_returns'] = with_returns
        frame = next(iter(frames.values()))
        returns = np.where(frame['close'].diff() > 0, 0.001, -0.0005)
        return {'strategies': [{'name': 'Demo', 'metrics': {},
                                'returns': [float(item) for item in returns]}]}

    monkeypatch.setattr(research, 'run_strategy_slice', fake_slice)
    payload = lab_api.walkforward({
        'mode': 'strategy', 'file': 'demo.py',
        'data': {'market': {'path': str(market_csv)}},
        'train': 300, 'test': 50, 'step': 50})
    assert captured == {'file': 'demo.py', 'with_returns': True}
    assert payload['summary']['n_windows'] >= 1
    assert len(payload['oos']) > 0


def test_walkforward_rejects_bad_window():
    with pytest.raises(ValueError):
        lab_api.walkforward({'returns': [0.1] * 50, 'train': 0, 'test': 10})


# ---------------------------------------------------------------------------
# 5) 门槛 / 流水线 / 台账
# ---------------------------------------------------------------------------
def test_gate_check_pure_and_recorded(tmp_path):
    metrics = {'trades': 52, 'sharpe': 1.1, 'max_drawdown': -0.12,
               'profit_factor': 1.4}
    pure = lab_api.gate_check({'stage': 'backtest', 'metrics': metrics})
    assert pure['summary']['passed'] is True
    assert len(pure['frame']) == 4

    root = tmp_path / 'lab'
    recorded = lab_api.gate_check({'stage': 'backtest', 'metrics': metrics,
                                   'root': str(root), 'run_id': 'BT-x'})
    assert recorded['summary']['passed'] is True
    assert (root / 'pipeline.json').is_file()


def test_gate_check_accepts_custom_rules():
    payload = lab_api.gate_check({
        'stage': 'backtest', 'metrics': {'sharpe': 0.9},
        'rules': [{'metric': 'sharpe', 'op': '>=', 'value': 0.5}]})
    assert payload['summary']['passed'] is True


def test_pipeline_status_check_and_reset(tmp_path):
    root = str(tmp_path / 'lab')
    state = lab_api.pipeline_status({'root': root})
    assert [item['stage'] for item in state['status']][0] == 'research'
    assert state['can_advance']['backtest']['ok'] is True

    lab_api.pipeline_status({
        'root': root, 'action': 'check', 'stage': 'backtest',
        'metrics': {'trades': 52, 'sharpe': 1.1, 'max_drawdown': -0.12,
                    'profit_factor': 1.4}})
    state = lab_api.pipeline_status({'root': root})
    assert state['status'][1]['passed'] is True
    assert state['can_advance']['robustness']['ok'] is True
    assert state['can_advance']['papertrade']['ok'] is False

    lab_api.pipeline_status({'root': root, 'action': 'reset',
                             'stage': 'backtest'})
    assert lab_api.pipeline_status({'root': root})['status'][1]['passed'] is False


def test_ledger_list_add_compare_manifest(tmp_path):
    root = str(tmp_path / 'lab')
    added = lab_api.ledger({'root': root, 'action': 'add',
                            'record': {'stage': 'backtest', 'strategy': 'demo',
                                       'params': {'a': 1},
                                       'metrics': {'sharpe': 1.0}}})
    run_id = added['record']['run_id']
    assert run_id.startswith('BT-')

    listed = lab_api.ledger({'root': root, 'action': 'list'})
    assert len(listed['records']) == 1
    assert listed['frame'][0]['param_a'] == 1

    compared = lab_api.ledger({'root': root, 'action': 'compare',
                              'run_ids': [run_id]})
    assert compared['frame'][0]['metric_sharpe'] == 1.0

    manifest = lab_api.ledger({'root': root, 'action': 'manifest'})
    assert 'files' in manifest['manifest']


def test_overview_lists_endpoints_and_root(tmp_path):
    payload = lab_api.overview({'root': str(tmp_path / 'lab')})
    assert len(payload['endpoints']) == len(lab_api.ENDPOINTS)
    assert payload['ledger_runs'] == 0
    assert payload['pipeline']
    assert isinstance(payload['data_names'], list)


def test_dispatch_unknown_endpoint():
    with pytest.raises(KeyError):
        lab_api.dispatch('lab_nope', {})
    with pytest.raises(TypeError):
        lab_api.dispatch('lab_gate', {}, runner=lambda *a: None)


# ---------------------------------------------------------------------------
# M6：发布向导（一键检查 / 阶段通过记录 / 风险预算）
# ---------------------------------------------------------------------------
BACKTEST_METRICS = {'trades': 55, 'sharpe': 1.2, 'max_drawdown': -0.12,
                    'profit_factor': 1.5}


def test_wizard_status_lists_four_stages(tmp_path):
    payload = lab_api.dispatch('lab_wizard', {'root': str(tmp_path / 'lab')})
    assert [item['stage'] for item in payload['stages']] == [
        'backtest', 'robustness', 'papertrade', 'live']
    assert payload['ready_for_live'] is False
    assert payload['stages'][0]['can_check'] is True
    # ★ 「不许跳级」：稳健性要等回测通过后才允许检查 ✓
    assert payload['stages'][1]['can_check'] is False
    assert payload['stages'][1]['blockers']
    assert payload['stages'][2]['can_check'] is False
    assert payload['stages'][2]['blockers']


def test_wizard_advance_needs_a_record(tmp_path):
    with pytest.raises(ValueError, match='台账记录'):
        lab_api.dispatch('lab_wizard', {
            'root': str(tmp_path / 'lab'), 'action': 'advance',
            'stage': 'backtest'})


def test_wizard_advance_uses_latest_record_and_writes_artifacts(tmp_path):
    from minibt.lab import Ledger

    root = str(tmp_path / 'lab')
    ledger = Ledger(root)
    record = ledger.record('backtest', strategy='demo',
                           metrics=dict(BACKTEST_METRICS))

    payload = lab_api.dispatch('lab_wizard', {
        'root': root, 'action': 'advance', 'stage': 'backtest'})
    assert payload['ok'] is True
    assert payload['run_id'] == record.run_id
    names = {Path(item).name for item in payload['artifacts']}
    assert 'backtest_passed.md' in names
    assert 'risk_budget.md' in names
    assert payload['status']['stages'][0]['passed'] is True
    assert payload['ready_for_live'] is False

    text = (tmp_path / 'lab' / 'gates' / 'backtest_passed.md').read_text(
        encoding='utf-8')
    assert record.run_id in text
    assert '利润' not in text and 'trades' in text


def test_wizard_advance_blocks_failing_stage(tmp_path):
    from minibt.lab import Ledger

    root = str(tmp_path / 'lab')
    Ledger(root).record('backtest', strategy='demo',
                        metrics={'trades': 5, 'sharpe': 0.1,
                                 'max_drawdown': -0.9,
                                 'profit_factor': 0.6})
    payload = lab_api.dispatch('lab_wizard', {
        'root': root, 'action': 'advance', 'stage': 'backtest'})
    assert payload['ok'] is False
    assert payload['summary']['n_failed'] == 4
    assert not (tmp_path / 'lab' / 'gates' / 'backtest_passed.md').exists()
    status = lab_api.dispatch('lab_wizard', {'root': root})
    assert status['stages'][0]['passed'] is False


def test_wizard_requires_previous_stage_before_later_ones(tmp_path):
    from minibt.lab import Ledger

    root = str(tmp_path / 'lab')
    Ledger(root).record('robustness', strategy='demo', metrics={
        'oos_trades': 40, 'oos_sharpe': 0.9, 'dsr': 0.97, 'pbo': 0.05,
        'param_cv': 0.2})
    payload = lab_api.dispatch('lab_wizard', {
        'root': root, 'action': 'advance', 'stage': 'robustness'})
    # 回测没过 → 稳健性不能被推进（就算它有台账记录、就算直接给 metrics ✓）
    assert payload['ok'] is False
    assert payload['locked'] is True
    assert payload['blockers'] == ['backtest']
    with pytest.raises(ValueError, match='stage'):
        lab_api.dispatch('lab_wizard', {'root': root, 'action': 'advance',
                                        'stage': 'monkey'})
    status = lab_api.dispatch('lab_wizard', {'root': root})
    assert status['stages'][1]['can_check'] is False
    assert status['stages'][1]['available_run']
    assert status['stages'][1]['passed'] is False


def test_wizard_risk_budget_prefers_observed_drawdown(tmp_path):
    from minibt.lab import Ledger

    root = str(tmp_path / 'lab')
    Ledger(root).record('backtest', strategy='demo',
                        metrics={'max_drawdown': -0.2})
    payload = lab_api.dispatch('lab_wizard', {
        'root': root, 'action': 'risk', 'total_capital': 50000,
        'risk_per_trade': 0.02})
    rows = {row['item']: row['value'] for row in payload['rows']}
    assert rows['单笔最大亏损'] == '1000'
    # 回测回撤 20% × 1.5 = 30%（而不是默认 10%）
    assert rows['最大回撤警戒线'] == '-30.0%'
    text = Path(payload['path']).read_text(encoding='utf-8')
    assert '风险预算表' in text and '50000' in text


def test_wizard_full_flow_ready_for_live(tmp_path):
    from minibt.lab import Ledger

    root = str(tmp_path / 'lab')
    ledger = Ledger(root)
    ledger.record('backtest', metrics=dict(BACKTEST_METRICS))
    ledger.record('robustness', metrics={
        'oos_trades': 40, 'oos_sharpe': 0.9, 'dsr': 0.97, 'pbo': 0.05,
        'param_cv': 0.2})
    ledger.record('papertrade', metrics={
        'signal_match': 0.99, 'missed_rate': 0.0, 'position_match': 1.0})

    for stage in ('backtest', 'robustness', 'papertrade'):
        payload = lab_api.dispatch('lab_wizard', {
            'root': root, 'action': 'advance', 'stage': stage})
        assert payload['ok'] is True, payload['summary']

    status = lab_api.dispatch('lab_wizard', {'root': root})
    assert status['ready_for_live'] is True
    assert all(item['passed'] for item in status['stages'][:3])
    assert len(status['artifacts']) == 3


# ---------------------------------------------------------------------------
# 7) 因子图表（lab_charts）
# ---------------------------------------------------------------------------
def _write_panel_csvs(tmp_path, n=160, count=5):
    rng = np.random.default_rng(21)
    dates = pd.date_range('2025-01-01', periods=n, freq='D')
    paths = {}
    for index, name in enumerate(('a', 'b', 'c', 'd', 'e')[:count]):
        close = 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
        path = tmp_path / f'{name}.csv'
        pd.DataFrame({'datetime': dates, 'open': close,
                      'high': close * 1.01, 'low': close * 0.99,
                      'close': close, 'volume': 1000.0 + index}
                     ).to_csv(path, index=False)
        paths[name] = str(path)
    return paths


def test_lab_charts_generates_seven_html_files(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    paths = _write_panel_csvs(tmp_path)
    payload = lab_api.dispatch('lab_charts', {
        'data': {'paths': paths},
        'factor': 'CSRank(Ref($close, 5) / $close - 1)',
        'theme': 'dark'})
    assert payload['mode'] == 'cross-section'
    keys = [item['key'] for item in payload['charts']]
    assert keys == ['group_cum', 'distribution', 'ic', 'monthly_ic',
                    'ic_hist', 'qq', 'autocorr']
    for item in payload['charts']:
        path = Path(item['file'])
        assert path.is_file() and path.stat().st_size > 1000
        assert item['url'].startswith('/lab_chart?key=')

    # 第二次命中缓存（不再重新生成）
    again = lab_api.dispatch('lab_charts', {
        'data': {'paths': paths},
        'factor': 'CSRank(Ref($close, 5) / $close - 1)',
        'theme': 'dark'})
    assert again['key'] == payload['key']

    html = lab_api.chart_html(payload['key'], 'ic')
    assert 'lightweight' in html.lower()


def test_lab_charts_rejects_bad_keys(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    for key, chart in (('../../etc', 'ic'), ('abcdef123456', 'nope')):
        with pytest.raises(ValueError):
            lab_api.chart_html(key, chart)


def test_lab_charts_single_instrument_skips_cross_section(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    paths = _write_panel_csvs(tmp_path, count=1)
    payload = lab_api.dispatch('lab_charts', {
        'data': {'paths': paths}, 'factor': '$close / Mean($close, 5) - 1'})
    assert payload['mode'] == 'time-series'
    assert 'group_cum' not in [item['key'] for item in payload['charts']]


def test_lab_analyze_multi_contract_factor_horizon(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    paths = _write_panel_csvs(tmp_path)
    payload = lab_api.dispatch('lab_analyze', {
        'data': {'paths': paths}, 'price': 'close',
        'factors': [
            {'kind': 'indicator', 'key': 'pta_rsi', 'label': 'RSI',
             'params': {'length': 14}},
            {'kind': 'expression', 'name': 'mom5',
             'expression': 'Ref($close, 5) / $close - 1'},
        ],
        'horizons': [1, 5], 'n_groups': 3, 'theme': 'light'})
    assert payload['mode'] == 'analysis'
    assert payload['price'] == 'close'
    assert payload['horizons'] == [1, 5]
    assert len(payload['factors']) == 4       # 2 因子 × 2 持有期
    assert len(payload['charts']) == 4        # 每个因子 / 持有期一组
    assert payload['correlation']['labels'][0] == 'close'
    # 图表组的 factor 必须等于报告名（否则前端筛选匹配不到 → 不出图）
    names = {item['name'] for item in payload['factors']}
    assert all(group['factor'] in names for group in payload['charts'])
    assert all(Path(group['charts'][0]['file']).is_file()
               for group in payload['charts'])


def test_lab_charts_supports_multiple_horizons(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    paths = _write_panel_csvs(tmp_path)
    payload = lab_api.dispatch('lab_charts', {
        'data': {'paths': paths},
        'factor': 'CSRank(Ref($close, 5) / $close - 1)',
        'horizons': [1, 5], 'theme': 'light'})
    assert payload['mode'] == 'multi-horizon'
    assert payload['horizons'] == [1, 5]
    assert [group['horizon'] for group in payload['groups']] == [1, 5]
    for group in payload['groups']:
        assert group['charts']
        assert all(Path(item['file']).is_file() for item in group['charts'])


def test_lab_charts_accepts_indicator_factor(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    paths = _write_panel_csvs(tmp_path)
    payload = lab_api.dispatch('lab_charts', {
        'data': {'paths': paths},
        'factors': [{'key': 'pta_rsi', 'label': 'RSI',
                     'params': {'length': 14}}],
        'theme': 'dark'})
    assert payload['mode'] == 'cross-section'
    assert payload['charts']
    assert payload['factor'].startswith('indicator:')
    assert 'pta_rsi' in payload['factor']
    assert all(Path(item['file']).is_file() for item in payload['charts'])


# ---------------------------------------------------------------------------
# 8) 组合回测（lab_portfolio）
# ---------------------------------------------------------------------------
def test_lab_summary_curves_contract_factor_groups(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    paths = _write_panel_csvs(tmp_path)
    payload = lab_api.dispatch('lab_summary', {
        'data': {'paths': paths}, 'price': 'close',
        'factors': [{'kind': 'indicator', 'key': 'pta_rsi',
                     'params': {'length': 14}}],
        'horizon': 1, 'n_groups': 5, 'theme': 'light'})
    assert payload['n_curves'] == 5 * len(paths)
    assert payload['n_groups'] == 5
    assert Path(payload['file']).is_file()
    assert payload['url'].startswith('/lab_chart?key=')
    assert 'Group1' in payload['curves'][0]
    top = lab_api.dispatch('lab_summary', {
        'data': {'paths': paths}, 'price': 'close',
        'factors': [{'kind': 'indicator', 'key': 'pta_rsi',
                     'params': {'length': 14}}],
        'horizon': 1, 'n_groups': 5, 'top_n': 1, 'theme': 'light'})
    assert top['n_curves'] == 1
    assert top['total_curves'] == 5 * len(paths)
    # 因子只有很少不同值时不能整张汇总图报错，要按实际档数降级 ✓
    constant = lab_api.dispatch('lab_summary', {
        'data': {'paths': paths}, 'price': 'close',
        'factors': [{'kind': 'expression', 'name': 'const',
                     'expression': '0 * $close'}],
        'horizon': 1, 'n_groups': 5, 'theme': 'light'})
    assert constant['n_curves'] >= 1
    assert 'Group1' in constant['curves'][0]


def test_lab_roll_builds_continuous_contract(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_STRATEGY_DIR', str(tmp_path / 'strategy-lab'))
    result = lab_api.dispatch('lab_roll', {
        'contracts': {
            'pp': 'tutorials/strategies/datas/DCE_pp2701_60.csv',
            'l': 'tutorials/strategies/datas/DCE_l2701_60.csv'},
        'mode': 'ratio'})
    assert result['rows'] > 0
    assert Path(result['path']).is_file()
    assert result['mode'] == 'ratio'


def test_lab_library_save_list_apply(tmp_path):
    root = str(tmp_path / 'strategy-lab')
    spec = {'name': 'LibFactor', 'kind': 'expression',
            'expression': '0 * $close'}
    saved = lab_api.dispatch('lab_library', {
        'root': root, 'action': 'save', 'kind': 'factor',
        'name': 'LibFactor', 'spec': spec})
    assert saved['item']['id']
    listed = lab_api.dispatch('lab_library', {
        'root': root, 'action': 'list'})
    assert len(listed['items']) == 1
    got = lab_api.dispatch('lab_library', {
        'root': root, 'action': 'apply', 'id': saved['item']['id']})
    assert got['item']['spec']['name'] == 'LibFactor'


def test_lab_signal_returns_targets_and_lots():
    result = lab_api.dispatch('lab_signal', {'spec': {
        'instruments': {
            'pp': 'tutorials/strategies/datas/DCE_pp2701_60.csv',
            'l': 'tutorials/strategies/datas/DCE_l2701_60.csv'},
        'factor': {'kind': 'expression',
                   'expression': 'CSRank(Ref($close, 20) / $close - 1)'},
        'horizon': 1, 'n_groups': 5, 'topk': 1, 'bottomk': 1,
        'long_short': True, 'direction': 1,
    }})
    assert result['advice'] in ('偏多', '偏空', '多空混合', '空仓 / 等待信号')
    assert result['signals']
    assert ({'instrument', 'target', 'suggested_lots', 'reason'}
            <= set(result['signals'][0]))


def test_lab_candidates_add_check_and_remove(tmp_path):
    from minibt.lab import Ledger
    root = str(tmp_path / 'strategy-lab')
    record = Ledger(root).record(
        'backtest', strategy='Demo', metrics={
            'trades': 50, 'sharpe': 1.2, 'max_drawdown': -0.1,
            'profit_factor': 1.4})
    added = lab_api.dispatch('lab_candidates', {
        'root': root, 'action': 'add', 'run_id': record.run_id})
    assert added['candidate']['run_id'] == record.run_id
    checked = lab_api.dispatch('lab_candidates', {
        'root': root, 'action': 'check'})
    assert checked['candidates'][0]['check']['passed'] is True
    removed = lab_api.dispatch('lab_candidates', {
        'root': root, 'action': 'remove', 'run_id': record.run_id})
    assert removed['candidates'] == []


def test_lab_templates_save_list_and_get(tmp_path):
    root = str(tmp_path / 'strategy-lab')
    spec = {'name': 'Tpl', 'instruments': {'a': 'test'},
            'factor': {'kind': 'expression', 'name': 'f',
                       'expression': '0 * $close'}}
    saved = lab_api.dispatch('lab_templates', {
        'root': root, 'action': 'save', 'spec': spec})
    assert saved['template']['id']
    listed = lab_api.dispatch('lab_templates', {
        'root': root, 'action': 'list'})
    assert len(listed['templates']) == 1
    got = lab_api.dispatch('lab_templates', {
        'root': root, 'action': 'get',
        'id': saved['template']['id']})
    assert got['template']['spec']['name'] == 'Tpl'


def test_lab_allocation_builds_multi_strategy_chart(tmp_path):
    index = pd.date_range('2026-01-01', periods=120, freq='D')
    left = tmp_path / 'left.csv'
    right = tmp_path / 'right.csv'
    pd.Series(([0.001, -0.002] * 60), index=index).to_csv(
        left, index_label='datetime')
    pd.Series(([-0.001, 0.003] * 60), index=index).to_csv(
        right, index_label='datetime')
    result = lab_api.dispatch('lab_allocation', {
        'returns': {'left': str(left), 'right': str(right)},
        'method': 'equal', 'window': 20, 'rebalance': 1, 'cost': 0,
        'record': False,
    })
    assert result['n_strategies'] == 2
    assert result['metrics']['n_days'] > 0
    assert Path(result['charts'][0]['file']).is_file()
    assert result['weights']


def test_lab_factor_combine_outputs_weights_and_signal(tmp_path):
    paths = {
        'pp': 'tutorials/strategies/datas/DCE_pp2701_60.csv',
        'l': 'tutorials/strategies/datas/DCE_l2701_60.csv',
    }
    result = lab_api.dispatch('lab_factor_combine', {
        'data': {'paths': paths},
        'factors': [
            {'kind': 'expression', 'name': 'rev20',
             'expression': 'CSRank(Ref($close, 20) / $close - 1)'},
            {'kind': 'expression', 'name': 'mom5',
             'expression': 'CSRank($close / Ref($close, 5) - 1)'},
        ],
        'horizon': 1, 'method': 'icir', 'train_ratio': 0.6,
        'n_groups': 2,
    })
    assert result['n_factors'] == 2
    assert set(result['weights']) == {'rev20', 'mom5'}
    assert result['signal_file'] and Path(result['signal_file']).is_file()
    assert result['summary']['ic_mean'] is not None
    assert result['oos_summary']['ic_mean'] is not None


def test_lab_job_start_status_and_cancel():
    job = lab_api.dispatch('lab_job_start', {
        'name': 'lab_verdict',
        'payload': {
            'backtest': {'trades': 50, 'sharpe': 1.2, 'drawdown': -0.1},
            'overfit': {'dsr': {'dsr': 0.97}, 'pbo': {'pbo': 0.05}},
            'scan': {'plateau': {'verdict': 'plateau', 'ratio': 0.7}},
            'walkforward': {'summary': {
                'sharpe': 0.8, 'n_windows': 6,
                'positive_window_ratio': 0.6}},
        }})
    assert job['id']
    for _ in range(120):
        status = lab_api.dispatch('lab_job_status', {'id': job['id']})
        if status['status'] in ('done', 'failed'):
            break
        import time
        time.sleep(0.05)
    assert status['status'] == 'done'
    assert status['result']['verdict'] == 'pass'


def test_lab_contract_info_reads_csv_metadata():
    result = lab_api.dispatch('lab_contract_info', {
        'data': {'path': 'minibt/data/test/pp2609_60.csv'}})
    assert result['price_tick'] == 1.0
    assert result['volume_multiple'] == 5.0
    assert result['margin_rate'] > 0


def test_lab_strategy_backtest_generate_only(tmp_path):
    payload = lab_api.dispatch('lab_strategy_backtest', {
        'root': str(tmp_path / 'pipeline'),
        'generate_only': True,
        'spec': {
            'name': 'GenApiTest',
            'instruments': {'a': 'test'},
            'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                       'params': {'length': 14}, 'line': 'rsi'},
            'horizon': 5, 'n_groups': 5,
        }})
    path = Path(payload['path'])
    assert path.is_file()
    source = path.read_text(encoding='utf-8')
    assert 'class GenApiTest(Strategy)' in source
    assert 'self.klines' in source
    assert "setattr(self, f'kline" in source
    assert 'self.targets = IndFrame' in source
    assert 'self.targets.new' in source
    assert '_target_index' not in source
    assert "'length': 14" in source
    compile(source, str(path), 'exec')


def test_run_strategy_slice_silences_backtest_output(tmp_path, capsys):
    from minibt.desk.research import run_strategy_slice

    payload = lab_api.dispatch('lab_strategy_backtest', {
        'root': str(tmp_path / 'pipeline'),
        'generate_only': True,
        'spec': {
            'name': 'SilentRun',
            'instruments': {'a': 'test'},
            'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                       'params': {'length': 14}, 'line': 'rsi'},
            'horizon': 5, 'n_groups': 5,
        }})
    frame = lab_api.load_frame('test')
    result = run_strategy_slice(Path(payload['path']).as_posix(),
                                {'a': frame})
    assert result['strategies']
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert '交易日志系统' not in text
    assert '策略回测报告' not in text
    assert '账户信息' not in text


def test_generated_strategy_contract_and_config(tmp_path):
    payload = lab_api.dispatch('lab_strategy_backtest', {
        'root': str(tmp_path / 'pipeline'),
        'generate_only': True,
        'spec': {
            'name': 'CfgContract',
            'instruments': {'a': 'test'},
            'factor': {'kind': 'indicator', 'key': 'pta_sma',
                       'params': {'length': 14}, 'line': 'sma'},
            'contract_settings': {'a': {
                'margin_rate': 0.12, 'price_tick': 0.5,
                'volume_multiple': 10, 'fixed_commission': 2}},
            'config': {'value': 2_000_000, 'print_account': False,
                       'margin_rate': 0.05},
        }})
    source = Path(payload['path']).read_text(encoding='utf-8')
    assert "'margin_rate': 0.12" in source
    assert "'price_tick': 0.5" in source
    assert "'volume_multiple': 10" in source
    assert "'value': 2000000" in source
    assert "'margin_rate': 0.05" not in source
    compile(source, payload['path'], 'exec')


def test_strategy_op_config_only_uses_selected_params(tmp_path):
    payload = lab_api.dispatch('lab_strategy_backtest', {
        'root': str(tmp_path / 'pipeline'),
        'generate_only': True,
        'spec': {
            'name': 'OpCfgOnlyLength',
            'instruments': {'a': 'test'},
            'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                       'params': {'length': 14, 'source': 'close'},
                       'line': 'rsi'},
            'horizon': 5, 'n_groups': 5,
            'optimize': {'target': 'sharpe',
                         'params': {'length': [7, 21, 7]}},
        }})
    source = Path(payload['path']).read_text(encoding='utf-8')
    assert "'length': [7, 21, 7]" in source
    op_line = source.split('op_config = ', 1)[1].splitlines()[0]
    assert "'source':" not in op_line
    assert "'n_groups': [" not in op_line


def test_strategy_op_config_optimizer_fields():
    from minibt.lab.strategy_gen import StrategySpec
    spec = StrategySpec({
        'name': 'OpCfgFields',
        'instruments': {'a': 'test'},
        'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                   'params': {'length': 14}, 'line': 'rsi'},
        'optimize': {
            'target': ['sharpe', 'max_drawdown'],
            'method': 'optuna',
            'weights': [1.0, -1.0],
            'config': {'n_trials': 5, 'sampler': 'TPESampler'},
            'n_jobs': 2,
            'params': {'length': [7, 21, 7]},
        },
    })
    cfg = spec.op_config()
    assert cfg['target'] == ['sharpe', 'max_drawdown']
    assert cfg['method'] == 'optuna'
    assert cfg['weights'] == [1.0, -1.0]
    assert cfg['config']['n_trials'] == 5
    assert cfg['n_jobs'] == 2
    assert cfg['params'] == {'length': [7, 21, 7]}


def test_strategy_default_dir_name_and_sequence(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_STRATEGY_DIR', str(tmp_path / 'strategy-lab'))
    spec = {
        'name': 'SeqSpec',
        'instruments': {'a': 'test'},
        'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                   'params': {'length': 14}, 'line': 'rsi'},
        'horizon': 5, 'n_groups': 5,
    }
    first = lab_api.dispatch('lab_strategy_backtest', {
        'generate_only': True, 'spec': spec})
    root = Path(first['root'])
    assert root.name == 'SeqSpec-001'
    assert root.parent == tmp_path / 'strategy-lab'
    assert (root / '.strategy.json').is_file()

    # 同一份 spec → 复用目录，不重复建序号 ✓
    again = lab_api.dispatch('lab_strategy_backtest', {
        'generate_only': True, 'spec': spec})
    assert Path(again['root']) == root

    # 换因子 → 同一策略名的新序号目录 ✓
    changed = dict(spec)
    changed['factor'] = {'kind': 'indicator', 'key': 'pta_sma',
                         'params': {'length': 20}, 'line': 'sma'}
    second = lab_api.dispatch('lab_strategy_backtest', {
        'generate_only': True, 'spec': changed})
    assert Path(second['root']).name == 'SeqSpec-002'


def test_strategy_param_specs_ranges_and_disabled(tmp_path):
    from minibt.desk.lab_api import param_specs_to_ranges
    ranges = param_specs_to_ranges({
        'length': {'enabled': True, 'kind': 'int',
                   'start': 7, 'end': 14, 'step': 7},
        'mult': {'enabled': True, 'kind': 'float',
                 'start': 1.5, 'end': 2.5, 'step': 0.5},
        'mode': {'enabled': True, 'kind': 'values',
                 'values': "'a','b'"},
        'flag': {'enabled': True, 'kind': 'bool',
                 'values': 'True,False'},
    })
    assert ranges['length'] == (7, 14, 7)
    assert ranges['mult'] == (1.5, 2.5, 0.5)
    assert ranges['mode'] == ['a', 'b']
    assert ranges['flag'] == ['True', 'False']

    payload = lab_api.dispatch('lab_strategy_optimize', {
        'root': str(tmp_path / 'opt-spec'),
        'method': 'grid',
        'param_specs': {'length': {'enabled': True, 'kind': 'int',
                                   'start': 7, 'end': 14, 'step': 7}},
        'spec': {
            'name': 'SpecOpt',
            'instruments': {'a': 'test'},
            'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                       'params': {'length': 14}, 'line': 'rsi'},
            'horizon': 5, 'n_groups': 5,
        },
    })
    assert payload['n_trials'] == 2
    assert payload['params']['length'] in (7, 14)


def test_lab_strategy_optimize_signal(tmp_path):
    payload = lab_api.dispatch('lab_strategy_optimize', {
        'root': str(tmp_path / 'pipeline'),
        'method': 'grid',
        'params': {'length': [7, 14]},
        'spec': {
            'name': 'GenOptTest',
            'instruments': {'a': 'test'},
            'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                       'params': {'length': 14}, 'line': 'rsi'},
            'horizon': 5, 'n_groups': 5,
        }})
    assert payload['n_trials'] == 2
    assert payload['params']['length'] in (7, 14)
    assert float(payload['best_score']) == float(payload['best_score'])
    assert Path(payload['best_file']).is_file()
    assert Path(payload['path']).is_file()


def test_lab_portfolio_runs_chart_and_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_PORTFOLIO_DIR', str(tmp_path / 'pf'))
    paths = _write_panel_csvs(tmp_path, n=200, count=6)
    root = str(tmp_path / 'strategy-lab')
    payload = lab_api.dispatch('lab_portfolio', {
        'data': {'paths': paths},
        'factor': 'CSRank(Ref($close, 5) / $close - 1)',
        'topk': 3, 'n_drop': 1, 'limit_threshold': 0.1,
        'ledger_root': root})
    assert payload['metrics']['n_days'] > 0
    assert set(payload['metrics']) >= {
        'annual_return', 'sharpe', 'max_drawdown', 'information_ratio',
        'turnover_mean', 'cost_total'}
    assert payload['metrics']['turnover_mean'] > 0
    chart = Path(payload['charts'][0]['file'])
    assert chart.is_file() and chart.stat().st_size > 1000
    assert payload['charts'][0]['url'].startswith('/lab_chart?key=')
    assert payload['ledger_run_id'].startswith('BT-')
    runs = Path(root) / 'runs.jsonl'
    assert runs.is_file()
    assert len(runs.read_text(encoding='utf-8').strip().splitlines()) == 1

    # 同参数再跑：run_id 固定 → 台账不重复 ✓
    again = lab_api.dispatch('lab_portfolio', {
        'data': {'paths': paths},
        'factor': 'CSRank(Ref($close, 5) / $close - 1)',
        'topk': 3, 'n_drop': 1, 'limit_threshold': 0.1,
        'ledger_root': root})
    assert again['key'] == payload['key']
    assert len(runs.read_text(encoding='utf-8').strip().splitlines()) == 1

    html = lab_api.chart_html(payload['key'], 'portfolio')
    assert 'lightweight' in html.lower()


def test_lab_portfolio_requires_data():
    with pytest.raises(ValueError, match='data'):
        lab_api.dispatch('lab_portfolio', {})


# ---------------------------------------------------------------------------
# 8.4) 优化器候选（lab_optimize_options）
# ---------------------------------------------------------------------------
def test_lab_optimize_options_lists_targets_and_controls():
    result = lab_api.dispatch('lab_optimize_options', {})
    assert 'sharpe' in result['targets']
    assert 'max_drawdown' in result['targets']
    assert result['defaults']['method'] == 'optuna'
    assert result['defaults']['n_trials'] == 100
    assert result['defaults']['sampler'] == 'NSGAIISampler'
    assert result['defaults']['pruner'] == 'HyperbandPruner'
    assert 'NSGAIISampler' in result['samplers']
    assert 'HyperbandPruner' in result['pruners']


# ---------------------------------------------------------------------------
# 8.5) 下游综合判定（lab_verdict）
# ---------------------------------------------------------------------------
def test_lab_verdict_pass_watch_and_pending():
    passed = lab_api.dispatch('lab_verdict', {
        'backtest': {'trades': 50, 'sharpe': 1.2, 'drawdown': -0.1},
        'overfit': {'dsr': {'dsr': 0.97}, 'pbo': {'pbo': 0.05}},
        'scan': {'plateau': {'verdict': 'plateau', 'ratio': 0.7}},
        'walkforward': {'summary': {'sharpe': 0.8, 'n_windows': 6,
                                    'positive_window_ratio': 0.6}},
    })
    assert passed['verdict'] == 'pass'
    assert passed['n_passed'] == passed['n_checks']
    assert '模拟盘' in passed['next']

    watch = lab_api.dispatch('lab_verdict', {
        'backtest': {'trades': 50, 'sharpe': 1.2, 'drawdown': -0.1},
        'overfit': {'dsr': {'dsr': 0.5}, 'pbo': {'pbo': 0.05}},
        'scan': {'plateau': {'verdict': 'plateau', 'ratio': 0.7}},
        'walkforward': {'summary': {'sharpe': 0.8, 'n_windows': 6,
                                    'positive_window_ratio': 0.6}},
    })
    assert watch['verdict'] == 'watch'

    pending = lab_api.dispatch('lab_verdict', {
        'backtest': {'trades': 50, 'sharpe': 1.2, 'drawdown': -0.1},
    })
    assert pending['verdict'] == 'pending'
    assert pending['n_missing'] > 0


# ---------------------------------------------------------------------------
# 9) 工作流（lab_workflow）
# ---------------------------------------------------------------------------
def test_lab_workflow_runs_and_copies_charts(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    monkeypatch.setenv('MINIBT_LAB_PORTFOLIO_DIR', str(tmp_path / 'pf'))
    paths = _write_panel_csvs(tmp_path, n=150, count=4)
    config = {
        'name': 'ui_wf',
        'data': {'paths': paths},
        'label': 'Ref($close, -2) / Ref($close, -1) - 1',
        'signal': 'CSRank(Ref($close, 5) / $close - 1)',
        'portfolio': {'topk': 2, 'n_drop': 1},
        'charts': ['ic'],
    }
    payload = lab_api.dispatch('lab_workflow', {
        'config': config, 'root': str(tmp_path / 'lab'), 'theme': 'dark'})
    assert payload['key']
    keys = [item['key'] for item in payload['charts']]
    assert keys == ['ic', 'portfolio']
    for item in payload['charts']:
        assert Path(item['file']).is_file()
        assert item['url'].startswith('/lab_chart?key=')
    assert payload['ledger_run_id'].startswith('BT-')
    assert Path(payload['output']).is_dir()
    assert Path(payload['output']).joinpath('signal.csv').is_file()
    assert 'lightweight' in lab_api.chart_html(payload['key'], 'ic').lower()
    assert (tmp_path / 'lab' / 'runs.jsonl').is_file()


def test_lab_workflow_requires_config():
    with pytest.raises(ValueError, match='config'):
        lab_api.dispatch('lab_workflow', {})


# ---------------------------------------------------------------------------
# M2：desk 命令表 / handle / snapshot / --check
# ---------------------------------------------------------------------------
def test_desk_registers_lab_commands():
    desk = Desk(offline=True)
    commands = desk.commands()
    for name in lab_api.names():
        assert name in commands, name
    assert desk.lab_endpoints() == lab_api.describe()


def test_desk_handle_routes_lab_gate():
    desk = Desk(offline=True)
    metrics = {'trades': 52, 'sharpe': 1.1, 'max_drawdown': -0.12,
               'profit_factor': 1.4}
    result = desk.handle(protocol.encode_command({
        'cmd': 'lab_gate',
        'payload': {'stage': 'backtest', 'metrics': metrics}}))
    assert result['ok'] is True
    assert result['data']['summary']['passed'] is True

    bad = desk.handle(protocol.encode_command({
        'cmd': 'lab_gate', 'payload': {'stage': 'nope', 'metrics': {}}}))
    assert bad['ok'] is False
    assert 'stage' in bad['error']


def test_desk_handle_routes_lab_overview():
    desk = Desk(offline=True)
    result = desk.handle(protocol.encode_command({'cmd': 'lab', 'payload': {}}))
    assert result['ok'] is True
    assert len(result['data']['endpoints']) == len(lab_api.ENDPOINTS)


def test_open_ui_supports_lab_page():
    """PI / 外部程序能用 `desk_open_ui(target='lab')` 打开实验室页 ✓"""
    from minibt.desk import tools as desk_tools

    desk = Desk(offline=True)
    desk.pushed = []
    desk.push = desk.pushed.append
    out = json.loads(desk_tools.call('desk_open_ui', {'target': 'lab'}, desk))
    assert out['ok'] is True and out['opened'] == 'lab'
    assert any(patch.get('target') == 'lab' for patch in desk.pushed)


def test_desk_snapshot_exposes_lab_endpoints():
    desk = Desk(offline=True)
    snapshot = desk.api_snapshot()
    lab = snapshot['suite']['lab']
    assert [item['cmd'] for item in lab['endpoints']] == lab_api.names()


def test_check_reports_lab_endpoints(capsys):
    from minibt.cli import check

    desk = Desk(offline=True)
    assert check(desk, as_json=True) == 2          # 没有行情源 → 2 ✓
    payload = json.loads(capsys.readouterr().out)
    assert payload['lab']['count'] == len(lab_api.ENDPOINTS)
    assert payload['lab']['endpoints'][0]['cmd'] == 'lab_factor'
