# coding: utf-8
"""PI 会话「保存 / 导入」（跨电脑搬会话）的行为测试

用户 2026-12-25：办公室和家里的 AI 对话想互相同步 ——
① 单个会话 → 单文件；② 全部会话 → 一个目录；③ 反过来导入（文件 / 目录）；
④ ⟳ 刷新按钮里的菜单要真的能用（刷新当前会话 / 刷新列表 / 上面这些）。
"""
from __future__ import annotations

import json
import os
import pathlib

import pytest

from minibt.desk import agent

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / 'jslib' / 'src' / rel).read_text(encoding='utf-8')


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    return tmp_path / 'sessions'


def _make(sid: str, title: str, cwd: str, updated: float,
          text: str = '你好') -> dict:
    session = {
        'id': sid, 'title': title, 'name': title, 'cwd': cwd,
        'created': updated - 10, 'updated': updated,
        'messages': [{'role': 'user', 'content': text},
                     {'role': 'assistant', 'content': '收到'}],
    }
    agent._write_session_raw(session)
    return session


# ---------------------------------------------------------------- ① 单文件
def test_export_single_session_to_file(store, tmp_path):
    """一个会话 → 一个 .json 文件（消息一条不少，updated 不动 ✓）"""
    _make('s1', '办公室的会话', 'C:/work', 1000.0)
    target = tmp_path / 'out' / '我的会话.json'
    result = agent.export_session_to_file('s1', str(target))
    assert result['ok'] is True
    assert result['id'] == 's1' and result['count'] == 2
    data = json.loads(target.read_text(encoding='utf-8'))
    assert data['id'] == 's1' and data['title'] == '办公室的会话'
    assert [m['role'] for m in data['messages']] == ['user', 'assistant']
    assert data['updated'] == 1000.0


def test_export_missing_session_reports_error(store, tmp_path):
    out = agent.export_session_to_file('nope', str(tmp_path / 'x.json'))
    assert out['ok'] is False and '不存在' in str(out.get('error'))
    assert not (tmp_path / 'x.json').exists()


def test_export_into_directory_uses_title_and_id(store, tmp_path):
    _make('s2', 'a/b:c 的会话', 'C:/work', 1.0)
    folder = tmp_path / 'dump'
    folder.mkdir()
    out = agent.export_session_to_file('s2', str(folder))
    assert out['ok'] is True
    name = os.path.basename(out['path'])
    assert name.endswith('_s2.json') and '/' not in name and ':' not in name
    assert os.path.isfile(out['path'])


# ---------------------------------------------------------------- ② 全部 → 目录
def test_export_all_then_import_dir_round_trip(store, tmp_path, monkeypatch):
    """全部会话导出成一个目录 → 换台机器整目录导入 → 内容一致 ✓"""
    _make('a1', '会话一', 'C:/work', 500.0)
    _make('a2', '会话二', 'C:/other', 900.0)
    dump = tmp_path / 'dump'
    out = agent.export_sessions_to_dir(str(dump))
    assert out['ok'] is True and out['count'] == 2
    assert sorted(os.listdir(dump)) == sorted(
        os.path.basename(item['path']) for item in out['files'])

    # 「另一台电脑」= 全新的会话目录
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'home'))
    back = agent.import_sessions_from_dir(str(dump))
    assert back['ok'] is True and back['count'] == 2
    assert sorted(row['id'] for row in back['imported']) == ['a1', 'a2']
    session = agent.load_session('a2')
    assert session['title'] == '会话二'
    assert [m['role'] for m in session['messages']] == ['user', 'assistant']
    # ★ updated 要保留（否则会话列表顺序被打乱 ✗）
    assert session['updated'] == 900.0


def test_export_all_honours_ids_filter(store, tmp_path):
    _make('b1', '一', 'C:/work', 1.0)
    _make('b2', '二', 'C:/work', 2.0)
    dump = tmp_path / 'only'
    out = agent.export_sessions_to_dir(str(dump), ids=['b2'])
    assert out['ok'] is True and out['count'] == 1
    assert out['files'][0]['id'] == 'b2'


# ---------------------------------------------------------------- ③ 导入
def test_import_single_file_keeps_id(store, tmp_path, monkeypatch):
    _make('c1', '导出源', 'C:/work', 300.0)
    target = tmp_path / 'c1.json'
    agent.export_session_to_file('c1', str(target))
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'home'))
    out = agent.import_session_file(str(target))
    assert out['ok'] is True and out['status'] == 'imported'
    assert out['id'] == 'c1'
    assert agent.load_session('c1')['title'] == '导出源'


def test_import_skips_when_local_copy_is_newer(store, tmp_path, monkeypatch):
    """同 id：本地那份更新 → 跳过（不覆盖用户在本机的新对话 ✓）"""
    _make('c2', '本机新版', 'C:/work', 2000.0, text='本机')
    dump = tmp_path / 'dump'
    agent.export_sessions_to_dir(str(dump))
    # 造一个「更旧」的同 id 文件
    old = json.loads(open(os.path.join(str(dump), os.listdir(dump)[0]),
                          encoding='utf-8').read())
    old['updated'] = 100.0
    old['title'] = '旧版'
    stale = tmp_path / 'stale.json'
    stale.write_text(json.dumps(old, ensure_ascii=False), encoding='utf-8')
    out = agent.import_session_file(str(stale))
    assert out['ok'] is True and out['status'] == 'skipped'
    assert agent.load_session('c2')['title'] == '本机新版'


def test_import_overwrites_when_incoming_is_newer(store, tmp_path):
    """同 id：导入的更新 → 覆盖（换电脑同步就是这条 ✓）"""
    _make('c3', '本机旧版', 'C:/work', 100.0)
    newer = {'id': 'c3', 'title': '办公室新版', 'cwd': 'C:/work',
             'created': 1.0, 'updated': 5000.0,
             'messages': [{'role': 'user', 'content': '新消息'}]}
    path = tmp_path / 'newer.json'
    path.write_text(json.dumps(newer, ensure_ascii=False), encoding='utf-8')
    out = agent.import_session_file(str(path))
    assert out['ok'] is True and out['status'] == 'overwritten'
    assert agent.load_session('c3')['title'] == '办公室新版'


def test_import_force_flags(store, tmp_path):
    _make('c4', '本机', 'C:/work', 9000.0)
    data = {'id': 'c4', 'title': '强制', 'cwd': 'C:/work', 'updated': 1.0,
            'messages': []}
    path = tmp_path / 'force.json'
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    assert agent.import_session_file(str(path), overwrite=False)['status'] \
        == 'skipped'
    assert agent.import_session_file(str(path), overwrite=True)['status'] \
        == 'overwritten'
    assert agent.load_session('c4')['title'] == '强制'


def test_import_dir_collects_errors_without_aborting(store, tmp_path,
                                                     monkeypatch):
    _make('d1', '好的', 'C:/work', 10.0)
    dump = tmp_path / 'mix'
    agent.export_sessions_to_dir(str(dump))
    (dump / 'broken.json').write_text('{not json', encoding='utf-8')
    (dump / 'readme.txt').write_text('x', encoding='utf-8')
    # 换到「另一台电脑」再导：本机没有这些会话 → 不会被判成同 id 跳过 ✓
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'home'))
    broken = agent.import_sessions_from_dir(str(dump))
    assert broken['ok'] is True and broken['count'] == 1
    assert len(broken['errors']) == 1
    assert 'broken.json' in broken['errors'][0]


def test_import_assigns_id_when_missing(store, tmp_path):
    path = tmp_path / 'noid.json'
    path.write_text(json.dumps({'title': '没 id', 'messages': []}),
                    encoding='utf-8')
    out = agent.import_session_file(str(path))
    assert out['ok'] is True and out['id']
    assert agent.load_session(out['id'])['title'] == '没 id'


def test_import_pi_jsonl_file(store, monkeypatch):
    """pi 的 `.jsonl` 也能当「单个会话 file」导进来 ✓"""
    from minibt.desk import pi
    folder = ROOT.parent  # 不用真实目录；写个 tmp 文件
    del folder
    lines = [json.dumps({'type': 'session', 'id': 'pisess1',
                         'cwd': 'C:/pi', 'timestamp': 123.0}),
             json.dumps({'type': 'message', 'message': {
                 'role': 'user', 'content': 'hello pi'}})]
    import tempfile
    with tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False,
                                     encoding='utf-8') as handle:
        handle.write('\n'.join(lines))
        path = handle.name
    try:
        out = agent.import_session_file(path)
        assert out['ok'] is True and out['id'] == 'pisess1'
        session = agent.load_session('pisess1')
        assert session['source'] == 'pi'
        assert session['messages'][0]['content'] == 'hello pi'
    finally:
        os.remove(path)
        del pi


# ---------------------------------------------------------------- ④ 命令层
class _FakeDesk:
    """只带 PiCommands 需要的几个方法（不碰真窗口 / 真会话文件）"""

    def __init__(self, monkeypatch):
        from minibt.desk.commands_pi import PiCommands
        self.__class__ = type('FakeDesk', (PiCommands,), dict(self.__class__.__dict__))
        self.pushed = []
        self.logs = []
        self.dir = 'C:/work'
        self.save_target = ''
        self.pick_dir = ''
        self.items = []

    # --- desk 侧接口
    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))

    def _push_pi_sessions(self, directory=''):
        self.pushed.append({'type': 'pi_sessions', 'dir': directory})

    def _pi_sessions_payload(self, directory=''):
        return {'type': 'pi_sessions', 'items': list(self.items),
                'dir': directory or self.dir}

    def _pi_root(self):
        return 'C:/pi-root'

    def explorer_root(self):
        return self.dir

    def choose_save_file(self, title='', default_name=''):
        return self.save_target

    def choose_directory(self, title=''):
        return self.pick_dir


def _fake(monkeypatch):
    return _FakeDesk(monkeypatch)


def test_command_export_session_with_explicit_path(store, tmp_path):
    _make('e1', '导出的', 'C:/work', 1.0)
    desk = _fake(None)
    target = tmp_path / 'one.json'
    desk._on_pi_export_session({'id': 'e1', 'path': str(target)})
    assert target.is_file()
    kinds = [patch.get('type') for patch in desk.pushed]
    assert 'pi_exported' in kinds
    assert any(level == 'success' for level, _text in desk.logs)


def test_command_export_session_uses_save_dialog(store, tmp_path):
    """没给 path → 弹系统另存为框（取消 = 什么都不做 ✓）"""
    _make('e2', '另存为', 'C:/work', 1.0)
    desk = _fake(None)
    desk._on_pi_export_session({'id': 'e2'})          # 框返回空 = 取消
    assert not desk.pushed
    desk.save_target = str(tmp_path / 'picked.json')
    desk._on_pi_export_session({'id': 'e2'})
    assert (tmp_path / 'picked.json').is_file()


def test_command_export_all_falls_back_to_default_dir(store, tmp_path,
                                                      monkeypatch):
    """目录框没选 → 落到 ~/.minibt/exports/…（不失败也不逼用户输路径 ✓）"""
    _make('e3', '全部', 'C:/work', 1.0)
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.setenv('HOME', str(tmp_path))
    desk = _fake(None)
    monkeypatch.setattr(os.path, 'expanduser',
                        lambda value: str(value).replace('~', str(tmp_path)))
    desk._on_pi_export_all({})
    exported = [p for p in desk.pushed if p.get('type') == 'pi_exported']
    assert exported and exported[-1]['count'] == 1
    assert 'pi_sessions_' in exported[-1]['path']
    assert pathlib.Path(exported[-1]['path']).is_dir()


def test_command_export_all_passes_ids(store, tmp_path):
    _make('e4', '一', 'C:/work', 1.0)
    _make('e5', '二', 'C:/work', 2.0)
    desk = _fake(None)
    dump = tmp_path / 'd'
    desk._on_pi_export_all({'path': str(dump), 'ids': ['e5']})
    assert len(os.listdir(dump)) == 1


def test_command_import_dir_reports_and_refreshes(store, tmp_path, monkeypatch):
    _make('f1', '导出', 'C:/work', 1.0)
    dump = tmp_path / 'dump'
    agent.export_sessions_to_dir(str(dump))
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'home'))
    desk = _fake(None)
    desk._on_pi_import_dir({'path': str(dump)})
    assert agent.load_session('f1') is not None
    # ★ 必须推 pi_sessions（不然界面上看不出变化 ✗）
    assert any(p.get('type') == 'pi_sessions' for p in desk.pushed)
    assert any('已导入 1 个会话' in text for _lvl, text in desk.logs)


def test_command_import_session_without_path_uses_file_dialog(store, tmp_path):
    desk = _fake(None)
    desk.choose_file = lambda title='', start='': ''
    desk._on_pi_import_session({})
    assert not desk.pushed


def test_on_pi_sessions_dir_sources(store, tmp_path):
    """目录来源：payload.dir > pi_root（PI 独立页）> explorer_root ✓"""
    desk = _fake(None)
    desk.items = [{'id': 'x', 'cwd': 'C:/work'}]
    desk._on_pi_sessions({'dir': 'C:/explicit'})
    assert desk.pushed[-1] == {'type': 'pi_sessions', 'dir': 'C:/explicit'}

    desk._on_pi_sessions({'pi': True})
    assert desk.pushed[-1]['dir'] == 'C:/pi-root'

    # ★ 图表页的资源管理器：绝不能拿 pi_root 顶替（用户 2026-12-25 ✗）
    desk._on_pi_sessions({})
    assert desk.pushed[-1]['dir'] == 'C:/work'


def test_on_pi_sessions_notify_gives_feedback(store, tmp_path):
    """「刷新会话列表」要看得见结果（toast 带数量 ✓）"""
    desk = _fake(None)
    desk.items = [{'id': 'x', 'cwd': 'C:/work'},
                  {'id': 'y', 'cwd': 'C:/elsewhere'}]
    desk._on_pi_sessions({'dir': 'C:/work', 'notify': True})
    toasts = [p for p in desk.pushed if 'text' in json.dumps(p, default=str)]
    assert toasts or any('已刷新' in text for _lvl, text in desk.logs)
    assert any('共 2 个' in text and '当前目录 1 个' in text
               for _lvl, text in desk.logs)


# ---------------------------------------------------------------- ⑤ 前端
def test_refresh_menu_has_refresh_current_and_io_items():
    panel = _read('desk/pi-panel.ts')
    for token in ('刷新当前会话（重新读磁盘）', '刷新会话列表',
                  '保存当前会话（单文件）', '保存全部会话（一个目录）',
                  '导入会话（单个文件）', '导入会话（整个目录）',
                  '导入 pi 的会话（~/.pi/agent/sessions）',
                  "'pi_export_session'", "'pi_export_all'",
                  "'pi_import_session'", "'pi_import_dir'", "'pi_history'"):
        assert token in panel, token
    # 右键行也要能导出 ✓
    assert '保存为单文件…' in panel


def test_refresh_current_session_reloads_from_disk():
    panel = _read('desk/pi-panel.ts')
    start = panel.index('刷新当前会话（重新读磁盘）')
    block = panel[start:start + 600]
    assert "onCommand('pi_history'" in block


def test_sessions_list_refresh_passes_dir_and_notify():
    panel = _read('desk/pi-panel.ts')
    assert "{ dir: this.dir, notify: true }" in panel


def test_dir_filter_is_strict_and_normalised():
    """当前目录只显示 cwd **相等**的会话（空 cwd 不再泄漏到每个目录 ✓）"""
    panel = _read('desk/pi-panel.ts')
    assert "if (current && this._norm(row.cwd) !== current) return false;" \
        in panel
    assert 'private _norm(path: unknown): string' in panel
    assert "if (cwd && cwd !== current) return false;" not in panel


def test_set_project_renders_on_first_directory():
    """第一次拿到目录也要重画（以前 dir 为空时只赋值不 render ✗）"""
    panel = _read('desk/pi-panel.ts')
    start = panel.index('setProject(path: string): void')
    block = panel[start:start + 700]
    assert 'this._norm(value) !== this._norm(this.dir)' in block
    assert 'if (changed) this.render();' in block


def test_editor_panel_passes_own_root_to_pi_sessions():
    """会话列表的「当前目录」以编辑器自己的根为准 ✓"""
    panel = _read('desk/editor-panel.ts')
    assert 'this.options.onCommand(cmd, { ...base, dir: this.root });' in panel
    assert "this.piPanel?.setProject(this.root || String(patch.dir || ''));" \
        in panel


def test_backend_command_has_pi_flag_for_standalone_page():
    src = (ROOT / 'minibt' / 'desk' / 'commands_pi.py').read_text(
        encoding='utf-8')
    assert "self._pi_root() if payload.get('pi')" in src


def test_export_all_empty_ids_exports_nothing(store, tmp_path):
    """`ids=[]` = 一个都不要（不能被当成「全部」 ✗）"""
    _make('g1', '一', 'C:/work', 1.0)
    dump = tmp_path / 'none'
    out = agent.export_sessions_to_dir(str(dump), ids=[])
    assert out['ok'] is True and out['count'] == 0
    assert not os.listdir(dump)


def test_command_export_all_filters_by_current_dir(store, tmp_path):
    """「保存资源管理器下的所有会话」= 只导当前目录的会话 ✓"""
    _make('h1', '这个目录的', 'C:/work', 1.0)
    _make('h2', '别的目录的', 'C:/elsewhere', 2.0)
    desk = _fake(None)
    dump = tmp_path / 'here'
    desk._on_pi_export_all({'path': str(dump), 'dir': 'C:/work'})
    rows = [json.loads(open(os.path.join(str(dump), name),
                            encoding='utf-8').read())
            for name in os.listdir(dump)]
    assert [row['id'] for row in rows] == ['h1']


def test_refresh_menu_has_export_current_dir_item():
    panel = _read('desk/pi-panel.ts')
    assert '保存当前目录的会话（一个目录）…' in panel
    assert "onCommand('pi_export_all',\n                    { dir: this.dir })" \
        in panel
