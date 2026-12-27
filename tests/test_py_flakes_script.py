# -*- coding: utf-8 -*-
"""`scripts/check_py_flakes.py` 行为测试（不依赖 ruff 安装 / git 仓库）✓"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_module():
    path = ROOT / 'scripts' / 'check_py_flakes.py'
    spec = importlib.util.spec_from_file_location('check_py_flakes', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_base_skips_incremental(monkeypatch, capsys):
    module = _load_module()
    monkeypatch.setattr(module, '_git_changed', lambda root, base: None)
    code = module.main(['--base', ''])
    assert code == 0
    out = capsys.readouterr().out
    assert '跳过增量检查' in out


def test_existing_filters_out_missing_files():
    module = _load_module()
    files = module._existing(module._repo_root(), [
        'scripts/check_py_flakes.py', 'scripts/no_such_file_xyz.py',
    ])
    assert files == ['scripts/check_py_flakes.py']


def test_no_changed_files_is_ok(monkeypatch, capsys):
    module = _load_module()
    monkeypatch.setattr(module, '_git_changed',
                        lambda root, base: ['scripts/gone.py'])
    code = module.main(['--base', 'abc'])
    assert code == 0
    assert '没有改动的 .py 文件' in capsys.readouterr().out


def test_missing_ruff_returns_error(monkeypatch, capsys):
    module = _load_module()
    monkeypatch.setattr(module, '_ruff', lambda: None)
    code = module.main(['--files', 'scripts/check_py_flakes.py'])
    assert code == 2
    assert '找不到 ruff' in capsys.readouterr().err


def test_explicit_files_runs_ruff(monkeypatch):
    module = _load_module()
    calls = []
    monkeypatch.setattr(module, '_ruff', lambda: 'ruff')
    monkeypatch.setattr(module, '_run_ruff',
                        lambda root, select, files, stats: calls.append(
                            (select, list(files), stats)) or 0)
    code = module.main([
        '--files', 'scripts/check_py_flakes.py', '--select', 'F821',
    ])
    assert code == 0
    assert calls == [('F821', ['scripts/check_py_flakes.py'], False)]


def test_all_mode_is_report_only(monkeypatch):
    module = _load_module()
    monkeypatch.setattr(module, '_walk_py', lambda root: ['a.py'])
    monkeypatch.setattr(module, '_run_ruff',
                        lambda root, select, files, stats: 1)
    # --all 只报告不阻断：即使 ruff 返回 1 也退出 0 ✓
    assert module.main(['--all']) == 0


def test_summarize_ruff_json_groups_by_top_dir_and_rule():
    module = _load_module()
    root = module._repo_root()
    rows = [
        {'code': 'F841', 'filename': str(root / 'minibt' / 'a.py')},
        {'code': 'F841', 'filename': str(root / 'minibt' / 'sub' / 'b.py')},
        {'code': 'F821', 'filename': str(root / 'tests' / 't.py')},
        {'code': 'F811', 'filename': 'scripts/x.py'},
        {'code': None, 'filename': str(root / 'minibt' / 'bad.py')},
        {'bad': True},
    ]
    counts = module._summarize_ruff_json(root, rows)
    assert counts[('minibt', 'F841')] == 2
    assert counts[('tests', 'F821')] == 1
    assert counts[('scripts', 'F811')] == 1
    assert counts[('minibt', 'SYNTAX')] == 1
    assert sum(counts.values()) == 5


def test_baseline_roundtrip_and_compare(tmp_path):
    module = _load_module()
    baseline_path = tmp_path / 'baseline.txt'
    counts = {('minibt', 'F841'): 3, ('tests', 'F811'): 1}
    baseline_path.write_text(
        module._render_baseline(counts, 'F811,F821,F841'), encoding='utf-8')
    loaded = module._load_baseline(baseline_path)
    assert loaded == counts
    # 不增长 → 通过
    grown, shrunk = module._compare_baseline(
        loaded, {('minibt', 'F841'): 3, ('tests', 'F811'): 0})
    assert grown == []
    assert any('tests F811' in row for row in shrunk)
    # 增长 → 列入 grown
    grown, shrunk = module._compare_baseline(
        loaded, {('minibt', 'F841'): 5, ('tests', 'F811'): 1,
                 ('tests', 'F821'): 2})
    assert any('minibt F841' in row and '+2' in row for row in grown)
    assert any('tests F821' in row and '+2' in row for row in grown)
    assert shrunk == []


def test_baseline_cli_pass_fail_and_write(monkeypatch, tmp_path, capsys):
    module = _load_module()
    root = module._repo_root()
    rows = [{'code': 'F841', 'filename': str(root / 'minibt' / 'a.py')}]
    monkeypatch.setattr(module, '_run_ruff_json',
                        lambda root_, select, dirs: rows)
    base = tmp_path / 'base.txt'
    assert module.main(['--write-baseline', 'placeholder.txt']) == 0
    written = root / 'placeholder.txt'
    try:
        assert written.is_file()
        assert 'minibt F841 1' in written.read_text(encoding='utf-8')
    finally:
        written.unlink(missing_ok=True)
    # 写入到 tmp 路径（相对 root → 用绝对路径不可行，这里直接写文件再用绝对）
    base.write_text('minibt F841 1\ntests F821 0\n', encoding='utf-8')
    assert module.main(['--baseline', str(base)]) == 0
    # 新增一条 → 失败（基线增长）
    rows.append({'code': 'F841', 'filename': str(root / 'minibt' / 'b.py')})
    assert module.main(['--baseline', str(base)]) == 1
    # 基线文件不存在 → 2
    assert module.main(['--baseline', str(tmp_path / 'none.txt')]) == 2


def test_empty_baseline_means_zero_tolerance(monkeypatch, tmp_path):
    module = _load_module()
    root = module._repo_root()
    base = tmp_path / 'empty.txt'
    base.write_text('# 只有注释头的空基线（该规则已清零）\n', encoding='utf-8')
    monkeypatch.setattr(module, '_run_ruff_json', lambda root_, select, dirs: [])
    assert module.main(['--baseline', str(base)]) == 0
    rows = [{'code': 'F841', 'filename': str(root / 'minibt' / 'a.py')}]
    monkeypatch.setattr(module, '_run_ruff_json', lambda root_, select, dirs: rows)
    assert module.main(['--baseline', str(base)]) == 1
