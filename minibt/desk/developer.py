"""开发者工程化工具（Wave 4 / D4）✓

* 未保存草稿存储（崩溃 / 关窗后恢复）✓
* 外部修改冲突检测（保存前对比 mtime / 内容，不静默覆盖）✓
* 个人指标 / 策略模板目录（供 `personal.create_file` 使用）✓
* VS Code debugpy attach 配置生成（合并 `.vscode/launch.json`）✓
* 运行日志脱敏（token / api key / password / Authorization…）✓

所有状态都落在 `~/.minibt/` 下；测试可用环境变量隔离：
``MINIBT_DESK_DRAFTS`` / ``MINIBT_DESK_PREFS`` ✓
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from typing import Any

_LOCK = threading.RLock()
MAX_DRAFT_BYTES = 2_000_000
KEEP_DRAFTS = 200
DRAFT_MAX_AGE_DAYS = 30


# ---------------------------------------------------------------- 路径
def drafts_root() -> str:
    env = str(os.environ.get('MINIBT_DESK_DRAFTS') or '').strip()
    if env:
        return os.path.abspath(env)
    prefs = str(os.environ.get('MINIBT_DESK_PREFS') or '').strip()
    if prefs:
        return os.path.join(os.path.dirname(os.path.abspath(prefs)), 'drafts')
    return os.path.join(os.path.expanduser('~'), '.minibt', 'drafts')


def _norm_path(path: Any) -> str:
    return os.path.abspath(str(path or '').strip())


def _draft_file(path: Any) -> str:
    target = _norm_path(path)
    digest = hashlib.sha1(
        os.path.normcase(target).encode('utf-8', 'replace')).hexdigest()[:24]
    return os.path.join(drafts_root(), f'{digest}.json')


def _load_file(full: str) -> dict[str, Any] | None:
    try:
        with open(full, encoding='utf-8') as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _meta(record: dict[str, Any], *, include_text: bool = False
          ) -> dict[str, Any]:
    text = str(record.get('text') or '')
    out = {
        'id': str(record.get('id') or ''),
        'path': str(record.get('path') or ''),
        'name': str(record.get('name') or
                    os.path.basename(str(record.get('path') or ''))),
        'size': len(text.encode('utf-8', 'replace')),
        'chars': len(text),
        'preview': ' '.join(text[:160].split()),
        'base_mtime': float(record.get('base_mtime') or 0),
        'updated': float(record.get('updated') or 0),
        'source': str(record.get('source') or 'editor'),
    }
    if include_text:
        out['text'] = text
    return out


# ---------------------------------------------------------------- 草稿
def save_draft(path: Any, text: Any, *, base_mtime: float = 0.0,
               source: str = 'editor') -> dict[str, Any] | None:
    """保存一个未落盘草稿；空文本等于删除草稿 ✓"""
    target = _norm_path(path)
    if not target:
        return None
    value = str(text if text is not None else '')
    if not value.strip():
        delete_draft(target)
        return None
    raw = value.encode('utf-8', 'replace')
    if len(raw) > MAX_DRAFT_BYTES:
        value = raw[:MAX_DRAFT_BYTES].decode('utf-8', 'ignore')
    full = _draft_file(target)
    record = {
        'id': os.path.splitext(os.path.basename(full))[0],
        'path': target,
        'name': os.path.basename(target),
        'text': value,
        'base_mtime': float(base_mtime or 0),
        'updated': time.time(),
        'source': str(source or 'editor'),
    }
    try:
        with _LOCK:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            tmp = f'{full}.{secrets.token_hex(3)}.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump(record, handle, ensure_ascii=False)
            os.replace(tmp, full)
            prune_drafts()
    except OSError:
        return None
    return _meta(record)


def get_draft(path: Any) -> dict[str, Any] | None:
    target = _norm_path(path)
    if not target:
        return None
    record = _load_file(_draft_file(target))
    if not record:
        return None
    if os.path.normcase(str(record.get('path') or '')) != os.path.normcase(target):
        return None
    return record


def delete_draft(path: Any = None, *, draft_id: str = '') -> bool:
    if path:
        full = _draft_file(path)
    elif draft_id:
        full = os.path.join(drafts_root(), f'{draft_id}.json')
    else:
        return False
    try:
        if os.path.isfile(full):
            os.remove(full)
            return True
    except OSError:
        ...
    return False


def clear_drafts() -> int:
    folder = drafts_root()
    removed = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        if not name.endswith('.json'):
            continue
        try:
            os.remove(os.path.join(folder, name))
            removed += 1
        except OSError:
            ...
    return removed


def list_drafts(limit: int = 50) -> list[dict[str, Any]]:
    folder = drafts_root()
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    rows: list[dict[str, Any]] = []
    for name in names:
        if not name.endswith('.json'):
            continue
        record = _load_file(os.path.join(folder, name))
        if not record:
            continue
        rows.append(record)
    rows.sort(key=lambda row: float(row.get('updated') or 0), reverse=True)
    limit = max(1, min(500, int(limit or 50)))
    return [_meta(row) for row in rows[:limit]]


def prune_drafts(max_age_days: float = DRAFT_MAX_AGE_DAYS,
                 keep: int = KEEP_DRAFTS) -> int:
    """清理过期 / 超出保留数的草稿（按更新时间倒序保留最近 keep 条）✓"""
    folder = drafts_root()
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    rows: list[tuple[float, str]] = []
    for name in names:
        if not name.endswith('.json'):
            continue
        full = os.path.join(folder, name)
        record = _load_file(full)
        if not record:
            try:
                os.remove(full)
            except OSError:
                ...
            continue
        rows.append((float(record.get('updated') or 0), full))
    rows.sort(key=lambda row: row[0], reverse=True)
    cutoff = time.time() - max(1.0, float(max_age_days)) * 86400
    removed = 0
    for index, (updated, full) in enumerate(rows):
        if index >= max(1, int(keep)) or updated < cutoff:
            try:
                os.remove(full)
                removed += 1
            except OSError:
                ...
    return removed


# ---------------------------------------------------------------- 冲突
def read_disk(path: Any, limit: int = MAX_DRAFT_BYTES) -> dict[str, Any]:
    """读磁盘当前状态（用于外部修改冲突对比）✓"""
    target = _norm_path(path)
    if not target or not os.path.isfile(target):
        return {'exists': False, 'path': target, 'mtime': 0.0,
                'size': 0, 'text': None}
    try:
        stat = os.stat(target)
        if stat.st_size > limit:
            return {'exists': True, 'path': target,
                    'mtime': float(stat.st_mtime), 'size': int(stat.st_size),
                    'text': None, 'too_large': True}
        with open(target, 'r', encoding='utf-8', errors='replace') as handle:
            text = handle.read()
    except OSError:
        return {'exists': False, 'path': target, 'mtime': 0.0,
                'size': 0, 'text': None}
    return {'exists': True, 'path': target, 'mtime': float(stat.st_mtime),
            'size': int(stat.st_size), 'text': text}


def conflict_check(path: Any, base_mtime: float,
                   editor_text: str | None = None) -> dict[str, Any] | None:
    """保存前检查：磁盘 mtime 与编辑器打开时的 base_mtime 不一致 → 冲突 ✓

    内容与编辑器中完全相同则不视为冲突（外部只是 touch 了一下）✓
    """
    disk = read_disk(path)
    if not disk.get('exists'):
        return None
    if not base_mtime:
        return None
    try:
        if abs(float(disk.get('mtime') or 0) - float(base_mtime)) <= 1e-3:
            return None
    except (TypeError, ValueError):
        return None
    if editor_text is not None and disk.get('text') == str(editor_text):
        return None
    return {
        'conflict': True,
        'path': disk.get('path') or _norm_path(path),
        'disk_mtime': float(disk.get('mtime') or 0),
        'base_mtime': float(base_mtime),
        'disk_text': disk.get('text'),
        'disk_size': int(disk.get('size') or 0),
        'too_large': bool(disk.get('too_large')),
    }


# ---------------------------------------------------------------- 模板
_INDICATOR_MA = '''# -*- coding: utf-8 -*-
"""__NAME__ — 均线指标（个人指标模板）"""
from minibt import BtIndicator


def __NAME__(frame, length: int = 20, color: str = '#ffb300'):
    close = frame['close']
    return close.rolling(int(length)).mean().rename('ma')
'''

_INDICATOR_RSI = '''# -*- coding: utf-8 -*-
"""__NAME__ — RSI 指标（个人指标模板）"""
import numpy as np


def __NAME__(frame, length: int = 14):
    close = frame['close']
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(int(length)).mean()
    loss = (-delta.clip(upper=0)).rolling(int(length)).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).rename('rsi')
'''

_INDICATOR_BOLL = '''# -*- coding: utf-8 -*-
"""__NAME__ — 布林带（个人指标模板）"""
import pandas as pd


def __NAME__(frame, length: int = 20, width: float = 2.0):
    close = frame['close']
    mid = close.rolling(int(length)).mean()
    std = close.rolling(int(length)).std()
    return pd.DataFrame({
        'mid': mid,
        'upper': mid + std * float(width),
        'lower': mid - std * float(width),
    })
'''

_STRATEGY_DUAL_MA = '''# -*- coding: utf-8 -*-
"""__NAME__ — 双均线策略（个人策略模板）"""
from minibt import Strategy


class __NAME__(Strategy):
    params = dict(fast=5, slow=20, size=1)

    def __init__(self):
        self.kline = self.get_kline()
        close = self.kline.close
        self.fast = close.rolling(int(self.params.fast)).mean()
        self.slow = close.rolling(int(self.params.slow)).mean()

    def next(self):
        fast = self.fast[-1]
        slow = self.slow[-1]
        if fast != fast or slow != slow:
            return
        if fast > slow and self.position == 0:
            self.buy(size=self.params.size)
        elif fast < slow and self.position > 0:
            self.sell(size=self.position)
'''

_STRATEGY_BREAKOUT = '''# -*- coding: utf-8 -*-
"""__NAME__ — 通道突破策略（个人策略模板）"""
from minibt import Strategy


class __NAME__(Strategy):
    params = dict(window=20, size=1)

    def __init__(self):
        self.kline = self.get_kline()
        close = self.kline.close
        self.high = close.rolling(int(self.params.window)).max()
        self.low = close.rolling(int(self.params.window)).min()

    def next(self):
        close = self.kline.close[-1]
        high = self.high[-2]
        low = self.low[-2]
        if close != close or high != high or low != low:
            return
        if close > high and self.position == 0:
            self.buy(size=self.params.size)
        elif close < low and self.position > 0:
            self.sell(size=self.position)
'''

_TEMPLATES: dict[str, dict[str, Any]] = {
    'indicator:ma': {
        'id': 'indicator:ma', 'kind': 'indicator', 'label': '均线（函数 / 类）',
        'description': '收盘价简单移动平均线（默认个人指标模板）',
        'source': _INDICATOR_MA,
    },
    'indicator:rsi': {
        'id': 'indicator:rsi', 'kind': 'indicator', 'label': 'RSI 强弱',
        'description': '相对强弱指标（超买 / 超卖）',
        'source': _INDICATOR_RSI,
    },
    'indicator:boll': {
        'id': 'indicator:boll', 'kind': 'indicator', 'label': '布林带',
        'description': '中轨 + 上下轨（返回 DataFrame）',
        'source': _INDICATOR_BOLL,
    },
    'strategy:dual_ma': {
        'id': 'strategy:dual_ma', 'kind': 'strategy', 'label': '双均线交叉',
        'description': '快线上穿慢线买入 / 下穿卖出（默认个人策略模板）',
        'source': _STRATEGY_DUAL_MA,
    },
    'strategy:breakout': {
        'id': 'strategy:breakout', 'kind': 'strategy', 'label': '通道突破',
        'description': '突破过去 N 根高点买入 / 跌破低点卖出',
        'source': _STRATEGY_BREAKOUT,
    },
}


def templates(kind: str = '') -> list[dict[str, Any]]:
    wanted = str(kind or '').strip()
    rows = []
    for item in _TEMPLATES.values():
        if wanted and item['kind'] != wanted:
            continue
        rows.append({key: item[key] for key in
                     ('id', 'kind', 'label', 'description')})
    return rows


def template_source(template_id: str, title: str = '') -> str | None:
    key = str(template_id or '').strip()
    if not key:
        return None
    item = _TEMPLATES.get(key)
    if item is None:
        # 允许只写 `rsi` / `dual_ma`（按唯一后缀匹配）
        matches = [row for row in _TEMPLATES.values()
                   if row['id'].split(':', 1)[-1] == key]
        if len(matches) == 1:
            item = matches[0]
    if item is None:
        return None
    name = re.sub(r'[^0-9A-Za-z_\u4e00-\u9fff]', '_',
                  str(title or 'PersonalItem'))
    if name and name[0].isdigit():
        name = f'_{name}'
    return str(item['source']).replace('__NAME__', name or 'PersonalItem')


def template_kind(template_id: str) -> str:
    item = _TEMPLATES.get(str(template_id or '').strip())
    return str(item.get('kind') or '') if item else ''


# ---------------------------------------------------------------- attach
def attach_config(root: str, port: int = 5678,
                  name: str = 'minibt desk: attach') -> dict[str, Any]:
    """生成 / 合并 `.vscode/launch.json` 的 debugpy attach 配置 ✓"""
    base = os.path.abspath(str(root or os.getcwd()))
    if not os.path.isdir(base):
        return {'ok': False, 'error': f'工作区目录不存在：{base}'}
    folder = os.path.join(base, '.vscode')
    target = os.path.join(folder, 'launch.json')
    existed = os.path.isfile(target)
    data: dict[str, Any] = {'version': '0.2.0', 'configurations': []}
    if existed:
        try:
            with open(target, encoding='utf-8') as handle:
                raw = handle.read()
            parsed = json.loads(raw) if raw.strip() else {}
        except (OSError, ValueError) as error:
            return {'ok': False, 'error': f'现有 launch.json 无法解析：{error}'}
        if isinstance(parsed, dict):
            data = parsed
        if not isinstance(data.get('configurations'), list):
            data['configurations'] = []
    try:
        port = int(port or 5678)
    except (TypeError, ValueError):
        port = 5678
    port = max(1, min(65535, port))
    config = {
        'name': str(name or 'minibt desk: attach'),
        'type': 'debugpy',
        'request': 'attach',
        'connect': {'host': '127.0.0.1', 'port': port},
        'justMyCode': True,
        'pathMappings': [
            {'localRoot': base, 'remoteRoot': '.'},
        ],
    }
    rows = [item for item in data.get('configurations') or []
            if isinstance(item, dict)]
    replaced = False
    for index, item in enumerate(rows):
        if str(item.get('name') or '') == config['name']:
            rows[index] = config
            replaced = True
            break
    if not replaced:
        rows.append(config)
    data['configurations'] = rows
    data.setdefault('version', '0.2.0')
    try:
        os.makedirs(folder, exist_ok=True)
        with _LOCK:
            tmp = f'{target}.{secrets.token_hex(3)}.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write('\n')
            os.replace(tmp, target)
    except OSError as error:
        return {'ok': False, 'error': f'写入失败：{error}'}
    return {
        'ok': True,
        'path': target,
        'root': base,
        'created': (not existed) or (not replaced),
        'config': config,
        'command': f'python -m debugpy --listen 127.0.0.1:{port} --wait-for-client <script.py>',
        'note': '在目标脚本启动调试端口后，用 VS Code「运行 → 启动调试」选择此配置即可 attach。',
    }


# ---------------------------------------------------------------- 脱敏
_REDACT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # `Authorization: Bearer xxx` / `Bearer xxx`
    (re.compile(r'(?i)(bearer\s+)[A-Za-z0-9._\-+/=]{6,}'),
     r'\1***'),
    # 常见厂商 key 前缀
    (re.compile(r'\b(?:sk|pk|rk|ghp|gho|ghu|ghs|ghr|glpat)-[A-Za-z0-9_\-]{8,}\b'),
     '***'),
    (re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{12,}\b'), '***'),
    # `api_key=xxx` / `"token": "xxx"` / `password: xxx`
    (re.compile(
        r'(?i)((?:api[_-]?key|apikey|access[_-]?token|refresh[_-]?token|'
        r'token|secret|password|passwd|authorization|cookie)'
        r'["\']?\s*[:=]\s*["\']?)'
        r'([^\s"\',;}{]{4,})'),
     r'\1***'),
]


def redact_text(text: Any) -> tuple[str, int]:
    """把日志里的密钥 / token / 密码替换成 `***`，返回 `(文本, 替换次数)` ✓"""
    value = str(text or '')
    count = 0
    for pattern, replacement in _REDACT_PATTERNS:
        value, hits = pattern.subn(replacement, value)
        count += hits
    return value, count


def redact_line(text: Any) -> str:
    return redact_text(text)[0]


__all__ = [
    'drafts_root', 'save_draft', 'get_draft', 'delete_draft', 'clear_drafts',
    'list_drafts', 'prune_drafts', 'read_disk', 'conflict_check',
    'templates', 'template_source', 'template_kind', 'attach_config',
    'redact_text', 'redact_line',
]
