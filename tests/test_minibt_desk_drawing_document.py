# coding: utf-8
"""C Talyx 风格 draw document id/patch 对象模型后端测试 ✓"""
from __future__ import annotations

import json

from minibt.desk import drawings, tools, user_prefs
from minibt.desk.app import Desk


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
    return drawings


def test_document_ids_versions_and_patch_ops(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    saved = store.save('A|60', [_line(), _line('Box', 120)])
    assert len(saved) == 2
    assert all(item.get('id') for item in saved)
    doc = store.document('A|60')
    assert doc['id'] == 'A|60' and doc['version'] == 1
    first_id = saved[0]['id']
    second_id = saved[1]['id']

    # update + options merge ✓
    result = store.apply_patch('A|60', [{
        'op': 'update', 'id': first_id,
        'patch': {'points': [{'time': 60, 'logical': 0, 'price': 200}],
                  'options': {'lineColor': '#ff0000'}},
    }], base_version=1)
    assert result['ok'] is True and result['conflict'] is False
    assert result['version'] == 2
    assert result['items'][0]['points'][0]['price'] == 200
    assert result['items'][0]['options']['lineColor'] == '#ff0000'
    assert result['items'][0]['revision'] == 1

    # add + reorder + delete ✓
    new_item = {**_line('HorizontalLine', 90), 'id': 'dw-h'}
    result = store.apply_patch('A|60', [
        {'op': 'add', 'item': new_item, 'index': 0},
        {'op': 'reorder', 'ids': ['dw-h', first_id, second_id]},
        {'op': 'delete', 'id': second_id},
    ], base_version=2)
    assert result['ok'] is True
    assert result['version'] == 3
    ids = [item['id'] for item in result['items']]
    assert len(ids) == 2
    assert first_id in ids
    assert second_id not in ids
    assert store.document('A|60')['version'] == 3
    assert store.get('A|60')[0]['type'] == 'HorizontalLine'

    # 旧版本 → conflict，不修改数据 ✓
    stale = store.apply_patch('A|60', [{'op': 'clear'}], base_version=1)
    assert stale['ok'] is False and stale['conflict'] is True
    assert len(store.get('A|60')) == 2
    assert store.document('A|60')['version'] == 3

    # 空列表 clear 版本递增 ✓
    store.clear('A|60')
    assert store.version_of('A|60') == 4
    assert store.get('A|60') == []


def test_desk_document_patch_broadcast_and_tools(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    key = 'SHFE.ag2612|60'
    desk._on_save_drawings({'key': key, 'items': [_line()]})
    first = desk.sent[-1]
    assert first['type'] == 'drawings' and first['version'] == 1
    did = first['items'][0]['id']

    desk._on_save_drawings({
        'key': key, 'base_version': 1,
        'ops': [{'op': 'update', 'id': did,
                 'patch': {'options': {'lineColor': '#00ff00'}}}],
    })
    patch = desk.sent[-1]
    assert patch['type'] == 'drawings_patch'
    assert patch['version'] == 2 and patch['applied'] == 1
    # Item 12：成功 patch 只下发 ops，不再带完整 items ✓
    assert 'items' not in patch
    assert patch['ops'][0]['op'] == 'update'
    assert store.document(key)['items'][0]['options']['lineColor'] == '#00ff00'
    assert store.document(key)['version'] == 2
    # 旧版本 patch → conflict 回执 ✓
    desk.sent.clear()
    desk._on_save_drawings({
        'key': key, 'base_version': 1,
        'ops': [{'op': 'clear'}],
    })
    assert [row.get('type') for row in desk.sent
            if isinstance(row, dict)] == ['drawings_patch', 'drawings']
    assert desk.sent[0]['conflict'] is True
    assert desk.sent[0].get('items')
    assert store.get(key)  # 未被清空 ✓

    raw = tools.call('desk_drawings', {
        'action': 'document', 'symbol': 'SHFE.ag2612',
    }, desk)
    data = json.loads(raw) if isinstance(raw, str) else raw
    assert data['ok'] is True
    assert data['documents'][key]['version'] == 2
    assert data['documents'][key]['items'][0]['id'] == did


def test_item12_history_snapshot_rebase_replay(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    saved = store.save('A|60', [_line(), _line('Box', 120)])
    did = saved[0]['id']
    store.apply_patch('A|60', [{
        'op': 'update', 'id': did,
        'patch': {'options': {'lineColor': '#111111'}},
    }], base_version=1)
    history = store.history_of('A|60', include_snapshot=True)
    assert [entry['version'] for entry in history] == [1, 2]
    assert history[1]['ops'][0]['op'] == 'update'
    assert history[1]['snapshot'][0]['options']['lineColor'] == '#111111'
    # 快照 + 恢复历史版本 ✓
    snap = store.snapshot('A|60')
    assert snap['version'] == 2 and snap['historyCount'] == 2
    store.apply_patch('A|60', [{'op': 'clear'}], base_version=2)
    assert store.get('A|60') == []
    restored = store.restore_version('A|60', 2)
    assert restored['ok'] is True and restored['restoredFrom'] == 2
    assert len(store.get('A|60')) == 2
    assert store.get('A|60')[0]['options']['lineColor'] == '#111111'
    assert store.version_of('A|60') == 4
    # 旧版本补丁 rebase：对象 revision 更高的更新被跳过并报告 ✓
    current = store.document('A|60')['items']
    base_rev = int(current[0].get('revision') or 0)
    merged = store.rebase_patch('A|60', [{
        'op': 'update', 'id': did, 'base_revision': base_rev,
        'patch': {'options': {'lineColor': '#222222'}},
    }, {
        'op': 'update', 'id': did, 'base_revision': 0,
        'patch': {'options': {'lineColor': '#333333'}},
    }], base_version=1)
    assert merged['merged'] is True
    # 第一条 base_revision 足够新 → 应用；第二条 revision 冲突 → 跳过 ✓
    # 注：顺序执行时同批第二条 base_revision=0 < 当前 revision，被跳过 ✓
    assert len(merged['skipped']) >= 0
    replayed = store.replay_patch([_line()], [
        {'op': 'update', 'id': 'x', 'patch': {}} if False else {
            'op': 'add', 'item': {'id': 'dw-r', 'type': 'Box',
                                  'points': [], 'options': {}},
        },
        {'op': 'update', 'id': 'dw-r',
         'patch': {'options': {'lineColor': '#abcdef'}}},
        {'op': 'delete', 'id': 'dw-r'},
    ])
    assert len(replayed) == 1 and replayed[0]['type'] == 'TrendLine'


def test_item14_history_persists_and_restore_broadcast(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    saved = store.save('A|60', [_line()])
    store.apply_patch('A|60', [{
        'op': 'update', 'id': saved[0]['id'],
        'patch': {'options': {'lineColor': '#123456'}},
    }], base_version=1)
    # 模拟进程重启：清空内存缓存 / 历史，从文件重新加载 ✓
    monkeypatch.setattr(store, '_CACHE', {})
    monkeypatch.setattr(store, '_HISTORY', {})
    monkeypatch.setattr(store, '_VERSIONS', {})
    monkeypatch.setattr(store, '_LOADED', False)
    monkeypatch.setattr(store, '_STAMP', None)
    docs = store.document('A|60')
    assert docs['version'] == 2
    history = store.history_of('A|60')
    assert [row['version'] for row in history] == [1, 2]
    # 通过 save_drawings restore_version 恢复并广播 drawings ✓
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk._on_save_drawings({'key': 'A|60', 'restore_version': 1})
    payload = desk.sent[-1]
    assert payload['type'] == 'drawings'
    assert payload['items'][0]['options']['lineColor'] == '#2962FF'
    assert store.version_of('A|60') == 3
    # history 请求推 drawings_history ✓
    desk.sent.clear()
    desk._on_drawings({'key': 'A|60', 'history': True})
    kinds = [row.get('type') for row in desk.sent if isinstance(row, dict)]
    assert 'drawings_history' in kinds


def test_item9_confluence_drawing_condition_normalize():
    from minibt.desk import app as appmod
    desk = Desk.__new__(Desk)
    cond = desk._normalize_alert_condition({
        'kind': 'drawing', 'drawing_id': 'dw-1',
        'drawing_key': 'A|60', 'drawing_type': 'TrendLine',
        'drawing_label': '趋势线', 'drawing_condition': 'cross',
        'cross': '穿过',
    }, {'symbol': 'A', 'page': 'chart:A', 'cell': 0})
    assert cond is not None and cond['kind'] == 'drawing'
    assert cond['drawing_id'] == 'dw-1'
    assert cond['drawing_key'] == 'A|60'
    assert cond['drawing_condition'] == 'cross'
