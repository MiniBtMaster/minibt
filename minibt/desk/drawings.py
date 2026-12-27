"""desk 本地画线持久化：键 = ``合约|周期`` ✓

功能：

* 多布局里所有图**共用一个画线工具**（前端 `drawings-sync.ts` 负责显隐）；
* 画线要**本地持久化**，同一个品种**不同周期各画各的**——
  不能把一个品种所有周期的画线混到同一个周期里显示（之前验证过会乱 ✗）。

所以存储键就是 :func:`drawing_key` 的 ``"<合约>|<周期秒>"``；本地图表用
"CSV 数据名"当合约，一样按 ``duration`` 分开 ✓。

落盘：``~/.minibt/desk/drawings.json``

```json
{
  "SHFE.ag2612|60": [ {"type": "TrendLine", "points": [...], "options": {...}} ],
  "l2609_60|60":    [ ... ]
}
```
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from typing import Any

_LOCK = threading.RLock()
#: 内存缓存（避免每次读盘；写盘后同步 ✓）
_CACHE: dict[str, list[Any]] = {}
_LOADED = False
_STAMP: tuple[int, int] | None = None
#: 文档版本（内存；每次修改递增，跨窗口以服务端为准）✓
_VERSIONS: dict[str, int] = {}
_UPDATED: dict[str, float] = {}
_PATCH_LOCK = threading.RLock()
#: 文档操作日志 / 版本快照（内存；每版本保留最近 50 个）✓
_HISTORY: dict[str, list[dict[str, Any]]] = {}
_HISTORY_LIMIT = 50
#: 第 6 轮 Item 12：命名快照（跨版本恢复 / 版本树）✓
_SNAPSHOTS: dict[str, list[dict[str, Any]]] = {}
_SNAPSHOT_LIMIT = 60
_RECOVERED_FROM_BACKUP = False


def drawings_file() -> str:
    return os.path.join(os.path.expanduser('~'), '.minibt', 'desk',
                        'drawings.json')


def _history_file() -> str:
    return drawings_file() + '.history.json'


def _snapshots_file() -> str:
    return drawings_file() + '.snapshots.json'


def consume_recovery_notice() -> bool:
    """主文件损坏并从备份恢复后，取一次提示标记 ✓"""
    global _RECOVERED_FROM_BACKUP
    value = bool(_RECOVERED_FROM_BACKUP)
    _RECOVERED_FROM_BACKUP = False
    return value


def _backup_file(path: str) -> str:
    return str(path) + '.bak'


def _backup_existing(path: str) -> None:
    """Item 10：覆盖前留最近一份备份（.bak）；损坏时自动回滚 ✓"""
    try:
        if not os.path.isfile(path):
            return
        try:
            with open(path, encoding='utf-8') as probe:
                json.load(probe)
        except (OSError, ValueError):
            return
        backup = _backup_file(path)
        # 最后一轮 Item 4：保留 3 份轮转备份（.bak / .bak.1 / .bak.2）✓
        for index in (2, 1):
            older = backup if index == 1 else f'{backup}.{index - 1}'
            newer = f'{backup}.{index}'
            if os.path.isfile(older):
                try:
                    os.replace(older, newer)
                except OSError:
                    ...
        tmp = backup + '.tmp'
        with open(path, 'rb') as src, open(tmp, 'wb') as dst:
            dst.write(src.read())
        os.replace(tmp, backup)
    except OSError:
        ...


def _read_json_with_backup(path: str, default: Any) -> Any:
    backup = _backup_file(path)
    for candidate in (path, backup, backup + '.1', backup + '.2'):
        try:
            with open(candidate, encoding='utf-8') as handle:
                value = json.load(handle)
            if candidate != path:
                global _RECOVERED_FROM_BACKUP
                _RECOVERED_FROM_BACKUP = True
            return value if value is not None else default
        except (OSError, ValueError):
            continue
    return default


def drawing_key(symbol: str, cycle: Any = None) -> str:
    """存储键：``合约|周期``（周期缺失时只用合约 ✓）"""
    text = str(symbol or '')
    if cycle is None or str(cycle) == '':
        return text
    try:
        value = int(cycle)
    except (TypeError, ValueError):
        value = 0
    return f'{text}|{value}'


def _file_stamp(path: str) -> tuple[int, int] | None:
    try:
        info = os.stat(path)
        return (int(info.st_mtime_ns), int(info.st_size))
    except OSError:
        return None


def _load() -> dict[str, list[Any]]:
    global _LOADED, _STAMP
    path = drawings_file()
    stamp = _file_stamp(path)
    if _LOADED and stamp == _STAMP:
        return _CACHE
    _LOADED = True
    _STAMP = stamp
    _CACHE.clear()
    _VERSIONS.clear()
    _UPDATED.clear()
    _HISTORY.clear()
    _SNAPSHOTS.clear()
    raw_history = _read_json_with_backup(_history_file(), {})
    if isinstance(raw_history, dict):
        for key, rows in raw_history.items():
            if isinstance(rows, list):
                _HISTORY[str(key)] = rows[-_HISTORY_LIMIT:]
                versions = [int(row.get('version') or 0)
                            for row in rows if isinstance(row, dict)]
                if versions:
                    _VERSIONS[str(key)] = max(versions)
    raw_snapshots = _read_json_with_backup(_snapshots_file(), {})
    if isinstance(raw_snapshots, dict):
        for key, rows in raw_snapshots.items():
            if isinstance(rows, list):
                _SNAPSHOTS[str(key)] = rows[-_SNAPSHOT_LIMIT:]
    raw = _read_json_with_backup(path, {})
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, list) and value:
                _CACHE[str(key)] = value
    return _CACHE


def _write() -> None:
    global _STAMP
    target = drawings_file()
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = f'{target}.tmp'
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump(_CACHE, handle, ensure_ascii=False, indent=2)
        _backup_existing(target)
        os.replace(tmp, target)
        _STAMP = _file_stamp(target)
        for extra_target, extra_data in (
                (_history_file(), _HISTORY),
                (_snapshots_file(), _SNAPSHOTS)):
            try:
                extra_tmp = extra_target + '.tmp'
                with open(extra_tmp, 'w', encoding='utf-8') as handle:
                    json.dump(extra_data, handle, ensure_ascii=False)
                _backup_existing(extra_target)
                os.replace(extra_tmp, extra_target)
            except OSError:
                ...
    except OSError:
        pass


def _new_id() -> str:
    return 'dw' + uuid.uuid4().hex[:10]


def _normalize_items(items: list[Any] | None) -> list[dict[str, Any]]:
    """文档对象模型：每条画线必须有稳定 id（缺失时补上）✓"""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        did = str(item.get('id') or '').strip()
        if not did or did in seen:
            did = _new_id()
            while did in seen:
                did = _new_id()
        item['id'] = did
        seen.add(did)
        out.append(item)
    return out


def _bump(key: str) -> int:
    version = int(_VERSIONS.get(key, 0) or 0) + 1
    _VERSIONS[key] = version
    _UPDATED[key] = time.time()
    return version


def _clone(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False))
    except (TypeError, ValueError):
        return value


def _log_history(key: str, version: int, ops: list[Any],
                 items: list[dict[str, Any]]) -> None:
    entries = _HISTORY.setdefault(str(key), [])
    entries.append({
        'version': int(version),
        'at': time.time(),
        'ops': _clone(ops or []),
        'count': len(items),
        'snapshot': _clone(items),
    })
    if len(entries) > _HISTORY_LIMIT:
        del entries[:len(entries) - _HISTORY_LIMIT]
    # 最后一轮 Item 4：历史超过 40 条自动只保留最近 20 个完整快照 ✓
    if len(entries) >= 40:
        cutoff = max(0, len(entries) - 20)
        for row in entries[:cutoff]:
            if isinstance(row, dict):
                row.pop('snapshot', None)


def history_of(key: str, limit: int = 50,
               include_snapshot: bool = False) -> list[dict[str, Any]]:
    """Item 12：文档操作日志（版本递增 + ops；可选快照）✓"""
    key = str(key or '')
    with _LOCK:
        _load()
        rows = list(_HISTORY.get(key, []))
    if limit and limit > 0:
        rows = rows[-int(limit):]
    out = []
    for row in rows:
        entry = {
            'version': int(row.get('version') or 0),
            'at': float(row.get('at') or 0),
            'ops': _clone(row.get('ops') or []),
            'count': int(row.get('count') or 0),
        }
        if include_snapshot:
            entry['snapshot'] = _clone(row.get('snapshot') or [])
        out.append(entry)
    return out


def snapshot(key: str) -> dict[str, Any]:
    """Item 12：文档快照（深拷贝）✓"""
    key = str(key or '')
    with _LOCK:
        doc = document(key)
    return _clone({**doc, 'historyCount': len(_HISTORY.get(key, []))})


def snapshot_all() -> dict[str, dict[str, Any]]:
    with _LOCK:
        keys = list(_load().keys())
    return {key: snapshot(key) for key in keys}


def restore_version(key: str, version: int) -> dict[str, Any]:
    """Item 12：回放/恢复到历史版本（用该版本快照另存为新版本）✓"""
    key = str(key or '')
    with _LOCK:
        entries = _HISTORY.get(key, [])
        target = None
        for row in entries:
            if int(row.get('version') or 0) == int(version):
                target = row
                break
        if target is None:
            return {'ok': False, 'key': key, 'version': version_of(key),
                    'items': get(key), 'reason': '找不到该历史版本'}
        items = _clone(target.get('snapshot') or [])
    saved = save(key, items)
    return {'ok': True, 'key': key, 'version': version_of(key),
            'items': saved, 'restoredFrom': int(version)}


def replay_patch(items: list[Any] | None,
                 ops: list[Any] | None) -> list[dict[str, Any]]:
    """Item 12：纯函数回放 ops（用于前端/测试校验补丁日志）✓"""
    data = [dict(item) for item in _normalize_items(items)]
    for raw in ops or []:
        if not isinstance(raw, dict):
            continue
        op = str(raw.get('op') or raw.get('action') or '').lower()
        did = str(raw.get('id') or '')
        if op in ('add', 'insert', 'create'):
            item = raw.get('item') if isinstance(raw.get('item'), dict) else dict(raw)
            item.pop('op', None)
            item.pop('action', None)
            if not item.get('id'):
                item['id'] = did or _new_id()
            item = _normalize_items([item])[0]
            at = _find_item(data, str(item['id']))
            if at >= 0:
                data[at] = item
            else:
                data.append(item)
        elif op in ('update', 'patch', 'set'):
            at = _find_item(data, did)
            if at < 0:
                continue
            patch = raw.get('patch') if isinstance(raw.get('patch'), dict) else raw
            item = data[at]
            for field in ('type', 'points', 'pane', 'sync', 'hidden',
                          'name', 'locked'):
                if field in patch:
                    item[field] = _clone(patch[field])
            if isinstance(patch.get('options'), dict):
                opts = dict(item.get('options') or {})
                opts.update(_clone(patch['options']))
                item['options'] = opts
        elif op in ('replace', 'put'):
            item = raw.get('item') if isinstance(raw.get('item'), dict) else raw
            item = _normalize_items([dict(item)])[0]
            at = _find_item(data, str(item['id']))
            if at >= 0:
                data[at] = item
            else:
                data.append(item)
        elif op in ('delete', 'remove'):
            at = _find_item(data, did)
            if at >= 0:
                data.pop(at)
        elif op in ('reorder', 'move'):
            ids = raw.get('ids')
            if isinstance(ids, list):
                order = {str(value): pos for pos, value in enumerate(ids)}
                data.sort(key=lambda item: order.get(
                    str(item.get('id') or ''), 10 ** 9))
        elif op == 'clear':
            data = []
    return data


def rebase_patch(key: str, ops: list[Any] | None,
                 base_version: int | None = None) -> dict[str, Any]:
    """Item 12：旧版本补丁按对象 revision 做 LWW 合并（冲突 op 跳过并报告）✓"""
    key = str(key or '')
    if not key:
        return {'ok': False, 'key': '', 'version': 0, 'items': [],
                'applied': 0, 'conflict': False, 'skipped': []}
    with _LOCK:
        _load()
        current_version = version_of(key)
        if base_version is None or str(base_version) == '' \
                or int(base_version) == current_version:
            result = apply_patch(key, ops, None)
            result['merged'] = False
            result['skipped'] = []
            return result
        items = [dict(item) for item in _normalize_items(get(key))]
        by_id = {str(item.get('id') or ''): item for item in items}
        kept: list[Any] = []
        skipped: list[dict[str, Any]] = []
        for raw in ops or []:
            if not isinstance(raw, dict):
                continue
            op = str(raw.get('op') or raw.get('action') or '').lower()
            did = str(raw.get('id') or '')
            if op in ('update', 'patch', 'set', 'delete', 'remove') and did:
                target = by_id.get(did)
                base_rev = raw.get('base_revision')
                if target is not None and base_rev is not None:
                    try:
                        if int(target.get('revision') or 0) > int(base_rev):
                            skipped.append(raw)
                            continue
                    except (TypeError, ValueError):
                        ...
            kept.append(raw)
        result = apply_patch(key, kept, None)
        entry = {
            'version': int(result.get('version') or current_version),
            'at': time.time(),
            'ops': _clone({'merged': True, 'baseVersion': base_version,
                           'kept': kept, 'skipped': skipped}),
            'count': len(result.get('items') or []),
            'snapshot': _clone(result.get('items') or []),
        }
        _HISTORY.setdefault(key, []).append(entry)
        if len(_HISTORY[key]) > _HISTORY_LIMIT:
            del _HISTORY[key][:-_HISTORY_LIMIT]
        result['merged'] = True
        result['skipped'] = skipped
        return result


def version_of(key: str) -> int:
    key = str(key or '')
    with _LOCK:
        _load()
        return int(_VERSIONS.get(key, 0) or 0)


def document(key: str) -> dict[str, Any]:
    """Talyx 风格 draw document：id / version / updatedAt / items ✓"""
    key = str(key or '')
    with _LOCK:
        data = _load()
        items = _normalize_items(data.get(key, []))
        if items != data.get(key, []):
            if items:
                data[key] = items
            else:
                data.pop(key, None)
        return {
            'id': key, 'key': key,
            'version': int(_VERSIONS.get(key, 0) or 0),
            'updatedAt': float(_UPDATED.get(key, 0) or 0),
            'historyCount': len(_HISTORY.get(key, [])),
            'items': [dict(item) for item in items],
        }


def all_documents() -> dict[str, dict[str, Any]]:
    with _LOCK:
        return {key: document(key) for key in list(_load().keys())}


def get(key: str) -> list[Any]:
    """某个键的画线（没有 → 空列表 ✓）"""
    with _LOCK:
        data = _load()
        items = _normalize_items(data.get(str(key or ''), []))
        if items != data.get(str(key or ''), []):
            data[str(key or '')] = items
        return list(items)


def save(key: str, items: list[Any] | None) -> list[Any]:
    """整份覆盖某个键（空列表 = 删除该键 ✓；自动补 id 并递增版本）✓"""
    key = str(key or '')
    if not key:
        return []
    with _LOCK:
        data = _load()
        values = _normalize_items(items)
        if values:
            data[key] = values
        else:
            data.pop(key, None)
        version = _bump(key)
        _log_history(key, version,
                     [{'op': 'replace_all', 'count': len(values)}], values)
        _write()
        return list(values)


def _find_item(items: list[dict[str, Any]], did: str) -> int:
    for index, item in enumerate(items):
        if str(item.get('id') or '') == did:
            return index
    return -1


def apply_patch(key: str, ops: list[Any] | None,
                base_version: int | None = None) -> dict[str, Any]:
    """Talyx 风格 patch 协议：add / update / replace / delete / reorder / clear ✓

    - base_version 提供且与服务端不一致 → 返回 conflict=True（不修改，客户端重载）
    - 返回 {ok, key, version, items, applied, conflict}
    """
    key = str(key or '')
    with _PATCH_LOCK:
        if not key:
            return {'ok': False, 'key': '', 'version': 0, 'items': [],
                    'applied': 0, 'conflict': False,
                    'reason': '缺少画线键'}
        with _LOCK:
            data = _load()
            base = data.get(key, [])
            current_version = int(_VERSIONS.get(key, 0) or 0)
            if base_version is not None and str(base_version) != '':
                try:
                    wanted = int(base_version)
                except (TypeError, ValueError):
                    wanted = current_version
                if wanted != current_version:
                    return {'ok': False, 'key': key,
                            'version': current_version,
                            'items': [dict(item) for item in base],
                            'applied': 0, 'conflict': True,
                            'reason': '版本冲突，请重新加载'}
            items = [dict(item) for item in _normalize_items(base)]
            applied = 0
            for raw in ops or []:
                if not isinstance(raw, dict):
                    continue
                op = str(raw.get('op') or raw.get('action') or '').lower()
                did = str(raw.get('id') or '')
                if op in ('add', 'insert', 'create'):
                    item = raw.get('item') if isinstance(raw.get('item'), dict) else dict(raw)
                    item.pop('op', None)
                    item.pop('action', None)
                    if not item.get('id'):
                        item['id'] = did or _new_id()
                    item = _normalize_items([item])[0]
                    existing = _find_item(items, str(item['id']))
                    if existing >= 0:
                        items[existing] = item
                    else:
                        index = raw.get('index')
                        if isinstance(index, int) and 0 <= index <= len(items):
                            items.insert(index, item)
                        else:
                            items.append(item)
                    applied += 1
                elif op in ('update', 'patch', 'set'):
                    index = _find_item(items, did)
                    if index < 0:
                        continue
                    item = items[index]
                    patch = raw.get('patch') if isinstance(raw.get('patch'), dict) else raw
                    for field in ('type', 'points', 'pane', 'sync', 'hidden',
                                  'name', 'locked', 'revision'):
                        if field in patch:
                            if field == 'name' and field not in (
                                    patch.get('options') or {}):
                                opts = dict(item.get('options') or {})
                                opts['name'] = patch.get('name')
                                item['options'] = opts
                            else:
                                item[field] = patch.get(field)
                    if isinstance(patch.get('options'), dict):
                        opts = dict(item.get('options') or {})
                        opts.update(patch['options'])
                        item['options'] = opts
                    item['revision'] = int(item.get('revision') or 0) + 1
                    applied += 1
                elif op in ('replace', 'put'):
                    index = _find_item(items, did)
                    item = raw.get('item') if isinstance(raw.get('item'), dict) else raw
                    item = dict(item)
                    item.pop('op', None)
                    if not item.get('id'):
                        item['id'] = did or _new_id()
                    item = _normalize_items([item])[0]
                    if index >= 0:
                        items[index] = item
                    else:
                        items.append(item)
                    applied += 1
                elif op in ('delete', 'remove'):
                    index = _find_item(items, did)
                    if index >= 0:
                        items.pop(index)
                        applied += 1
                elif op in ('reorder', 'move'):
                    ids = raw.get('ids')
                    if isinstance(ids, list):
                        order = {str(value): pos for pos, value in enumerate(ids)}
                        indexed = list(enumerate(items))
                        indexed.sort(key=lambda pair:
                            (order.get(str(pair[1].get('id') or ''), 10 ** 9),
                             pair[0]))
                        items = [pair[1] for pair in indexed]
                        applied += 1
                    elif did and isinstance(raw.get('to'), int):
                        index = _find_item(items, did)
                        if index >= 0:
                            target = max(0, min(len(items) - 1,
                                                int(raw.get('to'))))
                            item = items.pop(index)
                            items.insert(target, item)
                            applied += 1
                elif op == 'clear':
                    items = []
                    applied += 1
            if items:
                data[key] = items
            else:
                data.pop(key, None)
            version = _bump(key)
            _log_history(key, version, ops or [], items)
            _write()
            return {'ok': True, 'key': key, 'version': version,
                    'items': [dict(item) for item in items],
                    'applied': applied, 'conflict': False}


def clear(key: str = '') -> None:
    """删一个键；``key=''`` 清空全部 ✓"""
    with _LOCK:
        data = _load()
        if key:
            data.pop(str(key), None)
            version = _bump(str(key))
            _log_history(str(key), version, [{'op': 'clear'}], [])
        else:
            keys = list(data.keys())
            data.clear()
            for name in keys:
                version = _bump(name)
                _log_history(name, version, [{'op': 'clear'}], [])
        _write()


def all_drawings() -> dict[str, list[Any]]:
    with _LOCK:
        return {key: list(value) for key, value in _load().items()}


def _version_items(key: str, version: int) -> list[dict[str, Any]] | None:
    key = str(key or '')
    with _LOCK:
        _load()
        current = get(key)
        if int(version) == version_of(key):
            return [dict(item) for item in current]
        for row in _HISTORY.get(key, []):
            if int(row.get('version') or 0) == int(version):
                return _clone(row.get('snapshot') or [])
    return None


def diff_versions(key: str, from_version: int,
                  to_version: int) -> dict[str, Any]:
    """Item 6：比较两个历史版本（新增 / 删除 / 字段变化）✓"""
    old_items = _version_items(key, from_version) or []
    new_items = _version_items(key, to_version)
    if new_items is None:
        new_items = get(key)
    old_map = {str(item.get('id') or ''): item for item in old_items
               if isinstance(item, dict)}
    new_map = {str(item.get('id') or ''): item for item in new_items
               if isinstance(item, dict)}
    added = [new_map[i] for i in new_map if i not in old_map]
    removed = [old_map[i] for i in old_map if i not in new_map]
    changed = []
    for did, item in new_map.items():
        if did not in old_map:
            continue
        old = old_map[did]
        fields = {}
        for field in ('type', 'points', 'options', 'pane', 'sync',
                      'hidden', 'name'):
            if old.get(field) != item.get(field):
                fields[field] = {'from': _clone(old.get(field)),
                                 'to': _clone(item.get(field))}
        if fields:
            changed.append({'id': did, 'type': item.get('type') or '',
                            'fields': fields})
    return {'key': str(key or ''), 'from': int(from_version),
            'to': int(to_version), 'added': _clone(added),
            'removed': _clone(removed), 'changed': _clone(changed)}


def restore_drawing(key: str, drawing_id: str,
                    version: int) -> dict[str, Any] | None:
    """Item 6：只恢复历史版本中的某一条画线 ✓"""
    did = str(drawing_id or '')
    source = _version_items(key, version) or []
    row = next((item for item in source
                if str(item.get('id') or '') == did), None)
    if row is None:
        return None
    with _LOCK:
        current = [dict(item) for item in get(key)]
        index = next((i for i, item in enumerate(current)
                      if str(item.get('id') or '') == did), -1)
        if index >= 0:
            current[index] = dict(row)
        else:
            current.append(dict(row))
        save(key, current)
        doc = document(key)
        return {'ok': True, 'item': dict(row), 'items': doc['items'],
                'version': doc['version']}


def prune_history(key: str, keep: int = 10) -> int:
    """Item 6：压缩历史（最新 N 个保留快照，更早只保留 ops）✓"""
    key = str(key or '')
    limit = max(1, int(keep or 10))
    with _LOCK:
        _load()
        rows = _HISTORY.get(key, [])
        removed = 0
        cutoff = max(0, len(rows) - limit)
        for index, row in enumerate(rows):
            if index < cutoff and 'snapshot' in row:
                row.pop('snapshot', None)
                removed += 1
        if removed:
            _write()
        return removed


# ---------------------------------------------------------------------------
# 第 6 轮 Item 12：命名快照 / 版本树 / 跨设备同步
# ---------------------------------------------------------------------------
def _snapshot_view(row: dict[str, Any], include_items: bool = False
                   ) -> dict[str, Any]:
    out = {
        'id': str(row.get('id') or ''),
        'name': str(row.get('name') or ''),
        'version': int(row.get('version') or 0),
        'at': float(row.get('at') or 0),
        'count': int(row.get('count') or 0),
    }
    if include_items:
        out['items'] = _clone(row.get('items') or [])
    return out


def create_snapshot(key: str, name: str = '') -> dict[str, Any] | None:
    """保存命名快照（不影响当前文档版本）✓"""
    key = str(key or '')
    if not key:
        return None
    with _LOCK:
        _load()
        doc = document(key)
        label = str(name or '').strip() or f"v{doc['version']} 快照"
        row = {
            'id': 'snap' + uuid.uuid4().hex[:10],
            'name': label,
            'version': int(doc['version']),
            'at': time.time(),
            'count': len(doc['items']),
            'items': _clone(doc['items']),
        }
        rows = _SNAPSHOTS.setdefault(key, [])
        rows.append(row)
        if len(rows) > _SNAPSHOT_LIMIT:
            del rows[:len(rows) - _SNAPSHOT_LIMIT]
        _write()
        return _snapshot_view(row)


def list_snapshots(key: str) -> list[dict[str, Any]]:
    key = str(key or '')
    with _LOCK:
        _load()
        return [_snapshot_view(row)
                for row in _SNAPSHOTS.get(key, [])]


def delete_snapshot(key: str, snapshot_id: str) -> bool:
    key = str(key or '')
    sid = str(snapshot_id or '')
    with _LOCK:
        _load()
        rows = _SNAPSHOTS.get(key, [])
        before = len(rows)
        _SNAPSHOTS[key] = [row for row in rows
                           if str(row.get('id') or '') != sid]
        if len(_SNAPSHOTS[key]) == before:
            return False
        _write()
        return True


def restore_snapshot(key: str, snapshot_id: str) -> dict[str, Any]:
    key = str(key or '')
    sid = str(snapshot_id or '')
    with _LOCK:
        _load()
        row = next((item for item in _SNAPSHOTS.get(key, [])
                    if str(item.get('id') or '') == sid), None)
        if row is None:
            return {'ok': False, 'reason': '找不到命名快照',
                    'key': key, 'version': version_of(key),
                    'items': get(key)}
        items = _clone(row.get('items') or [])
        saved = save(key, items)
        return {'ok': True, 'key': key, 'version': version_of(key),
                'items': saved, 'snapshot': _snapshot_view(row),
                'restoredFrom': int(row.get('version') or 0)}


def version_tree(key: str) -> dict[str, Any]:
    """版本树：每个历史版本带 parent / 快照标签 / 当前标记 ✓"""
    key = str(key or '')
    with _LOCK:
        _load()
        rows = list(_HISTORY.get(key, []))
        current = version_of(key)
        snaps = _SNAPSHOTS.get(key, [])
        labels_by_version: dict[int, list[str]] = {}
        for snap in snaps:
            version = int(snap.get('version') or 0)
            labels_by_version.setdefault(version, []).append(
                str(snap.get('name') or ''))
        nodes = []
        previous = None
        for row in rows:
            version = int(row.get('version') or 0)
            nodes.append({
                'version': version,
                'parent': previous,
                'at': float(row.get('at') or 0),
                'count': int(row.get('count') or 0),
                'ops': _clone(row.get('ops') or []),
                'labels': labels_by_version.get(version, []),
                'branch': str(row.get('branch') or 'main'),
                'current': version == current,
            })
            previous = version
        if current > 0 and not any(node['version'] == current
                                   for node in nodes):
            nodes.append({
                'version': current,
                'parent': previous,
                'at': _UPDATED.get(key) or time.time(),
                'count': len(get(key)),
                'ops': [],
                'labels': labels_by_version.get(current, []),
                'branch': 'main',
                'current': True,
            })
        return {'key': key, 'currentVersion': current, 'nodes': nodes,
                'snapshots': [_snapshot_view(row) for row in snaps]}


def browser_rows() -> list[dict[str, Any]]:
    """Item 6：全局画线浏览器数据（所有键展开为行）✓"""
    with _LOCK:
        _load()
        out: list[dict[str, Any]] = []
        for key, items in _CACHE.items():
            updated = _UPDATED.get(key) or 0
            version = _VERSIONS.get(key) or 0
            for item in items or []:
                if not isinstance(item, dict):
                    continue
                options = item.get('options') or {}
                tags = options.get('tags')
                out.append({
                    'key': str(key),
                    'id': str(item.get('id') or ''),
                    'type': str(item.get('type') or ''),
                    'name': str(item.get('name') or options.get('name') or ''),
                    'label': str(options.get('name') or item.get('name')
                                 or options.get('text') or item.get('type')
                                 or '画线'),
                    'tags': tags if isinstance(tags, list) else [],
                    'color': str(options.get('lineColor')
                                 or options.get('color') or ''),
                    'group': str(options.get('group') or ''),
                    'hidden': bool(item.get('hidden')
                                   or options.get('hidden') or False),
                    'locked': bool(options.get('locked') or False),
                    'sync': str(item.get('sync') or ''),
                    'pane': str(item.get('pane') or ''),
                    'updatedAt': float(updated),
                    'version': int(version),
                    'item': _clone(item),
                })
        return out


def sync_export(keys: list[str] | None = None) -> dict[str, Any]:
    """导出跨设备同步包（每个键含版本 / 文档 / 快照）✓"""
    with _LOCK:
        _load()
        names = [str(key) for key in (keys or _CACHE.keys())]
        documents: dict[str, Any] = {}
        snapshots: dict[str, Any] = {}
        for key in names:
            doc = document(key)
            documents[key] = {
                'version': int(doc['version']),
                'updatedAt': float(doc.get('updatedAt') or 0),
                'items': _clone(doc['items']),
            }
            if _SNAPSHOTS.get(key):
                snapshots[key] = [_snapshot_view(row, include_items=True)
                                  for row in _SNAPSHOTS.get(key, [])]
        return {
            'format': 'minibt-drawings-sync',
            'version': 1,
            'exportedAt': time.time(),
            'documents': documents,
            'snapshots': snapshots,
        }


def sync_import(payload: dict[str, Any],
                mode: str = 'merge', keys: list[str] | None = None,
                conflict_mode: str = 'merge') -> dict[str, Any]:
    """合并跨设备同步包：版本较新覆盖；同版本按对象 revision LWW ✓"""
    payload = payload or {}
    remote_docs = payload.get('documents')
    if not isinstance(remote_docs, dict):
        return {'ok': False, 'error': '同步包格式不正确', 'summary': [],
                'changed': {}, 'conflicts': []}
    mode = 'replace' if str(mode or '').lower() == 'replace' else 'merge'
    conflict_mode = str(conflict_mode or 'merge').lower()
    if conflict_mode not in ('merge', 'local', 'remote'):
        conflict_mode = 'merge'
    only_keys = {str(item) for item in (keys or []) if str(item)} or None
    summary: list[dict[str, Any]] = []
    changed: dict[str, bool] = {}
    conflicts: list[str] = []
    with _LOCK:
        _load()
        for key_raw, raw_doc in remote_docs.items():
            key = str(key_raw or '')
            if not key or not isinstance(raw_doc, dict):
                continue
            if only_keys is not None and key not in only_keys:
                continue
            remote_items = _clone(raw_doc.get('items') or [])
            remote_version = int(raw_doc.get('version') or 0)
            local_doc = document(key)
            local_version = int(local_doc.get('version') or 0)
            local_items = list(local_doc.get('items') or [])
            action = 'unchanged'
            added = updated = removed = 0
            next_items = local_items
            same_version_diff = (
                remote_version == local_version
                and _clone(local_items) != remote_items)
            if same_version_diff:
                conflicts.append(key)
                if conflict_mode == 'local':
                    summary.append({
                        'key': key, 'localVersion': local_version,
                        'remoteVersion': remote_version,
                        'action': 'kept-local', 'conflict': True,
                        'added': 0, 'updated': 0, 'removed': 0,
                        'version': local_version,
                    })
                    continue
            if mode == 'replace' or remote_version > local_version \
                    or (conflict_mode == 'remote' and same_version_diff):
                if _clone(local_items) != remote_items or not local_items:
                    next_items = remote_items
                    action = 'replaced' if local_items else 'added'
                    added = len(remote_items)
                    removed = len(local_items) if local_items else 0
            else:
                by_id = {str(item.get('id') or ''): dict(item)
                         for item in local_items if isinstance(item, dict)}
                next_items = [dict(item) for item in local_items
                              if isinstance(item, dict)]
                for item in remote_items:
                    if not isinstance(item, dict):
                        continue
                    did = str(item.get('id') or '')
                    if not did:
                        continue
                    current = by_id.get(did)
                    if current is None:
                        next_items.append(dict(item))
                        by_id[did] = dict(item)
                        added += 1
                    elif int(item.get('revision') or 0) > int(
                            current.get('revision') or 0):
                        index = next((idx for idx, row in enumerate(next_items)
                                      if str(row.get('id') or '') == did), -1)
                        if index >= 0:
                            next_items[index] = dict(item)
                            by_id[did] = dict(item)
                            updated += 1
                if added or updated:
                    action = 'merged'
            if action != 'unchanged':
                saved = save(key, next_items)
                if remote_version > int(_VERSIONS.get(key) or 0):
                    _VERSIONS[key] = remote_version
                _UPDATED[key] = time.time()
                _write()
                changed[key] = True
                summary.append({
                    'key': key, 'localVersion': local_version,
                    'remoteVersion': remote_version, 'action': action,
                    'conflict': same_version_diff,
                    'added': added, 'updated': updated, 'removed': removed,
                    'version': int(_VERSIONS.get(key) or version_of(key)),
                    'items': saved,
                })
            else:
                summary.append({
                    'key': key, 'localVersion': local_version,
                    'remoteVersion': remote_version, 'action': action,
                    'conflict': same_version_diff,
                    'added': 0, 'updated': 0, 'removed': 0,
                    'version': local_version,
                })
        # 合并命名快照（按 id 去重）
        remote_snaps = payload.get('snapshots')
        if isinstance(remote_snaps, dict):
            for key_raw, rows in remote_snaps.items():
                if not isinstance(rows, list):
                    continue
                key = str(key_raw or '')
                existing = _SNAPSHOTS.setdefault(key, [])
                ids = {str(row.get('id') or '') for row in existing}
                added_snaps = 0
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    sid = str(row.get('id') or '')
                    if not sid or sid in ids:
                        continue
                    existing.append(_clone(row))
                    ids.add(sid)
                    added_snaps += 1
                if added_snaps:
                    if len(existing) > _SNAPSHOT_LIMIT:
                        del existing[:len(existing) - _SNAPSHOT_LIMIT]
                    changed[key] = True
                    _write()
            try:
                _write()
            except Exception:                                    # noqa: BLE001
                ...
    return {'ok': True, 'summary': summary, 'changed': changed,
            'mode': mode, 'conflicts': conflicts}
