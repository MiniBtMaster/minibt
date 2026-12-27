# -*- coding: utf-8 -*-
"""requirements-dev.txt：把并行跑测试的 pytest-xdist 写进去（可选、默认不装也行）。"""
import io

P = r'C:\Users\86137\Desktop\pylightcharts\requirements-dev.txt'
t = io.open(P, 'r', encoding='utf-8').read()
old = "# --- unit tests ---------------------------------------------------------\npytest>=7\npillow>=9\n"
new = ("# --- unit tests ---------------------------------------------------------\n"
       "pytest>=7\n"
       "pillow>=9\n"
       "# 并行跑全量测试（可选）：`python -m pytest tests -q -n 4`\n"
       "#   651 个测试文件单进程要 ~1.5 小时，-n 4 大约 12 分钟 ✓\n"
       "pytest-xdist>=3\n")
if 'pytest-xdist' in t:
    raise SystemExit('already')
if t.count(old) != 1:
    raise SystemExit('anchor %d' % t.count(old))
io.open(P, 'w', encoding='utf-8', newline='').write(t.replace(old, new, 1))
print('requirements-dev.txt + pytest-xdist')
