# -*- coding: utf-8 -*-
"""打印文件的某几行（UTF-8 安全；控制台编码不支持的字符用 '?' 代替）。

    python _show.py <路径> <起始行> [行数]
"""
import io
import sys

try:                       # ★ 控制台是 GBK 时，⏱ / 🕐 这种字符会抛
    sys.stdout.reconfigure(errors='replace')          # UnicodeEncodeError
except Exception:
    pass

path = sys.argv[1]
start = int(sys.argv[2]) if len(sys.argv) > 2 else 1
count = int(sys.argv[3]) if len(sys.argv) > 3 else 40
lines = io.open(path, 'r', encoding='utf-8', errors='ignore').read().split('\n')
for index in range(max(0, start - 1), min(len(lines), start - 1 + count)):
    print('%5d| %s' % (index + 1, lines[index]))
