"""LSP 诊断长任务：超时降级 / 过期结果丢弃测试 ✓ 2026-12-24"""
from __future__ import annotations

import subprocess

from minibt.desk import lsp


def test_ruff_timeout_degrades_to_info_diagnostic(tmp_path, monkeypatch):
    monkeypatch.setattr(lsp, '_ruff_exe', lambda: 'ruff')

    def slow_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd='ruff', timeout=1)

    monkeypatch.setattr(subprocess, 'run', slow_run)
    engine = lsp._LanguageEngine(str(tmp_path))
    diags = engine.diagnostics('x = 1\n', str(tmp_path / 'a.py'))
    assert engine.ruff_timed_out is True
    info = [d for d in diags if d.get('source') == 'minibt-lsp']
    assert info and info[0]['severity'] == 3
    assert 'ruff 诊断超时' in info[0]['message']


def test_large_file_skips_ruff_with_info_diagnostic(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_LSP_DIAG_MAX_CHARS', '1000')
    engine = lsp._LanguageEngine(str(tmp_path))
    text = 'x = 1\n' * 300
    diags = engine.diagnostics(text, str(tmp_path / 'a.py'))
    assert engine.ruff_skip_reason == 'large'
    assert any('文件过大' in d['message'] for d in diags)


def test_diagnostics_timeout_env_is_clamped(monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_LSP_DIAG_TIMEOUT', '999')
    assert lsp._env_seconds('MINIBT_DESK_LSP_DIAG_TIMEOUT', 6.0) == 60.0
    monkeypatch.setenv('MINIBT_DESK_LSP_DIAG_TIMEOUT', 'bad')
    assert lsp._env_seconds('MINIBT_DESK_LSP_DIAG_TIMEOUT', 6.0) == 6.0


def test_stale_diagnostics_result_is_discarded(tmp_path, monkeypatch):
    service = lsp.LspService(root=str(tmp_path))
    uri = lsp._path_to_uri(str(tmp_path / 'a.py'))
    path = str(tmp_path / 'a.py')
    service._documents[uri] = {'text': 'x = 1\n', 'path': path}

    class FakeConn:
        def __init__(self):
            self.messages = []

        def send_json(self, payload):
            self.messages.append(payload)

    conn = FakeConn()

    def slow_diag(text, diag_path):
        # 模拟诊断期间用户又改了文档（结果已过期）
        service._documents[uri] = {'text': 'x = 2\n', 'path': diag_path}
        return [{'range': {'start': {'line': 0, 'character': 0},
                           'end': {'line': 0, 'character': 1}},
                 'severity': 2, 'message': 'stale'}]

    monkeypatch.setattr(service.engine, 'diagnostics', slow_diag)
    service._publish_diagnostics(conn, uri, delay=0)
    assert conn.messages == []


def test_fresh_diagnostics_result_is_published(tmp_path, monkeypatch):
    service = lsp.LspService(root=str(tmp_path))
    uri = lsp._path_to_uri(str(tmp_path / 'a.py'))
    path = str(tmp_path / 'a.py')
    service._documents[uri] = {'text': 'x = 1\n', 'path': path}

    class FakeConn:
        def __init__(self):
            self.messages = []

        def send_json(self, payload):
            self.messages.append(payload)

    conn = FakeConn()
    problems = [{'range': {'start': {'line': 0, 'character': 0},
                           'end': {'line': 0, 'character': 1}},
                 'severity': 2, 'message': 'ok'}]
    monkeypatch.setattr(service.engine, 'diagnostics',
                        lambda text, diag_path: problems)
    service._publish_diagnostics(conn, uri, delay=0)
    assert conn.messages
    assert conn.messages[-1]['params']['diagnostics'] == problems
