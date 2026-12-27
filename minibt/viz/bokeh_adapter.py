# -*- coding: utf-8 -*-
"""``ChartModel`` → Bokeh 适配器（P1-7 第一版）。

``to_bokeh_payload`` 是纯数据转换（无 bokeh 依赖，易测）；
``to_bokeh_figure`` 延迟导入 bokeh 生成主图/副图布局。
"""
from __future__ import annotations

from ..contracts.chart import ChartModel

__all__ = ['to_bokeh_payload', 'to_bokeh_figure']


def to_bokeh_payload(model: ChartModel, *, validate: bool = True) -> dict:
    if validate:
        model.validate()
    times = [bar.get('datetime') or bar['time'] for bar in model.bars]
    timestamps = [bar['time'] for bar in model.bars]

    def _series(field):
        return [bar.get(field) for bar in model.bars]

    overlays = []
    for item in model.overlays:
        values = item.get('values') or []
        by_time = {pair[0]: pair[1] for pair in values
                   if isinstance(pair, (list, tuple)) and len(pair) >= 2}
        overlays.append({
            'id': item.get('id'),
            'name': item.get('name'),
            'kind': item.get('kind'),
            'pane': item.get('pane', 'main'),
            'pane_kind': item.get('pane', 'main') == 'main',
            'style': dict(item.get('style') or {}),
            'times': times,
            'values': [by_time.get(timestamp) for timestamp in timestamps],
        })
    return {
        'version': model.version,
        'symbol': model.symbol,
        'x': times,
        'timestamps': timestamps,
        'open': _series('open'),
        'high': _series('high'),
        'low': _series('low'),
        'close': _series('close'),
        'volume': _series('volume'),
        'overlays': overlays,
        'markers': [dict(item) for item in model.markers],
        'panes': [dict(item) for item in model.panes],
        'meta': dict(model.meta),
    }


def _marker_glyph(shape: str) -> str:
    return {
        'arrowUp': 'triangle',
        'arrowDown': 'inverted_triangle',
        'circle': 'circle',
        'square': 'square',
    }.get(str(shape or ''), 'circle')


def to_bokeh_figure(model: ChartModel, *, width: int = 900,
                    height: int = 420):
    """生成 Bokeh Figure / column（延迟导入 bokeh；缺失时抛 ImportError）✓"""
    payload = to_bokeh_payload(model)
    from bokeh.layouts import column
    from bokeh.models import ColumnDataSource, HoverTool
    from bokeh.plotting import figure

    x = payload['x']
    main = figure(width=width, height=height, x_axis_type='datetime',
                  title=f'{model.symbol or payload["meta"].get("strategy", "Chart")}',
                  tools='pan,wheel_zoom,box_zoom,reset,save')
    up = [1 if (o is not None and c is not None and c >= o) else 0
          for o, c in zip(payload['open'], payload['close'])]
    colors = ['#26a69a' if flag else '#ef5350' for flag in up]
    body_top = [max(o, c) if o is not None and c is not None else None
                for o, c in zip(payload['open'], payload['close'])]
    body_bottom = [min(o, c) if o is not None and c is not None else None
                   for o, c in zip(payload['open'], payload['close'])]
    source = ColumnDataSource(data={
        'x': x,
        'open': payload['open'], 'high': payload['high'],
        'low': payload['low'], 'close': payload['close'],
        'volume': payload['volume'],
        'colors': colors, 'body_top': body_top, 'body_bottom': body_bottom,
    })
    # wick：high-low 线段；body：open/close 竖条（按涨跌着色）
    main.segment(x0='x', y0='low', x1='x', y1='high',
                 source=source, line_color='colors')
    main.vbar(x='x', top='body_top', bottom='body_bottom',
              width=0.6, source=source, fill_color='colors',
              line_color='colors', legend_label='price')
    main.add_tools(HoverTool(tooltips=[('time', '@x{%F %H:%M}'),
                                       ('open', '@open'), ('high', '@high'),
                                       ('low', '@low'), ('close', '@close')],
                             formatters={'@x': 'datetime'}))
    subfigures = []
    _skip_kinds = {'table', 'vp', 'watermark', 'span', 'candles'}
    for overlay in payload['overlays']:
        if overlay.get('kind') in _skip_kinds:
            continue
        if overlay['pane_kind']:
            main.line(x=x, y=overlay['values'], legend_label=overlay['name'] or '')
        else:
            sub = figure(width=width, height=160, x_axis_type='datetime',
                         title=overlay['name'] or overlay['pane'])
            sub.line(x=x, y=overlay['values'], color='#2196f3')
            subfigures.append(sub)
    time_map = dict(zip(payload['timestamps'], x))
    for marker in payload['markers']:
        marker_x = time_map.get(marker.get('time'), marker.get('time'))
        main.scatter(x=[marker_x], y=[marker.get('price')],
                     marker=_marker_glyph(marker.get('shape')),
                     color=marker.get('color', '#2196f3'), size=9)
    figs = [main] + subfigures
    return figs[0] if len(figs) == 1 else column(*figs)
