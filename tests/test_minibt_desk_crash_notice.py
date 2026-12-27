# coding: utf-8
"""异常退出提醒 + 内存偏低预警（用户 2026-12-26）✓

用户反馈：PI 任务完成提示后回到页面，desk **闪退且毫无提醒**。
`fatal.log` 里是 `Windows fatal exception: access violation`（native，出现在
PI 发 HTTPS 的 `ssl.send` 里，已出现 3 次）——`faulthandler` 只写日志，
界面上什么都不显示。这里补上：

* `mark_clean_exit()`：正常退出写标记；
* `unclean_exit()`：有**比标记更新**的崩溃日志 → 上次是异常退出；
* 开机 `_report_last_crash()`：toast + 日志路径（提醒一次后收口）；
* `_low_memory_notice()`：可用内存 < 1200MB 时提醒（闪退高发，节流）。
"""
from __future__ import annotations

import io
import json
import os
import time

import pytest

from minibt.desk import diagnostics


@pytest.fixture()
def crash_dir(tmp_path, monkeypatch):
    folder = tmp_path / 'crash'
    folder.mkdir()
    monkeypatch.setattr(diagnostics, 'CRASH_DIR', str(folder))
    monkeypatch.setattr(diagnostics, 'CLEAN_MARKER',
                        str(folder / 'last-exit.json'))
    return folder


def _desk():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.patch_sender = desk.sent.append
    desk._booted = True
    return desk


def _toasts(desk):
    return [item for item in desk.sent
            if isinstance(item, dict) and item.get('type') == 'toast']


# ------------------------------------------------------------ ① 检测
def test_unclean_exit_detects_newer_crash_log(crash_dir):
    assert diagnostics.unclean_exit() == {}          # 什么都没有 → 干净
    fatal = crash_dir / 'fatal.log'
    fatal.write_text('Windows fatal exception: access violation',
                     encoding='utf-8')
    info = diagnostics.unclean_exit()
    assert info.get('kind') == 'fatal'
    assert info.get('log') == str(fatal)
    assert info.get('when')
    # 写「干净退出」标记（更晚）→ 不再算异常 ✓
    time.sleep(0.01)
    assert diagnostics.mark_clean_exit() is True
    assert diagnostics.unclean_exit() == {}
    # 之后又有新的崩溃日志 → 又算异常 ✓
    time.sleep(0.01)
    (crash_dir / 'crash-20261226-150000.log').write_text('boom',
                                                         encoding='utf-8')
    info2 = diagnostics.unclean_exit()
    assert info2.get('kind') == 'crash'
    assert 'crash-20261226-150000' in str(info2.get('log'))


def test_empty_crash_log_is_ignored(crash_dir):
    (crash_dir / 'fatal.log').write_text('', encoding='utf-8')
    assert diagnostics.unclean_exit() == {}


def test_free_memory_probe():
    free = diagnostics.free_memory_mb()
    assert free is None or isinstance(free, int)
    if isinstance(free, int):
        assert free > 0


# ------------------------------------------------------------ ② 开机提醒
def test_desk_reports_last_crash_once(crash_dir):
    desk = _desk()                      # 先建好（__init__ 里那次是干净的）
    (crash_dir / 'fatal.log').write_text(
        'Windows fatal exception: access violation', encoding='utf-8')
    desk._report_last_crash()
    toasts = _toasts(desk)
    assert toasts, '应该弹一条 toast'
    text = str(toasts[-1].get('text') or '')
    assert '上次异常退出' in text and 'native' in text
    assert 'fatal.log' in str(toasts[-1].get('detail') or '')
    assert any('异常退出' in str(row.get('text') or '')
               for row in desk.sent if row.get('type') == 'log')
    # 提醒过就写标记 → 再调一次不再弹 ✓
    before = len(_toasts(desk))
    desk._report_last_crash()
    assert len(_toasts(desk)) == before
    # 标记文件真的写了
    assert os.path.isfile(diagnostics.CLEAN_MARKER)


def test_desk_silent_when_clean(crash_dir):
    diagnostics.mark_clean_exit()
    desk = _desk()
    desk._report_last_crash()
    assert _toasts(desk) == []


# ------------------------------------------------------------ ③ 内存偏低
def test_low_memory_notice_throttled(crash_dir, monkeypatch):
    monkeypatch.setattr(diagnostics, 'free_memory_mb', lambda: 700)
    desk = _desk()
    desk._low_memory_notice()
    toasts = _toasts(desk)
    assert toasts and '可用内存' in str(toasts[-1].get('text') or '')
    assert '700' in str(toasts[-1].get('text') or '')
    # 立刻再调 → 被节流（10 分钟 / 最多 2 次）✓
    desk._low_memory_notice()
    assert len(_toasts(desk)) == 1


def test_low_memory_silent_when_enough(crash_dir, monkeypatch):
    monkeypatch.setattr(diagnostics, 'free_memory_mb', lambda: 4096)
    desk = _desk()
    desk._low_memory_notice()
    assert _toasts(desk) == []


def test_clean_exit_marked_on_close(tmp_path, monkeypatch):
    """`Desk.close()` 会写「干净退出」标记 ✓"""
    from minibt.desk import agent, local_data, personal, user_prefs

    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 's.json'))
    folder = tmp_path / 'crash'
    folder.mkdir()
    monkeypatch.setattr(diagnostics, 'CRASH_DIR', str(folder))
    monkeypatch.setattr(diagnostics, 'CLEAN_MARKER',
                        str(folder / 'last-exit.json'))
    desk = _desk()
    desk.close()
    assert os.path.isfile(diagnostics.CLEAN_MARKER)
    payload = json.loads(io.open(diagnostics.CLEAN_MARKER,
                                 encoding='utf-8').read())
    assert payload.get('at')
