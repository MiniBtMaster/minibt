# coding: utf-8
"""PI 助手真正读取图片：本地路径 / 图片 URL 自动附件 + 截图自动附给模型 ✓"""
from __future__ import annotations

import base64
import json

import pytest

from minibt.desk import agent, local_data, personal, user_prefs

PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 40


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 's.json'))
    agent.RUNS.clear()
    yield


def _desk(cwd: str = ''):
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.explorer_root = lambda: cwd
    return desk


def test_image_attachment_not_gated_by_model(tmp_path, monkeypatch):
    """不再按模型限制读图：任何模型都照常把图片发给 API（读不了也不提示✓）"""
    captured = []

    def fake_chat(config, messages, **kwargs):
        captured.append(json.loads(json.dumps(messages, ensure_ascii=False)))
        return {'ok': True, 'content': 'ok', 'thinking': '',
                'tool_calls': [],
                'usage': {'prompt_tokens': 10, 'completion_tokens': 2,
                          'total_tokens': 12}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)
    session = agent.create_session(str(tmp_path), '无限制')
    desk = _desk(str(tmp_path))
    attachments = agent.sanitize_attachments([{
        'name': 'a.png', 'mime': 'application/octet-stream',
        'data': base64.b64encode(PNG).decode('ascii'),
    }])
    run = agent.AgentRun(desk, session,
                         {'model': 'any-unknown-text-model',
                          'window': 128000, 'turns': 4},
                         '看看图片', attachments=attachments)
    run.run()
    assert captured
    user = captured[0][-1]
    assert isinstance(user['content'], list)
    assert any(part.get('type') == 'image_url' for part in user['content'])
    assert not any('不支持图片' in str(line) for line in desk.sent)


def test_collect_image_refs_reads_local_path_and_url(tmp_path, monkeypatch):
    folder = tmp_path / 'tradingview'
    folder.mkdir()
    (folder / '2.png').write_bytes(PNG)

    class _Headers:
        def get_content_type(self):
            return 'image/png'

    class _Response:
        headers = _Headers()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit=-1):
            return PNG + b'1'

    monkeypatch.setattr(agent.urllib.request, 'urlopen',
                        lambda request, timeout=8.0: _Response())
    text = ('看看 tradingview' + chr(92) + '2.png 还有 '
            'https://example.com/chart.png?x=1')
    items, errors = agent.collect_image_refs(text, str(tmp_path))
    assert errors == []
    assert len(items) == 2
    assert {item['name'] for item in items} == {'2.png', 'chart.png'}
    assert all(item['kind'] == 'image' and item['mime'] == 'image/png'
               for item in items)
    assert {item['data'] for item in items} == {
        base64.b64encode(PNG).decode('ascii'),
        base64.b64encode(PNG + b'1').decode('ascii'),
    }


def test_large_image_attachment_limits_relaxed():
    """单张 / 附件数上限放宽：5MB 照片不再被 4MB 旧限制丢弃 ✓"""
    assert agent.MAX_IMAGE_BYTES >= 12 * 1024 * 1024
    assert agent.MAX_ATTACHMENTS >= 12
    big = b'\x89PNG\r\n\x1a\n' + b'0' * (5 * 1024 * 1024)
    items = agent.sanitize_attachments([{
        'name': 'big.png', 'mime': 'image/png',
        'data': base64.b64encode(big).decode('ascii'),
    }])
    assert len(items) == 1
    assert items[0]['kind'] == 'image' and items[0]['size'] == len(big)


def test_sanitize_attachments_sniffs_image_by_content():
    """DeepSeek Flash 按实际内容判格式：MIME/扩展名不标准也能识别 ✓"""
    raw = base64.b64decode(base64.b64encode(PNG))
    items = agent.sanitize_attachments([
        {'name': 'clip.bin', 'mime': 'application/octet-stream',
         'data': base64.b64encode(PNG).decode('ascii')},
        {'name': 'photo.jpg', 'mime': 'application/octet-stream',
         'data': base64.b64encode(raw).decode('ascii')},
    ])
    assert len(items) == 2
    assert all(item['kind'] == 'image' for item in items)
    assert all(item['mime'] == 'image/png' for item in items)


def test_agent_run_auto_attaches_path_to_vision_payload(tmp_path, monkeypatch):
    folder = tmp_path / 'tradingview'
    folder.mkdir()
    (folder / '2.png').write_bytes(PNG)
    captured = []

    def fake_chat(config, messages, **kwargs):
        captured.append(json.loads(json.dumps(messages, ensure_ascii=False)))
        return {'ok': True, 'content': '看到了', 'thinking': '',
                'tool_calls': [],
                'usage': {'prompt_tokens': 10, 'completion_tokens': 2,
                          'total_tokens': 12}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)
    session = agent.create_session(str(tmp_path), '看图片')
    desk = _desk(str(tmp_path))
    text = '看看 tradingview' + chr(92) + '2.png'
    run = agent.AgentRun(desk, session,
                         {'model': 'gpt-4o', 'window': 128000, 'turns': 4},
                         text)
    run.run()
    assert captured
    user = captured[0][-1]
    assert isinstance(user['content'], list)
    assert any(part.get('type') == 'image_url'
               and part['image_url']['url'].startswith('data:image/png;base64,')
               for part in user['content'])
    stored = agent.load_session(session['id'])
    stored_user = stored['messages'][0]
    assert stored_user['attachments'][0]['kind'] == 'image'
    assert stored_user['attachments'][0]['name'] == '2.png'


def test_screenshot_tool_image_injected_for_next_model_call(tmp_path,
                                                           monkeypatch):
    shot = tmp_path / 'chart.png'
    shot.write_bytes(PNG)
    captured = []
    calls = {'n': 0}

    def fake_chat(config, messages, **kwargs):
        captured.append(json.loads(json.dumps(messages, ensure_ascii=False)))
        calls['n'] += 1
        if calls['n'] == 1:
            return {'ok': True, 'content': '', 'thinking': '',
                    'tool_calls': [{'id': 'call-shot',
                                    'name': 'desk_screenshot',
                                    'arguments': '{}'}],
                    'usage': {'prompt_tokens': 100, 'completion_tokens': 5,
                              'total_tokens': 105}}
        return {'ok': True, 'content': '图表看完了', 'thinking': '',
                'tool_calls': [],
                'usage': {'prompt_tokens': 120, 'completion_tokens': 3,
                          'total_tokens': 123}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)
    monkeypatch.setattr(
        agent, 'run_tool',
        lambda name, args, root, limits, desk=None, session='': (
            json.dumps({'ok': True, 'path': str(shot), 'page': ''})))
    session = agent.create_session(str(tmp_path), '看图表')
    desk = _desk(str(tmp_path))
    run = agent.AgentRun(desk, session,
                         {'model': 'gpt-4o', 'window': 128000, 'turns': 4},
                         '看看当前图表')
    run.run()
    assert len(captured) >= 2
    second = captured[1]
    injected = [message for message in second
                if message.get('role') == 'user'
                and isinstance(message.get('content'), list)
                and any(part.get('type') == 'image_url'
                        for part in message['content'])]
    assert injected, 'desk_screenshot 截图要作为图片附给下一轮模型请求'
    text_part = [part for part in injected[-1]['content']
                 if part['type'] == 'text'][0]
    assert '当前图表截图' in text_part['text']


def test_read_file_image_returns_attachment_marker(tmp_path):
    (tmp_path / 'a.png').write_bytes(PNG)
    out = agent.run_tool('read_file', {'path': 'a.png'}, str(tmp_path))
    data = json.loads(out)
    assert data['ok'] is True and data['image_path'].endswith('a.png')
    text = agent.run_tool('read_file', {'path': 'a.txt'}, str(tmp_path))
    assert isinstance(text, str)


def test_pi_draft_setting_does_not_echo_full_settings():
    """输入草稿只落盘，不回推整份 settings（避免流式+打字反复强制布局）✓"""
    desk = _desk()
    desk._booted = True
    desk.sent = []
    desk.sender = desk.sent.append
    value = {'sess-1': {'text': '正在输入', 'attachments': [],
                        'at': 1}}
    desk._on_set_setting({'key': 'pi_drafts', 'value': value})
    assert user_prefs.settings().get('pi_drafts') == value
    joined = chr(10).join(str(line) for line in desk.sent)
    assert "'type': 'settings'" not in joined
    assert '"type": "settings"' not in joined
    # 其它设置（上次会话等）仍正常回推，保证状态同步 ✓
    desk._on_set_setting({'key': 'pi_last_session', 'value': 'sess-1'})
    joined = chr(10).join(str(line) for line in desk.sent)
    assert 'settings' in joined


def test_context_report_keeps_model_context_after_truncation():
    """顶栏「上下文」**一直指向大模型报回来的上下文**（用户 2026-12-19）✓

    以前：磁盘会话被截断（只留最后 400 条）→ 真值被判「猜出来的过期」→ 退回
    按字数估算 → 顶栏从小数字跳一下（62% → 16% / 20k/128k）✗
    现在：真值只有「压缩 / 裁剪」写 `context_real = 0` 才算真的作废 ✓
    """
    full = [{'role': 'user' if i % 2 == 0 else 'assistant',
             'content': ('内容' * 30) + str(i)} for i in range(420)]
    estimated = agent.messages_tokens(full) + 15000
    usage = {
        'last_prompt': 253276, 'last_completion': 148,
        'context_real': 253424,
        'context_est': estimated,
        'context_at': len(full),
        'context_head': agent._context_head(full),
        'context_overhead': 15000,
        'token_factor': 1.2,
    }
    stored = full[-400:]
    report = agent.context_report(stored, {'window': 1048576},
                                  'deepseek-flash', usage, 15000)
    assert report['source'] == 'model'                  # 还是模型报回来的那个数 ✓
    assert report['context'] >= 253424
    assert report['context'] <= 1048576
    # 首条相同但条数被截（401 -> 400）也一样：真值不作废 ✓
    usage2 = dict(usage, context_at=401,
                  context_head=agent._context_head(full[-401:]))
    report2 = agent.context_report(stored, {'window': 1048576},
                                   'deepseek-flash', usage2, 15000)
    assert report2['source'] == 'model'
    assert report2['context'] >= 253424
    # 未截断（尾部只新增消息）时真值 + 新增增量 ✓
    grown = full + [{'role': 'assistant', 'content': '新回答'}]
    report3 = agent.context_report(grown, {'window': 1048576},
                                   'deepseek-flash', usage, 15000)
    assert report3['source'] == 'model'
    assert report3['context'] >= 253424
    # 真值**明确作废**（压缩 / 裁剪调 drop_real_context 写 0）→ 才回估算 ✓
    usage4 = dict(usage, context_real=0, context_est=0, context_at=0,
                  context_head='')
    report4 = agent.context_report(stored, {'window': 1048576},
                                   'deepseek-flash', usage4, 15000)
    assert report4['source'] == 'estimate'
    assert report4['context'] < 1048576


def test_session_retains_by_token_budget_not_message_count():
    """会话保留按模型上下文 token 预算，不再按 400 条硬截断 ✓"""
    # 1) 大窗口：700 条短消息远超旧的 400 条上限，但 token 很少 → 全部保留
    rows = [{'role': 'user' if i % 2 == 0 else 'assistant',
             'content': f'短消息 {i}'} for i in range(700)]
    big = {
        'id': 'budget-big', 'title': '大窗口', 'cwd': '.', 'messages': rows,
        'contextWindow': 1_000_000,
        'usage': {'context_overhead': 15000, 'token_factor': 1.2},
    }
    agent.save_session(big)
    loaded = agent.load_session('budget-big')
    assert len(loaded['messages']) == 700
    # 后端不再有消息条数上限（5000 条短消息也全保留，只受 token 预算约束）
    many = [{'role': 'user', 'content': 'a'} for _ in range(5000)]
    assert len(agent.clip_messages_to_budget(many, 10_000_000)) == 5000

    # 2) 小窗口：超过 token 预算才从最旧开始裁，且保留消息不超预算
    long_rows = [{'role': 'user' if i % 2 == 0 else 'assistant',
                  'content': 'x' * 400} for i in range(250)]
    small = {
        'id': 'budget-small', 'title': '小窗口', 'cwd': '.',
        'messages': long_rows, 'contextWindow': 8000,
        'usage': {'context_overhead': 2000, 'token_factor': 1.0},
    }
    budget = agent.session_message_budget(small)
    assert budget == 6000
    agent.save_session(small)
    saved = agent.load_session('budget-small')
    kept = saved['messages']
    assert 0 < len(kept) < 250
    assert sum(agent._message_tokens(row) for row in kept) <= budget
    assert kept[-1]['content'] == 'x' * 400
    assert kept[0]['role'] in ('user', 'assistant')


def test_compress_command_reports_feedback_and_resets_meter(monkeypatch):
    """`/compress`（后端 `_on_pi_compress`）：反馈行带数字 + 进度条回落 ✓"""
    import time

    from minibt.desk import pi as pi_mod

    monkeypatch.setattr(
        pi_mod, 'model_config',
        lambda *a, **k: {'model': 'm', 'key': 'k', 'base': 'http://x',
                         'window': 128000, 'price_in': 0, 'price_out': 0})
    rows = []
    for i in range(18):
        rows.append({'role': 'user', 'content': f'问题 {i} ' + '细节' * 200})
        rows.append({'role': 'assistant', 'content': f'回答 {i} ' + '内容' * 200})
    estimate = agent.messages_tokens(rows) + 15000
    session = agent.create_session('.', '压缩指令')
    session['messages'] = rows
    session['usage'] = {
        'calls': 5, 'total': 200000,
        'last_prompt': 96000, 'last_completion': 400,
        'context_real': 96400, 'context_est': estimate,
        'context_at': len(rows), 'context_head': agent._context_head(rows),
        'context_overhead': 15000, 'token_factor': 1.2,
    }
    session['options'] = {'model': 'm', 'permission': 'default'}
    agent.save_session(session)
    monkeypatch.setattr(agent, 'chat_once',
                        lambda *a, **k: {'ok': True,
                                         'content': '摘要：旧对话的结论。'})
    # ★ 窗口不要看**本机真实**模型表（不然这台机器上＝1M，测试结果会飘 ✗）
    from minibt.desk.app import Desk
    monkeypatch.setattr(
        Desk, '_pi_limits_hint',
        lambda self: {'window': 0, 'turns': 0, 'model': 'm',
                      'modelWindow': 128000})

    desk = _desk('.')
    desk._on_pi_compress({'id': session['id']})

    def pushed_rows():
        """`desk.sent` 里是 `window.__desk.applyPatch({...});` → 抠出 JSON ✓"""
        rows = []
        for item in desk.sent:
            text = str(item)
            head = text.find('(')
            tail = text.rfind(')')
            if head < 0 or tail <= head:
                continue
            try:
                data = json.loads(text[head + 1:tail])
            except Exception:                                    # noqa: BLE001
                continue
            if isinstance(data, dict):
                rows.append(data)
        return rows

    deadline = time.time() + 5
    events = []
    while time.time() < deadline:
        # 后台线程的补丁先落 `_outbox`，主线程 `flush_outbox()` 才发 ✓
        desk.flush_outbox()
        events = [item for item in pushed_rows()
                  if item.get('type') == 'pi_event']
        if any(item.get('event') == 'usage' for item in events):
            break
        time.sleep(0.05)
    kinds = [str(item.get('event')) for item in events]
    assert 'appended' in kinds                # 先在对话里说「正在压缩…」✓
    assert 'compressed' in kinds and 'usage' in kinds
    compressed = [item for item in events
                  if item.get('event') == 'compressed'][-1]
    usage = [item for item in events if item.get('event') == 'usage'][-1]
    # ① 反馈行要带数字：压了多少条 + 压缩后的上下文 % ✓
    assert compressed['dropped'] > 0
    assert compressed['percent'] < 50
    assert compressed['percent'] == usage['percent']
    assert compressed['window'] == 128000
    # ② 进度条（顶栏 meter）跟着 `usage` 事件回落 ✓
    assert usage['context'] < 96400
    assert usage['source'] == 'estimate'
    # ③ 会话本身也被重新推给界面（摘要消息能看到）✓
    pushed = [item for item in pushed_rows()
              if item.get('type') == 'pi_session']
    assert pushed
    fresh = pushed[-1]['session']
    assert str(fresh['messages'][0]['content']).startswith('（更早的对话已压缩）')
    assert int(fresh['context']) == int(usage['context'])


def _kinds(desk):
    """`desk.sent` 里是 `window.__desk.applyPatch({...});` → 抠出 dict ✓"""
    rows = []
    for item in desk.sent:
        text = str(item)
        head = text.find('(')
        tail = text.rfind(')')
        if head < 0 or tail <= head:
            continue
        try:
            data = json.loads(text[head + 1:tail])
        except Exception:                                        # noqa: BLE001
            continue
        if isinstance(data, dict):
            rows.append(data)
    return rows


def _compress_session(rows_count=18):
    rows = []
    for i in range(rows_count):
        rows.append({'role': 'user', 'content': f'问题 {i} ' + '细节' * 200})
        rows.append({'role': 'assistant', 'content': f'回答 {i} ' + '内容' * 200})
    session = agent.create_session('.', '压缩排队')
    session['messages'] = rows
    session['usage'] = {
        'calls': 5, 'total': 200000,
        'last_prompt': 96000, 'last_completion': 400,
        'context_real': 96400,
        'context_est': agent.messages_tokens(rows) + 15000,
        'context_at': len(rows), 'context_head': agent._context_head(rows),
        'context_overhead': 15000, 'token_factor': 1.2,
    }
    session['options'] = {'model': 'm', 'permission': 'default'}
    agent.save_session(session)
    return session


def test_compress_while_running_runs_after_the_run(monkeypatch):
    """回复进行中点压缩 → 本轮结束**自动补压**，压完再发排队的消息 ✓"""
    import time

    from minibt.desk import pi as pi_mod

    monkeypatch.setattr(
        pi_mod, 'model_config',
        lambda *a, **k: {'model': 'm', 'key': 'k', 'base': 'http://x',
                         'window': 128000, 'price_in': 0, 'price_out': 0})
    monkeypatch.setattr(agent, 'chat_once',
                        lambda *a, **k: {'ok': True, 'content': '摘要：旧对话。'})
    session = _compress_session()
    sid = session['id']
    desk = _desk('.')
    agent.RUNS[sid] = object()              # 假装这一轮还在跑
    desk._on_pi_compress({'id': sid})
    assert desk._pi_compress_state().get(sid) == 'queued'
    events = [item for item in _kinds(desk)
              if item.get('type') == 'pi_event']
    assert any('自动压缩' in str(item.get('text') or '')
               for item in events)          # 排队要说清楚「会自动压」✓
    # 用户在这轮里还排了一条消息
    sent = []
    monkeypatch.setattr(desk, '_on_pi_send',
                        lambda payload=None: sent.append(payload))
    desk._pi_queue = {sid: [{'id': sid, 'text': '下一句'}]}
    agent.RUNS.pop(sid, None)               # 本轮跑完
    desk.flush_pi_queue(sid)                # AgentRun.run() finally 就是调它
    # ① 先压缩，还没发消息（否则那条消息带着满上下文发出去 ✗）
    assert sent == []
    assert desk._pi_compress_state().get(sid) == 'running'
    deadline = time.time() + 5
    while time.time() < deadline:
        desk.flush_outbox()
        events = [item for item in _kinds(desk)
                  if item.get('type') == 'pi_event']
        if any(item.get('event') == 'compressed' for item in events) and sent:
            break
        time.sleep(0.05)
    # ② 压完了 → 排队消息发出去，状态清空 ✓
    assert any(item.get('event') == 'compressed' for item in events)
    assert [row.get('text') for row in sent] == ['下一句']
    assert desk._pi_compress_state() == {}


def test_send_while_compressing_is_queued(monkeypatch):
    """压缩进行中发消息 → 先排队（压缩会把旧快照写回会话文件，别被覆盖 ✗）✓"""
    session = _compress_session(6)
    sid = session['id']
    desk = _desk('.')
    desk._pi_compress_state()[sid] = 'running'
    desk._on_pi_send({'id': sid, 'text': '压缩期间发的一句'})
    assert agent.RUNS.get(sid) is None       # 没有起新的一轮 ✓
    assert (desk._pi_queue or {}).get(sid)   # 落在队列里 ✓
    events = [item for item in _kinds(desk)
              if item.get('type') == 'pi_event']
    assert any('已排队' in str(item.get('text') or '') for item in events)


def test_trim_keeps_compress_summary():
    """上下文超 95% 硬裁剪时：压缩摘要**钉住不丢**（否则旧结论全没 ✗）✓"""
    summary = {'role': 'assistant',
               'content': '（更早的对话已压缩）\n摘要【A=3 方案已定】'}
    rows = [summary] + [
        {'role': 'user' if i % 2 == 0 else 'assistant',
         'content': f'第 {i} 条 ' + 'x' * 400} for i in range(40)]

    out = agent.trim_messages(rows, {'window': 4000}, overhead=0, factor=1.0)
    assert len(out) < len(rows)                    # 确实裁了
    # ① 摘要在最前面（没被丢）✓
    assert out[0]['content'].startswith('（更早的对话已压缩）')
    assert 'A=3 方案已定' in out[0]['content']
    # ② 摘要后面跟一条「被裁剪」提示（模型知道中间断过）✓
    assert '被裁剪' in str(out[1].get('content') or '')
    # ③ 尾巴保留（最近的话还在），总预算没被撑破 ✓
    assert out[-1]['content'].startswith('第 39 条')
    assert agent.messages_tokens(out) <= agent.trim_budget(4000, 0, 1.0) + 60

    # ④ 写盘裁剪（`clip_messages_to_budget`）同样钉住摘要 ✓
    clipped = agent.clip_messages_to_budget(rows, 2000)
    assert len(clipped) < len(rows)
    assert any('A=3 方案已定' in str(item.get('content') or '')
               for item in clipped)

    # ⑤ 没有摘要的老会话：行为不变（第一条还是裁剪提示）✓
    plain = agent.trim_messages(rows[1:], {'window': 4000}, overhead=0,
                               factor=1.0)
    assert str(plain[0].get('content') or '').startswith('（更早的 ')

    # ⑥ 连着裁 5 次：摘要一直都在，裁剪提示**只有 1 条**（不越堆越多）✓
    grows = [summary] + [
        {'role': 'user' if i % 2 == 0 else 'assistant',
         'content': f'第 {i} 条 ' + 'x' * 400} for i in range(20)]
    for round_no in range(1, 6):
        grows = grows + [{'role': 'user',
                          'content': f'再加一轮 {round_no} ' + 'z' * 600}]
        grows = agent.trim_messages(grows, {'window': 3000}, overhead=0,
                                    factor=1.0)
        notices = sum(1 for item in grows
                      if '被裁剪' in str(item.get('content') or ''))
        assert notices == 1
        assert grows[0]['content'].startswith('（更早的对话已压缩）')
        assert 'A=3 方案已定' in grows[0]['content']


def test_compress_then_continue_uses_summary_in_same_session(tmp_path,
                                                              monkeypatch):
    """压缩后继续当前会话：下一轮模型必须看到摘要 + 最近 6 条（同一 id）✓"""
    history = []
    for i in range(10):
        history.append({'role': 'user', 'content': f'旧问题 {i}'})
        history.append({'role': 'assistant', 'content': f'旧回答 {i}'})
    session = {
        'id': 'compress-live', 'title': '压缩测试', 'cwd': str(tmp_path),
        'options': {'model': 'deepseek-flash', 'permission': 'full'},
        'messages': history,
        'usage': {
            'last_prompt': 200000, 'last_completion': 500,
            'context_real': 200500, 'context_est': 180000,
            'context_at': len(history),
            'context_head': agent._context_head(history),
            'context_overhead': 15000, 'token_factor': 1.2,
        },
    }
    agent.save_session(session)

    calls = []

    def fake_chat(config, messages, *args, **kwargs):
        calls.append(json.loads(json.dumps(messages, ensure_ascii=False)))
        # 第一次是压缩摘要调用，后面是续聊
        if len(calls) == 1:
            return {'ok': True, 'content': '压缩摘要：已完成旧任务',
                    'thinking': '', 'tool_calls': [],
                    'usage': {'prompt_tokens': 100, 'completion_tokens': 20,
                              'total_tokens': 120}}
        return {'ok': True, 'content': '继续完成', 'thinking': '',
                'tool_calls': [],
                'usage': {'prompt_tokens': 500, 'completion_tokens': 10,
                          'total_tokens': 510}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)
    stored = agent.load_session('compress-live')
    result = agent.compress_session(
        stored, {'model': 'deepseek-flash', 'base': 'http://x', 'key': 'k',
                 'window': 128000})
    assert result['ok'] is True
    compressed = result['session']['messages']
    assert compressed[0]['content'].startswith('（更早的对话已压缩）')
    assert '压缩摘要：已完成旧任务' in compressed[0]['content']
    assert len(compressed) == 1 + 6
    assert result['session']['usage']['context_real'] == 0

    # 继续同一会话（同一 id）：模型收到的上下文里应有摘要 + 最近 6 条 + 新问题
    fresh = agent.load_session('compress-live')
    assert fresh['id'] == 'compress-live'
    run = agent.AgentRun(_desk(str(tmp_path)), fresh,
                         {'model': 'deepseek-flash',
                          'window': 128000, 'turns': 4},
                         '继续')
    run.run()
    assert len(calls) >= 2
    continuation = calls[-1]
    joined = json.dumps(continuation, ensure_ascii=False)
    assert '压缩摘要：已完成旧任务' in joined
    assert '旧问题 7' in joined and '旧问题 9' in joined
    assert '旧问题 0' not in joined and '旧问题 6' not in joined
    assert '继续' in joined


def test_pi_attach_file_reads_image_text_and_rejects_folder(tmp_path):
    """资源管理器文件拖入：后端读取图片 / 文本为附件，文件夹拒绝 ✓"""
    import base64
    desk = _desk(str(tmp_path))
    desk._booted = True
    desk.sent = []
    desk.sender = desk.sent.append

    def last_patch():
        scripts = [line for line in desk.sent
                   if isinstance(line, str)
                   and 'pi_attach_result' in line]
        assert scripts, desk.sent
        text = scripts[-1]
        start = text.find('(')
        end = text.rfind(')')
        return json.loads(text[start + 1:end])

    image = tmp_path / 'chart.png'
    image.write_bytes(PNG)
    desk._on_pi_attach_file({'id': 's1', 'path': str(image)})
    patch = last_patch()
    assert patch['ok'] is True and patch['id'] == 's1'
    assert patch['attachment']['kind'] == 'image'
    assert patch['attachment']['mime'] == 'image/png'
    assert patch['attachment']['data'] == base64.b64encode(PNG).decode('ascii')

    doc = tmp_path / 'note.md'
    doc.write_text('hello attachment', encoding='utf-8')
    desk._on_pi_attach_file({'id': 's1', 'path': str(doc)})
    patch = last_patch()
    assert patch['ok'] is True
    assert patch['attachment']['kind'] == 'text'
    assert 'hello attachment' in patch['attachment']['text']

    folder = tmp_path / 'folder'
    folder.mkdir()
    desk._on_pi_attach_file({'id': 's1', 'path': str(folder)})
    patch = last_patch()
    assert patch['ok'] is False
    assert '文件夹' in patch['error']


def test_pi_input_history_persists_without_settings_echo():
    """每会话输入历史落盘、不回推整份 settings；上限设置也能保存 ✓"""
    desk = _desk()
    desk._booted = True
    desk.sent = []
    desk.sender = desk.sent.append
    history = {'s1': ['问题1', '问题2'], 's2': ['hello']}
    desk._on_set_setting({'key': 'pi_input_history', 'value': history})
    assert user_prefs.settings().get('pi_input_history') == history
    joined = chr(10).join(str(line) for line in desk.sent)
    assert "'type': 'settings'" not in joined
    assert '"type": "settings"' not in joined
    desk._on_set_setting({'key': 'pi_input_history_limit', 'value': 5})
    assert user_prefs.settings().get('pi_input_history_limit') == 5
    joined = chr(10).join(str(line) for line in desk.sent)
    assert 'settings' in joined


def test_run_command_background_child_returns_quickly(tmp_path):
    """`start /b` 后台子进程不能占住 stdout 管道让 PI 永远「执行中」✓"""
    import os as _os
    import time as _time
    command = ('start /b cmd /c "ping -n 4 127.0.0.1 > nul" & echo Launched'
               if _os.name == 'nt' else 'sleep 2 & echo Launched')
    started = _time.time()
    out = agent.run_tool('run_command', {'command': command, 'timeout': 2},
                         str(tmp_path), {'output': 0})
    elapsed = _time.time() - started
    assert 'Launched' in out
    assert elapsed < 3.0, elapsed


def test_run_command_timeout_kills_tree_and_returns(tmp_path):
    import sys as _sys
    import time as _time
    command = f'"{_sys.executable}" -c "import time; time.sleep(20)"'
    started = _time.time()
    out = agent.run_tool('run_command', {'command': command, 'timeout': 1},
                         str(tmp_path), {'output': 0})
    elapsed = _time.time() - started
    assert '命令超时' in out
    assert elapsed < 5.0, elapsed
