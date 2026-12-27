"""D5：工作区保存 revision / 复制隔离 / 关闭提示与回滚 ✓"""
from __future__ import annotations

import json

from minibt.desk import user_prefs


def test_workspace_revision_and_saved_at(tmp_path, monkeypatch):
    path = tmp_path / 'desk_workspace.json'
    monkeypatch.setattr(user_prefs, 'WORKSPACE_FILE', str(path))
    assert user_prefs.workspace() == {'tabs': []}
    assert user_prefs.save_workspace({
        'tabs': [{'kind': 'local', 'cells': ['a_60']}],
        'at': '2026-12-22 10:00:00',
    }) is True
    first = user_prefs.workspace()
    assert first['revision'] == 1
    assert first['saved_at']
    assert first['tabs'][0]['cells'] == ['a_60']
    assert user_prefs.save_workspace({
        'tabs': [{'kind': 'local', 'cells': ['b_60']}],
        'active': 'local:2', 'piOpen': True,
    }) is True
    second = user_prefs.workspace()
    assert second['revision'] == 2
    assert second['active'] == 'local:2' and second['piOpen'] is True
    saved = json.loads(path.read_text(encoding='utf-8'))
    assert saved['revision'] == 2 and saved['saved_at']


def test_copy_workspace_new_ids_strip_alerts_and_pause_bot(tmp_path, monkeypatch):
    path = tmp_path / 'desk_workspace.json'
    monkeypatch.setattr(user_prefs, 'WORKSPACE_FILE', str(path))
    record = {
        'tabs': [
            {
                'id': 'local:1', 'tabId': 'local:1', 'kind': 'local',
                'cells': ['a_60'], 'indicators': [[{'key': 'ma'}]],
                'alerts': [{'id': 1}], 'local_alerts': [{'symbol': 'a'}],
                'watch': ['a_60'], 'watch_groups': ['g1'],
            },
            {
                'id': 'chart:DCE.a2701', 'tabId': 'chart:DCE.a2701',
                'kind': 'chart', 'symbol': 'DCE.a2701',
                'botRunning': True, 'alerts': [{'id': 2}],
            },
            {'id': 'pi:app', 'kind': 'pi', 'tabKind': 'pi'},
        ],
        'at': '2026-12-22 10:00:00',
    }
    copied = user_prefs.copy_workspace(record)
    assert copied['botPaused'] is True
    assert len(copied['tabs']) == 2
    original_ids = {'local:1', 'chart:DCE.a2701'}
    for item in copied['tabs']:
        assert str(item['id']) not in original_ids
        assert item['id'] == item['tabId']
        assert item['copyOf'] in original_ids
        assert item['botPaused'] is True
        assert item['botRunning'] is False
        for key in ('alerts', 'local_alerts', 'watch', 'watch_groups'):
            assert key not in item
    assert copied['tabs'][0]['cells'] == ['a_60']
    assert copied['tabs'][0]['indicators'] == [[{'key': 'ma'}]]
    # 原记录不被修改
    assert record['tabs'][0]['id'] == 'local:1'
    assert record['tabs'][0]['alerts'] == [{'id': 1}]


def test_frontend_workspace_d5_wiring():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    app = (root / 'jslib/src/desk/app.ts').read_text(encoding='utf-8')
    page = (root / 'jslib/src/desk/workspace-pages.ts').read_text(
        encoding='utf-8')
    for token in ('workspaceDirty()', '_tabWorkspaceDirty(', 'copyWorkspace()',
                  'revertWorkspace()', 'botPaused', 'copyOf',
                  'skipPrompt', '有未保存的工作区修改',
                  '还没有保存到工作区', '_workspaceRevision',
                  '_setWorkspaceBaseline', 'layoutSave'):
        assert token in app, token
    for token in ('data-work-save', 'data-work-copy', 'data-work-revert',
                  'data-work-dirty', '保存工作区', '复制工作区',
                  '回滚上次保存', '有未保存修改'):
        assert token in page, token
    prefs = (root / 'minibt/desk/user_prefs.py').read_text(encoding='utf-8')
    assert 'def copy_workspace(' in prefs
    assert "'revision': revision" in prefs
