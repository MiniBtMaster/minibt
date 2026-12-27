"""报价 + 历史字段筛选器（S1 / S2）。

* S1：报价字段条件（AND / OR）、排序、预设、CSV；
* S2：安全公式解析（不使用 eval）、历史 K 线字段（MA / N 日涨幅 / 量比 /
  RSI）、lookback 依赖声明；历史取数与扫描由命令层放在后台线程执行。

公式示例::

    pct > 0 and volume > 1e6
    ma5 > ma20 and rsi14 < 70
    ret20 > 5 and vol_ratio5 > 1.5
"""
from __future__ import annotations

import ast
import csv
import io
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..safe_formula import (
    DEFAULT_FUNCTIONS as _FORMULA_FUNCTIONS,
    compile_formula as _compile_safe_formula,
    formula_variables as _safe_formula_variables,
    num_value as _num_value,
    truthy as _truthy,
)

#: 报价字段（结果表默认列 + 条件字段）
QUOTE_FIELDS: list[dict[str, Any]] = [
    {'key': 'symbol', 'label': '代码', 'type': 'text'},
    {'key': 'name', 'label': '名称', 'type': 'text'},
    {'key': 'last', 'label': '最新价', 'type': 'number', 'digits': 3},
    {'key': 'chg_pct', 'label': '涨跌幅%', 'type': 'number', 'digits': 3},
    {'key': 'chg', 'label': '涨跌', 'type': 'number', 'digits': 3},
    {'key': 'volume', 'label': '成交量', 'type': 'number', 'digits': 0},
    {'key': 'amplitude', 'label': '振幅%', 'type': 'number', 'digits': 3},
    {'key': 'open', 'label': '今开', 'type': 'number', 'digits': 3},
    {'key': 'high', 'label': '最高', 'type': 'number', 'digits': 3},
    {'key': 'low', 'label': '最低', 'type': 'number', 'digits': 3},
    {'key': 'pre_close', 'label': '昨收', 'type': 'number', 'digits': 3},
    {'key': 'pre_settlement', 'label': '昨结算', 'type': 'number', 'digits': 3},
    {'key': 'bid_price1', 'label': '买一价', 'type': 'number', 'digits': 3},
    {'key': 'ask_price1', 'label': '卖一价', 'type': 'number', 'digits': 3},
    {'key': 'upper_limit', 'label': '涨停价', 'type': 'number', 'digits': 3},
    {'key': 'lower_limit', 'label': '跌停价', 'type': 'number', 'digits': 3},
    {'key': 'quote_time', 'label': '行情时间', 'type': 'text'},
]

#: 历史 K 线字段（需要后台取数；条件 / 公式均可引用）
HISTORY_FIELDS: list[dict[str, Any]] = [
    {'key': 'ma5', 'label': 'MA5', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'ma10', 'label': 'MA10', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'ma20', 'label': 'MA20', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'ma60', 'label': 'MA60', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'ret5', 'label': '5日涨幅%', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'ret10', 'label': '10日涨幅%', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'ret20', 'label': '20日涨幅%', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'vol_ratio5', 'label': '量比5', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'vol_ratio20', 'label': '量比20', 'type': 'number', 'digits': 3,
     'history': True},
    {'key': 'rsi14', 'label': 'RSI14', 'type': 'number', 'digits': 3,
     'history': True},
]

FIELDS: list[dict[str, Any]] = QUOTE_FIELDS + HISTORY_FIELDS
FIELD_MAP: dict[str, dict[str, Any]] = {
    str(item['key']): item for item in FIELDS}
QUOTE_FIELD_KEYS: tuple[str, ...] = tuple(
    str(item['key']) for item in QUOTE_FIELDS)
HISTORY_FIELD_KEYS: set[str] = {
    str(item['key']) for item in HISTORY_FIELDS}
FIELD_KEYS: tuple[str, ...] = tuple(FIELD_MAP)

#: 公式变量别名（`pct` / `price` 等更好写）
ALIASES: dict[str, str] = {
    'pct': 'chg_pct', 'change_pct': 'chg_pct',
    'price': 'last', 'close': 'last',
    'vol': 'volume', 'volume_ratio': 'vol_ratio5',
}
_HISTORY_RE = re.compile(r'^(ma|ret|vol_ratio|rsi)(\d+)$')

OPERATORS: list[dict[str, Any]] = [
    {'key': 'gt', 'label': '>', 'types': ['number'], 'arity': 1},
    {'key': 'gte', 'label': '≥', 'types': ['number'], 'arity': 1},
    {'key': 'lt', 'label': '<', 'types': ['number'], 'arity': 1},
    {'key': 'lte', 'label': '≤', 'types': ['number'], 'arity': 1},
    {'key': 'between', 'label': '区间', 'types': ['number'], 'arity': 2},
    {'key': 'eq', 'label': '=', 'types': ['number', 'text'], 'arity': 1},
    {'key': 'ne', 'label': '≠', 'types': ['number', 'text'], 'arity': 1},
    {'key': 'contains', 'label': '包含', 'types': ['text'], 'arity': 1},
]
OPERATOR_MAP: dict[str, dict[str, Any]] = {
    str(item['key']): item for item in OPERATORS}
_OP_ALIASES = {
    '>': 'gt', '>=': 'gte', '=>': 'gte',
    '<': 'lt', '<=': 'lte', '=<': 'lte',
    '=': 'eq', '==': 'eq', '!=': 'ne', '<>': 'ne',
    'range': 'between', 'in': 'between',
}

UNIVERSES: list[dict[str, str]] = [
    {'key': 'all', 'label': '全部行情缓存'},
    {'key': 'futures', 'label': '期货'},
    {'key': 'stocks', 'label': '股票'},
    {'key': 'crypto', 'label': '加密货币'},
    # ★ 全球市场（Yahoo；只读 + 延迟 15~30 分钟）✓
    {'key': 'global', 'label': '全球市场（Yahoo）'},
    {'key': 'filter', 'label': '当前报价范围'},
    {'key': 'watch', 'label': '自选 / 收藏'},
]

DEFAULT_SPEC: dict[str, Any] = {
    'mode': 'conditions', 'formula': '', 'script': '',
    'script_timeout': 5.0, 'columns': [],
    'universe': 'all', 'match': 'and',
    'conditions': [{'field': 'chg_pct', 'op': 'gt', 'value': 0}],
    'sort': {'field': 'chg_pct', 'desc': True},
    'limit': 200, 'cycle': 60,
}

SCRIPT_DEFAULT_TIMEOUT = 5.0
SCRIPT_MIN_TIMEOUT = 0.2
SCRIPT_MAX_TIMEOUT = 30.0
SCRIPT_MAX_LENGTH = 8000
SCRIPT_MAX_AST_NODES = 4000
_SCRIPT_SAFE_ATTRS = {
    'get', 'keys', 'values', 'items', 'startswith', 'endswith',
    'lower', 'upper', 'strip', 'split', 'replace', 'find', 'count',
}
_SCRIPT_FORBIDDEN_NAMES = {
    'open', 'eval', 'exec', 'compile', 'globals', 'locals', 'vars',
    'dir', 'getattr', 'setattr', 'delattr', 'type', 'object', 'super',
    'input', 'breakpoint', 'memoryview', 'bytes', 'bytearray', 'help',
    'exit', 'quit', 'classmethod', 'staticmethod', 'property',
    '__import__', 'importlib',
}

_PRESET_LOCK = threading.Lock()


# ---------------------------------------------------------------- 公式解析（安全，无 eval）
# 共用核心在 minibt.safe_formula（与 lab.signal 共享，禁止 eval / 属性访问）✓
def _resolve_var(name: str) -> str:
    key = str(name or '').strip().lower()
    return ALIASES.get(key, key)


def _float(value: Any) -> float | None:
    """兼容辅助：转有限浮点数（失败返回 None）✓"""
    return _num_value(value)


def compile_formula(formula: str) -> Callable[[dict[str, Any]], bool]:
    """把公式编译成 `row -> bool`（语法 / 函数名错误直接抛 ValueError）✓"""
    return _compile_safe_formula(
        formula, variables=FIELD_MAP, aliases=ALIASES,
        functions=_FORMULA_FUNCTIONS)


def formula_variables(formula: str) -> set[str]:
    return _safe_formula_variables(
        formula, variables=FIELD_MAP, aliases=ALIASES)


def _script_variables(script: str) -> set[str]:
    names = set()
    for token in re.findall(r'[A-Za-z_][A-Za-z0-9_]*', str(script or '')):
        key = _resolve_var(token)
        if key in FIELD_MAP:
            names.add(key)
    return names


# ---------------------------------------------------------------- 脚本模式（安全隔离）
def validate_script(script: str) -> dict[str, Any]:
    """校验筛选脚本（禁止 import / 文件 / 网络 / 属性逃逸）✓

    支持两种形式：

    * `def screen(m): return ...`（在隔离子进程中逐行调用）
    * `SCREEN = "pct > 0 and volume > 1e6"`（复用安全公式解析器）
    """
    text = str(script or '').strip()
    if not text:
        raise ValueError('脚本不能为空')
    if len(text) > SCRIPT_MAX_LENGTH:
        raise ValueError(f'脚本太长（最多 {SCRIPT_MAX_LENGTH} 字符）')
    try:
        tree = ast.parse(text, mode='exec')
    except SyntaxError as error:
        raise ValueError(
            f'脚本语法错误：{error.msg}（第 {error.lineno or 0} 行）') from None
    nodes = list(ast.walk(tree))
    if len(nodes) > SCRIPT_MAX_AST_NODES:
        raise ValueError('脚本节点过多，已拒绝执行')
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ValueError('脚本禁止导入模块')  # noqa: TRY004
        if isinstance(node, (ast.ClassDef, ast.AsyncFunctionDef,
                             ast.Await, ast.AsyncFor, ast.AsyncWith)):
            raise ValueError('脚本禁止类 / 异步语法')  # noqa: TRY004
        if isinstance(node, ast.With):
            raise ValueError('脚本禁止文件 / 上下文管理器操作')  # noqa: TRY004
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            raise ValueError('脚本禁止 global / nonlocal')  # noqa: TRY004
        if (isinstance(node, ast.Attribute)
                and (node.attr.startswith('_')
                     or node.attr not in _SCRIPT_SAFE_ATTRS)):
            raise ValueError(f'脚本禁止访问属性：.{node.attr}')
        if (isinstance(node, ast.Name)
                and (node.id.startswith('__')
                     or node.id in _SCRIPT_FORBIDDEN_NAMES)):
            raise ValueError(f'脚本禁止使用名称：{node.id}')
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            raise ValueError('脚本禁止使用函数装饰器')
    has_screen = False
    screen_formula: str | None = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == 'screen':
            has_screen = True
        targets = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        for target in targets:
            if not isinstance(target, ast.Name):
                continue
            if target.id == 'screen':
                has_screen = True
            if target.id == 'SCREEN':
                value = node.value
                if (isinstance(value, ast.Constant)
                        and isinstance(value.value, str)):
                    screen_formula = value.value
    if not has_screen:
        if screen_formula is None:
            raise ValueError('脚本需要定义 screen(m) 函数或 SCREEN = "公式"')
        formula_text = screen_formula.strip()
        if not formula_text:
            raise ValueError('SCREEN 公式不能为空')
        compile_formula(formula_text)
        return {'kind': 'formula', 'formula': formula_text}
    return {'kind': 'screen', 'formula': ''}


_SCRIPT_RUNNER = r'''
import ast
import json
import sys


def _out(payload):
    sys.stdout.write(json.dumps(payload, ensure_ascii=True))


def _isnan(value):
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return value != value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return False
        try:
            number = float(text)
        except ValueError:
            return False
        return number != number
    return False


def _contains(left, right):
    return ("" if right is None else str(right)).lower() in (
        "" if left is None else str(left)).lower()


def _get(row, key, default=None):
    return row.get(key, default) if isinstance(row, dict) else default


def _fail(message):
    _out({"ok": False, "error": str(message)})
    raise SystemExit(0)


def main():
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception as error:
        _fail("脚本输入无法解析：" + str(error))
        return
    script = str(payload.get("script") or "")
    rows = payload.get("rows") or []
    try:
        tree = ast.parse(script, mode="exec")
    except SyntaxError as error:
        _fail("脚本语法错误：" + str(error))
        return
    safe_attrs = {
        "get", "keys", "values", "items", "startswith", "endswith",
        "lower", "upper", "strip", "split", "replace", "find", "count",
    }
    forbidden = {
        "open", "eval", "exec", "compile", "globals", "locals", "vars",
        "dir", "getattr", "setattr", "delattr", "type", "object",
        "super", "input", "breakpoint", "memoryview", "bytes",
        "bytearray", "help", "exit", "quit", "classmethod",
        "staticmethod", "property", "__import__", "importlib",
    }
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _fail("脚本禁止导入模块")
            return
        if isinstance(node, (ast.ClassDef, ast.AsyncFunctionDef,
                             ast.Await, ast.AsyncFor, ast.AsyncWith)):
            _fail("脚本禁止类 / 异步语法")
            return
        if isinstance(node, ast.With):
            _fail("脚本禁止文件 / 上下文管理器操作")
            return
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            _fail("脚本禁止 global / nonlocal")
            return
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or node.attr not in safe_attrs:
                _fail("脚本禁止访问属性：." + node.attr)
                return
        if isinstance(node, ast.Name):
            if node.id.startswith("__") or node.id in forbidden:
                _fail("脚本禁止使用名称：" + node.id)
                return
    try:
        import resource
        limit = 512 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except Exception:
        pass
    builtins = {
        "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict,
        "enumerate": enumerate, "filter": filter, "float": float,
        "int": int, "len": len, "list": list, "map": map, "max": max,
        "min": min, "range": range, "reversed": reversed, "round": round,
        "set": set, "sorted": sorted, "str": str, "sum": sum,
        "tuple": tuple, "zip": zip, "True": True, "False": False,
        "None": None, "isnan": _isnan, "contains": _contains,
        "get": _get,
    }
    env = {"__builtins__": builtins, "__name__": "screener_script"}
    try:
        exec(compile(tree, "<screener_script>", "exec"), env)
    except Exception as error:
        _fail("脚本执行失败：" + type(error).__name__ + ": " + str(error))
        return
    fn = env.get("screen")
    if not callable(fn):
        fn = env.get("SCREEN")
    if not callable(fn):
        _fail("脚本需要定义 screen(m) 函数或 SCREEN = \"公式\"")
        return
    aliases = [(str(alias), str(key))
               for alias, key in (payload.get("aliases") or [])]
    matched = []
    try:
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            data = dict(row)
            for alias, key in aliases:
                if alias not in data and key in data:
                    data[alias] = data[key]
            if fn(data):
                matched.append(index)
    except Exception as error:
        _fail(type(error).__name__ + ": " + str(error))
        return
    _out({"ok": True, "matched": matched})


main()
'''


def execute_script(rows: list[dict[str, Any]], script: str,
                   timeout: float | None = None) -> list[int]:
    """在隔离子进程中执行 `screen(m)`；返回命中行下标 ✓

    * `SCREEN = "公式"` 形式复用安全公式解析器；
    * `screen(m)` 形式使用 `python -I` 子进程 + 受限 builtins + AST 白名单，
      父进程超时后 kill 子进程（POSIX 额外限制地址空间 512MB）。
    """
    info = validate_script(script)
    if info['kind'] == 'formula':
        matcher = compile_formula(str(info.get('formula') or ''))
        return [index for index, row in enumerate(rows)
                if isinstance(row, dict) and matcher(row)]
    try:
        limit = float(timeout if timeout is not None
                      else SCRIPT_DEFAULT_TIMEOUT)
    except (TypeError, ValueError):
        limit = SCRIPT_DEFAULT_TIMEOUT
    if not math.isfinite(limit) or limit <= 0:
        limit = SCRIPT_DEFAULT_TIMEOUT
    limit = max(0.05, min(SCRIPT_MAX_TIMEOUT, limit))
    payload = json.dumps({
        'script': str(script or ''),
        'rows': list(rows or []),
        'aliases': [[alias, key] for alias, key in ALIASES.items()],
    }, ensure_ascii=True, default=str)
    kwargs: dict[str, Any] = {}
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(
            subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        proc = subprocess.Popen(
            [sys.executable, '-I', '-X', 'utf8', '-c', _SCRIPT_RUNNER],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding='utf-8',
            errors='replace', **kwargs)
    except OSError as error:
        raise ValueError(f'无法启动脚本隔离进程：{error}') from None
    try:
        out, err = proc.communicate(payload, timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except Exception:                                        # noqa: BLE001
            ...
        try:
            proc.communicate(timeout=1.0)
        except Exception:                                        # noqa: BLE001
            ...
        raise ValueError(
            f'脚本执行超时（>{limit:g} 秒），已终止') from None
    if proc.returncode != 0:
        detail = ''
        if err:
            lines = [line for line in str(err).strip().splitlines()
                     if line.strip()]
            detail = lines[-1] if lines else ''
        raise ValueError(
            f'脚本隔离进程异常退出：{detail or proc.returncode}')
    try:
        data = json.loads(out or '{}')
    except Exception:                                            # noqa: BLE001
        raise ValueError('脚本隔离进程返回了无法解析的结果') from None
    if not isinstance(data, dict) or not data.get('ok'):
        message = (str(data.get('error')) if isinstance(data, dict)
                   else '脚本执行失败')
        raise ValueError(message or '脚本执行失败')
    matched: list[int] = []
    for value in (data.get('matched') or []):
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if 0 <= number < len(rows):
            matched.append(number)
    return matched


def _history_bars(field: str) -> int:
    match = _HISTORY_RE.match(str(field or ''))
    if not match:
        return 0
    kind, value = match.group(1), int(match.group(2))
    if value <= 0:
        return 0
    if kind == 'ma':
        return value
    if kind == 'ret':
        return value + 1
    if kind == 'vol_ratio':
        return value + 1
    if kind == 'rsi':
        return value + 2
    return 0


def history_fields_needed(spec: dict[str, Any]) -> set[str]:
    mode = spec.get('mode')
    if mode == 'formula':
        needed = {key for key in formula_variables(str(spec.get('formula') or ''))
                  if key in HISTORY_FIELD_KEYS}
    elif mode == 'script':
        formula = str(spec.get('formula') or '')
        needed = ({key for key in _script_variables(
            str(spec.get('script') or ''))
            if key in HISTORY_FIELD_KEYS}
            | {key for key in formula_variables(formula)
               if key in HISTORY_FIELD_KEYS})
    else:
        needed = {str(item.get('field')) for item in (spec.get('conditions') or [])
                  if str(item.get('field')) in HISTORY_FIELD_KEYS}
    sort_raw = spec.get('sort')
    sort_field = (str(sort_raw.get('field') or '')
                  if isinstance(sort_raw, dict) else str(sort_raw or ''))
    if sort_field in HISTORY_FIELD_KEYS:
        needed.add(sort_field)
    for key in (spec.get('columns') or []):
        if str(key) in HISTORY_FIELD_KEYS:
            needed.add(str(key))
    return needed


def history_requirements(spec: dict[str, Any]) -> dict[str, Any]:
    fields = history_fields_needed(spec)
    lookback = max((_history_bars(field) for field in fields), default=0)
    return {'fields': sorted(fields), 'lookback': int(lookback)}


def compute_history_fields(frame: Any,
                           fields: set[str] | list[str]) -> dict[str, Any]:
    """历史 K 线 DataFrame / 行列表 → 所需历史字段（缺失为 None）✓"""
    needed = {str(item) for item in (fields or [])}
    if not needed or frame is None:
        return {}
    try:
        import pandas as pd
    except Exception:                                            # noqa: BLE001
        return {}
    try:
        if isinstance(frame, dict):
            frame = pd.DataFrame(frame)
        elif isinstance(frame, (list, tuple)):
            frame = pd.DataFrame(list(frame))
    except Exception:                                            # noqa: BLE001
        return {}
    if not hasattr(frame, 'columns') or len(frame) == 0:
        return {}
    if 'close' not in frame.columns:
        return {}
    close = pd.to_numeric(frame['close'], errors='coerce').dropna()
    volume = None
    if 'volume' in frame.columns:
        raw_volume = pd.to_numeric(frame['volume'], errors='coerce')
        if len(raw_volume) == len(frame):
            volume = raw_volume.reindex(close.index)
    out: dict[str, Any] = {key: None for key in needed}
    for field in needed:
        match = _HISTORY_RE.match(field)
        if not match:
            continue
        kind, value = match.group(1), int(match.group(2))
        if value <= 0:
            continue
        if kind == 'ma':
            if len(close) >= value:
                number = float(close.iloc[-value:].mean())
                out[field] = round(number, 6) if math.isfinite(number) else None
        elif kind == 'ret':
            if len(close) > value:
                base = float(close.iloc[-1 - value])
                last = float(close.iloc[-1])
                if base:
                    out[field] = round((last / base - 1.0) * 100.0, 6)
        elif kind == 'vol_ratio':
            if volume is not None and len(volume) > value:
                past = volume.iloc[-1 - value:-1]
                mean = float(past.mean()) if len(past) >= value else float('nan')
                last = float(volume.iloc[-1])
                if math.isfinite(mean) and mean > 0 and math.isfinite(last):
                    out[field] = round(last / mean, 6)
        elif kind == 'rsi' and len(close) > value:
            delta = close.diff().dropna()
            recent = delta.iloc[-value:]
            gain = recent.clip(lower=0).mean()
            loss = (-recent.clip(upper=0)).mean()
            if math.isfinite(float(gain)) and math.isfinite(float(loss)):
                if float(loss) == 0:
                    out[field] = 100.0 if float(gain) > 0 else 50.0
                else:
                    rs = float(gain) / float(loss)
                    out[field] = round(100.0 - 100.0 / (1.0 + rs), 6)
    return out


# ---------------------------------------------------------------- 规格 / 条件
def exchange_catalog() -> list[dict[str, str]]:
    """交易所下拉（期货 / 股票 / 加密合并去重）✓"""
    out: list[dict[str, str]] = [{'key': '', 'label': '全部交易所'}]
    seen: set[str] = set()
    try:
        from . import symbols as _symbols
    except Exception:                                            # noqa: BLE001
        return out
    groups: list[Any] = []
    for rows in _symbols.DEFAULT_EXCHANGES.values():
        groups.append(list(rows))
    for table in _symbols.CATEGORY_EXCHANGES.values():
        for rows in table.values():
            groups.append(list(rows))
    for rows in groups:
        for item in rows or []:
            exchange, label = item[0], item[1]
            key = str(exchange or '').upper()
            if not key or key in seen:
                continue
            seen.add(key)
            out.append({'key': key, 'label': str(label or key)})
    return out


def normalize_spec(payload: dict[str, Any] | None) -> dict[str, Any]:
    """校验并归一化筛选规格（未知字段 / 运算符 / 公式直接报错）✓"""
    raw = dict(payload or {})
    mode = str(raw.get('mode') or 'conditions').strip().lower()
    if mode not in ('conditions', 'formula', 'script'):
        raise ValueError(
            f'未知模式：{mode!r}（可选：conditions / formula / script）')
    formula = str(raw.get('formula') or '').strip()
    script = ''
    script_kind = ''
    if mode == 'formula':
        if not formula:
            raise ValueError('公式模式需要 formula')
        compile_formula(formula)
    elif mode == 'script':
        script = str(raw.get('script') or '').strip()
        if not script:
            raise ValueError('脚本模式需要 script')
        info = validate_script(script)
        script_kind = str(info.get('kind') or 'screen')
        formula = (str(info.get('formula') or '')
                   if script_kind == 'formula' else '')
    else:
        formula = ''
    universe = str(raw.get('universe') or 'all').strip().lower()
    if universe not in {item['key'] for item in UNIVERSES}:
        raise ValueError(
            f'未知范围：{universe!r}（可选：'
            f'{", ".join(item["key"] for item in UNIVERSES)}）')
    match = 'or' if str(raw.get('match') or '').strip().lower() in (
        'or', 'any') else 'and'

    conditions: list[dict[str, Any]] = []
    if mode == 'conditions':
        raw_conditions = raw.get('conditions')
        if raw_conditions is None:
            raw_conditions = DEFAULT_SPEC['conditions']
        if not isinstance(raw_conditions, list):
            raise TypeError('conditions 必须是列表')
        for item in raw_conditions:
            if not isinstance(item, dict):
                continue
            field = str(item.get('field') or '').strip()
            if not field:
                continue
            meta = FIELD_MAP.get(field)
            if meta is None:
                raise ValueError(f'未知筛选字段：{field!r}')
            op = str(item.get('op') or item.get('operator')
                     or '').strip().lower()
            op = _OP_ALIASES.get(op, op)
            op_meta = OPERATOR_MAP.get(op)
            if op_meta is None:
                raise ValueError(f'未知运算符：{op!r}')
            ftype = str(meta.get('type') or 'number')
            if ftype not in op_meta['types']:
                raise ValueError(
                    f'{meta["label"]}（{field}）不支持 {op_meta["label"]}')
            value: Any = item.get('value')
            value2: Any = item.get('value2')
            if ftype == 'number':
                number = _num_value(value)
                if number is None:
                    raise ValueError(f'{meta["label"]} 的条件值需要数字')
                value = number
                if op == 'between':
                    number2 = _num_value(value2)
                    if number2 is None:
                        raise ValueError(f'{meta["label"]} 的区间上限需要数字')
                    if number2 < number:
                        number, number2 = number2, number
                    value2 = number2
                else:
                    value2 = None
            else:
                value = str(value if value is not None else '').strip()
                if op == 'between':
                    raise ValueError(f'{meta["label"]} 不支持区间')
                value2 = None
            condition = {'field': field, 'op': op, 'value': value}
            if op == 'between':
                condition['value2'] = value2
            conditions.append(condition)

    sort_raw = raw.get('sort')
    sort_field = 'chg_pct'
    sort_desc = True
    if isinstance(sort_raw, dict):
        sort_field = str(sort_raw.get('field') or sort_field)
        sort_desc = _flag(sort_raw.get('desc'), True)
    elif isinstance(sort_raw, str) and sort_raw.strip():
        sort_field = sort_raw.strip()
        sort_desc = _flag(raw.get('desc'), True)
    if sort_field not in FIELD_MAP:
        sort_field = 'chg_pct'

    try:
        limit = int(raw.get('limit') or 200)
    except (TypeError, ValueError):
        limit = 200
    limit = max(1, min(2000, limit))
    try:
        cycle = int(raw.get('cycle') or 60)
    except (TypeError, ValueError):
        cycle = 60
    cycle = max(1, min(86400, cycle))
    try:
        script_timeout = float(
            raw.get('script_timeout') or SCRIPT_DEFAULT_TIMEOUT)
    except (TypeError, ValueError):
        script_timeout = SCRIPT_DEFAULT_TIMEOUT
    if not math.isfinite(script_timeout):
        script_timeout = SCRIPT_DEFAULT_TIMEOUT
    script_timeout = max(SCRIPT_MIN_TIMEOUT,
                         min(SCRIPT_MAX_TIMEOUT, script_timeout))
    columns_raw = raw.get('columns')
    columns: list[str] = []
    if isinstance(columns_raw, list):
        for item in columns_raw:
            key = str(item or '').strip()
            if not key:
                continue
            if key not in FIELD_MAP:
                raise ValueError(f'未知结果列字段：{key!r}')
            if key not in columns:
                columns.append(key)
    elif columns_raw not in (None, ''):
        raise ValueError('columns 必须是字段列表')
    if columns and 'symbol' not in columns:
        columns.insert(0, 'symbol')
    exchange = str(raw.get('exchange') or '').strip().upper()
    return {
        'mode': mode,
        'formula': formula,
        'script': script,
        'script_kind': script_kind,
        'script_timeout': float(script_timeout),
        'columns': columns,
        'universe': universe,
        'exchange': exchange,
        'match': match,
        'conditions': conditions,
        'sort': {'field': sort_field, 'desc': bool(sort_desc)},
        'limit': limit,
        'cycle': cycle,
    }


def _flag(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def enrich_row(row: dict[str, Any]) -> dict[str, Any]:
    """保留筛选字段 + 派生振幅（%）；缺失字段保持 None ✓"""
    out: dict[str, Any] = {}
    for key in FIELD_KEYS:
        if key == 'amplitude':
            continue
        out[key] = row.get(key)
    out['symbol'] = str(row.get('symbol') or '')
    out['name'] = str(row.get('name') or '')
    out['quote_time'] = str(row.get('quote_time') or '')
    base = (_num_value(row.get('pre_settlement'))
            or _num_value(row.get('pre_close')))
    high = _num_value(row.get('high'))
    low = _num_value(row.get('low'))
    out['amplitude'] = (
        round((high - low) / base * 100.0, 4)
        if high is not None and low is not None and base else None)
    return out


def _match_one(row: dict[str, Any], condition: dict[str, Any]) -> bool:
    field = condition['field']
    op = condition['op']
    meta = FIELD_MAP[field]
    if meta['type'] == 'number':
        value = _num_value(row.get(field))
        if value is None:
            return False
        target = float(condition['value'])
        if op == 'between':
            return float(condition['value2']) >= value >= target
        if op == 'gt':
            return value > target
        if op == 'gte':
            return value >= target
        if op == 'lt':
            return value < target
        if op == 'lte':
            return value <= target
        if op == 'eq':
            return value == target
        if op == 'ne':
            return value != target
        return False
    text = str(row.get(field) or '').strip().lower()
    target_text = str(condition.get('value') or '').strip().lower()
    if op == 'contains':
        return target_text in text
    if op == 'eq':
        return text == target_text
    if op == 'ne':
        return text != target_text
    return False


def _match_row(row: dict[str, Any], conditions: list[dict[str, Any]],
               match: str) -> bool:
    if not conditions:
        return True
    results = [_match_one(row, condition) for condition in conditions]
    return any(results) if match == 'or' else all(results)


def matcher_for(spec: dict[str, Any]) -> Callable[[dict[str, Any]], bool]:
    mode = spec.get('mode')
    if mode == 'formula':
        return compile_formula(str(spec.get('formula') or ''))
    if mode == 'script':
        if spec.get('script_kind') == 'formula':
            formula = str(spec.get('formula') or '')
            if not formula:
                formula = str(validate_script(
                    str(spec.get('script') or '')).get('formula') or '')
            return compile_formula(formula)
        raise ValueError('脚本模式需要在 run_screen 中批量隔离执行')
    conditions = list(spec.get('conditions') or [])
    match = str(spec.get('match') or 'and')
    return lambda row: _match_row(row, conditions, match)


def _sort_rows(rows: list[dict[str, Any]], spec: dict[str, Any]
               ) -> list[dict[str, Any]]:
    sort = spec.get('sort') or {}
    field = str(sort.get('field') or 'chg_pct')
    desc = bool(sort.get('desc', True))
    meta = FIELD_MAP.get(field) or FIELD_MAP['chg_pct']
    present: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for row in rows:
        value = row.get(field)
        if meta['type'] == 'number':
            if _num_value(value) is None:
                missing.append(row)
            else:
                present.append(row)
        elif not str(value or '').strip():
            missing.append(row)
        else:
            present.append(row)
    if meta['type'] == 'number':
        present.sort(key=lambda row: (
            float(_num_value(row.get(field)) or 0.0),
            str(row.get('symbol') or '')), reverse=desc)
    else:
        present.sort(key=lambda row: (
            str(row.get(field) or '').lower(),
            str(row.get('symbol') or '')), reverse=desc)
    missing.sort(key=lambda row: str(row.get('symbol') or ''))
    return present + missing


def _result_fields(spec: dict[str, Any]) -> list[dict[str, Any]]:
    columns = spec.get('columns')
    if isinstance(columns, list) and columns:
        selected: list[dict[str, Any]] = []
        seen: set[str] = set()
        for key in ['symbol', *[str(item) for item in columns]]:
            meta = FIELD_MAP.get(key)
            if meta is None or key in seen:
                continue
            selected.append(meta)
            seen.add(key)
        if selected:
            return selected
    used = history_fields_needed(spec)
    fields = list(QUOTE_FIELDS)
    fields.extend(item for item in HISTORY_FIELDS
                  if str(item['key']) in used)
    return fields


def run_screen(rows: list[dict[str, Any]],
               payload: dict[str, Any] | None = None, *,
               spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """对候选行执行条件 / 公式筛选 + 排序 + 截断 ✓"""
    current = normalize_spec(payload) if spec is None else dict(spec)
    prepared = [enrich_row(row) for row in (rows or [])
                if isinstance(row, dict)
                and str(row.get('symbol') or '').strip()]
    if current.get('mode') == 'script':
        if current.get('script_kind') == 'formula':
            matcher = matcher_for(current)
            matched = [row for row in prepared if matcher(row)]
        else:
            indices = execute_script(
                prepared, str(current.get('script') or ''),
                timeout=float(current.get('script_timeout')
                              or SCRIPT_DEFAULT_TIMEOUT))
            matched = [prepared[index] for index in indices
                       if 0 <= index < len(prepared)]
    else:
        matcher = matcher_for(current)
        matched = [row for row in prepared if matcher(row)]
    ordered = _sort_rows(matched, current)
    limited = ordered[:int(current['limit'])]
    fields = _result_fields(current)
    keys = [str(item['key']) for item in fields]
    out_rows = [{key: row.get(key) for key in keys} for row in limited]
    return {
        'rows': out_rows,
        'n_total': len(prepared),
        'n_matched': len(matched),
        'n_returned': len(out_rows),
        'limit': current['limit'],
        'spec': current,
        'fields': fields,
        'generated_at': int(time.time()),
        'warnings': [],
    }


# ---------------------------------------------------------------- 预设 / CSV
def _preset_path() -> Path:
    from . import user_prefs as _prefs
    base = Path(_prefs.PREFS_FILE).expanduser()
    return base.parent / 'screener_presets.json'


def list_presets() -> list[dict[str, Any]]:
    path = _preset_path()
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(raw, dict):
        raw = raw.get('items') or []
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        preset_id = str(item.get('id') or '').strip()
        name = str(item.get('name') or '').strip()
        if not preset_id or not name:
            continue
        spec_raw = item.get('spec') if isinstance(item.get('spec'), dict) else {}
        try:
            spec = normalize_spec(spec_raw)
        except (ValueError, TypeError):
            spec = spec_raw
        out.append({
            'id': preset_id,
            'name': name,
            'spec': spec,
            'updated_at': str(item.get('updated_at') or ''),
        })
    return out


def _write_presets(items: list[dict[str, Any]]) -> None:
    path = _preset_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(items, ensure_ascii=False, indent=2),
                    encoding='utf-8')
    os.replace(temp, path)


def save_preset(payload: dict[str, Any] | None) -> dict[str, Any]:
    raw = dict(payload or {})
    name = str(raw.get('name') or '').strip() or '筛选预设'
    spec_input = raw.get('spec') if isinstance(raw.get('spec'), dict) else {}
    spec = normalize_spec(spec_input)
    preset_id = str(raw.get('id') or '').strip()
    with _PRESET_LOCK:
        items = list_presets()
        if not preset_id:
            existing = next((item for item in items
                             if item.get('name') == name), None)
            preset_id = (str(existing.get('id'))
                         if existing else f'preset-{uuid.uuid4().hex[:8]}')
        item = {
            'id': preset_id,
            'name': name,
            'spec': spec,
            'updated_at': datetime.now(timezone.utc).isoformat(
                timespec='seconds'),
        }
        items = [entry for entry in items
                 if str(entry.get('id')) != preset_id]
        items.insert(0, item)
        _write_presets(items)
    return {'item': item, 'items': items}


def delete_preset(payload: dict[str, Any] | None) -> dict[str, Any]:
    raw = dict(payload or {})
    preset_id = str(raw.get('id') or '').strip()
    if not preset_id:
        raise ValueError('删除预设需要 id')
    with _PRESET_LOCK:
        items = list_presets()
        kept = [item for item in items
                if str(item.get('id')) != preset_id]
        removed = len(kept) != len(items)
        if removed:
            _write_presets(kept)
        return {'deleted': preset_id if removed else '', 'items': kept}


def csv_text(result: dict[str, Any],
             fields: list[str] | None = None) -> str:
    keys = [str(key) for key in (fields or []) if str(key) in FIELD_MAP]
    if not keys:
        keys = [str(item['key']) for item in QUOTE_FIELDS]
    labels = {str(item['key']): str(item['label']) for item in FIELDS}
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow([labels.get(key, key) for key in keys])
    for row in (result.get('rows') or []):
        if not isinstance(row, dict):
            continue
        writer.writerow([
            '' if row.get(key) is None else row.get(key)
            for key in keys
        ])
    return buffer.getvalue()


def catalog() -> dict[str, Any]:
    return {
        'fields': FIELDS,
        'operators': OPERATORS,
        'universes': UNIVERSES,
        'exchanges': exchange_catalog(),
        'presets': list_presets(),
        'history_fields': sorted(HISTORY_FIELD_KEYS),
        'field_groups': [
            {'key': 'quote', 'label': '报价字段',
             'fields': [str(item['key']) for item in QUOTE_FIELDS]},
            {'key': 'history', 'label': '历史字段',
             'fields': [str(item['key']) for item in HISTORY_FIELDS]},
        ],
        'default_columns': [str(item['key']) for item in QUOTE_FIELDS],
        'script_timeout': SCRIPT_DEFAULT_TIMEOUT,
        'script_examples': {
            'screen': ('def screen(m):\n'
                       '    return (m.get("chg_pct") or 0) > 0 '
                       'and (m.get("volume") or 0) > 1e6'),
            'formula': 'SCREEN = "chg_pct > 0 and volume > 1e6"',
        },
        'defaults': DEFAULT_SPEC,
    }
