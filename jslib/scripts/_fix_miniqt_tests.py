# -*- coding: utf-8 -*-
"""清理历史漂移的 pytest：miniqt 整包已移除（看盘窗口改成 minibt.desk 前端）。

对「目标模块已不存在」的测试文件加**模块级 skip**（保留文件内容，只让它不再失败）。
"""
import io
import os
import sys

TESTS = r'C:\Users\86137\Desktop\pylightcharts\tests'
ROOT = os.path.dirname(TESTS)

SKIP_LINE = (
    "\n# ★ miniqt 整包已移除（看盘窗口改为 minibt.desk 的 TS/DOM 实现）→ 这些守卫测试\n"
    "#   的目标模块不存在了，整文件 skip（保留内容，别再报红）✓\n"
    "pytest.importorskip('miniqt')\n"
)


def rd(p):
    with io.open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(t)


changed = []

# --------------------------------------------------------------- 1) import 型
for name in ('test_miniqt_alert_records.py', 'test_miniqt_drawings.py',
             'test_miniqt_futu_api.py', 'test_miniqt_layout_templates.py'):
    p = os.path.join(TESTS, name)
    t = rd(p)
    if "importorskip('miniqt')" in t:
        continue
    lines = t.split('\n')
    anchor = None
    for index, line in enumerate(lines):
        if line.startswith('from miniqt') or line.startswith('import miniqt'):
            anchor = index
            break
    if anchor is None:
        print('!! 没找到 miniqt import:', name)
        continue
    has_pytest = any(line.strip() == 'import pytest' for line in lines)
    insert = []
    if not has_pytest:
        insert.append('import pytest')
    insert.append('')
    insert.append("# ★ miniqt 整包已移除（看盘窗口改成 minibt.desk 前端）→ 目标模块不存在，")
    insert.append("#   整文件 skip（保留内容，别再报红）✓")
    insert.append("pytest.importorskip('miniqt')")
    insert.append('')
    lines[anchor:anchor] = insert
    wr(p, '\n'.join(lines))
    changed.append(name)

# --------------------------------------------------------------- 2) 路径型
p = os.path.join(TESTS, 'test_pylightcharts_window.py')
t = rd(p)
if 'miniqt 已移除' not in t:
    old = ("import pathlib\n"
           "\n"
           "WINDOW = (pathlib.Path(__file__).resolve().parents[1] / 'miniqt' / 'app'\n"
           "          / 'windows' / 'pylightcharts_window.py')\n")
    if t.count(old) != 1:
        sys.exit('test_pylightcharts_window.py 片段没找到: %d' % t.count(old))
    new = ("import pathlib\n"
           "\n"
           "import pytest\n"
           "\n"
           "WINDOW = (pathlib.Path(__file__).resolve().parents[1] / 'miniqt' / 'app'\n"
           "          / 'windows' / 'pylightcharts_window.py')\n"
           "\n"
           "# ★ miniqt 整包已移除（看盘窗口改成 minibt.desk 的 TS/DOM 实现）→\n"
           "#   这份源码守卫测试的目标文件不存在了，整文件 skip ✓\n"
           "if not WINDOW.exists():                                  # pragma: no cover\n"
           "    pytest.skip('miniqt 已移除：pylightcharts_window.py 不存在',\n"
           "                allow_module_level=True)\n")
    wr(p, t.replace(old, new, 1))
    changed.append('test_pylightcharts_window.py')

print('已处理 %d 个文件：%s' % (len(changed), ', '.join(changed)))
