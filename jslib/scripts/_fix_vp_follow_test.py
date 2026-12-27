# -*- coding: utf-8 -*-
"""修 test_minibt_desk_vp_table_follow.py 的 3 条（断言漂移 + 我加的时间轴换算）。"""
import io
import sys

P = r'C:\Users\86137\Desktop\pylightcharts\tests\test_minibt_desk_vp_table_follow.py'
t = io.open(P, 'r', encoding='utf-8').read()


def rep(name, old, new, count=1):
    global t
    got = t.count(old)
    if got != count:
        sys.exit('[%s] MISS: 期望 %d，实际 %d' % (name, count, got))
    t = t.replace(old, new, count)


# ① 本地页的表格跟随：加了「画布时间 → 真实时间」换算（时间轴压缩）
rep('table-mouse',
    "    assert 'this._syncTableMouse(stamp, cell);' in page\n",
    "    # ★ 时间轴压缩：本地页这里多了一层换算（`stamp` 是画布时间 → 真实时间）\n"
    "    assert ('this._syncTableMouse(stamp, cell);' in page\n"
    "            or 'this._syncTableMouse(this._toRealTime(cell, stamp), cell);'\n"
    "            in page)\n")

# ② 停住自动回实时的常量搬到了 chart-page-shared.ts（两页 import 它）
rep('idle-const',
    "    for name in ('chart-page.ts', 'local-chart-page.ts'):\n"
    "        page = (DESK_TS / name).read_text(encoding='utf-8')\n"
    "        assert 'const TABLE_HOVER_IDLE_MS = 2000;' in page\n",
    "    # ★ 常量搬到 chart-page-shared.ts（两页共用，各自 import ✓）\n"
    "    shared = (DESK_TS / 'chart-page-shared.ts').read_text(encoding='utf-8')\n"
    "    assert 'export const TABLE_HOVER_IDLE_MS = 2000;' in shared\n"
    "    for name in ('chart-page.ts', 'local-chart-page.ts'):\n"
    "        page = (DESK_TS / name).read_text(encoding='utf-8')\n"
    "        assert 'TABLE_HOVER_IDLE_MS' in page\n")

# ③ 十字线回调块变长了（时间轴压缩多了一行换算）→ 取样窗口放大
rep('cross-window',
    "        cross = page.split('subscribeCrosshairMove((param) => {', 1)[1][:900]\n",
    "        # ★ 回调块里多了时间轴换算（画布 → 真实）→ 窗口放大 ✓\n"
    "        cross = page.split('subscribeCrosshairMove((param) => {', 1)[1][:1500]\n")

io.open(P, 'w', encoding='utf-8', newline='').write(t)
print('patched test_minibt_desk_vp_table_follow.py')
