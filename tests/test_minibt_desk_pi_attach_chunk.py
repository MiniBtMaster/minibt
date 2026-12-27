# -*- coding: utf-8 -*-
"""大图片**分片上传**（用户 2026-12-23：大的图片还是发送失败）

证据：扫了所有 PI 会话文件 → **历史上最大附件只有 17.9KB**；截图（1~4MB →
base64 5MB+）一次都没到过后端（日志里连「命令解析失败」都没有）→ 是 Qt 桥
`pythonObject.callback(str)` 把上 MB 的字符串吞了 ✗

改法：前端把 dataURL 切成 ≤ 18 万字符的小块 → `pi_attach_chunk{token,index,total}`
→ 后端收齐合成为附件、回 `upload_id` → `pi_send` **只带 upload_id** ✓
"""
import base64
from types import SimpleNamespace

import pytest

from minibt.desk import agent
from minibt.desk import pi as pi_mod
from minibt.desk.app import Desk

PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 40
PNG_B64 = 'data:image/png;base64,' + base64.b64encode(PNG).decode('ascii')


def _desk():
    desk = Desk.__new__(Desk)
    desk.pushed: list = []
    desk.logs: list = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk._pi_budget_reason = lambda: ''
    return desk


def _fallback():
    return [patch for patch in _desk().pushed]


def test_chunk_upload_reassembles(monkeypatch):
    desk = _desk()
    text = PNG_B64
    step = 20
    total = (len(text) + step - 1) // step
    for index in range(total):
        desk._on_pi_attach_chunk({
            'id': 's1', 'token': 'tk1', 'index': index, 'total': total,
            'name': 'shot.png', 'mime': 'image/png', 'kind': 'image',
            'data': text[index * step:(index + 1) * step]})
    done = [patch for patch in desk.pushed
            if patch.get('type') == 'pi_attach_uploaded']
    assert done, '分片收齐后要回 pi_attach_uploaded ✓'
    patch = done[-1]
    assert patch['ok'] is True and patch['token'] == 'tk1'
    upload_id = patch['upload_id']
    cached = desk._pi_attachments[upload_id]
    assert cached['name'] == 'shot.png'
    assert cached['kind'] == 'image'
    assert cached['size'] == len(PNG)
    assert base64.b64decode(cached['data']) == PNG


def test_chunk_upload_accepts_image_over_4mb():
    """单张图片上限从 4MB 放宽（大图压缩后 / 分片后仍能上传）✓"""
    big = b'\x89PNG\r\n\x1a\n' + b'0' * (5 * 1024 * 1024)
    text = 'data:image/png;base64,' + base64.b64encode(big).decode('ascii')
    desk = _desk()
    step = 180000
    total = max(1, (len(text) + step - 1) // step)
    for index in range(total):
        desk._on_pi_attach_chunk({
            'id': 's1', 'token': 'big1', 'index': index, 'total': total,
            'name': 'big.png', 'mime': 'image/png', 'kind': 'image',
            'data': text[index * step:(index + 1) * step]})
    done = [patch for patch in desk.pushed
            if patch.get('type') == 'pi_attach_uploaded']
    assert done and done[-1]['ok'] is True, done
    cached = desk._pi_attachments[done[-1]['upload_id']]
    assert cached['kind'] == 'image' and cached['size'] == len(big)


def test_chunk_upload_error_reports_current_limit():
    desk = _desk()
    desk._on_pi_attach_chunk({'id': 's1', 'token': 'tk4', 'index': 0,
                              'total': 1, 'name': 'x.exe',
                              'mime': 'application/octet-stream',
                              'kind': 'image', 'data': 'bm90IGFuIGltYWdl'})
    done = [p for p in desk.pushed if p.get('type') == 'pi_attach_uploaded']
    assert done and done[-1]['ok'] is False
    limit_mb = agent.MAX_IMAGE_BYTES // (1024 * 1024)
    assert f'{limit_mb}MB' in str(done[-1].get('error') or '')


def test_chunk_upload_waits_for_all_parts():
    desk = _desk()
    desk._on_pi_attach_chunk({'id': 's1', 'token': 'tk2', 'index': 0,
                              'total': 3, 'name': 'a.png', 'mime': 'image/png',
                              'kind': 'image', 'data': PNG_B64})
    assert not [p for p in desk.pushed if p.get('type') == 'pi_attach_uploaded']
    assert desk._pi_uploads['tk2']['parts']


def test_chunk_upload_rejects_bad_image():
    desk = _desk()
    desk._on_pi_attach_chunk({'id': 's1', 'token': 'tk3', 'index': 0,
                              'total': 1, 'name': 'x.exe',
                              'mime': 'application/octet-stream',
                              'kind': 'image', 'data': 'bm90IGFuIGltYWdl'})
    done = [p for p in desk.pushed if p.get('type') == 'pi_attach_uploaded']
    assert done and done[-1]['ok'] is False
    assert 'error' in done[-1]


def test_pi_send_resolves_upload_id(monkeypatch, ):
    desk = _desk()
    desk._pi_attachments = {
        'up1': {'data': base64.b64encode(PNG).decode('ascii'),
                'name': 'shot.png', 'mime': 'image/png', 'kind': 'image',
                'size': len(PNG), 'at': 0.0}}
    session = {'id': 's1', 'messages': [], 'options': {}, 'usage': {}}
    monkeypatch.setattr(agent, 'load_session', lambda *a, **k: session)
    monkeypatch.setattr(agent, 'save_session', lambda *a, **k: None)
    monkeypatch.setattr(pi_mod, 'load_models', lambda *a, **k: {})
    monkeypatch.setattr(pi_mod, 'model_config', lambda *a, **k: {
        'base': 'http://127.0.0.1:1', 'key': 'k', 'model': 'm'})
    seen: dict = {}

    def fake_start(desk_, sess, config, text, **kwargs):
        seen['attachments'] = kwargs.get('attachments') or []
        return SimpleNamespace()

    monkeypatch.setattr(agent, 'start_run', fake_start)
    monkeypatch.setattr(agent, 'register', lambda run: None)
    desk._on_pi_send({
        'id': 's1', 'text': '看图', 'attachments': [
            {'name': 'shot.png', 'mime': 'image/png', 'kind': 'image',
             'size': len(PNG), 'upload_id': 'up1'}]})
    got = seen.get('attachments') or []
    assert got, 'upload_id 没还原成附件 ✗'
    assert got[0]['kind'] == 'image'
    assert got[0]['size'] == len(PNG)
    assert got[0]['name'] == 'shot.png'


def test_send_without_upload_keeps_inline_data(monkeypatch):
    """小图（直接带 base64）照旧能发 ✓"""
    desk = _desk()
    session = {'id': 's2', 'messages': [], 'options': {}, 'usage': {}}
    monkeypatch.setattr(agent, 'load_session', lambda *a, **k: session)
    monkeypatch.setattr(agent, 'save_session', lambda *a, **k: None)
    monkeypatch.setattr(pi_mod, 'load_models', lambda *a, **k: {})
    monkeypatch.setattr(pi_mod, 'model_config', lambda *a, **k: {
        'base': 'http://127.0.0.1:1', 'key': 'k', 'model': 'm'})
    seen: dict = {}

    def fake_start(desk_, sess, config, text, **kwargs):
        seen['attachments'] = kwargs.get('attachments') or []
        return SimpleNamespace()

    monkeypatch.setattr(agent, 'start_run', fake_start)
    monkeypatch.setattr(agent, 'register', lambda run: None)
    desk._on_pi_send({
        'id': 's2', 'text': '小图',
        'attachments': [{'name': 'a.png', 'mime': 'image/png',
                         'kind': 'image', 'data': PNG_B64}]})
    assert (seen.get('attachments') or [])[0]['size'] == len(PNG)


def test_attach_chunk_command_registered():
    from minibt.desk import command_table

    assert command_table.SPECS.get('pi_attach_chunk') == '_on_pi_attach_chunk'


@pytest.mark.parametrize('payload', [
    {}, {'token': ''}, {'token': 'tk', 'index': 'x', 'total': 'y'}])
def test_attach_chunk_ignores_bad_payload(payload):
    desk = _desk()
    desk._on_pi_attach_chunk(payload)
    assert desk.pushed == []
