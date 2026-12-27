# -*- coding: utf-8 -*-
"""把 pytest -q --tb=no 的输出按文件汇总失败数。"""
import io
import sys
from collections import Counter

path = sys.argv[1] if len(sys.argv) > 1 else '_pt2.log'
text = io.open(path, 'r', encoding='utf-8', errors='ignore').read()
lines = text.split('\n')

fail = Counter()
for line in lines:
    if line.startswith('FAILED ') or line.startswith('ERROR '):
        node = line.split(' ', 1)[1].split(' ')[0]
        file = node.split('::')[0]
        fail[file] += 1

print('失败文件 %d 个，共 %d 条：' % (len(fail), sum(fail.values())))
for file, count in fail.most_common():
    print('%5d  %s' % (count, file))
print('--- 末尾统计：')
for line in lines[-6:]:
    if line.strip():
        print(line[:200])
