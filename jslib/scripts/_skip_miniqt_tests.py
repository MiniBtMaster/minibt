# -*- coding: utf-8 -*-
"""给「测 miniqt 源码」的测试文件加模块级 skip（miniqt 整包已从仓库移除）✓

只用 `importlib.util.find_spec('miniqt')` 判断，命中不了就整文件 skip，
用例内容原样保留（以后 miniqt 回来还能跑）。
"""
import ast
import io
import os
import sys

TESTS = r'C:\Users\86137\Desktop\pylightcharts\tests'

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

GUARD = '''
# ★ miniqt 整包已移除（看盘窗口改为 minibt.desk 的 TS/DOM 实现）→ 本文件测的
#   源码不在仓库里了，整文件 skip（用例内容保留，别再报红）✓
import importlib.util as _miniqt_probe

if _miniqt_probe.find_spec('miniqt') is None:                    # pragma: no cover
    import pytest as _miniqt_pytest

    _miniqt_pytest.skip('miniqt 已移除：被测源码不在仓库里',
                        allow_module_level=True)
'''

done = []
for name in FILES:
    path = os.path.join(TESTS, name)
    text = io.open(path, 'r', encoding='utf-8').read()
    if '_miniqt_probe' in text:
        continue
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        print('!! 解析失败 %s: %s' % (name, error))
        continue
    lines = text.split('\n')
    insert_at = 0
    body = tree.body[0] if tree.body else None
    if body is not None and isinstance(body, ast.Expr) and isinstance(
            getattr(body, 'value', None), ast.Constant) and isinstance(
            body.value.value, str):
        insert_at = int(getattr(body, 'end_lineno', body.lineno) or 1)
    lines[insert_at:insert_at] = GUARD.split('\n')
    io.open(path, 'w', encoding='utf-8', newline='').write('\n'.join(lines))
    done.append(name)

print('已加 guard：%d 个文件' % len(done))
for name in done:
    print('  -', name)
