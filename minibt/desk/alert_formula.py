"""告警公式条件：安全 AST 求值（跨合约 / 跨周期 / 指标线）✓

支持示例：
    ``price('SHFE.rb2610', 300) > price('DCE.m2609', 300) * 1.02``
    ``ind('pta_macd:macd') > 0 and price() > 100``
    ``close > open and volume > 100``

只允许白名单节点与函数（``price`` / ``ind``），不执行属性访问 /
下标 / lambda / 任意函数调用；表达式长度与节点数都有上限。
"""
from __future__ import annotations

import ast
from typing import Any, Callable

MAX_FORMULA_CHARS = 300
MAX_FORMULA_NODES = 120
ALLOWED_FUNCS = ('price', 'ind')
ALLOWED_NAMES = ('price', 'close', 'open', 'high', 'low', 'volume',
                 'oi', 'funding_rate', 'time')

_ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
    ast.Constant, ast.Name, ast.Load, ast.Call,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.Not,
    ast.And, ast.Or,
    ast.Gt, ast.GtE, ast.Lt, ast.LtE, ast.Eq, ast.NotEq,
)


def validate_formula(expr: Any) -> dict[str, Any]:
    text = str(expr or '').strip()
    if not text:
        return {'ok': False, 'error': '公式不能为空'}
    if len(text) > MAX_FORMULA_CHARS:
        return {'ok': False,
                'error': f'公式最长 {MAX_FORMULA_CHARS} 个字符'}
    try:
        tree = ast.parse(text, mode='eval')
    except SyntaxError as error:
        return {'ok': False,
                'error': f'公式语法错误：{error.msg}'}
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_FORMULA_NODES:
        return {'ok': False, 'error': '公式过于复杂'}
    for node in nodes:
        if not isinstance(node, _ALLOWED_NODES):
            return {'ok': False,
                    'error': f'公式不支持 {type(node).__name__}'}
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) \
                    or node.func.id not in ALLOWED_FUNCS:
                return {'ok': False,
                        'error': '公式只允许调用 price() / ind()'}
            if any(isinstance(arg, ast.Starred)
                   for arg in node.args):
                return {'ok': False, 'error': '公式不支持展开参数'}
            for kw in node.keywords:
                if kw.arg is None:
                    return {'ok': False, 'error': '公式不支持 **kwargs'}
        if isinstance(node, ast.Name) and node.id not in (
                ALLOWED_NAMES + ALLOWED_FUNCS):
            return {'ok': False,
                    'error': f'公式变量不支持：{node.id}'}
        if isinstance(node, ast.Constant) and not isinstance(
                node.value, (int, float, bool)):
            # price('SHFE.rb2610', 300) 的参数是字符串；仅函数参数可用
            continue
    return {'ok': True, 'expr': text}


def _eval_node(node: ast.AST, names: dict[str, Any],
               funcs: dict[str, Callable[..., Any]]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, names, funcs)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        if node.id in funcs:
            return funcs[node.id]
        return None
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in funcs:
            raise ValueError('不允许的函数调用')
        args = []
        for arg in node.args:
            if isinstance(arg, ast.Constant) and isinstance(
                    arg.value, str):
                args.append(arg.value)
            else:
                args.append(_eval_node(arg, names, funcs))
        kwargs = {}
        for kw in node.keywords:
            if isinstance(kw.value, ast.Constant) and isinstance(
                    kw.value.value, str):
                kwargs[str(kw.arg)] = kw.value.value
            else:
                kwargs[str(kw.arg)] = _eval_node(kw.value, names, funcs)
        return funcs[node.func.id](*args, **kwargs)
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, names, funcs)
        right = _eval_node(node.right, names, funcs)
        if left is None or right is None:
            return None
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right if right else None
        if isinstance(node.op, ast.Mod):
            return left % right if right else None
        if isinstance(node.op, ast.Pow):
            if abs(float(right)) > 10:
                raise ValueError('指数过大')
            return left ** right
    if isinstance(node, ast.UnaryOp):
        value = _eval_node(node.operand, names, funcs)
        if value is None:
            return None
        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return +value
        if isinstance(node.op, ast.Not):
            return not value
    if isinstance(node, ast.BoolOp):
        values = [_eval_node(item, names, funcs) for item in node.values]
        if isinstance(node.op, ast.And):
            return all(bool(item) for item in values)
        return any(bool(item) for item in values)
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, names, funcs)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval_node(comp, names, funcs)
            if left is None or right is None:
                return False
            if isinstance(op, ast.Gt):
                ok = left > right
            elif isinstance(op, ast.GtE):
                ok = left >= right
            elif isinstance(op, ast.Lt):
                ok = left < right
            elif isinstance(op, ast.LtE):
                ok = left <= right
            elif isinstance(op, ast.Eq):
                ok = left == right
            elif isinstance(op, ast.NotEq):
                ok = left != right
            else:
                return False
            if not ok:
                return False
            left = right
        return True
    raise ValueError(f'不支持的节点：{type(node).__name__}')


def eval_formula(expr: Any, names: dict[str, Any],
                 funcs: dict[str, Callable[..., Any]] | None = None
                 ) -> tuple[bool, Any]:
    """求值公式 → ``(hit, value)``；语法 / 运行错误返回 ``(False, None)`` ✓"""
    checked = validate_formula(expr)
    if not checked.get('ok'):
        return False, None
    try:
        tree = ast.parse(checked['expr'], mode='eval')
        value = _eval_node(tree, dict(names or {}), dict(funcs or {}))
    except Exception:                                            # noqa: BLE001
        return False, None
    if isinstance(value, bool):
        return value, value
    if isinstance(value, (int, float)):
        return bool(value), value
    return bool(value), value


__all__ = ['validate_formula', 'eval_formula', 'ALLOWED_FUNCS',
           'ALLOWED_NAMES']
