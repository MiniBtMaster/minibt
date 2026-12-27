"""跨文件重命名（LSP WorkspaceEdit + editor_edits）测试 ✓ 2026-12-24"""
from __future__ import annotations

import pytest

from minibt.desk import editor_edits, lsp


def test_apply_lsp_edits_utf16_columns_and_multiple_edits():
    text = 's = "中文" + foo\nbar = foo\n'
    edits = [
        {'range': {'start': {'line': 0, 'character': 11},
                   'end': {'line': 0, 'character': 14}}, 'newText': 'baz'},
        {'range': {'start': {'line': 1, 'character': 6},
                   'end': {'line': 1, 'character': 9}}, 'newText': 'baz'},
    ]
    fixed = editor_edits.apply_lsp_edits(text, edits)
    assert fixed == 's = "中文" + baz\nbar = baz\n'


def test_apply_lsp_edits_rejects_overlap():
    text = 'abcdef\n'
    edits = [
        {'range': {'start': {'line': 0, 'character': 1},
                   'end': {'line': 0, 'character': 4}}, 'newText': 'X'},
        {'range': {'start': {'line': 0, 'character': 3},
                   'end': {'line': 0, 'character': 5}}, 'newText': 'Y'},
    ]
    with pytest.raises(ValueError):
        editor_edits.apply_lsp_edits(text, edits)


def test_lsp_rename_returns_all_files(tmp_path):
    pytest.importorskip('jedi')
    (tmp_path / 'a.py').write_text('def helper():\n    return 1\n',
                                   encoding='utf-8')
    other = tmp_path / 'b.py'
    other.write_text('from a import helper\nhelper()\n', encoding='utf-8')
    engine = lsp._LanguageEngine(str(tmp_path))
    source = 'def helper():\n    return 1\n'
    result = engine.rename(source, str(tmp_path / 'a.py'), 0, 5, 'renamed')
    assert result
    changes = result['changes']
    uris = list(changes)
    assert len(uris) == 2
    other_uri = lsp._path_to_uri(str(other))
    assert other_uri in changes
    texts = [e['newText'] for e in changes[other_uri]]
    assert texts.count('renamed') == 2
    preview = result.get('preview') or {}
    assert other_uri in preview
    assert 'helper' in preview[other_uri].get('0', '')
    fingerprints = result.get('fingerprints') or {}
    assert fingerprints.get(other_uri, {}).get('sha256')


def _fake_desk(tmp_path, patches):
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk.push = lambda patch: patches.append(patch)
    desk.push_log = lambda *a, **k: None
    desk._push_explorer = lambda *a, **k: None
    desk._refresh_personal = lambda: None
    desk.explorer_root = lambda: str(tmp_path)
    return desk


def test_apply_edits_success_updates_files(tmp_path, monkeypatch):
    from minibt.desk.app import Desk
    a = tmp_path / 'a.py'
    b = tmp_path / 'b.py'
    a.write_text('x = foo\n', encoding='utf-8')
    b.write_text('y = foo\n', encoding='utf-8')
    patches = []
    desk = _fake_desk(tmp_path, patches)
    payload = {'files': [
        {'path': str(a), 'edits': [{
            'range': {'start': {'line': 0, 'character': 4},
                      'end': {'line': 0, 'character': 7}},
            'newText': 'bar'}]},
        {'path': str(b), 'edits': [{
            'range': {'start': {'line': 0, 'character': 4},
                      'end': {'line': 0, 'character': 7}},
            'newText': 'bar'}]},
    ]}
    Desk._on_editor_apply_edits(desk, payload)
    assert a.read_text(encoding='utf-8') == 'x = bar\n'
    assert b.read_text(encoding='utf-8') == 'y = bar\n'
    result_patch = patches[-1]
    assert result_patch['type'] == 'editor_edits_applied'
    assert all(item['ok'] for item in result_patch['results'])


def test_apply_edits_rolls_back_on_write_failure(tmp_path, monkeypatch):
    from minibt.desk import personal
    from minibt.desk.app import Desk
    a = tmp_path / 'a.py'
    b = tmp_path / 'b.py'
    a.write_text('x = foo\n', encoding='utf-8')
    b.write_text('y = foo\n', encoding='utf-8')
    original_write = personal.write_file
    calls = []

    def flaky_write(path, text, **kwargs):
        calls.append(path)
        if len(calls) == 2:
            return {'ok': False, 'error': '模拟磁盘写失败'}
        return original_write(path, text, **kwargs)

    monkeypatch.setattr(personal, 'write_file', flaky_write)
    patches = []
    desk = _fake_desk(tmp_path, patches)
    edit = [{'range': {'start': {'line': 0, 'character': 4},
                       'end': {'line': 0, 'character': 7}},
             'newText': 'bar'}]
    Desk._on_editor_apply_edits(desk, {'files': [
        {'path': str(a), 'edits': edit},
        {'path': str(b), 'edits': edit},
    ]})
    # 两个文件都保持原样（第一个已回滚）✓
    assert a.read_text(encoding='utf-8') == 'x = foo\n'
    assert b.read_text(encoding='utf-8') == 'y = foo\n'
    results = patches[-1]['results']
    assert results and all(not item['ok'] for item in results)
    assert all('回滚' in item['error'] for item in results)


def test_apply_edits_rejects_stale_fingerprint(tmp_path):
    a = tmp_path / 'a.py'
    b = tmp_path / 'b.py'
    a.write_text('x = foo\n', encoding='utf-8')
    b.write_text('y = foo\n', encoding='utf-8')
    stale = editor_edits.file_fingerprint(str(b))
    # 预览后磁盘被外部修改
    b.write_text('y = foo  # changed externally\n', encoding='utf-8')
    edit = [{'range': {'start': {'line': 0, 'character': 4},
                       'end': {'line': 0, 'character': 7}},
             'newText': 'bar'}]
    patches = []
    desk = _fake_desk(tmp_path, patches)
    from minibt.desk.app import Desk
    Desk._on_editor_apply_edits(desk, {'files': [
        {'path': str(a), 'edits': edit},
        {'path': str(b), 'edits': edit, 'fingerprint': stale},
    ]})
    # 整体取消：a 也不能被改写 ✓
    assert a.read_text(encoding='utf-8') == 'x = foo\n'
    assert 'changed externally' in b.read_text(encoding='utf-8')
    results = patches[-1]['results']
    assert all(not item['ok'] for item in results)
    assert any('外部修改' in item['error'] for item in results)
