# -*- coding: utf-8 -*-
"""`@build/` 这种**带目录**的引用 → 在那个目录里找文件 ✓

用户 2026-12-17：在 `@build` 后加 `/` 应该在 `build` 文件夹里找文件来引用，
即支持「当前目录下的路径」查找。以前 `list_project_files()` 只做整条相对路径
的子串匹配，而且 `build` / `dist` 在 skip 名单里整棵跳过 → `@build/` 空结果。
"""
from __future__ import annotations

import os

import pytest

from minibt.desk.agent import _dir_of_query, list_project_files


def _write(base, rel: str, text: str = 'x') -> None:
    full = os.path.join(base, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8') as handle:
        handle.write(text)


@pytest.fixture()
def tree(tmp_path):
    """一个小工作区：build/ dist/ scripts/ src/ 各放几个文件 ✓"""
    root = str(tmp_path)
    _write(root, 'build/build.sh')
    _write(root, 'build/notes.txt')
    _write(root, 'build/out/lib.a')
    _write(root, 'dist/app.js')
    _write(root, 'scripts/build_js.cmd')
    _write(root, 'scripts/run.py')
    _write(root, 'src/main.py')
    _write(root, 'src/helper/util.py')
    return root


def test_dir_query_finds_files_inside_build(tree):
    """`build/` → build 目录里的文件（含 build/out 下的）✓"""
    rows = list_project_files(tree, 'build/', 60)
    paths = [row['path'] for row in rows]
    assert 'build/build.sh' in paths
    assert 'build/notes.txt' in paths
    assert 'build/out/lib.a' in paths
    # 不该混进其它目录里「名字带 build」的文件 ✗
    assert 'scripts/build_js.cmd' not in paths
    assert 'dist/app.js' not in paths


def test_dir_query_with_keyword(tree):
    """`build/no` → 只在 build 里匹配 `no` ✓"""
    rows = list_project_files(tree, 'build/no', 60)
    assert [row['path'] for row in rows] == ['build/notes.txt']


def test_dir_query_lists_subdirectories(tree):
    """`build/` 里还有子目录 → 列成目录行（`dir: '1'`）好继续往下钻 ✓"""
    rows = list_project_files(tree, 'build/', 60)
    dirs = [row for row in rows if row.get('dir') == '1']
    assert dirs, rows
    assert dirs[0]['path'] == 'build/out/'
    assert dirs[0]['name'] == 'out/'
    # 目录排在文件前面 ✓
    assert rows[0].get('dir') == '1'


def test_dir_query_drill_down(tree):
    """`build/out/` → 子目录里的文件 ✓"""
    rows = list_project_files(tree, 'build/out/', 60)
    assert [row['path'] for row in rows] == ['build/out/lib.a']


def test_nested_dir_query(tree):
    """`src/helper/` → 嵌套目录也认 ✓"""
    rows = list_project_files(tree, 'src/helper/', 60)
    assert [row['path'] for row in rows] == ['src/helper/util.py']


def test_plain_query_still_substring(tree):
    """不带 `/` → 保持原来的「整条路径子串」行为（重型目录照旧跳过）✓"""
    rows = list_project_files(tree, 'build', 60)
    paths = [row['path'] for row in rows]
    assert 'scripts/build_js.cmd' in paths
    # build 目录在 skip 名单里 → 不带 `/` 时照旧不进去（用户：加 `/` 才进）✓
    assert 'build/build.sh' not in paths


def test_unknown_dir_falls_back(tree):
    """目录不存在 → 退回子串搜索（不会一条都没有）✓"""
    rows = list_project_files(tree, 'nope/', 60)
    assert rows == []


def test_dir_query_cannot_escape_workspace(tree):
    """`../` 跑出工作区 → 不返回任何东西（安全）✓"""
    rows = list_project_files(tree, '../../etc/', 60)
    assert rows == []
    base, _rest = _dir_of_query(os.path.abspath(tree), '../..')
    assert base == ''


def test_dir_query_limit(tree):
    rows = list_project_files(tree, 'build/', 2)
    assert len(rows) == 2
