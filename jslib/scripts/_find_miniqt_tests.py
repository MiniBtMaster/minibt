# -*- coding: utf-8 -*-
"""列出 tests/ 里还引用 miniqt 的文件（哪些会因「目标已删除」而失败）。"""
import io
import os

TESTS = r'C:\Users\86137\Desktop\pylightcharts\tests'
rows = []
for name in sorted(os.listdir(TESTS)):
    if not name.endswith('.py'):
        continue
    path = os.path.join(TESTS, name)
    text = io.open(path, 'r', encoding='utf-8', errors='ignore').read()
    if 'miniqt' not in text:
        continue
    guarded = ("importorskip('miniqt')" in text
               or "importorskip(\"miniqt\")" in text
               or 'miniqt 已移除' in text
               or 'miniqt / minibt are not present' in text
               or 'PAGE.exists()' in text
               or "importorskip('miniqt.app" in text)
    rows.append((name, len(text.split('\n')), 'skip-guard' if guarded else 'NO GUARD'))
for name, lines, state in rows:
    print('%-52s %5d 行  %s' % (name, lines, state))
print('--- 共 %d 个文件' % len(rows))
