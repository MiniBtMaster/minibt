# -*- coding: utf-8 -*-
"""``ChartModel``：可视化的中立图形模型（P1-7 第一步）。

只放数据、不放渲染：``bars / panes / overlays / markers / meta`` 均可
JSON 序列化；Bokeh / pylightcharts / desk 适配器后续只消费这个模型。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

__all__ = ['ChartModel']


@dataclass
class ChartModel:
    version: str = '1'
    symbol: str = ''
    bars: list[dict[str, Any]] = field(default_factory=list)
    panes: list[dict[str, Any]] = field(default_factory=list)
    overlays: list[dict[str, Any]] = field(default_factory=list)
    markers: list[dict[str, Any]] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChartModel":
        """从 ``to_dict()`` / JSON 反序列化并做基础校验 ✓"""
        if not isinstance(data, dict):
            raise ValueError('ChartModel.from_dict 需要 dict')
        model = cls(
            version=str(data.get('version') or '1'),
            symbol=str(data.get('symbol') or ''),
            bars=list(data.get('bars') or []),
            panes=list(data.get('panes') or []),
            overlays=list(data.get('overlays') or []),
            markers=list(data.get('markers') or []),
            meta=dict(data.get('meta') or {}),
        )
        return model

    @classmethod
    def from_strategy(cls, strategy, **kwargs) -> "ChartModel":
        """从已完成回测/已加载的 Strategy 提取 ChartModel ✓"""
        from ..viz.extract import extract_chart_model
        return extract_chart_model(strategy, **kwargs)

    @classmethod
    def from_result(cls, result, **kwargs) -> "ChartModel":
        """从 ``BacktestResult`` 提取 ChartModel（需保留 strategy 实例）✓"""
        model = result.to_chart_model(**kwargs)
        if model is None:
            raise ValueError('BacktestResult 未保留 strategy 实例，无法提取 ChartModel')
        return model

    def validate(self, *, check_json: bool = True) -> None:
        """基础结构校验（失败抛 ``ValueError``）✓

        ``check_json=False`` 跳过 ``json.dumps``（实时策略每拍提取
        3000~6000 根 K 线时，整份序列化校验要 12~28ms；调用方刚构造
        出来的模型结构已知合法时可关闭 ✓）。默认行为不变。
        """
        if not isinstance(self.version, str) or not self.version:
            raise ValueError('ChartModel.version 必须是非空字符串')
        if not isinstance(self.bars, list):
            raise ValueError('ChartModel.bars 必须是 list')
        last_time = None
        for index, bar in enumerate(self.bars):
            if not isinstance(bar, dict):
                raise ValueError(f'bars[{index}] 必须是 dict')
            for key in ('time', 'open', 'high', 'low', 'close'):
                if key not in bar:
                    raise ValueError(f'bars[{index}] 缺少 {key!r}')
            t = bar['time']
            if not isinstance(t, (int, float)):
                raise ValueError(f'bars[{index}].time 必须是数值时间戳')
            if last_time is not None and t < last_time:
                raise ValueError('bars 时间必须单调递增')
            last_time = t
        for index, overlay in enumerate(self.overlays):
            if not isinstance(overlay, dict) or 'kind' not in overlay:
                raise ValueError(f'overlays[{index}] 必须是含 kind 的 dict')
        for index, marker in enumerate(self.markers):
            if not isinstance(marker, dict) or 'time' not in marker:
                raise ValueError(f'markers[{index}] 必须包含 time')
        if check_json:
            json.dumps(self.to_dict(), ensure_ascii=False, allow_nan=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            'version': self.version,
            'symbol': self.symbol,
            'bars': self.bars,
            'panes': self.panes,
            'overlays': self.overlays,
            'markers': self.markers,
            'meta': self.meta,
        }

    def to_pylightcharts_payload(self) -> dict[str, Any]:
        from ..viz.pylightcharts_adapter import to_pylightcharts_payload
        return to_pylightcharts_payload(self)

    def to_bokeh_payload(self) -> dict[str, Any]:
        from ..viz.bokeh_adapter import to_bokeh_payload
        return to_bokeh_payload(self)

    def to_bokeh_figure(self, **kwargs):
        from ..viz.bokeh_adapter import to_bokeh_figure
        return to_bokeh_figure(self, **kwargs)

    def to_json(self, path: str | None = None, indent: int | None = None) -> str:
        text = json.dumps(self.to_dict(), ensure_ascii=False,
                          allow_nan=False, indent=indent)
        if path:
            from pathlib import Path
            Path(path).write_text(text, encoding='utf-8')
        return text
