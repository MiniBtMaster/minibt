"""因子分析图表（``minibt.lab.report``）

复刻 qlib 的 7 张分析图，**全部用 pylightcharts** 渲染：

| 函数 | 对应 qlib / `tradingview/*.png` |
| --- | --- |
| :func:`group_cumulative` | 图 1：Group1..N + long-short + long-average 累计收益 |
| :func:`return_distribution` | 图 2：long-short / long-average 收益分布（直方图 + KDE） |
| :func:`ic_series` | 图 3：每日 IC 柱状 |
| :func:`monthly_ic` | 图 4：月度 IC 热力图 |
| :func:`ic_qq` | 图 5：IC 分布 + 正态 Q-Q |
| :func:`autocorrelation` | 图 6：因子自相关 |
| :func:`portfolio_report` | 图 7：组合报告（多 pane；需要组合回测输出） |

设计：

* 纯数据层（``PanelFactorReport``）→ 图表层（本模块）**分开**，图不重算统计；
* 时间轴图用 ``HeadlessChart``；数值轴（分布 / Q-Q / 热力图）用
  ``HeadlessOptionsChart``（``pylightcharts.numeric`` 的 options 图，横轴是数字）；
* 没有 matplotlib / plotly 依赖。

生成 HTML / PNG::

    from minibt.lab.report import build_charts

    charts = build_charts(report)          # {名字: HeadlessChart}
    charts['group_cum'].save_html('g.html')
    charts['group_cum'].render('g.png')
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from pylightcharts import shapes
from pylightcharts.headless import HeadlessChart

__all__ = ['HeadlessOptionsChart', 'build_charts', 'save_charts',
           'group_cumulative', 'cumulative_curves', 'return_distribution', 'ic_series',
           'monthly_ic', 'ic_distribution', 'ic_qq', 'autocorrelation',
           'portfolio_report']

#: 图表配色（尽量贴近 qlib / plotly 默认）
COLORS = {
    'Group1': '#1f77b4', 'Group2': '#ff7f0e', 'Group3': '#2ca02c',
    'Group4': '#d62728', 'Group5': '#9467bd',
    'long-short': '#8c564b', 'long-average': '#e377c2',
}
FALLBACK_COLORS = ('#17becf', '#bcbd22', '#7f7f7f', '#aec7e8')

#: 组合报告（图 7）的列颜色——尽量贴近 qlib / plotly 默认 ✓
PORTFOLIO_COLORS = {
    'cum_bench': '#1f77b4',
    'cum_return_wo_cost': '#ff7f0e',
    'cum_return_w_cost': '#2ca02c',
    'return_wo_mdd': '#d62728',
    'return_w_cost_mdd': '#9467bd',
    'cum_ex_return_wo_cost': '#8c564b',
    'cum_ex_return_w_cost': '#e377c2',
    'turnover': '#7f7f7f',
    'cum_ex_return_w_cost_mdd': '#bcbd22',
    'cum_ex_return_wo_cost_mdd': '#17becf',
}

#: 时间轴图最多画多少根（分钟数据可能上万根，前端别卡 ✓）
MAX_POINTS = 2000


def _theme_palette(theme: str) -> dict[str, Any]:
    """实验/因子图表主题 → 背景 / 文字 / 网格（支持 Solarized 暖色 ✓）"""
    name = str(theme or 'dark').strip().lower()
    if 'solarized' in name:
        return {
            'light': True, 'background': '#fdf6e3', 'text': '#3b3a32',
            'muted': '#7a7461', 'grid': 'rgba(101,123,131,0.14)',
            'panel': 'rgba(255,250,240,0.84)',
        }
    if name == 'light':
        return {
            'light': True, 'background': '#ffffff', 'text': '#1f2329',
            'muted': '#6b7280', 'grid': 'rgba(0,0,0,0.08)',
            'panel': 'rgba(255,255,255,0.72)',
        }
    return {
        'light': False, 'background': '#0e1117', 'text': '#d1d4dc',
        'muted': '#9aa4b2', 'grid': 'rgba(255,255,255,0.08)',
        'panel': 'rgba(20,22,28,0.72)',
    }


def _chrome_html(title: str, legend, theme: str, width: int = 940,
                 height: int = 400, legend_position: str = 'right') -> str:
    """标题 + 图例（DOM 覆盖层；qlib 原图也是标题 + 右上角图例 ✓）"""
    palette = _theme_palette(theme)
    text = palette['text']
    muted = palette['muted']
    panel = palette['panel']
    rows = ''.join(
        f'<div class="row"><span class="sw" style="background:{color}"></span>'
        f'<span>{name}</span></div>'
        for name, color in legend)
    legend_html = (f'<div class="report-legend" style="background:{panel}">'
                   f'{rows}</div>' if legend else '')
    legend_css = ('left:12px;right:auto;' if legend_position == 'left'
                  else 'right:74px;')
    return f'''<style>
.report-title{{position:fixed;top:6px;left:0;right:0;text-align:center;
  font:13px -apple-system,"Segoe UI",Roboto,"Microsoft YaHei",sans-serif;
  color:{text};z-index:9999;pointer-events:none;letter-spacing:.2px;}}
.report-legend{{position:fixed;top:6px;right:12px;z-index:9999;
  padding:4px 8px;border-radius:4px;line-height:1.5;
  font:11px -apple-system,"Segoe UI",Roboto,"Microsoft YaHei",sans-serif;
  color:{muted};pointer-events:none;}}
.report-legend .row{{display:flex;align-items:center;gap:6px;white-space:nowrap;}}
.report-legend .sw{{display:inline-block;width:14px;height:3px;border-radius:2px;}}
/* 普通图例在右上角价格轴左侧；汇总图可以放左上角 ✓ */
.report-legend{{top:24px;{legend_css}}}
</style><div class="report-title">{title}</div>{legend_html}'''


def _inject_chrome(html: str, title: str, legend, theme: str,
                   width: int = 940, height: int = 400,
                   legend_position: str = 'right') -> str:
    if not title and not legend:
        return html
    chrome = _chrome_html(title, legend, theme, width=width, height=height,
                          legend_position=legend_position)
    return html.replace('<body>', '<body>' + chrome, 1)


class _ReportChart(HeadlessChart):
    """带标题 / 图例覆盖层的无头图（PNG / HTML 都带上 ✓）"""

    report_title: str = ''
    report_legend: list = []
    report_theme: str = 'dark'
    report_legend_position: str = 'left'

    def to_html(self, title: str = 'pylightcharts') -> str:
        width, height = getattr(self, '_viewport', (940, 400))
        return _inject_chrome(super().to_html(title), self.report_title,
                              self.report_legend, self.report_theme,
                              width=int(width), height=int(height),
                              legend_position=self.report_legend_position)


class HeadlessOptionsChart(_ReportChart):
    """数值横轴的无头图（直方图 / Q-Q / 热力图 ✓）"""

    _chart_kind = 'options'
    _time_based = False

    def set(self, df=None, keep_drawings: bool = False):
        raise TypeError('OptionsChart 没有 K 线；用 add_series / add_custom_series')


def _chart(numeric: bool = False, width: int = 900, height: int = 420,
           theme: str = 'dark'):
    chart = (HeadlessOptionsChart if numeric else _ReportChart)(
        width=int(width), height=int(height))
    chart.report_theme = str(theme)
    palette = _theme_palette(theme)
    # HeadlessChart.to_html 用 win._theme 决定 body 背景；不设会在浅色图
    # 周围留一圈黑边（x 轴看着像黑的 ✗）
    try:
        chart.win._theme = {'background': palette['background']}
    except Exception:                                            # noqa: BLE001
        pass
    _apply_theme(chart, theme)
    return chart


def _apply_theme(chart, theme: str) -> None:
    """手动上色（★ 不能用 ``chart.theme()``：数值横轴图会被重置成空白 ✗）"""
    palette = _theme_palette(theme)
    background = palette['background']
    text = palette['text']
    grid = palette['grid']
    try:
        chart.apply_options(
            layout={'background': {'type': 'solid', 'color': background},
                    'text_color': text},
            grid={'vert_lines': {'color': grid},
                  'horz_lines': {'color': grid}})
    except Exception:                                            # noqa: BLE001
        pass


def _x_labels(chart, positions, labels, price: float,
              pane_index: int = 0, color: str = '#9aa4b2') -> None:
    """数值横轴没有合适的刻度格式 → 自己在底部画文字标签 ✓"""
    rows = [{'time': float(x), 'value': float(price),
             'shapes': [shapes.text(float(price), str(text), font_size=10,
                                    color=color)]}
            for x, text in zip(positions, labels)]
    series = chart.add_custom_series('x labels', pane_index=pane_index)
    series.set(pd.DataFrame(rows), format_cols=False,
               shapes=lambda row: row['shapes'])


def _finish(chart, title: str = '') -> None:
    """收尾：标题 + 图例 + fit（图例从已创建的 series 自动取 ✓）"""
    chart.report_title = title
    legend = []
    for line in chart.lines():
        name = str(getattr(line, 'name', '') or '')
        if not name or name in ('x labels', 'labels'):
            continue
        options = getattr(line, '_local_options', None) or {}
        color = (options.get('color') or options.get('lineColor')
                 or options.get('fillColor') or '#1f77b4')
        legend.append((name, str(color)))
    chart.report_legend = legend
    chart.fit()


def _set_axis_formatter(chart, *, decimals: int | None = None,
                       integer: bool = False, price: bool = False) -> None:
    """数值横轴的刻度格式（1e-3 这种小值默认全显示成 0 ✓）

    ★ 不能用 ``time_scale_options(visible=False)``：隐藏坐标轴会让
    custom series 整片不渲染（实测 ✗），所以改成格式化刻度。
    """
    name = f'labFmt{abs(hash((decimals, integer, price))) % 10 ** 6}'
    if price:
        body = ('const value = Number(price); '
                'return Number.isFinite(value) ? value.toFixed(0) : "";')
        chart.register_js_callback(name, params=['price'], body=body)
        chart.set_price_formatter_callback(name)
        return
    if integer:
        body = ('const value = Number(time); '
                'return Number.isFinite(value) ? value.toFixed(0) : "";')
    else:
        digits = 4 if decimals is None else int(decimals)
        body = ('const value = Number(time); '
                f'return Number.isFinite(value) ? value.toFixed({digits}) : "";')
    chart.register_js_callback(name, params=['time'], body=body)
    chart.set_tick_mark_formatter(name)


def _color(name: str, index: int = 0) -> str:
    return COLORS.get(name) or FALLBACK_COLORS[index % len(FALLBACK_COLORS)]


def _tail(frame: pd.DataFrame, limit: int = MAX_POINTS) -> pd.DataFrame:
    return frame.iloc[-int(limit):] if len(frame) > limit else frame


def _line_frame(index, values) -> pd.DataFrame:
    return pd.DataFrame({'time': index, 'value': np.asarray(values, dtype=float)})


def _set_series(series, index, values, name: str | None = None) -> bool:
    """给 ``series`` 喂数据（列名必须 = series.name，否则 pylightcharts 报错 ✓）

    ★ 必须**丢掉 NaN / inf**：pylightcharts 会把 NaN 编码成 ``null``，
    Lightweight Charts 的 setData 遇到 ``value: null`` 会抛
    ``Uncaught Error: Value is null``，整条线（甚至整张图）就不画了 ✗。
    """
    label = name or getattr(series, 'name', '') or 'value'
    frame = pd.DataFrame({'time': index,
                          label: np.asarray(values, dtype=float)})
    frame = frame[np.isfinite(frame[label])]
    if frame.empty:
        return False
    series.set(frame, format_cols=False)
    return True


def _has_finite(values) -> bool:
    """有至少一个有限值才建 series；空 series 会让 LWC 的 fit/autoscale
    抛 ``Value is null``（整张图空白 ✗）"""
    array = np.asarray(values, dtype=float).reshape(-1)
    return bool(np.isfinite(array).any())


def _kde(values, points, bandwidth: float | None = None) -> np.ndarray:
    """高斯核密度（Silverman 带宽；不引 scipy ✓）"""
    clean = np.asarray(pd.Series(values).dropna(), dtype=float)
    points = np.asarray(points, dtype=float)
    if clean.size < 2:
        return np.zeros_like(points)
    std = float(clean.std(ddof=1))
    if not np.isfinite(std) or std == 0:
        return np.zeros_like(points)
    width = float(bandwidth) if bandwidth else 1.06 * std * clean.size ** (-0.2)
    z = (points[:, None] - clean[None, :]) / width
    density = np.exp(-0.5 * z * z).sum(axis=1)
    return density / (clean.size * width * np.sqrt(2 * np.pi))


def _histogram(values, bins: int = 20) -> tuple[np.ndarray, np.ndarray]:
    clean = np.asarray(pd.Series(values).dropna(), dtype=float)
    if clean.size == 0:
        return np.array([]), np.array([])
    counts, edges = np.histogram(clean, bins=int(bins))
    centers = (edges[:-1] + edges[1:]) / 2.0
    return counts, centers


def _heat_color(value: float, low: float, high: float) -> str:
    """蓝 → 白 → 红（IC 正负色；qlib 热力图同款 ✓）"""
    if not np.isfinite(value):
        return 'rgba(0,0,0,0)'
    span = (high - low) or 1.0
    ratio = max(-1.0, min(1.0, (value - ((high + low) / 2)) / (span / 2)))
    if ratio >= 0:
        start, end = (247, 247, 247), (178, 24, 43)      # 白 → 红
    else:
        start, end = (247, 247, 247), (33, 102, 172)     # 白 → 蓝
        ratio = -ratio
    red = int(start[0] + (end[0] - start[0]) * ratio)
    green = int(start[1] + (end[1] - start[1]) * ratio)
    blue = int(start[2] + (end[2] - start[2]) * ratio)
    return f'#{red:02x}{green:02x}{blue:02x}'


# ---------------------------------------------------------------------------
# 图 1：分组累计收益
# ---------------------------------------------------------------------------
def group_cumulative(report, width: int = 940, height: int = 498,
                     theme: str = 'dark', limit: int = MAX_POINTS):
    """Group1..N / long-short / long-average 的累计收益 ✓"""
    frame = report.group_cum.dropna(how='all')
    if frame.empty:
        raise ValueError('报告里没有分组收益（单标的模式不画这张图）')
    frame = _tail(frame, limit)
    chart = _chart(width=width, height=height, theme=theme)
    for index, name in enumerate(frame.columns):
        values = frame[name].to_numpy()
        if not _has_finite(values):
            continue
        series = chart.add_series('Line', name, color=_color(name, index),
                                  line_width=2)
        _set_series(series, frame.index, values, name=name)
    _finish(chart, 'Cumulative Return')
    return chart


#: 汇总累计收益图颜色（20 条以内尽量区分 ✓）
CUM_COLORS = (
    '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b',
    '#e377c2', '#7f7f7f', '#bcbd22', '#17becf', '#aec7e8', '#ffbb78',
    '#98df8a', '#ff9896', '#c5b0d5', '#c49c94', '#f7b6d2', '#c7c7c7',
    '#dbdb8d', '#9edae5', '#393b79', '#637939', '#8c6d31', '#843c39',
)


def _sample_curve(values: pd.Series, limit: int = 2000) -> pd.Series:
    """汇总图抽稀（保留首尾，避免 1 万根分钟数据无法全宽显示）✓"""
    if len(values) <= limit:
        return values
    step = max(1, int(np.ceil(len(values) / limit)))
    sampled = values.iloc[::step]
    if sampled.index[-1] != values.index[-1]:
        sampled = pd.concat([sampled, values.iloc[[-1]]])
    return sampled


def cumulative_curves(curves, width: int = 1600, height: int = 360,
                      theme: str = 'dark',
                      title: str = 'Cumulative Return'):
    """多合约 × 多因子 × 多 horizon 的累计收益汇总图（单独一行）✓

    ``curves``：``{曲线名: Series(index=时间, values=累计收益)}``。
    曲线只画收益，不画合约价格；iframe 宽度由 desk 自适应。
    """
    if not curves:
        raise ValueError('汇总累计收益没有曲线')
    chart = _chart(width=width, height=height, theme=theme)
    # ★ LWC 默认 minBarSpacing=0.5：分钟数据 1 万根时首尾约 5000px，
    #   1600px 视口根本放不下；fitContent 也只能显示一段。汇总图允许
    #   更小的 bar 间距，才能一次看完整段历史 ✓
    try:
        chart.time_scale_options(min_bar_spacing=0.01)
    except Exception:                                            # noqa: BLE001
        pass
    for index, (name, values) in enumerate(curves.items()):
        values = _sample_curve(values)
        series = chart.add_series('Line', str(name),
                                  color=CUM_COLORS[index % len(CUM_COLORS)],
                                  line_width=1)
        _set_series(series, values.index, values.to_numpy(), name=str(name))
    chart.report_legend_position = 'left'
    _finish(chart, title)
    # ★ 显式把可视范围设成首尾时间：LWC 的 fitContent 在自动尺寸/部分
    #   浏览器里只给出一段，汇总图默认应看到全部数据 ✓
    try:
        index = next(iter(curves.values())).index
        if len(index) >= 2:
            chart.set_visible_range(index[0], index[-1])
    except Exception:                                            # noqa: BLE001
        pass
    return chart


# ---------------------------------------------------------------------------
# 图 2：多空 / 多空均值 收益分布
# ---------------------------------------------------------------------------
def return_distribution(report, width: int = 940, height: int = 413,
                        theme: str = 'dark', bins: int = 26):
    """long-short / long-average 的收益分布（直方图 + KDE ✓）"""
    frame = report.group_returns
    if frame.empty:
        raise ValueError('报告里没有分组收益（单标的模式不画这张图）')
    columns = [name for name in ('long-short', 'long-average')
               if name in frame.columns]
    chart = _chart(numeric=True, width=width, height=height, theme=theme)
    for index, name in enumerate(columns):
        values = frame[name].dropna()
        if values.empty:
            continue
        counts, centers = _histogram(values, bins)
        pane = chart.add_pane() if index else 0
        histogram = chart.add_series('Histogram', f'{name} hist',
                                     pane_index=pane,
                                     color=_color(name, index))
        _set_series(histogram, centers, counts)
        if centers.size >= 2:
            density = _kde(values, centers) * values.size * (
                centers[1] - centers[0])
            curve = chart.add_series('Line', f'{name} kde', pane_index=pane,
                                     color='#29b6f6', line_width=2)
            _set_series(curve, centers, density)
    _set_axis_formatter(chart, decimals=4)
    _finish(chart, 'long-short / long-average')
    return chart


# ---------------------------------------------------------------------------
# 图 3：IC 时间序列
# ---------------------------------------------------------------------------
def ic_series(report, width: int = 940, height: int = 489,
              theme: str = 'dark', limit: int = MAX_POINTS):
    """每日 IC 柱状（正绿负红）；Rank IC 另画一条线 ✓"""
    ic = report.ic.dropna()
    if ic.empty:
        raise ValueError('报告里没有 IC')
    ic = ic.iloc[-int(limit):]
    rank_ic = report.rank_ic.reindex(ic.index)
    chart = _chart(width=width, height=height, theme=theme)
    positive = ic.where(ic >= 0)
    negative = ic.where(ic < 0)
    for values, name, color in ((positive, 'IC > 0', '#26a69a'),
                                (negative, 'IC < 0', '#ef5350')):
        if not _has_finite(values.to_numpy()):
            continue
        series = chart.add_series('Histogram', name, color=color,
                                  base=0.0)
        _set_series(series, ic.index, values.to_numpy())
    if _has_finite(rank_ic.to_numpy()):
        line = chart.add_series('Line', 'Rank IC', color='#f6c343',
                                line_width=1)
        _set_series(line, ic.index, rank_ic.to_numpy())
    _finish(chart, 'Information Coefficient (IC)')
    return chart


# ---------------------------------------------------------------------------
# 图 4：月度 IC 热力图
# ---------------------------------------------------------------------------
def monthly_ic(report, width: int = 940, height: int = 465,
               theme: str = 'dark'):
    """year × month 的 IC 热力图（custom series 画格子 ✓）"""
    table = report.monthly_ic
    if table.empty:
        raise ValueError('报告里没有月度 IC')
    years = [int(item) for item in table.index]
    months = [int(item) for item in table.columns]
    values = table.to_numpy(dtype=float)
    finite = values[np.isfinite(values)]
    low = float(finite.min()) if finite.size else 0.0
    high = float(finite.max()) if finite.size else 1.0

    chart = _chart(numeric=True, width=width, height=height, theme=theme)
    # ★ lightweight-charts 的 series data 要求 **time 唯一**：每个月份一行，
    #   该月所有年份的格子放进同一行的 `shapes` 列表（拆成多行会被整段丢弃 ✗）
    rows = []
    for x_index, _month in enumerate(months):
        block = []
        used = []
        for y_index, year in enumerate(years):
            value = values[y_index, x_index]
            if not np.isfinite(value):
                continue
            block.append(shapes.rect(
                year - 0.46, year + 0.46, -0.46, 0.46,
                fill_color=_heat_color(value, low, high),
                border_color='rgba(255,255,255,0.15)'))
            used.append(year)
        if not block:
            continue
        rows.append({'time': x_index + 1,
                     'value': (min(used) + max(used)) / 2,
                     'low': min(used) - 0.5, 'high': max(used) + 0.5,
                     'shapes': block})
    if not rows:
        raise ValueError('月度 IC 全是缺失')
    heat = chart.add_custom_series('Monthly IC')
    heat.set(pd.DataFrame(rows), format_cols=False,
             shapes=lambda row: row['shapes'])
    _set_axis_formatter(chart, integer=True)      # x = 月份
    _set_axis_formatter(chart, price=True)        # y = 年份（不要小数）
    _finish(chart, 'Monthly IC')
    return chart


# ---------------------------------------------------------------------------
# 图 5：IC 分布 + Q-Q
# ---------------------------------------------------------------------------
def ic_distribution(report, width: int = 940, height: int = 453,
                    theme: str = 'dark', bins: int = 22):
    """IC 直方图 + KDE（图 5 的左半边 ✓）"""
    ic = report.ic.dropna()
    if ic.size < 3:
        raise ValueError('IC 样本太少，画不了分布')
    chart = _chart(numeric=True, width=width, height=height, theme=theme)
    counts, centers = _histogram(ic, bins)
    histogram = chart.add_series('Histogram', 'IC hist', color='#5b8ff9')
    _set_series(histogram, centers, counts)
    if centers.size >= 2:
        density = _kde(ic, centers) * ic.size * (centers[1] - centers[0])
        curve = chart.add_series('Line', 'IC KDE', color='#29b6f6',
                                 line_width=2)
        _set_series(curve, centers, density)
    _set_axis_formatter(chart, decimals=4)
    _finish(chart, 'IC')
    return chart


def ic_qq(report, width: int = 940, height: int = 453,
          theme: str = 'dark'):
    """Q-Q：理论正态分位 vs 观测分位（图 5 的右半边 ✓）"""
    qq = report.qq
    if not qq or not qq.get('theoretical'):
        raise ValueError('IC 样本太少，画不了 Q-Q')
    chart = _chart(numeric=True, width=width, height=height, theme=theme)
    theoretical = np.asarray(qq['theoretical'], dtype=float)
    observed = np.asarray(qq['observed'], dtype=float)
    # 点数太多会把 HTML 撑到几 MB（每分钟一根就是上万点）→ 等距抽稀 ✓
    stride = max(1, int(len(theoretical) // 600))
    pairs = [(float(x), float(y))
             for x, y in zip(theoretical[::stride], observed[::stride])
             if np.isfinite(x) and np.isfinite(y)]
    rows = [{'time': x, 'value': y,
             'shapes': [shapes.circle(y, radius=3, color='#29b6f6')]}
            for x, y in pairs]
    scatter = chart.add_custom_series('Q-Q')
    scatter.set(pd.DataFrame(rows), format_cols=False,
                shapes=lambda row: row['shapes'])
    line = chart.add_series('Line', '45°', color='#8c8c8c', line_width=1)
    _set_series(line, qq['line'][0], qq['line'][1], name='45°')
    _set_axis_formatter(chart, decimals=1)
    _finish(chart, 'IC Normal Dist. Q-Q')
    return chart


def autocorrelation(report, width: int = 940, height: int = 495,
                    theme: str = 'dark', limit: int = MAX_POINTS):
    """每日因子自相关（秩相关）✓"""
    series = report.autocorr.replace([np.inf, -np.inf], np.nan).dropna()
    if series.empty:
        raise ValueError('报告里没有自相关（单标的模式才有时序自相关）')
    series = series.iloc[-int(limit):]
    chart = _chart(width=width, height=height, theme=theme)
    line = chart.add_series('Line', 'Auto Correlation', color='#1f77b4',
                            line_width=2)
    _set_series(line, series.index, series.to_numpy())
    _finish(chart, 'Auto Correlation')
    return chart


# ---------------------------------------------------------------------------
# 图 7：组合报告（多 pane；Phase 3 组合回测的输出接这里）
# ---------------------------------------------------------------------------
def portfolio_report(frame: pd.DataFrame, width: int = 940,
                     height: int = 1131, theme: str = 'dark'):
    """组合报告（7 个 pane，对齐 qlib ``report_graph`` ✓）

    Args:
        frame: 两种都行：
            * 原始 ``report_normal``（``bench`` / ``return`` / ``cost`` /
              ``turnover``）→ 内部套用 qlib 的派生口径；
            * 已经派生的 ``report_data``（``cum_*`` / ``*_mdd``）。
    """
    if frame is None or frame.empty:
        raise ValueError('portfolio_report 需要 report_normal（非空）')
    from .portfolio import build_report_data

    data = (build_report_data(frame)
            if {'bench', 'return', 'cost'} <= set(frame.columns) else frame)
    data = _tail(data, MAX_POINTS)

    layout = (
        ('cum_bench', 'cum_return_wo_cost', 'cum_return_w_cost'),
        ('return_wo_mdd',),
        ('return_w_cost_mdd',),
        ('cum_ex_return_wo_cost', 'cum_ex_return_w_cost'),
        ('turnover',),
        ('cum_ex_return_w_cost_mdd',),
        ('cum_ex_return_wo_cost_mdd',),
    )
    chart = _chart(width=width, height=height, theme=theme)
    # 主图 : 副图 = 3 : 1 → 主图占整图 1/3 ✓
    try:
        chart.set_pane_stretch(0, 3)
    except Exception:                                            # noqa: BLE001
        pass
    pane = 0
    color_index = 0
    # 只给「至少有一列存在」的分组建 pane（否则会留下空白 pane ✗）
    present = [names for names in layout
               if any(str(name) in data.columns for name in names)]
    for index, names in enumerate(present):
        if index:
            pane = chart.add_pane()
            try:
                chart.set_pane_stretch(index, 1)
            except Exception:                                    # noqa: BLE001
                pass
        for name in names:
            if name not in data.columns:
                continue
            values = data[name].to_numpy()
            if not _has_finite(values):
                continue
            is_mdd = str(name).endswith('_mdd')
            series = chart.add_series(
                'Histogram' if is_mdd else 'Line', str(name),
                pane_index=pane,
                color=PORTFOLIO_COLORS.get(str(name))
                or _color(str(name), color_index),
                **({'base': 0.0} if is_mdd else {}))
            _set_series(series, data.index, values)
            color_index += 1

    # 最大回撤区间（灰色竖条，qlib 同款 ✓）
    try:
        cumulative = data['cum_return_wo_cost']
        end_date = cumulative.idxmin()
        start_date = cumulative.loc[:end_date].idxmax()
        # 一路新高（idxmin 在第一根）→ 没有回撤区间，别画一条竖线 ✗
        if end_date > start_date and end_date != data.index[0]:
            chart.vertical_span(start_date, end_date,
                                color='rgba(128,128,128,0.18)')
    except Exception:                                            # noqa: BLE001
        pass
    _finish(chart, 'Portfolio Report')
    return chart


# ---------------------------------------------------------------------------
# 批量生成 / 保存
# ---------------------------------------------------------------------------
def build_charts(report, theme: str = 'dark', include=None) -> dict:
    """按需生成图表（单标的模式会自动跳过截面图 ✓）"""
    if include is None:
        include = ('group_cum', 'distribution', 'ic', 'monthly_ic',
                   'ic_hist', 'qq', 'autocorr')
    charts = {}
    for name in include:
        try:
            if name == 'group_cum':
                charts[name] = group_cumulative(report, theme=theme)
            elif name == 'distribution':
                charts[name] = return_distribution(report, theme=theme)
            elif name == 'ic':
                charts[name] = ic_series(report, theme=theme)
            elif name == 'monthly_ic':
                charts[name] = monthly_ic(report, theme=theme)
            elif name == 'ic_hist':
                charts[name] = ic_distribution(report, theme=theme)
            elif name == 'qq':
                charts[name] = ic_qq(report, theme=theme)
            elif name == 'autocorr':
                charts[name] = autocorrelation(report, theme=theme)
        except (ValueError, KeyError):
            continue
    return charts


def save_charts(report, directory, theme: str = 'dark',
                prefix: str = '', include=None) -> dict[str, str]:
    """生成 HTML 文件（desk iframe / 浏览器直接打开 ✓）

    Args:
        include: 只生成这些图（默认全部 7 张；不存在的自动跳过）
    """
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    stem = f'{prefix}_' if prefix else ''
    paths = {}
    for name, chart in build_charts(report, theme=theme,
                                    include=include).items():
        path = root / f'{stem}{name}.html'
        chart.save_html(str(path))
        paths[name] = str(path)
    return paths
