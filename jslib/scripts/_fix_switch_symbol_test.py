# -*- coding: utf-8 -*-
"""test_minibt_desk_switch_symbol.py：offline 单测绕过「行情源 / 登录体检」闸 ✓"""
import io
import sys

P = r'C:\Users\86137\Desktop\pylightcharts\tests\test_minibt_desk_switch_symbol.py'
t = io.open(P, 'r', encoding='utf-8').read()
old = ("    desk.pushes = pushes\n"
       "    return desk\n")
new = ("    desk.pushes = pushes\n"
       "    # ★ 换合约前的「行情源 / 登录体检」是后来加的闸（offline 单测没有登录态）→\n"
       "    #   这里放行，测的还是「指标 / 策略怎么跟着换」✓\n"
       "    desk._session_tab_reason = lambda symbol: ''\n"
       "    return desk\n")
if '_session_tab_reason' in t:
    raise SystemExit('already patched')
if t.count(old) != 1:
    raise SystemExit('anchor %d' % t.count(old))
io.open(P, 'w', encoding='utf-8', newline='').write(t.replace(old, new, 1))
print('patched test_minibt_desk_switch_symbol.py')
