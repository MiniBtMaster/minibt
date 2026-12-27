# -*- coding: utf-8 -*-
"""P2-2 命令 payload 轻量 schema（先覆盖高频命令，未声明命令保持宽松兼容）。"""
from __future__ import annotations

from typing import Any

__all__ = ['COMMAND_SCHEMAS', 'validate_command_payload']

#: 命令 → {字段: 期望类型}
COMMAND_SCHEMAS: dict[str, dict[str, Any]] = {
    'theme_preset': {'action': str, 'name': str, 'to': str, 'path': str, 'data': str},
    'set_theme': {'theme': str},
    'switch_symbol': {'symbol': str},
    'terminal_resize': {'cols': int, 'rows': int},
    'terminal_input': {'data': str},
    'perf_stats': {},
    'risk_reset': {},
    'local_list': {},
    'local_load': {'name': str},
    'set_adjust': {'mode': str},
}


def validate_command_payload(command: str, payload: Any) -> dict[str, Any]:
    """按 schema 校验命令 payload；未声明 schema 时直接通过 ✓"""
    name = str(command or '')
    schema = COMMAND_SCHEMAS.get(name)
    errors: list[str] = []
    if payload is not None and not isinstance(payload, dict):
        errors.append('payload 必须是对象')
        return {'ok': False, 'errors': errors, 'checked': bool(schema)}
    data = payload if isinstance(payload, dict) else {}
    if schema:
        for field, expected in schema.items():
            if field not in data:
                continue
            value = data.get(field)
            if expected is int:
                if isinstance(value, bool) or not isinstance(value, int):
                    errors.append(f'{field} 必须是 int')
            elif expected is float:
                if isinstance(value, bool) or not isinstance(
                        value, (int, float)):
                    errors.append(f'{field} 必须是数字')
            elif expected is str:
                if not isinstance(value, str):
                    errors.append(f'{field} 必须是 str')
            elif expected is bool:
                if not isinstance(value, bool):
                    errors.append(f'{field} 必须是 bool')
    return {'ok': not errors, 'errors': errors, 'checked': bool(schema)}
