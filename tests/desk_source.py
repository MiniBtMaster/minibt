"""测试用「兼容源码视图」：app.py + 已迁出域源码 + 命令表旧格式。

命令表已拆到 `minibt/desk/command_table.py`（`COMMANDS` / `SPECS`），
但一批早期测试仍用 `assert "'cmd': self._on_x" in app` 锁源码。
这些测试逐步改成行为断言前，用本模块拼出**等价的旧格式文本**，
避免为了字符串断言把命令表再内联回 `app.py`。
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / 'minibt' / 'desk' / 'app.py'

#: 旧测试会 `split('def _on_xxx(')` 取方法体 → 这些域的源码也拼进来
MOVED = tuple(sorted(path.name for path in (APP.parent).glob('commands_*.py')))


def legacy_app_source() -> str:
    """app.py 原文 + 已迁出域源码 + 由 `SPECS` 生成的旧式命令行 ✓"""
    from minibt.desk.command_table import SPECS

    source = APP.read_text(encoding='utf-8')
    for name in MOVED:
        text = (APP.parent / name).read_text(encoding='utf-8')
        # 命令域源文件里的 COMMANDS 映射与下方由 SPECS 生成的旧格式重复；
        # 兼容视图只保留方法定义，映射统一由 SPECS 生成（避免重复计数）✓
        text = re.sub(r'^    COMMANDS[^=]*= \{.*?^    \}\n', '',
                      text, flags=re.S | re.M)
        source += '\n' + text
    rows = ''.join(f"            '{command}': self.{handler},\n"
                   for command, handler in SPECS.items())
    return (source
            + '\n# ---- 兼容视图：命令表（真实定义在 command_table.py）----\n'
            + rows)


def legacy_settings_source() -> str:
    """设置页源码兼容视图：settings-page.ts + 已拆出的 settings-*.ts 面板 ✓

    设置页被拆成 shell / shared / chart-panel / pages-panel / sim-panel 后，
    旧测试仍读 `settings-page.ts` 的字符串；这里按与原页等价的内容拼接，
    不改变任何前端功能，也不删除面板模块。
    """
    desk = ROOT / 'jslib' / 'src' / 'desk'
    names = ['settings-page.ts', 'settings-shared.ts']
    for path in sorted(desk.glob('settings-*.ts')):
        if path.name in names:
            continue
        if path.name.endswith(('-bundle.ts', '-loader.ts')):
            continue
        names.append(path.name)
    return '\n'.join((desk / name).read_text(encoding='utf-8')
                      for name in names)


def legacy_editor_source() -> str:
    """编辑器源码兼容视图：editor-panel.ts + i18n.ts（保留文案断言意图）✓"""
    desk = ROOT / 'jslib' / 'src' / 'desk'
    return '\n'.join((desk / name).read_text(encoding='utf-8')
                      for name in ('editor-panel.ts', 'i18n.ts'))
