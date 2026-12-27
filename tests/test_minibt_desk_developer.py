"""D4 开发者工程化：草稿恢复 / 外部修改冲突 / 模板 / attach / 脱敏 ✓"""

from __future__ import annotations
from desk_source import legacy_editor_source

import importlib
import json
import os
import time

import pytest

from minibt.desk import developer


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_DRAFTS', str(tmp_path / 'drafts'))
    return tmp_path


def test_draft_store_roundtrip(isolated):
    target = str(isolated / 'demo.py')
    meta = developer.save_draft(target, 'x = 1\n', base_mtime=1.0)
    assert meta and meta['path'] == os.path.abspath(target)
    assert meta['size'] == 6 and 'text' not in meta
    record = developer.get_draft(target)
    assert record and record['text'] == 'x = 1\n'
    items = developer.list_drafts()
    assert len(items) == 1 and items[0]['preview'] == 'x = 1'
    # 空文本 → 删除草稿
    assert developer.save_draft(target, '   ') is None
    assert developer.get_draft(target) is None
    # 多条草稿按更新时间排序；删除 / 清空
    developer.save_draft(str(isolated / 'a.py'), 'a\n')
    developer.save_draft(str(isolated / 'b.py'), 'b\n')
    assert len(developer.list_drafts()) == 2
    assert developer.delete_draft(str(isolated / 'a.py')) is True
    assert len(developer.list_drafts()) == 1
    assert developer.clear_drafts() == 1
    assert developer.list_drafts() == []


def test_prune_drafts_keeps_latest(isolated):
    for index in range(5):
        developer.save_draft(str(isolated / f'f{index}.py'), f'v={index}\n')
    removed = developer.prune_drafts(max_age_days=30, keep=2)
    assert removed == 3
    assert len(developer.list_drafts()) == 2


def test_conflict_check_detects_external_change(isolated):
    target = isolated / 'mod.py'
    target.write_text('old\n', encoding='utf-8')
    base = float(os.path.getmtime(str(target)))
    # 没改 → 不冲突
    assert developer.conflict_check(str(target), base, 'new\n') is None
    # 外部改了内容 / mtime → 冲突，且内容相同不算冲突
    target.write_text('disk-new\n', encoding='utf-8')
    future = time.time() + 5
    os.utime(str(target), (future, future))
    conflict = developer.conflict_check(str(target), base, 'mine\n')
    assert conflict and conflict['conflict'] is True
    assert conflict['disk_text'] == 'disk-new\n'
    assert developer.conflict_check(str(target), base, 'disk-new\n') is None
    # 没传 base_mtime 保持旧行为
    assert developer.conflict_check(str(target), 0, 'mine\n') is None
    # 新文件不冲突
    assert developer.conflict_check(str(isolated / 'new.py'), base,
                                    'mine\n') is None


def test_templates_and_personal_create_file(tmp_path, monkeypatch):
    from minibt.desk import personal

    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'config.json'))
    monkeypatch.setattr(personal, '_MODULE_CACHE', {})
    monkeypatch.setattr(personal, '_BROKEN_FILES', set())
    personal._SCAN_CACHE.clear()

    catalog = developer.templates()
    ids = {item['id'] for item in catalog}
    assert {'indicator:rsi', 'indicator:boll',
            'strategy:dual_ma', 'strategy:breakout'} <= ids
    assert {item['id'] for item in developer.templates('strategy')} == {
        'strategy:dual_ma', 'strategy:breakout'}

    rsi = personal.create_file('indicator', 'my_rsi', template='indicator:rsi')
    assert rsi['ok'] and 'def my_rsi(' in rsi['text']
    assert 'rsi' in rsi['text'].lower()
    boll = personal.create_file('indicator', 'my_boll',
                                template='indicator:boll')
    assert boll['ok'] and 'def my_boll(' in boll['text']
    brk = personal.create_file('strategy', 'my_brk',
                               template='strategy:breakout')
    assert brk['ok'] and 'class my_brk(Strategy)' in brk['text']
    # 未知模板回到默认模板
    default = personal.create_file('indicator', 'my_ma')
    assert default['ok'] and 'BtIndicator' in default['text']
    # 重名保护
    again = personal.create_file('indicator', 'my_rsi', template='indicator:rsi')
    assert not again['ok'] and again.get('exists')


def test_personal_reload_path(tmp_path, monkeypatch):
    from minibt.desk import personal

    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'config.json'))
    monkeypatch.setattr(personal, '_MODULE_CACHE', {})
    monkeypatch.setattr(personal, '_BROKEN_FILES', set())
    personal._SCAN_CACHE.clear()
    created = personal.create_file('indicator', 'hot_demo')
    assert created['ok']
    path = created['path']
    # 构造缓存条目（路径 / 任意 mtime）
    personal._MODULE_CACHE[(os.path.abspath(path), 1.0)] = object()
    personal._BROKEN_FILES.add((path, 1.0))
    result = personal.reload_path(path)
    assert result['ok'] and result['cleared'] == 1
    assert result['kind'] == 'indicator'
    assert any(entry.get('name') == 'hot_demo'
               or entry.get('label') == 'hot_demo'
               for entry in result['entries'])
    # 旧 mtime 的缓存条目已被清掉（新扫描会缓存当前 mtime）✓
    assert (os.path.abspath(path), 1.0) not in personal._MODULE_CACHE


def test_attach_config_merges_launch_json(tmp_path):
    root = tmp_path / 'ws'
    root.mkdir()
    vscode = root / '.vscode'
    vscode.mkdir()
    (vscode / 'launch.json').write_text(json.dumps({
        'version': '0.2.0',
        'configurations': [{'name': 'existing', 'type': 'python',
                            'request': 'launch'}],
    }), encoding='utf-8')
    result = developer.attach_config(str(root), port=5679)
    assert result['ok'] and result['path'].endswith('launch.json')
    saved = json.loads((vscode / 'launch.json').read_text(encoding='utf-8'))
    names = [item['name'] for item in saved['configurations']]
    assert 'existing' in names and 'minibt desk: attach' in names
    attach = next(item for item in saved['configurations']
                  if item['name'] == 'minibt desk: attach')
    assert attach['request'] == 'attach' and attach['type'] == 'debugpy'
    assert attach['connect']['port'] == 5679
    assert attach['pathMappings'][0]['localRoot'] == str(root)
    # 再生成一次：按 name 替换，不重复
    again = developer.attach_config(str(root), port=5680)
    assert again['ok']
    saved = json.loads((vscode / 'launch.json').read_text(encoding='utf-8'))
    assert len([item for item in saved['configurations']
                if item['name'] == 'minibt desk: attach']) == 1
    # 坏 JSON / 不存在目录
    (vscode / 'launch.json').write_text('{bad', encoding='utf-8')
    assert not developer.attach_config(str(root))['ok']
    assert not developer.attach_config(str(tmp_path / 'missing'))['ok']


def test_redact_text_masks_secrets():
    raw = ('Authorization: Bearer abcdef123456\n'
           'api_key=sk-1234567890abcdef\n'
           '{"token": "ghp_1234567890abcdef", "password": "hunter2"}\n'
           'normal line risk-free 1.2.3')
    redacted, hits = developer.redact_text(raw)
    assert hits >= 4
    assert 'abcdef123456' not in redacted
    assert 'sk-1234567890abcdef' not in redacted
    assert 'ghp_1234567890abcdef' not in redacted
    assert 'hunter2' not in redacted
    assert 'normal line risk-free 1.2.3' in redacted
    assert '***' in redacted


def test_desk_developer_handlers(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_DRAFTS', str(tmp_path / 'drafts'))
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk import user_prefs
    importlib.reload(user_prefs)
    from minibt.desk import checkpoints, personal
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    original_push_log = desk.push_log
    desk.push_log = lambda *a, **k: None

    # 草稿 API
    desk._on_editor_drafts({'action': 'save', 'path': 'demo.py',
                            'text': 'x = 1\n', 'base_mtime': 1.0})
    desk._on_editor_drafts({'action': 'list'})
    listed = [p for p in pushes if p.get('type') == 'editor_drafts'
              and p.get('action') == 'list']
    assert listed and listed[-1]['items'][0]['name'] == 'demo.py'
    desk._on_editor_drafts({'action': 'get', 'path': 'demo.py'})
    got = [p for p in pushes if p.get('type') == 'editor_drafts'
           and p.get('action') == 'get'][-1]
    assert got['item']['text'] == 'x = 1\n'
    desk._on_editor_drafts({'action': 'delete', 'path': 'demo.py'})
    assert developer.get_draft('demo.py') is None

    # 打开文件附带草稿
    target = tmp_path / 'note.txt'
    target.write_text('disk\n', encoding='utf-8')
    personal.remember_opened(str(target))
    developer.save_draft(str(target), 'draft\n', base_mtime=0.0)
    pushes.clear()
    desk._on_editor_open({'path': str(target)})
    opened = [p for p in pushes if p.get('type') == 'editor_file'][-1]
    assert opened['file']['draft']['text'] == 'draft\n'

    # 保存冲突：不写盘，返回 editor_conflict；force 覆盖并删除草稿
    base = float(os.path.getmtime(str(target)))
    target.write_text('external\n', encoding='utf-8')
    future = time.time() + 5
    os.utime(str(target), (future, future))
    pushes.clear()
    desk._on_editor_save({'path': str(target), 'text': 'mine\n',
                          'base_mtime': base})
    assert any(p.get('type') == 'editor_conflict' for p in pushes)
    assert target.read_text(encoding='utf-8') == 'external\n'
    pushes.clear()
    desk._on_editor_save({'path': str(target), 'text': 'mine\n',
                          'base_mtime': base, 'force': True})
    assert any(p.get('type') == 'editor_saved' for p in pushes)
    assert target.read_text(encoding='utf-8') == 'mine\n'
    assert developer.get_draft(str(target)) is None
    assert checkpoints.list_checkpoints(path=str(target))

    # dev_tool：模板 / attach / reload
    pushes.clear()
    desk._on_dev_tool({'action': 'templates', 'kind': 'strategy'})
    templates = [p for p in pushes if p.get('type') == 'dev_tool'][-1]
    assert all(item['kind'] == 'strategy'
               for item in templates['items'])
    pushes.clear()
    desk._on_dev_tool({'action': 'attach_config',
                       'root': str(tmp_path / 'ws'), 'port': 5680})
    (tmp_path / 'ws').mkdir(exist_ok=True)
    pushes.clear()
    desk._on_dev_tool({'action': 'attach_config',
                       'root': str(tmp_path / 'ws'), 'port': 5680})
    attached = [p for p in pushes if p.get('type') == 'dev_tool'][-1]
    assert attached['ok'] and attached['action'] == 'attach_config'

    # 日志脱敏
    desk.push_log = original_push_log
    pushes.clear()
    desk.push_log('token=sk-1234567890abcdef', 'info')
    log_patch = [p for p in pushes if p.get('type') == 'log'][-1]
    assert 'sk-1234567890abcdef' not in log_patch['text']


def test_frontend_developer_wiring():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    panel = legacy_editor_source()
    app = (root / 'jslib/src/desk/app.ts').read_text(encoding='utf-8')
    css = (root / 'jslib/src/desk/desk.css').read_text(encoding='utf-8')
    for token in ('editor_drafts', 'editor_conflict', 'dev_tool',
                  '_scheduleDraft', 'setDrafts(', 'applyConflict(',
                  'setDevTool(', '_showDraftBanner', 'base_mtime',
                  '保留我的（覆盖）', '使用磁盘版本', '恢复中心',
                  'VS Code 调试 attach'):
        assert token in panel, token
    for token in ("case 'editor_drafts':", "case 'editor_conflict':",
                  "case 'dev_tool':", 'panel.setDrafts?.',
                  'panel.applyConflict?.', 'panel.setDevTool?.'):
        assert token in app, token
    assert '.desk-diff-banner.conflict' in css
    assert '.desk-diff-banner.draft' in css
    personal = (root / 'minibt/desk/personal.py').read_text(encoding='utf-8')
    assert 'def reload_path(' in personal
    assert 'template_source' in personal
