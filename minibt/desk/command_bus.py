# -*- coding: utf-8 -*-
"""P2-2 命令总线起步：统一绑定 / 查找 / 契约清单（兼容 `Desk.commands()`）。

不改变既有 ``command_table.SPECS`` 与各域 ``COMMANDS``；
只把「命令字典绑定 + 查找 + 契约导出」收口成一个可复用对象，供后续
MCP / CLI / HTTP / 命令面板共享。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .command_table import COMMAND_DOMAIN, DOMAIN_SOURCES, SPECS
from .command_schema import COMMAND_SCHEMAS, validate_command_payload


@dataclass(frozen=True)
class CommandSpec:
    """命令元数据（P2-2：供命令面板 / MCP / CLI 共享）。"""
    name: str
    handler: str
    domain: str = 'app'
    permissions: tuple[str, ...] = ()
    side_effect: bool = False
    schema: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            'name': self.name,
            'handler': self.handler,
            'domain': self.domain,
            'permissions': list(self.permissions),
            'side_effect': bool(self.side_effect),
            'schema': {
                str(key): (value.__name__ if isinstance(value, type)
                           else type(value).__name__)
                for key, value in (self.schema or {}).items()
            },
        }


class CommandBus:
    """把 ``command -> 方法名`` 绑定到具体 desk 实例，并缓存绑定结果 ✓"""

    def __init__(self, owner: Any,
                 specs: dict[str, str] | None = None,
                 *, domains: tuple[str, ...] | None = None):
        self.owner = owner
        self.domains = tuple(domains or ())
        source = SPECS if specs is None else specs
        if self.domains:
            wanted = set(self.domains)
            source = {command: handler for command, handler in source.items()
                      if COMMAND_DOMAIN.get(command) in wanted}
        self.specs = dict(source)
        self._commands: dict[str, Callable] | None = None

    def invalidate(self) -> None:
        self._commands = None

    def commands(self) -> dict[str, Callable]:
        if self._commands is None:
            self._commands = {
                command: getattr(self.owner, handler)
                for command, handler in self.specs.items()
            }
        return self._commands

    def resolve(self, command: str) -> Callable | None:
        return self.commands().get(str(command or ''))

    def dispatch(self, command: str, payload: dict | None = None) -> Any:
        handler = self.resolve(command)
        if handler is None:
            return None
        return handler(payload or {})

    def spec(self, command: str) -> CommandSpec | None:
        name = str(command or '')
        handler = self.specs.get(name)
        if handler is None:
            return None
        return CommandSpec(
            name=name, handler=handler,
            domain=COMMAND_DOMAIN.get(name, 'app'),
            schema=dict(COMMAND_SCHEMAS.get(name) or {}))

    def validate(self, command: str, payload: Any) -> dict[str, Any]:
        return validate_command_payload(command, payload)

    def command_specs(self) -> list[CommandSpec]:
        return [self.spec(name) for name in sorted(self.specs)
                if self.spec(name) is not None]

    def contract(self) -> dict[str, Any]:
        grouped: dict[str, list[str]] = {}
        for command in sorted(self.specs):
            domain = COMMAND_DOMAIN.get(command, 'app')
            grouped.setdefault(domain, []).append(command)
        details = {item.name: item.to_dict()
                   for item in self.command_specs()}
        return {
            'count': len(self.specs),
            'commands': sorted(self.specs),
            'specs': dict(self.specs),
            'specs_detail': details,
            'domain_counts': {name: len(rows)
                              for name, rows in DOMAIN_SOURCES.items()},
            'domains': grouped,
        }
