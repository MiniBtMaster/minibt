# coding: utf-8
"""第五批画线：历史 diff / 单条恢复 / 历史压缩 ✓"""
from __future__ import annotations

from minibt.desk import drawings


def _line(name='TrendLine', price=100):
    return {
        'type': name,
        'points': [{'time': 60, 'logical': 0, 'price': price}],
        'options': {'lineColor': '#2962FF'},
    }


def _store(tmp_path, monkeypatch):
    monkeypatch.setattr(drawings, 'drawings_file',
                        lambda: str(tmp_path / 'drawings.json'))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    monkeypatch.setattr(drawings, '_HISTORY', {})
    return drawings


def test_diff_versions_restore_single_and_prune(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    saved = store.save('A|60', [_line(price=100), _line('Box', 120)])
    first_id = saved[0]['id']
    second_id = saved[1]['id']
    assert store.version_of('A|60') == 1

    store.save('A|60', [
        {**saved[0], 'points': [{'time': 60, 'logical': 0, 'price': 150}]},
        {**_line('HorizontalLine', 90), 'id': 'dw-new'},
    ])
    assert store.version_of('A|60') == 2

    diff = store.diff_versions('A|60', 1, 2)
    assert diff['from'] == 1 and diff['to'] == 2
    assert len(diff['added']) == 1 and diff['added'][0]['id'] == 'dw-new'
    assert len(diff['removed']) == 1 and diff['removed'][0]['id'] == second_id
    assert len(diff['changed']) == 1
    assert diff['changed'][0]['id'] == first_id
    assert 'points' in diff['changed'][0]['fields']

    restored = store.restore_drawing('A|60', first_id, 1)
    assert restored and restored['ok'] is True
    assert restored['version'] == 3
    current = {item['id']: item for item in store.get('A|60')}
    assert current[first_id]['points'][0]['price'] == 100
    assert current['dw-new']['type'] == 'HorizontalLine'

    removed = store.prune_history('A|60', 1)
    assert removed >= 1
    history = store.history_of('A|60', 50, include_snapshot=True)
    assert history and history[0]['snapshot'] == []
    assert history[-1]['snapshot']
