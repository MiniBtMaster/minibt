# -*- coding: utf-8 -*-
"""历史会话的图片：只给「界面会显示的那几条」带图片数据 ✓

用户 2026-12-18：
  「重启 desk 后 PI 助手会话中的历史问题要支持历史图片预览……注意这些图表的缓存，
   会话中只呈现出有对话中的图表，因为整个对话是限制了数据的显示，没有显示出来的
   问题实际已经是在会话中删除了，这些问题所对应的图表（如果有）则需要清除缓存，
   不然会话中对于缓存的图表只增加不会减少」
"""
from __future__ import annotations

import pytest

from minibt.desk.app import Desk


def _desk():
    desk = Desk.__new__(Desk)
    desk.patches = []
    desk.push = lambda patch: desk.patches.append(patch)
    desk.push_log = lambda text, level='info': None
    desk._ai_config = lambda payload=None: {'window': 128000}
    desk._pi_limits_hint = lambda: {}
    return desk


def _session(count: int) -> dict:
    """count 条 user 消息，每条都带一张图（后端存的是**裸 base64** ✓）"""
    messages = []
    for index in range(count):
        messages.append({
            'role': 'user',
            'content': f'问题 {index}',
            'attachments': [{
                'name': 'image.png', 'mime': 'image/png', 'kind': 'image',
                'size': 8, 'data': f'BASE64{index:04d}',
            }],
        })
    return {'id': 'sess-1', 'title': 't', 'cwd': '.', 'messages': messages,
            'usage': {}, 'model': 'test'}


def test_history_keeps_image_data_inside_ui_window(monkeypatch):
    """界面窗口内的消息 → 图片数据照旧带上（前端补 dataURL 就能画 ✓）"""
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings',
                        lambda: {'pi_max_ui_messages': 50})
    payload = desk._ai_session_payload(_session(53))
    rows = payload['messages']
    assert len(rows) == 53
    # 最后 50 条在界面窗口里 → 带 data ✓
    for row in rows[3:]:
        assert row['attachments'][0]['data'] == f"BASE64{int(row['content'].split()[-1]):04d}"
    # 前 3 条超出窗口（界面不显示）→ data 置空（省内存 / 带宽 ✓）
    for row in rows[:3]:
        assert row['attachments'][0]['data'] == ''
        # 名字 / 类型还在（界面要显示「image.png」标签 ✓）
        assert row['attachments'][0]['name'] == 'image.png'
        assert row['attachments'][0]['kind'] == 'image'


def test_history_all_visible_no_trim(monkeypatch):
    """消息没超窗口 → 全都有数据 ✓"""
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings',
                        lambda: {'pi_max_ui_messages': 600})
    payload = desk._ai_session_payload(_session(5))
    assert all(row['attachments'][0]['data'] for row in payload['messages'])


def test_history_default_limit_is_600(monkeypatch):
    """没设这个设置 → 按默认 600 条窗口 ✓"""
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings', lambda: {})
    payload = desk._ai_session_payload(_session(620))
    rows = payload['messages']
    with_data = [row for row in rows if row['attachments'][0]['data']]
    assert len(with_data) == 600
    assert rows[0]['attachments'][0]['data'] == ''


def test_history_limit_clamped(monkeypatch):
    """设置值会被夹到 50..5000（乱填也不会炸 ✓）"""
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings',
                        lambda: {'pi_max_ui_messages': 1})
    payload = desk._ai_session_payload(_session(60))
    with_data = [row for row in payload['messages']
                 if row['attachments'][0]['data']]
    assert len(with_data) == 50        # 被夹到 50 ✓


def test_history_text_attachment_data_cleared_outside_window(monkeypatch):
    """文本附件也一样：窗口外不重复带 text（体积大 ✓）"""
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings',
                        lambda: {'pi_max_ui_messages': 50})
    session = _session(52)
    for row in session['messages']:
        row['attachments'].append({
            'name': 'a.py', 'mime': 'text/plain', 'kind': 'text',
            'text': 'print(1)',
        })
    payload = desk._ai_session_payload(session)
    rows = payload['messages']
    assert rows[0]['attachments'][1]['text'] == ''
    assert rows[-1]['attachments'][1]['text'] == 'print(1)'


def test_history_no_attachments_untouched(monkeypatch):
    """没附件的消息 → 结构不变（不会多出 attachments 字段 ✓）"""
    desk = _desk()
    monkeypatch.setattr('minibt.desk.user_prefs.settings', lambda: {})
    session = {'id': 's2', 'title': 't', 'cwd': '.',
               'messages': [{'role': 'user', 'content': 'x'},
                            {'role': 'assistant', 'content': 'y'}],
               'usage': {}, 'model': 'test'}
    payload = desk._ai_session_payload(session)
    assert 'attachments' not in payload['messages'][0]
    assert 'attachments' not in payload['messages'][1]
