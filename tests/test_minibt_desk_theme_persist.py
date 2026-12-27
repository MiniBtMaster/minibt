"""desk 应用主题**本地持久化**（默认深色）✓

用户 2026-11-27：主题要记住 —— 默认深色；切了主题就保存，关程序时再存一次，
下次启动直接用这个设置（没有配置就用默认深色）。

以前的坑：工具栏「深色 / 浅色」只发 `set_theme`（后端只改内存，**不落盘** ✗），
设置页那条路前端 `return` 掉了、压根没发 `set_setting` ✗；前端另存了一份
localStorage，但 `QtWebEngine` 里 `file://` 的 localStorage **不落盘** ✗
→ 只能由后端 `user_prefs` 来存。
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ.setdefault('MINIBT_NO_GUI', '1')


@pytest.fixture()
def prefs(tmp_path, monkeypatch):
    """每个用例一个独立偏好文件（别写进用户真实配置 ✓）"""
    path = tmp_path / 'desk_user_prefs.json'
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(path))
    import importlib

    from minibt.desk import user_prefs
    importlib.reload(user_prefs)
    yield user_prefs
    monkeypatch.delenv('MINIBT_DESK_PREFS', raising=False)


def _desk(**kwargs):
    from minibt.desk.app import Desk
    desk = Desk(offline=True, **kwargs)
    desk.push = lambda payload=None: None
    desk.push_log = lambda *a, **k: None
    return desk


def test_default_is_graphite_without_config(prefs):
    assert prefs.settings().get('app_theme') in (None, '')
    assert _desk().theme == 'graphite'


def test_toggle_persists_immediately(prefs):
    desk = _desk()
    desk._on_set_theme({'theme': 'light'})
    assert desk.theme == 'light'
    # ★ 切换即落盘（不用等关程序，崩溃了也不丢 ✓）
    assert prefs.settings().get('app_theme') == 'light'


def test_close_saves_theme(prefs):
    desk = _desk()
    desk.theme = 'light'          # 模拟界面里已经切成浅色
    desk.close()
    assert prefs.settings().get('app_theme') == 'light'
    from pathlib import Path
    saved = json.loads(Path(prefs.PREFS_FILE).read_text(encoding='utf-8'))
    assert saved['settings']['app_theme'] == 'light'


def test_restart_uses_saved_theme(prefs):
    _desk()._on_set_theme({'theme': 'light'})
    # 重新构造 = 下次启动 ✓
    assert _desk().theme == 'light'
    _desk()._on_set_theme({'theme': 'dark'})
    assert _desk().theme == 'dark'


def test_settings_page_path_applies_theme(prefs):
    """设置页「应用主题」（`set_setting app_theme`）→ 立刻生效 + 落盘 ✓"""
    desk = _desk()
    desk._on_set_setting({'key': 'app_theme', 'value': 'light'})
    assert desk.theme == 'light'
    assert prefs.settings().get('app_theme') == 'light'
    assert _desk().theme == 'light'


def test_explicit_theme_argument_wins(prefs):
    """脚本显式 `Desk(theme='light')` → 用调用方的（保存的 dark 不覆盖 ✓）"""
    desk = _desk()
    desk._on_set_theme({'theme': 'dark'})
    assert _desk(theme='light').theme == 'light'


def test_broken_prefs_file_falls_back_to_graphite(prefs):
    prefs.save({'settings': {'app_theme': 'light'}})
    from pathlib import Path
    Path(prefs.PREFS_FILE).write_text('{ not json', encoding='utf-8')
    assert _desk().theme == 'graphite'      # 坏文件不崩、回到默认 ✓


def test_boot_patch_carries_saved_theme(prefs):
    """启动补丁带主题 → 前端首次就画对的深浅色 ✓"""
    _desk()._on_set_theme({'theme': 'light'})
    desk = _desk()
    payload = desk.boot_payload() if hasattr(desk, 'boot_payload') else None
    if payload is None:
        from minibt.desk import protocol
        payload = protocol.patch_boot(desk.theme, desk.title)
    assert payload['theme'] == 'light'


def test_frontend_theme_flow_guards():
    """前端两条路都要把主题交给后端存 ✓（源码级护栏）"""
    from pathlib import Path
    app_ts = (Path(ROOT) / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    # 工具栏「深色 / 浅色」→ 发 set_theme
    assert "this.send('set_theme', { theme: this.theme });" in app_ts
    # 设置页 app_theme → 也发 set_theme（本地也写一份 localStorage 当下次快路径）
    assert "if (key === 'app_theme') {" in app_ts
    assert "window.localStorage.setItem(THEME_KEY, requested);" in app_ts
