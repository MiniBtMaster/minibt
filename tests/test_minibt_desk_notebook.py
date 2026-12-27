"""C4 轻量 Notebook：保存 cell / 隔离运行 / run 绑定 / 抽取个人指标策略 ✓"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import pytest

from minibt.desk import lab_api
from minibt.desk import notebook as nb
from minibt.desk import personal
from minibt.lab.ledger import Ledger


def _frame():
    n = 60
    close = [100.0 + index for index in range(n)]
    return pd.DataFrame({
        'datetime': pd.date_range('2026-01-01', periods=n, freq='D'),
        'open': close,
        'high': [value + 2 for value in close],
        'low': [value - 2 for value in close],
        'close': close,
        'volume': [1000.0] * n,
    })


def _personal_tmp(tmp_path, monkeypatch):
    root = tmp_path / 'personal'
    config = tmp_path / 'personal.json'
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(root))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(config))
    monkeypatch.setattr(personal, '_MODULE_CACHE', {})
    monkeypatch.setattr(personal, '_BROKEN_FILES', set())
    return root


def test_notebook_storage_save_list_bind_delete(tmp_path):
    root = tmp_path / 'lab'
    saved = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'save',
        'name': 'Research 1', 'description': 'demo',
        'cells': [{'source': 'result = 1 + 1'},
                  {'source': 'print("hi")'}],
    })
    notebook = saved['notebook']
    notebook_id = notebook['id']
    assert notebook['name'] == 'Research 1'
    assert len(notebook['cells']) == 2
    assert all(cell['id'] for cell in notebook['cells'])
    listed = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'list'})
    assert [item['id'] for item in listed['items']] == [notebook_id]
    assert listed['items'][0]['n_cells'] == 2
    loaded = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'get', 'id': notebook_id})
    assert loaded['notebook']['description'] == 'demo'
    # 绑定台账 run
    record = Ledger(root).record(
        'backtest', strategy='Demo', params={'length': 20},
        metrics={'sharpe': 1.2}, tags=['generated'])
    bound = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'bind', 'id': notebook_id,
        'run_id': record.run_id})
    assert bound['notebook']['bound_run_id'] == record.run_id
    assert bound['run']['params']['length'] == 20
    assert bound['run']['metrics']['sharpe'] == 1.2
    deleted = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'delete', 'id': notebook_id})
    assert deleted['deleted'] == notebook_id
    assert deleted['items'] == []
    with pytest.raises(ValueError, match='找不到 notebook'):
        lab_api.dispatch('lab_notebook', {
            'root': str(root), 'action': 'get', 'id': notebook_id})


def test_execute_cell_result_stdout_frame_and_context():
    result = nb.execute_cell(
        'result = int(2 + 3)\nprint("hello", result)')
    assert result['ok'] is True
    assert result['result'] == 5
    assert 'hello 5' in result['stdout']
    assert result['duration_ms'] >= 0

    frame_result = nb.execute_cell(
        'result = close.rolling(2).mean().tail(1).iloc[-1]',
        frame=_frame())
    assert frame_result['ok'] is True
    assert frame_result['result'] == pytest.approx((159.0 + 158.0) / 2)

    context = {'run_id': 'BT-1', 'params': {'length': 21},
               'metrics': {'sharpe': 1.5}}
    ctx = nb.execute_cell(
        'result = params["length"] * 2 + int(run["metrics"]["sharpe"] * 10)',
        context=context)
    assert ctx['ok'] is True
    assert ctx['result'] == 57


def test_execute_cell_sandbox_and_timeout():
    for code, fragment in (
        ('import os\nresult = 1', '禁止导入'),
        ('result = pd.read_csv("x.csv")', '禁止访问属性'),
        ('result = ().__class__', '禁止'),
        ('result = eval("1+1")', '禁止'),
        ('result = 1 / 0', 'ZeroDivisionError'),
        ('result = 1', ''),
    ):
        result = nb.execute_cell(code, timeout=3)
        if fragment:
            assert result['ok'] is False, code
            assert fragment in (result.get('error') or ''
                                or result.get('traceback') or ''), code
        else:
            assert result['ok'] is True
    timed = nb.execute_cell('while True:\n    pass', timeout=0.3)
    assert timed['ok'] is False
    assert '超时' in timed['error']
    assert nb.validate_cell_source('   ')['ok'] is False
    assert nb.validate_cell_source('result = (')['ok'] is False


def test_notebook_run_binds_run_and_persists_cell_output(tmp_path):
    root = tmp_path / 'lab'
    record = Ledger(root).record(
        'research', strategy='SignalRun', params={'horizon': 5},
        metrics={'rank_ic_mean': 0.05}, tags=['signal'])
    saved = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'save', 'name': 'Bound',
        'bound_run_id': record.run_id,
        'cells': [{'source': 'result = params["horizon"] * 3'}],
    })
    notebook = saved['notebook']
    cell_id = notebook['cells'][0]['id']
    ran = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'run', 'id': notebook['id'],
        'cell_id': cell_id, 'data': {'path': str(tmp_path / 'none.csv')},
    })
    assert ran['ok'] is True
    assert ran['output']['result'] == 15
    assert ran['notebook']['cells'][0]['output']['result'] == 15
    loaded = nb.load_notebook(root, notebook['id'])
    assert loaded['cells'][0]['output']['ok'] is True
    # 也可以直接按 code 运行（不落盘）
    direct = lab_api.dispatch('lab_notebook', {
        'root': str(root), 'action': 'run',
        'code': 'result = close.sum()', 'data': {
            'rows': _frame().to_dict(orient='records')},
    })
    assert direct['ok'] is True
    assert direct['output']['result'] == pytest.approx(sum(
        100.0 + index for index in range(60)))
    with pytest.raises(ValueError, match='未知 action'):
        lab_api.dispatch('lab_notebook', {
            'root': str(root), 'action': 'nope'})


def test_extract_cell_to_personal_indicator_and_strategy(
        tmp_path, monkeypatch):
    personal_root = _personal_tmp(tmp_path, monkeypatch)
    saved = lab_api.dispatch('lab_notebook', {
        'root': str(tmp_path / 'lab'), 'action': 'save',
        'name': 'Extract', 'cells': [
            {'source': 'result = close.rolling(5).mean()'},
            {'source': 'result = close.pct_change(3)'},
        ],
    })
    notebook = saved['notebook']
    indicator = lab_api.dispatch('lab_notebook', {
        'root': str(tmp_path / 'lab'), 'action': 'extract',
        'id': notebook['id'], 'cell_id': notebook['cells'][0]['id'],
        'kind': 'indicator', 'name': 'nb_ma',
    })
    assert indicator['ok'] is True
    assert indicator['kind'] == 'indicator'
    ind_path = Path(indicator['path'])
    assert ind_path.is_file()
    assert ind_path.parent == personal_root / 'indicators'
    text = ind_path.read_text(encoding='utf-8')
    assert 'def nb_ma(frame' in text
    assert 'rolling(5)' in text
    # 重名默认不覆盖
    with pytest.raises(ValueError, match='已存在'):
        lab_api.dispatch('lab_notebook', {
            'root': str(tmp_path / 'lab'), 'action': 'extract',
            'id': notebook['id'], 'cell_id': notebook['cells'][0]['id'],
            'kind': 'indicator', 'name': 'nb_ma',
        })
    strategy = lab_api.dispatch('lab_notebook', {
        'root': str(tmp_path / 'lab'), 'action': 'extract',
        'id': notebook['id'], 'cell_id': notebook['cells'][1]['id'],
        'kind': 'strategy', 'name': 'nb_strat',
    })
    assert strategy['ok'] is True
    assert strategy['kind'] == 'strategy'
    strat_path = Path(strategy['path'])
    assert strat_path.is_file()
    assert strat_path.parent == personal_root / 'strategies'
    strat_text = strat_path.read_text(encoding='utf-8')
    assert 'class nb_strat(Strategy)' in strat_text
    assert 'pct_change(3)' in strat_text
    # 直接抽取 class 代码也保留
    direct = lab_api.dispatch('lab_notebook', {
        'root': str(tmp_path / 'lab'), 'action': 'extract',
        'kind': 'indicator', 'name': 'nb_direct',
        'code': ('class nb_direct(BtIndicator):\n'
                 '    lines = ("v",)\n'
                 '    def next(self):\n'
                 '        return (self.close,)\n'),
    })
    assert direct['ok'] is True
    assert 'class nb_direct(BtIndicator)' in direct['text']
    assert 'from minibt import BtIndicator' in direct['text']
    with pytest.raises(ValueError, match='名称不合法'):
        lab_api.dispatch('lab_notebook', {
            'root': str(tmp_path / 'lab'), 'action': 'extract',
            'kind': 'indicator', 'name': '../escape',
            'code': 'result = 1'})
    with pytest.raises(ValueError, match='语法错误'):
        lab_api.dispatch('lab_notebook', {
            'root': str(tmp_path / 'lab'), 'action': 'extract',
            'kind': 'indicator', 'name': 'bad', 'code': 'result = ('})
