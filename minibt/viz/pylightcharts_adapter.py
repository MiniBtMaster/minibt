# -*- coding: utf-8 -*-
"""``ChartModel`` → pylightcharts / lightweight-charts 中立 payload 适配器。

只消费 ``ChartModel``，不做业务提取；前端 / desk 可以把此 payload 直接转成
图表更新指令（后续可逐步替换 strategy/realtime 里的多份提取逻辑）。
"""
from __future__ import annotations

from ..contracts.chart import ChartModel

__all__ = ['to_pylightcharts_payload']


def to_pylightcharts_payload(model: ChartModel,
                             *, validate: bool = True) -> dict:
    if validate:
        model.validate()
    overlays = []
    for item in model.overlays:
        entry = dict(item)
        # 统一成前端常用字段名：kind/name/data，同时保留原 values
        entry['data'] = list(item.get('values') or [])
        entry['overlay'] = bool(item.get('pane') == 'main')
        overlays.append(entry)
    markers = []
    for marker in model.markers:
        markers.append({
            'time': marker.get('time'),
            'position': marker.get('position', 'aboveBar'),
            'shape': marker.get('shape', 'circle'),
            'color': marker.get('color', '#2196f3'),
            'text': marker.get('text', ''),
            'side': marker.get('side'),
            'action': marker.get('action'),
            'price': marker.get('price'),
        })
    return {
        'version': model.version,
        'symbol': model.symbol,
        'bars': [dict(bar) for bar in model.bars],
        'panes': [dict(pane) for pane in model.panes],
        'indicators': overlays,
        'markers': markers,
        'meta': dict(model.meta),
    }
