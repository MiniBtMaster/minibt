# -*- coding: utf-8 -*-
"""列出 / 结束 pytest 进程（只动命令行里带 `pytest` 的 python）✓

    python _kill_pytest.py              # 只列出
    python _kill_pytest.py --kill       # 结束「全部」pytest
    python _kill_pytest.py --pid 123 456  # 只结束指定的 PID
"""
import sys

import psutil

args = sys.argv[1:]
pids = set()
if '--pid' in args:
    pids = {int(x) for x in args[args.index('--pid') + 1:]
            if x.strip().lstrip('-').isdigit()}
kill = '--kill' in args or bool(pids)

for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
    try:
        name = (proc.info.get('name') or '').lower()
        cmd = ' '.join(proc.info.get('cmdline') or [])
    except Exception:
        continue
    if 'python' not in name or 'pytest' not in cmd:
        continue
    print('PID %s  %s' % (proc.pid, cmd[:120]))
    if pids and proc.pid in pids:
        proc.kill()
        print('   → killed (指定 PID)')
    elif kill and not pids:
        proc.kill()
        print('   → killed')
