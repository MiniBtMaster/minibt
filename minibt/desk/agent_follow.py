"""PI 助手文件位置跟随（内置 PI 工具 → 编辑器定位）✓

只解析内置 PI 工具的参数 / 结果，不涉及外部 pi-acp：
* ``read_file``：调用前发出，打开文件并定位起始行；
* ``write_file``：调用后发出，定位到第一处改动行；
* ``grep``：调用后从结果取第一条命中 ``path:line:...``。

事件统一由 :class:`minibt.desk.agent.AgentRun` 推给前端：
``{'event': 'follow', 'file': ..., 'line': 0, 'column': 0, ...}``
"""
from __future__ import annotations

import os
import re
from typing import Any


def resolve_inside(root: str, raw: Any) -> str:
    """把相对 / 绝对路径解析到工作区内的绝对路径；越界返回空串 ✓"""
    text = str(raw or '').strip()
    if not text:
        return ''
    try:
        base = os.path.abspath(str(root or os.getcwd()))
        target = os.path.abspath(os.path.join(base, text))
        norm_base = os.path.normcase(base)
        norm_target = os.path.normcase(target)
        if norm_target != norm_base and not norm_target.startswith(
                norm_base + os.sep):
            return ''
        return target
    except (OSError, ValueError):
        return ''


def read_before_text(root: str, raw: Any, limit: int = 200_000) -> str:
    """write_file 执行前抓一份旧内容（用于找第一处改动行）✓"""
    path = resolve_inside(root, raw)
    if not path or not os.path.isfile(path):
        return ''
    try:
        with open(path, 'rb') as handle:
            raw_bytes = handle.read(max(0, int(limit)) + 1)
        if len(raw_bytes) > limit:
            return ''
        return raw_bytes.decode('utf-8-sig', errors='replace')
    except (OSError, ValueError):
        return ''


def first_changed_line(before: str, after: str) -> int:
    """返回 0 基第一处不同行；新文件 / 空旧文件返回 0 ✓"""
    if not before:
        return 0
    old_lines = str(before).replace('\r\n', '\n').replace('\r', '\n').split('\n')
    new_lines = str(after).replace('\r\n', '\n').replace('\r', '\n').split('\n')
    for index, (old, new) in enumerate(zip(old_lines, new_lines)):
        if old != new:
            return index
    return min(len(old_lines), len(new_lines))


def _line_no(value: Any) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return 0
    return max(0, number - 1)


def _path_arg(args: dict[str, Any]) -> Any:
    for key in ('path', 'file_path', 'file', 'filename'):
        value = args.get(key)
        if value:
            return value
    return ''


def extract_follow(name: str, args: Any, root: str, phase: str = 'result',
                   result: str = '', before_text: str | None = None
                   ) -> dict[str, Any] | None:
    """从内置 PI 工具调用提取文件位置 ✓

    ``phase='before'`` 只处理 ``read_file``（参数里已有路径）；
    ``phase='result'`` 处理 ``write_file`` / ``grep``（需要结果 / 改动）✓
    """
    name = str(name or '')
    payload = args if isinstance(args, dict) else {}
    if phase == 'before':
        if name != 'read_file':
            return None
        path = resolve_inside(root, _path_arg(payload))
        if not path:
            return None
        line = _line_no(payload.get('offset') or payload.get('start_line')
                        or payload.get('line') or 1)
        return {
            'event': 'follow', 'file': path, 'line': line,
            'column': 0, 'action': 'read', 'tool': name,
        }
    if phase != 'result':
        return None
    if name == 'write_file':
        path = resolve_inside(root, _path_arg(payload))
        if not path:
            return None
        content = str(payload.get('content') or '')
        line = first_changed_line(str(before_text or ''), content)
        return {
            'event': 'follow', 'file': path, 'line': line,
            'column': 0, 'action': 'edit', 'tool': name,
        }
    if name == 'grep':
        for raw_line in str(result or '').splitlines():
            match = re.match(r'^(.+):(\d+):', raw_line)
            if not match:
                continue
            path = resolve_inside(root, match.group(1))
            if not path:
                continue
            return {
                'event': 'follow', 'file': path,
                'line': max(0, int(match.group(2)) - 1),
                'column': 0, 'action': 'grep', 'tool': name,
            }
        return None
    return None
