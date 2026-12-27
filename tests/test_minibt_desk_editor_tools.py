# coding: utf-8
"""v1.3.7：编辑器增强（分屏 / 断点调试 / 终端 / REPL / 片段 / 重命名）。

用户 2026-11-08 要求「按性价比把编辑器能改的都加上」，并明确：
**未保存提醒只在「关标签 / 关 desk」时出现，切换页面 / 切换标签不提醒** ✓
"""
from __future__ import annotations

from desk_source import legacy_app_source

import json
import os
import tempfile
import time

import pytest

from minibt.desk import local_data, personal, user_prefs

ROOT = __import__('pathlib').Path(__file__).resolve().parents[1]
JSLIB = ROOT / 'jslib' / 'src'


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 's.json'))
    yield


def _read(rel: str) -> str:
    return (JSLIB / rel).read_text(encoding='utf-8')


# ------------------------------------------------------------ ① 片段库
def test_snippets_cover_the_useful_cases():
    # 片段是纯前端常量 → 直接对 TS 源断言（不依赖 JS 运行时 ✓）
    text = _read('desk/editor-snippets.ts')
    for key in ('strategy', 'indicator-class', 'indicator-func', 'orders',
                'risk', 'optimize', 'backtest', 'vp', 'live', 'stock',
                'plotinfo', 'test'):
        assert f"key: '{key}'" in text, key
    assert 'export function indentSnippet' in text
    assert 'class MyStrategy(Strategy)' in text
    assert 'class MyIndicator(BtIndicator)' in text


# ------------------------------------------------------------ ② 分屏 / 未保存
def test_editor_panel_has_split_and_unsaved_guard():
    panel = _read('desk/editor-panel.ts')
    assert '_toggleSplit' in panel
    assert 'desk-editor-pane-b' in panel
    assert 'panePath' in panel
    # 未保存提醒：beforeunload（关窗口）+ 关标签 confirm；**切页面不提醒** ✓
    assert "window.addEventListener('beforeunload'" in panel
    assert 'unsavedFiles' in panel
    assert 'editor_dirty' in panel
    # 切文件（_activate）里不能出现「未保存」确认（用户明确要求 ✗）
    activate = panel[panel.index('private _activate('):]
    activate = activate[:activate.index('private _closeTab(')]
    assert 'confirm(' not in activate


def test_close_tab_still_confirms_unsaved():
    panel = _read('desk/editor-panel.ts')
    body = panel[panel.index('private _closeTab('):]
    body = body[:body.index('private _onChange(')]
    assert 'window.confirm(' in body
    assert '还没保存' in body


def test_backend_tracks_dirty_files():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk._on_editor_dirty({'files': ['a.py', 'b.py']})
    assert desk.dirty_files() == ['a.py', 'b.py']
    desk._on_editor_dirty({'files': []})
    assert desk.dirty_files() == []


def test_qt_window_asks_before_close_when_dirty():
    window = (ROOT / 'minibt' / 'desk' / 'app_window.py').read_text(
        encoding='utf-8')
    assert '_install_close_guard' in window
    assert 'QEvent.Type.Close' in window
    assert 'dirty_files' in window


# ------------------------------------------------------------ ③ 断点调试
def _write_script(text: str) -> str:
    path = os.path.join(tempfile.gettempdir(),
                        f'minibt_dbg_{abs(hash(text)) % 100000}.py')
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)
    return path


class _Desk:
    def __init__(self) -> None:
        self.patches = []

    def push(self, patch) -> None:
        self.patches.append(patch)

    def push_log(self, text, level='info') -> None:
        pass


def test_debugger_pauses_and_evaluates():
    from minibt.desk.debugger import DebugSession

    path = _write_script('total = 0\nfor i in range(2):\n'
                         '    total += i\nprint(total)\n')
    desk = _Desk()
    session = DebugSession(desk, path, [2], cwd=os.path.dirname(path))
    session.start()
    try:
        for _ in range(150):
            time.sleep(0.1)
            if any(p.get('status') == 'paused' for p in desk.patches):
                break
        paused = [p for p in desk.patches if p.get('status') == 'paused']
        assert paused, '命中断点应该暂停'
        assert paused[0]['line'] == 2          # `total += i`（0 基行号）
        assert 'total' in paused[0]['locals']
        assert paused[0]['stack'], '要有调用栈'
        session.command('eval', 'i')
        time.sleep(1.0)
        values = [p for p in desk.patches if p.get('status') == 'eval']
        assert values and values[-1]['value'] == '0'
        session.command('stop')
    finally:
        session.stop()


def test_debugger_reports_script_errors():
    from minibt.desk.debugger import DebugSession

    path = _write_script('raise RuntimeError("调试里的报错")\n')
    desk = _Desk()
    session = DebugSession(desk, path, [], cwd=os.path.dirname(path))
    session.start()
    try:
        for _ in range(150):
            time.sleep(0.1)
            if any(p.get('status') in ('error', 'finished') for p in desk.patches):
                break
        errors = [p for p in desk.patches if p.get('status') == 'error']
        assert errors, '脚本报错要推给前端'
        assert 'RuntimeError' in str(errors[-1].get('error'))
    finally:
        session.stop()


def test_desk_debug_commands_registered():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk._on_debug_breakpoints({'path': 'x.py', 'lines': ['3', 'bad', 8]})
    assert getattr(desk, '_breakpoints', {})[os.path.abspath('x.py')] == [3, 8]
    # 没有会话时发命令不能崩 ✓
    desk._on_debug_cmd({'action': 'continue'})
    desk._on_debug_stop({})


# ------------------------------------------------------------ ④ 终端（替代 AI 面板）
def test_terminal_runs_commands_and_streams_output():
    """终端 = shell 子进程 + 流式输出（AI 对话也在这里启动 ✓）"""
    from minibt.desk.terminal import TerminalSession

    class _Desk:
        def __init__(self) -> None:
            self.lines = []

        def push(self, patch) -> None:
            if patch.get('type') == 'terminal_output':
                self.lines.append(str(patch.get('text') or ''))

    desk = _Desk()
    session = TerminalSession(desk, str(ROOT))
    session.start()
    try:
        assert session.alive()
        session.write('echo minibt-terminal')
        for _ in range(100):
            time.sleep(0.1)
            if any('minibt-terminal' in row for row in desk.lines):
                break
        assert any('minibt-terminal' in row for row in desk.lines), desk.lines
        session.write('python -c "print(6*7)"')
        for _ in range(150):
            time.sleep(0.1)
            if any(row.strip().endswith('42') for row in desk.lines):
                break
        assert any(row.strip().endswith('42') for row in desk.lines), desk.lines
    finally:
        session.stop()


def test_desk_terminal_commands_registered():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    for cmd in ('terminal_open', 'terminal_input', 'terminal_signal',
                'terminal_restart', 'terminal_close', 'terminal_system'):
        assert f"'{cmd}': self._on_{cmd}" in legacy_app_source()
    desk._on_terminal_open({})
    for _ in range(60):
        time.sleep(0.1)
        if getattr(desk, '_terminal_session', None) is not None:
            break
    desk._on_terminal_input({'text': 'echo hi'})
    time.sleep(0.8)
    desk._on_terminal_close({})
    assert getattr(desk, '_terminal_session', None) is None


def test_editor_hooks_pi_sidebar():
    """编辑器「PI」入口：会话列表 + 会话标签（不再有独立 AI 页 ✓）"""
    panel = _read('desk/editor-panel.ts')
    assert 'openPiSidebar' in panel
    assert "'PI'" in panel
    app = legacy_app_source()
    assert "'pi_sessions': self._on_pi_sessions" in app
    assert "'ai_context': self._on_ai_context" in app


def test_repl_keeps_namespace_and_prints_value():
    from minibt.desk.repl import ReplSession

    session = ReplSession(str(ROOT))
    try:
        assert session.run('1 + 1')['output'].strip() == '2'
        session.run('x = 5')
        assert session.run('x * 2')['output'].strip() == '10'
        out = session.run('import minibt\nminibt.__version__')['output']
        # 版本号跟着包升（1.3.x → 1.4.x …）→ 断言"是包自己的版本"，别写死 1.3 ✓
        import minibt as _minibt
        assert _minibt.__version__ in out
        bad = session.run('raise ValueError("boom")')
        assert 'ValueError' in bad['output']
        assert 'File "<string>"' not in bad['output'], '内部帧要滤掉 ✓'
    finally:
        session.stop()


# ------------------------------------------------------------ ⑥ 其它前端钩子
def test_editor_bundle_has_rename_references_breakpoint_font():
    bundle = _read('desk/editor-bundle.ts')
    for key in ('setBreakpoints', 'setFontSize', 'renameSymbol',
                'findReferences', 'getSelectionRange', 'replaceSelection'):
        assert key in bundle, key
    assert 'cm-bp-gutter' in bundle


def test_editor_panel_wires_new_commands():
    panel = _read('desk/editor-panel.ts')
    for cmd in ('debug_start', 'debug_cmd', 'debug_breakpoints',
                'terminal_open', 'terminal_input', 'repl_eval',
                'editor_format_range'):
        assert cmd in panel, cmd
    assert 'SNIPPETS' in panel
    assert '_insertSnippet' in panel


def test_diff_feature_is_gone():
    """「对比」功能已删除（用户：没什么用处 ✓）"""
    panel = _read('desk/editor-panel.ts')
    assert "'editor_diff'" not in panel and 'editor_diff' not in panel
    assert '打开对比' not in panel
    app = legacy_app_source()
    assert '_on_editor_diff' not in app


def test_format_range_dedents_and_reindents():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk._on_editor_format_range({
        'path': 'demo.py', 'text': '    x=1\n    y =2\n', 'indent': '    ',
    })
    patches = [json.loads(script[len('window.__desk.applyPatch('):-2])
               for script in desk.sent if script.startswith('window.__desk')]
    rows = [p for p in patches if p.get('type') == 'editor_formatted_range']
    assert rows, '选区格式化要有回包'
    text = rows[0]['text']
    assert text.startswith('    x = 1'), text
    assert '\n    y = 2' in text

# ------------------------------------------------------------ 图表翻页（‹ ›）
def test_image_siblings_supports_page_turn(tmp_path):
    """用户 2026-11：图表页左右箭头 → 翻**同目录所有图片**（自然序 ✓）"""
    png = b'\x89PNG\r\n\x1a\n' + b'0' * 24
    for name in ('10.png', '2.png', '1.png', '1.jpg', 'note.txt'):
        (tmp_path / name).write_bytes(png)
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'sub' / '9.png').write_bytes(png)      # 子目录不算 ✓

    result = personal.read_image(str(tmp_path / '2.png'))
    assert result['ok'] and result['kind'] == 'image'
    names = [item['name'] for item in result['siblings']]
    assert names == ['1.jpg', '1.png', '2.png', '10.png']   # 自然序（2 在 10 前）
    assert result['index'] == 2
    assert all(item['path'].endswith(item['name'])
               for item in result['siblings'])

    # 走 read_file（前端「打开」用的入口）也要带上名单 ✓
    opened = personal.read_file(str(tmp_path / '10.png'))
    assert opened['ok'] and len(opened['siblings']) == 4
    assert opened['index'] == 3

    # 只有一张图的目录 → 名单就 1 条（前端会隐藏箭头 ✓）
    only = tmp_path / 'solo'
    only.mkdir()
    (only / 'a.png').write_bytes(png)
    single = personal.read_image(str(only / 'a.png'))
    assert len(single['siblings']) == 1 and single['index'] == 0


def test_editor_panel_image_preview_has_page_arrows():
    """图表 / 图片预览：左右各一个箭头 + ← → 键 + 「3 / 12」计数 ✓"""
    panel = _read('desk/editor-panel.ts')
    assert 'desk-editor-image-nav prev' in panel
    assert 'desk-editor-image-nav next' in panel
    assert 'private stepImage' in panel
    assert 'stepImage(-1)' in panel and 'stepImage(1)' in panel
    assert 'this.imageList' in panel and 'this.imageAt' in panel
    # 键盘：← → 翻页 / Esc 关闭（捕获阶段，抢在 CodeMirror 前面 ✓）
    assert 'ArrowLeft' in panel and 'ArrowRight' in panel
    assert "document.addEventListener('keydown', this.imageKeys, true)" in panel
    # 张数计数 + 只有一张时隐藏箭头 ✓
    assert 'desk-editor-image-count' in panel
    assert 'hidden = !many' in panel
    # 翻页是让后端重新读那张图（复用同一条 editor_open 链路 ✓）
    assert "this.options.onCommand('editor_open', { path: target.path })" \
        in panel
    # setFile 要把 siblings / index 传进预览 ✓
    assert 'siblings:' in panel and 'index:' in panel
    # 打开文本文件时先收起预览（不然浮层盖住编辑器 ✗）
    assert 'this.hideImagePreview();' in panel

# -------------------------------------------------- 终端 cwd 跟随（cd 之后目录要变）
def test_terminal_drain_extracts_cmd_prompt_as_cwd():
    """cmd 的提示符 `C:\\path>` = 真实 cwd（用户 2026-11 ✓）

    提示符**没有换行**（会和输出粘成一行）→ 必须按字节流读、把尾巴抽出来。
    """
    from minibt.desk.terminal import TerminalSession

    class _Desk:
        def __init__(self) -> None:
            self.pushes: list[dict] = []

        def push(self, patch) -> None:
            self.pushes.append(patch)

    desk = _Desk()
    session = TerminalSession(desk, 'C:\\a\\b\\tradingview')
    # 提示符单独一段（没换行）→ 认出来 + 当 cwd ✓
    rest = session._drain('C:\\a\\b\\pylightcharts>')
    assert rest == '', rest
    assert session.cwd == 'C:\\a\\b\\pylightcharts'
    cwds = [p['cwd'] for p in desk.pushes if p.get('type') == 'terminal_cwd']
    assert cwds == ['C:\\a\\b\\pylightcharts']

    # 输出 + 提示符粘在一起 → 输出照样推出去，提示符当 cwd ✓
    desk.pushes.clear()
    session._drain('hello\r\nC:\\a\\b\\tradingview>')
    texts = [p.get('text') for p in desk.pushes
             if p.get('type') == 'terminal_output']
    assert 'hello' in texts
    assert session.cwd == 'C:\\a\\b\\tradingview'

    # 两个提示符粘一起（cmd 常见）→ 只认最后一个 ✓
    session._drain('C:\\x>C:\\a\\b\\tradingview>C:\\a\\b\\pylightcharts>')
    assert session.cwd == 'C:\\a\\b\\pylightcharts'

    # 普通输出里带 `>` 但不像提示符 → 不许乱改 cwd ✗
    before = session.cwd
    session._drain('a > b\r\n')
    assert session.cwd == before


def test_terminal_cd_updates_cwd_in_real_shell():
    """真开一个 cmd：`cd ..` 之后 cwd 必须**马上**跟着变（用户截图那个 bug ✓）"""
    import pytest

    if os.name != 'nt':
        pytest.skip('Windows 专属（cmd 提示符）')
    from minibt.desk.terminal import TerminalSession

    class _Desk:
        def __init__(self) -> None:
            self.pushes: list[dict] = []

        def push(self, patch) -> None:
            self.pushes.append(patch)

    root = str(ROOT)
    desk = _Desk()
    session = TerminalSession(desk, os.path.join(root, 'tradingview'))
    session.start()
    try:
        for _ in range(80):
            time.sleep(0.1)
            if session.cwd.lower().endswith('tradingview'):
                break
        session.write('cd ..')
        for _ in range(80):
            time.sleep(0.1)
            if session.cwd.lower().rstrip('\\/') == root.lower():
                break
        assert session.cwd.lower().rstrip('\\/') == root.lower(), session.cwd
        pushed = [p['cwd'] for p in desk.pushes
                  if p.get('type') == 'terminal_cwd']
        assert pushed and pushed[-1].lower().rstrip('\\/') == root.lower()
        # 「终端输出」里不该再出现那行 `C:\\...>` 陈年提示符（就是它骗了用户 ✓）
        texts = [str(p.get('text') or '') for p in desk.pushes
                 if p.get('type') == 'terminal_output']
        assert not any(row.strip().startswith(root) and row.strip().endswith('>')
                       for row in texts), texts
    finally:
        session.stop(quiet=True)


def test_editor_panel_follows_real_cwd():
    """前端：接 `terminal_cwd` + 重开控制台不再把目录重置回去 ✓"""
    panel = _read('desk/editor-panel.ts')
    assert 'setTerminalCwd(cwd: string)' in panel
    assert 'private terminalLive' in panel
    # 终端已经在跑 → 不许拿 activeDir 覆盖 cwd
    assert 'if (!this.terminalLive || !this.terminalCwd)' in panel
    # `cd ..` 本地估算也要靠谱（绝对/相对/多个 `..` / /d / 引号 ✓）
    body = panel[panel.index('private _trackCd('):]
    body = body[:body.index('private _syncTerminalPrompt(')]
    assert '/^\\/d\\s+/i' in body            # cd /d C:\x
    assert 'parts.pop()' in body              # cd .. / cd ../..
    assert "segment === '..'" in body         # 多段 .. 也要处理
    assert '[&|;<>]' in body                  # `cd x && y` 不瞎猜
    app = _read('desk/app.ts')
    assert "patch.type === 'terminal_cwd'" in app
    assert 'setTerminalCwd?: (cwd: string) => void;' in app

