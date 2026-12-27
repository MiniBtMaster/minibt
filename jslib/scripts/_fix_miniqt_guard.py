# -*- coding: utf-8 -*-
"""修正 guard 位置：`from __future__ import annotations` 必须在最前面 ✓

先把自己加过的 guard 块删掉，再插到「docstring + future import」之后。
"""
import ast
import io
import os

TESTS = r'C:\Users\86137\Desktop\pylightcharts\tests'

GUARD = '''
# ★ miniqt 整包已移除（看盘窗口改为 minibt.desk 的 TS/DOM 实现）→ 本文件测的
#   源码不在仓库里了，整文件 skip（用例内容保留，别再报红）✓
import importlib.util as _miniqt_probe

if _miniqt_probe.find_spec('miniqt') is None:                    # pragma: no cover
    import pytest as _miniqt_pytest

    _miniqt_pytest.skip('miniqt 已移除：被测源码不在仓库里',
                        allow_module_level=True)
'''

FILES = [
    'test_miniqt_theme.py',
    'test_miniqt_indicator_update_styles.py',
    'test_miniqt_trade_log.py',
    'test_miniqt_home_quick_entries.py',
    'test_miniqt_data_update.py',
    'test_pylightcharts_indicator.py',
    'test_pylightcharts_page.py',
    'test_pylightcharts_watch.py',
]

fixed = []
for name in FILES:
    path = os.path.join(TESTS, name)
    text = io.open(path, 'r', encoding='utf-8').read()
    # 1) 先把自己加过的 guard 拿掉
    if GUARD in text:
        text = text.replace(GUARD, '', 1)
    elif '_miniqt_probe' in text:
        # 换了格式（比如第一版没换行差异）→ 逐行删
        keep = [line for line in text.split('\n')
                if '_miniqt_probe' not in line]
        text = '\n'.join(keep)

    # 2) 找插入点：docstring 之后 + `from __future__` 之后
    tree = ast.parse(text)
    lines = text.split('\n')
    insert_at = 0
    body = tree.body[0] if tree.body else None
    if body is not None and isinstance(body, ast.Expr) and isinstance(
            getattr(body, 'value', None), ast.Constant) and isinstance(
            body.value.value, str):
        insert_at = int(getattr(body, 'end_lineno', body.lineno) or 1)
    # 跳过 future import
    index = insert_at
    while index < len(lines):
        stripped = lines[index].strip()
        if stripped.startswith('from __future__'):
            insert_at = index + 1
            index += 1
            continue
        if stripped == '' or stripped.startswith('#'):
            index += 1
            continue
        break
    lines[insert_at:insert_at] = GUARD.split('\n')
    io.open(path, 'w', encoding='utf-8', newline='').write('\n'.join(lines))
    fixed.append(name)

print('已修正 %d 个文件' % len(fixed))
