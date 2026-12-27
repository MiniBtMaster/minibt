"""轻量研究 Notebook（`minibt.desk.notebook`）

不追求完整 Jupyter 内核，只做 desk 研究闭环需要的最小集合：

* 保存 notebook / cell（代码 + 输出）到 ``<root>/notebooks/<id>.json``；
* 单元格在**独立子进程**中执行（超时强制终止 + 受限 builtins + AST 白名单），
  预导入 ``pd / np / math / json`` 与 ``minibt.lab`` 研究 SDK；
* 单元格可绑定某条台账 run / 快照，通过 ``run`` / ``params`` 注入参数与指标；
* 一键把单元格代码抽取为个人指标 / 个人策略（复用 `personal.write_file` 预检）。

示例单元格::

    result = close.pct_change(20).tail(5)
    print('last signal', result.iloc[-1])
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

__all__ = [
    'notebook_dir', 'list_notebooks', 'load_notebook', 'save_notebook',
    'delete_notebook', 'bind_notebook', 'resolve_run_context',
    'execute_cell', 'extract_cell', 'validate_cell_source',
]

DEFAULT_TIMEOUT = 8.0
MIN_TIMEOUT = 0.2
MAX_TIMEOUT = 60.0
MAX_CODE_LENGTH = 30000
FRAME_ROW_LIMIT = 2500


# ---------------------------------------------------------------------------
# 存储
# ---------------------------------------------------------------------------
def notebook_dir(root: Any) -> Path:
    return Path(root) / 'notebooks'


def _safe_id(value: str) -> str:
    text = re.sub(r'[^0-9A-Za-z_\-]+', '_', str(value or '').strip())
    return text.strip('_')[:80]


def _path_for(root: Any, notebook_id: str) -> Path:
    key = _safe_id(notebook_id)
    if not key:
        raise ValueError('notebook id 不合法')
    return notebook_dir(root) / f'{key}.json'


def _summary(record: dict) -> dict:
    cells = record.get('cells') if isinstance(record.get('cells'), list) else []
    return {
        'id': record.get('id') or '',
        'name': record.get('name') or record.get('id') or 'notebook',
        'description': record.get('description') or '',
        'created_at': record.get('created_at') or '',
        'updated_at': record.get('updated_at') or '',
        'bound_run_id': record.get('bound_run_id') or '',
        'bound_version_id': record.get('bound_version_id') or '',
        'n_cells': len(cells),
        'tags': list(record.get('tags') or []),
    }


def list_notebooks(root: Any) -> list[dict]:
    folder = notebook_dir(root)
    if not folder.is_dir():
        return []
    items = []
    for path in sorted(folder.glob('*.json')):
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(record, dict):
            items.append(_summary(record))
    items.sort(key=lambda item: str(item.get('updated_at') or ''), reverse=True)
    return items


def _normalize_cells(raw: Any) -> list[dict]:
    cells = []
    seen = set()
    for index, item in enumerate(list(raw or [])):
        if not isinstance(item, dict):
            item = {'source': str(item)}
        cell_id = str(item.get('id') or '').strip() or uuid.uuid4().hex[:10]
        while cell_id in seen:
            cell_id = uuid.uuid4().hex[:10]
        seen.add(cell_id)
        cells.append({
            'id': cell_id,
            'source': str(item.get('source') or ''),
            'output': item.get('output') if item.get('output') is not None
            else None,
            'bound_run_id': str(item.get('bound_run_id') or ''),
            'created_at': str(item.get('created_at') or ''),
            'updated_at': str(item.get('updated_at') or ''),
            'kind': str(item.get('kind') or 'code'),
        })
    return cells


def load_notebook(root: Any, notebook_id: str) -> dict:
    path = _path_for(root, notebook_id)
    if not path.is_file():
        raise ValueError(f'找不到 notebook：{notebook_id}')
    try:
        record = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f'notebook 无法读取：{error}') from error
    if not isinstance(record, dict):
        raise ValueError('notebook 文件格式错误')
    record.setdefault('id', path.stem)
    record['cells'] = _normalize_cells(record.get('cells'))
    return record


def save_notebook(root: Any, payload: dict) -> dict:
    raw = dict(payload or {})
    notebook_id = _safe_id(str(raw.get('id') or ''))
    existing: dict = {}
    if notebook_id:
        path = _path_for(root, notebook_id)
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding='utf-8'))
                if isinstance(loaded, dict):
                    existing = loaded
            except (OSError, json.JSONDecodeError):
                existing = {}
    else:
        notebook_id = f'nb_{uuid.uuid4().hex[:10]}'
        path = _path_for(root, notebook_id)
    now = time.strftime('%Y-%m-%dT%H:%M:%S')
    name = str(raw.get('name') or existing.get('name') or 'notebook')
    cells = _normalize_cells(
        raw.get('cells') if 'cells' in raw else existing.get('cells'))
    for cell in cells:
        if not cell['created_at']:
            cell['created_at'] = now
        if raw.get('touch_cells') or not cell['updated_at']:
            cell['updated_at'] = now
    record = {
        'id': notebook_id,
        'name': name,
        'description': str(raw.get('description')
                           or existing.get('description') or ''),
        'created_at': str(existing.get('created_at') or now),
        'updated_at': now,
        'bound_run_id': str(raw.get('bound_run_id')
                            if raw.get('bound_run_id') is not None
                            else existing.get('bound_run_id') or ''),
        'bound_version_id': str(
            raw.get('bound_version_id') or raw.get('version_id')
            or existing.get('bound_version_id') or ''),
        'tags': list(raw.get('tags') or existing.get('tags') or []),
        'cells': cells,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(record, ensure_ascii=False, indent=2,
                               default=str), encoding='utf-8')
    os.replace(temp, path)
    return record


def delete_notebook(root: Any, notebook_id: str) -> dict:
    path = _path_for(root, notebook_id)
    if path.is_file():
        path.unlink()
    return {'deleted': _safe_id(notebook_id), 'items': list_notebooks(root)}


def resolve_run_context(root: Any, run_id: str = '',
                        version_id: str = '') -> dict:
    """台账 run / 快照 → 注入 Notebook 的 run 上下文 ✓"""
    if version_id:
        from ..lab.snapshots import SnapshotStore

        record = SnapshotStore(root).get(version_id)
        if record is None:
            raise ValueError(f'找不到快照 {version_id}')
        spec = record.get('spec') if isinstance(record.get('spec'), dict) \
            else None
        return {
            'run_id': str(record.get('source_run_id') or ''),
            'version_id': str(record.get('version_id') or version_id),
            'name': str(record.get('name') or ''),
            'mode': str(record.get('kind') or 'snapshot'),
            'params': record.get('params') or {},
            'metrics': record.get('metrics') or {},
            'tags': list(record.get('tags') or []),
            'spec': spec,
            'bindings': (spec or {}).get('instruments')
            if isinstance(spec, dict) else {},
        }
    if not run_id:
        return {}
    from ..lab.ledger import Ledger

    record = Ledger(root).get(run_id)
    if record is None:
        raise ValueError(f'找不到实验 {run_id}')
    return {
        'run_id': record.run_id,
        'version_id': '',
        'name': record.strategy,
        'mode': ' | '.join(record.tags or []) or record.stage,
        'stage': record.stage,
        'params': record.params,
        'metrics': record.metrics,
        'tags': list(record.tags),
        'data': list(record.data),
        'artifacts': list(record.artifacts),
        'bindings': {
            str(item.get('name') or index): item.get('source')
            or item.get('path') or ''
            for index, item in enumerate(record.data)
            if isinstance(item, dict)
        },
    }


def bind_notebook(root: Any, payload: dict) -> dict:
    notebook_id = str(payload.get('id') or payload.get('notebook_id') or '')
    if not notebook_id:
        raise ValueError('bind 需要 notebook id')
    notebook = load_notebook(root, notebook_id)
    run_id = str(payload.get('run_id') or '')
    version_id = str(payload.get('version_id')
                     or payload.get('snapshot_id') or '')
    context = resolve_run_context(root, run_id=run_id,
                                  version_id=version_id)
    notebook['bound_run_id'] = run_id or context.get('run_id') or ''
    notebook['bound_version_id'] = version_id or ''
    notebook = save_notebook(root, notebook)
    return {'notebook': notebook, 'run': context,
            'items': list_notebooks(root)}


# ---------------------------------------------------------------------------
# 单元格执行（子进程隔离 + 超时 + 受限 builtins / AST）
# ---------------------------------------------------------------------------
def validate_cell_source(code: str) -> dict:
    text = str(code or '')
    if not text.strip():
        return {'ok': False, 'error': '单元格代码为空'}
    if len(text) > MAX_CODE_LENGTH:
        return {'ok': False,
                'error': f'单元格代码太长（最多 {MAX_CODE_LENGTH} 字符）'}
    try:
        ast.parse(text)
    except SyntaxError as error:
        return {'ok': False, 'error': f'语法错误：{error.msg}',
                'line': int(error.lineno or 0)}
    return {'ok': True, 'error': '', 'line': 0}


_RUNNER = r'''
import ast
import contextlib
import io
import json
import math
import sys
import time
import traceback

SAFE_IMPORTS = {
    'pandas', 'numpy', 'math', 'statistics', 'json', 're', 'datetime',
    'itertools', 'collections', 'functools', 'minibt',
}
FORBIDDEN_NAMES = {
    'eval', 'exec', 'compile', 'globals', 'locals', 'vars', 'dir',
    'getattr', 'setattr', 'delattr', 'input', 'breakpoint', 'memoryview',
    'bytearray', 'help', 'exit', 'quit', '__import__', 'importlib',
    'open_system', 'system', 'popen', 'spawn',
}
FORBIDDEN_ATTRS = {
    'read_csv', 'read_table', 'read_excel', 'read_json', 'read_html',
    'read_pickle', 'read_parquet', 'read_feather', 'read_sql',
    'read_clipboard', 'read_fwf', 'read_hdf', 'read_stata', 'read_sas',
    'read_spss', 'read_orc', 'read_xml', 'to_csv', 'to_pickle',
    'to_excel', 'to_json', 'to_parquet', 'to_feather', 'to_sql',
    'to_clipboard', 'to_hdf', 'to_stata', 'to_xml', 'to_orc',
    'savefig', 'tofile', 'system', 'popen', 'spawn', 'fork', 'execv',
    'remove', 'unlink', 'rmdir', 'mkdir', 'makedirs', 'rename',
    'write_text', 'write_bytes', 'read_text', 'read_bytes', 'iterdir',
    'glob', 'rglob',
}


def fail(message):
    sys.stdout.write(json.dumps(
        {'ok': False, 'error': str(message)}, ensure_ascii=False))
    raise SystemExit(0)


def validate(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split('.')[0]
                if root not in SAFE_IMPORTS:
                    fail('单元格禁止导入模块：' + alias.name)
        if isinstance(node, ast.ImportFrom):
            root = (node.module or '').split('.')[0]
            if node.level or root not in SAFE_IMPORTS:
                fail('单元格禁止导入模块：' + str(node.module))
            if any(alias.name == '*' for alias in node.names):
                fail('单元格禁止 import *')
        if isinstance(node, (ast.AsyncFunctionDef, ast.AsyncFor,
                             ast.AsyncWith, ast.Await, ast.Global,
                             ast.Nonlocal)):
            fail('单元格禁止异步 / global / nonlocal 语法')
        if isinstance(node, ast.With):
            fail('单元格禁止文件 / 上下文管理器操作')
        if isinstance(node, ast.Attribute):
            if node.attr.startswith('_') or node.attr in FORBIDDEN_ATTRS:
                fail('单元格禁止访问属性：.' + node.attr)
        if isinstance(node, ast.Name):
            if node.id.startswith('__') or node.id in FORBIDDEN_NAMES:
                fail('单元格禁止使用名称：' + node.id)


def scalar(value):
    try:
        if value is None:
            return None
        try:
            import pandas as pd
            if pd.isna(value):
                return None
        except Exception:
            pass
        if isinstance(value, float) and not math.isfinite(value):
            return None
        if hasattr(value, 'item') and not isinstance(value, (str, bytes)):
            try:
                value = value.item()
            except Exception:
                pass
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        if hasattr(value, 'isoformat'):
            return value.isoformat()
        return str(value)[:200]
    except Exception:
        return str(value)[:200]


def jsonable(value, depth=0, rows=20):
    if depth > 4:
        return str(value)[:300]
    try:
        import pandas as pd
        import numpy as np
    except Exception:
        pd = np = None
    if pd is not None and isinstance(value, pd.DataFrame):
        columns = [str(item) for item in list(value.columns)[:50]]
        preview = []
        for _, row in value.head(rows).iterrows():
            preview.append({str(col): scalar(row[col]) for col in columns})
        return {
            'type': 'dataframe',
            'shape': [int(value.shape[0]), int(value.shape[1])],
            'columns': columns,
            'preview': preview,
        }
    if pd is not None and isinstance(value, pd.Series):
        head = [scalar(item) for item in value.head(rows).tolist()]
        tail = [scalar(item) for item in value.tail(5).tolist()]
        return {
            'type': 'series', 'length': int(len(value)),
            'name': str(value.name) if value.name is not None else '',
            'head': head, 'tail': tail,
        }
    if np is not None and isinstance(value, np.ndarray):
        flat = value.reshape(-1)
        return {
            'type': 'ndarray', 'shape': [int(item) for item in value.shape],
            'head': [scalar(item) for item in flat[:rows].tolist()],
            'tail': [scalar(item) for item in flat[-5:].tolist()],
        }
    if isinstance(value, dict):
        out = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= 50:
                break
            out[str(key)] = jsonable(item, depth + 1, rows)
        return out
    if isinstance(value, (list, tuple, set)):
        out = [jsonable(item, depth + 1, rows)
               for item in list(value)[:50]]
        return out
    return scalar(value)


def assign_last_expression(code):
    tree = ast.parse(code, mode='exec')
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last = tree.body[-1]
        is_print = (
            isinstance(last.value, ast.Call)
            and isinstance(last.value.func, ast.Name)
            and last.value.func.id in ('print', 'display'))
        if not is_print:
            tree.body[-1] = ast.Assign(
                targets=[ast.Name(id='result', ctx=ast.Store())],
                value=last.value)
            ast.fix_missing_locations(tree)
    return tree


def main():
    try:
        payload = json.loads(sys.stdin.read() or '{}')
    except Exception as error:
        fail('输入无法解析：' + str(error))
        return
    code = str(payload.get('code') or '')
    if not code.strip():
        fail('单元格代码为空')
        return
    if len(code) > 30000:
        fail('单元格代码太长（最多 30000 字符）')
        return
    try:
        tree = assign_last_expression(code)
    except SyntaxError as error:
        fail('语法错误：' + str(error))
        return
    validate(tree)
    try:
        import pandas as pd
        import numpy as np
        import math as _math
        import json as _json
    except Exception as error:
        fail('运行环境缺少 pandas / numpy：' + str(error))
        return
    def _display(value):
        print(repr(value))
    safe_builtins = {
        'abs': abs, 'all': all, 'any': any, 'bool': bool, 'dict': dict,
        'enumerate': enumerate, 'filter': filter, 'float': float,
        'int': int, 'isinstance': isinstance, 'issubclass': issubclass,
        'len': len, 'list': list, 'map': map, 'max': max, 'min': min,
        'range': range, 'reversed': reversed, 'round': round, 'set': set,
        'slice': slice, 'sorted': sorted, 'str': str, 'sum': sum,
        'tuple': tuple, 'zip': zip, 'print': print,
        'display': _display,
        'True': True, 'False': False, 'None': None,
        'Exception': Exception, 'ValueError': ValueError,
        'TypeError': TypeError, 'KeyError': KeyError,
        'IndexError': IndexError, 'RuntimeError': RuntimeError,
        'ZeroDivisionError': ZeroDivisionError,
    }
    env = {
        '__builtins__': safe_builtins,
        '__name__': 'notebook_cell',
        'pd': pd, 'np': np, 'math': _math, 'json': _json,
    }
    try:
        import minibt as _minibt
        env['minibt'] = _minibt
    except Exception:
        pass
    try:
        from minibt.lab import (Panel, evaluate_factor, evaluate_signal,
                                time_splits, combine_factor_frames,
                                long_short_portfolio, SnapshotStore, Ledger)
        env.update({
            'Panel': Panel, 'evaluate_factor': evaluate_factor,
            'evaluate_signal': evaluate_signal,
            'time_splits': time_splits,
            'combine_factor_frames': combine_factor_frames,
            'long_short_portfolio': long_short_portfolio,
            'SnapshotStore': SnapshotStore, 'Ledger': Ledger,
        })
    except Exception:
        pass
    try:
        from minibt.lab.allocation import (allocate, method_catalog,
                                           combine_signals)
        env.update({'allocate': allocate, 'method_catalog': method_catalog,
                    'combine_signals': combine_signals})
    except Exception:
        pass
    frame_payload = payload.get('frame') or {}
    if isinstance(frame_payload, dict) and frame_payload.get('records'):
        try:
            columns = frame_payload.get('columns') or None
            frame = pd.DataFrame(frame_payload.get('records'), columns=columns)
            env['frame'] = frame
            env['df'] = frame
            for column in ('open', 'high', 'low', 'close', 'volume'):
                if column in frame.columns:
                    series = frame[column]
                    if column == 'open':
                        env['open_price'] = series
                    env[column] = series
        except Exception:
            pass
    run_context = payload.get('run') or {}
    if isinstance(run_context, dict):
        env['run'] = run_context
        env['params'] = run_context.get('params') or payload.get('params') or {}
        if run_context.get('metrics'):
            env['metrics'] = run_context.get('metrics')
    stdout = io.StringIO()
    stderr = io.StringIO()
    started = time.perf_counter()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(compile(tree, '<notebook_cell>', 'exec'), env)
    except Exception as error:
        tb = traceback.format_exc(limit=6)
        sys.stdout.write(json.dumps({
            'ok': False,
            'error': f'{type(error).__name__}: {error}',
            'traceback': tb,
            'stdout': stdout.getvalue()[-6000:],
            'stderr': stderr.getvalue()[-2000:],
            'duration_ms': round((time.perf_counter() - started) * 1000, 1),
        }, ensure_ascii=False))
        return
    result = env.get('result')
    summary = jsonable(result) if 'result' in env else None
    sys.stdout.write(json.dumps({
        'ok': True,
        'result': summary,
        'has_result': 'result' in env,
        'stdout': stdout.getvalue()[-6000:],
        'stderr': stderr.getvalue()[-2000:],
        'duration_ms': round((time.perf_counter() - started) * 1000, 1),
    }, ensure_ascii=False, default=str))


main()
'''


def _frame_payload(frame: Any, limit: int = FRAME_ROW_LIMIT) -> dict:
    try:
        import pandas as pd
        from ..lab.panel import _to_datetime_index
    except Exception:                                            # noqa: BLE001
        return {}
    if frame is None:
        return {}
    try:
        data = frame
        if not isinstance(data, pd.DataFrame):
            data = pd.DataFrame(data)
        data = _to_datetime_index(data)
        if len(data) > limit:
            data = data.tail(limit)
        records = []
        for _, row in data.iterrows():
            item = {}
            for column in data.columns:
                value = row[column]
                if isinstance(value, float) and not (value == value):
                    item[str(column)] = None
                elif hasattr(value, 'isoformat'):
                    item[str(column)] = value.isoformat()
                elif hasattr(value, 'item'):
                    try:
                        item[str(column)] = value.item()
                    except Exception:                            # noqa: BLE001
                        item[str(column)] = str(value)
                elif isinstance(value, (str, int, float, bool)) \
                        or value is None:
                    item[str(column)] = value
                else:
                    item[str(column)] = str(value)
            records.append(item)
        return {'columns': [str(item) for item in data.columns],
                'records': records}
    except Exception:                                            # noqa: BLE001
        return {}


def execute_cell(code: str, *, timeout: float | None = None,
                 context: dict | None = None,
                 frame: Any = None) -> dict:
    """在隔离子进程中执行一个 cell，返回 stdout / result / error ✓"""
    check = validate_cell_source(code)
    if not check.get('ok'):
        return {'ok': False, 'error': check.get('error') or '代码无效',
                'stdout': '', 'result': None, 'duration_ms': 0.0}
    try:
        limit = float(timeout if timeout is not None else DEFAULT_TIMEOUT)
    except (TypeError, ValueError):
        limit = DEFAULT_TIMEOUT
    if not (limit > 0) or limit != limit:
        limit = DEFAULT_TIMEOUT
    limit = max(MIN_TIMEOUT, min(MAX_TIMEOUT, limit))
    payload = json.dumps({
        'code': str(code or ''),
        'frame': _frame_payload(frame),
        'run': context or {},
    }, ensure_ascii=False, default=str)
    kwargs: dict[str, Any] = {}
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    started = time.perf_counter()
    try:
        proc = subprocess.Popen(
            [sys.executable, '-I', '-X', 'utf8', '-c', _RUNNER],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding='utf-8',
            errors='replace', **kwargs)
    except OSError as error:
        return {'ok': False, 'error': f'无法启动单元格进程：{error}',
                'stdout': '', 'result': None,
                'duration_ms': round((time.perf_counter() - started) * 1000, 1)}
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
        return {
            'ok': False,
            'error': f'单元格执行超时（>{limit:g} 秒），已终止',
            'stdout': '', 'result': None,
            'duration_ms': round((time.perf_counter() - started) * 1000, 1),
        }
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    text = str(out or '').strip()
    if text:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            data.setdefault('duration_ms', elapsed)
            if not data.get('ok'):
                detail = str(err or '').strip()
                if detail and not data.get('traceback'):
                    data['traceback'] = detail[-3000:]
            return data
    if proc.returncode != 0:
        lines = [line for line in str(err or '').strip().splitlines()
                 if line.strip()]
        return {'ok': False,
                'error': lines[-1] if lines else
                f'单元格进程异常退出（exitcode={proc.returncode}）',
                'stdout': text[-4000:], 'result': None,
                'duration_ms': elapsed}
    return {'ok': False, 'error': '单元格返回了无法解析的结果',
            'stdout': text[-4000:], 'result': None,
            'duration_ms': elapsed}


# ---------------------------------------------------------------------------
# 抽取为个人指标 / 个人策略
# ---------------------------------------------------------------------------
def _safe_identifier(name: str, fallback: str = 'NotebookItem') -> str:
    text = re.sub(r'[^0-9A-Za-z_]', '_', str(name or ''))
    if not text or text[0].isdigit():
        text = f'_{text}' if text else fallback
    return text[:80]


def _last_expression_tree(code: str):
    tree = ast.parse(str(code or ''), mode='exec')
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last = tree.body[-1]
        is_print = (
            isinstance(last.value, ast.Call)
            and isinstance(last.value.func, ast.Name)
            and last.value.func.id in ('print', 'display'))
        if not is_print:
            tree.body[-1] = ast.Assign(
                targets=[ast.Name(id='result', ctx=ast.Store())],
                value=last.value)
            ast.fix_missing_locations(tree)
    return tree


def _assign_last_expression(code: str) -> str:
    return ast.unparse(_last_expression_tree(code))


def _indent(text: str, spaces: int = 4) -> str:
    pad = ' ' * spaces
    lines = str(text or '').strip('\n').splitlines()
    return '\n'.join(pad + line if line.strip() else line
                     for line in lines)


def _top_defs(code: str) -> tuple[list[tuple[str, list[str]]], list[str]]:
    tree = ast.parse(str(code or ''), mode='exec')
    classes: list[tuple[str, list[str]]] = []
    functions: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = [str(getattr(base, 'id', getattr(base, 'attr', '')))
                     for base in node.bases]
            classes.append((node.name, bases))
        elif isinstance(node, ast.FunctionDef):
            functions.append(node.name)
    return classes, functions


def _extract_source(kind: str, name: str, code: str,
                    description: str = '') -> str:
    classes, functions = _top_defs(code)
    title = _safe_identifier(os.path.splitext(str(name or ''))[0],
                             'NotebookItem')
    doc = description or 'Notebook cell 抽取'
    if kind == 'indicator':
        if any(any('BtIndicator' in base for base in bases)
               for _cls, bases in classes) or functions:
            header = (
                '# -*- coding: utf-8 -*-\n'
                f'"""{title} — {doc}"""\n'
                'import numpy as np\n'
                'import pandas as pd\n'
                'from minibt import BtIndicator\n\n'
            )
            return header + str(code).strip('\n') + '\n'
        body = _indent(_assign_last_expression(code))
        return (
            '# -*- coding: utf-8 -*-\n'
            f'"""{title} — {doc}"""\n'
            'import numpy as np\n'
            'import pandas as pd\n'
            'from minibt import BtIndicator\n\n\n'
            f'def {title}(frame, **kwargs):\n'
            f'    """{doc}"""\n'
            '    df = frame\n'
            "    close = frame['close'] if 'close' in frame.columns else None\n"
            "    open_price = frame['open'] if 'open' in frame.columns else None\n"
            '    open = open_price\n'
            "    high = frame['high'] if 'high' in frame.columns else None\n"
            "    low = frame['low'] if 'low' in frame.columns else None\n"
            "    volume = frame['volume'] if 'volume' in frame.columns else None\n"
            f'{body}\n'
            '    _ns = locals()\n'
            "    value = _ns.get('result', _ns.get('signal'))\n"
            '    if value is None:\n'
            "        return frame['close'] * 0\n"
            '    return value\n'
        )
    if any(any('Strategy' in base for base in bases)
           for _cls, bases in classes):
        header = (
            '# -*- coding: utf-8 -*-\n'
            f'"""{title} — {doc}"""\n'
            'import numpy as np\n'
            'import pandas as pd\n'
            'from minibt import Strategy\n\n'
        )
        return header + str(code).strip('\n') + '\n'
    body = _indent(_assign_last_expression(code), 8)
    return (
        '# -*- coding: utf-8 -*-\n'
        f'"""{title} — {doc}"""\n'
        'import numpy as np\n'
        'import pandas as pd\n'
        'from minibt import Strategy, IndSeries\n\n\n'
        f'class {title}(Strategy):\n'
        '    """Notebook 抽取的策略（以单元格结果作为多空信号）"""\n\n'
        '    params = dict(size=1)\n\n'
        '    def __init__(self):\n'
        '        self.kline = self.get_kline()\n'
        '        kline = self.kline\n'
        '        columns = {}\n'
        "        for _name in ('open', 'high', 'low', 'close', 'volume'):\n"
        '            if hasattr(kline, _name):\n'
        '                columns[_name] = getattr(kline, _name)\n'
        '        frame = pd.DataFrame(columns)\n'
        '        df = frame\n'
        "        close = frame['close'] if 'close' in frame.columns else None\n"
        "        open_price = frame['open'] if 'open' in frame.columns else None\n"
        '        open = open_price\n'
        "        high = frame['high'] if 'high' in frame.columns else None\n"
        "        low = frame['low'] if 'low' in frame.columns else None\n"
        "        volume = frame['volume'] if 'volume' in frame.columns else None\n"
        f'{body}\n'
        '        _ns = locals()\n'
        "        _value = _ns.get('result', _ns.get('signal'))\n"
        '        try:\n'
        '            if _value is None:\n'
        '                _series = pd.Series(0.0, index=frame.index)\n'
        '            elif isinstance(_value, pd.Series):\n'
        '                _series = _value.reindex(frame.index).fillna(0.0)\n'
        '            else:\n'
        '                _array = np.asarray(_value, dtype=float).reshape(-1)\n'
        '                if len(_array) != len(frame):\n'
        '                    _array = np.resize(_array, len(frame))\n'
        '                _series = pd.Series(_array, index=frame.index)\n'
        "            self.signal_ind = IndSeries(_series, name='signal',"
        '                isplot=True, overlap=False)\n'
        '        except Exception:\n'
        '            self._signal_fallback = _value\n'
        '\n'
        '    def next(self):\n'
        "        signal = getattr(self, 'signal_ind', None)\n"
        '        if signal is None:\n'
        '            return\n'
        '        try:\n'
        "            value = float(getattr(signal, 'new', signal[-1]))\n"
        '        except Exception:\n'
        '            try:\n'
        '                value = float(signal[-1])\n'
        '            except Exception:\n'
        '                return\n'
        '        if value != value:\n'
        '            return\n'
        '        if value > 0 and self.position == 0:\n'
        '            self.buy(size=self.params.size)\n'
        '        elif value < 0 and self.position > 0:\n'
        '            self.sell(size=self.position)\n'
    )


def extract_cell(kind: str, name: str, code: str, *,
                 overwrite: bool = False,
                 description: str = '') -> dict:
    """把 cell 代码保存为个人指标 / 个人策略文件（带保存前预检）✓"""
    from . import personal

    kind = 'strategy' if str(kind or '').lower().startswith('strat') \
        else 'indicator'
    text = str(code or '').strip('\n')
    if not text.strip():
        raise ValueError('单元格代码为空')
    try:
        ast.parse(text)
    except SyntaxError as error:
        raise ValueError(f'单元格语法错误：{error.msg}') from error
    target = personal._safe_file(name, kind)
    if target is None:
        raise ValueError('名称不合法（不能包含路径分隔符）')
    if os.path.exists(target) and not overwrite:
        raise ValueError(f'已存在：{os.path.basename(target)}'
                         '（传 overwrite=True 覆盖）')
    personal.ensure_directories()
    source = _extract_source(kind, str(name), text, description)
    result = personal.write_file(target, source, check=True)
    if not result.get('ok'):
        raise ValueError(str(result.get('error') or '写入失败'))
    return {
        'ok': True,
        'kind': kind,
        'name': os.path.basename(target),
        'path': target,
        'text': source,
    }
