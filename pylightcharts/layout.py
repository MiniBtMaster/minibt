"""Share one window between several charts.

pylightcharts extension: Lightweight Charts itself knows nothing about several
charts sharing a page, and upstream ``lightweight-charts-python`` only offers
``create_subchart`` (a floater at a given position/size). Trading UIs want
more: a row or a column of charts that *tile* the area, which is what the
layout menu of a top bar needs.

    chart = Chart(...)
    chart.win.layout.vertical()            # 上下：下方加一张
    chart.win.layout.horizontal()          # 左右：右侧加一张
    chart.win.layout.arrange('horizontal', 3)   # 三张并排

``arrange`` is the single entry point: it creates as many charts as asked,
hides the extra ones, and sizes every visible chart so they share the window.

The charts are **independent** by default - a multi-timeframe or multi-symbol
workspace wants each chart to keep its own time scale and crosshair::

    win.layout.horizontal()                   # independent (default)
    win.layout.horizontal(sync=True)          # pan / zoom / crosshair together
    win.layout.horizontal(sync='crosshair')   # only the crosshair together
    win.layout.horizontal()                   # back to independent

``sync`` also accepts ``'full'`` / ``'both'`` and ``'crosshairs_only'``. It
applies to every chart of the layout, including the ones that already exist,
and can be changed or removed later (the engine link is replaced, never
stacked).
"""
from typing import List, Literal, Optional, Union

from .util import IDGen, js_value, jbool

KIND = Literal['horizontal', 'vertical']
#: what ``arrange(sync=...)`` accepts
SYNC = Union[bool, str, None]

HORIZONTAL: KIND = 'horizontal'
VERTICAL: KIND = 'vertical'

SYNC_NONE = False
SYNC_FULL = 'full'
SYNC_CROSSHAIR = 'crosshair'
#: 按**时间**联动缩放 / 平移（多周期必备：两图根数不同，逻辑区间没法对齐 ✓）
SYNC_TIME = 'time'


def _flow_tiles(tiles):
    """``[(w, h), …]`` → ``[[x, y, w, h], …]``（按行流式，放不下就换行 ✓）。"""
    out: List[list] = []
    x = y = row_h = 0.0
    for width, height in tiles:
        if x + width > 1.0 + 1e-9:
            x, y = 0.0, y + row_h
            row_h = 0.0
        out.append([round(x, 6), round(y, 6), float(width), float(height)])
        x += width
        row_h = max(row_h, float(height))
    return out


def _sync_mode(sync: SYNC) -> Optional[str]:
    """Normalise `sync` into ``None`` / ``'crosshair'`` / ``'full'``."""
    if sync is None or sync is False:
        return None
    if sync is True:
        return SYNC_FULL
    if isinstance(sync, str):
        key = sync.strip().lower().replace('-', '_')
        if key in ('crosshair', 'crosshairs', 'crosshair_only',
                   'crosshairs_only'):
            return SYNC_CROSSHAIR
        if key in ('full', 'both', 'all'):
            return SYNC_FULL
        if key in ('time', 'time_range', 'timerange', 'ranges', 'range'):
            return SYNC_TIME
        if key in ('none', 'off', 'independent'):
            return None
    raise ValueError(
        'sync must be False/None, True, \'crosshair\', \'time\' or '
        f'\'full\', not {sync!r}')


class Layout:
    """Splits a window between charts: one row or one column.

    Charts are tiled with floats (``position='left'``) and sized as fractions
    of the window, so ``count=1`` is a single full-size chart. Charts keep the
    order they were registered in (their creation order), so the first chart of
    the window is the anchor a new one is attached to.

    The charts do not move together by default: a layout is usually for
    different periods or symbols, so panning, zooming and the crosshair stay
    per chart. ``arrange(sync=...)`` links them (``True`` = everything,
    ``'crosshair'`` = crosshair only) and can drop the link again.
    """

    def __init__(self, window, on_create=None, divider=True,
                 divider_size=6, divider_color='#2a2e39',
                 divider_hover_color='#2962FF'):
        self.win = window
        #: called with every chart this layout creates, e.g. to feed it data;
        #: ``arrange(on_create=...)`` overrides it for a single call
        self.on_create = on_create
        #: draggable separators between the charts (like a pane separator)
        self.divider = divider
        self.divider_size = divider_size
        self.divider_color = divider_color
        self.divider_hover_color = divider_hover_color
        self._charts: List = []
        self._hidden: List = []
        self._kind: Optional[KIND] = None
        #: the 2D tile spec while a tiles layout is in place, else ``None``
        self._tiles = None
        #: whether the tiles layout draws draggable dividers (arrange_tiles ✓)
        self._tiles_dividers = False
        #: chart -> 'full' / 'crosshair', the link currently in place
        self._synced: dict = {}
        self._mode: Optional[str] = None
        self._id = IDGen().generate()
        # the JS side reports the shares back after a drag, so `_width` /
        # `_height` stay truthful
        self._callback_id = IDGen().generate()
        window.handlers[self._callback_id] = self._on_drag

    # ------------------------------------------------------------- geometry
    @property
    def charts(self) -> List:
        """The visible charts of the layout, in layout order."""
        return list(self._charts)

    @property
    def hidden_charts(self) -> List:
        """Charts the layout put away (they keep their data and series)."""
        return list(self._hidden)

    @property
    def anchor(self):
        """The chart new ones are attached to (the first registered one)."""
        return self._charts[0]

    @property
    def kind(self) -> Optional[KIND]:
        """``'horizontal'`` / ``'vertical'`` once arranged, else ``None``."""
        return self._kind

    @property
    def sync_mode(self) -> Optional[str]:
        """The link in place: ``None`` (independent), ``'full'`` or
        ``'crosshair'``."""
        return self._mode

    # ---------------------------------------------------------- membership
    def register(self, chart) -> None:
        """Add a chart to the layout (the first one becomes the anchor)."""
        if chart in self._charts or chart in self._hidden:
            return
        self._charts.append(chart)

    def unregister(self, chart) -> None:
        """Remove a chart from the layout without resizing the others."""
        if chart in self._charts:
            self._charts.remove(chart)
        elif chart in self._hidden:
            self._hidden.remove(chart)
        self._synced.pop(chart, None)

    # ------------------------------------------------------------- arrange
    def arrange(self, kind: KIND = HORIZONTAL, count: int = 2,
                sync: SYNC = SYNC_NONE, on_create=None,
                divider: Optional[bool] = None,
                divider_size: Optional[int] = None,
                divider_color: Optional[str] = None,
                divider_hover_color: Optional[str] = None,
                **kwargs) -> List:
        """Lay `count` charts out in a row / column and return them.

        Missing charts are created and `on_create` is called with each of them;
        extra ones are hidden. Every visible chart gets an equal share of the
        window.

        `sync` links the charts to the anchor chart: ``True`` / ``'full'``
        makes them pan, zoom and crosshair together, ``'crosshair'`` (also
        ``'crosshairs_only'``) links only the crosshair, and ``False`` /
        ``None`` (the default) leaves them independent. The link covers the
        charts that already exist too, and calling `arrange` again changes or
        drops it.

        `kwargs` are forwarded to :meth:`AbstractChart.create_subchart`.

        `divider` / `divider_size` / `divider_color` / `divider_hover_color`
        change the draggable separators for good (`Layout.set_divider` does the
        same without arranging anything).
        """
        if kind not in (HORIZONTAL, VERTICAL):
            raise ValueError(
                f"kind must be 'horizontal' or 'vertical', not {kind!r}")
        if count < 1:
            raise ValueError(f'count must be at least 1, not {count}')
        if not self._charts:
            raise ValueError(
                'the layout has no chart yet: create a chart (or call '
                'layout.register(chart)) before arranging charts')

        mode = _sync_mode(sync)

        was_tiles = self._tiles is not None
        self._tiles = None            # 离开 tiles 布局 ✓
        while len(self._charts) < count:
            chart = self._hidden.pop() if self._hidden else None
            if chart is None:
                # a new chart registers itself with the window's layout, so
                # `register` (idempotent) puts it in place of a plain append
                chart = self._create(sync_mode=mode, on_create=on_create,
                                     **kwargs)
            self.register(chart)
        while len(self._charts) > count:
            chart = self._charts.pop()
            self._hide(chart)
            self._hidden.append(chart)

        self._apply_sync(mode)

        if was_tiles:
            # the wrappers are still absolutely positioned from the 2D layout;
            # hand them back to the float layout before sizing the row/column
            self._clear_tiles()

        share = 1 / len(self._charts)
        for chart in self._charts:
            if kind == HORIZONTAL:
                chart.resize(share, 1.0)
            else:
                chart.resize(1.0, share)
        self._kind = kind
        self._divider_options(divider, divider_size, divider_color,
                              divider_hover_color)
        self._apply_dividers()
        return self.charts

    def _clear_tiles(self) -> None:
        """Leave a 2D layout: restore the float geometry of every chart.

        The hidden charts are included too - they keep the absolute styles of a
        previous tiles layout as well, and are reused by a later ``arrange``.
        """
        charts = list(self._charts) + list(self._hidden)
        if not charts:
            return
        ids = ', '.join(chart.id for chart in charts)
        self.win.run_script(f'''
            Lib.clearLayoutTiles(
                {js_value(self._id)},
                [{ids}]
            )
        ''', run_last=True)

    def arrange_tiles(self, tiles, sync: SYNC = SYNC_NONE,
                      on_create=None, dividers: bool = False,
                      **kwargs) -> List:
        """Lay the charts out as **arbitrary rectangles** (2D).

        ``tiles`` is an ordered list of ``(width, height)`` fractions (0..1),
        e.g. TradingView-style 2D layouts::

            layout.arrange_tiles([(1.0, 0.5), (0.5, 0.5), (0.5, 0.5)])
            #   上 1 满宽 + 下 2 并排
            layout.arrange_tiles([(0.5, 0.5), (0.5, 0.5), (1.0, 0.5)])
            #   上 2 并排 + 下 1 满宽

        Missing charts are created (``on_create`` called for each), extra ones
        are hidden, exactly like :meth:`arrange`. Each chart gets its own
        ``resize(width, height)`` — the page flows them in order, so the order
        of ``tiles`` matters.

        Draggable dividers are **off** by default (they assume a single row /
        column); pass ``dividers=True`` only for a plain row/column.
        """
        tiles = [(float(w), float(h)) for w, h in tiles]
        if not tiles:
            raise ValueError('tiles must not be empty')
        if not self._charts:
            raise ValueError(
                'the layout has no chart yet: create a chart (or call '
                'layout.register(chart)) before arranging charts')

        mode = _sync_mode(sync)
        count = len(tiles)
        while len(self._charts) < count:
            chart = self._hidden.pop() if self._hidden else None
            if chart is None:
                chart = self._create(sync_mode=mode, on_create=on_create,
                                     **kwargs)
            self.register(chart)
        while len(self._charts) > count:
            chart = self._charts.pop()
            self._hide(chart)
            self._hidden.append(chart)

        self._apply_sync(mode)
        # 排成 (x, y, w, h)（按行流式：放不下就换行 ✓），再交给 JS 绝对定位 ✓ ——
        # 老路（只设 width/height 靠 float 流）在换布局后会残留旧尺寸 ✗，而且
        # 竖向排列 / 2D 都排不出来 ✓。
        self._tiles = tiles
        self._tiles_dividers = bool(dividers)
        self._apply_tiles_js()
        for chart, (width, height) in zip(self._charts, tiles):
            # 兜底：JS 不可用时至少把尺寸写对 ✓
            chart.resize(width, height)
        # 注意：**不能**把 ``_kind`` 设成 ``'tiles'`` —— ``single()`` /
        # ``horizontal()`` 会把他当 kind 传给 ``arrange``，于是抛
        # ``kind must be 'horizontal' or 'vertical', not 'tiles'`` ✗。
        # tiles 规格另存一份即可 ✓。
        self._kind = None
        # 分割条由 `setLayoutTiles` 在 JS 侧按 tile 间隙建 ✓（见上），
        # 这里不要再走 float 版的 `_apply_dividers` ✗（会叠一层错的）。
        self._divider_options(bool(dividers))
        return self.charts

    def _apply_tiles_js(self) -> None:
        """把当前的 tiles 规格 + 分割条配色重新下发给 JS 绝对定位层 ✓。

        ``arrange_tiles`` 会用一次；主题切换时 ``set_divider(color=…)`` 再用一次
        —— 否则浅色主题下间隔条还是深色 ✗。
        """
        if not self._tiles:
            return
        base = _flow_tiles(self._tiles)
        ids = ', '.join(chart.id for chart in self._charts)
        gap = self.divider_size if self._tiles_dividers else 0
        self.win.run_script(f'''
            Lib.setLayoutTiles(
                {js_value(self._id)},
                [{ids}],
                {js_value(base)},
                {js_value(gap)},
                {js_value(self.divider_color)},
                {js_value(self.divider_hover_color)}
            )
        ''', run_last=True)

    def horizontal(self, count: int = 2, **kwargs) -> List:
        """左右布局：`count` 张并排（默认在右侧加一张，彼此独立）。

        ``sync=True`` 让它们与第一张图联动平移 / 缩放 / 十字线，
        ``sync='crosshair'`` 只联动十字线。
        """
        return self.arrange(HORIZONTAL, count, **kwargs)

    def vertical(self, count: int = 2, **kwargs) -> List:
        """上下布局：`count` 张上下排（默认在下方加一张，彼此独立）。

        ``sync=True`` 让它们与第一张图联动平移 / 缩放 / 十字线，
        ``sync='crosshair'`` 只联动十字线。
        """
        return self.arrange(VERTICAL, count, **kwargs)

    def single(self, kind: Optional[KIND] = None, **kwargs) -> List:
        """Collapse back to one full-size chart (the others are hidden)."""
        # ``_kind`` 可能是 None（比如刚跑过 ``arrange_tiles`` ✓），
        # 也绝不能把 'tiles' 之类的东西传下去 ✗。
        current = self._kind if self._kind in (HORIZONTAL, VERTICAL) else None
        self._kind = kind or current
        return self.arrange(self._kind or HORIZONTAL, 1, **kwargs)

    def set_divider(self, enabled: Optional[bool] = None,
                    size: Optional[int] = None,
                    color: Optional[str] = None,
                    hover_color: Optional[str] = None) -> 'Layout':
        """Restyle / show / hide the draggable separators and redraw them."""
        self._divider_options(enabled, size, color, hover_color)
        if self._kind is not None:
            self._apply_dividers()
        elif self._tiles:
            # tiles 布局（``_kind`` 是 None）的间隔条由 setLayoutTiles 画，
            # 换了颜色要重新下发一次 ✓（否则浅色主题下间隔条还是深色 ✗）
            self._apply_tiles_js()
        return self

    def _divider_options(self, enabled=None, size=None, color=None,
                         hover_color=None) -> None:
        if enabled is not None:
            self.divider = bool(enabled)
        if size is not None:
            self.divider_size = size
        if color is not None:
            self.divider_color = color
        if hover_color is not None:
            self.divider_hover_color = hover_color

    def _apply_dividers(self) -> None:
        """Hand the charts to the JS splitter: it subtracts the divider space
        out of the page and lets the user drag it between neighbours."""
        show = self.divider
        ids = ', '.join(chart.id for chart in self._charts)
        size = self.divider_size if show else 0
        self.win.run_script(f'''
            Lib.setLayoutDividers(
                {js_value(self._id)},
                [{ids}],
                {js_value(self._kind or HORIZONTAL)},
                {size},
                {js_value(self.divider_color)},
                {js_value(self.divider_hover_color)},
                {js_value(self._callback_id)}
            )
        ''', run_last=True)

    def _on_drag(self, *shares: str) -> None:
        """A divider was dragged: adopt the shares the JS side reports."""
        axis = 'height' if self._kind == VERTICAL else 'width'
        for chart, share in zip(self._charts, shares):
            try:
                setattr(chart, f'_{axis}', float(share))
            except (TypeError, ValueError):
                return

    # ------------------------------------------------------------ internal
    def _apply_sync(self, mode: Optional[str]) -> None:
        """Link (or unlink) every visible chart with the anchor chart."""
        anchor = self.charts[0]
        for chart in self._charts[1:]:
            current = self._synced.get(chart)
            if current == mode:
                continue
            if mode is None:
                if current is not None:
                    anchor.unsync(chart)
                    self._synced.pop(chart, None)
                continue
            # `sync` replaces the previous link in JS, so switching between
            # 'crosshair' and 'full' cannot stack handlers
            anchor.sync(chart, crosshairs_only=mode in (SYNC_CROSSHAIR,
                                                        SYNC_TIME))
            self._synced[chart] = mode
        self._mode = mode
        # ★ `time` 模式：十字线用 bundle 的 crosshair 联动，**缩放 / 平移**按
        #   "可见时间区间"联动（不同根数的图逻辑区间对不上 ✗）
        try:
            self.set_time_sync(mode == SYNC_TIME)
        except Exception:                                        # noqa: BLE001
            ...

    def set_time_sync(self, enabled: bool = True,
                      charts: Optional[List] = None) -> None:
        """联动各图的**可见时间区间**（缩放 / 平移）✓

        多周期图（1 分钟 10000 根 vs 5 分钟 2000 根）、或者**两个不同合约**
        都没法直接用"逻辑区间"联动：同一个逻辑位置在两张图上是不同时间 ✗。
        这里订阅 `timeScale().subscribeVisibleTimeRangeChange`，把 `{from, to}`
        换算成对方自己的**逻辑坐标**再套上去 → 同一时刻始终对齐 ✓

        四个关键点（用户 2026-11-27：拖一格，另一格"回弹 / 跑到看不见的地方" ✗）：

        1. **时间轴参数对齐**：主图 python 侧设了 `min_bar_spacing=0.005`（能看全
           10000 根），新开的格子却是引擎默认 `0.5`（最多 ~2800 根）→ 两格的
           "最远缩放"不同，**初始化就对不上**，联动还会被夹住；
        2. **初始对齐**：装好联动后先把锚点那格的可见区间推给其它格（以前只在
           "用户动了"时才推 → 初始化时十字线就不在同一垂直线上 ✗）；
        3. **只有鼠标所在那一格驱动**（`driver`）：以前是"谁变了谁推"→ 两格
           互推，被引擎裁剪过的那格把对方拽回自己的右端；
        4. 推给对方的不是 `setVisibleRange`（会被夹到数据范围，右端贴最后
           一根 ✗），而是 `timeToCoordinate()` + `coordinateToLogical()`
           **精确换算成对方的逻辑坐标**（跳空也准；两端超出数据时按斜率外推，
           逻辑坐标可以超出数据 → 右侧留白也一致 ✓）。

        `enabled=False` 会拆掉订阅（设置菜单「图表联动（关）」用它）。
        """
        charts = list(charts if charts is not None else self._charts)
        # 关闭时哪怕只剩一张也要发（把之前的订阅拆掉 ✓）
        if not charts or (enabled and len(charts) < 2):
            return
        ids = ', '.join(chart.id for chart in charts)
        #: 每格的 K 线根数（同根数 → 逻辑区间直接搬，留白 / rightOffset 一致 ✓）
        sizes = []
        for chart in charts:
            try:
                sizes.append(int(len(getattr(chart, 'candle_data', []) or [])))
            except Exception:                                    # noqa: BLE001
                sizes.append(0)
        self.win.run_script(f'''
            (function () {{
              var charts = [{ids}];
              var sizes = {sizes};
              // ---- 拆掉上一次的订阅 / 驱动格监听（反复开关、重排布局 ✓）----
              charts.forEach(function (h) {{
                (h.__pl_time_sync__ || []).forEach(function (fn) {{
                  try {{
                    h.chart.timeScale()
                     .unsubscribeVisibleTimeRangeChange(fn);
                  }} catch (e) {{}}
                }});
                h.__pl_time_sync__ = [];
                var old = h.__pl_time_sync_claim__;
                if (old && old.el) {{
                  (old.types || []).forEach(function (type) {{
                    try {{
                      old.el.removeEventListener(type, old.fn, true);
                    }} catch (e) {{}}
                  }});
                }}
                h.__pl_time_sync_claim__ = null;
              }});
              if (!{jbool(enabled)}) {{ return; }}

              // ① 时间轴参数对齐（★ 用户 2026-11-27 的关键 bug）：
              //   主图在 python 侧设了 `min_bar_spacing=0.005`（能缩到看全
              //   10000 根），而新开出来的格子是引擎默认 `0.5` → 最多只能显示
              //   ~2800 根。两格的"最远缩放"不一样 → **初始化就对不上**，
              //   联动时被夹住的那格看着就是"回弹 / 缩放乱跳" ✗
              var anchor = charts[0];
              var baseOptions = null;
              try {{
                baseOptions = anchor.chart.timeScale().options();
              }} catch (e) {{ baseOptions = null; }}
              if (baseOptions) {{
                charts.forEach(function (h) {{
                  if (h === anchor) {{ return; }}
                  try {{
                    h.chart.timeScale().applyOptions({{
                      rightOffset: baseOptions.rightOffset,
                      minBarSpacing: baseOptions.minBarSpacing,
                      maxBarSpacing: baseOptions.maxBarSpacing,
                      fixLeftEdge: baseOptions.fixLeftEdge,
                      fixRightEdge: baseOptions.fixRightEdge,
                    }});
                  }} catch (e) {{}}
                }});
              }}

              // 把时间窗口套到某一格上：**时间 → 该格自己的逻辑坐标**
              //   * `timeToCoordinate()` + `coordinateToLogical()` = 引擎自己的
              //     映射，**夜盘/节假日跳空也精确**（线性斜率会差几天 ✗）；
              //   * 两端超出数据时才退回"按当前窗口斜率外推"（逻辑坐标可以
              //     超出数据 → 右侧留白一致 ✓，`setVisibleRange` 会被夹 ✗）。
              var applyRange = function (src, dst, from, to) {{
                if (dst === src) {{ return; }}
                var scale = dst.chart.timeScale();
                var iSrc = charts.indexOf(src);
                var iDst = charts.indexOf(dst);
                // 根数优先取 JS 侧缓存（`Candlestick.set()` 每次都会写 ✓），
                // python 侧那次快照只当兜底（布局创建时数据可能还没到）
                var nSrc = src.__pl_bar_count__ || sizes[iSrc] || 0;
                var nDst = dst.__pl_bar_count__ || sizes[iDst] || 0;
                // ★ 两格**根数相同**（同周期 / 同长度数据）→ 逻辑区间直接搬：
                //   连右侧留白（`rightOffset`）都完全一致，十字线严丝合缝 ✓
                //   （按时间换算只能落在"数据范围内"，留白会差几十根 → 差几像素）
                if (nSrc > 1 && nSrc === nDst) {{
                  var sr = null;
                  try {{
                    sr = src.chart.timeScale().getVisibleLogicalRange();
                  }} catch (e) {{ sr = null; }}
                  if (sr) {{
                    try {{
                      scale.setVisibleLogicalRange({{from: sr.from, to: sr.to}});
                      return;
                    }} catch (e) {{}}
                  }}
                }}
                var exact = function (time) {{
                  try {{
                    var coordinate = scale.timeToCoordinate(time);
                    if (coordinate === null || coordinate === undefined) {{
                      return null;
                    }}
                    var logical = scale.coordinateToLogical(coordinate);
                    return (typeof logical === 'number' && isFinite(logical))
                      ? logical : null;
                  }} catch (e) {{ return null; }}
                }};
                var lFrom = exact(from);
                var lTo = exact(to);
                if (lFrom !== null && lTo !== null && lTo > lFrom) {{
                  try {{
                    scale.setVisibleLogicalRange({{from: lFrom, to: lTo}});
                    return;
                  }} catch (e) {{}}
                }}
                var vf = null, vt = null, lf = null, lt = null;
                try {{
                  var vr = scale.getVisibleRange();
                  var lr = scale.getVisibleLogicalRange();
                  if (vr && lr) {{
                    vf = Number(vr.from); vt = Number(vr.to);
                    lf = Number(lr.from); lt = Number(lr.to);
                  }}
                }} catch (e) {{}}
                if (isFinite(vf) && isFinite(vt) && isFinite(lf) && isFinite(lt)
                    && (vt - vf) > 0) {{
                  var slope = (lt - lf) / (vt - vf);
                  try {{
                    scale.setVisibleLogicalRange({{
                      from: lf + (from - vf) * slope,
                      to: lt + (to - vt) * slope,
                    }});
                    return;
                  }} catch (e) {{}}
                }}
                try {{
                  scale.setVisibleRange({{from: from, to: to}});
                }} catch (e) {{}}
              }};

              // ② 初始对齐：把锚点那格的可见区间推给其它格
              //   （以前只在"用户动了"时才推 → **初始化时两格各 fit 各的**，
              //    十字线从一开始就不在同一垂直线上 ✗，用户 2026-11-27）
              try {{
                var anchorRange = anchor.chart.timeScale().getVisibleRange();
                if (anchorRange) {{
                  var aFrom = Number(anchorRange.from);
                  var aTo = Number(anchorRange.to);
                  charts.forEach(function (h) {{
                    applyRange(anchor, h, aFrom, aTo);
                  }});
                }}
              }} catch (e) {{}}

              // ③ 联动：**只有鼠标所在那一格**驱动（避免两格互推 → 回弹 ✗）
              var driver = anchor;
              var TYPES = ['mouseover', 'wheel', 'pointerdown', 'touchstart'];
              charts.forEach(function (h) {{
                if (h.wrapper) {{
                  var claim = function () {{ driver = h; }};
                  TYPES.forEach(function (type) {{
                    h.wrapper.addEventListener(type, claim, true);
                  }});
                  h.__pl_time_sync_claim__ = {{
                    el: h.wrapper, fn: claim, types: TYPES,
                  }};
                }}
                var fn = function (range) {{
                  if (!range || h !== driver) {{ return; }}
                  var from = Number(range.from), to = Number(range.to);
                  if (!isFinite(from) || !isFinite(to)) {{ return; }}
                  charts.forEach(function (dst) {{
                    applyRange(h, dst, from, to);
                  }});
                }};
                h.__pl_time_sync__.push(fn);
                try {{
                  h.chart.timeScale()
                   .subscribeVisibleTimeRangeChange(fn);
                }} catch (e) {{}}
              }});
            }})();
        ''', run_last=True)

    def _create(self, sync_mode: Optional[str] = None, on_create=None,
                **kwargs):
        chart = self.anchor.create_subchart(
            position='left', width=0.5, height=0.5,
            sync=True if sync_mode else None,
            # ★ `time` 模式也只能联动**十字线**：连接的是逻辑区间时，父图
            #   fit 出的 0..10000 会套到子图（2000 根）上 → 子图一片空白 ✗
            #   （缩放/平移由 `set_time_sync()` 按时间区间处理 ✓）
            sync_crosshairs_only=sync_mode in (SYNC_CROSSHAIR, SYNC_TIME),
            **kwargs)
        if sync_mode is not None:
            self._synced[chart] = sync_mode
        hook = self.on_create if on_create is None else on_create
        if hook is not None:
            hook(chart)
        return chart

    @staticmethod
    def _hide(chart) -> None:
        """Park a chart outside the layout: 0x0, still alive and reusable."""
        chart.resize(0, 0)
