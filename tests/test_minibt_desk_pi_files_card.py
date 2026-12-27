# -*- coding: utf-8 -*-
"""「N 个文件已更改」卡片：每次回答都要生成 ✓

用户 2026-12-18：答完了却没有那个控件 ✗

两个修的地方：
1. 前端 `_attachFileSummary` 以前只挑「最后一条有 content **或** tools 的
   assistant 消息」；现在**优先最后一条有正文的**，行不在 DOM 上还会退回
   「最后一个还在的行」；`patchRound`（增量重绘）也会补画卡片 ✓
2. 后端以前只有 `write_file` 记 `file_changes` → 用 `run_command` 跑脚本改的
   文件（`editor-panel.ts` 这种）**一个都不记** ✗ → 现在回合开始拍工作区快照、
   结束对比，把命令改过的文件补进来 ✓
"""
from __future__ import annotations

import io
import pathlib
import threading

import pytest

from minibt.desk.agent import AgentRun

ROOT = pathlib.Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- 后端
class _Desk:
    def __init__(self) -> None:
        self.patched: list = []

    def push(self, patch) -> None:
        self.patched.append(patch)


def _run(tmp_path) -> AgentRun:
    desk = _Desk()
    session = {'id': 's1', 'cwd': str(tmp_path), 'messages': [],
               'options': {}}
    return AgentRun(desk, session, {}, 'hi', event_type='pi_event')


def test_snapshot_and_command_changes(tmp_path):
    """命令（写脚本）改的文件要进 file_changes ✓"""
    (tmp_path / 'app.ts').write_text('line1\nline2\n', encoding='utf-8')
    (tmp_path / 'old.py').write_text('a\nb\n', encoding='utf-8')
    run = _run(tmp_path)
    run._ws_snapshot = run.workspace_snapshot()
    assert 'app.ts' in ' '.join(
        str(item) for item in run._ws_snapshot.values())

    # 模拟 run_command 跑脚本：改了 app.ts，新建了 new.py
    (tmp_path / 'app.ts').write_text(
        'line1\nline2\nline3\nline4\n', encoding='utf-8')
    (tmp_path / 'new.py').write_text('x\ny\nz\n', encoding='utf-8')

    added = run._collect_command_changes()
    assert added == 2
    names = {item['name']: item for item in run.file_changes}
    assert set(names) == {'app.ts', 'new.py'}
    assert names['app.ts']['added'] == 2        # 2 行 → 4 行 ✓
    assert names['app.ts']['removed'] == 0
    assert names['new.py']['added'] == 3        # 新文件 3 行 ✓


def test_command_changes_skip_write_file_duplicates(tmp_path):
    """`write_file` 已经记过的文件不要重复加 ✓"""
    run = _run(tmp_path)
    run._ws_snapshot = run.workspace_snapshot()
    target = tmp_path / 'a.py'
    target.write_text('one\n', encoding='utf-8')
    run._record_file_change(str(target), None, '', 'one\n', added=1,
                            removed=0)
    assert len(run.file_changes) == 1
    assert run._collect_command_changes() == 0
    assert len(run.file_changes) == 1


def test_command_changes_ignore_untouched_files(tmp_path):
    """没动过的文件 → 一条都不加 ✓"""
    (tmp_path / 'keep.py').write_text('x\n', encoding='utf-8')
    run = _run(tmp_path)
    run._ws_snapshot = run.workspace_snapshot()
    assert run._collect_command_changes() == 0
    assert run.file_changes == []


def test_command_changes_skips_heavy_dirs(tmp_path):
    """`node_modules` / `__pycache__` / 二进制 → 快照根本不看 ✓"""
    (tmp_path / 'node_modules').mkdir()
    (tmp_path / 'node_modules' / 'x.js').write_text('x\n', encoding='utf-8')
    (tmp_path / '__pycache__').mkdir()
    (tmp_path / '__pycache__' / 'x.py').write_text('x\n', encoding='utf-8')
    (tmp_path / 'big.bin').write_bytes(b'0' * (600 * 1024))
    run = _run(tmp_path)
    snap = run.workspace_snapshot()
    assert snap == {}


def test_collect_without_snapshot_is_safe():
    """没拍快照（异常 / 老路径）→ 安全返回 0 ✓"""
    run = AgentRun(_Desk(), {'id': 's1', 'cwd': str(ROOT), 'messages': [],
                             'options': {}}, {}, 'hi',
                   event_type='pi_event')
    assert run._collect_command_changes() == 0


def test_record_file_change_accepts_explicit_added():
    """`_record_file_change` 支持显式 added / removed ✓"""
    run = AgentRun(_Desk(), {'id': 's1', 'cwd': str(ROOT), 'messages': [],
                             'options': {}}, {}, 'hi',
                   event_type='pi_event')
    run._record_file_change(str(ROOT / 'a.py'), None, '', '', added=7,
                            removed=2)
    item = run.file_changes[-1]
    assert item['added'] == 7 and item['removed'] == 2
    assert item['name'] == 'a.py'


def test_snapshot_taken_at_turn_start():
    """`_run` 里回合开始就拍快照（对比基准）✓"""
    source = io.open(str(ROOT / 'minibt' / 'desk' / 'agent.py'),
                     encoding='utf-8').read()
    assert 'self._ws_snapshot = self.workspace_snapshot()' in source
    # 两条收尾出口都要补「命令改过的文件」✓
    assert source.count('self._collect_command_changes()') >= 2


# ---------------------------------------------------------------- 前端
def test_frontend_attach_prefers_answer_with_text():
    chat = io.open(str(ROOT / 'jslib' / 'src' / 'desk' / 'pi-chat.ts'),
                   encoding='utf-8').read()
    block = chat.split('private _attachFileSummary(', 1)[1].split(
        'private lastAttachedRow', 1)[0]
    assert 'let withText' in block and 'let withTools' in block
    assert 'if (hasText) {' in block
    assert 'const target = withText || withTools || anyAssistant;' in block
    # 行不在 DOM 上 → 兜底（不然卡片一次都不画 ✗）
    assert 'this.lastAttachedRow()' in block
    assert 'private lastAttachedRow(): HTMLElement | null {' in chat


def test_frontend_patch_round_redraws_card():
    """增量重绘（patchRound）也要补画「N 个文件已更改」✓"""
    chat = io.open(str(ROOT / 'jslib' / 'src' / 'desk' / 'pi-chat.ts'),
                   encoding='utf-8').read()
    assert 'this._ensureFilesCard(el, message);' in chat
    block = chat.split('private _ensureFilesCard(', 1)[1].split(
        'private ', 1)[0]
    assert "el.querySelector('.desk-pi-files-changed')" in block
    assert 'this.fileChangesCard(files)' in block
    assert 'blocks.insertBefore(card, footer)' in block
