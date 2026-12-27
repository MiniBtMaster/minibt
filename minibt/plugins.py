# -*- coding: utf-8 -*-
"""插件 manifest / 注册表最小实现（P1-9 起步）。

只做「manifest 版本校验 + 注册/解析」，不替换现有指标/策略/数据源机制；
后续把 ``packages.py`` / ``module_sdk.py`` / ``BaseFeed`` 逐步适配到这里。
"""
from __future__ import annotations

import dataclasses
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

__all__ = ['PluginManifest', 'PluginManifestError', 'PluginRegistry', 'API_VERSION',
           'validate_plugin_index',
           'PERMISSION_RISKS',
           'manifest_from_module_meta', 'manifest_from_feed',
           'manifest_from_pack', 'get_default_registry',
           'register_builtin_plugins']


class PluginManifestError(ValueError):
    pass


API_VERSION = '1.0'

#: 常见权限风险级别（索引 / 管理界面展示）
PERMISSION_RISKS = {
    'network': 'medium', 'file': 'high', 'exec': 'high',
    'ui': 'low', 'trade': 'high', 'system': 'high',
}


@dataclass(frozen=True)
class PluginManifest:
    id: str
    type: str = 'module'
    version: str = '0.1.0'
    api_version: str = API_VERSION
    entry: str = ''
    permissions: tuple[str, ...] = ()
    capabilities: dict[str, Any] = field(default_factory=dict)

    @property
    def major(self) -> int:
        try:
            return int(str(self.api_version).split('.')[0])
        except Exception:                                        # noqa: BLE001
            return -1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PluginManifest":
        return cls(
            id=str(data.get('id') or ''),
            type=str(data.get('type') or 'module'),
            version=str(data.get('version') or '0.1.0'),
            api_version=str(data.get('api_version') or API_VERSION),
            entry=str(data.get('entry') or ''),
            permissions=tuple(data.get('permissions') or ()),
            capabilities=dict(data.get('capabilities') or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            'id': self.id, 'type': self.type, 'version': self.version,
            'api_version': self.api_version, 'entry': self.entry,
            'permissions': list(self.permissions),
            'capabilities': dict(self.capabilities),
        }


def manifest_from_module_meta(meta: dict[str, Any]) -> PluginManifest:
    """把旧版 ``manifest.json`` / module_sdk 元信息转成 ``PluginManifest`` ✓"""
    data = dict(meta or {})
    package_type = str(data.get('type') or 'module')
    mapped_type = 'module' if package_type in (
        'personal_package', 'package', 'desk_module') else package_type
    capabilities = dict(data.get('capabilities') or {})
    if data.get('ui'):
        capabilities.setdefault('ui', True)
        mapped_type = 'viz' if mapped_type == 'module' else mapped_type
    if data.get('sideEffects') or data.get('side_effects'):
        capabilities.setdefault(
            'sideEffects',
            data.get('sideEffects') or data.get('side_effects'))
    return PluginManifest(
        id=str(data.get('id') or data.get('name') or ''),
        type=mapped_type,
        version=str(data.get('version') or '0.1.0'),
        api_version=str(data.get('api_version') or data.get('apiVersion')
                        or API_VERSION),
        entry=str(data.get('entry') or data.get('module') or ''),
        permissions=tuple(data.get('permissions') or ()),
        capabilities=capabilities,
    )


def manifest_from_feed(feed) -> PluginManifest:
    """从 desk ``BaseFeed`` 实例/类提取数据源插件 manifest ✓"""
    cls = feed if isinstance(feed, type) else feed.__class__
    kind = str(getattr(cls, 'kind', '') or getattr(feed, 'kind', '') or 'base')
    label = str(getattr(cls, 'label', '') or getattr(feed, 'label', '') or kind)
    supports_trade = bool(getattr(cls, 'supports_trade', False))
    reason = str(getattr(cls, 'read_only_reason', '') or '')
    capabilities = {
        'channel': str(getattr(feed, 'channel', '') or kind),
        'supports_trade': supports_trade,
        'read_only_reason': reason,
        'label': label,
    }
    return PluginManifest(
        id=f'feed.{kind}',
        type='data',
        version=str(getattr(cls, '__version__', '1.0.0')),
        api_version=API_VERSION,
        entry=f'{cls.__module__}:{cls.__name__}',
        permissions=('network',) if supports_trade else ('network',),
        capabilities=capabilities,
    )


def manifest_from_pack(pack) -> PluginManifest:
    """从 ``minibt.packs.Pack`` 提取功能包插件 manifest ✓"""
    name = str(getattr(pack, 'name', '') or pack)
    modules = tuple(getattr(pack, 'modules', ()) or ())
    return PluginManifest(
        id=f'pack.{name}',
        type='module',
        version=str(getattr(pack, '__version__', '1.0.0')),
        api_version=API_VERSION,
        entry=f'minibt.packs:{name}',
        capabilities={
            'label': str(getattr(pack, 'label', name)),
            'modules': list(modules),
            'download_mb': int(getattr(pack, 'download_mb', 0) or 0),
            'pip': str(getattr(pack, 'pip', '') or ''),
        },
    )


class PluginRegistry:
    """按 id / type 注册插件，支持 api_version 主版本校验。"""

    def __init__(self, *, api_version: str = API_VERSION,
                 state_path: str | os.PathLike | None = None):
        self.api_version = str(api_version)
        self._plugins: dict[str, PluginManifest] = {}
        self._entries: dict[str, Any] = {}
        self._disabled: set[str] = set()
        self._discovery_errors: list[dict[str, str]] = []
        self.last_warnings: list[dict[str, Any]] = []
        self.certification_notes: dict[str, str] = {}
        self._certified: dict[str, bool] = {}
        self._state_path: str | None = (
            os.fspath(state_path) if state_path else None)
        if self._state_path:
            self.load_state()

    @property
    def state_path(self) -> str | None:
        return self._state_path

    def state_dict(self) -> dict[str, Any]:
        return {
            'api_version': self.api_version,
            'disabled': sorted(self._disabled),
            'certified': {
                key: {
                    'certified': bool(value),
                    'note': self.certification_notes.get(key, ''),
                }
                for key, value in self._certified.items()
            },
        }

    def load_state(self, path: str | os.PathLike | None = None) -> bool:
        target = (os.fspath(path) if path is not None else self._state_path)
        if not target:
            return False
        try:
            data = json.loads(Path(target).read_text(encoding='utf-8'))
        except Exception:                                        # noqa: BLE001
            return False
        disabled = data.get('disabled') if isinstance(data, dict) else data
        if not isinstance(disabled, (list, tuple, set)):
            return False
        self._disabled = {str(item) for item in disabled if str(item)}
        cert = data.get('certified') if isinstance(data, dict) else None
        if isinstance(cert, dict):
            for key, item in cert.items():
                if isinstance(item, dict):
                    self._certified[str(key)] = bool(item.get('certified'))
                    note = str(item.get('note') or '')
                    if note:
                        self.certification_notes[str(key)] = note
                else:
                    self._certified[str(key)] = bool(item)
        return True

    def save_state(self, path: str | os.PathLike | None = None) -> bool:
        target = (os.fspath(path) if path is not None else self._state_path)
        if not target:
            return False
        try:
            file_path = Path(target)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = file_path.with_name(file_path.name + '.tmp')
            tmp.write_text(
                json.dumps(self.state_dict(), ensure_ascii=False, indent=2),
                encoding='utf-8')
            tmp.replace(file_path)
            if path is not None and not self._state_path:
                self._state_path = target
            return True
        except Exception:                                        # noqa: BLE001
            return False

    def register(self, manifest: PluginManifest, entry: Any = None) -> None:
        if not manifest.id:
            raise PluginManifestError('插件缺少 id')
        current_major = str(self.api_version).split('.')[0]
        if str(manifest.api_version).split('.')[0] != current_major:
            raise PluginManifestError(
                f'插件 {manifest.id} 的 api_version={manifest.api_version} '
                f'与当前 {self.api_version} 不兼容')
        self.last_warnings = self.upgrade_warnings(manifest)
        self._plugins[manifest.id] = manifest
        if entry is not None:
            self._entries[manifest.id] = entry

    def unregister(self, plugin_id: str) -> bool:
        self._disabled.discard(plugin_id)
        self._entries.pop(plugin_id, None)
        return self._plugins.pop(plugin_id, None) is not None

    def uninstall(self, plugin_id: str) -> bool:
        """卸载插件（unregister 的语义别名）✓"""
        return self.unregister(plugin_id)

    def disable(self, plugin_id: str) -> bool:
        """禁用已注册插件（保留安装信息，不可 resolve）✓"""
        if plugin_id not in self._plugins:
            return False
        self._disabled.add(plugin_id)
        self.save_state()
        return True

    def enable(self, plugin_id: str) -> bool:
        """启用插件✓"""
        if plugin_id not in self._plugins:
            return False
        self._disabled.discard(plugin_id)
        self.save_state()
        return True

    def set_certified(self, plugin_id: str, certified: bool = True,
                      *, note: str = '') -> bool:
        """标记 / 取消本地插件认证状态（写入 manifest capabilities）✓"""
        manifest = self._plugins.get(plugin_id)
        if manifest is None:
            return False
        caps = dict(manifest.capabilities)
        caps['certified'] = bool(certified)
        if note:
            caps['certification_note'] = str(note)
            self.certification_notes[plugin_id] = str(note)
        self._plugins[plugin_id] = dataclasses.replace(
            manifest, capabilities=caps)
        self._certified[plugin_id] = bool(certified)
        if note:
            self.certification_notes[plugin_id] = str(note)
        self.save_state()
        return True

    def set_enabled(self, plugin_id: str, enabled: bool = True) -> bool:
        """按布尔值启用 / 禁用（统一入口）✓"""
        return self.enable(plugin_id) if enabled else self.disable(plugin_id)

    def is_enabled(self, plugin_id: str) -> bool:
        return (plugin_id in self._plugins
                and plugin_id not in self._disabled)

    def manifest(self, plugin_id: str) -> PluginManifest | None:
        return self._plugins.get(plugin_id)

    @property
    def discovery_errors(self) -> list[dict[str, str]]:
        return [dict(item) for item in self._discovery_errors]

    def upgrade_warnings(self, manifest: PluginManifest) -> list[dict[str, Any]]:
        """比较已注册同 id 插件，返回版本 / 权限 / 类型变更提示 ✓"""
        existing = self._plugins.get(manifest.id)
        if existing is None:
            return []
        warnings: list[dict[str, Any]] = []
        if existing.version != manifest.version:
            warnings.append({
                'code': 'version_changed',
                'plugin': manifest.id,
                'from': existing.version,
                'to': manifest.version,
                'message': (f'插件 {manifest.id} 版本变更：'
                            f'{existing.version} → {manifest.version}'),
            })
        if existing.type != manifest.type:
            warnings.append({
                'code': 'type_changed',
                'plugin': manifest.id,
                'from': existing.type,
                'to': manifest.type,
                'message': f'插件 {manifest.id} 类型变更：'
                           f'{existing.type} → {manifest.type}',
            })
        if existing.api_version != manifest.api_version:
            warnings.append({
                'code': 'api_version_changed',
                'plugin': manifest.id,
                'from': existing.api_version,
                'to': manifest.api_version,
                'message': f'插件 {manifest.id} API 版本变更：'
                           f'{existing.api_version} → {manifest.api_version}',
            })
        old_perms = set(existing.permissions)
        new_perms = set(manifest.permissions)
        added = sorted(new_perms - old_perms)
        removed = sorted(old_perms - new_perms)
        if added:
            warnings.append({
                'code': 'permissions_added',
                'plugin': manifest.id,
                'permissions': added,
                'message': f'插件 {manifest.id} 新增权限：{added}',
            })
        if removed:
            warnings.append({
                'code': 'permissions_removed',
                'plugin': manifest.id,
                'permissions': removed,
                'message': f'插件 {manifest.id} 移除权限：{removed}',
            })
        return warnings

    def plugin_info(self, plugin_id: str) -> dict[str, Any] | None:
        manifest = self._plugins.get(plugin_id)
        if manifest is None:
            return None
        info = manifest.to_dict()
        info.update({
            'enabled': self.is_enabled(plugin_id),
            'disabled': plugin_id in self._disabled,
            'has_entry': plugin_id in self._entries,
            'certified': bool(self._certified.get(
                plugin_id, manifest.capabilities.get('certified'))),
            'certification_note': str(
                self.certification_notes.get(plugin_id)
                or manifest.capabilities.get('certification_note') or ''),
            'permission_risks': {
                item: PERMISSION_RISKS.get(item, 'unknown')
                for item in manifest.permissions
            },
        })
        return info

    def available(self, type: str | None = None) -> list[dict[str, Any]]:
        """轻量插件索引（含禁用插件及其状态，便于界面 / CLI 展示）✓"""
        items = self.list(type=type, include_disabled=True)
        return [self.plugin_info(item.id) for item in items
                if self.plugin_info(item.id) is not None]

    def index(self, *, type: str | None = None) -> dict[str, Any]:
        """可序列化的本地插件索引（供离线市场 / CLI / 桌面管理页使用）✓"""
        rows = self.available(type=type)
        return {
            'schema': 1,
            'api_version': self.api_version,
            'count': len(rows),
            'enabled': sum(1 for row in rows if row.get('enabled')),
            'disabled': sum(1 for row in rows if row.get('disabled')),
            'certified': sum(1 for row in rows if row.get('certified')),
            'high_risk': sum(
                1 for row in rows
                if any(level == 'high'
                       for level in (row.get('permission_risks') or {}).values())),
            'plugins': rows,
            'discovery_errors': self.discovery_errors,
        }

    def export_index(self, path, *, type: str | None = None) -> str:
        """把当前插件轻量索引写入 JSON 文件（原子替换）✓"""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + '.tmp')
        tmp.write_text(
            json.dumps(self.index(type=type), ensure_ascii=False, indent=2),
            encoding='utf-8')
        tmp.replace(target)
        return str(target)

    def resolve(self, plugin_id: str) -> Any:
        if plugin_id in self._disabled:
            raise KeyError(f'插件已禁用：{plugin_id}')
        if plugin_id not in self._entries:
            raise KeyError(f'插件未注册或没有入口：{plugin_id}')
        entry = self._entries[plugin_id]
        manifest = self._plugins[plugin_id]
        if not manifest.entry:
            return entry
        # 支持 "module.path:attr" 形式的延迟入口
        if isinstance(entry, str) and ':' in entry:
            import importlib
            module_name, attr = entry.split(':', 1)
            module = importlib.import_module(module_name)
            return getattr(module, attr)
        return entry

    def register_feed(self, feed) -> PluginManifest:
        manifest = manifest_from_feed(feed)
        self.register(manifest, entry=getattr(feed, '__class__', feed))
        return manifest

    def register_pack(self, pack) -> PluginManifest:
        manifest = manifest_from_pack(pack)
        self.register(manifest, entry=pack)
        return manifest

    def register_packs(self, packs=None) -> list[PluginManifest]:
        """批量注册 ``minibt.packs.PACKS``（或传入映射）中的功能包 ✓"""
        if packs is None:
            from .packs import PACKS as packs
        items = packs.values() if isinstance(packs, dict) else packs
        registered = []
        for pack in items:
            manifest = manifest_from_pack(pack)
            if self.manifest(manifest.id) is None:
                self.register(manifest, entry=pack)
            registered.append(manifest)
        return registered

    def register_feeds(self, feeds) -> list[PluginManifest]:
        """批量注册 desk ``BaseFeed`` 实例/类 ✓"""
        registered = []
        for feed in feeds:
            manifest = manifest_from_feed(feed)
            if self.manifest(manifest.id) is None:
                self.register(manifest,
                              entry=getattr(feed, '__class__', feed))
            registered.append(manifest)
        return registered

    def register_module_manifest(self, meta: dict[str, Any],
                                 entry: Any = None) -> PluginManifest:
        manifest = manifest_from_module_meta(meta)
        self.register(manifest,
                      entry=entry if entry is not None else manifest.entry)
        return manifest

    def discover_entry_points(self, group: str = 'minibt.plugins'):
        """从 Python entry_points 自动发现插件（manifest/dict/条目对象）✓"""
        try:
            from importlib.metadata import entry_points as _eps
            eps = _eps()
            if hasattr(eps, 'select'):
                selected = eps.select(group=group)
            elif isinstance(eps, dict):
                selected = eps.get(group, [])
            else:
                selected = [item for item in eps
                            if getattr(item, 'group', '') == group]
        except Exception:                                        # noqa: BLE001
            return []
        registered = []
        self._discovery_errors = []
        for ep in selected:
            try:
                payload = ep.load()
                if callable(payload) and not isinstance(payload, PluginManifest):
                    payload = payload()
                if isinstance(payload, PluginManifest):
                    manifest = payload
                    entry = payload.entry or ep
                elif isinstance(payload, dict):
                    manifest = manifest_from_module_meta(payload)
                    entry = manifest.entry or ep
                else:
                    manifest = PluginManifest(
                        id=str(getattr(ep, 'name', '') or 'plugin'),
                        entry=str(getattr(ep, 'value', '') or ''),
                        capabilities={})
                    entry = payload
                self.register(manifest, entry=entry)
                registered.append(manifest)
            except Exception as error:                           # noqa: BLE001
                self._discovery_errors.append({
                    'name': str(getattr(ep, 'name', '') or ''),
                    'value': str(getattr(ep, 'value', '') or ''),
                    'error': str(error),
                })
                continue
        return registered

    def list(self, type: str | None = None,
             include_disabled: bool = False) -> list[PluginManifest]:
        items = list(self._plugins.values())
        if not include_disabled:
            items = [item for item in items if item.id not in self._disabled]
        if type:
            items = [item for item in items if item.type == type]
        return sorted(items, key=lambda item: item.id)


#: 进程内默认插件注册表（应用层可直接用；测试可创建独立 PluginRegistry）✓
_DEFAULT_REGISTRY: PluginRegistry | None = None


def get_default_registry() -> PluginRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        state_path = os.environ.get('MINIBT_PLUGIN_STATE') or None
        _DEFAULT_REGISTRY = PluginRegistry(state_path=state_path)
    return _DEFAULT_REGISTRY


def register_builtin_plugins(registry: PluginRegistry | None = None):
    """把内置 ``PACKS`` 批量注册到指定/默认插件注册表 ✓"""
    reg = registry if registry is not None else get_default_registry()
    return reg.register_packs()


def validate_plugin_index(payload: dict[str, Any]) -> dict[str, Any]:
    """校验插件索引 JSON（P4 插件治理 / 离线索引交换）✓"""
    errors: list[str] = []
    data = payload if isinstance(payload, dict) else {}
    if not isinstance(payload, dict):
        errors.append('index 必须是 JSON 对象')
    if data.get('schema') != 1:
        errors.append('index.schema 必须为 1')
    plugins = data.get('plugins')
    if not isinstance(plugins, list):
        errors.append('index.plugins 必须是列表')
        plugins = []
    if data.get('count') != len(plugins):
        errors.append('index.count 与 plugins 数量不一致')
    seen = set()
    for index, item in enumerate(plugins):
        if not isinstance(item, dict):
            errors.append(f'plugins[{index}] 必须是对象')
            continue
        pid = str(item.get('id') or '')
        if not pid:
            errors.append(f'plugins[{index}] 缺少 id')
        elif pid in seen:
            errors.append(f'插件 id 重复：{pid}')
        seen.add(pid)
        for key in ('type', 'version', 'api_version'):
            if not item.get(key):
                errors.append(f'插件 {pid or index} 缺少 {key}')
        if not isinstance(item.get('enabled'), bool):
            errors.append(f'插件 {pid or index} enabled 必须是 bool')
    return {'ok': not errors, 'errors': errors,
            'count': len(plugins), 'ids': sorted(seen)}
