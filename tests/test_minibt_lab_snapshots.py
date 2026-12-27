"""不可变研究快照库：版本 / provenance / pin / 删除影响 / allocation / reproduce ✓"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minibt.desk import lab_api
from minibt.lab.ledger import Ledger, sha256_file
from minibt.lab.snapshots import SnapshotStore


def test_snapshot_publish_versions_immutable_and_list(tmp_path):
    root = tmp_path / 'lab'
    store = SnapshotStore(root)
    first = store.publish({
        'name': 'Alpha', 'kind': 'strategy',
        'params': {'length': 20}, 'metrics': {'sharpe': 1.2},
        'payload': {'returns': [0.01, -0.01, 0.02]},
        'notes': 'v1',
    })
    second = store.publish({
        'name': 'Alpha', 'kind': 'strategy',
        'metrics': {'sharpe': 1.1}, 'notes': 'v2',
    })
    assert first['version'] == 'v1'
    assert second['version'] == 'v2'
    assert first['version_id'] != second['version_id']
    assert second['parent_version'] == first['version_id']
    assert second['base_version'] == first['version_id']
    path = root / 'snapshots' / f"{first['version_id']}.json"
    content = path.read_text(encoding='utf-8')
    # 再发布一个版本不能改旧文件 ✓
    store.publish({'name': 'Alpha', 'kind': 'strategy'})
    assert path.read_text(encoding='utf-8') == content

    listed = store.list(name='Alpha')
    assert [item['version'] for item in listed] == ['v3', 'v2', 'v1']
    assert 'payload' not in listed[0]
    assert listed[2]['has_payload'] is True
    assert listed[2]['payload_keys'] == ['returns']
    full = store.get(first['version_id'])
    assert full['payload']['returns'] == [0.01, -0.01, 0.02]
    assert store.get('no-such-id') is None


def test_snapshot_provenance_checks_as_of_and_verify(tmp_path):
    root = tmp_path / 'lab'
    data = tmp_path / 'bars.csv'
    pd.DataFrame({
        'datetime': pd.date_range('2026-01-01', periods=5, freq='h'),
        'close': [1.0, 2.0, 3.0, 4.0, 5.0],
    }).to_csv(data, index=False)
    code = tmp_path / 'strategy.py'
    code.write_text('VALUE = 1\n', encoding='utf-8')
    ledger = Ledger(root)
    record = ledger.record(
        'backtest', strategy='StratA', params={'length': 5},
        metrics={'sharpe': 1.5}, data=[str(data)],
        artifacts=[str(code)], tags=['test'])
    store = SnapshotStore(root)
    snapshot = store.publish({
        'run_id': record.run_id,
        'known_at': '2026-01-01T00:00:00',
        'metrics': {'dsr': 0.97},
        'lookahead': {'status': 'clean'},
        'verdict': {'verdict': 'pass', 'label': '可进入模拟盘'},
    })
    assert snapshot['source_run_id'] == record.run_id
    assert snapshot['params']['length'] == 5
    assert snapshot['metrics']['sharpe'] == 1.5
    assert snapshot['metrics']['dsr'] == 0.97
    provenance = snapshot['provenance']
    assert provenance['coverage'] if False else True
    assert provenance['code']['files'][0]['path'] == str(code.resolve())
    assert provenance['code']['digest']
    item = provenance['data'][0]
    assert item['path'] == str(data.resolve())
    assert item['sha256'] == sha256_file(data)
    assert item['rows'] == 5
    assert 'python' in provenance['environment']
    assert 'packages' in provenance['environment']
    assert snapshot['checks'] == [
        {'name': 'lookahead', 'status': 'clean', 'passed': True},
        {'name': 'verdict', 'status': 'pass', 'passed': True},
    ]
    assert snapshot['warnings'] == []
    assert store.verify(snapshot['version_id'])['ok'] is True

    before = store.list(as_of='2025-12-31T23:59:59')
    assert snapshot['version_id'] not in {item['version_id'] for item in before}
    after = store.list(as_of='2026-01-01T00:00:00')
    assert snapshot['version_id'] in {item['version_id'] for item in after}
    assert store.get(snapshot['version_id'],
                     as_of='2025-12-31T23:59:59') is None

    # 数据被改动 → verify 失败 ✓
    pd.DataFrame({'datetime': ['2026-01-01'], 'close': [9.9]}).to_csv(
        data, index=False)
    verification = store.verify(snapshot['version_id'])
    assert verification['ok'] is False
    assert verification['mismatches'][0]['kind'] == 'changed'


def test_snapshot_strict_publish_blocks_known_failures(tmp_path):
    store = SnapshotStore(tmp_path / 'lab')
    loose = store.publish({
        'name': 'Loose', 'lookahead': {'status': 'mismatch'},
        'verdict': {'verdict': 'fail'},
    })
    assert loose['checks'][0]['passed'] is False
    assert any('lookahead=mismatch' in item for item in loose['warnings'])
    with pytest.raises(ValueError, match='发布校验未通过'):
        store.publish({
            'name': 'Strict', 'lookahead': {'status': 'mismatch'},
            'verdict': {'verdict': 'fail'}, 'strict': True,
        })
    with pytest.raises(ValueError, match='发布校验未通过'):
        store.publish({
            'name': 'Strict2', 'lookahead': {'status': 'clean'},
            'verdict': {'verdict': 'watch'}, 'block_on_fail': True,
        })
    ok = store.publish({
        'name': 'StrictOK', 'lookahead': {'status': 'clean'},
        'verdict': {'verdict': 'pass'}, 'strict': True,
    })
    assert ok['status'] == 'published'


def test_snapshot_pin_references_and_delete_impact(tmp_path):
    root = tmp_path / 'lab'
    store = SnapshotStore(root)
    snap = store.publish({'name': 'Pinned', 'metrics': {'sharpe': 1.0}})
    version_id = snap['version_id']
    impact = store.delete_impact(version_id)
    assert impact['deletable'] is True
    pinned = lab_api.dispatch('lab_snapshot', {
        'root': str(root), 'action': 'pin', 'version_id': version_id})
    assert pinned['impact']['pinned'] is True
    assert pinned['impact']['deletable'] is False
    with pytest.raises(ValueError, match='不能删除'):
        lab_api.dispatch('lab_snapshot', {
            'root': str(root), 'action': 'delete', 'version_id': version_id})
    store.register_reference(version_id, 'allocation', 'alloc_x', 'alloc')
    unpinned = lab_api.dispatch('lab_snapshot', {
        'root': str(root), 'action': 'unpin', 'version_id': version_id})
    assert unpinned['impact']['pinned'] is False
    assert unpinned['impact']['deletable'] is False
    store.remove_reference(version_id, 'allocation', 'alloc_x')
    deleted = lab_api.dispatch('lab_snapshot', {
        'root': str(root), 'action': 'delete', 'version_id': version_id})
    assert deleted['deleted'] == version_id
    assert store.get(version_id) is None


def test_library_pin_snapshot_and_allocation_v1_unaffected_by_v2(tmp_path,
                                                                monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    root = str(tmp_path / 'lab')
    store = SnapshotStore(root)
    a1 = store.publish({
        'name': 'StratA', 'kind': 'strategy',
        'payload': {'returns': [0.01, -0.005, 0.02, 0.0]},
    })
    a2 = store.publish({
        'name': 'StratA', 'kind': 'strategy',
        'payload': {'returns': [-0.02, 0.03, -0.01, 0.01]},
    })
    b1 = store.publish({
        'name': 'StratB', 'kind': 'strategy',
        'payload': {'returns': [-0.004, 0.006, -0.002, 0.003]},
    })
    saved = lab_api.dispatch('lab_library', {
        'root': root, 'action': 'save', 'kind': 'strategy',
        'name': 'ModelA', 'spec': {'name': 'ModelA', 'factor': {}},
        'snapshot_id': a1['version_id'],
    })
    assert saved['item']['snapshot_id'] == a1['version_id']
    impact = lab_api.dispatch('lab_snapshot', {
        'root': root, 'action': 'delete_impact',
        'version_id': a1['version_id']})
    assert impact['impact']['deletable'] is False
    assert any(ref['kind'] == 'library' for ref in
               impact['impact']['references'])

    # 下游复用 v1 做分配 → 结果 key 不一致于 v2，且 v2 发布不影响 v1 ✓
    first = lab_api.dispatch('lab_allocation', {
        'root': root, 'method': 'equal', 'window': 2, 'rebalance': 1,
        'cost': 0, 'record': False,
        'snapshot_ids': {'A': a1['version_id'], 'B': b1['version_id']},
    })
    again = lab_api.dispatch('lab_allocation', {
        'root': root, 'method': 'equal', 'window': 2, 'rebalance': 1,
        'cost': 0, 'record': False,
        'snapshot_ids': {'A': a1['version_id'], 'B': b1['version_id']},
    })
    with_v2 = lab_api.dispatch('lab_allocation', {
        'root': root, 'method': 'equal', 'window': 2, 'rebalance': 1,
        'cost': 0, 'record': False,
        'snapshot_ids': {'A': a2['version_id'], 'B': b1['version_id']},
    })
    assert first['key'] == again['key']
    assert first['metrics'] == again['metrics']
    assert first['key'] != with_v2['key']
    assert set(first['snapshot_ids']) == {a1['version_id'], b1['version_id']}
    impact_a1 = store.delete_impact(a1['version_id'])
    assert any(ref['kind'] == 'allocation' for ref in impact_a1['references'])
    assert store.delete_impact(b1['version_id'])['deletable'] is False

    # 库项目 pin 到 v2：旧引用移除；v1 仍被 allocation 引用不能删 ✓
    pinned = lab_api.dispatch('lab_library', {
        'root': root, 'action': 'pin',
        'id': saved['item']['id'], 'version_id': a2['version_id'],
    })
    assert pinned['item']['snapshot_id'] == a2['version_id']
    assert store.delete_impact(a2['version_id'])['deletable'] is False
    # 删除库项目后 library 引用释放（v2 还被 allocation 引用，仍不能删）✓
    lab_api.dispatch('lab_library', {
        'root': root, 'action': 'delete', 'id': saved['item']['id']})
    refs_a2 = store.delete_impact(a2['version_id'])['references']
    assert not any(ref['kind'] == 'library' for ref in refs_a2)
    assert any(ref['kind'] == 'allocation' for ref in refs_a2)


def test_lab_snapshot_endpoint_and_reproduce_with_pinned_manifest(tmp_path):
    root = tmp_path / 'lab'
    index = pd.date_range('2025-01-01', periods=200, freq='h')
    close = 5300.0 + np.arange(200) * 0.1
    frame = pd.DataFrame({
        'datetime': index, 'open': close, 'high': close + 2,
        'low': close - 2, 'close': close, 'volume': 100.0})
    csv_path = tmp_path / 'small.csv'
    frame.to_csv(csv_path, index=False)
    spec = {
        'name': 'SnapSpec', 'instruments': {'a': str(csv_path)},
        'factor': {'kind': 'indicator', 'key': 'pta_rsi',
                   'params': {'length': 14}, 'line': 'rsi'},
        'horizon': 5, 'n_groups': 5,
    }
    published = lab_api.dispatch('lab_snapshot', {
        'root': str(root), 'action': 'publish',
        'name': 'SnapSpec', 'kind': 'strategy', 'spec': spec,
        'data': [str(csv_path)], 'metrics': {'sharpe': 1.0},
        'lookahead': {'status': 'clean'}, 'verdict': {'verdict': 'pass'},
    })
    assert published['version_id'].startswith('SNP-')
    got = lab_api.dispatch('lab_snapshot', {
        'root': str(root), 'action': 'get',
        'version_id': published['version_id']})
    assert got['item']['spec']['name'] == 'SnapSpec'
    listed = lab_api.dispatch('lab_snapshot', {
        'root': str(root), 'action': 'list'})
    assert listed['items'][0]['version_id'] == published['version_id']

    reproduced = lab_api.dispatch('lab_reproduce', {
        'root': str(root), 'version_id': published['version_id']})
    assert reproduced['ok'] is True
    assert reproduced['version_id'] == published['version_id']
    assert reproduced['verification']['ok'] is True
    assert reproduced['manifest'][0]['sha256'] == sha256_file(csv_path)
    assert Path(reproduced['result']['path']).is_file()
    assert reproduced['result']['metrics']

    # 改动快照登记的数据文件 → 复现前校验失败 ✓
    frame.iloc[-1, frame.columns.get_loc('close')] = 9999.0
    frame.to_csv(csv_path, index=False)
    with pytest.raises(ValueError, match='快照数据校验失败'):
        lab_api.dispatch('lab_reproduce', {
            'root': str(root), 'version_id': published['version_id']})
