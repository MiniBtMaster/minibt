# -*- coding: utf-8 -*-
"""数据契约（P1 prototype）：``BarSchema`` / ``DataRequest``。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

__all__ = ['BarSchema', 'DataRequest']

DEFAULT_COLUMNS = ('open', 'high', 'low', 'close', 'volume')


@dataclass(frozen=True)
class BarSchema:
    """K 线表结构约定（canonical 列名 + 时区元信息）。"""
    time: str = 'datetime'
    columns: tuple[str, ...] = DEFAULT_COLUMNS
    timezone: str = 'UTC'

    @classmethod
    def from_dict(cls, data: dict) -> "BarSchema":
        if not isinstance(data, dict):
            raise ValueError('BarSchema.from_dict 需要 dict')
        columns = data.get('columns', DEFAULT_COLUMNS)
        return cls(
            time=str(data.get('time') or 'datetime'),
            columns=tuple(columns or ()),
            timezone=str(data.get('timezone') or 'UTC'),
        )

    def to_dict(self) -> dict:
        return {
            'time': self.time,
            'columns': list(self.columns),
            'timezone': self.timezone,
        }

    def validate(self) -> "BarSchema":
        if not str(self.time or '').strip():
            raise ValueError('BarSchema.time 不能为空')
        if not self.columns:
            raise ValueError('BarSchema.columns 不能为空')
        if any(not str(col or '').strip() for col in self.columns):
            raise ValueError('BarSchema.columns 不能包含空列名')
        if not str(self.timezone or '').strip():
            raise ValueError('BarSchema.timezone 不能为空')
        return self


@dataclass(frozen=True)
class DataRequest:
    """一次数据请求（本地 CSV 名或绝对路径均可放入 ``symbol``）。"""
    symbol: str
    cycle: int = 60
    start: str | None = None
    end: str | None = None
    limit: int | None = None
    adjust: Literal['none', 'qfq', 'hfq'] | None = None
    as_of: Any = None

    @classmethod
    def from_dict(cls, data: dict) -> "DataRequest":
        if not isinstance(data, dict):
            raise ValueError('DataRequest.from_dict 需要 dict')
        return cls(
            symbol=str(data.get('symbol') or ''),
            cycle=int(data.get('cycle', 60) or 60),
            start=data.get('start'),
            end=data.get('end'),
            limit=(int(data['limit']) if data.get('limit') is not None
                   else None),
            adjust=data.get('adjust'),
            as_of=data.get('as_of'),
        )

    def to_dict(self) -> dict:
        return {
            'symbol': self.symbol,
            'cycle': self.cycle,
            'start': self.start,
            'end': self.end,
            'limit': self.limit,
            'adjust': self.adjust,
            **({'as_of': self.as_of} if self.as_of is not None else {}),
        }

    def validate(self) -> "DataRequest":
        if not str(self.symbol or '').strip():
            raise ValueError('DataRequest.symbol 不能为空')
        if int(self.cycle) <= 0:
            raise ValueError('DataRequest.cycle 必须为正整数')
        if self.limit is not None and int(self.limit) <= 0:
            raise ValueError('DataRequest.limit 必须为正整数或 None')
        if self.adjust not in (None, 'none', 'qfq', 'hfq'):
            raise ValueError(f'DataRequest.adjust 不支持：{self.adjust!r}')
        return self
