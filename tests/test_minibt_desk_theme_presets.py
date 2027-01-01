# coding: utf-8
"""主题覆盖命令 + 「我的主题」命名预设 + AI 工具 ✓（用户 2026-12-26）

`desk_theme` 以前只认 dark / light 两个值 → 现在能设
**底色 / 强调色 / 对比度**，还能把配色存成命名预设（`theme_presets`）✓
"""
from __future__ import annotations

import io
import json
import os

import pytest

from minibt.desk import theme_presets as presets
from minibt.desk import tools, user_prefs


@pytest.fixture()
def prefs(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setenv('MINIBT_DESK_THEME_PRESETS_FILE',
                       str(tmp_path / 'theme_presets.json'))
    yield


def _desk():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    return desk


# ------------------------------------------------------------ ① 归一化
def test_normalize_helpers():
    assert presets.normalize_hex('#abc') == '#AABBCC'
    assert presets.normalize_hex('#0f1420') == '#0F1420'
    assert presets.normalize_hex('  ') == ''
    assert presets.normalize_hex('red') == ''            # 非法 → 不覆盖
    assert presets.normalize_contrast('72') == 72
    assert presets.normalize_contrast(999) == 100
    assert presets.normalize_contrast(-3) == 0
    assert presets.normalize_contrast('x') == 50
    assert presets.clean_name('  暗夜   蓝  ') == '暗夜 蓝'
    assert len(presets.clean_name('x' * 100)) == presets.NAME_MAX
    entry = presets.clean_override(
        {'theme': 'blue', 'background': '#abc', 'accent': 'bad',
         'contrast': 66})
    assert entry == {'theme': '', 'background': '#AABBCC', 'accent': '',
                     'contrast': 66}


# ------------------------------------------------------------ ② 预设存取
def test_presets_save_load_remove(prefs):
    assert presets.load() == []
    saved = presets.save(' 暗夜蓝 ', {'theme': 'graphite',
                                     'background': '#0f1420',
                                     'accent': '#4c8dff', 'contrast': 60})
    assert saved['name'] == '暗夜蓝'
    rows = presets.load()
    assert len(rows) == 1 and rows[0]['background'] == '#0F1420'
    assert presets.find('暗夜蓝')['accent'] == '#4C8DFF'
    assert presets.find('不存在') is None
    # 同名覆盖（不叠加）
    presets.save('暗夜蓝', {'theme': 'dark', 'contrast': 80})
    assert len(presets.load()) == 1
    assert presets.find('暗夜蓝')['contrast'] == 80
    # 删除
    assert presets.remove('暗夜蓝') is True
    assert presets.remove('暗夜蓝') is False
    assert presets.load() == []


def test_presets_cap_and_dirty_data(prefs):
    for index in range(presets.MAX_PRESETS + 5):
        presets.save(f'T{index}', {'theme': 'light', 'contrast': index % 100})
    rows = presets.load()
    assert len(rows) == presets.MAX_PRESETS
    assert rows[-1]['name'] == f'T{presets.MAX_PRESETS + 4}'   # 留最新的 ✓
    # 脏数据（不是 dict / 没名字 / 不是列表）→ 一律忽略
    user_prefs.set_setting(presets.SETTING_KEY,
                           ['坏', {'name': ''}, None,
                            {'name': '好', 'background': 'oops'}])
    rows = presets.load()
    assert len(rows) == 1 and rows[0]['name'] == '好'
    assert rows[0]['background'] == ''


# ------------------------------------------------------------ ③ set_theme 命令
def test_set_theme_accepts_override_knobs(prefs):
    desk = _desk()
    desk._on_set_theme({'theme': 'graphite', 'background': '#f7f4ee',
                        'accent': '#e05a14', 'contrast': 72})
    values = user_prefs.settings()
    assert desk.theme == 'graphite'
    assert values.get('theme_bg') == '#F7F4EE'
    assert values.get('theme_accent') == '#E05A14'
    assert values.get('theme_contrast') == 72
    # reset 一把清掉（主题 preset 不动）
    desk._on_set_theme({'reset': True})
    values = user_prefs.settings()
    assert values.get('theme_bg') == ''
    assert values.get('theme_accent') == ''
    assert values.get('theme_contrast') == 50
    assert desk.theme == 'graphite'


def test_set_theme_ignores_bad_theme_and_hex(prefs):
    desk = _desk()
    desk._on_set_theme({'theme': 'blue'})           # 不认识的 id → 整个忽略
    assert desk.theme == 'graphite'
    desk._on_set_theme({'background': 'not-a-color', 'contrast': 'x'})
    values = user_prefs.settings()
    assert values.get('theme_bg') == ''             # 非法 → 不覆盖
    assert values.get('theme_contrast') == 50


def test_set_theme_save_as_and_preset_apply(prefs):
    desk = _desk()
    desk._on_set_theme({'theme': 'nord', 'background': '#101820',
                        'contrast': 65, 'save_as': '暗夜'})
    assert presets.find('暗夜')['theme'] == 'nord'
    # 换个配色，再套用预设 → 回到存的那一刻 ✓
    desk._on_set_theme({'theme': 'light', 'reset': True})
    assert user_prefs.settings().get('theme_bg') == ''
    desk._on_set_theme({'preset': '暗夜'})
    values = user_prefs.settings()
    assert desk.theme == 'nord'
    assert values.get('theme_bg') == '#101820'
    assert values.get('theme_contrast') == 65


# ------------------------------------------------------------ ④ AI 工具
def test_desk_theme_tool_full_control(prefs):
    desk = _desk()
    # 只读：什么都不给 → 回当前配色（不改任何设置）
    info = json.loads(tools.call('desk_theme', {}, desk))
    assert info['ok'] is True and info['theme'] == 'graphite'
    assert info['presets'] == []
    # 换预设（保持老行为：顶层带 theme）
    light = json.loads(tools.call('desk_theme', {'theme': 'light'}, desk))
    assert light['ok'] is True and light['theme'] == 'light'
    assert json.loads(tools.call('desk_theme', {'theme': 'blue'},
                                 desk))['ok'] is False
    # 三个旋钮 + 存预设
    made = json.loads(tools.call('desk_theme', {
        'background': '#f7f4ee', 'accent': '#e05a14', 'contrast': 80,
        'save_as': '暖白'}, desk))
    assert made['ok'] is True
    assert made['state']['background'] == '#F7F4EE'
    assert made['state']['accent'] == '#E05A14'
    assert made['state']['contrast'] == 80
    assert '暖白' in made['presets']
    # 套用预设 / reset
    applied = json.loads(tools.call('desk_theme', {'preset': '暖白'}, desk))
    assert applied['ok'] is True
    reset = json.loads(tools.call('desk_theme', {'reset': True}, desk))
    assert reset['state']['background'] == ''
    assert reset['state']['contrast'] == 50
    # 套一个不存在的预设 → 报错 + 给可选清单
    bad = json.loads(tools.call('desk_theme', {'preset': '没有这个'}, desk))
    assert bad['ok'] is False and '暖白' in bad['presets']


def test_desk_theme_presets_via_tool(prefs):
    """预设的新增 / 套用 / 删除都在 `desk_theme` 里（工具总数上限 80 ✓）"""
    desk = _desk()
    desk._on_set_theme({'theme': 'nord', 'contrast': 70})
    saved = json.loads(tools.call('desk_theme', {'save_as': '北欧'}, desk))
    assert saved['ok'] is True and '北欧' in saved['presets']
    listed = json.loads(tools.call('desk_theme', {}, desk))     # 只读
    assert listed['ok'] is True
    assert '北欧' in listed['presets']
    desk._on_set_theme({'theme': 'light', 'reset': True})
    applied = json.loads(tools.call('desk_theme', {'preset': '北欧'}, desk))
    assert applied['ok'] is True and applied['theme'] == 'nord'
    assert applied['state']['contrast'] == 70
    dropped = json.loads(tools.call('desk_theme',
                                    {'delete_preset': '北欧'}, desk))
    assert dropped['ok'] is True and '北欧' not in dropped['presets']
    missing = json.loads(tools.call('desk_theme',
                                    {'delete_preset': '北欧'}, desk))
    assert missing['ok'] is False and '北欧' not in missing.get('presets', [])


def test_theme_preset_command_directly(prefs):
    """`theme_preset` 命令（desk_cmd 通道）也能用 ✓"""
    desk = _desk()
    desk._on_set_theme({'theme': 'nord', 'contrast': 70})
    desk._on_theme_preset({'action': 'save'})            # 空名 → 自动命名
    items = presets.load()
    assert len(items) == 1 and items[0]['name'].startswith('我的主题')
    name = items[0]['name']
    desk._on_set_theme({'theme': 'graphite', 'reset': True})
    desk._on_theme_preset({'action': 'apply', 'name': name})
    assert desk.theme == 'nord'
    assert user_prefs.settings().get('theme_contrast') == 70
    desk._on_theme_preset({'action': 'delete', 'name': name})
    assert presets.load() == []


def test_frontend_has_presets_ui():
    import io
    import os

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    page = io.open(os.path.join(root, 'jslib/src/desk/settings-page.ts'),
                   encoding='utf-8').read()
    assert '_themePresetsControl(' in page
    assert "'theme_presets'" in page
    assert 'theme_presets?:' in page
    assert "'我的主题'" in page
    # ★ 改名按钮（走 `theme_preset` 命令）；导出 / 导入按钮已按用户要求移除 ✓
    assert "action: 'rename'" in page
    assert "action: 'export'" not in page
    assert "action: 'import'" not in page
    assert "this.options.onCommand('theme_preset'" in page
    # ★ 选中主题要跨重画记住（否则下拉回弹成占位文案，删除 / 改名拿不到名字）✓
    assert 'themePresetPicked' in page
    assert 'setThemePresets(' in page


# ------------------------------------------------------------ ⑤ 改名 / 导出 / 导入
def test_rename_preset(prefs):
    presets.save('旧名', {'theme': 'nord', 'contrast': 70})
    renamed = presets.rename('旧名', '新名')
    assert renamed['name'] == '新名' and renamed['contrast'] == 70
    assert presets.find('旧名') is None and presets.find('新名')
    # 空名 / 同名 / 重名 / 不存在 → 一律不动 ✓
    presets.save('另一个', {'theme': 'dark'})
    assert presets.rename('新名', '') is None
    assert presets.rename('新名', '新名') is None
    assert presets.rename('新名', '另一个') is None      # 不覆盖已有
    assert presets.rename('不存在', 'X') is None
    assert len(presets.load()) == 2


def test_export_import_roundtrip(prefs, tmp_path):
    presets.save('暖白', {'theme': 'light', 'background': '#f7f4ee',
                          'accent': '#e05a14', 'contrast': 65})
    exported = presets.export_all()
    assert exported['ok'] and exported['count'] == 1
    assert os.path.isfile(exported['path'])
    text = io.open(exported['path'], encoding='utf-8').read()
    assert 'minibt-desk-theme-presets' in text and '暖白' in text
    # 清空后从文件导回来 ✓
    presets.remove('暖白')
    assert presets.load() == []
    imported = presets.import_file()
    assert imported['ok'] and imported['added'] == 1
    entry = presets.find('暖白')
    assert entry['background'] == '#F7F4EE' and entry['contrast'] == 65
    # 再导一次：同名算「覆盖」不算「新增」✓
    again = presets.import_entries(text)
    assert again['ok'] and again['added'] == 0 and again['updated'] == 1


def test_import_accepts_list_dict_and_rejects_junk(prefs):
    assert presets.import_entries(
        [{'name': 'A', 'theme': 'dark'}])['added'] == 1
    assert presets.import_entries(
        {'presets': [{'name': 'B', 'accent': '#123'}]})['added'] == 1
    assert presets.find('B')['accent'] == '#112233'
    assert presets.import_entries('not json')['ok'] is False
    assert presets.import_entries({'presets': 'x'})['ok'] is False
    assert presets.import_entries([{'theme': 'dark'}])['ok'] is False  # 缺 name


def test_theme_preset_command_rename_export_import(prefs):
    desk = _desk()
    desk._on_set_theme({'theme': 'nord', 'contrast': 70})
    desk._on_theme_preset({'action': 'save', 'name': '北欧'})
    desk._on_theme_preset({'action': 'rename', 'name': '北欧', 'to': '北欧2'})
    assert presets.find('北欧2') and presets.find('北欧') is None
    desk._on_theme_preset({'action': 'export'})
    assert os.path.isfile(presets.export_file())
    presets.remove('北欧2')
    desk._on_theme_preset({'action': 'import'})
    assert presets.find('北欧2')


def test_tool_rename_export_import(prefs):
    desk = _desk()
    desk._on_set_theme({'theme': 'light', 'contrast': 60})
    made = json.loads(tools.call('desk_theme', {'save_as': '白'}, desk))
    assert '白' in made['presets']
    renamed = json.loads(tools.call('desk_theme',
                                    {'rename_preset': '白>白2'}, desk))
    assert renamed['ok'] and '白2' in renamed['presets']
    bad = json.loads(tools.call('desk_theme', {'rename_preset': '白2'}, desk))
    assert bad['ok'] is False                      # 要写成「旧名>新名」
    exported = json.loads(tools.call('desk_theme',
                                     {'export_presets': True}, desk))
    assert exported['ok'] and exported['path']
    text = io.open(exported['path'], encoding='utf-8').read()
    presets.remove('白2')
    imported = json.loads(tools.call('desk_theme',
                                     {'import_presets': text}, desk))
    assert imported['ok'] and imported['added'] == 1
    assert '白2' in imported['presets']
