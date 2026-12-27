"""PI write_file 修改前预览（Cline 式 Apply）✓

开启 ``pi_preapply_diff`` 后，内置 PI 的 ``write_file`` 不直接写盘：
* AgentRun 生成 proposal（before / after / 摘要）并推 ``pi_proposal``；
* 后台线程等待前端用户逐块接受/拒绝后点「应用修改」或「拒绝」；
* ``resolve`` 收到最终文本：接受才写盘并记录检查点；拒绝/取消不改文件 ✓。
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Any, Callable

_LOCK = threading.RLock()
_PENDING: dict[str, dict[str, Any]] = {}


def create(*, session_id: str, path: str, before: str | None,
           after: str, exists: bool, root: str = '', tool: str = 'write_file',
           summary: str = '', added: int = 0, removed: int = 0) -> dict[str, Any]:
    proposal_id = f'pp_{time.time_ns()}_{secrets.token_hex(3)}'
    event = threading.Event()
    entry = {
        'proposal_id': proposal_id,
        'session': str(session_id or ''),
        'path': str(path or ''),
        'root': str(root or ''),
        'before': before if before is not None else '',
        'after': str(after or ''),
        'exists': bool(exists),
        'tool': str(tool or 'write_file'),
        'summary': str(summary or ''),
        'added': int(added or 0),
        'removed': int(removed or 0),
        'event': event,
        'decision': None,
    }
    with _LOCK:
        _PENDING[proposal_id] = entry
    return {
        'proposal_id': proposal_id,
        'path': entry['path'],
        'root': entry['root'],
        'before': entry['before'],
        'after': entry['after'],
        'exists': entry['exists'],
        'tool': entry['tool'],
        'summary': entry['summary'],
        'added': entry['added'],
        'removed': entry['removed'],
    }


def create_action(*, session_id: str, tool: str, args: dict[str, Any] | None = None,
                  summary: str = '', detail: str = '', risk: str = '',
                  root: str = '') -> dict[str, Any]:
    """危险工具执行前确认（由内置 PI Agent 使用；复用同一套 pending / 前端弹窗）✓"""
    proposal_id = f'pc_{time.time_ns()}_{secrets.token_hex(3)}'
    event = threading.Event()
    entry = {
        'proposal_id': proposal_id,
        'session': str(session_id or ''),
        'kind': 'action',
        'tool': str(tool or ''),
        'args': dict(args or {}),
        'summary': str(summary or ''),
        'detail': str(detail or ''),
        'risk': str(risk or ''),
        'root': str(root or ''),
        'path': '',
        'before': '',
        'after': '',
        'exists': False,
        'added': 0,
        'removed': 0,
        'event': event,
        'decision': None,
    }
    with _LOCK:
        _PENDING[proposal_id] = entry
    return {
        'proposal_id': proposal_id,
        'confirm_id': proposal_id,
        'kind': 'action',
        'tool': entry['tool'],
        'args': entry['args'],
        'summary': entry['summary'],
        'detail': entry['detail'],
        'risk': entry['risk'],
    }


def resolve(proposal_id: Any, accept: bool, text: str | None = None,
            *, reason: str = '') -> bool:
    pid = str(proposal_id or '').strip()
    with _LOCK:
        entry = _PENDING.get(pid)
        if not entry or entry.get('decision') is not None:
            return False
        entry['decision'] = {
            'accept': bool(accept),
            'text': None if text is None else str(text),
            'reason': str(reason or ''),
        }
        event = entry.get('event')
    if event is not None:
        event.set()
    return True


def wait(proposal_id: Any,
         is_cancelled: Callable[[], bool] | None = None,
         timeout: float | None = None) -> dict[str, Any]:
    pid = str(proposal_id or '').strip()
    with _LOCK:
        entry = _PENDING.get(pid)
    if not entry:
        return {'accept': False, 'text': None, 'reason': 'missing'}
    event = entry.get('event')
    started = time.time()
    while not event.wait(0.15):
        if is_cancelled and is_cancelled():
            resolve(pid, False, reason='cancelled')
            break
        if timeout is not None and time.time() - started >= float(timeout):
            resolve(pid, False, reason='timeout')
            break
    with _LOCK:
        entry = _PENDING.pop(pid, None) or entry
        decision = entry.get('decision')
    if not isinstance(decision, dict):
        return {'accept': False, 'text': None, 'reason': 'cancelled'}
    return decision


def cancel_session(session_id: Any, *, reason: str = 'cancelled') -> list[str]:
    sid = str(session_id or '')
    cancelled: list[str] = []
    if not sid:
        return cancelled
    with _LOCK:
        ids = [pid for pid, row in _PENDING.items()
               if str(row.get('session') or '') == sid]
    for pid in ids:
        if resolve(pid, False, reason=reason):
            cancelled.append(pid)
    return cancelled


def pending_for(session_id: Any = '') -> list[dict[str, Any]]:
    sid = str(session_id or '')
    with _LOCK:
        rows = [dict(row) for row in _PENDING.values()
                if not sid or str(row.get('session') or '') == sid]
    return [{key: value for key, value in row.items()
             if key not in ('event', 'decision', 'before', 'after')}
            for row in rows]
