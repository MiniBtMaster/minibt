# -*- coding: utf-8 -*-
"""UTF-8 中文搜索小工具（findstr 对 UTF-8 中文 / 超长行不可靠）。

用法： python _grep_cn.py <关键词,关键词> <目录> [扩展名，如 .ts,.py]
"""
import io
import os
import sys

try:                       # 控制台 GBK 时，个别字符会抛 UnicodeEncodeError
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass

kwargs = sys.argv[1] if len(sys.argv) > 1 else ''
root = sys.argv[2] if len(sys.argv) > 2 else '.'
exts = [e.strip() for e in (sys.argv[3] if len(sys.argv) > 3
                            else '.ts,.py').split(',') if e.strip()]
needles = [k for k in kwargs.split(',') if k]

hits = 0
for base, dirs, files in os.walk(root):
    dirs[:] = [d for d in dirs
               if d not in ('node_modules', 'dist', '__pycache__', '.git',
                            '.venv', 'build', '.pytest_cache', '.ruff_cache')]
    for name in files:
        if not any(name.endswith(e) for e in exts):
            continue
        path = os.path.join(base, name)
        try:
            text = io.open(path, 'r', encoding='utf-8',
                           errors='ignore').read()
        except Exception:
            continue
        for index, line in enumerate(text.split('\n')):
            if any(k in line for k in needles):
                hits += 1
                print('%s:%d: %s' % (path, index + 1, line.strip()[:200]))
                if hits > 160:
                    print('(hit limit)')
                    raise SystemExit
print('--- %d hits' % hits)
