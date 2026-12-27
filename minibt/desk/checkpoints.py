"""编辑器文件检查点（修改前 / 后快照 + 差异 + 回退）✓

存到 ``~/.minibt/checkpoints/``（可用 ``MINIBT_DESK_CHECKPOINTS`` 覆盖）：

* 每次「用户保存 / 格式化 / PI write_file / 回退」写盘前记录 before / after；
* 列表只返回元数据（不含全文）；看差异时再取 ``checkpoint_diff``；
* 单文件上限 2MB、每文件保留 40 条、全局最多 500 条；
* 回退（恢复 before）本身也会记一条新的检查点，保证可再次撤销 ✓。
"""
from __future__ import annotations

import difflib
import json
import os
import re
import secrets
import threading
import time
from typing import Any

_LOCK = threading.RLock()
MAX_BYTES = 2_000_000
KEEP_PER_PATH = 40
MAX_TOTAL = 500
_ID_RE = re.compile(r'^cp_[A-Za-z0-9_]+$')


def checkpoint_dir() -> str:
    env = str(os.environ.get('MINIBT_DESK_CHECKPOINTS') or '').strip()
    if env:
        return os.path.abspath(env)
    prefs = str(os.environ.get('MINIBT_DESK_PREFS') or '').strip()
    if prefs:
        # 测试 / 多实例隔离：偏好文件同目录下存 checkpoints ✓
        return os.path.join(os.path.dirname(os.path.abspath(prefs)),
                            'checkpoints')
    return os.path.join(os.path.expanduser('~'), '.minibt', 'checkpoints')


def _records_dir() -> str:
    return os.path.join(checkpoint_dir(), 'records')


def _norm_path(path: Any) -> str:
    return os.path.abspath(str(path or '').strip())


def read_exact(path: Any) -> str | None:
    """读磁盘原文（保留 CRLF；文件不存在返回 None）✓"""
    target = _norm_path(path)
    if not target or not os.path.isfile(target):
        return None
    try:
        with open(target, 'rb') as handle:
            raw = handle.read(MAX_BYTES * 2)
        if len(raw) > MAX_BYTES:
            return None
        return raw.decode('utf-8-sig', errors='replace')
    except OSError:
        return None


def _write_exact(path: str, text: str) -> None:
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = f'{path}.cp_{os.getpid()}_{secrets.token_hex(3)}.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8', newline='') as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            ...


def _new_id() -> str:
    return f'cp_{time.time_ns()}_{secrets.token_hex(3)}'


def _diff_stats(before: str | None, after: str | None) -> tuple[int, int]:
    old_lines = (before or '').splitlines()
    new_lines = (after or '').splitlines()
    if len(old_lines) + len(new_lines) > 12000:
        return (len(new_lines) if before is None else 0,
                len(old_lines) if after is None else 0)
    added = 0
    removed = 0
    try:
        matcher = difflib.SequenceMatcher(
            None, old_lines, new_lines, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag in ('replace', 'delete'):
                removed += i2 - i1
            if tag in ('replace', 'insert'):
                added += j2 - j1
    except Exception:                                        # noqa: BLE001
        removed = max(0, len(old_lines) - len(new_lines))
        added = max(0, len(new_lines) - len(old_lines))
    return added, removed


def _meta(record: dict[str, Any]) -> dict[str, Any]:
    return {
        'id': str(record.get('id') or ''),
        'path': str(record.get('path') or ''),
        'root': str(record.get('root') or ''),
        'ts': float(record.get('ts') or 0),
        'action': str(record.get('action') or 'edit'),
        'source': str(record.get('source') or ''),
        'tool': str(record.get('tool') or ''),
        'session': str(record.get('session') or ''),
        'summary': str(record.get('summary') or ''),
        'added': int(record.get('added') or 0),
        'removed': int(record.get('removed') or 0),
        'before_lines': int(record.get('before_lines') or 0),
        'after_lines': int(record.get('after_lines') or 0),
    }


def _summary(action: str, added: int, removed: int) -> str:
    if action == 'create':
        return f'新建文件（{added} 行）'
    if action == 'delete':
        return f'删除文件（{removed} 行）'
    if action == 'restore':
        return f'回退到检查点（+{added} -{removed}）'
    if not added and not removed:
        return '修改文件'
    return f'修改 {added + removed} 行（+{added} -{removed}）'


def preview_stats(before: str | None, after: str | None,
                  action: str = 'edit') -> dict[str, Any]:
    """写盘前预览用的行数统计 / 摘要（不落盘）✓"""
    added, removed = _diff_stats(before, after)
    return {'added': added, 'removed': removed,
            'summary': _summary(action, added, removed)}


def _prune() -> None:
    folder = _records_dir()
    try:
        rows = []
        for name in os.listdir(folder):
            if not name.endswith('.json'):
                continue
            full = os.path.join(folder, name)
            try:
                with open(full, encoding='utf-8') as handle:
                    data = json.load(handle)
                rows.append((float(data.get('ts') or 0),
                             _norm_path(data.get('path')), full))
            except (OSError, ValueError, TypeError):
                try:
                    os.remove(full)
                except OSError:
                    ...
        by_path: dict[str, list[tuple[float, str]]] = {}
        for ts, path, full in rows:
            by_path.setdefault(path, []).append((ts, full))
        for items in by_path.values():
            items.sort(key=lambda row: row[0], reverse=True)
            for _ts, full in items[KEEP_PER_PATH:]:
                try:
                    os.remove(full)
                except OSError:
                    ...
        survivors = sorted(rows, key=lambda row: row[0], reverse=True)
        for _ts, _path, full in survivors[MAX_TOTAL:]:
            try:
                os.remove(full)
            except OSError:
                ...
    except OSError:
        ...


def record_change(path: Any, before: str | None, after: str | None,
                  *, source: str = '', tool: str = '',
                  session_id: str = '', root: str = '',
                  action: str = '') -> dict[str, Any] | None:
    """记录一条文件检查点（before / after 相同则跳过）✓"""
    target = _norm_path(path)
    if not target or before == after:
        return None
    if before is None and after is None:
        return None
    before_text = None if before is None else str(before)
    after_text = None if after is None else str(after)
    for text in (before_text, after_text):
        if text is not None and len(text.encode('utf-8', 'replace')) > MAX_BYTES:
            return None
    if not action:
        action = ('create' if before_text is None
                  else ('delete' if after_text is None else 'edit'))
    added, removed = _diff_stats(before_text, after_text)
    record = {
        'id': _new_id(),
        'path': target,
        'root': str(root or ''),
        'ts': time.time(),
        'action': action,
        'source': str(source or ''),
        'tool': str(tool or ''),
        'session': str(session_id or ''),
        'added': added,
        'removed': removed,
        'before_lines': len((before_text or '').splitlines()),
        'after_lines': len((after_text or '').splitlines()),
        'summary': _summary(action, added, removed),
        'before': before_text,
        'after': after_text,
    }
    folder = _records_dir()
    try:
        with _LOCK:
            os.makedirs(folder, exist_ok=True)
            full = os.path.join(folder, f"{record['id']}.json")
            tmp = f'{full}.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump(record, handle, ensure_ascii=False)
            os.replace(tmp, full)
            _prune()
    except OSError:
        return None
    return _meta(record)


def _load_file(full: str) -> dict[str, Any] | None:
    try:
        with open(full, encoding='utf-8') as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def get_checkpoint(checkpoint_id: Any) -> dict[str, Any] | None:
    cid = str(checkpoint_id or '').strip()
    if not _ID_RE.match(cid):
        return None
    return _load_file(os.path.join(_records_dir(), f'{cid}.json'))


def list_checkpoints(path: Any = '', session_id: str = '',
                     limit: int = 50) -> list[dict[str, Any]]:
    folder = _records_dir()
    target = _norm_path(path) if str(path or '').strip() else ''
    session = str(session_id or '').strip()
    rows: list[dict[str, Any]] = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    for name in names:
        if not name.endswith('.json'):
            continue
        data = _load_file(os.path.join(folder, name))
        if not data:
            continue
        if target and os.path.normcase(_norm_path(data.get('path'))) != \
                os.path.normcase(target):
            continue
        if session and str(data.get('session') or '') != session:
            continue
        rows.append(data)
    rows.sort(key=lambda row: float(row.get('ts') or 0), reverse=True)
    limit = max(1, min(200, int(limit or 50)))
    return [_meta(row) for row in rows[:limit]]


def diff_payload(checkpoint_id: Any) -> dict[str, Any] | None:
    data = get_checkpoint(checkpoint_id)
    if not data:
        return None
    meta = _meta(data)
    meta['before'] = data.get('before')
    meta['after'] = data.get('after')
    return meta


def restore_checkpoint(checkpoint_id: Any, *,
                       root: str = '') -> dict[str, Any] | None:
    """把文件恢复到检查点的 before 内容，并把「回退」本身记为一条新检查点 ✓"""
    data = get_checkpoint(checkpoint_id)
    if not data:
        return None
    path = _norm_path(data.get('path'))
    if not path:
        return None
    before = data.get('before')
    current = read_exact(path)
    restored_text = None if before is None else str(before)
    try:
        with _LOCK:
            if restored_text is None:
                if os.path.isfile(path):
                    os.remove(path)
            else:
                _write_exact(path, restored_text)
    except OSError:
        return None
    meta = record_change(
        path, current, restored_text, source='restore',
        tool='checkpoint_restore',
        session_id=str(data.get('session') or ''),
        root=str(root or data.get('root') or ''),
        action='restore')
    return {
        'ok': True,
        'id': str(data.get('id') or ''),
        'path': path,
        'text': restored_text,
        'deleted': restored_text is None,
        'checkpoint': meta or {},
        'source': str(data.get('source') or ''),
        'tool': str(data.get('tool') or ''),
    }
