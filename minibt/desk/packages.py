"""M6：个人指标 / 策略包（zip + manifest）本地导入导出。

安装包安全约束：
* manifest 必须在包内（支持根目录或单层目录）；
* 拒绝绝对路径 / 盘符 / ``..`` / 符号链接 / 非文本后缀；
* 限制文件数、单文件大小与总解压大小；
* manifest 里列出 ``files: {路径: sha256}`` 时必须逐个校验；
* 解压先到临时目录，全部校验通过才原子替换目标目录；
* 安装后把目录登记进个人目录（菜单直接可见），支持启停 / 卸载 / 导出。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from typing import Any

from . import personal as _personal

MANIFEST_NAME = 'manifest.json'
PACKAGES_DIRNAME = 'packages'
REGISTRY_NAME = '_registry.json'
MAX_FILES = 200
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 6 * 1024 * 1024
ALLOWED_SUFFIXES = (
    '.py', '.json', '.md', '.txt', '.toml', '.yaml', '.yml', '.csv',
    '.html', '.css', '.js',
)
_NAME_RE = re.compile(r'^[A-Za-z0-9_\u4e00-\u9fff.-]{1,80}$')
_DRIVE_RE = re.compile(r'^[A-Za-z]:')


def packages_root() -> str:
    return os.path.join(_personal.PERSONAL_ROOT, PACKAGES_DIRNAME)


def _root(root: str = '') -> str:
    return os.path.abspath(str(root or '') or packages_root())


def registry_path(root: str = '') -> str:
    return os.path.join(_root(root), REGISTRY_NAME)


def _load_registry(root: str = '') -> dict[str, Any]:
    path = registry_path(root)
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    packages = data.get('packages')
    if not isinstance(packages, dict):
        packages = {}
    return {'packages': packages}


def _save_registry(data: dict[str, Any], root: str = '') -> bool:
    path = registry_path(root)
    try:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return True
    except OSError:
        return False


def _safe_name(value: Any) -> str | None:
    text = str(value or '').strip()
    if not text or text.startswith('.') or '..' in text:
        return None
    if not _NAME_RE.match(text):
        return None
    return text


def _normalize_zip_name(raw: Any) -> str | None:
    text = str(raw or '').replace('\\', '/')
    if not text or '\x00' in text or text.startswith('/'):
        return None
    if _DRIVE_RE.match(text):
        return None
    parts = [part for part in text.split('/') if part not in ('', '.')]
    if not parts or any(part == '..' for part in parts):
        return None
    return '/'.join(parts)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data or b'').hexdigest()


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    try:
        mode = (int(info.external_attr or 0) >> 16) & 0o170000
    except Exception:                                            # noqa: BLE001
        return False
    return mode == 0o120000


def _manifest_info(manifest: dict[str, Any], prefix: str) -> dict[str, Any]:
    kind = str(manifest.get('type') or '').strip().lower()
    if kind not in ('indicator', 'strategy', 'module'):
        return {'ok': False,
                'error': 'manifest.type 必须是 indicator / strategy / module'}
    raw_name = manifest.get('name') or (
        prefix.rstrip('/').split('/')[-1] if prefix else '')
    name = _safe_name(raw_name)
    if name is None:
        return {'ok': False, 'error': 'manifest.name 不合法（不能含路径 / ..）'}
    version = str(manifest.get('version') or '0.0.0').strip()[:40]
    if not version:
        version = '0.0.0'
    return {
        'ok': True,
        'name': name,
        'type': kind,
        'version': version,
        'description': str(manifest.get('description') or '')[:300],
        'entry': manifest.get('entry'),
        'files': manifest.get('files'),
        'ui': manifest.get('ui'),
        'permissions': manifest.get('permissions'),
        'sideEffects': manifest.get('sideEffects',
                                    manifest.get('side_effects')),
        'api_version': str(manifest.get('api_version')
                           or manifest.get('apiVersion') or '1.0'),
        'capabilities': dict(manifest.get('capabilities') or {}),
    }


def inspect_package(zip_path: str) -> dict[str, Any]:
    """只读校验安装包（不写盘），返回 manifest 概要 ✓"""
    path = str(zip_path or '')
    if not path or not os.path.isfile(path):
        return {'ok': False, 'error': f'找不到安装包：{path}'}
    try:
        handle = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        return {'ok': False, 'error': f'不是有效的 zip：{error}'}
    with handle as zf:
        return _validate_zip(zf)


def _validate_zip(zf: zipfile.ZipFile) -> dict[str, Any]:
    infos = [info for info in zf.infolist() if not info.is_dir()]
    if not infos:
        return {'ok': False, 'error': '安装包是空的'}
    if len(infos) > MAX_FILES:
        return {'ok': False,
                'error': f'安装包文件太多（最多 {MAX_FILES} 个）'}
    total = 0
    normalized: list[tuple[zipfile.ZipInfo, str]] = []
    for info in infos:
        if _is_symlink(info):
            return {'ok': False, 'error': f'不允许符号链接：{info.filename}'}
        if int(info.file_size or 0) > MAX_FILE_BYTES:
            return {'ok': False,
                    'error': f'文件太大：{info.filename}'}
        total += int(info.file_size or 0)
        if total > MAX_TOTAL_BYTES:
            return {'ok': False, 'error': '安装包解压后体积超限'}
        name = _normalize_zip_name(info.filename)
        if name is None:
            return {'ok': False,
                    'error': f'不安全的路径：{info.filename}'}
        suffix = os.path.splitext(name.lower())[1]
        if suffix and suffix not in ALLOWED_SUFFIXES:
            return {'ok': False,
                    'error': f'不支持的文件类型：{name}'}
        normalized.append((info, name))
    candidates = [
        (info, name) for info, name in normalized
        if name == MANIFEST_NAME or name.endswith('/' + MANIFEST_NAME)
    ]
    if not candidates:
        return {'ok': False, 'error': '安装包缺少 manifest.json'}
    manifest_item, manifest_name = min(
        candidates, key=lambda pair: pair[1].count('/'))
    prefix = manifest_name[:-len(MANIFEST_NAME)]
    for _info, name in normalized:
        if prefix and not name.startswith(prefix):
            return {'ok': False, 'error': '安装包目录结构不一致'}
    try:
        raw = zf.read(manifest_item)
        manifest = json.loads(raw.decode('utf-8'))
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'manifest.json 无效：{error}'}
    if not isinstance(manifest, dict):
        return {'ok': False, 'error': 'manifest.json 必须是对象'}
    info = _manifest_info(manifest, prefix)
    if not info.get('ok'):
        return info
    files: list[tuple[str, bytes]] = []
    for zip_info, name in normalized:
        rel = name[len(prefix):] if prefix else name
        if not rel or rel == MANIFEST_NAME:
            continue
        try:
            data = zf.read(zip_info)
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': f'读取失败：{rel}：{error}'}
        files.append((rel, data))
    hashes = {rel: _sha256(data) for rel, data in files}
    file_map = {rel: data for rel, data in files}
    try:
        from . import module_sdk as _module_sdk
        ui_checked = _module_sdk.validate_ui(
            info.get('ui'), file_map,
            permissions=info.get('permissions'),
            side_effects=info.get('sideEffects'))
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'manifest.ui 无效：{error}'}
    if not ui_checked.get('ok'):
        return {'ok': False,
                'error': f'manifest.ui 无效：{ui_checked.get("error")}'}
    info['ui'] = ui_checked.get('ui') or {'panels': [], 'commands': []}
    declared = info.get('files')
    if isinstance(declared, dict):
        for rel, want in declared.items():
            clean = _normalize_zip_name(rel)
            if clean is None or clean not in hashes:
                return {'ok': False,
                        'error': f'manifest 列出的文件不存在：{rel}'}
            if str(want or '').lower() != hashes[clean]:
                return {'ok': False, 'error': f'文件校验失败：{clean}'}
    elif isinstance(declared, list):
        for item in declared:
            if not isinstance(item, dict):
                continue
            rel = _normalize_zip_name(item.get('path') or item.get('name'))
            want = str(item.get('sha256') or item.get('sha') or '').lower()
            if rel is None or rel not in hashes:
                return {'ok': False,
                        'error': f'manifest 列出的文件不存在：{item}'}
            if want and want != hashes[rel]:
                return {'ok': False, 'error': f'文件校验失败：{rel}'}
    entry = info.get('entry')
    if isinstance(entry, list):
        entry = entry[0] if entry else ''
    entry = str(entry or '')
    if entry:
        clean_entry = _normalize_zip_name(entry)
        if clean_entry is None or clean_entry not in hashes:
            return {'ok': False, 'error': f'入口文件不存在：{entry}'}
        info['entry'] = clean_entry
    else:
        if info.get('type') == 'module':
            info['entry'] = ''
        else:
            py_files = sorted(name for name in hashes if name.endswith('.py'))
            if not py_files:
                return {'ok': False, 'error': '安装包缺少 Python 入口文件'}
            info['entry'] = py_files[0]
    info['files_sha'] = hashes
    info['entries'] = files
    info['manifest_raw'] = raw
    return {'ok': True, 'package': info, 'prefix': prefix}


def install_package(zip_path: str, *, overwrite: bool = False,
                    dry_run: bool = False, root: str = '') -> dict[str, Any]:
    path = str(zip_path or '')
    if not path or not os.path.isfile(path):
        return {'ok': False, 'error': f'找不到安装包：{path}'}
    try:
        handle = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        return {'ok': False, 'error': f'不是有效的 zip：{error}'}
    base = _root(root)
    with handle as zf:
        checked = _validate_zip(zf)
        if not checked.get('ok'):
            return checked
        info = checked['package']
        name = info['name']
        # ★ A5：安装前对入口脚本做 AST + 合成数据冒烟预检（坏脚本直接拒绝）✓
        entry_name = str(info.get('entry') or '')
        entry_data = None
        for rel, data in info.get('entries') or []:
            if rel == entry_name:
                entry_data = data
                break
        if entry_data is not None and entry_name.lower().endswith('.py'):
            try:
                entry_source = entry_data.decode('utf-8')
            except UnicodeDecodeError:
                return {'ok': False,
                        'error': f'入口脚本不是 UTF-8 文本：{entry_name}'}
            try:
                from . import indicator_preflight as _pf
                pre = _pf.preflight_source_safe(
                    entry_source, entry_name, kind=info['type'], smoke=True,
                    require_entry=True, timeout=_pf.DEFAULT_TIMEOUT)
            except Exception as error:                           # noqa: BLE001
                pre = {'ok': False, 'stage': 'preflight',
                       'error': f'预检异常：{error!r}', 'line': 0}
            if not pre.get('ok'):
                where = ''
                if pre.get('line'):
                    where = f'（第 {pre.get("line")} 行）'
                return {'ok': False,
                        'error': ('安装包预检失败：'
                                  f'{pre.get("error") or "脚本无效"}'
                                  f'{where}'),
                        'stage': pre.get('stage') or 'preflight',
                        'line': int(pre.get('line') or 0),
                        'preflight': pre}
        target = os.path.join(base, name)
        if os.path.exists(target) and not overwrite:
            return {'ok': False, 'error': f'包已存在：{name}',
                    'exists': True, 'name': name}
        if dry_run:
            return {'ok': True, 'dry_run': True,
                    'package': {key: value for key, value in info.items()
                                if key not in ('entries', 'files_sha',
                                               'manifest_raw')},
                    'files': sorted(info['files_sha'])}
        os.makedirs(base, exist_ok=True)
        temp = tempfile.mkdtemp(prefix=f'.pkg-{name}-', dir=base)
        try:
            for rel, data in info['entries']:
                target_file = os.path.normpath(os.path.join(temp, rel))
                if not (target_file == temp
                        or target_file.startswith(temp + os.sep)):
                    raise ValueError(f'不安全的路径：{rel}')
                os.makedirs(os.path.dirname(target_file) or temp,
                            exist_ok=True)
                with open(target_file, 'wb') as out:
                    out.write(data)
            with open(os.path.join(temp, MANIFEST_NAME), 'wb') as out:
                out.write(info.get('manifest_raw') or b'')
            if os.path.exists(target):
                shutil.rmtree(target, ignore_errors=True)
            os.replace(temp, target)
        except Exception as error:                               # noqa: BLE001
            shutil.rmtree(temp, ignore_errors=True)
            return {'ok': False, 'error': f'解压失败：{error}'}
    normalized_ui = info.get('ui') or {'panels': [], 'commands': []}
    record = {
        'name': name,
        'type': info['type'],
        'version': info['version'],
        'entry': info['entry'],
        'description': info.get('description') or '',
        'ui': normalized_ui,
        'permissions': list(normalized_ui.get('permissions') or []),
        'sideEffects': list(normalized_ui.get('sideEffects') or []),
        'api_version': str(info.get('api_version') or '1.0'),
        'capabilities': dict(info.get('capabilities') or {}),
        'path': target,
        'enabled': True,
        'installed_at': round(time.time(), 3),
        'files': sorted(info['files_sha']),
        'sha256': info['files_sha'].get(info['entry']) or '',
    }
    registry = _load_registry(base)
    registry['packages'][name] = record
    _save_registry(registry, base)
    try:
        _personal.add_directory(target, kind=info['type'],
                                category=f'包:{name}')
    except Exception:                                            # noqa: BLE001
        ...
    return {'ok': True, 'package': record,
            'files': sorted(info['files_sha'])}


def list_packages(root: str = '') -> dict[str, Any]:
    base = _root(root)
    registry = _load_registry(base)
    items = []
    for name in sorted(registry['packages']):
        record = dict(registry['packages'][name] or {})
        record.setdefault('name', name)
        record['exists'] = os.path.isdir(str(record.get('path') or ''))
        items.append(record)
    return {'ok': True, 'items': items, 'root': base,
            'total': len(items)}


def _package_record(name: str, root: str = '') -> dict[str, Any] | None:
    base = _root(root)
    registry = _load_registry(base)
    record = registry['packages'].get(str(name or ''))
    return dict(record) if isinstance(record, dict) else None


def enable_package(name: str, root: str = '') -> dict[str, Any]:
    base = _root(root)
    registry = _load_registry(base)
    record = registry['packages'].get(str(name or ''))
    if not isinstance(record, dict):
        return {'ok': False, 'error': f'包不存在：{name}'}
    target = str(record.get('path') or '')
    if not target or not os.path.isdir(target):
        return {'ok': False, 'error': '包目录不存在，请重新安装'}
    record['enabled'] = True
    registry['packages'][record.get('name') or name] = record
    _save_registry(registry, base)
    try:
        _personal.add_directory(target,
                                kind=str(record.get('type') or 'indicator'),
                                category=f'包:{record.get("name") or name}')
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'启用失败：{error}'}
    return {'ok': True, 'package': record}


def disable_package(name: str, root: str = '') -> dict[str, Any]:
    base = _root(root)
    registry = _load_registry(base)
    record = registry['packages'].get(str(name or ''))
    if not isinstance(record, dict):
        return {'ok': False, 'error': f'包不存在：{name}'}
    record['enabled'] = False
    registry['packages'][record.get('name') or name] = record
    _save_registry(registry, base)
    try:
        _personal.remove_directory(str(record.get('path') or ''))
    except Exception:                                            # noqa: BLE001
        ...
    return {'ok': True, 'package': record}


def uninstall_package(name: str, root: str = '') -> dict[str, Any]:
    base = _root(root)
    registry = _load_registry(base)
    key = str(name or '')
    record = registry['packages'].pop(key, None)
    if not isinstance(record, dict):
        return {'ok': False, 'error': f'包不存在：{key}'}
    try:
        _personal.remove_directory(str(record.get('path') or ''))
    except Exception:                                            # noqa: BLE001
        ...
    target = os.path.abspath(str(record.get('path') or ''))
    if target and target.startswith(base + os.sep) and os.path.isdir(target):
        shutil.rmtree(target, ignore_errors=True)
    _save_registry(registry, base)
    return {'ok': True, 'name': key}


def export_package(name: str, out_path: str = '',
                   root: str = '') -> dict[str, Any]:
    base = _root(root)
    record = _package_record(name, base)
    if not record:
        return {'ok': False, 'error': f'包不存在：{name}'}
    folder = str(record.get('path') or '')
    if not os.path.isdir(folder):
        return {'ok': False, 'error': '包目录不存在'}
    target = str(out_path or '') or os.path.join(
        base, f'{record.get("name") or name}-{record.get("version") or "0.0.0"}.zip')
    try:
        os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as zf:
            manifest_path = os.path.join(folder, MANIFEST_NAME)
            if not os.path.isfile(manifest_path):
                manifest = {
                    'type': record.get('type') or 'indicator',
                    'name': record.get('name') or name,
                    'version': record.get('version') or '0.0.0',
                    'entry': record.get('entry') or '',
                    'description': record.get('description') or '',
                    'ui': record.get('ui') or {'panels': [], 'commands': []},
                    'permissions': list(record.get('permissions') or []),
                    'sideEffects': list(record.get('sideEffects') or []),
                    'api_version': str(record.get('api_version') or '1.0'),
                    'capabilities': dict(record.get('capabilities') or {}),
                    'files': {},
                }
                for current, _dirs, files in os.walk(folder):
                    for filename in files:
                        full = os.path.join(current, filename)
                        rel = os.path.relpath(full, folder).replace(
                            os.sep, '/')
                        if rel == MANIFEST_NAME:
                            continue
                        with open(full, 'rb') as handle:
                            manifest['files'][rel] = _sha256(handle.read())
                zf.writestr(MANIFEST_NAME,
                            json.dumps(manifest, ensure_ascii=False, indent=2))
            for current, _dirs, files in os.walk(folder):
                for filename in files:
                    full = os.path.join(current, filename)
                    rel = os.path.relpath(full, folder).replace(os.sep, '/')
                    if rel == MANIFEST_NAME:
                        continue
                    zf.write(full, rel)
            if os.path.isfile(manifest_path):
                zf.write(manifest_path, MANIFEST_NAME)
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导出失败：{error}'}
    return {'ok': True, 'path': target, 'name': record.get('name') or name}
