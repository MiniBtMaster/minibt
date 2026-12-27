# coding: utf-8
"""第 6 轮画线后端：命名快照 / 版本树 / 浏览器 / 跨设备同步 / 备份恢复 ✓"""
from __future__ import annotations

import json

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
    monkeypatch.setattr(drawings, '_SNAPSHOTS', {})
    monkeypatch.setattr(drawings, '_VERSIONS', {})
    monkeypatch.setattr(drawings, '_UPDATED', {})
    return drawings


def test_snapshots_version_tree_and_browser(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    saved = store.save('A|60', [_line(price=100)])
    assert saved[0]['id']
    store.save('A|60', [
        {**saved[0], 'points': [{'time': 60, 'logical': 0, 'price': 120}]},
        {**_line('Box', 110), 'id': 'dw-box'},
    ])
    snap = store.create_snapshot('A|60', '突破前')
    assert snap and snap['name'] == '突破前'
    assert snap['count'] == 2
    snaps = store.list_snapshots('A|60')
    assert len(snaps) == 1 and 'items' not in snaps[0]

    tree = store.version_tree('A|60')
    assert tree['currentVersion'] == 2
    versions = [node['version'] for node in tree['nodes']]
    assert versions == [1, 2]
    assert tree['nodes'][1]['parent'] == 1
    assert tree['nodes'][1]['labels'] == ['突破前']

    rows = store.browser_rows()
    assert len(rows) == 2
    assert {row['type'] for row in rows} == {'TrendLine', 'Box'}
    assert all(row['key'] == 'A|60' for row in rows)
    assert all(row['item']['id'] for row in rows)

    # 改完再恢复快照 → 新建版本，内容回到快照 ✓
    store.save('A|60', [_line('HorizontalLine', 90)])
    restored = store.restore_snapshot('A|60', snap['id'])
    assert restored['ok'] is True
    assert restored['version'] == 4
    assert len(store.get('A|60')) == 2
    assert store.delete_snapshot('A|60', snap['id']) is True
    assert store.list_snapshots('A|60') == []


def test_sync_export_import_merge_and_replace(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    saved = store.save('A|60', [_line(price=100)])
    store.create_snapshot('A|60', 'base')
    pkg = store.sync_export()
    assert pkg['format'] == 'minibt-drawings-sync'
    assert pkg['documents']['A|60']['version'] == 1
    assert pkg['snapshots']['A|60'][0]['name'] == 'base'

    # 本机修改到 v2，远端也是 v2 但对象 revision 更新 → 合并 LWW ✓
    store.save('A|60', [
        {**saved[0], 'revision': 1,
         'points': [{'time': 60, 'logical': 0, 'price': 130}]},
    ])
    remote = {
        'format': 'minibt-drawings-sync', 'version': 1,
        'documents': {
            'A|60': {
                'version': 2, 'updatedAt': 999,
                'items': [
                    {**saved[0], 'id': saved[0]['id'], 'revision': 3,
                     'points': [{'time': 60, 'logical': 0, 'price': 150}],
                     'options': {'lineColor': '#ff0000'}},
                    {**_line('Box', 140), 'id': 'dw-remote',
                     'revision': 1},
                ],
            },
            'B|60': {
                'version': 1, 'updatedAt': 999,
                'items': [{**_line('HorizontalLine', 90), 'id': 'dw-b'}],
            },
        },
        'snapshots': {
            'A|60': [{**pkg['snapshots']['A|60'][0],
                      'id': 'snap-remote', 'name': 'remote-snap'}],
        },
    }
    result = store.sync_import(remote, mode='merge')
    assert result['ok'] is True
    by_key = {row['key']: row for row in result['summary']}
    assert by_key['A|60']['action'] == 'merged'
    assert by_key['B|60']['action'] == 'added'
    items = {item['id']: item for item in store.get('A|60')}
    assert items[saved[0]['id']]['points'][0]['price'] == 150
    assert 'dw-remote' in items
    assert len(store.get('B|60')) == 1
    snap_ids = {row['id'] for row in store.list_snapshots('A|60')}
    assert 'snap-remote' in snap_ids

    # 较新远端版本直接覆盖 ✓
    newer = {
        'documents': {
            'B|60': {'version': 5, 'updatedAt': 1000,
                     'items': [{**_line('RayLine', 88), 'id': 'dw-b2'}]},
        },
    }
    result2 = store.sync_import(newer, mode='merge')
    assert result2['summary'][0]['action'] == 'replaced'
    assert store.get('B|60')[0]['type'] == 'RayLine'


def test_backup_and_corruption_recovery(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    first = store.save('A|60', [_line(price=100)])
    # 第二次写入时会把 v1 备份到 .bak
    store.save('A|60', [
        {**first[0], 'points': [{'time': 60, 'logical': 0, 'price': 200}]},
    ])
    target = tmp_path / 'drawings.json'
    backup = tmp_path / 'drawings.json.bak'
    assert backup.is_file()
    # 损坏主文件 → 重新加载应从备份恢复 ✓
    target.write_text('{broken json', encoding='utf-8')
    monkeypatch.setattr(store, '_LOADED', False)
    monkeypatch.setattr(store, '_STAMP', None)
    monkeypatch.setattr(store, '_CACHE', {})
    recovered = store.all_drawings()
    assert 'A|60' in recovered
    assert recovered['A|60'][0]['points'][0]['price'] == 100
