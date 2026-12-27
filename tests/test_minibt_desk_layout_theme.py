# coding: utf-8
"""布局（工作区）记住自己的主题（用户 2026-12-26）✓

desk 的「工作区」= 打开的标签页集合 / 保存的**布局**（`layouts`）。
Talyx 的「每工作区独立主题」在 desk 里就落成：

* **保存布局**时把当前主题（预设 + 强调色 + 对比度 + 底色）一起存进 record；
* **应用布局**时把它记的主题一起套用（`keepTheme: true` 可跳过）；
* 老布局没有 `theme` 字段 → 行为不变（跟随全局）✓
"""
from __future__ import annotations

import pytest

from minibt.desk import user_prefs
from minibt.desk.app import Desk


@pytest.fixture()
def prefs(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    yield


# ------------------------------------------------------------ ① 存储
def test_save_layout_records_theme(prefs):
    record = user_prefs.save_layout(
        '暗夜布局', 1, 1, 60,
        [{'symbol': 'DCE.pp2701', 'indicators': []}], key='kT',
        scope='realtime',
        theme={'theme': 'graphite', 'background': '#0f1420',
               'accent': '#4c8dff', 'contrast': 70})
    assert record['theme'] == {'theme': 'graphite', 'background': '#0F1420',
                               'accent': '#4C8DFF', 'contrast': 70}
    again = user_prefs.find_layout('kT', scope='realtime')
    assert again['theme']['background'] == '#0F1420'
    # 不传 theme → 不写关键字（= 跟随全局）✓
    plain = user_prefs.save_layout(
        '普通布局', 1, 1, 60,
        [{'symbol': 'DCE.pp2701', 'indicators': []}], key='kP',
        scope='realtime')
    assert 'theme' not in plain
    # 脏主题（不认识的 id）→ 也不写 ✓
    dirty = user_prefs.save_layout(
        '脏主题', 1, 1, 60,
        [{'symbol': 'DCE.pp2701', 'indicators': []}], key='kD',
        scope='realtime', theme={'theme': 'blue'})
    assert 'theme' not in dirty


# ------------------------------------------------------------ ② save 时抓当前主题
def test_layout_theme_to_save():
    desk = Desk.__new__(Desk)
    desk._theme_state = lambda: {'theme': 'nord', 'background': '#2e3440',
                                 'accent': '', 'contrast': 60}
    assert desk._layout_theme_to_save({})['theme'] == 'nord'
    # withTheme: false → 不存
    assert desk._layout_theme_to_save({'withTheme': False}) is None
    # payload 显式给了主题 → 用它的
    picked = desk._layout_theme_to_save(
        {'theme': {'theme': 'light', 'contrast': 50}})
    assert picked['theme'] == 'light'


# ------------------------------------------------------------ ③ apply 时套用
def _desk():
    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.theme_calls = []
    desk._on_set_theme = lambda payload: desk.theme_calls.append(payload)
    return desk


def test_layout_apply_restores_theme():
    desk = _desk()
    record = {'key': 'k1', 'name': '暗夜布局',
              'theme': {'theme': 'graphite', 'background': '#0F1420',
                        'accent': '#4C8DFF', 'contrast': 70}}
    desk._layout_apply_theme(record, {})
    assert desk.theme_calls == [record['theme']]
    assert any('已套用布局' in text for _level, text in desk.logs)


def test_layout_apply_keep_theme_skips():
    desk = _desk()
    record = {'key': 'k1', 'name': 'x',
              'theme': {'theme': 'graphite', 'contrast': 70}}
    desk._layout_apply_theme(record, {'keepTheme': True})
    assert desk.theme_calls == []


def test_layout_apply_without_theme_is_noop():
    desk = _desk()
    desk._layout_apply_theme({'key': 'k1', 'name': '老布局'}, {})
    desk._layout_apply_theme({'key': 'k2', 'name': '坏主题',
                              'theme': {'theme': ''}}, {})
    assert desk.theme_calls == []
