"""C5 Apply run：还原参数 / 源码 / 上游绑定 + diff/冲突不覆盖 ✓"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from minibt.desk import lab_api
from minibt.lab.ledger import Ledger
from minibt.lab.snapshots import (SnapshotStore, apply_plan, apply_run)


def _workspace(tmp_path):
    data = tmp_path / 'bars.csv'
    pd.DataFrame({
        'datetime': pd.date_range('2026-01-01', periods=5, freq='D'),
        'close': [1.0, 2.0, 3.0, 4.0, 5.0],
    }).to_csv(data, index=False)
    source = tmp_path / 'Demo.py'
    source.write_text('class Demo:\n    value = 1\n', encoding='utf-8')
    spec = {
        'name': 'Demo',
        'instruments': {'a': str(data)},
        'factor': {'kind': 'expression',
                   'expression': 'CSRank($close)'},
        'horizon': 1, 'n_groups': 3,
    }
    return data, source, spec


def test_apply_plan_restores_params_bindings_and_source(tmp_path):
    data, source, spec = _workspace(tmp_path)
    store = SnapshotStore(tmp_path / 'lab')
    snapshot = store.publish({
        'name': 'Demo', 'kind': 'strategy', 'spec': spec,
        'params': {'length': 20, 'direction': 1},
        'metrics': {'sharpe': 1.2},
        'data': [str(data)], 'artifacts': [str(source)],
    })
    workspace = tmp_path / 'work'
    plan = apply_plan(snapshot, workspace, include_content=True)
    assert plan['mode'] == 'strategy'
    assert plan['params'] == {'length': 20, 'direction': 1}
    assert plan['spec']['name'] == 'Demo'
    assert plan['bindings']['a'] == str(data)
    assert plan['conflicts'] == []
    assert not plan['needs_overwrite']
    assert len(plan['files']) == 1
    item = plan['files'][0]
    assert item['name'] == 'Demo.py'
    assert item['status'] == 'new'
    assert item['action'] == 'copy'
    assert item['is_binary'] is False
    assert 'class Demo' in item['content']
    assert not workspace.exists()


def test_apply_run_conflicts_diff_extra_binary_and_backup(tmp_path):
    data, source, spec = _workspace(tmp_path)
    store = SnapshotStore(tmp_path / 'lab')
    snapshot = store.publish({
        'name': 'Demo', 'kind': 'strategy', 'spec': spec,
        'params': {'length': 20},
        'data': [str(data)], 'artifacts': [str(source)],
    })
    workspace = tmp_path / 'work'
    first = apply_run(snapshot, workspace)
    assert first['write']['written'] == ['Demo.py']
    target = workspace / 'Demo.py'
    assert target.read_text(encoding='utf-8') == source.read_text(
        encoding='utf-8')
    # 已存在且相同 → same，不重复覆盖
    same = apply_plan(snapshot, workspace)
    assert same['files'][0]['status'] == 'same'
    second = apply_run(snapshot, workspace)
    assert second['write']['skipped_same'] == ['Demo.py']
    # 用户改过文件 → 冲突 + unified diff；额外二进制文件不动
    target.write_text('class Demo:\n    value = 2\n', encoding='utf-8')
    extra = workspace / 'notes.bin'
    extra.write_bytes(b'\x00\x01binary')
    conflict = apply_plan(snapshot, workspace)
    assert conflict['files'][0]['status'] == 'conflict'
    assert conflict['needs_overwrite'] is True
    assert 'value = 2' in conflict['files'][0]['diff']
    assert 'value = 1' in conflict['files'][0]['diff']
    assert [item['name'] for item in conflict['extra_files']] == ['notes.bin']
    assert conflict['extra_files'][0]['is_binary'] is True
    safe = apply_run(snapshot, workspace)
    assert safe['write']['conflicts_untouched'] == ['Demo.py']
    assert safe['write']['written'] == []
    assert target.read_text(encoding='utf-8').endswith('value = 2\n')
    assert extra.read_bytes() == b'\x00\x01binary'
    # 显式 overwrite 会先备份，再覆盖；仍不碰额外文件
    forced = apply_run(snapshot, workspace, overwrite=True)
    assert forced['write']['written'] == ['Demo.py']
    assert forced['write']['backups']
    assert Path(forced['write']['backups'][0]['path']).is_file()
    assert target.read_text(encoding='utf-8').endswith('value = 1\n')
    assert extra.read_bytes() == b'\x00\x01binary'


def test_apply_plan_regenerates_source_from_spec(tmp_path):
    data, _source, spec = _workspace(tmp_path)
    store = SnapshotStore(tmp_path / 'lab')
    snapshot = store.publish({
        'name': 'Regen', 'kind': 'strategy', 'spec': spec,
        'params': {'length': 20},
        'data': [str(data)],
    })
    plan = apply_plan(snapshot, tmp_path / 'work', include_content=True)
    item = plan['files'][0]
    assert item['status'] == 'new'
    assert item['action'] == 'regenerate'
    assert item['name'] == 'Demo.py'
    assert 'class Demo' in item['content']


def test_apply_plan_signal_params_and_ledger_run(tmp_path):
    root = tmp_path / 'lab'
    data, source, spec = _workspace(tmp_path)
    sibling = source.with_suffix('.json')
    sibling.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
    record = Ledger(root).record(
        'backtest', strategy='Demo', params={'length': 20},
        metrics={'sharpe': 1.0}, data=[{'name': 'a', 'source': str(data)}],
        artifacts=[str(source)], tags=['generated', 'strategy-lab'])
    workspace = tmp_path / 'work'
    plan = apply_plan(record.to_dict(), workspace, include_content=True)
    assert plan['mode'] == 'strategy'
    assert plan['params']['length'] == 20
    assert plan['bindings']['a'] == str(data)
    assert plan['files'][0]['name'] == 'Demo.py'

    store = SnapshotStore(root)
    signal = store.publish({
        'name': 'sig', 'kind': 'signal',
        'params': {'expression': 'CSRank($close)', 'horizon': 5,
                   'direction': 'auto'},
        'metrics': {'rank_ic_mean': 0.05},
    })
    signal_plan = apply_plan(signal, tmp_path / 'signal-work')
    assert signal_plan['mode'] == 'signal'
    assert signal_plan['params']['expression'] == 'CSRank($close)'
    assert signal_plan['files'] == []


def test_lab_api_apply_run_preview_write_and_errors(tmp_path):
    root = tmp_path / 'lab'
    data, source, spec = _workspace(tmp_path)
    store = SnapshotStore(root)
    snapshot = store.publish({
        'name': 'Demo', 'kind': 'strategy', 'spec': spec,
        'params': {'length': 20},
        'data': [str(data)], 'artifacts': [str(source)],
    })
    workspace = tmp_path / 'work'
    preview = lab_api.dispatch('lab_apply_run', {
        'root': str(root), 'version_id': snapshot['version_id'],
        'workspace': str(workspace),
    })
    assert preview['ok'] is True
    assert preview['source_type'] == 'snapshot'
    assert preview['mode'] == 'strategy'
    assert preview['files'][0]['status'] == 'new'
    assert preview['verification']['ok'] is True
    assert not workspace.exists()
    written = lab_api.dispatch('lab_apply_run', {
        'root': str(root), 'version_id': snapshot['version_id'],
        'workspace': str(workspace), 'write': True,
    })
    assert written['write']['written'] == ['Demo.py']
    assert (workspace / 'Demo.py').is_file()
    # 修改后预览冲突，不写则保持原样
    (workspace / 'Demo.py').write_text('changed\n', encoding='utf-8')
    conflict = lab_api.dispatch('lab_apply_run', {
        'root': str(root), 'version_id': snapshot['version_id'],
        'workspace': str(workspace),
    })
    assert conflict['needs_overwrite'] is True
    assert conflict['files'][0]['diff']
    forced = lab_api.dispatch('lab_apply_run', {
        'root': str(root), 'version_id': snapshot['version_id'],
        'workspace': str(workspace), 'write': True, 'overwrite': True,
    })
    assert forced['write']['backups']
    assert (workspace / 'Demo.py').read_text(encoding='utf-8').endswith(
        'value = 1\n')
    # 台账 run 也可以 Apply run
    ledger = Ledger(root)
    sibling = source.with_suffix('.json')
    sibling.write_text(json.dumps(spec), encoding='utf-8')
    record = ledger.record(
        'backtest', strategy='Demo', params={'length': 20},
        data=[str(data)], artifacts=[str(source)], tags=['generated'])
    by_run = lab_api.dispatch('lab_apply_run', {
        'root': str(root), 'run_id': record.run_id,
        'workspace': str(tmp_path / 'run-work'),
    })
    assert by_run['source_type'] == 'run'
    assert by_run['mode'] == 'strategy'
    with pytest.raises(ValueError, match='run_id 或 version_id'):
        lab_api.dispatch('lab_apply_run', {'root': str(root)})
    with pytest.raises(ValueError, match='找不到快照'):
        lab_api.dispatch('lab_apply_run', {
            'root': str(root), 'version_id': 'missing'})
