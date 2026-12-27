"""把 LSP TextEdit（UTF-16 行列）安全应用到文本（2026-12-24）✓

用于跨文件重命名：前端预览确认后，后端按同一套 LSP 位置换算写盘，
避免前端 / 后端列号算法不一致。
"""
from __future__ import annotations

import hashlib
import os
from typing import Any


def file_fingerprint(path: str) -> dict[str, Any]:
    """磁盘文件指纹（mtime / size / sha256）：重命名预览后校验未被外部修改 ✓"""
    real = os.path.abspath(str(path or ''))
    try:
        stat = os.stat(real)
        with open(real, 'rb') as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        return {
            'mtime': float(stat.st_mtime),
            'size': int(stat.st_size),
            'sha256': digest,
        }
    except OSError:
        return {}


def fingerprint_matches(path: str, expected: Any) -> bool:
    """当前磁盘文件是否仍与预览时的指纹一致（缺失 / 无指纹时不阻断）✓"""
    if not isinstance(expected, dict) or not expected:
        return True
    current = file_fingerprint(path)
    if not current:
        return False
    for key in ('size', 'sha256'):
        if key in expected and expected.get(key) != current.get(key):
            return False
    return True


def _line_starts(text: str) -> list[int]:
    starts = [0]
    for index, ch in enumerate(text):
        if ch == '\n':
            starts.append(index + 1)
    return starts


def _position_to_offset(text: str, starts: list[int], line: int,
                        character: int) -> int:
    lines = text.split('\n')
    row = max(0, min(int(line or 0), max(0, len(lines) - 1)))
    base = starts[row] if row < len(starts) else len(text)
    raw = lines[row] if row < len(lines) else ''
    target = max(0, int(character or 0))
    units = 0
    col = 0
    for ch in raw:
        if units >= target:
            break
        units += 2 if len(ch.encode('utf-16-le')) > 2 else 1
        col += 1
    return min(len(text), base + col)


def apply_lsp_edits(text: str, edits: Any) -> str:
    """应用一组 LSP TextEdit（同文件）；重叠 / 非法编辑会抛 ValueError。"""
    items = edits if isinstance(edits, list) else []
    starts = _line_starts(text)
    spans: list[tuple[int, int, str]] = []
    for edit in items:
        if not isinstance(edit, dict):
            continue
        rng = edit.get('range') or {}
        start = rng.get('start') or {}
        end = rng.get('end') or {}
        begin = _position_to_offset(text, starts, start.get('line'),
                                    start.get('character'))
        finish = _position_to_offset(text, starts, end.get('line'),
                                     end.get('character'))
        if finish < begin:
            raise ValueError('invalid edit range')
        spans.append((begin, finish, str(edit.get('newText') or '')))
    spans.sort(key=lambda item: (item[0], item[1]), reverse=True)
    last_begin = len(text) + 1
    for begin, finish, piece in spans:
        if finish > last_begin:
            raise ValueError('overlapping edits')
        text = text[:begin] + piece + text[finish:]
        last_begin = begin
    return text
