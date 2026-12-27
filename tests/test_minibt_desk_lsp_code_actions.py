"""LSP 快速修复（codeAction）测试 ✓ 2026-12-24"""
from __future__ import annotations

from minibt.desk import lsp


def _engine(tmp_path):
    return lsp._LanguageEngine(str(tmp_path))


def _diag(line, start, end, message, code=''):
    return {
        'range': {'start': {'line': line, 'character': start},
                  'end': {'line': line, 'character': end}},
        'severity': 2, 'source': 'ruff', 'code': code, 'message': message,
    }


def test_trailing_whitespace_quick_fix(tmp_path, monkeypatch):
    monkeypatch.setattr(lsp, '_ruff_exe', lambda: None)
    engine = _engine(tmp_path)
    text = 'x = 1   \ny = 2\n'
    actions = engine.code_actions(
        text, str(tmp_path / 'a.py'), 'file:///a.py',
        [_diag(0, 5, 8, 'Trailing whitespace (W291)', 'W291')])
    assert actions
    fix = next(a for a in actions if '行尾空白' in a['title'])
    edits = fix['edit']['changes']['file:///a.py']
    assert edits[0]['range']['start'] == {'line': 0, 'character': 5}
    assert edits[0]['newText'] == ''


def test_missing_final_newline_quick_fix(tmp_path, monkeypatch):
    monkeypatch.setattr(lsp, '_ruff_exe', lambda: None)
    engine = _engine(tmp_path)
    text = 'x = 1'
    actions = engine.code_actions(
        text, 'a.py', 'file:///a.py',
        [_diag(0, 5, 5, 'No newline at end of file (W292)', 'W292')])
    assert any(a['title'].startswith('在文件末尾补换行') for a in actions)


def test_unused_import_single_line_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(lsp, '_ruff_exe', lambda: None)
    engine = _engine(tmp_path)
    text = 'import os\nx = 1\n'
    actions = engine.code_actions(
        text, 'a.py', 'file:///a.py',
        [_diag(0, 0, 9, '`os` imported but unused (F401)', 'F401')])
    delete = next(a for a in actions if '删除未使用的导入' in a['title'])
    edit = delete['edit']['changes']['file:///a.py'][0]
    assert edit['newText'] == 'x = 1\n'


def test_ruff_fix_action_used_when_available(tmp_path, monkeypatch):
    monkeypatch.setattr(lsp, '_ruff_exe', lambda: 'ruff')
    engine = _engine(tmp_path)
    engine._ruff_fix_text = lambda text, path, code: 'x = 1\n'  # type: ignore[method-assign]
    actions = engine.code_actions(
        'import os\nx = 1\n', 'a.py', 'file:///a.py',
        [_diag(0, 0, 9, 'unused (F401)', 'F401')])
    ruff_fix = [a for a in actions if 'ruff' in a['title']]
    assert ruff_fix
    assert ruff_fix[0]['edit']['changes']['file:///a.py'][0]['newText'] == 'x = 1\n'


def test_full_document_range_uses_utf16_columns():
    rng = lsp._LanguageEngine._full_document_range('a = "中文"\nb = 1\n')
    # 最后一行 b = 1 长度 5 → line 1, character 5 ✓
    assert rng['start'] == {'line': 0, 'character': 0}
    assert rng['end'] == {'line': 1, 'character': 5}


def test_fix_all_action_when_multiple_ruff_codes(tmp_path, monkeypatch):
    monkeypatch.setattr(lsp, '_ruff_exe', lambda: 'ruff')
    engine = _engine(tmp_path)
    calls = []

    def fake_fix(text, path, code):
        calls.append(code)
        return 'x = 1\n' if ',' in code else ''

    engine._ruff_fix_text = fake_fix  # type: ignore[method-assign]
    actions = engine.code_actions(
        'import os\nx = 1\nif x == None: pass\n', 'a.py',
        'file:///a.py', [
            _diag(0, 0, 9, 'unused (F401)', 'F401'),
            _diag(2, 5, 13, 'comparison (E711)', 'E711'),
        ])
    assert actions
    first = actions[0]
    assert '修复全部可修复问题' in first['title']
    assert any(code == 'E711,F401' for code in calls)
    assert first['edit']['changes']['file:///a.py'][0]['newText'] == 'x = 1\n'


def test_signature_active_parameter_counts_commas():
    text = 'foo(a, b, c)\n'
    assert lsp._active_parameter(text, 0, 4) == 0   # foo(
    assert lsp._active_parameter(text, 0, 7) == 1   # foo(a,
    assert lsp._active_parameter(text, 0, 10) == 2  # foo(a, b,
    assert lsp._active_parameter('bar([1, 2], x', 0, 12) == 1


def test_whole_file_ruff_fix_all_action(tmp_path, monkeypatch):
    monkeypatch.setattr(lsp, '_ruff_exe', lambda: 'ruff')
    engine = _engine(tmp_path)
    engine._ruff_fix_text = (  # type: ignore[method-assign]
        lambda text, path, code: 'x = 1\n' if 'E4' in code else '')
    actions = engine.code_actions(
        'import os\nx = 1\n', 'a.py', 'file:///a.py',
        [_diag(0, 0, 9, 'unused (F401)', 'F401')])
    fix_all = [a for a in actions if '当前文件全部可自动修复' in a['title']]
    assert fix_all
    assert fix_all[0]['kind'] == 'quickfix.source.fixAll'
    assert fix_all[0]['edit']['changes']['file:///a.py'][0]['newText'] == 'x = 1\n'
