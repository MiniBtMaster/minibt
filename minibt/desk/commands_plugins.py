# -*- coding: utf-8 -*-
"""P3-6: 桌面插件管理服务适配层（Service -> Desk payload）。"""
from __future__ import annotations

from typing import Any

from .plugin_service import PluginService

__all__ = ['PluginAdminCommands']


class PluginAdminCommands:
    def plugin_service(self, state_path: str | None = None) -> PluginService:
        existing = getattr(self, '_plugin_service', None)
        if existing is None:
            if state_path:
                from ..plugins import PluginRegistry
                reg = PluginRegistry(state_path=state_path)
            else:
                reg = None
            existing = self._plugin_service = PluginService(reg)
            existing.ensure_builtin()
        return existing

    def plugin_manager_payload(self) -> dict[str, Any]:
        svc = self.plugin_service().ensure_builtin()
        return {
            'type': 'plugins',
            'summary': svc.summary(),
            'items': svc.list_plugins(include_disabled=True),
        }

    def plugin_manager_ui_payload(self) -> dict[str, Any]:
        """桌面插件页一次性 payload（概览 + 列表 + Markdown 摘要）✓"""
        svc = self.plugin_service().ensure_builtin()
        return {
            'type': 'plugin_manager',
            'summary': svc.summary(),
            'items': svc.list_plugins(include_disabled=True),
            'index': svc.index(),
            'markdown': svc.markdown(),
        }

    def plugin_manager_detail(self, plugin_id: str) -> dict[str, Any] | None:
        return self.plugin_service().detail(str(plugin_id))

    def plugin_manager_certify(self, plugin_id: str, *,
                               certified: bool = True,
                               note: str = '') -> dict[str, Any]:
        svc = self.plugin_service()
        ok = svc.set_certified(str(plugin_id), certified, note=note)
        return {'ok': bool(ok), 'plugin': svc.detail(str(plugin_id))}

    def plugin_manager_set_enabled(self, plugin_id: str,
                                   enabled: bool = True) -> dict[str, Any]:
        svc = self.plugin_service()
        ok = svc.set_enabled(str(plugin_id), enabled)
        return {'ok': bool(ok), 'plugin': svc.detail(str(plugin_id))}

    def plugin_manager_index(self) -> dict[str, Any]:
        return self.plugin_service().ensure_builtin().index()

    def plugin_manager_markdown(self) -> str:
        return self.plugin_service().ensure_builtin().markdown()

    def plugin_manager_validate_index(self, path: str) -> dict[str, Any]:
        return self.plugin_service().validate_index_file(str(path))

    def plugin_manager_validate_index_payload(self,
                                              payload: dict[str, Any]) -> dict[str, Any]:
        from ..plugins import validate_plugin_index
        return validate_plugin_index(payload)

    def plugin_manager_export(self, path: str) -> dict[str, Any]:
        svc = self.plugin_service()
        return {'ok': True, 'path': svc.export_index(str(path)),
                'index': svc.index()}
