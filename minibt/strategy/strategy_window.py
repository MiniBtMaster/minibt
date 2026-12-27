"""P1 骨架：纯 pylightcharts 的策略窗口（bokeh 式布局）。

    ┌──────────────── 页面顶栏 Window.page_topbar() ────────────────┐
    │ 策略：[ CCI ] [ MA ] [ Breakout ]      ← 固定不变，一眼全见     │
    ├──────────────── 图表顶栏 chart.topbar ────────────────────────┤
    │ 合约：[ pp2601 ] [ pp2605 ] [ 回测指标 ] [ 交易记录 ]           │
    │        ↑ 随上层策略动态重建（SwitcherWidget.update_items）      │
    ├───────────────────────────────────────────────────────────────┤
    │ 主图 = 策略的第一个 K 线                                       │
    │ 副图 = 策略其余 K 线 → 权益曲线 → 回撤曲线 → 每笔盈亏（散点）    │
    │        （回测指标页：所有 pane 等高；表格浮在右上角、顶栏下方）  │
    └───────────────────────────────────────────────────────────────┘

* **回测指标**页：策略的每条 K 线各占一个 pane，之后依次是权益、回撤、盈亏散点；
  所有 pane 等高（`BacktestPage.equalise()`），回测数据表固定在**右上角**、并且
  被推到两条顶栏**下面**（不会盖住顶栏）。
* **交易记录**页：居中的分页表格。
* 回测数据**按策略分别登记**（`set_backtest(strategy=..., ...)`），切策略时三个页面
  自动换成该策略的数据。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from base64 import b64decode
import pathlib
import re

from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

_TK_PICK_DIR = (
    "import tkinter as tk\n"
    "from tkinter import filedialog\n"
    "root = tk.Tk()\n"
    "root.withdraw()\n"
    "try:\n"
    "    root.attributes('-topmost', True)\n"
    "except Exception:\n"
    "    pass\n"
    "path = filedialog.askdirectory()\n"
    "root.destroy()\n"
    "if path:\n"
    "    print(path)\n"
)


try:                                       # 作为包的一部分导入（bt.py 用这个）
    from .pages import BacktestPage, ReportPage, StatsTable, TradeRecordsPage
    from ..utils import user_dir as _user_dir
    from ..utils import ensure_user_dir as _ensure_user_dir
except ImportError:                        # 直接按文件路径跑（演示/自测）
    _user_dir = _ensure_user_dir = None
    import importlib.util as _ilu
    import pathlib as _pl

    _spec = _ilu.spec_from_file_location(
        'minibt_pages', _pl.Path(__file__).with_name('pages.py'))
    _pages = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_pages)
    BacktestPage = _pages.BacktestPage
    StatsTable = _pages.StatsTable
    TradeRecordsPage = _pages.TradeRecordsPage
    ReportPage = _pages.ReportPage

#: 第二个顶栏里的两个信息页
INFO_PAGES = ('回测结果', '指标记录')
#: 「账户」页（实时图专用；只有切到本页时才刷新 ✓）
ACCOUNT_PAGE = '账户'

#: 多格「共享一个画线工具」的 JS（`__CELLS__` 由 Python 替换成各 chart.id）
#:
#: 做三件事：
#: 1. `__pl_toolbox_on__`（顶栏开关）+ `__pl_toolbox_active__`（鼠标所在格）
#:    → 只显示那一格的工具箱（视觉上"共用一个"）；
#: 2. 每格把画线工具的 `click / crosshair` 订阅**重绑**到自己图上（页面重建后
#:    订阅会丢，表现为"点了没反应"）；
#: 3. **兜底收点击**：某些环境引擎的 click 合成会丢（用户实测：单击有时不行、
#:    双击有时才行）→ 直接在 canvas 上收 `pointerup`，自己算
#:    `{point, logical, time}` 交给画线工具；引擎这次已回调过（50ms 内）就跳过，
#:    不会重复画点 ✓
_TOOLBOX_SWITCH_JS = r"""
(function () {
  var cells = [__CELLS__];
  window.__pl_toolbox_cells__ = cells;
  if (!window.__pl_toolbox_active__ && cells.length) {
    window.__pl_toolbox_active__ = cells[0].id;
  }
  window.__pl_toolbox_apply__ = function () {
    cells.forEach(function (h) {
      try {
        if (!h || !h.toolBox || !h.toolBox.div) { return; }
        var show = !!window.__pl_toolbox_on__ &&
          h.id === window.__pl_toolbox_active__;
        h.toolBox.div.style.display = show ? 'flex' : 'none';
        var dt = h.toolBox._drawingTool;
        if (!dt || !dt._clickHandler) { return; }
        if (!dt.__pl_onclick_patched__) {
          // ★★ 同一次物理点击只允许**一个点**：引擎合成的 click 和我们的
          //   pointerup 兜底可能**都**送达（顺序不定）→ 起点=终点，画出零长度
          //   的线 ✗（用户 2026-11-26，大周期那格）。这里在**最内层**
          //   `_onClick` 去重：位置几乎相同且在 200ms 内 → 丢掉后到的那个 ✓
          dt.__pl_onclick_patched__ = true;
          var origOnClick = dt._onClick;
          dt._onClick = function (param) {
            var p = param && param.point;
            var now = Date.now();
            var lastPt = dt.__pl_last_pt__;
            if (p && lastPt && (now - (dt.__pl_last_click__ || 0)) < 200 &&
                Math.abs(p.x - lastPt.x) < 4 &&
                Math.abs(p.y - lastPt.y) < 4) {
              return;
            }
            dt.__pl_last_click__ = now;
            dt.__pl_last_pt__ = p ? {x: p.x, y: p.y} : null;
            return origOnClick.call(dt, param);
          };
        }
        if (!dt.__pl_wrapped__) {
          dt.__pl_wrapped__ = true;
          // 记下**引擎当初订阅的那个函数引用**（`_clickHandler` 原始值）——
          // 解绑必须用同一个引用，否则解不掉 ✗
          dt.__pl_orig_click__ = dt._clickHandler;
          var origClick = dt._clickHandler;
          dt._clickHandler = function (param) {
            dt.__pl_last_click__ = Date.now();
            return origClick.call(dt, param);
          };
        }
        // ★ **不再**订阅引擎合成的 click：统一走下面 DOM 的 `pointerup`。
        //   两条都收的话，一次物理点击会送**两个点** → 起点=终点（零长度线 ✗）。
        try { h.chart.unsubscribeClick(dt.__pl_orig_click__); } catch (e) {}
        if (dt._moveHandler) {
          try { h.chart.unsubscribeCrosshairMove(dt._moveHandler); } catch (e) {}
          h.chart.subscribeCrosshairMove(dt._moveHandler);
        }
        if (!h.__pl_canvas_bound__) {
          // ★ 绑在**整张图的 div** 上（不是某个 canvas）：引擎有两张 canvas
          //   （主图 / 价格轴），只绑第一张会收不到真实点击 ✗（实测）
          var host = h.div;
          if (host) {
            h.__pl_canvas_bound__ = true;
            host.addEventListener('pointerup', function (ev) {
              try {
                if (!dt._isDrawing) { return; }
                if (Date.now() - (dt.__pl_last_click__ || 0) < 50) { return; }
                var tgt = (ev.target && ev.target.getBoundingClientRect)
                    ? ev.target : host;
                var rect = tgt.getBoundingClientRect();
                var x = ev.clientX - rect.left;
                var y = ev.clientY - rect.top;
                var ts = h.chart.timeScale();
                var logical = ts.coordinateToLogical(x);
                var time = ts.coordinateToTime(x);
                if (logical === null || logical === undefined) { return; }
                dt._clickHandler({point: {x: x, y: y}, logical: logical,
                                  time: time});
              } catch (e) {}
            }, true);
          }
        }
      } catch (e) {}
    });
  };
  cells.forEach(function (h) {
    try {
      var w = h && h.wrapper;
      if (!w || w.__pl_tb_bound__) { return; }
      w.__pl_tb_bound__ = true;
      ['mouseover', 'touchstart'].forEach(function (type) {
        w.addEventListener(type, function () {
          if (window.__pl_toolbox_active__ === h.id) { return; }
          window.__pl_toolbox_active__ = h.id;
          window.__pl_toolbox_apply__();
          try {
            window.callbackFunction(
              'minibt_toolbox_active' + '_~_' + h.id);
          } catch (e) {}
        }, true);
      });
    } catch (e) {}
  });
  window.__pl_toolbox_apply__();
})();
"""

#: 图表左上角「K 线信息 + 指标标签」的**默认字号**（px）✓
#: （以前是 12 / 库默认 11，用户反馈“字体过小”✗ → 默认改成 **13** ✓；
#: 顶栏「设置 → 字号」仍可随时改 ✓）。
LEGEND_FONT_SIZE = 13


# ---------------------------------------------------------------- 用户设置
#: 用户设置目录：默认存到用户主目录（可写、不随包升级被覆盖）；
#: 可用环境变量 ``MINIBT_SETTINGS`` 覆盖位置。旧版在包内的 setting.json
#: 会自动迁移过来。画线单独一份文件（可能很大，主题/字体变动不应重写它）。
def _as_datetime(values) -> pd.Series:
    """`time` 列 → datetime（**秒 / 毫秒 / 微秒 / 纳秒**都能认 ✓）

    图表的 `candle_data['time']` 是 **epoch 秒**（`AbstractChart._df_datetime_format`
    统一成了 int64 秒）；而策略帧 / CSV 里常常是 datetime 或 int64 纳秒。
    直接 `pd.to_datetime(int)` 会按纳秒解释 → 秒级值变成 1970 ✗
    （用户 2026-11-26：多周期那一格 / 叠加一片空白）。
    """
    series = pd.Series(values) if not isinstance(values, pd.Series) else values
    try:
        if pd.api.types.is_numeric_dtype(series):
            try:
                from pylightcharts.util import infer_time_unit
                unit = infer_time_unit(series)
            except Exception:                                    # noqa: BLE001
                unit = 's'
            return pd.to_datetime(series, unit=unit)
        return pd.to_datetime(series)
    except Exception:                                            # noqa: BLE001
        return pd.to_datetime(series, errors='coerce')


def _resolve_settings_dir() -> pathlib.Path:
    # 与 ``utils.user_dir()`` 保持一致（日志/优化/报告/图表都放同一目录）
    if _user_dir is not None:
        try:
            return pathlib.Path(_user_dir())
        except Exception:
            pass
    env = os.environ.get('MINIBT_SETTINGS')
    if env:
        path = pathlib.Path(env).expanduser()
        return path if path.suffix == '' else path.parent
    return pathlib.Path.home() / '.minibt'


_SETTINGS_DIR = _resolve_settings_dir()
#: 主题/字体等小设置
_SETTINGS_FILE = _SETTINGS_DIR / 'setting.json'
#: 画线单独存一份（可能很大）
_DRAWINGS_FILE = _SETTINGS_DIR / 'drawings.json'
#: 旧版位置（包内，且画线和设置同文件），首次运行时会迁移一次
_LEGACY_SETTINGS_FILE = pathlib.Path(
    __file__).resolve().parent / 'setting.json'
#: 默认设置（theme_color=None 表示用 pylightcharts 主题内置色）
_DEFAULT_SETTINGS = {'theme_color': None, 'font_size': LEGEND_FONT_SIZE,
                     'screenshot_path': ''}


def _read_json_file(path: pathlib.Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json_file(path: pathlib.Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                    encoding='utf-8')


def _ensure_settings_migrated() -> None:
    """把旧版包内的 setting.json（含 drawings）迁移到用户目录，只做一次。"""
    try:
        if not _LEGACY_SETTINGS_FILE.exists():
            return
        if _SETTINGS_FILE.resolve() == _LEGACY_SETTINGS_FILE.resolve():
            return
        if not _SETTINGS_FILE.exists():
            _write_json_file(_SETTINGS_FILE, _read_json_file(
                _LEGACY_SETTINGS_FILE))
        if not _DRAWINGS_FILE.exists():
            legacy = _read_json_file(_LEGACY_SETTINGS_FILE)
            if legacy.get('drawings'):
                _write_json_file(_DRAWINGS_FILE,
                                 dict(legacy.get('drawings') or {}))
    except Exception as error:
        print('[strategy_window] 迁移设置文件失败:', error)


def _read_settings_file() -> dict:
    """读设置文件（只包含 default / user；画线在 drawings.json）。"""
    _ensure_settings_migrated()
    data = _read_json_file(_SETTINGS_FILE)
    data.pop('drawings', None)      # 旧格式残留
    return data


def _write_settings_file(data: dict) -> None:
    data = {k: v for k, v in data.items() if k != 'drawings'}
    _write_json_file(_SETTINGS_FILE, data)


def _read_drawings_file() -> dict:
    _ensure_settings_migrated()
    return _read_json_file(_DRAWINGS_FILE)


def _write_drawings_file(drawings: dict) -> None:
    _write_json_file(_DRAWINGS_FILE, dict(drawings or {}))


def _load_settings() -> dict:
    """返回 {'default': {...}, 'user': {...}}（user 优先，缺项用默认）。"""
    raw = _read_settings_file()
    default = {**_DEFAULT_SETTINGS, **(raw.get('default') or {})}
    user = {**default, **(raw.get('user') or {})}
    return {'default': default, 'user': user}


def _save_user_settings(**settings) -> None:
    """保存用户设置（保留 default / drawings 两段）。"""
    raw = _read_settings_file()
    raw.setdefault('default', dict(_DEFAULT_SETTINGS))
    user = {**_DEFAULT_SETTINGS, **(raw.get('default') or {}),
            **(raw.get('user') or {})}
    user.update(settings)
    raw['user'] = user
    _write_settings_file(raw)


def _restore_default_settings() -> None:
    """恢复默认：把 user 段重置回 default（保留 drawings）。"""
    raw = _read_settings_file()
    raw.setdefault('default', dict(_DEFAULT_SETTINGS))
    raw['user'] = dict(raw['default'])
    _write_settings_file(raw)


#: 「截图」的页面合成脚本（方案 A，不引第三方库）。
#:
#: 引擎的 `takeScreenshot()` 只含各个 pane，DOM 覆盖层（图例、顶栏、回测指标 /
#: 交易记录的 HTML 表格）不在里面。这里把图表容器整棵子树 + 顶栏重绘到同一张
#: 画布上：
#:
#:   * 背景：每个元素的 `getComputedStyle().backgroundColor`；
#:   * 文字：按**直接文本节点**取（不能只看叶子 —— 图例的名称/数值在多层
#:     span 里），用真实的 font-size/family/weight/color/textAlign 排布；
#:   * 边框：只画 TD/TH（表格），避免嵌套重复描边；
#:   * 图标：`<svg>` 里的 path / circle / line / polyline 用 `Path2D` 描出来
#:     （图例的眼睛、删除 X 就是这么画的）；
#:   * 完全落在区域外的元素跳过，所以大表格也只画可见部分。
#:
#: `CHART` 会替换成 `window.<chart.id>`，`WITH_TOPBAR` 替换成 true/false。
_SCREENSHOT_JS = """
;(() => {
    const host = CHART.div || document.body;
    const shot = CHART.chart.takeScreenshot();
    const chartRect = host.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    const transparent = (value) => !value || value === 'transparent'
        || value === 'rgba(0, 0, 0, 0)';
    const NONE = new Set(['none', '', null, undefined]);

    const collect = (selectors) => {
        const found = [];
        for (const selector of selectors) {
            for (const node of document.querySelectorAll(selector)) {
                const style = getComputedStyle(node);
                if (style.display === 'none' || style.visibility === 'hidden') {
                    continue;
                }
                const box = node.getBoundingClientRect();
                if (box.width < 0.5 || box.height < 0.5) continue;
                found.push(node);
            }
        }
        return found;
    };
    const panels = collect(['[data-pylightcharts-panel]']);
    const legend = collect(['div.legend', '[class*="legend"]']);
    const topbars = collect(WITH_TOPBAR ? ['div.topbar'] : []);
    const nodes = panels.concat(legend, topbars);

    let left = chartRect.left;
    let top = chartRect.top;
    let right = chartRect.right;
    let bottom = chartRect.bottom;
    for (const node of nodes) {
        const box = node.getBoundingClientRect();
        left = Math.min(left, box.left);
        top = Math.min(top, box.top);
        right = Math.max(right, box.right);
        bottom = Math.max(bottom, box.bottom);
    }
    const width = Math.max(right - left, 1);
    const height = Math.max(bottom - top, 1);

    const out = document.createElement('canvas');
    out.width = Math.max(1, Math.round(width * ratio));
    out.height = Math.max(1, Math.round(height * ratio));
    const ctx = out.getContext('2d');
    ctx.scale(ratio, ratio);
    ctx.drawImage(shot, chartRect.left - left, chartRect.top - top,
                  chartRect.width, chartRect.height);

    const paint = (node) => {
        const style = getComputedStyle(node);
        if (style.display === 'none' || style.visibility === 'hidden') return;
        if (style.opacity === '0') return;
        const box = node.getBoundingClientRect();
        if (box.width < 0.5 || box.height < 0.5) return;
        const x = box.left - left;
        const y = box.top - top;
        if (x > width || y > height
            || x + box.width < 0 || y + box.height < 0) return;

        if (!transparent(style.backgroundColor)) {
            ctx.fillStyle = style.backgroundColor;
            ctx.fillRect(x, y, box.width, box.height);
        }
        const tag = node.tagName;
        if (tag === 'TD' || tag === 'TH') {
            const line = parseFloat(style.borderTopWidth) || 0;
            if (line > 0 && style.borderTopStyle !== 'none') {
                ctx.strokeStyle = style.borderTopColor;
                ctx.lineWidth = line;
                ctx.strokeRect(x + line / 2, y + line / 2,
                               Math.max(box.width - line, 0),
                               Math.max(box.height - line, 0));
            }
        }

        // 文字：逐个**文本节点**取它自己的矩形（Range），这样图标/色块与
        // 文字之间是布局里的真实间距，不会把文字画到父容器左边缘压住色块。
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'left';
        const size = parseFloat(style.fontSize) || 12;
        ctx.font = (style.fontWeight || '400') + ' ' + size + 'px '
            + style.fontFamily;
        ctx.fillStyle = style.color;
        for (const child of node.childNodes) {
            if (child.nodeType !== 3) continue;
            const content = (child.textContent || '').trim();
            if (!content) continue;
            const range = document.createRange();
            range.selectNodeContents(child);
            const spot = range.getBoundingClientRect();
            if (spot.width < 0.5 && spot.height < 0.5) continue;
            ctx.fillText(content, spot.left - left, spot.top - top + spot.height / 2);
        }
        for (const child of node.children) paint(child);
    };

    paint(host);
    for (const node of panels) paint(node);
    for (const node of topbars) paint(node);
    return out.toDataURL('image/png');
})()
"""


def _num_text(value, decimals: int = 2) -> str:
    """数值 → 固定小数位文本（空 / NaN → 空串 ✓）"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ''
    if number != number:
        return ''
    return f'{number:.{decimals}f}'


def _int_text(value) -> str:
    try:
        return str(int(float(value)))
    except (TypeError, ValueError):
        return ''


def _clock_text(value) -> str:
    """时间 → ``HH:MM:SS``（datetime / 字符串 / 时间戳都认 ✓）"""
    if value is None:
        return ''
    text = str(value).strip()
    if not text:
        return ''
    if ' ' in text or 'T' in text:
        return text.replace('T', ' ').split(' ')[-1][:8]
    try:
        number = float(text)
    except (TypeError, ValueError):
        return text[:19]
    while number > 10 ** 17:              # 纳秒 → 秒
        number /= 1e9
    try:
        import pandas as _pd
        return _pd.Timestamp(number, unit='s').strftime('%H:%M:%S')
    except Exception:                                            # noqa: BLE001
        return text[:19]


def make_frame(rows: int = 300, seed: int = 3,
               start: float = 6000.0) -> pd.DataFrame:
    """演示/测试用的随机 K 线。"""
    rng = np.random.default_rng(seed)
    index = pd.date_range('2024-01-01', periods=rows, freq='D')
    close = start * np.exp(np.cumsum(rng.normal(0.0004, 0.012, rows)))
    open_ = close * (1 + rng.normal(0, 0.004, rows))
    return pd.DataFrame({
        'time': index, 'open': open_.round(2),
        'high': (np.maximum(open_, close) * 1.008).round(2),
        'low': (np.minimum(open_, close) * 0.992).round(2),
        'close': close.round(2),
        'volume': np.abs(rng.normal(900, 200, rows)).round(),
    })


def _in_notebook() -> bool:
    """是否**真的**在 Jupyter/IPython kernel 里（而不是普通脚本）。

    不能只看"能不能 import IPython"：在普通脚本里 ``display(IFrame(...))``
    不会报错，只会打印一个 ``<IPython.lib.display.IFrame object at ...>``
    —— 既没有嵌图，也没有开浏览器。所以必须确认是 ZMQInteractiveShell。
    """
    try:
        from IPython import get_ipython
        shell = get_ipython()
        return (shell is not None
                and shell.__class__.__name__ == 'ZMQInteractiveShell')
    except Exception:
        return False


class StrategyWindow:
    """一个窗口里：策略顶栏 + 动态合约顶栏 + K 线/回测页面。"""

    def __init__(self, strategies: Sequence[str],
                 contracts: Callable[[str], Sequence[str]],
                 width: int = 1280, height: int = 860,
                 title: str = 'minibt - 策略窗口',
                 loader: Optional[Callable[[str, str], pd.DataFrame]] = None,
                 on_info: Optional[Callable[['StrategyWindow'], None]] = None,
                 panes: Optional[Dict[str, Sequence[str]]] = None,
                 overlays: Optional[Dict[str, Sequence[str]]] = None,
                 info_pages: bool = True,
                 browser: bool = False, live: bool = False,
                 port: int = 0, jupyter: bool = False,
                 extra_settings: Optional[
                     List[tuple]] = None,
                 theme: str = 'dark',
                 toolbox: bool = False,
                 grid: bool = False,
                 y_margin: Optional[tuple] = None,
                 bars: str = 'both',
                 live_tools: bool = False):
        self.strategies = list(strategies)
        self.contracts_of = contracts
        self.loader = loader or self._default_loader
        self.on_info = on_info
        #: Jupyter 单元格内联模式
        self._jupyter = bool(jupyter)
        #: 初始是否显示画线工具（由策略 toolbox / config.toolbox 传入）
        self.toolbox_initial = bool(toolbox)
        #: 是否显示网格线（由策略 config.grid 传入，默认关闭）
        self._grid = bool(grid)
        #: 页面顶栏会显示策略名 → 图例里**不再重复**策略名 ✗；
        #: `bars != 'both'`（页面顶栏被隐藏，如 btplot）时保留 —— 否则图表上
        #: 就完全没有策略名了 ✓
        self._strategy_in_legend = str(bars) != 'both'
        #: 价格轴上下余量 ``(top, bottom)``（0..1，也可传单个 float）；
        #: 不传时由 ``resolve_y_margin`` 给默认值（``DEFAULT_Y_MARGIN`` = **0.1** ✓）
        from ..utils import normalise_y_margin
        self._y_margin = normalise_y_margin(y_margin)
        #: 「设置」菜单里模式专属的项：``[(文字, 回调), ...]``
        #: （回测 → 重置；实时 → 断开连接）
        self._extra_settings = list(extra_settings or [])
        self._settings_handlers = {label: func
                                   for label, func in self._extra_settings}
        self._live = bool(live)
        self._browser = bool(browser)
        #: 主题切换后的回调（RealtimeChart 用它重设指标颜色）
        self.on_theme: Optional[Callable[[], None]] = None
        self.panes = dict(panes or {})
        self.overlays = dict(overlays or {})
        #: 是否带"回测结果 / 回测指标 交易记录"两个信息页（实时图不需要）
        self.info_pages = bool(info_pages)
        #: 是否提供「账户」页（回测默认有；实时图由 RealtimeChart 打开 ✓）
        self.show_account_page = bool(info_pages)
        #: 「账户」tab 是否已创建 —— **只有点了顶栏「账户」按钮才建** ✓
        #: （用户 2026-11-26：不想一进来就多一个账户页签）
        self._account_tab_open: bool = False
        #: True = 账户数据由 LiveTools 喂（实时）；False = 用回测权益曲线 ✓
        self.account_page_live = False
        #: 账户页「刷新」按钮 → 实时数据源（RealtimeChart 注入 ✓）
        self.on_account_refresh = None
        #: 「账户」页实例（懒建；切到该页才建 ✓）
        self.account_page = None
        self.strategy = self.strategies[0] if self.strategies else ''
        self.contract = ''
        #: 最近一次显示的**合约**。信息页里 `self.contract` 是页面名（如
        #: "回测结果"），不能拿它判断"主图上现在是哪个合约"
        self._kline_contract: str = ''
        self.pane_series: List = []          # 指标副图的系列
        #: [(指标名, 窗口期), ...] —— 与 `pane_series` 一一对应
        self.pane_specs: List = []
        self.overlay_series: List = []       # 主图叠加指标（画在 K 线上）
        #: [(指标名, 窗口期), ...] —— 与 `overlay_series` 一一对应
        self.overlay_specs: List = []
        self.contract_panes: List = []       # 回测指标页里"其余 K 线"的系列
        #: 累计登记（只增不减）：清理时用它兜底，确保不留下孤儿 pane
        self._all_contract_panes: List = []
        #: 多周期（K 线 `ismain=True`）的**提供者**：`contract -> [其它周期合约]`
        #: 由 `RealtimeChart` 注入；返回的合约会**叠加画在主图**上（同一页 ✓）
        self.ismain_contracts = None
        #: 已画在主图上的多周期蜡烛系列（`{合约: series}`）
        self.ismain_series: Dict[str, Any] = {}
        #: 画线**跨周期共享**（同一合约的 1 分钟 / 5 分钟画一次两边都有）——
        #: 默认开；不想要就在策略里 `self.link_drawings = False` ✓
        self.link_drawings: bool = True
        #: `{symbol: [合约名, ...]}`（同合约不同周期的格子）—— `_drawing_groups()`
        self._draw_groups: Dict[str, List[str]] = {}
        #: 多格布局是否**联动**（缩放 / 平移 / 十字线）——默认开；
        #: 顶栏「设置」菜单里的「图表联动（开 / 关）」改它 ✓（用户 2026-11-26）
        self.link_charts: bool = True
        #: 多周期布局：
        #: * `'grid'`（默认）—— 每一条 `ismain` 的 K 线**各占一格**，
        #:   按 `multi_period.grid_tiles()` 的默认布局排（2 左右 / 3 上 1 下 2 /
        #:   4 四宫格，和 desk 加载策略的默认布局一致 ✓）；
        #: * `'overlay'` —— 叠加画在主图价格轴上（同一页）；
        #: * `'pane'`    —— 独立 pane，放在主图**上方**。
        self.multi_period_layout: str = 'grid'
        #: 主图 K 线所在的 pane 下标（`pane` 模式下多周期 pane 在其上方 → 会变）
        self._main_pane_index: int = 0
        #: 策略名 → 策略对象（多周期指标要用它取 `_btindicatordataset` ✓）
        self.strategy_lookup: Optional[Callable[[str], Any]] = None
        #: 多周期 K 线自己的指标（`{合约: (IndicatorManager, specs)}`）
        self.ismain_indicator_managers: Dict[str, Any] = {}
        #: `grid` 模式的**每一格**：`{合约: 子图}`（第 1 格 = 主图 `self.chart` ✓）
        self.ismain_grid: Dict[str, Any] = {}
        #: 每格上一次喂了几根（回放：长度没变就只 update 最后一根 ✓）
        self._ismain_grid_len: Dict[str, int] = {}
        #: 这些多周期合约属于哪个主合约（只在主合约页叠加 ✓）
        self._ismain_for: str = ''
        self.backtests: Dict[str, Dict[str, Any]] = {}
        self.backtest: Optional[BacktestPage] = None
        self.report: Optional[ReportPage] = None     # 回测指标+交易记录 HTML 报表
        self.info_page = INFO_PAGES[0]
        self._info_shown = False
        self._equalised = False               # 下次进回测页重新设高度比
        #: 程序性调用 `topbar[...].set(...)` / `update_items(...)` 时置真：
        #: 这些都会**异步**触发回调，不挡住就会来回重建（画面不停闪）
        self._switching = False
        #: 每个页面（合约 / 信息页）离开前记住的可见 K 线根数
        self._view_ranges: Dict[str, int] = {}
        #: 切合约/重建期间收到的「可视范围变化」事件要忽略（那是过渡态 ✗）：
        #: 计数式锁，允许嵌套（外层 RealtimeChart 与这里可能都锁一层 ✓）
        self._view_lock_depth: int = 0
        #: JS 侧 ``subscribeVisibleLogicalRangeChange`` 是否已接好（幂等 ✓）
        self._view_tracking: bool = False
        #: 当前主题名与用户选的主题色（顶栏按下色 / 十字线标签背景）
        #  由策略 ``config.theme`` / ``self.theme`` 传入；默认深色。
        self._theme_name: str = ('light'
                                 if str(theme).strip().lower().startswith('light')
                                 else 'dark')
        _settings = _load_settings()
        self._accent: Optional[str] = _settings['user'].get('theme_color')
        self._font_size: int = int(
            _settings['user'].get('font_size', LEGEND_FONT_SIZE)
            or LEGEND_FONT_SIZE)
        #: 截图保存目录（空 = 未设置，点「截图」时先弹设置）
        self._screenshot_path: str = str(
            _settings['user'].get('screenshot_path') or '')
        #: 截图是否连两条顶栏一起截（图例始终包含）
        self.screenshot_with_topbar: bool = False

        if jupyter:
            # Jupyter：用**本地 SSE 服务**承载（而不是静态 JupyterChart）——
            # 只有 live 页面才有 JS→Python 的回调通道，两个顶栏/页面/按钮才生效；
            # 配合 `_show_in_jupyter` 的 width='100%' iframe 自适应窗口宽度。
            from pylightcharts import BrowserChart
            self.chart = BrowserChart(width=width, height=height,
                                      live=True, port=port)
            # 兜底：有些环境拖动 iframe 边界不会在子窗口触发 `resize`，
            # 用 ResizeObserver 主动 reLayout，保证图表跟着 iframe 一起缩放。
            try:
                self.chart.run_script(
                    "if (!window.__pl_resize_obs__) {"
                    " window.__pl_resize_obs__ = new ResizeObserver(function(){"
                    "   try { Lib.Handler.reLayoutAll(); } catch(e){} });"
                    " window.__pl_resize_obs__.observe(document.documentElement);"
                    " window.__pl_resize_obs__.observe(document.body);"
                    "}")
            except Exception as error:
                print('[strategy_window] 注入 resize observer 失败:', error)
        elif browser:
            # 网页版：静态（回测）或 live=True（实时/回放，SSE 推送）
            from pylightcharts import BrowserChart
            self.chart = BrowserChart(width=width, height=height,
                                      live=live, port=port)
        else:
            # ★ 懒导入：desk 的回测图表只用 HeadlessChart，不需要 Qt Chart。
            #   顶层 import 会让策略回测页被无关的 Chart 导入拖累（用户实测 ✗）。
            from pylightcharts import Chart
            self.chart = Chart(width=width, height=height, title=title)
        # 放宽时间轴的“最小柱间距”：默认 0.5px 会使命中（键盘/滚轮）缩小时最多只能
        # 看到 宽/0.5 根 K 线（例如 1000px → 2000 根），10,000 根的分钟线就永远框不全。
        # 调小之后 `fit()` 之外的缩放也能覆盇全部数据。
        try:
            # right_offset：最后一根 K 线与右边缘留 20 根的距离（10~30 都行）
            self.chart.time_scale(right_offset=20, min_bar_spacing=0.005)
        except Exception as error:
            print('[strategy_window] time_scale(min_bar_spacing) 失败:', error)
        self.chart.legend(visible=True, font_size=self._font_size,
                          text=self.strategy if self._strategy_in_legend else '')
        # 初始主题（策略 config/self.theme，默认 dark）；放在加载数据之前，
        # 避免对空数据再做一次成交量重发（之前的顺序会让 set_strategy 先 set
        # 全量数据，主题再重发一次成交量）。
        self.chart.win.theme(self._theme_name)
        # 用户保存过的主题色优先于默认
        if self._accent:
            self.chart.win.theme(
                self._theme_name, active_background=self._accent,
                crosshair_label=self._accent)
        self._apply_grid()          # 网格线（config.grid，默认关闭）
        # 上层：策略（页面顶栏，固定不变）+ 右上角「画线工具/主题/设置」
        self.page_bar = self.chart.win.page_topbar()
        self.page_bar.switcher('strategy', tuple(self.strategies) or ('-',),
                               align='left', func=self._on_strategy)
        # 实时图专属按钮（买卖盘 / 二级报价）—— 放在「画线工具」**左边** ✓
        # 回调由 RealtimeChart 注入（``on_toggle_order_book`` / ``on_toggle_depth``）
        self.on_toggle_order_book = None
        self.on_toggle_depth = None
        if live_tools:
            self.page_bar.button('orderbook', '买卖盘', toggle=True,
                                 align='right', func=self._on_order_book)
            self.page_bar.button('depth', '二级报价', toggle=True,
                                 align='right', func=self._on_depth)
        # ★ 全局「账户」页（所有策略共用一页，用户要求 ✓）
        self.page_bar.button('account', '账户',
                             align='right',
                             func=self._on_topbar_account)
        self.page_bar.button('drawing', '画线工具', toggle=True, align='right',
                             func=self._on_drawing)
        self.page_bar.menu('theme', ('深色', '浅色'),
                           default='深色' if self._theme_name == 'dark' else '浅色',
                           align='right', func=self._on_theme)
        self._base_settings_items = [
            '主题色', '截图路径设置', '清空当前画线',
            '清空所有画线', '字体变大', '字体变小',
            # 多格布局（多周期 / 多合约）的**联动**开关（用户 2026-11-26）：
            # 缩放 / 平移 / 十字线一起联动，默认开；关掉后各图各管各的 ✓
            '图表联动（开）', '图表联动（关）', '恢复默认']
        #: 「设置」菜单完整项（基础项 + 模式专属项）
        self._settings_items = self._base_settings_items + [
            label for label, _ in self._extra_settings]
        self.page_bar.menu('settings', tuple(self._settings_items),
                           default='设置', align='right',
                           func=self._on_settings_menu)
        self.page_bar.button('shot', '截图', align='right',
                             func=self._on_screenshot)
        self._set_button_tooltip('drawing', '显示 / 隐藏画线工具', '画线工具')
        self._set_button_tooltip('theme', '切换深色 / 浅色主题',
                                 '深色' if self._theme_name == 'dark' else '浅色')
        self._set_button_tooltip('settings', '主题色、截图路径、字体等设置', '设置')
        self._set_button_tooltip('shot', '截图当前页面（Ctrl+S）', '截图')
        try:                                  # 快捷键：Ctrl+S 截图
            self.chart.hotkey('ctrl', 's', self._on_screenshot)
        except Exception as error:
            print('[截图] 注册快捷键失败:', error)
        # 下层：当前策略的合约 + 两个信息页（随策略动态重建）
        self.chart.topbar.switcher('contract', tuple(self._bar_items()),
                                   align='left', func=self._on_contract)
        self._setup_toolbox()                # 画线工具（只作用于 K 线图）
        self._apply_topbar_gap()             # 顶栏控件间距 5px
        self.set_strategy(self.strategy)
        self._apply_font()                    # 应用用户保存的字体大小
        # 顶栏显隐：'both'（默认）/ 'chart'（只留图表顶栏）/ 'none'（都不要）。
        # 隐藏后必须 `Lib.Handler.reLayoutAll()` 重新按“窗口高 - 可见顶栏高”
        # 算图表高度，否则图表仍按“带顶栏”的高度排布，底部会留 1~2 个顶栏的空隙。
        if bars in ('chart', 'none'):
            try:
                self.page_bar._create()
                self.page_bar.run_script(
                    f"{self.page_bar.id}._div.style.display = 'none'")
            except Exception as error:
                print('[strategy_window] 隐藏页面顶栏失败:', error)
        if bars == 'none':
            try:
                self.chart.topbar._create()
                self.chart.topbar.run_script(
                    f"{self.chart.topbar.id}._div.style.display = 'none'")
            except Exception as error:
                print('[strategy_window] 隐藏图表顶栏失败:', error)
        if bars != 'both':
            try:
                # 等一帧让 display:none 生效后再重排
                self.chart.win.run_script(
                    'requestAnimationFrame(function () {'
                    '  try { Lib.Handler.reLayoutAll(); } catch (e) {}'
                    '});')
            except Exception as error:
                print('[strategy_window] 顶栏隐藏后重排失败:', error)

    # ------------------------------------------------------------------ 数据
    @staticmethod
    def _default_loader(strategy: str, contract: str) -> pd.DataFrame:
        return make_frame(seed=abs(hash((strategy, contract))) % 97 + 1)

    def _bar_items(self) -> List[str]:
        """第二个顶栏的项：**当前策略**的合约（+ 信息页 / 账户页）。

        * `grid` 模式下，`ismain` 的多周期 / 其它合约已经**并进第 1 个合约那一页**
          → 不再单独占一页（用户 2026-11-26）；
        * 「账户」也作为这一栏的**一个 tab**（用户 2026-11-26：以前只是右侧按钮
          + 盖在图表上的浮层，切进去就回不来了 ✗）—— 和「回测结果 / 指标记录」
          一样是页面，点合约 tab 就切回图表 ✓
        """
        items = [*self.contracts_of(self.strategy)]
        if items and str(self.multi_period_layout).lower() == 'grid':
            merged = set(self._ismain_contracts_for(items[0]))
            if merged:
                kept = [item for item in items if item not in merged]
                items = kept or items
        if self.info_pages and self._has_backtest():
            items += list(INFO_PAGES)
        # 账户页也是 tab，但**懒创建**：只有点过顶栏「账户」按钮才出现在栏里 ✓
        if (bool(getattr(self, 'show_account_page', False))
                and bool(getattr(self, '_account_tab_open', False))
                and ACCOUNT_PAGE not in items):
            items.append(ACCOUNT_PAGE)
        # ★ 「账户」页**不再挂在这里**（每换一个策略就多一个账户页 ✗）——
        #   账户是**全局**的，统一放到顶栏一个独立按钮（见 `page_bar['account']`）
        return items

    def _has_backtest(self, strategy: Optional[str] = None) -> bool:
        """当前策略是否有回测数据（有才显示两个信息页）。

        有非空交易记录**或**权益曲线**真的变化过**才算有。

        ★ 无 ``next`` / 不交易的策略（纯指标，如 ``RollingVolumeProfile``）回测
        循环照跑，会得到一条**恒定等于期初资金**的权益曲线 —— 那不是“回测
        数据”，不该因此多出「回测结果 / 指标记录」两页 ✗（用户反馈 ``vp.py``
        的四个纯 VP 策略都出现了这两页）。
        """
        data = self.backtests.get(strategy or self.strategy)
        if not data:
            return False
        trades = data.get('trades')
        if trades is not None and len(trades) > 0:
            return True
        equity = data.get('equity')
        if equity is None:
            return False
        # 平权益（nunique == 1）= 没交易过 → 不算回测数据
        try:
            column = (equity['value']
                      if 'value' in getattr(equity, 'columns', [])
                      else equity.iloc[:, -1])
            return bool(pd.Series(column).nunique() > 1)
        except Exception:                                        # noqa: BLE001
            return True

    def _refresh_contract_bar(self) -> None:
        """第二个顶栏的项可能变了（信息页从无到有/从有到无），原地重建。

        选项没变就直接返回：回放时 `refresh_every=1` 会每根都调 `set_backtest`，
        每根重建 switcher 会把按钮点没了/选中被重置，看起来就是“切页失败”。
        """
        items = self._bar_items()
        if getattr(self, '_bar_cache', None) == items:
            return
        self._bar_cache = list(items)
        self._switching = True
        try:
            self._contract_widget().update_items(*items)
        finally:
            self._switching = False
        if items and self.contract not in items:
            self.set_contract(items[0], force=True)

    # -------------------------------------------------------------- 切换策略
    def set_strategy(self, strategy: str,
                     contract: Optional[str] = None) -> None:
        """切换策略：第二个顶栏换成它的合约（+ 信息页），并加载第一个合约。"""
        if strategy == self.strategy and contract is None and self.contract:
            return
        self.strategy = strategy
        self._switching = True
        try:
            self._contract_widget().update_items(*self._bar_items())
            self.chart.legend(
                visible=True,
                font_size=self._font_size,
                text=strategy if self._strategy_in_legend else '')
            self.page_bar['strategy'].set(strategy)   # 策略条在页面顶栏上
        finally:
            self._switching = False
        target = contract or self.contracts_of(strategy)[0]
        self.set_contract(target, force=target == self.contract)

    def set_contract(self, contract: str, force: bool = False) -> None:
        """切换合约或信息页（`force` 忽略"已经在显示"的短路）。

        离开前记住可视范围，回来时恢复（``_view_ranges``）✓；整个重建过程把
        `_view_lock_depth` 锁上，避免过渡态的 JS 范围事件把记录改坏 ✗。
        """
        if contract == self.contract and not force:
            return
        if contract == ACCOUNT_PAGE and not getattr(
                self, '_account_tab_open', False):
            # 程序性切到账户页（不是点按钮）→ 也把页签补上，避免"没有对应 tab"✗
            self._account_tab_open = True
            try:
                self._refresh_contract_bar()
            except Exception:                                    # noqa: BLE001
                ...
        self.install_view_tracking()        # 让 JS 主动回报可视范围 ✓
        self._save_view(self.contract)      # 记住离开前的可视范围
        self._lock_view()
        try:
            self.contract = contract
            if contract not in INFO_PAGES and contract != ACCOUNT_PAGE:
                self._kline_contract = contract   # 主图现在显示的是它
            self._switching = True
            try:
                # ⚠ 账户页 / 信息页**不在合约栏的选项里**（P35 起账户是顶栏
                #   独立按钮）→ 强 set 会报
                #   `option '账户' does not exist within [...]`（用户实测 ✗）
                widget = self._contract_widget()
                if contract not in INFO_PAGES and contract != ACCOUNT_PAGE:
                    widget.set(contract)
                elif contract in getattr(widget, 'options', []) or []:
                    # 信息页 / 账户页现在也是这一栏的 **tab** → 选中态要跟随 ✓
                    try:
                        widget.set(contract)
                    except Exception as error:                   # noqa: BLE001
                        print('[strategy_window] 切换页签失败:', error)
            finally:
                self._switching = False
            if contract in INFO_PAGES:
                self._hide_toolbox()             # 画线工具只在 K 线图生效
                self._clear_ismain_grid()        # 多格布局只属于 K 线页 ✓
                self._show_info(contract)
                # ★ 回测结果页会建出**一堆副图 pane**（其余合约 + 权益/回撤/盈亏）；
                #   这里如果不重新套一次留白，那些 pane 就还是 LWC 原样的
                #   (0.2, 0.1) ✗（主图是 0.1 → 两边不一致，用户反馈）。
                self._apply_y_margin()
                self._restore_view(contract)    # 回到上次这个页面的可视范围
                return
            if contract == ACCOUNT_PAGE:
                self._hide_toolbox()             # 画线工具只在 K 线图生效
                self._clear_ismain_grid()
                self._show_account()
                return
            self._hide_info()
            self._hide_account()                 # 离开账户页 → 收起 HTML 面板
            # ★ 从「账户 / 指标记录」页回来要把 K 线**重新显示**：
            #   那些页会 `chart.hide_data()`（series visible=false），而
            #   `chart.set()` 只重发数据、不会改回 visible → 切回图表后一片空白，
            #   看着像"还停在账户页"✗（用户 2026-11-26）
            try:
                self.chart.show_data()
            except Exception:                                    # noqa: BLE001
                ...
            self._restore_legend()               # 指标记录页曾把图例隐藏，这里恢复
            self._clear_panes()
            self._clear_overlays()
            self.chart.set(self.loader(self.strategy, contract))
            self._build_overlays()
            _mp_mode = str(self.multi_period_layout).lower()
            if _mp_mode == 'grid':
                # 多周期 / 其它合约 → **多格布局**（每格自己的 K 线 + 指标 ✓）
                if not self._build_ismain_grid(contract):
                    # 布局不可用（老版本 pylightcharts / 建图失败）→ 退回叠加 ✓
                    self._build_ismain_overlays(contract)
                    self._build_ismain_indicators(contract)
            elif _mp_mode == 'pane':
                # 多周期放**独立的 pane**（在主图上方）：必须在建指标副图**之前**
                # 建好，这样 swap 只动 pane 0..k，指标副图的下标不受影响 ✓
                self._build_ismain_panes(contract)
                # ★ 多周期**自己那个周期**的指标 → 画进它那块 pane ✓
                self._build_ismain_indicators(
                    contract, pane_of=getattr(self, '_ismain_pane_of', None))
            else:
                self._build_ismain_overlays(contract)
                # 叠加模式：多周期指标放下面的副图（数值按它自己的周期 ✓）
                self._build_ismain_indicators(contract)
            self._build_panes()
            self.chart.fit()
            # grid 模式：其它格也要 fit（新图默认视口不一定是全数据 ✗）
            for _name, _sub in list(
                    (getattr(self, 'ismain_grid', None) or {}).items()):
                if _sub is self.chart:
                    continue
                try:
                    _sub.fit()
                except Exception:                                # noqa: BLE001
                    ...
            self._reapply_theme()
            self._apply_pane_stretch()          # 主图 : 副图 = 3:1
            # 加载该合约（+周期）的画线
            self.chart.toolbox.load_drawings(contract)
            if self._toolbox_on:
                self._show_toolbox()
            # ★ 放**最后**恢复：上面建 pane / 加载画线都可能扰动视口 ✓
            self._restore_view(contract)        # 有记录就恢复，否则保持 fit()
            # ★ K 线重设过（`chart.set()`）→ 把画线工具的 click / crosshair
            #   订阅**重新绑到当前图**上：以前只在建工具箱时绑一次，页面重建
            #   （切合约 / 多格布局重建）后就绑丢了 → 选好工具点左键没反应 ✗
            if self._toolbox_on:
                try:
                    self._apply_toolbox_visibility(True)
                except Exception:                                # noqa: BLE001
                    ...
        finally:
            self._unlock_view()

    # ------------------------------------------------------------ 回测信息页
    def set_backtest(self, stats: Optional[Dict[str, Any]] = None,
                     equity: Any = None, trades: Any = None,
                     *, drawdown: Any = None, pnl: Any = None,
                     strategy: Optional[str] = None,
                     rows_per_page: int = 200,
                     show_drawdown: Optional[bool] = None) -> 'StrategyWindow':
        """登记**某个策略**的回测结果（缺省当前策略）。

        * `stats`：回测指标表的键值字典（键见 `StatsTable.DEFAULT_ROWS`）
        * `equity` / `drawdown` / `pnl`：权益曲线 / 回撤曲线 / 每笔盈亏（散点）
        * `trades`：交易记录（DataFrame / list[dict] / list[tuple]）
        * `show_drawdown`：回测结果页是否画「回撤」副图（`None` = 显示，
          兼容旧调用）。实际由 `strategy_backtest_dict()` 按
          ``config.drawdown_plot``（默认 **False**）算好传进来 ✓
        """
        key = strategy or self.strategy
        self.backtests[key] = {
            'stats': stats, 'equity': equity, 'drawdown': drawdown,
            'pnl': pnl, 'trades': trades, 'rows_per_page': rows_per_page,
            'show_drawdown': show_drawdown}
        if key == self.strategy:
            self._refresh_contract_bar()     # 信息页从无到有 / 从有到无
            if self.is_account_page():       # 回放/重算 → 账户页跟着刷新 ✓
                self._show_account()
        if self._info_shown:
            # 刷新数据：不动用户的缩放位置（否则回放时每根都会 fit 回弹）
            self._show_info(self.info_page, reset_view=False)
        return self

    def _show_info(self, page: str = INFO_PAGES[0],
                   reset_view: bool = True) -> None:
        """显示某个信息页（只显示它，另一页的部件收起）。

        `reset_view=False` 用于“数据刷新”（回放中每根 K 线重算回测时），
        只更新数据、不动用户的缩放位置。
        """
        if self.on_info is not None:
            self.on_info(self)
            return
        data = self.backtests.get(self.strategy)
        if not data:
            print(f'[info] {self.strategy} 还没有回测数据：先调 '
                  'set_backtest(strategy=..., stats=..., equity=..., '
                  'drawdown=..., pnl=..., trades=...)')
            return
        self._info_shown = True
        self.info_page = page
        self._clear_panes()                      # 指标副图让位
        self._clear_overlays()                   # 主图叠加指标也让位
        if page == INFO_PAGES[0]:
            self._reset_main_contract()          # 主图固定第一个合约
            self._build_contract_panes()         # 策略的其余 K 线
            self.chart.show_data()               # 回测页要显示主图 K 线
            self._show_backtest(data)
            if reset_view:
                self.chart.fit()                 # 首次进入时拟合全部数据
            if self.report is not None:
                self.report.hide()               # 回测页不放表格
        else:
            self._clear_contract_panes()         # 表格页：不要 K 线
            self.chart.hide_data()               # 主图 K 线也隐藏（数据保留）
            self._show_trades(data)              # 整页 HTML 报表
        self._reapply_theme()               # 新建的副图 pane 补上主题色
        # 回测结果页保留图例；整页 HTML 报表页不再显示左上角的图例。
        # `legend()` 不带 color 会退回默认灰，所以显式传主题文字色。
        if page == INFO_PAGES[0]:
            theme = getattr(self.chart.win, '_theme', None) or {}
            self.chart.legend(
                visible=True,
                font_size=self._font_size,
                text=(f'{self.strategy} - {page}' if self._strategy_in_legend
                      else page),
                color=theme.get('text', 'rgb(191, 195, 203)'))
        else:
            self.chart.legend(visible=False)

    def _show_backtest(self, data: Dict[str, Any]) -> None:
        """回测页：三块回测图（等高）。指标表在另一个页上，这里不放表格。

        「回撤」副图默认不画（``config.drawdown_plot = False``）→ 只有
        权益 + 盈亏两个副图；多策略各页开关不同时重建（少一个 / 多一个格 ✓）。
        """
        flag = data.get('show_drawdown')
        show_drawdown = True if flag is None else bool(flag)
        if self.backtest is not None \
                and self.backtest.show_drawdown != show_drawdown:
            self.backtest.remove()            # 开关变了 → 重建（不必三格对照）
            self.backtest = None
            self._equalised = False           # 高度比重算一次
        if self.backtest is None:
            self.backtest = BacktestPage(self.chart, name='权益',
                                        show_drawdown=show_drawdown)
        backtest = self.backtest              # 用局部变量：关窗时可能被置 None
        backtest.update(data.get('equity'), drawdown=data.get('drawdown'),
                        pnl=data.get('pnl'))
        if getattr(self, '_equalised', False):
            return                            # 高度比已经设过：每根重算会让整页抖
        try:
            backtest.equalise()
            self._equalised = True
        except Exception as error:            # 关窗竞态时别把步进线程带走
            print('[strategy_window] pane 比例设置失败:', error)

    def _show_trades(self, data: Dict[str, Any]) -> None:
        """回测指标 + 交易记录页：整页 HTML 报表（盖住图表画布）。"""
        if self.backtest is not None:
            self.backtest.remove()
            self.backtest = None
        if self.report is None:
            self.report = ReportPage(
                self.chart, stats=data.get('stats'),
                trades=data.get('trades'))
        else:
            self.report.update(stats=data.get('stats'),
                               trades=data.get('trades'))
        self.report.show()

    # ------------------------------------------------------------ 账户页
    def set_account_page_enabled(self, enabled: bool = True,
                                 live: bool = False) -> None:
        """开关「账户」页；``live=True`` 用实时账户，False 用回测权益 ✓"""
        enabled = bool(enabled)
        self.account_page_live = bool(live) if enabled else False
        if self.show_account_page == enabled:
            self._show_account_if_current()
            return
        self.show_account_page = enabled
        if not enabled:
            self._account_tab_open = False      # 关掉 → 页签也收起来 ✓
        if not enabled and self.account_page is not None:
            self.account_page.hide()
        self._refresh_contract_bar()          # 重建切换器（多 / 少一项）
        if not enabled and self.contract == ACCOUNT_PAGE:
            contracts = self.contracts_of(self.strategy)
            if contracts:
                self.set_contract(contracts[0], force=True)

    def _on_topbar_account(self, *_args) -> None:
        """顶栏「账户」按钮 → **先创建**「账户」tab，再切到这一页 ✓

        账户页签是**懒创建**的：只有点了这个按钮才出现在第二个顶栏上
        （用户 2026-11-26）。之后它会一直留着，能来回切 ✓
        """
        if not self.show_account_page:
            self.set_account_page_enabled(True,
                                          live=bool(self.account_page_live))
        if not getattr(self, '_account_tab_open', False):
            self._account_tab_open = True
            self._refresh_contract_bar()      # 栏里补上「账户」这一项
        self.set_contract(ACCOUNT_PAGE, force=True)

    def _show_account(self) -> None:
        """切到「账户」页：隐藏 K 线，显示 HTML 账户页 ✓

        账户页现在是第二个顶栏上的**一个 tab**（和合约 / 信息页同一栏），
        点合约 tab 就切回图表 ✓；画线工具在整页 HTML 上没用 → 收起
        （切回 K 线页时 `set_contract` 会按 `_toolbox_on` 恢复 ✓）。
        """
        self._hide_toolbox()
        self._hide_info()          # 先收起「回测结果 / 指标记录」的报表与副图 ✓
        self._clear_panes()
        self._clear_overlays()
        self.chart.hide_data()
        self.chart.legend(visible=False)
        if self.account_page is None:
            from .pages import AccountPage
            self.account_page = AccountPage(self.chart)
        if not self.account_page_live:
            # 回测 / 回放：用**回测权益曲线** + 交易记录 ✓
            summary, curve, tables = self._backtest_account_data()
            self.account_page.update(summary=summary, curve=curve,
                                     tables=tables)
            self.account_page.on_refresh = self._refresh_account_page
        else:
            # 实时：由 LiveTools 重取（不可用就退回“仅重画” ✓）
            self.account_page.on_refresh = getattr(
                self, 'on_account_refresh', None)
        self.account_page.show()

    def _show_account_if_current(self) -> None:
        """开关状态没变但 live 变了 → 如果正停在账户页就重画一次 ✓"""
        if self.is_account_page():
            self._show_account()

    def _backtest_account_data(self):
        """回测 / 回放的账户页数据：权益曲线 + 交易记录（其余字段不适用 → `--`）✓"""
        from .pages import _frame, _num, TradeRecordsPage
        data = self.backtests.get(self.strategy) or {}
        stats = data.get('stats') or {}
        equity = data.get('equity')
        curve = []
        balance = None
        columns = list(getattr(equity, 'columns', []))
        if equity is not None and columns:
            time_col = 'time' if 'time' in columns else columns[0]
            value_col = 'value' if 'value' in columns else columns[-1]
            try:
                frame = equity[[time_col, value_col]].dropna()
                for when, value in zip(frame[time_col], frame[value_col]):
                    number = _num(value)
                    if number is None:
                        continue
                    curve.append((_clock_text(when), number))
                if curve:
                    balance = curve[-1][1]
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 读回测权益失败:', error)
        rows = []
        trades = data.get('trades')
        if trades is not None:
            try:
                frame = _frame(trades, TradeRecordsPage.DEFAULT_COLUMNS)
                for _, record in frame.iterrows():
                    rows.append([
                        _clock_text(record['time']),
                        str(record['symbol'] or ''),
                        str(record['direction'] or ''),
                        '',                       # 开平已包含在方向里
                        str(_int_text(record['qty'])),
                        _num_text(record['price'], 3),
                        _num_text(record['pnl'], 2),
                    ])
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 读回测交易记录失败:', error)
        summary = {
            'kind': '回测',
            'balance': balance,
            'available': None,
            'float_profit': None,
            'close_profit': _num(stats.get('final_profit'))
                            if stats.get('final_profit') is not None else None,
            'close_label': '期末收益',
            'extra_label': '手续费',
            'extra': _num(stats.get('total_fee'))
                     if stats.get('total_fee') is not None else None,
            'ratio_label': '交易次数',
            'ratio': _num(stats.get('total_trades')),
            'ratio_percent': False,           # 次数/金额，不是百分比 ✓
            'positions': None,
            'orders': None,
        }
        tables = {'trades': {
            'columns': ('时间', '代码', '买卖', '开平', '手数', '价格', '盈亏'),
            'rows': rows, 'total': len(rows), 'limit': 100}}
        return summary, curve, tables

    def account_refresh_interval(self) -> float:
        """账户页的自动刷新间隔（秒；**0 = 手动** ✓）"""
        page = self.account_page
        try:
            return float(page.interval)
        except Exception:                                        # noqa: BLE001
            return 1.0

    def _refresh_account_page(self) -> None:
        """回测 / 回放：点「刷新」就按 `backtests` 重画一次 ✓"""
        if self.is_account_page():
            self._show_account()

    def _hide_account(self) -> None:
        if self.account_page is not None:
            self.account_page.hide()

    def is_account_page(self) -> bool:
        """当前是不是停在「账户」页（决定要不要刷新账户数据 ✓）"""
        return bool(self.show_account_page
                    and str(self.contract or '') == ACCOUNT_PAGE)

    def update_account_page(self, summary=None, curve=None,
                            tables=None, accounts=None,
                            account_curves=None) -> None:
        """**只在「账户」页当前显示时**更新（不切过去就不刷 ✓）

        ``accounts``：多账户时每个账户一条 summary（≥2 个才显示对比区 ✓）
        """
        if not self.is_account_page():
            return
        if self.account_page is None:
            self._show_account()
        self.account_page.update(summary=summary, curve=curve,
                                 tables=tables, accounts=accounts,
                                 account_curves=account_curves)

    def _restore_legend(self) -> None:
        """K 线页恢复左上角图例（切到「指标记录」页时 `legend(visible=False)`
        把 JS 的 legend div 隐藏了，切回 K 线必须显式再显示一次）。"""
        try:
            theme = getattr(self.chart.win, '_theme', None) or {}
            self.chart.legend(
                visible=True,
                font_size=self._font_size,
                text=self.strategy if self._strategy_in_legend else '',
                color=theme.get('text', 'rgb(191, 195, 203)'))
        except Exception as error:
            print('[strategy_window] 恢复图例失败:', error)

    def _hide_info(self) -> None:
        """离开信息页：收起回测图与表格、删掉“其余 K 线”的 pane。"""
        if not self._info_shown and not self.backtests:
            return
        self._info_shown = False
        self.chart.show_data()                   # 恢复主图 K 线（曾为了表格页隐藏）
        if self.report is not None:
            self.report.hide()
        if self.backtest is not None:
            self.backtest.remove()
            self.backtest = None
        self._clear_contract_panes()

    # ------------------------------------------------------------- 副图管理
    def _clear_panes(self) -> None:
        for series in self.pane_series:
            series.delete()                      # 空 pane 由引擎自动去掉
        self.pane_series = []

    def _clear_overlays(self) -> None:
        for series in self.overlay_series:
            series.delete()                      # 主图叠加线
        self.overlay_series = []
        self._clear_ismain_overlays()

    # -------------------------------------------------- 多周期（K 线 ismain）
    def _main_contract_name(self) -> str:
        items = list(self.contracts_of(self.strategy))
        return items[0] if items else ''

    def _ismain_contracts_for(self, contract: str) -> List[str]:
        """当前页要叠画 / 并进多格的 K 线（只有**主合约**页才并 ✓）

        ⚠ 提供者 `ismain_contracts` 的入参是**策略名**（和 `contracts_of` 一致），
        不是合约名！以前这里传了 `contract` → 实时/回放注入的 provider 拿
        `_by_name.get('DCE.v2701_60')` 得到 None → 永远返回 [] →
        多周期 / 多格布局**一次都没生效**（用户 2026-11-26 ✗）。
        """
        provider = self.ismain_contracts
        if provider is None or not contract:
            return []
        main = self._main_contract_name()
        if contract != main:
            return []
        try:
            items = [str(item) for item in (
                provider(self.strategy) or [])]
        except Exception:                                        # noqa: BLE001
            return []
        return [item for item in items if item and item != contract]

    def _ismain_frame(self, contract: str) -> pd.DataFrame:
        """多周期 K 线的蜡烛数据（时间轴**落在主图的时间轴上** ✓）。

        重采样/回放出来的 K 线，其 `datetime` 本来就和主周期对齐（如 5 分钟
        的 11:05 在主图 1 分钟轴上存在）→ 直接用 `time` 即可；万一有落在主图
        时间轴之外的行（例如主图开了无限历史只显示尾部），就按主图最后一个
        时间往前裁掉 —— 否则引擎会凭空拉长时间轴 ✗
        """
        frame = self.loader(self.strategy, contract)
        if frame is None or getattr(frame, 'empty', True):
            return frame
        out = frame.reset_index(drop=True).copy()
        main = getattr(self.chart, 'candle_data', None)
        if (main is not None and not getattr(main, 'empty', True)
                and 'time' in getattr(main, 'columns', [])
                and 'time' in out.columns):
            try:
                # ★ `main['time']` 是**epoch 秒**（图表 candle_data 的口径），
                #   `out['time']` 通常是 datetime → 必须用 `_as_datetime` 统一，
                #   直接 `pd.to_datetime(秒)` 会得到 1970 → 全部被裁掉 ✗
                last = _as_datetime(main['time']).iloc[-1]
                times = _as_datetime(out['time'])
                keep = times <= last
                if not bool(keep.all()):
                    out = out[keep].reset_index(drop=True)
                    if out.empty:
                        return out
            except Exception:                    # 时间类型异常：原样用 ✓
                pass
        # ★ 数据源可能只给 `datetime`（desk 的 loader / 策略帧）→ 补一列 `time`
        #   （`IndicatorManager` / 图表都必须有 `time`，少了就静默不画 ✗）
        if 'time' not in out.columns and 'datetime' in out.columns:
            out = out.rename(columns={'datetime': 'time'})
        # ★ 必须带 `volume`：少了它 → `chart.set()` 会给成交量序列发空数据，
        #   那一格就只剩一根柱子 ✗（用户 2026-11-26）
        cols = [c for c in ('time', 'open', 'high', 'low', 'close', 'volume')
                if c in out.columns]
        if 'time' not in cols:
            return pd.DataFrame()
        out = out[cols]
        # ★ `kline.resample(300, replay=True)` 生成的是"逐根累加"数据（同一根
        #   大周期 K 线在主周期轴上重复多行）→ 图上只能留**最后一行**（当前值），
        #   否则引擎会因为时间重复拒绝整段数据 ✗
        if 'time' in out.columns and out['time'].duplicated().any():
            out = out.drop_duplicates('time', keep='last')
            out = out.reset_index(drop=True)
        return out

    # ---------------------------------------------------------- grid 多格布局
    def _build_ismain_grid(self, contract: str,
                           frames: Optional[Dict[str, pd.DataFrame]] = None
                           ) -> bool:
        """把 `ismain=True` 的 K 线（大周期 / 其它合约）摆成**多格布局** ✓

        用户 2026-11-26：以前 `ismain` 的 5 分钟在 pylightcharts 里只能叠在主图、
        或者单独占一个合约页 —— 想要的是**一屏多图**（和 desk 加载策略的默认布局
        一致）：

        * 2 格 → 左右；3 格 → 上面 1 个满宽 + 下面 2 个；4 格 → 2×2
          （`multi_period.grid_tiles()` ✓）；
        * **第 1 格永远是当前合约**（= 最小周期 / 主图），其余按 `ismain` 顺序；
        * 每格自己一块 K 线 + **它自己那个周期**的指标（5 分钟 MA 用 5 分钟收盘价）；
        * 各格时间轴天然对齐（LWC 用时间做 x，`sync=True` 让缩放 / 十字线联动）。

        返回 ``True`` = 已经按布局摆好；``False`` = 没有布局可用（调用方退回叠加）✓
        """
        from . import multi_period as _mp
        contracts = self._ismain_contracts_for(contract)
        if not contracts:
            self._clear_ismain_grid()
            return False
        layout = getattr(getattr(self.chart, 'win', None), 'layout', None)
        if layout is None or not hasattr(layout, 'arrange_tiles'):
            return False
        names: List[str] = [contract]
        for name in contracts:
            if name not in names:
                names.append(name)
        # ★ pylightcharts 默认**上下**布局（2 格上下，用户 2026-11-26）；
        #   3 / 4 格仍按「上 1 下 2」「2×2」不变 ✓
        tiles = _mp.grid_tiles(len(names), vertical=True)
        try:
            # ★ 联动方式：`'time'` = **按可见时间区间**联动缩放/平移 + 十字线。
            #   不能用 `sync=True`（那是**逻辑区间**：主图 fit 成 0..10000 后套到
            #   2000 根那格上 → 那格一片空白 ✗，用户 2026-11-26）。
            #   设置菜单可以关掉（`self.link_charts`）✓
            _sync = 'time' if bool(getattr(self, 'link_charts', True)) else None
            charts = list(layout.arrange_tiles(tiles, sync=_sync) or [])
        except Exception as error:                               # noqa: BLE001
            print('[strategy_window] 多周期布局失败:', error)
            return False
        if len(charts) < len(names):
            return False
        self._ismain_for = contract
        self._main_pane_index = 0
        self.ismain_grid = {name: charts[position]
                            for position, name in enumerate(names)}
        self._ismain_grid_len = {}
        # 每一格自己的 K 线（第 1 格就是主图，`set_contract` 已经喂过 ✓）
        for name, chart in self.ismain_grid.items():
            if chart is self.chart:
                continue
            frame = (frames or {}).get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            try:
                chart.set(frame)
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 多周期格加载失败:', name, error)
                continue
            # ★ 图例（左上角 K 线信息行 + 指标标签）默认只有主图打开 →
            #   多周期那一格就"没有左上角的 K 线和指标标签" ✗（用户 2026-11-26）
            try:
                _theme = getattr(self.chart.win, '_theme', None) or {}
                chart.legend(
                    visible=True, font_size=self._font_size, text='',
                    # 颜色跟主图一致（默认 `rgb(191,195,203)` 在浅色主题下很暗 ✗）
                    color=_theme.get('text', 'rgb(191, 195, 203)'))
            except Exception:                                    # noqa: BLE001
                ...
            self._ismain_grid_len[str(name)] = len(frame)
        # ★ 多格布局：**子图不建顶栏**（两格之间不要工具栏、间隔 0），
        #   合约 tab 仍在**主图的第二个顶栏**上（不能挪到页面顶栏：切「账户」页
        #   时会被收起，就再也回不到图表了 ✗ 用户 2026-11-26）
        self._refresh_legend_widths()
        # 每格**自己那个周期**的指标
        self._build_ismain_grid_indicators(frames)
        # 画线工具：每格一个 ToolBox，但只显示**鼠标所在那一格** ✓
        self._setup_grid_toolboxes()
        self._apply_toolbox_visibility(self._toolbox_on)
        return True

    # ---------------------------------------------------------- 画线工具（多格）
    def _setup_grid_toolboxes(self) -> None:
        """多格布局：**每格一个 ToolBox，但同一时间只显示鼠标所在那一格** ✓

        用户 2026-11-26：
        * 多周期合约**共用一个画线工具**（界面上只看到一条工具栏）；
        * 画到**鼠标最后点的那一格**（点小周期就只在小周期上画）；
        * 以前大周期那格**根本没法画**（它没有 ToolBox）。

        做法：给每格建一个 `ToolBox`（各自绑自己的图表 / 序列 → 能在那一格画 ✓），
        然后用一段 JS（`window.__pl_toolbox_apply__`）按
        `__pl_toolbox_on__`（顶栏「画线工具」开关）+ `__pl_toolbox_active__`
        （鼠标最后进入的那一格）决定显示哪一个 → 视觉上就是"共用一个" ✓。
        画线按**合约名**分开存（`save_drawings_under(该格合约)`）。
        """
        grid = dict(getattr(self, 'ismain_grid', None) or {})
        if len(grid) < 2:
            return
        from types import SimpleNamespace
        from pylightcharts.toolbox import ToolBox
        store = getattr(self, '_grid_toolboxes', None)
        if store is None:
            store = self._grid_toolboxes = {}
        if getattr(self.chart, 'toolbox', None) is None:
            # 主图还没有工具箱（例如某些入口没走 `_setup_toolbox`）→ 补一个 ✓
            try:
                self.chart.toolbox = ToolBox(self.chart)
            except Exception as error:                       # noqa: BLE001
                print('[strategy_window] 主图画线工具创建失败:', error)
                return
        canonical = self.chart.toolbox.drawings        # 共用同一份 dict ✓
        self._draw_groups = self._drawing_groups(grid)
        # ★ 主图那格也挂上"镜像"保存（同一合约的其它周期一起画 ✓）
        try:
            self.chart.win.handlers[f'save_drawings{self.chart.id}'] = (
                lambda drawings: self._on_cell_drawings(
                    self._grid_contract_of(self.chart), drawings))
        except Exception:                                    # noqa: BLE001
            ...
        for name, chart in grid.items():
            if chart is self.chart:
                continue
            box = store.get(str(name))
            if box is None:
                try:
                    box = ToolBox(chart)
                except Exception as error:                   # noqa: BLE001
                    print('[strategy_window] 多格画线工具创建失败:', name, error)
                    continue
                store[str(name)] = box
            # 这一格按**自己的合约名**存画线；和主图共用同一份 dict ✓
            box.drawings = canonical
            box.save_drawings_under(SimpleNamespace(value=str(name)))
            chart.win.handlers[f'save_drawings{chart.id}'] = (
                lambda drawings, _name=str(name): self._on_cell_drawings(
                    _name, drawings))
            try:
                box.load_drawings(str(name))     # 之前画过的补回来 ✓
            except Exception:                                # noqa: BLE001
                ...
        # ★ 首次进入：把主图那个合约的画线**补到它的其它周期**上 ✓
        for names in (self._draw_groups or {}).values():
            for name in names:
                payload = canonical.get(str(name))
                if payload:
                    self._mirror_drawings(str(name), payload)
                    break
        self._install_toolbox_switch()

    def _drawing_groups(self, grid: dict) -> dict:
        """``{symbol: [合约名, ...]}`` —— 同**合约**不同周期分到一组 ✓

        多周期（1 分钟 + 5 分钟）画线要**跨周期共享**：画在哪一格，另一格
        同一时间也显示（用户 2026-11-26）。
        """
        groups: dict = {}
        for name in grid:
            symbol = ''
            try:
                kline = self._ismain_kline(str(name))
                symbol = str(getattr(kline, 'symbol', '') or '')
            except Exception:                                # noqa: BLE001
                symbol = ''
            key = symbol or str(name)
            groups.setdefault(key, []).append(str(name))
        return {key: names for key, names in groups.items() if len(names) > 1}

    def _draw_chart_of(self, name: str):
        """合约名 → 那一格的图表（找不到返回主图 ✓）"""
        for item_name, chart in (self.ismain_grid or {}).items():
            if str(item_name) == str(name):
                return chart
        return self.chart

    def _on_cell_drawings(self, name: str, drawings: str) -> None:
        """某一格画线变了：存自己 + **镜像给同合约的其它周期** ✓"""
        try:
            box = (self._grid_toolboxes or {}).get(str(name))
            if box is not None:
                box._save_drawings(drawings)
            else:                       # 主图那格（按当前合约名存 ✓）
                key = str(self._grid_contract_of(self.chart))
                self.chart.toolbox.drawings[key] = json.loads(drawings)
            self._save_drawings()
        except Exception as error:                           # noqa: BLE001
            print('[strategy_window] 保存画线失败:', error)
        self._mirror_drawings(str(name), drawings)

    def _mirror_drawings(self, source: str, drawings) -> None:
        """把 `source` 的画线复制给**同一合约的其它周期**（按时间对齐 ✓）

        * 画线点里带 `time` → 对方沿用同一个时间（多周期时间轴相同 ✓）；
        * 水平线之类**没有 time** 的点 → 把 `logical`（第几根）夹到对方范围内，
          至少不会跑到图外 ✗。
        """
        if not bool(getattr(self, 'link_drawings', True)):
            return
        groups = getattr(self, '_draw_groups', None) or {}
        names = next((items for items in groups.values()
                      if str(source) in items), None)
        if not names:
            return
        try:
            payload = (json.loads(drawings) if isinstance(drawings, str)
                       else list(drawings or []))
        except Exception:                                    # noqa: BLE001
            return
        for target in names:
            if str(target) == str(source):
                continue
            chart = self._draw_chart_of(str(target))
            # ⚠ `candle_data` 是 DataFrame → 不能 `or []`（真值歧义 ✗）
            data = getattr(chart, 'candle_data', None)
            try:
                bars = len(data) if data is not None else 0
            except TypeError:
                bars = 0
            mirrored = []
            for drawing in payload:
                item = json.loads(json.dumps(drawing))       # 深拷贝 ✓
                for point in (item.get('points') or []):
                    if not isinstance(point, dict):
                        continue
                    if not point.get('time') and bars:
                        try:
                            logical = float(point.get('logical') or 0)
                        except (TypeError, ValueError):
                            logical = 0.0
                        point['logical'] = max(0.0, min(logical, bars - 1))
                mirrored.append(item)
            try:
                self.chart.toolbox.drawings[str(target)] = mirrored
            except Exception:                                # noqa: BLE001
                ...
            self._clear_drawings_on([chart])
            try:
                chart.run_script(
                    f'if ({chart.id}.toolBox) {chart.id}.toolBox.loadDrawings('
                    f'{json.dumps(mirrored)})')
            except Exception:                                # noqa: BLE001
                ...

    def _install_toolbox_switch(self) -> None:
        """装"共享一个画线工具 + 跟随鼠标所在格 + 点击兜底"的 JS（幂等 ✓）

        这里**不用 f-string**：脚本里大括号太多，维护容易踩 `{}` 转义。
        """
        charts = list((getattr(self, 'ismain_grid', None) or {}).values())
        if len(charts) < 2:
            charts = [self.chart]
        ids = ', '.join(chart.id for chart in charts)
        script = _TOOLBOX_SWITCH_JS.replace('__CELLS__', ids)
        self.chart.win.run_script(script, run_last=True)

    def _contract_widget(self):
        """「合约 / 账户」tab 控件 = 主图的第二个顶栏（始终可见 ✓）"""
        return self.chart.topbar['contract']

    def _refresh_legend_widths(self) -> None:
        """按每格**当前**宽度重设图例的最大宽度 ✓

        图例创建时按当时的 `scale.width` 算 `max-width`（子图刚建时是 0.5 →
        42vw）→ 之后 tiles 把子图拉成整宽，图例仍按 42vw 换行：
        K 线信息被拆成两行、涨跌幅跑到第二行 ✗（用户 2026-11-26）。
        """
        charts = list((getattr(self, 'ismain_grid', None) or {}).values())
        if not charts:
            charts = [self.chart]
        ids = ', '.join(chart.id for chart in charts)
        try:
            self.chart.win.run_script(f'''
                (function () {{
                  var hs = [{ids}];
                  hs.forEach(function (h) {{
                    try {{
                      var w = (h.scale && h.scale.width) || 1;
                      h.legend.div.style.maxWidth =
                        (100 * w - 8) + 'vw';
                    }} catch (e) {{}}
                  }});
                }})();
            ''')
        except Exception:                                        # noqa: BLE001
            ...

    def _build_ismain_grid_indicators(
            self,
            frames: Optional[Dict[str, pd.DataFrame]] = None) -> None:
        """多格布局：每格画**它自己周期**的指标（MA/RSI 按该周期收盘价 ✓）"""
        from .realtime import (IndicatorManager, extract_minibt_indicators,
                               palette_for)
        strategy = self._strategy_object()
        if strategy is None:
            return
        self._clear_ismain_indicators()
        for name, chart in list((self.ismain_grid or {}).items()):
            if chart is self.chart:
                continue            # 主图的指标由 `_build_panes/_build_overlays` 建 ✓
            kline = self._ismain_kline(name)
            if kline is None:
                continue
            try:
                plot_id = int(getattr(kline, 'plot_id', 0) or 0)
                specs = list(extract_minibt_indicators(strategy, plot_id) or [])
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 多周期指标提取失败:', name, error)
                continue
            if not specs:
                continue
            frame = (frames or {}).get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            try:
                manager = IndicatorManager(chart, legend_menu=False)
                manager.align = 'head'
                # ★ 同上：不给 palette → 两条线同色、线宽 3（LWC 默认）✗
                manager.build(frame, specs, palette=palette_for(chart))
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 多周期格指标创建失败:', name, error)
                continue
            self.ismain_indicator_managers[str(name)] = (manager, specs, kline)

    def _clear_ismain_grid(self) -> None:
        """收起多格布局（回到单图）——切信息页 / 换合约 / 退出时调 ✓"""
        grid = dict(getattr(self, 'ismain_grid', None) or {})
        self.ismain_grid = {}          # 先清（避免重复进来时递归清两次 ✓）
        self._clear_ismain_indicators()
        for name, chart in grid.items():
            if chart is self.chart:
                continue
            try:
                chart.set(None)      # 隐藏的格不留旧数据（下次重新喂 ✓）
            except Exception:                                    # noqa: BLE001
                ...
        self._ismain_grid_len = {}
        self._ismain_for = ''
        if not grid:
            return
        layout = getattr(getattr(self.chart, 'win', None), 'layout', None)
        # 多格画线工具：回到单图（只显示主图那条工具箱 ✓）
        if getattr(self, '_grid_toolboxes', None):
            try:
                self._install_toolbox_switch()
                self._apply_toolbox_visibility(self._toolbox_on)
            except Exception:                                    # noqa: BLE001
                ...
        # ★ 收起布局前**先拆掉时间轴联动**（否则隐藏的那张图还挂着订阅 ✓）
        try:
            if layout is not None and hasattr(layout, 'set_time_sync'):
                layout.set_time_sync(False, charts=list(grid.values()))
        except Exception:                                        # noqa: BLE001
            ...
        try:
            if layout is not None and hasattr(layout, 'arrange_tiles'):
                layout.arrange_tiles([(1.0, 1.0)])   # 只留主图（其余隐藏 ✓）
        except Exception as error:                               # noqa: BLE001
            print('[strategy_window] 收起多周期布局失败:', error)

    def _update_ismain_grid(self,
                            frames: Optional[Dict[str, pd.DataFrame]] = None
                            ) -> None:
        """回放 / 实时：把每格的新 K 线推上去（只推进最后一根 ✓）"""
        grid = getattr(self, 'ismain_grid', None) or {}
        if not grid:
            return
        for name, chart in grid.items():
            if chart is self.chart:
                continue
            frame = (frames or {}).get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            last = int((self._ismain_grid_len or {}).get(str(name), 0) or 0)
            length = len(frame)
            self._ismain_grid_len[str(name)] = length
            try:
                if last and last <= length <= last + 1:
                    chart.update(frame.iloc[-1])        # 同一根 / 只多一根 ✓
                else:
                    # 首次 / 回放往前跳（seek）→ 整段重发，避免残留后面的 K 线 ✗
                    chart.set(frame)
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 多周期格更新失败:', name, error)

    def _build_ismain_overlays(self, contract: str,
                               frames: Optional[Dict[str, pd.DataFrame]] = None) -> None:
        """把 `ismain=True` 的多周期 K 线**叠加画在主图上**（同一页 ✓）。

        用户 2026-11-26：多周期（`self.kline1 = self.kline.resample(300)` +
        `self.kline1.ismain = True`）以前在 pylightcharts 里只能切成另一个
        合约页，不能和主图一起看 ✗。现在叠在主图价格轴上（同品种同价格轴，
        时间轴天然对齐），主图指标 / 副图保持不动 ✓
        """
        self._clear_ismain_overlays()
        contracts = self._ismain_contracts_for(contract)
        if not contracts:
            return
        self._ismain_for = contract
        for name in contracts:
            frame = (frames or {}).get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            try:
                series = self.chart.add_series(
                    'Candlestick', name=str(name), pane_index=0,
                    legend=False, price_line_visible=False,
                    price_label_visible=False,
                )
                series.set(frame)
            except Exception as error:           # noqa: BLE001
                print('[strategy_window] 多周期叠加失败:', name, error)
                continue
            self.ismain_series[str(name)] = series

    def _build_ismain_panes(self, contract: str,
                            frames: Optional[Dict[str, pd.DataFrame]] = None
                            ) -> None:
        """多周期放**独立 pane**，并排到主图**上方**（`Config.multi_period_layout='pane'` ✓）

        用户 2026-11-26 需求⑥：如果确实要"多周期单独一块图、在主图上方"：

        * 先建多周期的 pane（index 1..k）并塞蜡烛；
        * 再把主图整体往下"轮换"k 次（`swap_panes(i-1, i)`）→ 顺序变成
          ``[多周期…, 主图, 指标副图…]``；
        * 因为指标副图是**之后**才建的（`_build_panes()`），它们从 index k+1
          开始 → 下标不会因为 swap 而错位 ✓

        ⚠ LWC 的 pane 0 原本绑定主图的价格轴 / 水印等，swap 之后主图在 index k，
        所以 `_apply_pane_stretch()` 要按 `_main_pane_index` 给比例（不是写死 0）。
        """
        self._clear_ismain_overlays()
        contracts = self._ismain_contracts_for(contract)
        if not contracts:
            self._main_pane_index = 0
            return
        self._ismain_for = contract
        self._ismain_pane_of: Dict[str, int] = {}
        created: list[str] = []
        for name in contracts:
            frame = (frames or {}).get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            try:
                pane = self.chart.add_pane()
                series = self.chart.pane_add_series(
                    pane, 'Candlestick', name=str(name),
                    legend=False, price_line_visible=False,
                    price_label_visible=False)
                series.set(frame)
            except Exception as error:           # noqa: BLE001
                print('[strategy_window] 多周期 pane 创建失败:', name, error)
                continue
            self.ismain_series[str(name)] = series
            created.append(str(name))
        if not created:
            self._main_pane_index = 0
            return
        # 轮换后多周期 pane 依次落在 0..k-1（主图在 k）
        self._ismain_pane_of = {name: position
                                for position, name in enumerate(created)}
        # 把主图"沉"到这些 pane 下面：swap(0,1), swap(1,2), …
        for offset in range(1, len(created) + 1):
            try:
                self.chart.swap_panes(offset - 1, offset)
            except Exception as error:           # noqa: BLE001
                print('[strategy_window] 多周期 pane 排序失败:', error)
        self._main_pane_index = len(created)

    def _strategy_object(self) -> Any:
        lookup = self.strategy_lookup
        if lookup is None:
            return None
        try:
            return lookup(self.strategy)
        except Exception:                                        # noqa: BLE001
            return None

    def _ismain_kline(self, contract: str) -> Any:
        """`{symbol}_{cycle}` → 策略里对应的 KLine（多周期那条 ✓）

        ⚠ 同一个 `{symbol}_{cycle}` 往往有**两条**：`StrategyRunner.prepare()`
        注册的 seed（没指标、没有 `ismain` 标记）和策略里 `get_kline()` 自己建的
        那条（带指标 / `ismain=True`）。以前直接返回第一条 → 多周期那一格
        **没有指标** ✗（用户 2026-11-26）。现在优先返回"带指标 + ismain"的那条 ✓
        """
        strategy = self._strategy_object()
        if strategy is None:
            return None
        matches: List[Any] = []
        for item in (getattr(strategy, '_btklinedataset', {}) or {}).values():
            try:
                if f'{item.symbol}_{item.cycle}' == str(contract):
                    matches.append(item)
            except Exception:                                    # noqa: BLE001
                continue
        if not matches:
            return None
        datasets = list((getattr(strategy, '_btindicatordataset', {}) or {})
                        .values())

        def _has_indicators(kline) -> bool:
            try:
                plot_id = int(getattr(kline, 'plot_id', -1) or -1)
            except (TypeError, ValueError):
                return False
            for dataset in datasets:
                try:
                    if int(getattr(dataset, 'plot_id', -2) or -2) == plot_id:
                        return True
                except (TypeError, ValueError):
                    continue
            return False

        ranked = [item for item in matches
                  if bool(getattr(item, 'ismain', False))
                  and _has_indicators(item)]
        ranked += [item for item in matches
                   if bool(getattr(item, 'ismain', False))
                   and item not in ranked]
        ranked += [item for item in matches
                   if _has_indicators(item) and item not in ranked]
        return (ranked or matches)[0]

    def _build_ismain_indicators(self, contract: str,
                                 frames: Optional[Dict[str, pd.DataFrame]] = None,
                                 pane_of: Optional[Dict[str, int]] = None) -> None:
        """把多周期 K 线**自己那个周期**的指标也画上 ✓

        用户 2026-11-26：多周期肯定要能看到它对应周期的指标（5 分钟的 MA20 是
        按 5 分钟收盘价算的，不是 1 分钟的）。

        * `frames` 给了就用（回放：正在合成的那根）；
        * `pane_of` 给了 → 指标画进那一块 pane（`pane` 模式）；否则新建副图
          （`overlay` 模式，多周期蜡烛叠在主图上、指标在下面的副图里）；
        * 值的时间轴 = **该周期自己的 K 线时间**（图上就画在对应的时间点上 ✓）。
        """
        from .realtime import (IndicatorManager, extract_minibt_indicators,
                               palette_for)
        strategy = self._strategy_object()
        if strategy is None:
            return
        self._clear_ismain_indicators()
        for name in self._ismain_contracts_for(contract):
            kline = self._ismain_kline(name)
            if kline is None:
                continue
            try:
                plot_id = int(getattr(kline, 'plot_id', 0) or 0)
                specs = list(extract_minibt_indicators(strategy, plot_id) or [])
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 多周期指标提取失败:', name, error)
                continue
            if not specs:
                continue
            frame = (frames or {}).get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            try:
                manager = IndicatorManager(self.chart, legend_menu=False)
                manager.align = 'head'
                # ★ 必须给调色板：`spec.color` 为空时 `build()` 不传任何样式 →
                #   LWC 默认色 + 线宽 3 → 两条指标线**同色同粗** ✗
                #   （用户 2026-11-26：多周期那格 pta_sma / pta_rsi 一模一样）
                manager.build(frame, specs,
                              palette=palette_for(self.chart),
                              pane_hint=(pane_of or {}).get(name))
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 多周期指标创建失败:', name, error)
                continue
            self.ismain_indicator_managers[str(name)] = (manager, specs, kline)

    def reslice_ismain_indicators(self,
                                  frames: Optional[Dict[str, pd.DataFrame]] = None,
                                  overrides: Optional[Dict[str, list]] = None
                                  ) -> None:
        """回放：多周期指标跟着"正在合成的那根"走（切片 + 覆盖最后一点 ✓）"""
        if not self.ismain_indicator_managers:
            return
        for name, record in list(self.ismain_indicator_managers.items()):
            try:
                manager, specs, _kline = record
            except Exception:                                    # noqa: BLE001
                continue
            frame = (frames or {}).get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            for spec in specs:
                try:
                    spec.replay_last = None
                except Exception:                                # noqa: BLE001
                    ...
            for item in (overrides or {}).get(name) or []:
                label = str(item.get('label') or '')
                for spec in specs:
                    if str(getattr(spec, 'name', '') or '') != label:
                        continue
                    try:
                        spec.replay_last = (int(item.get('position') or 0),
                                            float(item.get('value')))
                    except (TypeError, ValueError):
                        continue
            try:
                manager.reslice(frame, previous=0)
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 多周期指标推进失败:', name, error)

    def _clear_ismain_indicators(self) -> None:
        for record in list(self.ismain_indicator_managers.values()):
            try:
                manager = record[0]
                manager.clear()
            except Exception:                                    # noqa: BLE001
                ...
        self.ismain_indicator_managers = {}

    def _clear_ismain_overlays(self) -> None:
        # grid 模式：把多格布局一起收起（回到单图 ✓）
        self._clear_ismain_grid()
        for series in list(self.ismain_series.values()):
            try:
                series.delete()
            except Exception:
                pass
        self._clear_ismain_indicators()
        self.ismain_series = {}
        self._ismain_for = ''
        self._main_pane_index = 0

    def update_ismain_overlays(self, contract: str = '',
                               frames: Optional[Dict[str, pd.DataFrame]] = None) -> None:
        """多周期回放 / 实时：把新的（可能是**正在合成**的）大周期 K 线推上去。

        `frames` 为空时按 loader 重新取；给了就用给的（回放数据由调用方准备好，
        例如 5 分钟那根还没走完的 K 线 ✓）。只更新尾部，避免整段重推。
        """
        target = contract or self._kline_contract
        if (getattr(self, 'ismain_grid', None)
                and (not self._ismain_for or target == self._ismain_for)):
            # grid 模式：每格自己的 K 线也跟着走（回放：正在合成那根 ✓）
            self._update_ismain_grid(frames)
        if not self.ismain_series:
            return
        if self._ismain_for and target != self._ismain_for:
            return
        for name, series in list(self.ismain_series.items()):
            frame = None
            if frames:
                frame = frames.get(name)
            if frame is None:
                frame = self._ismain_frame(name)
            if frame is None or getattr(frame, 'empty', True):
                continue
            try:
                series.set(frame)
            except Exception as error:           # noqa: BLE001
                print('[strategy_window] 多周期更新失败:', name, error)

    def _build_overlays(self) -> None:
        """主图叠加指标（画在 K 线上，共用主图价格轴），如 `MA 30`。"""
        frame = self.chart.candle_data
        self.overlay_specs = []
        for name in self.overlays.get(self.strategy, ()):
            window = self._window_of(name)
            series = self.chart.add_series('Line', name=name, line_width=2)
            if not getattr(frame, 'empty', True) and 'time' in frame.columns:
                series.set(self._indicator_frame(frame, name, window))
            self.overlay_series.append(series)
            self.overlay_specs.append((name, window))

    @staticmethod
    def _window_of(name: str) -> int:
        """指标名里的数字当窗口期（`MA 30` -> 30，`RSI 14` -> 14），否则 20。"""
        found = re.search(r'(\d+)\s*$', str(name))
        return int(found.group(1)) if found else 20

    @staticmethod
    def _indicator(frame: pd.DataFrame, name: str, window: int) -> pd.Series:
        """按指标名算一条**与 K 线等长**的序列（`MA N` 均线 / `RSI N`）。"""
        close = frame['close'].astype(float)
        if 'rsi' in str(name).lower():
            delta = close.diff()
            gain = delta.clip(lower=0.0)
            loss = (-delta).clip(lower=0.0)
            avg_gain = gain.ewm(alpha=1.0 / window, min_periods=1,
                                adjust=False).mean()
            avg_loss = loss.ewm(alpha=1.0 / window, min_periods=1,
                                adjust=False).mean()
            rs = avg_gain / avg_loss.replace(0.0, np.nan)
            return (100.0 - 100.0 / (1.0 + rs)).fillna(50.0)
        return close.rolling(window, min_periods=1).mean()

    def _indicator_frame(self, frame: pd.DataFrame, name: str,
                         window: int) -> pd.DataFrame:
        """`_indicator` 的结果带上 `time` 列，可直接 `series.set`。"""
        return pd.DataFrame({'time': frame['time'],
                             name: self._indicator(frame, name, window)})

    def _apply_pane_stretch(self, main: float = 3.0,
                            sub: float = 1.0) -> None:
        """K 线图表：主图 K 线 : 所有副图（含蜡烛图副图指标）= 3:1。

        `multi_period_layout='pane'` 时主图不在 index 0（多周期 pane 在上方）→
        按 `_main_pane_index` 给主图比例，其它（含多周期 pane）给 `sub` ✓
        """
        try:
            main_index = int(getattr(self, '_main_pane_index', 0) or 0)
            for index in range(self.chart.pane_count()):
                self.chart.set_pane_stretch(
                    index, main if index == main_index else sub)
        except Exception:
            pass

    def _build_panes(self) -> None:
        """给当前策略建指标副图（每个指标一个 pane + 一条线），如 `RSI 14`。"""
        frame = self.chart.candle_data
        self.pane_specs = []
        for name in self.panes.get(self.strategy, ()):
            window = self._window_of(name)
            pane = self.chart.add_pane()
            series = self.chart.pane_add_series(pane, 'Line', name=name,
                                                line_width=2)
            if not getattr(frame, 'empty', True) and 'time' in frame.columns:
                series.set(self._indicator_frame(frame, name, window))
            # 空图（开窗时还没行情）就先留空，refresh_panes() 会在行情到了后补齐
            self.pane_series.append(series)
            self.pane_specs.append((name, window))

    def refresh_panes(self) -> None:
        """把指标（主图 overlay + 副图 pane）推到最新，且**长度始终等于 K 线**。

        长度不一致（开窗后才来行情、或数据被重新 `set`）就整条重建；
        否则只覆盖最后一根（同一根里的 tick 不新增点）。
        """
        frame = self.chart.candle_data
        if frame is None or frame.empty:
            return
        when = frame['time'].iloc[-1]
        targets = self.overlay_series + self.pane_series
        specs = self.overlay_specs + self.pane_specs
        for series, (name, window) in zip(targets, specs):
            data = getattr(series, 'data', None)
            if data is None or not len(data) or len(data) != len(frame):
                series.set(self._indicator_frame(frame, name, window))
                continue
            series.update(pd.Series(
                {'time': when, name: self._indicator(frame, name, window).iloc[-1]}))

    _TOPBAR_GAP_JS = """
    ;(() => {
        const apply = () => {
            // styles.css 里 `.topbar-button { margin: 4px 10px }`：左右各
            // 10px，两个按钮之间就是 20px —— 真正的"间距很大"来自这里
            document.querySelectorAll('.topbar-button, .topbar-textbox')
                .forEach((el) => {
                    el.style.marginLeft = '0';
                    el.style.marginRight = '0';
                });
            document.querySelectorAll('.topbar-container').forEach((bar) => {
                bar.style.gap = '5px';
                bar.style.columnGap = '5px';
            });
        };
        if (!document.getElementById('pylightcharts-topbar-gap')) {
            const style = document.createElement('style');
            style.id = 'pylightcharts-topbar-gap';
            style.textContent =
                '.topbar-seperator { width: 0; margin: 0; }';
            document.head.appendChild(style);
        }
        apply();
        // 「播放/单步/速度」是图表顶栏建好之后才加的按钮：用观察者保证
        // **任何时候**新增的按钮/容器都被设成同样的间距（否则只有第一
        // 个顶栏生效，第二个还是 20px）
        if (!window.__pylightchartsGapObserver) {
            window.__pylightchartsGapObserver = new MutationObserver(apply);
            window.__pylightchartsGapObserver.observe(
                document.body || document.documentElement, {
                    childList: true, subtree: true,
                });
        }
    })();
    """

    def _apply_topbar_gap(self) -> None:
        """把顶栏控件之间的间距设成 5px（第 1、第 2 个顶栏都生效）。"""
        try:
            self.chart.run_script(self._TOPBAR_GAP_JS.strip())
        except Exception as error:
            print('[strategy_window] 设置顶栏间距失败:', error)

    def _set_progress(self, text: str = '') -> None:
        """在第二个顶栏右侧显示一行文字（回放进度用）。

        顶栏控件没有"纯文本"类型，这里直接往顶栏容器尾部塞一个 div ——
        不改 JS bundle，随主题用 CSS 变量着色。
        """
        try:
            self.chart.run_script(f"""
            ;(() => {{
                const wanted = {json.dumps(text)};
                let node = document.getElementById('pylightcharts-progress');
                if (!node) {{
                    node = document.createElement('div');
                    node.id = 'pylightcharts-progress';
                    node.style.cssText =
                        // 不要用 margin-left:auto —— 它会把前面的「播放/单步/
                        // 速度」推到左边，中间留出一大段空白
                        'padding:0 5px;white-space:nowrap;'
                        + 'font:12px sans-serif;opacity:0.85;'
                        // 不能挡住右侧的切换按钮（否则点不动）
                        + 'pointer-events:none;'
                        + 'color:var(--color,#d1d4dc);';
                    const bars = document.querySelectorAll('.topbar-container');
                    const bar = bars.length ? bars[bars.length - 1]
                                            : document.querySelector('.topbar');
                    if (bar) bar.appendChild(node);
                }}
                node.textContent = wanted;
            }})();
            """)
        except Exception as error:
            print('[strategy_window] 更新进度显示失败:', error)

    def _sweep_orphan_panes(self) -> None:
        """兜底清扫：删掉"名字是合约、却不在主图"的蜡烛系列。

        来回切页时 `contract_panes` 可能被重建过，只按列表删会漏；漏掉的那些
        会留在图上，表现为"多出来一个与某合约一样的 K 线图"。
        """
        contracts = set(self.contracts_of(self.strategy))
        for line in list(getattr(self.chart, '_lines', [])):
            if getattr(line, 'name', '') not in contracts:
                continue
            try:
                if int(line.pane_index) == 0:
                    continue                      # 主图上的那个留着
            except Exception:
                continue
            try:
                line.delete()
            except Exception:
                pass
        self.contract_panes = []
        self._all_contract_panes = []
        self._contract_panes_for = None

    def _main_contract(self) -> str:
        """主图当前显示的是哪个**合约**。

        不能直接用 `self.contract`：信息页里它是页面名（"回测结果"），按它
        过滤"其余合约"时一个都排除不掉 —— 两个合约都建了副图，加上主图就是
        3 个 K 线图（两张还是同一个合约）。
        """
        if self._kline_contract:
            return self._kline_contract
        items = list(self.contracts_of(self.strategy))
        return items[0] if items else ''

    def _reset_main_contract(self) -> None:
        """报告页的主图固定显示**第一个合约**。

        否则主图会留着"上次在 K 线页选中的合约"，回放时 `chart.update()` 更新
        的就是它 —— 表现就是"第一个 K 线图更新的是第二个合约的数据"。
        切回第一个合约时 loader 会同步回放时钟，`index` 只做范围夹取，不会倒退。
        """
        contracts = list(self.contracts_of(self.strategy))
        if not contracts:
            return
        first = contracts[0]
        if self._kline_contract == first:
            return
        self._kline_contract = first
        try:
            self.chart.set(self.loader(self.strategy, first))
        except Exception as error:            # 关窗竞态：别把回放线程带走
            print('[strategy_window] 报告页切回第一个合约失败:', error)

    def _contract_frame(self, contract: str) -> pd.DataFrame:
        """读某合约的 K 线，并把**时间轴按位置对齐到主图** ✓。

        多合约策略里各合约的周期/起始时间往往不同（例：60min 与 300min，或者
        新上市合约只有最后一个月的数据 ✗）——而引擎用的是**全局时间轴**，
        起始更晚的合约就会整体偏右 ✗（用户反馈：“一个策略里第一个合约是主图，
        其它合约的开始位置要同主图对齐”）。

        这里把该合约的 ``time`` 列换成主图**从头开始**的同位置时间戳（根数不足
        就只用前 N 个 ✓），于是它的**第一根就落在主图第一根的位置** ✓、根数也与
        主图一一对应 ✓。

        ⚠ 只在「回测结果页的多合约 pane」用：x 轴的含义变成**主图合约的时间**
        （多合约对比图的通行做法 ✓）。
        """
        frame = self.loader(self.strategy, contract)
        if frame is None or getattr(frame, 'empty', True):
            return frame
        main = getattr(self.chart, 'candle_data', None)
        if main is None or getattr(main, 'empty', True) or \
                'time' not in getattr(main, 'columns', []):
            return frame
        if 'time' not in frame.columns:
            return frame
        times = list(main['time'])[:len(frame)]
        if not times:
            return frame
        out = frame.reset_index(drop=True).copy()
        out.loc[:len(times) - 1, 'time'] = times
        # ★ 让**副图蜡烛的图例行**也能显示成交量：LWC 只会在蜡烛数据里保留
        #   ``customValues``（其它额外列会被引擎丢掉 ✗），所以把 volume 塞进
        #   ``customValues`` ✓ —— 这样图例行就跟主图一样是
        #   ``D | O | H | L | C | V | +pct%`` ✓（用户要求）。
        if 'volume' in out.columns:
            out['customValues'] = [
                None if pd.isna(value) else {'volume': float(value)}
                for value in out['volume']]
        return out

    def _build_contract_panes(self) -> None:
        """回测指标页：主图上那个合约留着，其余合约各占一个 pane。

        合约列表没变时**只推数据**（复用 pane / 序列）：每根回测刷新都删了重建
        会让引擎重算缩放（回测结果页的 K 线因此抖动），而且重建出来的 pane 会被
        追加到末尾（第二个合约的 K 线跑到权益/回撤/盈亏下面）。
        """
        contracts_now = [c for c in self.contracts_of(self.strategy)
                         if c != self._main_contract()]
        if getattr(self, '_contract_panes_for', None) != contracts_now:
            # 只在合约集合变化时清扫（否则每 5 根刷新都重建，会闪）
            self._sweep_orphan_panes()
        if self._sync_contract_panes():
            return
        self._clear_contract_panes()
        # 副图 = 除"主图那个合约"以外的合约，一人一个 pane
        contracts = contracts_now
        for contract in contracts:
            pane = self.chart.add_pane()
            series = self.chart.pane_add_series(pane, 'Candlestick',
                                                name=contract,
                                                price_line_visible=False)
            frame = self._contract_frame(contract)
            series.set(frame)
            series._bars = len(frame)
            self.contract_panes.append(series)
            self._all_contract_panes.append(series)
        self._contract_panes_for = contracts
        self._order_contract_panes()
        self._equalised = False               # pane 变了：高度比要重设

    def _sync_contract_panes(self) -> bool:
        """合约没变：只推新增的 K 线（增量），返回 True 表示已处理。"""
        contracts = [c for c in self.contracts_of(self.strategy)
                     if c != self._main_contract()]
        if not self.contract_panes or getattr(
                self, '_contract_panes_for', None) != contracts:
            return False
        for series, contract in zip(self.contract_panes, contracts):
            frame = self._contract_frame(contract)
            if frame is None or frame.empty:
                continue
            previous = int(getattr(series, '_bars', 0) or 0)
            if len(frame) <= previous:
                series.set(frame)
            else:
                for _, row in frame.iloc[previous:].iterrows():
                    series.update(row)
            series._bars = len(frame)
        return True

    def _order_contract_panes(self) -> None:
        """把合约 K 线 pane 挪到主图之后（报告页的权益/回撤/盈亏排在它们后面）。

        引擎按创建时间排 pane：报告页的 pane 往往建得比第二个合约早，于是新
        合约的 K 线会落到最底下。用 `swapPanes` 逐个归位。
        """
        for offset, series in enumerate(self.contract_panes):
            target = 1 + offset
            try:
                current = int(series.pane_index)
            except Exception:
                continue
            if current == target:
                continue
            try:
                self.chart.swap_panes(current, target)
            except Exception as error:
                print('[strategy_window] K 线 pane 排序失败:', error)

    def _clear_contract_panes(self) -> None:
        """删掉"其余 K 线"的 pane。

        用**累计登记表**兜底：中途 `contract_panes` 可能被重建过，只按它删会
        漏掉早先创建的系列 —— 那些 pane 会留在图上，看起来就是"多出来一个与
        某合约一样的 K 线图"。
        """
        seen = set()
        for series in list(getattr(self, '_all_contract_panes', [])) + \
                list(self.contract_panes):
            if id(series) in seen:      # 两个列表会重叠，别删两次
                continue
            seen.add(id(series))
            try:
                series.delete()
            except Exception:
                pass
        self._all_contract_panes = []
        self.contract_panes = []
        self._contract_panes_for = None

    # ---------------------------------------------------------------- 回调
    def _on_strategy(self, chart) -> None:
        if self._switching:
            return
        widget = self.page_bar['strategy']
        value = widget.value
        if value not in widget.options or value == self.strategy:
            return
        self.set_strategy(value)

    def _on_contract(self, chart) -> None:
        if self._switching:
            return
        widget = self._contract_widget()
        value = widget.value
        # `update_items()` 之后可能还会飘来旧策略的合约名（不在新选项里），丢掉
        if value not in widget.options or value == self.contract:
            return
        self.set_contract(value)

    def _on_theme(self, win=None) -> None:
        """顶栏「主题」菜单：深色 / 浅色切换整窗配色（保留已选的主题色）。"""
        selected = self.page_bar['theme'].value
        self._theme_name = 'light' if selected == '浅色' else 'dark'
        try:
            if self._accent:
                self.chart.win.theme(self._theme_name,
                                     active_background=self._accent,
                                     crosshair_label=self._accent)
            else:
                self.chart.win.theme(self._theme_name)
        except Exception as error:
            print('[strategy_window] 切换主题失败:', error)
        self._set_button_tooltip('theme', '切换深色 / 浅色主题',
                                 '深色' if self._theme_name == 'dark'
                                 else '浅色')
        if self.on_theme:
            self.on_theme()

    def _change_font(self, delta: int) -> None:
        """字体变大/变小（8~24），并保存到 setting.json。"""
        self._font_size = max(8, min(24, self._font_size + delta))
        self._apply_font()
        _save_user_settings(font_size=self._font_size)

    def _apply_font(self) -> None:
        """应用字体大小：图表轴/图例 + 顶栏/菜单（不动背景色）。"""
        size = self._font_size
        try:
            # 只改 fontSize：不能用 chart.layout()——它的 background_color
            # 默认是 #000000，会把浅色主题的背景重置成黑色
            self.chart.apply_options(layout={'font_size': size})
        except Exception:
            pass
        options = getattr(self.chart, '_legend_options', None)
        if options:
            try:
                self.chart.legend(**{**options, 'font_size': size})
            except Exception:
                pass
        self.chart.run_script(f'''
        ;(() => {{
            let style = document.getElementById('pylightcharts-font-size');
            if (!style) {{
                style = document.createElement('style');
                style.id = 'pylightcharts-font-size';
                document.head.appendChild(style);
            }}
            style.textContent = '.topbar-button, .topbar-textbox-input, '
                + '.topbar-menu button {{ font-size: {size}px !important; }}';
        }})();
        ''')

    def replace_setting(self, old_label: str, new_label: str,
                        callback: Optional[Callable] = None) -> None:
        """替换模式专属菜单项的**文字/回调**（用于「断开连接」↔「重新连接」）。"""
        changed = False
        for index, (label, func) in enumerate(self._extra_settings):
            if label == old_label:
                self._extra_settings[index] = (
                    new_label, callback if callback is not None else func)
                changed = True
                break
        if not changed:
            return
        self._settings_handlers = {label: func
                                   for label, func in self._extra_settings}
        self._settings_items = self._base_settings_items + [
            label for label, _ in self._extra_settings]
        try:
            self.page_bar['settings'].update_items(*self._settings_items)
        except Exception as error:
            print('[strategy_window] 更新设置菜单失败:', error)

    def _on_settings_menu(self, win=None) -> None:
        """顶栏「设置」菜单：主题色 / 清空画线 / 恢复默认。"""
        selected = self.page_bar['settings'].value
        # 点完菜单项后按钮会变成该项文字，把它恢复成「设置」
        try:
            self.page_bar['settings'].run_script(
                f"{self.page_bar['settings'].id}"
                f".updateMenuItems({self._settings_items!r}, '设置')")
        except Exception:
            pass
        if selected == '主题色':
            self._open_color_picker()
        elif selected == '截图路径设置':
            self._prompt_screenshot_path()
        elif selected == '清空当前画线':
            self._clear_current_drawings()
        elif selected == '清空所有画线':
            self._clear_all_drawings()
        elif selected == '字体变大':
            self._change_font(1)
        elif selected == '字体变小':
            self._change_font(-1)
        elif selected == '图表联动（开）':
            self.set_chart_link(True)
        elif selected == '图表联动（关）':
            self.set_chart_link(False)
        elif selected == '恢复默认':
            self._restore_default()
        elif selected in self._settings_handlers:
            try:
                self._settings_handlers[selected]()
            except Exception as error:
                print(f'[strategy_window] 设置项 {selected!r} 执行失败:', error)

    def set_chart_link(self, enabled: bool = True) -> None:
        """多格布局的**联动**开关（缩放 / 平移 / 十字线）✓

        默认联动：各图按「可见时间区间」同步（多周期根数不同也能对齐）。
        设置菜单里可以关掉 —— 关掉后每格各自缩放 / 平移，十字线也不再跟随。
        只在**多格布局**（2 格以上）时才有意义 ✓
        """
        self.link_charts = bool(enabled)
        charts = [chart for chart in (self.ismain_grid or {}).values()]
        if len(charts) < 2:
            return
        anchor = charts[0]
        for other in charts[1:]:
            try:
                if self.link_charts:
                    anchor.sync(other, crosshairs_only=True)
                else:
                    anchor.unsync(other)
            except Exception as error:                           # noqa: BLE001
                print('[strategy_window] 图表联动切换失败:', error)
        layout = getattr(getattr(self.chart, 'win', None), 'layout', None)
        try:
            if layout is not None and hasattr(layout, 'set_time_sync'):
                layout.set_time_sync(self.link_charts, charts=charts)
        except Exception as error:                               # noqa: BLE001
            print('[strategy_window] 时间轴联动切换失败:', error)

    def _set_button_tooltip(self, name: str, tooltip: str,
                            label: str = '') -> None:
        """给页面顶栏的控件挂原生 tooltip（title）。

        `label` 是按钮上**显示的文字**（`shot`→截图、`drawing`→画线工具、
        `theme`→深色/浅色、`settings`→设置）。不能只用 `widget.value`：
        按钮控件的 value 是 toggle 状态（True/False），菜单的 value 才是文字。
        所以这里把三样都当候选：显示文字、控件当前 value、键名。

        title **只挂在最近的按钮元素上**（找不到就退回文字节点本身）。
        绝不能往上挂父节点 —— 四个按钮是同一容器的兄弟，挂到共同祖先上
        最后写的那次会盖住全部。菜单文字会变，所以 `_on_theme` 里会再调一次。
        """
        widget = self.page_bar[name]
        candidates = []
        for item in (label, str(getattr(widget, "value", "") or ""), name):
            item = str(item or "").strip()
            if item and item not in candidates:
                candidates.append(item)
        target = widget.id
        self.chart.run_script(f'''
        ;(() => {{
            const wanted = {json.dumps(tooltip)};
            const labels = {json.dumps(candidates)};
            const isButton = (el) => !!el && !!el.classList && (
                el.tagName === "BUTTON"
                || el.classList.contains("topbar-button")
                || el.classList.contains("switcher-button"));
            // 允许前缀：菜单按钮的文字可能是 "深色 v" 这种带箭头的
            const matches = (text) => labels.some((label) => text === label
                || (text.length > label.length && text.startsWith(label)));
            for (const node of document.querySelectorAll("*")) {{
                if (!isButton(node) && node.children.length) continue;
                const text = (node.textContent || "").trim();
                if (!text || !matches(text)) continue;
                node.title = wanted;
                if (!isButton(node)) {{
                    let el = node.parentElement;
                    while (el && el !== document.body && !isButton(el)) {{
                        el = el.parentElement;
                    }}
                    if (isButton(el)) el.title = wanted;
                }}
            }}
            const control = {target};
            const root = (control && (control.div || control._div
                || control.element)) || control;
            if (root && root.querySelectorAll) {{
                for (const tag of root.querySelectorAll(
                        "button, .topbar-button, .switcher-button")) {{
                    tag.title = wanted;
                }}
            }}
        }})();
''')

    def _on_screenshot(self, chart=None) -> None:
        """顶栏「截图」：把当前页面存成 PNG；没设路径时直接弹路径设置。

        `chart=None` 是必需的：顶栏 wrapper 会把 chart 传进来（和
        `_on_theme` / `_on_settings_menu` 的 `win=None` 一样）。
        顶栏按钮偶尔会连发两次（按下 + 状态变化），这里做个去抖，
        免得一秒内落两张几乎一样的图。
        """
        now = time.monotonic()
        if now - getattr(self, '_shot_at', 0.0) < 0.4:
            return
        self._shot_at = now
        if not self._screenshot_path:
            self._prompt_screenshot_path()          # 不弹提示，直接让用户设
            return
        self._take_screenshot(self._screenshot_path)

    def _screenshot_data(self) -> bytes:
        """当前页面截图：pane 合成图 + 页面上的 HTML 面板（表格）。

        引擎的 `takeScreenshot()` 只有各个 pane；图例、顶栏、回测指标 /
        交易记录这些 DOM 覆盖层不在里面。这里用 `_SCREENSHOT_JS` 把它们按真实
        布局重绘到同一张画布（方案 A）。`screenshot_with_topbar=True` 时连两条
        顶栏一起截，否则只带图例。任何一步失败就退回纯图表截图，不影响保存。
        """
        script = (_SCREENSHOT_JS
                  .replace('CHART', f'window.{self.chart.id}')
                  .replace('WITH_TOPBAR',
                           'true' if self.screenshot_with_topbar else 'false'))
        try:
            url = self.chart.win.run_script_and_get(script)
            if url and ',' in str(url):
                return b64decode(str(url).split(',', 1)[1])
        except Exception as error:
            print('[截图] 页面合成失败，退回图表截图:', error)
        return self.chart.screenshot()

    def _take_screenshot(self, directory: str) -> None:
        """当前页面截图写到目录下的时间戳文件（不会互相覆盖）。"""
        target = pathlib.Path(str(directory)).expanduser()
        try:
            target.mkdir(parents=True, exist_ok=True)
            name = time.strftime('pylightcharts_%Y%m%d_%H%M%S.png')
            data = self._screenshot_data()
            path = target / name
            path.write_bytes(data)
            print(f'[截图] {len(data)} bytes -> {path}')
        except Exception as error:
            print('[截图] 保存失败:', error)

    def _pick_directory(self):
        """弹系统原生「选择文件夹」对话框。

        返回选中的目录；返回 None 表示用户取消；抛异常表示拿不到原生对话框。

        优先用当前进程里能拿到的 pywebview 窗口（内嵌 Qt 那种情况）；图表窗口
        在子进程里跑时拿不到句柄，就退到**独立进程**弹 Tkinter 的
        `askdirectory()`（Windows 上是系统 shell 对话框）。
        """
        try:
            import webview
            for window in list(getattr(self.chart, 'windows', []) or []):
                picker = getattr(window, 'create_file_dialog', None)
                if picker is None:
                    continue
                dialog = getattr(webview, 'FileDialog', None)
                kind = (dialog.FOLDER if dialog is not None
                        else webview.FOLDER_DIALOG)
                picked = picker(kind)
                return str(picked[0]) if picked else None
        except ImportError:
            pass
        except Exception as error:
            print('[截图] pywebview 目录对话框不可用:', error)

        result = subprocess.run([sys.executable, '-c', _TK_PICK_DIR],
                                capture_output=True, text=True, timeout=900)
        if result.returncode != 0:                 # 没有 tkinter 之类
            raise RuntimeError(result.stderr.strip()
                               or '没有可用的目录选择对话框')
        # 正常退出但没选（点了取消/关掉窗口）-> None，什么都不做
        lines = [line for line in (result.stdout or '').splitlines() if line]
        return lines[-1].strip() if lines else None

    def _apply_screenshot_path(self, value: str) -> None:
        """保存路径（空 = 清除）并立刻截一张（路径为空则什么都不做）。"""
        value = str(value or '').strip()
        self._screenshot_path = value
        _save_user_settings(screenshot_path=value)
        if value:
            self._take_screenshot(value)

    def _prompt_screenshot_path(self) -> None:
        """让用户选截图目录：优先系统原生对话框，不可用时退回页面内输入框。"""
        try:
            chosen = self._pick_directory()
        except Exception as error:
            print('[截图] 原生目录选择不可用，改用输入框:', error)
            self._prompt_screenshot_path_input()
            return
        if not chosen:
            return                        # 用户取消，不截图也不改设置
        self._apply_screenshot_path(chosen)

    def _prompt_screenshot_path_input(self) -> None:
        """页面内输入框（无原生窗口时的兜底）：回车/确定即保存并立刻截一张。"""
        if 'screenshotPath' not in self.chart.win.handlers:
            self.chart.win.handlers['screenshotPath'] = self._on_screenshot_path
        self.chart.run_script("""
        ;(() => {
            let old = document.getElementById('pylightcharts-shot-path');
            if (old) old.remove();
            const box = document.createElement('div');
            box.id = 'pylightcharts-shot-path';
            box.style.cssText =
                'position:fixed;left:50%;top:64px;transform:translateX(-50%);'
                + 'z-index:99999;display:flex;gap:8px;align-items:center;'
                + 'padding:8px 12px;border:1px solid var(--border-color,#888);'
                + 'border-radius:6px;background:var(--bg,#fff);'
                + 'color:var(--text,#000);font:13px sans-serif;';
            const label = document.createElement('span');
            label.textContent = '截图路径';
            const input = document.createElement('input');
            input.type = 'text';
            input.placeholder = '例如 D:/shot 或 /home/me/shot';
            input.style.cssText = 'width:300px;padding:3px 6px;font:12px monospace;';
            const ok = document.createElement('button');
            ok.textContent = '确定';
            ok.style.cssText = 'padding:3px 10px;cursor:pointer;';
            const cancel = document.createElement('button');
            cancel.textContent = '取消';
            cancel.style.cssText = 'padding:3px 10px;cursor:pointer;';
            // 误点 / 不想设路径时：ESC 或「取消」直接退出，不改设置也不截图 ✓
            const close = () => {
                document.removeEventListener('keydown', onKey, true);
                box.remove();
            };
            const done = () => {
                close();
                window.callbackFunction('screenshotPath_~_' + input.value.trim());
            };
            const onKey = (event) => {
                if (event.key === 'Escape') {
                    event.preventDefault();
                    event.stopPropagation();
                    close();
                } else if (event.key === 'Enter') {
                    event.preventDefault();
                    done();
                }
            };
            ok.onclick = done;
            cancel.onclick = close;
            // capture 阶段监听：焦点不在输入框（或图上）也能 ESC 退出 ✓
            document.addEventListener('keydown', onKey, true);
            box.appendChild(label);
            box.appendChild(input);
            box.appendChild(ok);
            box.appendChild(cancel);
            document.body.appendChild(box);
            input.focus();
        })();
        """)

    def _on_screenshot_path(self, payload) -> None:
        """页面内输入框的回调：记住路径并立刻截一张（复用同一套逻辑）。"""
        value = str(payload or '')
        if '~_' in value:
            value = value.split('~_', 1)[1]
        self._apply_screenshot_path(value)

    def _open_color_picker(self) -> None:
        """显示一个可见的颜色选择块，用户点它弹原生选色器（可靠）。"""
        if 'themeColor' not in self.chart.win.handlers:
            self.chart.win.handlers['themeColor'] = self._on_accent_color
        self.chart.run_script('''
        ;(() => {
            let input = document.getElementById('pylightcharts-accent-picker');
            if (!input) {
                input = document.createElement('input');
                input.type = 'color';
                input.id = 'pylightcharts-accent-picker';
                input.title = '选择主题色（点我）';
                input.style.cssText = 'position:fixed;top:56px;right:16px;z-index:99999;'
                    + 'width:26px;height:26px;padding:0;'
                    + 'border:1px solid var(--border-color);border-radius:4px;'
                    + 'cursor:pointer;background:transparent;';
                document.body.appendChild(input);
                input.addEventListener('change', () => {
                    window.callbackFunction('themeColor_~_' + input.value);
                    input.style.display = 'none';
                });
            }
            input.value = '';              // 重置，避免同色不触发 change
            input.style.display = 'block';
            input.click();                 // 尽量直接弹出；被拦截时用户点这个色块
        })();
        ''')

    def _on_accent_color(self, color: str) -> None:
        """颜色选择器回调：把顶栏按下色 + 十字线标签背景换成主题色。"""
        self._apply_accent(color)

    def _apply_accent(self, color: str) -> None:
        self._accent = color
        try:
            self.chart.win.theme(self._theme_name,
                                 active_background=color,
                                 crosshair_label=color)
        except Exception as error:
            print('[strategy_window] 应用主题色失败:', error)
        _save_user_settings(theme_color=color)

    def _restore_default(self) -> None:
        """恢复默认设置（主题色 + 字体大小回到默认）。"""
        self._accent = None
        self._font_size = int(_DEFAULT_SETTINGS.get('font_size',
                                                        LEGEND_FONT_SIZE))
        try:
            self.chart.win.theme(self._theme_name)
        except Exception as error:
            print('[strategy_window] 恢复默认失败:', error)
        self._apply_font()
        _restore_default_settings()
        if self.on_theme:
            self.on_theme()

    def _reapply_theme(self) -> None:
        """新建的副图 pane 不会自动继承整窗主题，重建后补上它们的价格轴颜色。

        只重放“新 pane 缺的那部分”（价格轴文字/边框），**不**重放整个
        `_apply_theme`：那会重发成交量、蜡烛色等，回放时每次刷新回测都会把
        历史成交量 `setData` 重刷一遍（表现为清空/闪没）。
        """
        theme = getattr(self.chart.win, '_theme', None)
        self._apply_y_margin()      # 价格轴余量与主题无关，先应用（新 pane 也套上）
        if not theme:
            return
        try:
            for index in range(1, max(1, self.chart._pane_count)):
                for scale_id in ('right', 'left'):
                    self.chart.pane_price_scale(index, scale_id).apply_options(
                        text_color=theme['text'],
                        border_color=theme['scale_border'])
        except Exception as error:
            print('[strategy_window] 重新应用主题失败:', error)
        self._apply_grid()          # 主题切换后重设网格颜色

    def _apply_y_margin(self) -> None:
        """把 ``config.y_margin`` 落到**每个 pane 的价格轴**（主图 + 各指标副图）。

        lightweight-charts 的价格轴默认 ``scaleMargins={top:0.2, bottom:0.1}``
        —— 价格只占面板高度的 70%，上下看着很空、图表被压。这里默认改成上下
        各 **10%**（``DEFAULT_Y_MARGIN``）；``y_margin=(0.2, 0.1)`` 可回到 LWC 原样，
        ``y_margin=0.0`` 铺满。只作用于 pylightcharts（bokeh 另有留白逻辑）。
        """
        margins = getattr(self, '_y_margin', None)
        if not margins:
            return
        top, bottom = margins
        # 用 python 侧的 pane 计数：`pane_count()` 在窗口已加载时会做一次**同步
        # eval_js**，夹在成批脚本中间发出去容易和排队中的脚本交错（曾出现
        # `applyOptions` 打到一个已被删掉的系列上 -> LWC `Value is null`）。
        try:
            count = int(getattr(self.chart, '_pane_count', 0) or 0)
        except Exception:
            return
        for index in range(max(1, count)):
            for scale_id in ('right', 'left'):
                try:
                    self.chart.pane_price_scale(index, scale_id).apply_options(
                        scale_margins={'top': top, 'bottom': bottom})
                except Exception:
                    pass

    def _apply_grid(self) -> None:
        """网格线：由策略 ``config.grid`` 控制（默认不显示）。"""
        try:
            dark = self._theme_name == 'dark'
            self.chart.grid(
                vert_enabled=self._grid, horz_enabled=self._grid,
                color=('rgba(90, 90, 90, 0.45)' if dark
                       else 'rgba(200, 200, 200, 0.65)'))
        except Exception as error:
            print('[strategy_window] 设置网格失败:', error)

    # ------------------------------------------------------------- 画线工具
    def _setup_toolbox(self) -> None:
        """画线工具：只在 K 线图生效，画线按「合约+周期」存到 setting.json。"""
        from pylightcharts.toolbox import ToolBox
        self._drawings_path = _DRAWINGS_FILE      # 画线单独一份文件
        # 初始是否显示：由调用方通过 `toolbox_initial` 传进来（回放读策略的
        # `Config.toolbox` / `self.toolbox = True`），默认隐藏
        self._toolbox_on = bool(getattr(self, 'toolbox_initial', False))
        self.chart.toolbox = ToolBox(self.chart)
        self.chart.toolbox.save_drawings_under(self._contract_widget())
        # ★ 建完**立刻**按开关设一次可见性：`createToolBox()` 默认是显示的，
        #   只靠后面那条 `run_last` 脚本会在页面加载后闪一下（用户 2026-11-26 ✗）
        self._apply_toolbox_visibility(self._toolbox_on)
        self._grid_toolboxes = {}
        #: 鼠标最后进入的那一格（chart.id）；画线相关操作以它为对象 ✓
        self._toolbox_active_id: str = ''
        try:
            self.chart.win.handlers['minibt_toolbox_active'] =                 self._on_toolbox_active
        except Exception:                                        # noqa: BLE001
            ...
        # 画线每次变化都会回调 save_drawings；这里接管它，额外落盘
        self.chart.win.handlers[f'save_drawings{self.chart.id}'] = self._on_save_drawings
        self._load_drawings()
        # 单图也装一次：`__pl_toolbox_apply__()` 负责把画线工具的
        # click / crosshair 订阅**重新绑到它自己的图**上（后面每次重建页面都会调）
        try:
            self._install_toolbox_switch()
        except Exception as error:                               # noqa: BLE001
            print('[strategy_window] 画线工具绑定失败:', error)
        # 延迟到页面加载后执行 —— 和 createToolBox 同一批次时，前面任一语句
        # 报错会把这条也带崩（画线工具就默认显示出来了）。
        if self._toolbox_on:
            self._show_toolbox(run_last=True)
        else:
            self._hide_toolbox(run_last=True)

    def set_toolbox_visible(self, on: bool) -> None:
        """设置画图工具初始显示/隐藏，并让顶栏「画线工具」按钮的按下状态一致。

        按钮的"按下"效果是引擎用**内联样式**画的
        （`style.backgroundColor = var(--active-bg-color)`），改 `widget.value`
        不会触发它，所以这里照它的画法直接设一遍。
        """
        self._toolbox_on = bool(on)
        try:
            self.page_bar['drawing'].value = self._toolbox_on
        except Exception:
            pass
        try:
            self.chart.run_script(f"""
            ;(() => {{
                const on = {json.dumps(bool(self._toolbox_on))};
                for (const node of document.querySelectorAll('.topbar-button')) {{
                    if ((node.textContent || '').trim() !== '画线工具') continue;
                    node.style.backgroundColor =
                        on ? 'var(--active-bg-color)' : '';
                    node.style.color = on ? 'var(--active-color)' : '';
                }}
            }})();
            """)
        except Exception as error:
            print('[strategy_window] 设置按钮按下状态失败:', error)
        try:
            if self._toolbox_on:
                self._show_toolbox(run_last=True)
            else:
                self._hide_toolbox(run_last=True)
        except Exception as error:
            print('[strategy_window] 设置画图工具失败:', error)

    def _on_order_book(self, win=None) -> None:
        """顶栏「买卖盘」开关 → 回调 RealtimeChart ✓。"""
        state = bool(self.page_bar['orderbook'].value)
        if self.on_toggle_order_book:
            self.on_toggle_order_book(state)

    def _on_depth(self, win=None) -> None:
        """顶栏「二级报价」开关 → 回调 RealtimeChart ✓。"""
        state = bool(self.page_bar['depth'].value)
        if self.on_toggle_depth:
            self.on_toggle_depth(state)

    def _on_drawing(self, win=None) -> None:
        """「画线工具」开关：显示/隐藏工具箱（只在 K 线图）。"""
        self._toolbox_on = bool(self.page_bar['drawing'].value)
        if self._toolbox_on and self.contract not in INFO_PAGES:
            self._show_toolbox()
        else:
            self._hide_toolbox()

    def _show_toolbox(self, run_last: bool = False) -> None:
        self._apply_toolbox_visibility(True, run_last=run_last)

    def _hide_toolbox(self, run_last: bool = False) -> None:
        self._apply_toolbox_visibility(False, run_last=run_last)

    def _apply_toolbox_visibility(self, on: bool,
                                  run_last: bool = False) -> None:
        """显示/隐藏画线工具（**自适应 toolbox 尚未创建** ✓）。

        ⚠ 以前直接写 ``if (chart.toolBox) …display = 'none'``：`toolBox` 还没建好时
        这条就是**空操作、而且不会再重试** ✗ → 之后工具箱被建出来（默认是可见的 ✗）
        就一直显示着 ✗ —— 这就是用户反馈的「toolbox 默认 False，但有时初始化就
        显示出来」（只是时序不同）。

        现在：先试一次；没有 `toolBox` 就**轮询**到它出现（最多 ~10s ✓），
        保证「初始是否显示」永远跟着 ``toolbox`` 的取值 ✓。
        """
        display = 'flex' if on else 'none'
        self.chart.run_script(
            f'''; (function () {{
                // 多格布局：**只显示鼠标所在那一格**的工具箱 ✓
                window.__pl_toolbox_on__ = {json.dumps(bool(on))};
                // ★ 用一条 CSS 兜底：`createToolBox()` 可能晚于这里执行（引擎
                //   在 load / rAF 里建），只靠 display 会"闪一下"甚至一直显示 ✗
                //   （用户 2026-11-26：初始化不该出现画线工具）
                if (!document.getElementById('pl-toolbox-css')) {{
                    var st = document.createElement('style');
                    st.id = 'pl-toolbox-css';
                    st.textContent =
                        'html.pl-toolbox-off .toolbox {{ display: none !important; }}';
                    document.head.appendChild(st);
                }}
                document.documentElement.classList.toggle(
                    'pl-toolbox-off', !{json.dumps(bool(on))});
                if (typeof window.__pl_toolbox_apply__ === 'function') {{
                    window.__pl_toolbox_apply__();
                    return;
                }}
                var c = {self.chart.id};
                var apply = function () {{
                    if (c && c.toolBox && c.toolBox.div) {{
                        c.toolBox.div.style.display = {json.dumps(display)};
                        return true;
                    }}
                    return false;
                }};
                if (apply()) {{ return; }}
                var tries = 0;
                var timer = setInterval(function () {{
                    if (apply() || ++tries > 100) {{ clearInterval(timer); }}
                }}, 100);
            }})();''',
            run_last=run_last)

    def _on_toolbox_active(self, chart_id: str) -> None:
        """鼠标进入某一格 → 记下来（"清空当前画线"以它为单位 ✓）"""
        self._toolbox_active_id = str(chart_id or '')

    def _grid_chart_of(self, chart_id: str):
        """chart.id → 那一格的图表；找不到返回主图 ✓"""
        for chart in (self.ismain_grid or {}).values():
            if getattr(chart, 'id', None) == chart_id:
                return chart
        return self.chart

    def _grid_contract_of(self, chart) -> str:
        """那一格的图表 → 合约名（画线存盘用的 key）✓"""
        for name, item in (self.ismain_grid or {}).items():
            if item is chart:
                return str(name)
        return str(self.contract)

    def _clear_drawings_on(self, charts) -> None:
        """把给定几张图的画布清干净（内存里那份由调用方处理 ✓）"""
        for chart in charts:
            try:
                chart.run_script(
                    f'if ({chart.id}.toolBox) {chart.id}.toolBox.clearDrawings()')
            except Exception:                                    # noqa: BLE001
                ...

    def _active_draw_chart(self):
        """当前画线对象：鼠标最后进入的那一格（没有就用主图）✓"""
        chart = self._grid_chart_of(self._toolbox_active_id or self.chart.id)
        if chart is None or self.contract in INFO_PAGES:
            return self.chart
        return chart

    def _on_save_drawings(self, drawings: str) -> None:
        """画线变化回调：更新内存 dict 并写回 drawings.json。"""
        self.chart.toolbox._save_drawings(drawings)
        self._save_drawings()

    def _load_drawings(self) -> None:
        """从 drawings.json 读入所有合约的画线。"""
        self.chart.toolbox.drawings = _read_drawings_file()

    def _save_drawings(self) -> None:
        """把当前所有画线写回 drawings.json（和主题/字体分开，互不重写）。"""
        try:
            _write_drawings_file(self.chart.toolbox.drawings)
        except Exception as error:
            print('[strategy_window] 保存画线失败:', error)

    def _clear_current_drawings(self) -> None:
        """清空**鼠标最后点击那一格**的画线 ✓

        多格布局时，一格 = 一个合约（1 分钟 / 5 分钟各一份画线），以前只清
        主图那份 → 大周期怎么都删不掉 ✗（用户 2026-11-26）。
        """
        if self.contract in INFO_PAGES:
            return
        chart = self._active_draw_chart()
        key = self._grid_contract_of(chart)
        # ★ 画线是**跨周期镜像**的：同一合约的每个周期都要清（否则另一格还在 ✓）
        names = next((items for items in (self._draw_groups or {}).values()
                      if key in items), None) or [key]
        charts = [self._draw_chart_of(str(name)) for name in names]
        if chart not in charts:
            charts.append(chart)
        for name in names:
            self.chart.toolbox.drawings.pop(str(name), None)
        self.chart.toolbox.drawings.pop(key, None)
        self._clear_drawings_on(charts)
        self._save_drawings()

    def _clear_all_drawings(self) -> None:
        """清空**当前页所有格**的画线（含多周期的每一格 ✓）

        以前只清主图那一块画布 → 大周期那格还留着 ✗（用户 2026-11-26）
        """
        charts = [self.chart, *[c for c in (self.ismain_grid or {}).values()
                                if c is not self.chart]]
        # 当前页涉及哪些合约：主图合约 + 每一格的合约名
        keys = {str(self.contract)}
        for chart in charts:
            keys.add(self._grid_contract_of(chart))
        for key in list(keys):
            self.chart.toolbox.drawings.pop(key, None)
        self._clear_drawings_on(charts)
        self._save_drawings()

    # ------------------------------------------------------ 可视范围记忆
    def _lock_view(self) -> None:
        """开始切合约：期间 JS 报回来的可视范围一概不记（那是过渡态 ✗）。"""
        self._view_lock_depth += 1

    def _unlock_view(self) -> None:
        self._view_lock_depth = max(0, self._view_lock_depth - 1)

    def install_view_tracking(self) -> None:
        """让 JS 在可视范围变化时**主动回包**（幂等 ✓）。

        以前只在 ``_save_view`` 里同步调 ``get_visible_logical_range()``（阻塞式
        往返）—— 在 pywebview 主线程上很容易读不到/超时，于是什么都存不下来，
        表现为「每次切合约都回到初始视图」✗。改成事件驱动后：用户平移/缩放/``fit()``
        都会推一条 ``minibt_view_range_~_from;;;to`` 回来，存下来**不阻塞** ✓
        """
        if self._view_tracking:
            return
        chart = getattr(self, 'chart', None)
        win = getattr(chart, 'win', None)
        handlers = getattr(win, 'handlers', None)
        if chart is None or not isinstance(handlers, dict):
            return
        try:
            handlers['minibt_view_range'] = self._on_view_range
            chart.run_script(
                f"(function(){{var c={getattr(chart, 'id', 'null')};"
                "if(!c||!c.chart||!c.chart.timeScale)return;"
                "var ts=c.chart.timeScale();"
                "if(ts.__minibtViewHooked)return;ts.__minibtViewHooked=true;"
                "ts.subscribeVisibleLogicalRangeChange(function(r){"
                "if(!r)return;window.callbackFunction('minibt_view_range_~_'"
                "+r.from+';;;'+r.to);});})()")
            self._view_tracking = True
        except Exception as error:                               # noqa: BLE001
            print('[strategy_window] 可视范围跟踪安装失败:', error)

    def _on_view_range(self, from_logical=None, to_logical=None) -> None:
        """JS 回包：把当前合约的可见范围存下来（过渡态/信息页忽略 ✓）。"""
        if self._view_lock_depth > 0:
            return                        # 切合约/重建过程中的过渡态，不记
        contract = str(getattr(self, 'contract', ''))
        if contract in INFO_PAGES:
            return                        # 信息页不记 K 线视口 ✓
        self._remember_view(contract, from_logical, to_logical)

    def _remember_view(self, key: str, from_logical, to_logical) -> None:
        """存 ``(根数, 右端相对最后一根的偏移, 右端绝对值)`` ✓。

        只记根数不够：若用户把最后一根拖离右轴（右端留白），恢复时固定
        ``to = 最后一根`` 会把留白吃掉，表现为“切回来最后一根紧贴右轴”✗。
        偏移取不到（拿不到总根数）时留 ``None``，恢复就按**绝对值**来 ✓。
        """
        try:
            from_, to = float(from_logical), float(to_logical)
        except (TypeError, ValueError):
            return
        if from_ != from_ or to != to:                # NaN
            return
        length = max(1, int(round(to - from_)))
        offset = None
        try:
            total = len(self.chart.candle_data)
            if total > 0:
                offset = int(round(to)) - (total - 1)
        except Exception:                                        # noqa: BLE001
            offset = None
        self._view_ranges[key] = (length, offset, int(round(to)))

    def _save_view(self, key: str = '') -> None:
        """记住当前可见范围（**优先用事件流**，拿不到才同步读一次 ✓）。

        ★ 以前只靠同步调 ``get_visible_logical_range()``（阻塞式往返）—— 在
        pywebview 主线程上很容易读不到/超时 → 什么都存不下来 → 表现为
        「每次切合约都回到初始视图」✗。现在 JS 每次范围变化就主动回包
        （``install_view_tracking``），这里只需要处理“从来没收到过事件”的兜底 ✓
        """
        key = key or self.contract
        if key in self._view_ranges:
            return                        # 事件流已实时记好，不需要阻塞往返 ✓
        # 窗口还没加载/显示时读不到可视范围（会卡在回包队列上），直接跳过
        if not getattr(getattr(self.chart, 'win', None), 'loaded', False):
            return
        try:
            logical = self.chart.get_visible_logical_range()
            if logical and logical.get('to') is not None:
                self._remember_view(key, logical.get('from'), logical.get('to'))
        except Exception:
            pass                      # 读不到时忽略

    def _restore_view(self, key: str = '') -> None:
        """切回某个页面时：显示最近行情，并保持上次的可见根数 + 右端留白。"""
        key = key or self.contract
        saved = self._view_ranges.get(key)
        if not saved:
            return
        # 兼容旧格式：``int``（只存了根数）/ ``(length, offset)`` ✓
        if not isinstance(saved, tuple):
            length, offset, to_abs = int(saved), 0, None
        elif len(saved) >= 3:
            length, offset, to_abs = saved[0], saved[1], saved[2]
        else:
            length, offset = saved
            to_abs = None
        try:
            total = len(self.chart.candle_data)
        except Exception:                                        # noqa: BLE001
            total = 0
        if offset is not None and int(offset) >= 0:
            # 当时就贴在右端（跟随最新）→ 锚定最后一根，新 K 线照常往后走 ✓
            to = max(0, total - 1) + int(offset)
        elif to_abs is not None:
            # 当时翻到了**历史区**（右端离最后一根很远）→ 恢复同一个绝对窗口 ✓
            to = int(to_abs)
        else:
            to = max(0, total - 1) + int(offset or 0)
        try:
            # ★ 用 ``to - length``（而不是 ``to - length + 1``）：``length`` 本来
            #   就是**跨度** ``round(to - from)`` —— 减 1 会让每次切回来都少一根
            #   ✗（原实现的隐性缺陷）
            from_ = max(0, to - int(length))
            self.chart.set_visible_logical_range(from_, to)
        except Exception:
            pass

    # ------------------------------------------------------------------ 运行
    def show(self, block: bool = True) -> None:
        if self._jupyter:
            return self._show_in_jupyter()
        # 浏览器 + live 图表：只有在**真的** notebook 里才用 iframe 内嵌；
        # 普通脚本（如 `python cci.py`）必须开浏览器标签，否则
        # `display(IFrame(...))` 只会打印一个对象、图表就没了。
        if bool(getattr(self, '_browser', False)) and _in_notebook() and \
                bool(getattr(getattr(self, 'chart', None), 'live', False)):
            self._show_in_jupyter()
            return
        self.chart.show(block=block)

    def _show_in_jupyter(self) -> str:
        """Jupyter：启动本地 SSE 服务，用 IFrame 内嵌（宽度自适应单元格）。

        ``width='100%'``：iframe 跟着 Jupyter 窗口/单元格宽度伸缩，页内的
        `Handler.reSize()`（autosize）会随之 resize 图表。
        """
        url = self.chart.show(block=False, open_browser=False)
        if not _in_notebook():
            # 兜底：不在 notebook 里却走到这里（如某些封装直接把 jupyter 传成
            # True）—— 用浏览器打开，保证能看图。
            try:
                import webbrowser
                webbrowser.open(url)
            except Exception:
                pass
            print('[strategy_window] 图表地址:', url)
            return url
        try:
            from IPython.display import IFrame, display
            display(IFrame(url, width='100%',
                           height=self.chart.height or 700))
        except Exception as error:
            print('[strategy_window] Jupyter 内嵌失败（页面地址）:', url, error)
        return url


def demo_backtest(seed: int, trades: int, profit: float, rows: int = 160):
    """造一份差异明显的回测结果（演示用）。"""
    rng = np.random.default_rng(seed)
    times = pd.date_range('2024-01-01', periods=rows, freq='D')
    equity = pd.DataFrame({'time': times,
                           'value': 1e6 + np.cumsum(rng.normal(profit / rows,
                                                               80, rows))})
    return {
        'stats': {'final_profit': profit, 'total_return': profit / 1e6,
                  'total_fee': 0.0, 'profit_ratio': 0.88,
                  'mean_profit': profit / max(trades, 1),
                  'sharpe_ratio': rng.normal(0, 0.2),
                  'max_drawdown': abs(rng.normal(0.02, 0.01)),
                  'var': 0.0, 'risk_return_ratio': rng.normal(0, 0.1),
                  'win_rate': 0.27 if profit < 0 else 0.62,
                  'win_count': int(trades * (0.27 if profit < 0 else 0.62)),
                  'loss_count': int(trades * (0.73 if profit < 0 else 0.38)),
                  'total_trades': trades,
                  'mean_loss': -abs(profit / max(trades, 1)) * 2},
        'equity': equity,
        'pnl': pd.DataFrame({'time': pd.date_range('2024-01-01', periods=trades,
                                                   freq='h'),
                             'value': rng.normal(profit / max(trades, 1), 20,
                                                 trades)}),
        'trades': pd.DataFrame({
            'time': pd.date_range('2024-01-01', periods=trades, freq='h'),
            'direction': ['long' if i % 2 else 'short' for i in range(trades)],
            'price': np.round(6000 + np.cumsum(rng.normal(0, 5, trades)), 1),
            'qty': [1] * trades,
            'pnl': np.round(rng.normal(profit / max(trades, 1), 30, trades), 2),
            'balance': np.round(1e6 + np.cumsum(
                rng.normal(profit / max(trades, 1), 30, trades)), 2)}),
    }


def main() -> None:
    window = StrategyWindow(
        strategies=('CCIStrategy', 'MAStrategy', 'BreakoutStrategy'),
        contracts=lambda strategy: {
            'CCIStrategy': ('DCE.pp2601', 'DCE.pp2605'),
            'MAStrategy': ('SHFE.rb2601',),
            'BreakoutStrategy': ('CZCE.SR601', 'DCE.i2601', 'DCE.m2601'),
        }.get(strategy, ('DCE.pp2601',)),
        panes={'CCIStrategy': ('CCI 20',), 'MAStrategy': ('MA 5',),
               'BreakoutStrategy': ('ATR 14',)})
    # 每个策略各登记一份**不同**的回测结果
    window.set_backtest(strategy='CCIStrategy', **
                        demo_backtest(1, 459, -765.0))
    window.set_backtest(strategy='MAStrategy', **demo_backtest(2, 37, 1234.5))
    window.set_backtest(strategy='BreakoutStrategy',
                        **demo_backtest(3, 96, 5200.0))
    print('[strategy_window] 策略:', window.strategies)
    print('[strategy_window] 当前合约栏:', window.chart.topbar['contract'].options)
    window.show(block=True)


if __name__ == '__main__':
    main()
