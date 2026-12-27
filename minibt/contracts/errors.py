# -*- coding: utf-8 -*-
"""统一异常层次（P1 起步）。

旧代码仍可捕获 ``ValueError`` / ``FileNotFoundError``（数据错误子类保留兼容），
新代码可以按 ``MinibtError`` 统一捕获并读取 ``hint`` 修复建议。
"""
from __future__ import annotations

__all__ = ['MinibtError', 'ConfigError', 'DataError', 'DataNotFoundError',
           'StrategyError', 'BrokerError']


class MinibtError(Exception):
    """minibt 所有可预期业务错误的基类。"""
    code = 'MINIBT_ERROR'

    def __init__(self, message: str, *, hint: str = '', code: str | None = None):
        super().__init__(message)
        self.message = str(message)
        self.hint = str(hint or '')
        if code:
            self.code = code

    def __str__(self) -> str:
        text = self.message
        if self.hint:
            text += f'\n修复建议：{self.hint}'
        return text

    def to_dict(self) -> dict:
        """错误可序列化结构（code / message / hint）✓"""
        return {
            'code': str(self.code),
            'message': self.message,
            'hint': self.hint,
        }


class ConfigError(MinibtError, ValueError):
    code = 'MINIBT_CONFIG_ERROR'


class DataError(MinibtError, ValueError):
    code = 'MINIBT_DATA_ERROR'


class DataNotFoundError(DataError, FileNotFoundError):
    code = 'MINIBT_DATA_NOT_FOUND'


class StrategyError(MinibtError):
    code = 'MINIBT_STRATEGY_ERROR'


class BrokerError(MinibtError):
    code = 'MINIBT_BROKER_ERROR'
