# -*- coding: utf-8 -*-
"""修 test_minibt_desk_cell_switch.py 的 5 条：登录闸 + 断言漂移。"""
import io
import sys

P = r'C:\Users\86137\Desktop\pylightcharts\tests\test_minibt_desk_cell_switch.py'
t = io.open(P, 'r', encoding='utf-8').read()


def rep(name, old, new, count=1):
    global t
    got = t.count(old)
    if got != count:
        sys.exit('[%s] MISS: 期望 %d，实际 %d' % (name, count, got))
    t = t.replace(old, new, count)


# ① offline 单测里绕过「行情源 / 登录体检」（线上是有意加的闸；别的测试也是这么绕 ✓）
rep('stub-session-reason',
    "    desk._booted = True\n"
    "    desk.log_to_stdout = False\n"
    "    desk.log_to_ui = False\n"
    "    return desk\n",
    "    desk._booted = True\n"
    "    desk.log_to_stdout = False\n"
    "    desk.log_to_ui = False\n"
    "    # ★ 换合约前的「行情源 / 登录体检」是后来加的（offline 单测没有登录态）→\n"
    "    #   这里放行（和 test_minibt_desk_switch_partial_frame.py 同一个做法 ✓）\n"
    "    desk._session_tab_reason = lambda symbol: ''\n"
    "    return desk\n")

# ② 前端断言：`prev / multi` 现在分别在 chart-page-shared（键盘精灵）和
#    chart-page（双击持仓行）两处 ✓
rep('ts-assert',
    "    page = _read('chart-page.ts')\n"
    "    # 键盘精灵选合约 → 带 cell / prev / multi ✓\n"
    "    assert page.count(\"prev: current, multi: this.cells.length > 1,\") >= 2\n"
    "    assert 'const cell = this.activeCell;' in page\n",
    "    page = _read('chart-page.ts')\n"
    "    shared = _read('chart-page-shared.ts')\n"
    "    # 键盘精灵选合约 → 带 cell / prev / multi ✓（走 chart-page-shared 的公共实现）\n"
    "    assert 'prev: current, multi: count > 1,' in shared\n"
    "    # 双击持仓行换合约 → 同样带 prev / multi ✓\n"
    "    assert 'multi: this.cells.length > 1,' in page\n"
    "    assert 'const cell = this.activeCell;' in page\n")

io.open(P, 'w', encoding='utf-8', newline='').write(t)
print('patched test_minibt_desk_cell_switch.py')
