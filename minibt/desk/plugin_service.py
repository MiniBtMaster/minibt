# -*- coding: utf-8 -*-
"""P3-6：桌面插件管理服务（列表 / 详情 / 认证 / 索引导出）。"""
from __future__ import annotations

from typing import Any

from ..plugins import PluginRegistry, get_default_registry

__all__ = ['PluginService']


class PluginService:
    """面向桌面 / CLI 的插件管理服务，不直接绑定 UI。"""

    def __init__(self, registry: PluginRegistry | None = None):
        self.registry = registry or get_default_registry()

    def ensure_builtin(self):
        try:
            from ..plugins import register_builtin_plugins
            register_builtin_plugins(self.registry)
        except Exception:                                        # noqa: BLE001
            ...
        return self

    def list_plugins(self, *, include_disabled: bool = True,
                     type: str | None = None,
                     include_builtin: bool = True) -> list[dict[str, Any]]:
        if include_builtin:
            self.ensure_builtin()
        rows = self.registry.available(type=type)
        if not include_disabled:
            rows = [row for row in rows if row.get('enabled')]
        return rows

    def detail(self, plugin_id: str) -> dict[str, Any] | None:
        self.ensure_builtin()
        return self.registry.plugin_info(str(plugin_id))

    def set_certified(self, plugin_id: str, certified: bool = True,
                      *, note: str = '') -> bool:
        if self.registry.manifest(plugin_id) is None:
            return False
        return self.registry.set_certified(
            plugin_id, certified, note=note)

    def set_enabled(self, plugin_id: str, enabled: bool = True) -> bool:
        if self.registry.manifest(plugin_id) is None:
            return False
        return self.registry.set_enabled(plugin_id, enabled)

    def index(self) -> dict[str, Any]:
        self.ensure_builtin()
        return self.registry.index()

    def export_index(self, path: str) -> str:
        self.ensure_builtin()
        return self.registry.export_index(path)

    def validate_index_file(self, path: str) -> dict[str, Any]:
        """校验离线插件索引 JSON（与 PluginRegistry.index 输出一致）✓"""
        import json
        from pathlib import Path
        from ..plugins import validate_plugin_index
        payload = json.loads(Path(path).read_text(encoding='utf-8'))
        return validate_plugin_index(payload)

    def summary(self, *, include_builtin: bool = True) -> dict[str, Any]:
        """插件管理页概览：数量 / 认证 / 高风险权限统计 ✓"""
        rows = self.list_plugins(include_disabled=True,
                                 include_builtin=include_builtin)
        high = 0
        for row in rows:
            risks = row.get('permission_risks') or {}
            if any(level == 'high' for level in risks.values()):
                high += 1
        return {
            'total': len(rows),
            'enabled': sum(1 for row in rows if row.get('enabled')),
            'disabled': sum(1 for row in rows if row.get('disabled')),
            'certified': sum(1 for row in rows if row.get('certified')),
            'high_risk': high,
        }


    def markdown(self, *, include_builtin: bool = True) -> str:
        """插件管理 Markdown 摘要（认证 / 权限风险 / 状态）✓"""
        summary = self.summary(include_builtin=include_builtin)
        rows = self.list_plugins(include_disabled=True,
                                 include_builtin=include_builtin)
        lines = ['# Plugin Manager Report', '',
                 f"- total: {summary['total']}",
                 f"- enabled: {summary['enabled']}",
                 f"- disabled: {summary['disabled']}",
                 f"- certified: {summary['certified']}",
                 f"- high_risk: {summary['high_risk']}", '',
                 '| id | type | version | enabled | certified | high_risk | note |',
                 '|---|---|---|---|---|---|---|']
        for row in rows:
            risks = row.get('permission_risks') or {}
            high = any(level == 'high' for level in risks.values())
            lines.append(
                f"| {row.get('id')} | {row.get('type')} | "
                f"{row.get('version')} | {row.get('enabled')} | "
                f"{row.get('certified')} | {high} | "
                f"{row.get('certification_note') or ''} |")
        return '\n'.join(lines).rstrip() + '\n'
