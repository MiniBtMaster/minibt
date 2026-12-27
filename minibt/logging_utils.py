# -*- coding: utf-8 -*-
"""库侧轻量结构化日志工具（P1-10）。

默认不改变既有 stdout 行为；需要结构化日志时显式配置::

    from minibt.logging_utils import configure_logging, get_logger, log_event
    configure_logging(level='INFO', json_format=True)
    log_event(get_logger('minibt.backtest'), 'backtest.finish',
              bars=10000, loop_ms=12.3)
"""
from __future__ import annotations

import json
import logging
import time

__all__ = ['JsonFormatter', 'configure_logging', 'get_logger', 'log_event']


class JsonFormatter(logging.Formatter):
    """单行 JSON 日志：time / level / logger / event / 业务字段 ✓"""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            'time': time.strftime('%Y-%m-%dT%H:%M:%S',
                                  time.localtime(record.created)),
            'level': record.levelname,
            'logger': record.name,
            'event': getattr(record, 'event', record.getMessage()),
        }
        fields = getattr(record, 'fields', None)
        if isinstance(fields, dict):
            payload.update(fields)
        if record.exc_info:
            payload['exception'] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def get_logger(name: str = 'minibt') -> logging.Logger:
    return logging.getLogger(str(name or 'minibt'))


def configure_logging(*, level: str | int = 'INFO',
                      json_format: bool = False,
                      stream=None,
                      name: str = 'minibt') -> logging.Logger:
    """配置 ``minibt`` logger（可选 JSON 单行 / 自定义 logger 名）；返回 logger ✓"""
    logger = get_logger(name)
    logger.disabled = False
    logging.disable(logging.NOTSET)
    numeric = (getattr(logging, str(level).upper(), logging.INFO)
               if isinstance(level, str) else int(level))
    logger.setLevel(numeric)
    handler = logging.StreamHandler(stream) if stream is not None else None
    if handler is None:
        handler = next((item for item in logger.handlers
                        if getattr(item, '_minibt_handler', False)), None)
    if handler is None:
        handler = logging.StreamHandler()
    handler._minibt_handler = True        # type: ignore[attr-defined]
    handler.setFormatter(JsonFormatter() if json_format else logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s: %(message)s'))
    if handler not in logger.handlers:
        logger.handlers = [handler]
    return logger


def log_event(logger: logging.Logger, event: str,
              *, level: int = logging.INFO, **fields) -> None:
    """记录带结构化字段的事件（不要求 JSON handler）✓"""
    extra = {'event': str(event), 'fields': dict(fields)}
    logger.log(level, str(event), extra=extra)
