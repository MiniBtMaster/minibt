"""应用多主题（graphite / dark / light / nord / solarized-light / system）✓

- 新安装默认石墨深色，旧 dark / light 兼容；
- 设置页 / 后端落盘接受全部主题；
- 「跟随系统」作为设置值保存，前端按系统深浅解析；
- 图表背景规则：默认 none 跟随应用主题，solid / gradient 保持自己的颜色。
"""
import importlib
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('MINIBT_NO_GUI', '1')


@pytest.fixture()
def prefs(tmp_path, monkeypatch):
    path = tmp_path / 'desk_user_prefs.json'
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(path))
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


def test_default_theme_is_graphite_and_legacy_allowed(prefs):
    from minibt.desk.app import Desk
    assert Desk.DEFAULT_THEME == 'graphite'
    assert set(Desk.THEME_SETTINGS) == {
        'graphite', 'dark', 'light', 'nord', 'solarized-light', 'system',
        'custom',
    }
    assert _desk().theme == 'graphite'


@pytest.mark.parametrize('theme', [
    'graphite', 'dark', 'light', 'nord', 'solarized-light', 'system',
    'custom',
])
def test_all_theme_settings_persist_and_restart(prefs, theme):
    desk = _desk()
    pushed = []
    desk.push = lambda payload=None: pushed.append(payload)
    desk._on_set_theme({'theme': theme})
    assert desk.theme == theme
    assert prefs.settings().get('app_theme') == theme
    assert any(item and item.get('type') == 'theme'
               and item.get('theme') == theme for item in pushed)
    # 重开进程仍读回同一个设置
    assert _desk().theme == theme
    # 设置页路径同样生效 + 落盘
    desk2 = _desk()
    desk2._on_set_setting({'key': 'app_theme', 'value': theme})
    assert desk2.theme == theme
    assert prefs.settings().get('app_theme') == theme
    assert _desk().theme == theme


def test_invalid_theme_ignored_and_falls_back_to_graphite(prefs):
    desk = _desk()
    desk._on_set_theme({'theme': 'not-a-theme'})
    assert desk.theme == 'graphite'
    desk._on_set_setting({'key': 'app_theme', 'value': 'nope'})
    assert desk.theme == 'graphite'
    prefs.save({'settings': {'app_theme': 'nope'}})
    assert _desk().theme == 'graphite'


def test_explicit_theme_argument_still_wins(prefs):
    _desk()._on_set_theme({'theme': 'nord'})
    assert _desk(theme='light').theme == 'light'
    assert _desk(theme='dark').theme == 'dark'

def test_cli_desktop_launch_uses_saved_theme(prefs):
    """命令行不传 --theme 时必须沿用上次保存的主题（不能每次都回 dark）✓"""
    from minibt.cli import build_parser
    from minibt.desk.app import Desk
    args = build_parser().parse_args(['desk', '--offline'])
    assert args.theme is None
    prefs.set_setting('app_theme', 'solarized-light')
    desk = Desk(offline=True, theme=getattr(args, 'theme', None))
    desk.push = lambda payload=None: None
    desk.push_log = lambda *a, **k: None
    try:
        assert desk.theme == 'solarized-light'
    finally:
        desk.close()
    # 显式 --theme 仍然覆盖保存值
    explicit = build_parser().parse_args(['desk', '--offline', '--theme', 'dark'])
    desk2 = Desk(offline=True, theme=explicit.theme)
    desk2.push = lambda payload=None: None
    desk2.push_log = lambda *a, **k: None
    try:
        assert desk2.theme == 'dark'
    finally:
        desk2.close()

