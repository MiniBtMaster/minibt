"""指标 / 策略脚本预检（A5）：AST 静态检查 + 确定性合成 K 线冒烟试算。

参考 TalyxTerminal 的 ``write_indicator``：保存前先做静态检查，再用离线
合成数据快速试算，避免坏脚本进入运行阶段 / 把界面卡死。

设计要点：

* :func:`preflight_source` 纯函数，可测试（默认在守护线程里执行并带超时）；
* :func:`preflight_source_safe` 在独立 worker 子进程里跑（超时会杀掉进程，
  不阻塞主线程）；worker 不可用时退回带超时的进程内线程；
* :func:`preflight_file` 读取文件并按 ``(路径, mtime, 大小, 参数)`` 缓存结果，
  避免「保存 / 加到图表 / 安装包」重复试算；
* 冒烟数据固定随机种子、260 根 OHLCV（含 ``open_interest`` / ``amount``），
  结果可复现。
"""
from __future__ import annotations

import ast
import inspect
import os
import threading
import time
import traceback
import types
from typing import Any, Optional

#: 合成 K 线根数（对齐 Talyx 的 260 根离线冒烟）
DEFAULT_SMOKE_ROWS = 260

#: 单次预检超时（秒）
DEFAULT_TIMEOUT = 8.0

#: 合成数据随机种子（固定 → 可复现）
SMOKE_SEED = 20241220

#: 顶层禁止导入的模块（读写文件系统 / 网络 / 动态执行 / 进程）
FORBIDDEN_MODULES = frozenset({
    'subprocess', 'socket', 'ctypes', 'multiprocessing', 'urllib', 'http',
    'requests', 'ftplib', 'telnetlib', 'smtplib', 'webbrowser', 'pty',
    'pickle', 'marshal', 'importlib', 'builtins',
})

#: 禁止直接调用的内置函数
FORBIDDEN_CALLS = frozenset({
    'eval', 'exec', 'compile', '__import__',
})

#: 警告级调用（不直接拒绝，但提示可能不适合指标 / 策略脚本）
WARN_CALLS = frozenset({'open', 'input'})

#: `os` 下禁止调用的属性（文件 / 进程操作）
FORBIDDEN_OS_ATTRS = frozenset({
    'system', 'popen', 'execv', 'execve', 'execl', 'execle', 'execlp',
    'execlpe', 'execvp', 'execvpe', 'spawnv', 'spawnve', 'spawnl', 'spawnle',
    'spawnlp', 'spawnlpe', 'spawnvp', 'spawnvpe', 'fork', 'forkpty', 'kill',
    'remove', 'unlink', 'rmdir', 'removedirs', 'rename', 'renames', 'replace',
    'startfile', 'chmod', 'chown', 'lchmod', 'lchown', 'symlink', 'link',
    'truncate', 'mknod', 'mkfifo',
})

#: `shutil` 下禁止调用的属性
FORBIDDEN_SHUTIL_ATTRS = frozenset({
    'rmtree', 'move', 'copy', 'copy2', 'copyfile', 'copytree', 'copymode',
    'copystat', 'make_archive', 'unpack_archive', 'disk_usage', 'chown',
})

#: `from os import system` 这类导入直接拒绝
FORBIDDEN_FROM = {
    'os': FORBIDDEN_OS_ATTRS,
    'shutil': FORBIDDEN_SHUTIL_ATTRS,
}

_RESULT_KEYS = (
    'ok', 'stage', 'error', 'line', 'col', 'kind', 'defines', 'warnings',
    'smoke', 'elapsed',
)

_CACHE_LOCK = threading.Lock()
_CACHE: dict[tuple, dict[str, Any]] = {}
_CACHE_MAX = 64

_SAFE_LOCK = threading.Lock()


def _base_result(kind: str = 'auto') -> dict[str, Any]:
    return {
        'ok': False,
        'stage': 'syntax',
        'error': '',
        'line': 0,
        'col': 0,
        'kind': kind,
        'defines': [],
        'warnings': [],
        'smoke': {'ran': False, 'items': 0, 'entries': []},
        'elapsed': 0.0,
    }


def _normalize_kind(kind: Any) -> str:
    text = str(kind or 'auto').strip().lower()
    if text in ('indicator', 'ind', '指标'):
        return 'indicator'
    if text in ('strategy', 'strat', '策略'):
        return 'strategy'
    return 'auto'


def _line_of_error(error: BaseException, filename: str) -> int:
    """从异常 traceback 里找用户脚本里的行号（拿不到返回 0）✓"""
    if isinstance(error, SyntaxError):
        return int(error.lineno or 0)
    target = os.path.abspath(str(filename or ''))
    line = 0
    try:
        for frame in traceback.extract_tb(error.__traceback__):
            candidate = os.path.abspath(str(frame.filename or ''))
            if candidate == target or candidate.endswith(
                    os.path.basename(str(filename or ''))):
                line = int(frame.lineno or 0)
    except Exception:                                            # noqa: BLE001
        ...
    return line


# ---------------------------------------------------------------- 合成数据
def synthetic_frame(rows: int = DEFAULT_SMOKE_ROWS):
    """确定性合成 K 线 DataFrame（260 根，含常见附加列）✓"""
    import numpy as np
    import pandas as pd

    count = max(20, int(rows or DEFAULT_SMOKE_ROWS))
    rng = np.random.default_rng(SMOKE_SEED)
    # 温和的随机游走 + 正弦波动：均线 / 通道 / 摆动指标都能算出值
    steps = rng.normal(0.0, 0.55, count).cumsum()
    wave = np.sin(np.arange(count, dtype=float) / 9.0) * 1.8
    close = 100.0 + steps + wave
    open_ = np.concatenate(([close[0]], close[:-1]))
    spread = np.abs(rng.normal(0.35, 0.18, count))
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    volume = rng.integers(100, 2000, count).astype(float)
    amount = volume * close
    open_interest = 100000.0 + np.arange(count, dtype=float) * 3.0
    start = 1_700_000_000
    stamps = [(start + index * 60) * 1_000_000_000
              for index in range(count)]
    return pd.DataFrame({
        'datetime': stamps,
        'open': open_,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume,
        'amount': amount,
        'open_interest': open_interest,
        'symbol': 'PREFLIGHT.demo',
        'duration': 60,
        'price_tick': 0.01,
        'volume_multiple': 1.0,
    })


# ---------------------------------------------------------------- AST 检查
def _base_name(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _base_name(node.value)
    return ''


def _first_arg_name(node: ast.FunctionDef) -> str:
    args = list(getattr(node.args, 'posonlyargs', []) or []) + list(
        getattr(node.args, 'args', []) or [])
    if not args:
        return ''
    return str(getattr(args[0], 'arg', '') or '')


def _ast_entries(tree: ast.Module) -> dict[str, Any]:
    """AST 层面识别指标 / 策略入口和顶层函数 ✓"""
    defines = []
    indicators = []
    strategies = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = [_base_name(base) for base in node.bases]
            if any('BtIndicator' in name for name in bases):
                defines.append({'kind': 'indicator', 'name': node.name})
                indicators.append({'kind': 'class', 'name': node.name,
                                   'line': int(getattr(node, 'lineno', 0))})
            elif any('Strategy' in name for name in bases):
                defines.append({'kind': 'strategy', 'name': node.name})
                strategies.append({'kind': 'class', 'name': node.name,
                                   'line': int(getattr(node, 'lineno', 0))})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            indicators.append({
                'kind': 'function', 'name': node.name,
                'first': _first_arg_name(node),
                'line': int(getattr(node, 'lineno', 0)),
            })
    return {'defines': defines, 'indicators': indicators,
            'strategies': strategies}


def _check_ast(source: str, filename: str):
    """AST 静态检查 → ``(tree, info, violation)`` ✓"""
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as error:
        return None, None, {
            'error': f'{type(error).__name__}: {error.msg}',
            'line': int(error.lineno or 0),
            'col': int(error.offset or 0),
        }
    except (ValueError, TypeError) as error:
        return None, None, {'error': repr(error), 'line': 0, 'col': 0}

    info = _ast_entries(tree)
    aliases: dict[str, str] = {}
    warnings: list[str] = []
    violation = None

    def _fail(node, message: str) -> None:
        nonlocal violation
        if violation is None:
            violation = {
                'error': message,
                'line': int(getattr(node, 'lineno', 0) or 0),
                'col': int(getattr(node, 'col_offset', 0) or 0),
            }

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                full = str(alias.name or '')
                root = full.split('.')[0]
                local = str(alias.asname or root)
                aliases[local] = full if alias.asname else root
                if root in FORBIDDEN_MODULES:
                    _fail(node, f'禁止导入模块：{full}（指标 / 策略脚本不能'
                                '调用系统、网络或动态执行）')
        elif isinstance(node, ast.ImportFrom):
            module = str(node.module or '')
            root = module.split('.')[0]
            if node.level:
                # 相对导入在个人脚本里通常无法解析；冒烟阶段会给出明确错误
                warnings.append(
                    f'第 {int(getattr(node, "lineno", 0) or 0)} 行：'
                    '使用了相对导入，个人脚本里可能无法加载')
                continue
            if root in FORBIDDEN_MODULES and not (
                    module == 'os' or module == 'shutil'):
                _fail(node, f'禁止导入模块：{module}')
            for alias in node.names:
                name = str(alias.name or '')
                local = str(alias.asname or name)
                full = f'{module}.{name}' if module else name
                aliases[local] = full
                if module in FORBIDDEN_FROM and (
                        name in FORBIDDEN_FROM[module] or name == '*'):
                    _fail(node, f'禁止导入：{full}（危险调用）')
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                name = node.func.id
                full = aliases.get(name, name)
            elif isinstance(node.func, ast.Attribute):
                chain = []
                current = node.func
                while isinstance(current, ast.Attribute):
                    chain.append(current.attr)
                    current = current.value
                if isinstance(current, ast.Name):
                    chain.append(aliases.get(current.id, current.id))
                else:
                    chain.append(str(getattr(current, 'id', '') or ''))
                full = '.'.join(reversed([item for item in chain if item]))
                name = full
            else:
                continue
            root = full.split('.')[0]
            attr = full.rsplit('.', 1)[-1]
            if full in FORBIDDEN_CALLS or name in FORBIDDEN_CALLS:
                _fail(node, f'禁止调用：{full or name}')
            elif full in WARN_CALLS or name in WARN_CALLS:
                warnings.append(
                    f'第 {int(getattr(node, "lineno", 0) or 0)} 行：'
                    f'调用了 {full or name}（指标 / 策略脚本通常不应做 IO）')
            elif root in FORBIDDEN_MODULES:
                _fail(node, f'禁止调用：{full}')
            elif root == 'os' and attr in FORBIDDEN_OS_ATTRS:
                _fail(node, f'禁止调用：{full}')
            elif root == 'shutil' and attr in FORBIDDEN_SHUTIL_ATTRS:
                _fail(node, f'禁止调用：{full}')
            elif full.startswith('__builtins__.'):
                _fail(node, f'禁止调用：{full}')
    return tree, (info, warnings), violation


# ---------------------------------------------------------------- 冒烟执行
def _exec_module(source: str, filename: str):
    """在独立模块对象里执行源码（不写入 sys.modules）✓"""
    module = types.ModuleType(
        f'desk_preflight_{os.getpid()}_{time.time_ns()}')
    module.__file__ = filename
    module.__package__ = ''
    module.__builtins__ = __builtins__
    try:
        code = compile(source, filename, 'exec')
        exec(code, module.__dict__)                             # noqa: S102
    except NameError:
        # 兼容我们自己的老模板：缺 TradingView 依赖导入 → 补上再试一次
        try:
            from . import tv_page as _tv
            fixed = _tv._ensure_tv_import(source, filename)
        except Exception:                                        # noqa: BLE001
            fixed = source
        if fixed and fixed != source:
            retry = types.ModuleType(module.__name__)
            retry.__file__ = filename
            retry.__package__ = ''
            code = compile(fixed, filename, 'exec')
            exec(code, retry.__dict__)                          # noqa: S102
            module = retry
        else:
            raise
    try:
        from ..stop import register_module_stops
        register_module_stops(module)
    except Exception:                                            # noqa: BLE001
        ...
    return module



def _run_function_smoke(name: str, func, frame, module, primary: bool):
    from . import personal as _pi
    np = _np()
    try:
        values = {param['name']: param['default']
                  for param in _pi._params_of(func)}
        result = func(frame.copy(), **values)
    except Exception as error:                                   # noqa: BLE001
        return {
            'entry': f'function:{name}', 'ok': False,
            'primary': primary,
            'error': f'{type(error).__name__}: {error}',
            '_error': error,
        }
    if result is None:
        return {
            'entry': f'function:{name}', 'ok': False, 'primary': primary,
            'error': '指标函数返回了 None（应返回 Series / DataFrame / '
                     'ndarray）',
        }
    try:
        items = _pi._to_items(f'preflight:{name}', name, module, result,
                              frame, np, DEFAULT_SMOKE_ROWS)
    except Exception as error:                                   # noqa: BLE001
        return {
            'entry': f'function:{name}', 'ok': False, 'primary': primary,
            'error': f'线条转换失败：{type(error).__name__}: {error}',
            '_error': error,
        }
    if not items:
        return {
            'entry': f'function:{name}', 'ok': False, 'primary': primary,
            'error': '指标没有产生可绘制的数据（返回为空 / 全是无效值）',
        }
    return {'entry': f'function:{name}', 'ok': True, 'primary': primary,
            'items': len(items)}


def _run_class_smoke(name: str, cls, frame, module, primary: bool):
    from . import personal as _pi
    from . import indicator_catalog as _cat
    np = _np()
    try:
        kline = _cat._kline_of(frame)
        if kline is None:
            return {'entry': f'class:{name}', 'ok': False, 'primary': primary,
                    'error': '无法从合成数据构造 KLine'}
        instance = cls(kline)
        plotinfo = getattr(instance, '_plotinfo', None)
        try:
            _pi._apply_class_watermark(plotinfo, cls)
        except Exception:                                        # noqa: BLE001
            ...
        items = _cat._to_items(
            f'preflight:{name}',
            {'name': name, 'overlap': _pi._class_overlap(cls)},
            instance, _cat._stamps(frame), np, DEFAULT_SMOKE_ROWS,
            frame, plotinfo)
    except Exception as error:                                   # noqa: BLE001
        return {
            'entry': f'class:{name}', 'ok': False, 'primary': primary,
            'error': f'{type(error).__name__}: {error}',
            '_error': error,
        }
    if not items:
        return {'entry': f'class:{name}', 'ok': False, 'primary': primary,
                'error': '指标类没有产生可绘制的数据'}
    return {'entry': f'class:{name}', 'ok': True, 'primary': primary,
            'items': len(items)}


def _run_strategy_smoke(name: str, cls, frame):
    from . import strategy_overlay as _so
    try:
        result = _so.run_overlay(frame, cls, symbol='PREFLIGHT.demo',
                                 cycle=60)
    except Exception as error:                                   # noqa: BLE001
        return {
            'entry': f'strategy:{name}', 'ok': False,
            'error': f'{type(error).__name__}: {error}',
            '_error': error,
        }
    if not result.get('ok'):
        return {
            'entry': f'strategy:{name}', 'ok': False,
            'error': str(result.get('error') or '策略试算失败'),
        }
    return {
        'entry': f'strategy:{name}', 'ok': True,
        'items': len(result.get('items') or []),
    }


def _np():
    import numpy as np
    return np


def _entry_looks_primary(name: str, first: str, stem: str,
                         total: int) -> bool:
    """判断函数是不是「主要指标入口」（非主入口失败只降级为警告）✓"""
    from . import personal as _pi
    lowered_name = str(name or '').lower()
    lowered_stem = str(stem or '').lower()
    if str(first or '').strip().lower() in _pi.FRAME_PARAM_NAMES:
        return True
    if lowered_stem and (lowered_name == lowered_stem
                         or lowered_name.startswith(lowered_stem + '_')
                         or lowered_stem.startswith(lowered_name + '_')):
        return True
    return total <= 1


def _preflight_inner(source: str, filename: str, kind: str, smoke: bool,
                     require_entry: bool) -> dict[str, Any]:
    result = _base_result(kind)
    started = time.perf_counter()
    source = str(source or '')
    filename = str(filename or '<editor>')

    def _finish(ok: bool, stage: str, error: str = '', line: int = 0,
                col: int = 0) -> dict[str, Any]:
        result['ok'] = bool(ok)
        result['stage'] = stage
        result['error'] = str(error or '')
        result['line'] = int(line or 0)
        result['col'] = int(col or 0)
        result['elapsed'] = round(time.perf_counter() - started, 3)
        return result

    tree, parsed, violation = _check_ast(source, filename)
    if violation is not None:
        return _finish(False, 'syntax' if not tree else 'ast',
                       violation.get('error', ''), violation.get('line', 0),
                       violation.get('col', 0))
    info, warnings = parsed
    result['warnings'] = list(warnings)
    result['defines'] = list(info.get('defines') or [])
    indicators = list(info.get('indicators') or [])
    strategies = list(info.get('strategies') or [])

    actual_kind = kind
    if kind == 'auto':
        if strategies:
            actual_kind = 'strategy'
        elif indicators:
            actual_kind = 'indicator'
        else:
            actual_kind = 'indicator'
    result['kind'] = actual_kind

    if actual_kind == 'strategy':
        if not strategies:
            if require_entry:
                return _finish(False, 'ast',
                               '没有找到策略入口：需要 Strategy 子类')
            result['warnings'].append(
                '没有找到策略入口（需要 Strategy 子类）')
            result['smoke']['reason'] = 'no_entry'
            return _finish(True, 'ast')
    else:
        indicator_funcs = [node for node in indicators
                           if node.get('kind') == 'function']
        if not indicator_funcs and not indicators:
            if require_entry:
                return _finish(
                    False, 'ast',
                    '没有找到指标入口：需要函数 func(frame, ...) 或 '
                    'BtIndicator 子类')
            result['warnings'].append(
                '没有找到指标入口（需要函数 func(frame, ...) 或 '
                'BtIndicator 子类）')
            result['smoke']['reason'] = 'no_entry'
            return _finish(True, 'ast')
        if not indicator_funcs and require_entry:
            # 只有类也合法；这里不用报错（下面运行期再确认）
            pass

    if not smoke:
        result['smoke']['reason'] = 'disabled'
        return _finish(True, 'ast')

    frame = synthetic_frame(DEFAULT_SMOKE_ROWS)
    try:
        module = _exec_module(source, filename)
    except Exception as error:                                   # noqa: BLE001
        line = _line_of_error(error, filename)
        return _finish(False, 'import',
                       f'{type(error).__name__}: {error}', line, 0)

    from . import personal as _pi
    from . import strategy_overlay as _so

    stem = os.path.splitext(os.path.basename(filename))[0]
    smoke_runs: list[dict[str, Any]] = []
    if actual_kind == 'strategy':
        found = _so.classes_of(module)
        classes = list(found.get('strategy') or [])
        if not classes:
            message = '没有找到策略入口：需要 Strategy 子类'
            if require_entry:
                return _finish(False, 'ast', message)
            result['warnings'].append(message)
            result['smoke']['reason'] = 'no_entry'
            return _finish(True, 'ast')
        for cls in classes:
            smoke_runs.append({
                'name': cls.__name__,
                'run': _run_strategy_smoke(cls.__name__, cls, frame),
            })
    else:
        funcs = []
        classes = []
        for name, obj in vars(module).items():
            if str(name).startswith('_'):
                continue
            if getattr(obj, '__module__', '') != module.__name__:
                continue
            if inspect.isclass(obj):
                if _pi._is_bt_indicator(obj):
                    classes.append((name, obj))
                continue
            if inspect.isfunction(obj) and _pi._takes_frame(obj):
                try:
                    first = next(iter(inspect.signature(obj).parameters))
                except Exception:                                # noqa: BLE001
                    first = ''
                funcs.append((name, obj, first))
        if not funcs and not classes:
            message = ('没有找到指标入口：需要函数 func(frame, ...) 或 '
                       'BtIndicator 子类')
            if require_entry:
                return _finish(False, 'ast', message)
            result['warnings'].append(message)
            result['smoke']['reason'] = 'no_entry'
            return _finish(True, 'ast')
        for name, cls in classes:
            smoke_runs.append({
                'name': f'class:{name}',
                'run': _run_class_smoke(name, cls, frame, module, True),
            })
        total_funcs = len(funcs)
        for name, func, first in funcs:
            primary = _entry_looks_primary(name, first, stem, total_funcs)
            smoke_runs.append({
                'name': f'function:{name}',
                'run': _run_function_smoke(name, func, frame, module,
                                           primary),
            })

    result['smoke']['ran'] = True
    entries = []
    fatal = None
    fatal_error = None
    fatal_message = ''
    total_items = 0
    for row in smoke_runs:
        run = dict(row.get('run') or {})
        error_obj = run.pop('_error', None)
        entries.append(run)
        if run.get('ok'):
            total_items += int(run.get('items') or 0)
            continue
        entry_name = run.get('entry') or row.get('name')
        detail = str(run.get('error') or '')
        if error_obj is not None:
            try:
                from .indicator_catalog import error_text as _error_text
                detail = _error_text(error_obj)
            except Exception:                                    # noqa: BLE001
                ...
        message = f'{entry_name}：{detail}'
        if run.get('primary', True):
            if fatal is None:
                fatal = run
                fatal_error = error_obj
                fatal_message = message
        else:
            result['warnings'].append(message)
    result['smoke']['entries'] = entries
    result['smoke']['items'] = total_items
    if fatal is not None:
        line = (_line_of_error(fatal_error, filename)
                if fatal_error is not None else 0)
        return _finish(False, 'smoke', fatal_message, line, 0)
    return _finish(True, 'smoke')


def preflight_source(source: str, filename: str = '<editor>',
                     kind: str = 'auto', *, smoke: bool = True,
                     require_entry: bool = True, timeout: float = 0.0,
                     run_in_thread: bool = True) -> dict[str, Any]:
    """预检一段源码：AST 检查 + 合成 K 线冒烟（可带超时）✓

    参数：

    * ``kind``：``indicator`` / ``strategy`` / ``auto``（auto 按入口自动判断）；
    * ``smoke``：是否做合成数据试算；
    * ``require_entry``：缺少入口是否直接判失败（保存时用 ``False`` 只警告）；
    * ``timeout``：>0 时在守护线程里执行并等待，超时返回 ``stage='timeout'``；
    * ``run_in_thread``：worker 内部调用时设为 ``False``（外层已有超时）。
    """
    normalized = _normalize_kind(kind)
    source = str(source or '')
    filename = str(filename or '<editor>')
    if (run_in_thread and timeout and float(timeout) > 0):
        box: dict[str, Any] = {}

        def work() -> None:
            try:
                box['result'] = _preflight_inner(
                    source, filename, normalized, bool(smoke),
                    bool(require_entry))
            except BaseException as error:                       # noqa: BLE001
                failed = _base_result(normalized)
                failed['stage'] = 'internal'
                failed['error'] = f'{type(error).__name__}: {error}'
                box['result'] = failed

        thread = threading.Thread(target=work, name='desk-preflight',
                                  daemon=True)
        thread.start()
        thread.join(float(timeout))
        if thread.is_alive():
            result = _base_result(normalized)
            result['stage'] = 'timeout'
            result['error'] = (f'预检超时（超过 {float(timeout):g} 秒），'
                               '脚本可能有死循环或计算过重')
            return result
        return box.get('result') or _base_result(normalized)
    return _preflight_inner(source, filename, normalized, bool(smoke),
                            bool(require_entry))


def _timeout_result(kind: str, timeout: float) -> dict[str, Any]:
    result = _base_result(kind)
    result['stage'] = 'timeout'
    result['error'] = (f'预检超时（超过 {float(timeout):g} 秒），'
                       '脚本可能有死循环或计算过重')
    return result


def preflight_source_safe(source: str, filename: str = '<editor>',
                          kind: str = 'auto', *, smoke: bool = True,
                          require_entry: bool = True,
                          timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """在独立 worker 子进程里预检；超时杀掉 worker，不阻塞主线程 ✓"""
    normalized = _normalize_kind(kind)
    limit = max(0.5, float(timeout or DEFAULT_TIMEOUT))
    with _SAFE_LOCK:
        client = None
        try:
            from .worker import shared_worker
            client = shared_worker('preflight')
            result = client.call('indicator_preflight', {
                'source': str(source or ''),
                'filename': str(filename or '<editor>'),
                'kind': normalized,
                'smoke': bool(smoke),
                'require_entry': bool(require_entry),
            }, timeout=limit)
            if isinstance(result, dict):
                return result
            failed = _base_result(normalized)
            failed['stage'] = 'internal'
            failed['error'] = '预检 worker 返回了无效结果'
            return failed
        except TimeoutError:
            try:
                if client is not None:
                    client.close(kill=True)
            except Exception:                                    # noqa: BLE001
                ...
            return _timeout_result(normalized, limit)
        except Exception as error:                               # noqa: BLE001
            # worker 起不来（环境问题）→ 退回进程内带超时的预检
            result = preflight_source(
                source, filename, normalized, smoke=bool(smoke),
                require_entry=bool(require_entry), timeout=limit,
                run_in_thread=True)
            result.setdefault('warnings', []).append(
                f'预检 worker 不可用（{type(error).__name__}: {error}），'
                '已在进程内执行')
            return result


def preflight_file(path: str, kind: str = 'auto', *, smoke: bool = True,
                   require_entry: bool = True,
                   timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """读取文件并预检（按 路径 + mtime + 大小 缓存）✓"""
    real = os.path.abspath(str(path or ''))
    if not real or not os.path.isfile(real):
        result = _base_result(_normalize_kind(kind))
        result['stage'] = 'read'
        result['error'] = f'文件不存在：{real or "(空路径)"}'
        return result
    try:
        stat = os.stat(real)
        cache_key = (real, int(stat.st_mtime_ns), int(stat.st_size),
                     _normalize_kind(kind), bool(smoke), bool(require_entry))
        with _CACHE_LOCK:
            hit = _CACHE.get(cache_key)
        if hit is not None:
            return dict(hit)
        with open(real, encoding='utf-8') as handle:
            source = handle.read()
    except (OSError, UnicodeDecodeError) as error:
        result = _base_result(_normalize_kind(kind))
        result['stage'] = 'read'
        result['error'] = f'读取失败：{error!r}'
        return result
    result = preflight_source_safe(source, real, kind, smoke=smoke,
                                   require_entry=require_entry,
                                   timeout=timeout)
    with _CACHE_LOCK:
        _CACHE[cache_key] = dict(result)
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.pop(next(iter(_CACHE)), None)
    return result


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()
