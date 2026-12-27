"""表达式引擎（``minibt.lab.expr``）

用 qlib 风格的**字符串**描述因子，作用在 :class:`~minibt.lab.panel.Panel` 上：

```python
from minibt.lab import Panel, expr

panel = Panel.from_local({'pp2701': 'DCE_pp2701_60', 'l2701': 'DCE_l2701_60'})

expr.evaluate('Ref($close, -20) / $close - 1', panel)      # 动量
expr.evaluate('CSRank(Ref($close, -5) / $close - 1)', panel)  # 截面排名
expr.evaluate('RSI($close, 14)', panel)                   # minibt 内置指标
expr.evaluate('Alpha101(101)', panel)                     # minibt 因子库
```

三类函数：

1. **原生算子**（``expr_ops``）：Ref / Mean / Std / Slope / Rank / CSRank …
   全部向量化、和 qlib 语义对齐；
2. **minibt 指标**：``RSI`` / ``PTA:rsi`` / ``BTIND:smoothrng`` …
   由 :func:`register_catalog` 从 ``minibt.desk.indicator_catalog`` 注册
   （本机 1798 个指标，含参数表）；
3. **因子库**：``Alpha101(n)`` / ``Alpha191(n)``（面板级实现）。

安全：只允许白名单里的函数与四则运算，**不做任意 ``eval``**；
``Ref(x, 负数)`` 表示未来数据，特征里默认报错（label 里才允许）。
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from .expr_ops import BUILTINS, register_builtins

__all__ = ['Expression', 'register', 'register_catalog', 'registered',
           'function', 'evaluate', 'unregister']

_FIELD = re.compile(r'\$([A-Za-z_][A-Za-z0-9_]*)')
#: ``PTA:rsi(...)`` → ``PTA__rsi(...)``（Python 标识符里不能有冒号 ✓）
_NAMESPACE = re.compile(r'\b([A-Za-z_][A-Za-z0-9_]*):([A-Za-z_][A-Za-z0-9_]*)\s*\(')

_BIN_OPS = {
    ast.Add: lambda left, right: left + right,
    ast.Sub: lambda left, right: left - right,
    ast.Mult: lambda left, right: left * right,
    ast.Div: lambda left, right: left / right,
    ast.Pow: lambda left, right: left ** right,
    ast.Mod: lambda left, right: left % right,
}


@dataclass
class _Entry:
    name: str
    fn: Callable
    needs_panel: bool = False


_REGISTRY: dict[str, _Entry] = {}


# ---------------------------------------------------------------------------
# 注册
# ---------------------------------------------------------------------------
def register(name: str, fn: Callable, *, aliases=(), needs_panel: bool = False,
             replace: bool = False) -> None:
    """注册一个表达式函数（``needs_panel=True`` 时第一个参数是 Panel ✓）"""
    key = str(name)
    if not key:
        raise ValueError('函数名不能为空')
    if key in _REGISTRY and not replace:
        raise ValueError(f'表达式函数已存在：{key}（replace=True 可覆盖）')
    entry = _Entry(name=key, fn=fn, needs_panel=bool(needs_panel))
    _REGISTRY[key] = entry
    internal = key.replace(':', '__')
    if internal != key:
        _REGISTRY[internal] = entry
    for alias in aliases:
        _REGISTRY[str(alias)] = entry
        _REGISTRY[str(alias).replace(':', '__')] = entry


def unregister(name: str) -> None:
    _REGISTRY.pop(str(name), None)


def registered() -> list[str]:
    return sorted(_REGISTRY)


def function(name: str, *, aliases=(), needs_panel: bool = False):
    """装饰器写法：``@expr.function('MY')`` ✓"""
    def decorator(fn):
        register(name, fn, aliases=aliases, needs_panel=needs_panel)
        return fn
    return decorator


def _register_builtins() -> None:
    register_builtins()
    for name, item in BUILTINS.items():
        if name in _REGISTRY:
            continue
        _REGISTRY[name] = _Entry(name=name, fn=item['fn'],
                                 needs_panel=bool(item.get('needs_panel')))


_register_builtins()


# ---------------------------------------------------------------------------
# minibt 指标库（catalog 反射 → 表达式函数）
# ---------------------------------------------------------------------------
_LIB_PREFIXES = ('pta', 'talib', 'btind', 'kand', 'wickra', 'vta', 'ferro',
                 'tulip', 'pta_rs', 'pine', 'tqta', 'tqfunc', 'finta',
                 'alpha101', 'alpha191')

#: 短名字（``RSI`` / ``SMA``）优先用这些库的实现 ✓
_PREFERRED = tuple((prefix, index) for index, prefix in enumerate((
    'pta', 'talib', 'kand', 'btind', 'pine', 'tulip', 'vta', 'ferro',
    'tqta', 'tqfunc', 'finta', 'pta_rs', 'wickra', 'alpha101', 'alpha191')))


def _call_series(prefix: str, func: str, values: pd.Series,
                 params: dict, line: str | None):
    """单个标的的指标调用（走 minibt ``IndSeries`` ✓）"""
    from ..indicators import IndSeries

    series = pd.Series(np.asarray(values, dtype=float), index=values.index)
    obj = IndSeries(series)
    target = getattr(obj, prefix, None) if prefix else None
    call = getattr(target if target is not None else obj, func)
    out = call(**params)
    if isinstance(out, pd.DataFrame):
        if line and line in out.columns:
            out = out[line]
        else:
            out = out.iloc[:, 0]
    array = np.asarray(out, dtype=float).reshape(-1)
    # ★ minibt 指标返回 RangeIndex（框架内部会重置索引）→ 这里还原时间索引，
    #   否则和宽表对齐时整列变 NaN（踩过 ✗）
    return pd.Series(array, index=series.index)


def _split_key(key: str) -> tuple[str, str]:
    """``pta_rs_adx`` → ('pta_rs', 'adx')（**最长前缀优先** ✓）"""
    for prefix in sorted(_LIB_PREFIXES, key=len, reverse=True):
        if key.startswith(prefix + '_'):
            return prefix, key[len(prefix) + 1:]
    prefix, _, func = key.partition('_')
    return prefix, func or key


def _series_function(key: str, params_meta: list[dict]):
    prefix, func = _split_key(key)
    names = [str(item.get('name')) for item in params_meta
             if item.get('name')]

    def evaluate_fn(frame, *args, **kwargs):
        data = frame if isinstance(frame, pd.DataFrame) else frame.to_frame()
        params = dict(kwargs)
        line = params.pop('line', None)
        for name, value in zip(names, args):
            params.setdefault(name, value)
        columns = {name: _call_series(prefix, func, data[name], params, line)
                   for name in data.columns}
        return pd.DataFrame(columns, index=data.index)

    evaluate_fn.__name__ = f'{prefix}_{func}'
    return evaluate_fn


def register_catalog(prefixes=None, only=None, replace: bool = False) -> int:
    """把 minibt 指标目录注册成表达式函数（返回注册数量 ✓）

    Args:
        prefixes: 只注册这些库（``('pta', 'btind')``）；默认全部
        only: 只注册这些指标名（``('rsi', 'sma')``）；默认全部
        replace: 覆盖同名函数

    生成的名字：

    * ``PTA:rsi`` / ``BTIND:smoothrng``（带库前缀，永远唯一）
    * ``RSI`` / ``SMA``（全局唯一时才注册，方便手写）
    """
    from ..desk.indicator_catalog import catalog

    items = catalog()
    names = [str(item.get('name') or '') for item in items]
    counts: dict[str, int] = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1

    # 同名指标（rsi 有 6 个实现）短名字用「首选库」的那一个 ✓
    preferred = {prefix: rank for prefix, rank in _PREFERRED}
    chosen: dict[str, str] = {}
    for item in items:
        key = str(item.get('key') or '')
        if '_' not in key:
            continue
        prefix, func = _split_key(key)
        rank = preferred.get(prefix, len(_PREFERRED))
        if func not in chosen or rank < preferred.get(
                chosen[func], len(_PREFERRED)):
            chosen[func] = prefix
            preferred[func] = rank

    total = 0
    for item in items:
        key = str(item.get('key') or '')
        if '_' not in key:
            continue
        prefix, func = _split_key(key)
        if prefixes and prefix not in prefixes:
            continue
        if only and func not in only:
            continue
        try:
            fn = _series_function(key, item.get('params') or [])
        except Exception:                                        # noqa: BLE001
            continue
        names = [f'{prefix.upper()}:{func}']
        if chosen.get(func) == prefix:    # 首选库的实现才占短名字（RSI / SMA）
            names.append(func.upper())
        for name in names:
            try:
                register(name, fn, replace=replace)
                total += 1
            except ValueError:
                continue
    return total


# ---------------------------------------------------------------------------
# 因子库（Alpha101 / Alpha191，面板级）
# ---------------------------------------------------------------------------
def _alpha_factor(panel, family: str, no) -> pd.DataFrame:
    from ..factor import panel as alpha_panel

    long = panel.to_long()
    codes = {name: index
             for index, name in enumerate(panel.instruments)}
    long['securityid'] = long['instrument'].map(codes).astype('int64')
    long['tradetime'] = pd.to_datetime(long['datetime'])
    values = alpha_panel(long, family, int(no))
    long['value'] = np.asarray(values, dtype=float)
    return long.pivot_table(index='datetime', columns='instrument',
                            values='value', aggfunc='last')


def _alpha101(panel, no=1):
    return _alpha_factor(panel, 'wq101', no)


def _alpha191(panel, no=1):
    return _alpha_factor(panel, 'gtja191', no)


for _name, _fn in (('Alpha101', _alpha101), ('Alpha191', _alpha191)):
    if _name not in _REGISTRY:
        register(_name, _fn, needs_panel=True)


# ---------------------------------------------------------------------------
# 表达式
# ---------------------------------------------------------------------------
@dataclass
class Expression:
    """一个编译好的表达式（可重复求值 ✓）"""

    text: str

    def __post_init__(self) -> None:
        self.text = str(self.text).strip()
        if not self.text:
            raise ValueError('表达式不能为空')
        self._tree, self.fields, self.uses_future = _compile(self.text)

    def __repr__(self) -> str:
        return f'Expression({self.text!r})'

    def __call__(self, panel, allow_future: bool = False) -> pd.DataFrame:
        return self.evaluate(panel, allow_future=allow_future)

    def evaluate(self, panel, allow_future: bool = False) -> pd.DataFrame:
        """在 :class:`Panel` 上求值 → 宽表（dates × instruments）✓"""
        if self.uses_future and not allow_future:
            raise ValueError(
                f'表达式 {self.text!r} 用到未来数据（Ref 负数）；'
                '特征里不允许，label 请显式 allow_future=True')
        missing = [name for name in self.fields if name not in panel]
        if missing:
            raise KeyError(f'Panel 缺少字段 {missing}：{panel.field_names()}')
        env = {f'_F_{name}': panel[name] for name in self.fields}
        result = _eval_node(self._tree, env, panel)
        return _as_frame(result)


def evaluate(text: str, panel, allow_future: bool = False) -> pd.DataFrame:
    """一次性求值（等价于 ``Expression(text)(panel)`` ✓）"""
    return Expression(text).evaluate(panel, allow_future=allow_future)


# ---------------------------------------------------------------------------
# 编译 / 校验
# ---------------------------------------------------------------------------
def _compile(text: str):
    fields: set[str] = set()

    def replace(match: re.Match) -> str:
        name = match.group(1)
        fields.add(name)
        return f'_F_{name}'

    code = _FIELD.sub(replace, text)
    code = _NAMESPACE.sub(r'\1__\2(', code)
    try:
        tree = ast.parse(code, mode='eval').body
    except SyntaxError as error:
        raise ValueError(f'表达式语法错误：{text!r}') from error
    uses_future = _validate(tree, fields)
    return tree, fields, uses_future


def _const_number(node) -> float | None:
    """AST 里的数字常量（含 ``-1`` 这种 UnaryOp ✓）"""
    if node is None:
        return None
    if (isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _const_number(node.operand)
        if value is None:
            return None
        return -value if isinstance(node.op, ast.USub) else value
    return None


def _validate(node, fields: set[str]) -> bool:
    """校验 AST 并返回是否用了未来数据 ✓"""
    uses_future = False
    if isinstance(node, ast.Name):
        if not node.id.startswith('_F_') or node.id[3:] not in fields:
            raise ValueError(f'表达式里只能直接写字段（$name），收到 {node.id!r}')
        return False
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)) or isinstance(node.value, bool):
            raise ValueError(f'表达式只允许数字常量，收到 {node.value!r}')
        return False
    if isinstance(node, ast.BinOp):
        if type(node.op) not in _BIN_OPS:
            raise ValueError('表达式只支持 + - * / ** % 运算')
        return (_validate(node.left, fields)
                or _validate(node.right, fields))
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.UAdd, ast.USub)):
            raise ValueError('表达式只支持一元 + / -')
        return _validate(node.operand, fields)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError('表达式只能调用已注册函数')
        name = node.func.id
        if name not in _REGISTRY:
            raise ValueError(f'未知函数 {name!r}；'
                             f'可用：{", ".join(registered()[:12])} …')
        for arg in node.args:
            uses_future = _validate(arg, fields) or uses_future
        for keyword in node.keywords:
            if keyword.arg is None:
                raise ValueError('表达式不支持 **kwargs')
            uses_future = _validate(keyword.value, fields) or uses_future
        if name == 'Ref':
            # ``Ref(x, -1)`` / ``Ref(x, periods=-1)`` → 未来数据 ✓
            window = node.args[1] if len(node.args) >= 2 else None
            if window is None:
                for keyword in node.keywords:
                    if keyword.arg in ('periods', 'n', 'window'):
                        window = keyword.value
                        break
            value = _const_number(window)
            if value is not None and value < 0:
                uses_future = True
        return uses_future
    raise ValueError(f'表达式包含不支持的语法：{type(node).__name__}')


def _eval_node(node, env: dict, panel):
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, env, panel)
        right = _eval_node(node.right, env, panel)
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp):
        value = _eval_node(node.operand, env, panel)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.Call):
        entry = _REGISTRY[node.func.id]
        args = [_eval_node(arg, env, panel) for arg in node.args]
        kwargs = {keyword.arg: _eval_node(keyword.value, env, panel)
                  for keyword in node.keywords}
        result = (entry.fn(panel, *args, **kwargs) if entry.needs_panel
                  else entry.fn(*args, **kwargs))
        return _as_frame(result, reference=args[0] if args else None)
    raise ValueError(f'无法求值的节点：{type(node).__name__}')


def _as_frame(result, reference=None) -> pd.DataFrame:
    if isinstance(result, pd.DataFrame):
        frame = result
    elif isinstance(result, pd.Series):
        frame = result.to_frame()
    else:
        raise TypeError(f'表达式结果必须是 DataFrame / Series，'
                        f'收到 {type(result).__name__}')
    if isinstance(reference, pd.DataFrame):
        frame = frame.reindex(index=reference.index, columns=reference.columns)
    return frame
