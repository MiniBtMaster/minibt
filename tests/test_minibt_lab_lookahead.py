"""未来函数检查（lookahead）：纯函数截断重跑 + lab_api 端点 ✓"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from minibt.desk import lab_api
from minibt.lab.lookahead import (MIN_BARS, run_lookahead_check,
                                 truncate_frames)


def _frame(n: int = 10, *, last: float | None = None) -> pd.DataFrame:
    index = pd.date_range('2025-01-01', periods=n, freq='h')
    close = np.arange(n, dtype=float)
    if last is not None:
        close[-1] = float(last)
    return pd.DataFrame({'close': close}, index=index)


def _runner_clean(frames):
    frame = frames['test']
    n = len(frame)
    return {'strategies': [{
        'name': 'S',
        'equity': [100.0 + index for index in range(n)],
        'diagnostics': {
            'positions': [[0.0] * n],
            'cum_profits': [[0.0] * n],
            'trades': [[]],
        },
    }]}


def test_lookahead_clean_passes_and_reports_cut():
    frames = {'test': _frame(10)}
    result = run_lookahead_check(_runner_clean, frames, cut_fraction=0.6)
    assert result['status'] == 'clean'
    assert result['scope'] == 'code_only'
    assert result['n_bars'] == 10
    assert result['cut_bar'] == 6
    assert result['max_equity_diff'] == 0.0
    assert result['mismatches'] == []


def test_lookahead_mismatch_reproduces_on_repeat():
    def leaky(frames):
        frame = frames['test']
        n = len(frame)
        last = float(frame['close'].iloc[-1])
        return {'strategies': [{
            'name': 'S',
            'equity': [last] * n,
            'diagnostics': {
                'positions': [[1.0 if last >= 9 else 0.0] * n],
                'cum_profits': [[last] * n],
                'trades': [[{
                    'side': 'long', 'entry_index': 1, 'exit_index': 2,
                    'entry_price': last, 'exit_price': last,
                    'profit': 1.0,
                }]],
            },
        }]}

    result = run_lookahead_check(leaky, {'test': _frame(10)},
                                 cut_fraction=0.6)
    assert result['status'] == 'mismatch'
    assert result['reproduced'] is True
    kinds = {item['kind'] for item in result['mismatches']}
    assert {'equity', 'positions', 'cum_profits', 'trades'} <= kinds


def test_lookahead_nondeterministic_rerun_is_inconclusive():
    state = {'calls': 0}

    def flaky(frames):
        state['calls'] += 1
        n = len(frames['test'])
        return {'strategies': [{
            'name': 'S',
            'equity': [float(state['calls'])] * n,
        }]}

    result = run_lookahead_check(flaky, {'test': _frame(10)},
                                 cut_fraction=0.6)
    assert result['status'] == 'inconclusive'
    assert result['reason'] in ('rerun_not_deterministic',
                                'mismatch_not_reproduced')


def test_lookahead_mismatch_that_vanishes_is_inconclusive():
    state = {'calls': 0}

    def once(frames):
        state['calls'] += 1
        n = len(frames['test'])
        value = float(n) if state['calls'] <= 2 else 0.0
        return {'strategies': [{'name': 'S', 'equity': [value] * n}]}

    result = run_lookahead_check(once, {'test': _frame(10)},
                                 cut_fraction=0.6)
    assert result['status'] == 'inconclusive'
    assert result['reason'] in ('rerun_not_deterministic',
                                'mismatch_not_reproduced')
    assert result['reproduced'] is False


def test_lookahead_too_short_and_no_output_are_inconclusive():
    short = run_lookahead_check(
        _runner_clean, {'test': _frame(MIN_BARS - 1)})
    assert short['status'] == 'inconclusive'
    assert short['reason'] == 'too_few_bars'

    empty = run_lookahead_check(
        lambda frames: {'strategies': []}, {'test': _frame(10)})
    assert empty['status'] == 'inconclusive'
    assert empty['reason'] == 'no_strategy_output'


def test_lookahead_repeat_false_still_reports_mismatch():
    def leaky(frames):
        frame = frames['test']
        return {'strategies': [{
            'name': 'S',
            'equity': [float(frame['close'].iloc[-1])] * len(frame),
        }]}

    result = run_lookahead_check(
        leaky, {'test': _frame(10)}, repeat=False)
    assert result['status'] == 'mismatch'
    assert result['reproduced'] is None


def test_truncate_frames_keeps_prefix_for_all_datetime_frames():
    frames = {
        'a': _frame(10),
        'b': _frame(10).copy(),
    }
    frames['b'].index = pd.date_range(
        '2025-01-01 00:30', periods=10, freq='h')
    truncated, cut, cut_value = truncate_frames(frames, 0.6)
    assert cut == 6
    assert cut_value == frames['a'].index[6]
    assert len(truncated['a']) == 7
    assert truncated['a'].index[-1] == cut_value
    # 另一帧按时间截断：保留 <= cut_value 的行 ✓
    assert all(index <= cut_value for index in truncated['b'].index)


def test_lab_lookahead_endpoint_clean_and_leaky(tmp_path):
    index = pd.date_range('2025-01-01', periods=200, freq='h')
    close = np.where(np.arange(200) <= 120,
                     5300.0 + np.arange(200) * 0.1, 4600.0)
    frame = pd.DataFrame({
        'datetime': index,
        'open': close, 'high': close + 2, 'low': close - 2,
        'close': close, 'volume': 100.0,
    })
    csv_path = tmp_path / 'small.csv'
    frame.to_csv(csv_path, index=False)

    clean_src = '''
from minibt import Config, LocalDatas, Strategy


class CleanStrat(Strategy):
    config = Config(islog=False)
    params = {}

    def __init__(self):
        self.data = self.get_kline(LocalDatas.test)

    def next(self):
        index = int(self.data.btindex)
        if index == 10:
            self.data.buy()
        elif index == 30:
            self.data.sell()
'''
    leaky_src = '''
from minibt import Config, LocalDatas, Strategy


class LeakStrat(Strategy):
    config = Config(islog=False)
    params = {}

    def __init__(self):
        self.data = self.get_kline(LocalDatas.test)
        self.future_down = float(self.data.close.iloc[-1]) < 5000

    def next(self):
        index = int(self.data.btindex)
        if index == 10 and self.future_down:
            self.data.buy()
        elif index == 30 and self.future_down:
            self.data.sell()
'''
    frames = {'test': {'path': str(csv_path)}}
    clean_path = tmp_path / 'clean.py'
    clean_path.write_text(clean_src, encoding='utf-8')
    clean = lab_api.dispatch('lab_lookahead', {
        'file': str(clean_path), 'frames': frames})
    assert clean['ok'] is True
    assert clean['status'] == 'clean'
    assert clean['scope'] == 'code_only'
    assert clean['n_bars'] == 200
    assert clean['cut_bar'] == 120
    assert clean['mismatches'] == []

    leaky_path = tmp_path / 'leaky.py'
    leaky_path.write_text(leaky_src, encoding='utf-8')
    leaky = lab_api.dispatch('lab_lookahead', {
        'file': str(leaky_path), 'frames': frames})
    assert leaky['ok'] is True
    assert leaky['status'] == 'mismatch'
    assert leaky['reproduced'] is True
    assert any(item['kind'] == 'equity' for item in leaky['mismatches'])
    assert any(item['kind'] == 'trades' for item in leaky['mismatches'])


def test_lab_lookahead_endpoint_accepts_generated_spec(tmp_path):
    index = pd.date_range('2025-01-01', periods=200, freq='h')
    close = 5300.0 + np.arange(200) * 0.1
    frame = pd.DataFrame({
        'datetime': index, 'open': close, 'high': close + 2,
        'low': close - 2, 'close': close, 'volume': 100.0})
    csv_path = tmp_path / 'small.csv'
    frame.to_csv(csv_path, index=False)
    result = lab_api.dispatch('lab_lookahead', {
        'root': str(tmp_path / 'pipeline'),
        'spec': {
            'name': 'LookSpecSmall',
            'instruments': {'a': str(csv_path)},
            'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                       'params': {'length': 14}, 'line': 'rsi'},
            'horizon': 5, 'n_groups': 5,
        },
    })
    assert result['ok'] is True
    assert result['status'] == 'clean'
    assert Path(result['file']).is_file()


def test_lab_verdict_includes_lookahead_when_present():
    base = {
        'backtest': {'trades': 50, 'sharpe': 1.2, 'drawdown': -0.1},
        'overfit': {'dsr': {'dsr': 0.97}, 'pbo': {'pbo': 0.05}},
        'scan': {'plateau': {'verdict': 'plateau', 'ratio': 0.7}},
        'walkforward': {'summary': {
            'sharpe': 0.8, 'n_windows': 6, 'positive_window_ratio': 0.6}},
    }
    clean = lab_api.dispatch('lab_verdict', {
        **base, 'lookahead': {'status': 'clean'}})
    check = next(item for item in clean['checks']
                 if item['key'] == 'lookahead')
    assert check['passed'] is True
    assert clean['verdict'] == 'pass'

    leaky = lab_api.dispatch('lab_verdict', {
        **base, 'lookahead': {'status': 'mismatch'}})
    check = next(item for item in leaky['checks']
                 if item['key'] == 'lookahead')
    assert check['passed'] is False
    assert leaky['verdict'] != 'pass'
