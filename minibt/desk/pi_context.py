"""PI 上下文治理（Wave 4 / D3）✓

* 大工具输出落盘：写入 `~/.minibt/ai/tool_outputs/<session>/...txt`，
  上下文里只保留「路径 + 预览」占位（可按路径读回）✓
* 压缩摘要独立检查点：每次手动 / 自动压缩保存摘要与前后消息快照，
  支持列出 / 查看 / 回退到压缩前 ✓

测试可用环境变量隔离：
``MINIBT_DESK_PI_OUTPUTS`` / ``MINIBT_DESK_PI_COMPRESSIONS`` ✓
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from typing import Any

_LOCK = threading.RLock()
DEFAULT_SPILL_CHARS = 12000
PREVIEW_CHARS = 1200
MAX_SPILL_BYTES = 4 * 1024 * 1024
KEEP_COMPRESSIONS = 40
SPILL_SETTING = 'pi_tool_spill_chars'


def _ai_root() -> str:
    env = str(os.environ.get('MINIBT_AI_DIR') or '').strip()
    if env:
        return os.path.abspath(env)
    prefs = str(os.environ.get('MINIBT_DESK_PREFS') or '').strip()
    if prefs:
        return os.path.join(os.path.dirname(os.path.abspath(prefs)), 'ai')
    return os.path.join(os.path.expanduser('~'), '.minibt', 'ai')


def outputs_root() -> str:
    env = str(os.environ.get('MINIBT_DESK_PI_OUTPUTS') or '').strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(_ai_root(), 'tool_outputs')


def compressions_root() -> str:
    env = str(os.environ.get('MINIBT_DESK_PI_COMPRESSIONS') or '').strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(_ai_root(), 'compressions')


def spill_threshold() -> int:
    try:
        from . import user_prefs
        value = (user_prefs.settings() or {}).get(SPILL_SETTING)
        if value is not None and str(value).strip() != '':
            return max(0, int(float(value)))
    except Exception:                                            # noqa: BLE001
        ...
    return DEFAULT_SPILL_CHARS


def _safe_name(value: str, fallback: str = 'item') -> str:
    text = re.sub(r'[^0-9A-Za-z_.\-\u4e00-\u9fff]+', '_',
                  str(value or '')).strip('._')
    return (text or fallback)[:80]


def _under_root(path: str, root: str) -> bool:
    real = os.path.abspath(str(path or ''))
    base = os.path.abspath(str(root or ''))
    return bool(real and base) and (real == base
                                    or real.startswith(base + os.sep))


def spill_tool_output(session_id: str, name: str, text: Any,
                      threshold: int | None = None) -> dict[str, Any] | None:
    """大输出落盘；未超过阈值返回 None ✓"""
    value = str(text if text is not None else '')
    limit = spill_threshold() if threshold is None else int(threshold)
    if limit <= 0 or len(value) <= limit:
        return None
    folder = os.path.join(outputs_root(), _safe_name(session_id, 'session'))
    stamp = time.strftime('%Y%m%d_%H%M%S')
    file_name = (f'{stamp}_{int(time.time() * 1000) % 1000:03d}_'
                 f'{_safe_name(name, "tool")}_{secrets.token_hex(3)}.txt')
    target = os.path.join(folder, file_name)
    raw = value.encode('utf-8', 'replace')
    truncated = len(raw) > MAX_SPILL_BYTES
    if truncated:
        raw = raw[:MAX_SPILL_BYTES]
    try:
        with _LOCK:
            os.makedirs(folder, exist_ok=True)
            tmp = f'{target}.{secrets.token_hex(3)}.tmp'
            with open(tmp, 'wb') as handle:
                handle.write(raw)
            os.replace(tmp, target)
    except OSError:
        return None
    return {
        'path': os.path.abspath(target),
        'name': _safe_name(name, 'tool'),
        'chars': len(value),
        'bytes': len(raw),
        'truncated': truncated,
        'preview': value[:PREVIEW_CHARS],
    }


def format_spill_placeholder(info: dict[str, Any]) -> str:
    """上下文里替代大输出的短占位（保留路径 + 预览，可 read_file 读回）✓"""
    path = str(info.get('path') or '')
    chars = int(info.get('chars') or 0)
    preview = str(info.get('preview') or '')
    lines = [
        f'【工具输出已保存到文件】{path}',
        f'（共 {chars} 字符；上下文只保留预览，需要完整内容请用 read_file 读取上述路径）',
    ]
    if preview:
        lines.append('预览：')
        lines.append(preview)
    if info.get('truncated'):
        lines.append('（落盘文件已按大小上限截断）')
    return '\n'.join(lines)


def read_output(path: str, limit: int = 200000) -> dict[str, Any]:
    """读回落盘的工具输出（限制在 tool_outputs 目录内）✓"""
    target = os.path.abspath(str(path or ''))
    if not _under_root(target, outputs_root()):
        return {'ok': False, 'error': '路径不在工具输出目录内'}
    if not os.path.isfile(target):
        return {'ok': False, 'error': '工具输出文件不存在'}
    try:
        with open(target, encoding='utf-8', errors='replace') as handle:
            text = handle.read(max(1, int(limit or 200000)) + 1)
    except OSError as error:
        return {'ok': False, 'error': f'读取失败：{error!r}'}
    cut = len(text) > max(1, int(limit or 200000))
    if cut:
        text = text[:max(1, int(limit or 200000))]
    return {'ok': True, 'path': target, 'text': text, 'truncated': cut,
            'size': os.path.getsize(target)}


def list_outputs(session_id: str = '', limit: int = 50) -> list[dict[str, Any]]:
    base = outputs_root()
    rows: list[dict[str, Any]] = []
    try:
        if session_id:
            folders = [os.path.join(base, _safe_name(session_id, 'session'))]
        else:
            folders = [os.path.join(base, name) for name in os.listdir(base)]
    except OSError:
        return []
    for folder in folders:
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if not name.endswith('.txt'):
                continue
            full = os.path.join(folder, name)
            try:
                stat = os.stat(full)
            except OSError:
                continue
            rows.append({'path': os.path.abspath(full), 'name': name,
                         'size': stat.st_size, 'mtime': stat.st_mtime})
    rows.sort(key=lambda item: -float(item.get('mtime') or 0))
    return rows[:max(1, min(500, int(limit or 50)))]


# ------------------------------------------------------------ 压缩检查点
def _compression_file(session_id: str, cid: str) -> str:
    return os.path.join(compressions_root(),
                        _safe_name(session_id, 'session'), f'{cid}.json')


def _new_compression_id() -> str:
    return f'cmp_{int(time.time() * 1000)}_{secrets.token_hex(3)}'


def _compression_meta(record: dict[str, Any]) -> dict[str, Any]:
    return {
        'id': str(record.get('id') or ''),
        'session': str(record.get('session') or ''),
        'ts': float(record.get('ts') or 0),
        'summary': str(record.get('summary') or '')[:4000],
        'before_messages': int(record.get('before_messages') or 0),
        'after_messages': int(record.get('after_messages') or 0),
        'before_tokens': int(record.get('before_tokens') or 0),
        'after_tokens': int(record.get('after_tokens') or 0),
        'dropped': int(record.get('dropped') or 0),
        'has_snapshot': bool(record.get('before')),
    }


def save_compression(session_id: str, *, summary: str = '',
                     before: list[dict[str, Any]] | None = None,
                     after: list[dict[str, Any]] | None = None,
                     before_messages: int = 0, after_messages: int = 0,
                     before_tokens: int = 0, after_tokens: int = 0,
                     dropped: int = 0) -> dict[str, Any] | None:
    """保存一次压缩的独立检查点（含摘要 + 压缩前后消息快照）✓"""
    sid = str(session_id or '')
    if not sid:
        return None
    cid = _new_compression_id()
    record = {
        'id': cid,
        'session': sid,
        'ts': time.time(),
        'summary': str(summary or ''),
        'before_messages': int(before_messages or len(before or [])),
        'after_messages': int(after_messages or len(after or [])),
        'before_tokens': int(before_tokens or 0),
        'after_tokens': int(after_tokens or 0),
        'dropped': int(dropped or 0),
        'before': list(before or []),
        'after': list(after or []),
    }
    try:
        payload = json.dumps(record, ensure_ascii=False)
    except (TypeError, ValueError):
        record['before'] = []
        record['after'] = []
        payload = json.dumps(record, ensure_ascii=False)
    if len(payload.encode('utf-8', 'replace')) > 4_000_000:
        record['before'] = []
        record['after'] = []
    target = _compression_file(sid, cid)
    try:
        with _LOCK:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            tmp = f'{target}.{secrets.token_hex(3)}.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump(record, handle, ensure_ascii=False)
            os.replace(tmp, target)
            _prune_compressions(sid)
    except OSError:
        return None
    return _compression_meta(record)


def _prune_compressions(session_id: str) -> None:
    folder = os.path.join(compressions_root(),
                          _safe_name(session_id, 'session'))
    try:
        names = [name for name in os.listdir(folder) if name.endswith('.json')]
    except OSError:
        return
    rows: list[tuple[float, str]] = []
    for name in names:
        full = os.path.join(folder, name)
        try:
            with open(full, encoding='utf-8') as handle:
                data = json.load(handle)
            rows.append((float(data.get('ts') or 0), full))
        except (OSError, ValueError):
            try:
                os.remove(full)
            except OSError:
                ...
    rows.sort(key=lambda item: item[0], reverse=True)
    for _ts, full in rows[KEEP_COMPRESSIONS:]:
        try:
            os.remove(full)
        except OSError:
            ...


def list_compressions(session_id: str = '',
                      limit: int = 30) -> list[dict[str, Any]]:
    base = compressions_root()
    rows: list[tuple[float, dict[str, Any]]] = []
    try:
        if session_id:
            folders = [os.path.join(base, _safe_name(session_id, 'session'))]
        else:
            folders = [os.path.join(base, name) for name in os.listdir(base)]
    except OSError:
        return []
    for folder in folders:
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if not name.endswith('.json'):
                continue
            try:
                with open(os.path.join(folder, name), encoding='utf-8') as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                rows.append((float(data.get('ts') or 0), data))
    rows.sort(key=lambda item: item[0], reverse=True)
    return [_compression_meta(data)
            for _ts, data in rows[:max(1, min(200, int(limit or 30)))]]


def get_compression(compression_id: str) -> dict[str, Any] | None:
    cid = str(compression_id or '').strip()
    if not cid or not re.match(r'^cmp_[A-Za-z0-9_]+$', cid):
        return None
    base = compressions_root()
    try:
        folders = [os.path.join(base, name) for name in os.listdir(base)]
    except OSError:
        return None
    for folder in folders:
        target = os.path.join(folder, f'{cid}.json')
        if not os.path.isfile(target):
            continue
        try:
            with open(target, encoding='utf-8') as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None
    return None


def compress_summary(messages: list[dict[str, Any]]) -> str:
    """从压缩后的消息里取摘要正文（去掉固定前缀）✓"""
    if not messages:
        return ''
    first = str((messages[0] or {}).get('content') or '')
    marker = '（更早的对话已压缩）'
    if first.startswith(marker):
        return first[len(marker):].strip()
    return first.strip()


__all__ = [
    'outputs_root', 'compressions_root', 'spill_threshold',
    'spill_tool_output', 'format_spill_placeholder', 'read_output',
    'list_outputs', 'save_compression', 'list_compressions',
    'get_compression', 'compress_summary',
]
