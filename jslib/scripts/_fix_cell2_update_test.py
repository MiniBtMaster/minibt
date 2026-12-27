# -*- coding: utf-8 -*-
"""修 test_minibt_desk_cell2_update.py 的 3 条断言漂移（代码已拆到 commands_*.py）。"""
import io
import sys

P = r'C:\Users\86137\Desktop\pylightcharts\tests\test_minibt_desk_cell2_update.py'
t = io.open(P, 'r', encoding='utf-8').read()


def rep(name, old, new, count=1):
    global t
    got = t.count(old)
    if got != count:
        sys.exit('[%s] MISS: 期望 %d，实际 %d' % (name, count, got))
    t = t.replace(old, new, count)


# ① 模块常量：补上拆分后的 commands_chart / commands_tick
rep('consts',
    "APP = (ROOT / 'minibt' / 'desk' / 'app.py').read_text(encoding='utf-8')\n",
    "APP = (ROOT / 'minibt' / 'desk' / 'app.py').read_text(encoding='utf-8')\n"
    "# ★ app.py 拆域之后：K 线刷新在 commands_chart.py、节拍 / 忙闲在 commands_tick.py ✓\n"
    "CHART_PY = (ROOT / 'minibt' / 'desk' / 'commands_chart.py').read_text(\n"
    "    encoding='utf-8')\n"
    "TICK_PY = (ROOT / 'minibt' / 'desk' / 'commands_tick.py').read_text(\n"
    "    encoding='utf-8')\n")

# ② 增量条件加了砖形图守卫（`!this._brickKindActive?.() && tail && ...`）
rep('incremental-guard',
    "    assert 'if (tail && tail.length && tail.length <= 3)' in apply_block\n",
    "    # ★ 条件现在是 `!this._brickKindActive?.() && tail && ...`（砖形图不走增量）\n"
    "    assert '&& tail && tail.length && tail.length <= 3)' in apply_block\n")

# ③ 格 2..N 的指纹 → `_cell_kline_key()`
rep('fingerprint',
    "    assert 'key = (count, first_time, last_time, close, high, low)' in APP\n"
    "    assert \"high = round(float(frame['high'].iloc[-1]), 6)\" in APP\n"
    "    assert \"low = round(float(frame['low'].iloc[-1]), 6)\" in APP\n",
    "    # ★ 指纹搬到 commands_chart._cell_kline_key()（app.py 拆域）✓\n"
    "    assert 'return (int(count), int(first), int(last), close, high, low)' in CHART_PY\n"
    "    assert \"high = round(float(frame['high'].iloc[-1]), 6)\" in CHART_PY\n"
    "    assert \"low = round(float(frame['low'].iloc[-1]), 6)\" in CHART_PY\n")

# ④ 忙闲日志 → commands_tick.py
rep('heavy-log',
    "    assert 'self._heavy_since = 0.0' in APP\n"
    "    assert '期间图表暂停刷新（已自动恢复）' in APP\n"
    "    block = APP.split('busy = int(getattr(self, \\'_heavy_jobs\\', 0)) > 0', 1)[1][:800]\n"
    "    assert 'if busy:' in block and 'elif self._heavy_since:' in block\n",
    "    # ★ 节拍 / 忙闲判断在 commands_tick.tick()（app.py 拆域）✓\n"
    "    assert 'self._heavy_since = 0.0' in TICK_PY\n"
    "    assert '期间图表暂停刷新（已自动恢复）' in TICK_PY\n"
    "    block = TICK_PY.split(\n"
    "        \"busy = int(getattr(self, '_heavy_jobs', 0)) > 0\", 1)[1][:800]\n"
    "    assert 'if busy:' in block and 'elif self._heavy_since:' in block\n")

io.open(P, 'w', encoding='utf-8', newline='').write(t)
print('patched test_minibt_desk_cell2_update.py')
