"""共用安全公式解析（标量条件表达式，无 `eval`）

从 `minibt.desk.screener` 抽出的公共核心：

* 词法 / 递归下降解析 → 元组 AST；
* 白名单函数（abs / sqrt / round / min / max / contains / isnan / coalesce）；
* 变量校验 / 别名映射由调用方传入；
* 只做数值 / 字符串比较和布尔运算，**禁止属性访问、赋值、import、eval**。

`screener` 的筛选公式和 `lab` 的信号过滤公式共用这一份实现，
避免两套解析器各自演化出安全漏洞。
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterable, Mapping

__all__ = [
    'DEFAULT_FUNCTIONS', 'tokenize', 'FormulaParser', 'num_value', 'truthy',
    'call_function', 'eval_node', 'compile_expression', 'compile_formula',
    'formula_variables', 'FORMULA_MAX_LENGTH',
]

FORMULA_MAX_LENGTH = 1000

_TOKEN_RE = re.compile(
    r'''\s*(?:(?P<number>(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)'''
    r'''|(?P<string>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')'''
    r'''|(?P<ident>[A-Za-z_][A-Za-z0-9_]*)'''
    r'''|(?P<op>>=|<=|==|!=|&&|\|\||[><+\-*/%(),!]))''')

DEFAULT_FUNCTIONS = frozenset({
    'abs', 'sqrt', 'round', 'min', 'max', 'contains', 'isnan', 'coalesce',
})


def tokenize(text: str) -> list[tuple[str, Any]]:
    """源码 → token 列表（无法解析直接 ValueError）✓"""
    tokens: list[tuple[str, Any]] = []
    pos = 0
    source = str(text or '')
    while pos < len(source):
        match = _TOKEN_RE.match(source, pos)
        if not match:
            if not source[pos:].strip():
                break
            raise ValueError(
                f'公式无法解析：位置 {pos} 附近 {source[pos:pos + 12]!r}')
        pos = match.end()
        if match.group('number') is not None:
            tokens.append(('number', float(match.group('number'))))
        elif match.group('string') is not None:
            raw = match.group('string')
            body = raw[1:-1].replace('\\"', '"').replace("\\'", "'")
            tokens.append(('string', body))
        elif match.group('ident') is not None:
            tokens.append(('ident', match.group('ident').lower()))
        else:
            tokens.append(('op', match.group('op')))
    tokens.append(('eof', ''))
    return tokens


class FormulaParser:
    """递归下降解析器：产出元组 AST；只允许白名单函数与已声明变量 ✓"""

    def __init__(self, text: str, *,
                 variables: Iterable[str] | Mapping[str, Any] | None = None,
                 aliases: Mapping[str, str] | None = None,
                 functions: Iterable[str] | None = None):
        self.tokens = tokenize(text)
        self.pos = 0
        self.variables = (None if variables is None
                          else {str(item).lower() for item in variables})
        self.aliases = {str(key).lower(): str(value).lower()
                        for key, value in dict(aliases or {}).items()}
        self.functions = set(DEFAULT_FUNCTIONS if functions is None
                             else functions)

    def resolve_variable(self, name: str) -> str:
        key = str(name or '').strip().lower()
        return self.aliases.get(key, key)

    def _peek(self) -> tuple[str, Any]:
        return self.tokens[self.pos]

    def _take(self) -> tuple[str, Any]:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def _accept_op(self, value: str) -> bool:
        kind, text = self._peek()
        if kind == 'op' and text == value:
            self.pos += 1
            return True
        return False

    def _accept_word(self, value: str) -> bool:
        kind, text = self._peek()
        if kind == 'ident' and text == value:
            self.pos += 1
            return True
        return False

    def parse(self):
        node = self._parse_or()
        kind, value = self._peek()
        if kind != 'eof':
            raise ValueError(f'公式多余内容：{value!r}')
        return node

    def _parse_or(self):
        node = self._parse_and()
        while self._accept_word('or') or self._accept_op('||'):
            node = ('binary', 'or', node, self._parse_and())
        return node

    def _parse_and(self):
        node = self._parse_not()
        while self._accept_word('and') or self._accept_op('&&'):
            node = ('binary', 'and', node, self._parse_not())
        return node

    def _parse_not(self):
        if self._accept_word('not') or self._accept_op('!'):
            return ('unary', 'not', self._parse_not())
        return self._parse_cmp()

    def _parse_cmp(self):
        node = self._parse_add()
        while True:
            kind, value = self._peek()
            if kind != 'op' or value not in (
                    '>', '>=', '<', '<=', '==', '!=', '='):
                break
            self._take()
            op = '==' if value == '=' else value
            node = ('binary', op, node, self._parse_add())
        return node

    def _parse_add(self):
        node = self._parse_mul()
        while True:
            kind, value = self._peek()
            if kind != 'op' or value not in ('+', '-'):
                break
            self._take()
            node = ('binary', value, node, self._parse_mul())
        return node

    def _parse_mul(self):
        node = self._parse_unary()
        while True:
            kind, value = self._peek()
            if kind != 'op' or value not in ('*', '/', '%'):
                break
            self._take()
            node = ('binary', value, node, self._parse_unary())
        return node

    def _parse_unary(self):
        kind, value = self._peek()
        if kind == 'op' and value in ('-', '+'):
            self._take()
            return ('unary', value, self._parse_unary())
        return self._parse_primary()

    def _parse_primary(self):
        kind, value = self._take()
        if kind == 'number':
            return ('number', value)
        if kind == 'string':
            return ('string', value)
        if kind == 'ident':
            name = str(value)
            if name in ('true', 'false'):
                return ('const', name == 'true')
            if self._accept_op('('):
                if name not in self.functions:
                    raise ValueError(f'未知公式函数：{name!r}')
                args = []
                if not self._accept_op(')'):
                    args.append(self._parse_or())
                    while self._accept_op(','):
                        args.append(self._parse_or())
                    if not self._accept_op(')'):
                        raise ValueError(f'函数 {name} 缺少右括号')
                return ('call', name, args)
            key = self.resolve_variable(name)
            if self.variables is not None and key not in self.variables:
                raise ValueError(f'未知公式变量：{name!r}')
            return ('var', key)
        if kind == 'op' and value == '(':
            node = self._parse_or()
            if not self._accept_op(')'):
                raise ValueError('公式缺少右括号')
            return node
        raise ValueError(f'公式不能以 {value!r} 开始')


def num_value(value: Any) -> float | None:
    """转有限浮点数（None / 非数值 / NaN / inf → None）✓"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        value = text
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def truthy(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return math.isfinite(float(value)) and float(value) != 0.0
    if isinstance(value, str):
        return bool(value.strip())
    return bool(value)


def call_function(name: str, args: list[Any]) -> Any:
    if name == 'isnan':
        if not args:
            return True
        value = args[0]
        if value is None:
            return True
        number = num_value(value)
        return number is None and not isinstance(value, str)
    if name == 'coalesce':
        for item in args:
            if item is not None:
                return item
        return None
    if name == 'contains':
        if len(args) != 2:
            raise ValueError('contains 需要两个参数')
        left = '' if args[0] is None else str(args[0]).lower()
        right = '' if args[1] is None else str(args[1]).lower()
        return right in left
    numbers = [num_value(item) for item in args]
    if any(item is None for item in numbers):
        return None
    values = [float(item) for item in numbers if item is not None]
    if name == 'abs':
        if len(values) != 1:
            raise ValueError('abs 需要一个参数')
        return abs(values[0])
    if name == 'sqrt':
        if len(values) != 1 or values[0] < 0:
            return None
        return math.sqrt(values[0])
    if name == 'round':
        if len(values) not in (1, 2):
            raise ValueError('round 需要 1~2 个参数')
        digits = int(values[1]) if len(values) == 2 else 0
        return round(values[0], max(0, min(6, digits)))
    if name == 'min':
        if not values:
            return None
        return min(values)
    if name == 'max':
        if not values:
            return None
        return max(values)
    raise ValueError(f'未知公式函数：{name!r}')


def eval_node(node: Any, row: Mapping[str, Any]) -> Any:
    kind = node[0]
    if kind == 'number':
        return node[1]
    if kind == 'string':
        return node[1]
    if kind == 'const':
        return node[1]
    if kind == 'var':
        return row.get(node[1])
    if kind == 'unary':
        value = eval_node(node[2], row)
        if node[1] == 'not':
            return not truthy(value)
        number = num_value(value)
        if number is None:
            return None
        return -number if node[1] == '-' else number
    if kind == 'call':
        return call_function(node[1], [eval_node(arg, row) for arg in node[2]])
    if kind == 'binary':
        op = node[1]
        left = eval_node(node[2], row)
        right = eval_node(node[3], row)
        if op == 'and':
            return truthy(left) and truthy(right)
        if op == 'or':
            return truthy(left) or truthy(right)
        if op in ('+', '-', '*', '/', '%'):
            a, b = num_value(left), num_value(right)
            if a is None or b is None:
                return None
            if op == '+':
                return a + b
            if op == '-':
                return a - b
            if op == '*':
                return a * b
            if b == 0:
                return None
            return a / b if op == '/' else a % b
        if op in ('>', '>=', '<', '<=', '==', '!='):
            if left is None or right is None:
                return False
            a, b = num_value(left), num_value(right)
            if a is not None and b is not None:
                if op == '>':
                    return a > b
                if op == '>=':
                    return a >= b
                if op == '<':
                    return a < b
                if op == '<=':
                    return a <= b
                if op == '==':
                    return a == b
                return a != b
            if isinstance(left, str) or isinstance(right, str):
                left_text = str(left).lower()
                right_text = str(right).lower()
                if op == '==':
                    return left_text == right_text
                if op == '!=':
                    return left_text != right_text
                if op == 'contains':
                    return right_text in left_text
                return False
            if op == '==':
                return left == right
            if op == '!=':
                return left != right
            return False
    raise ValueError(f'公式节点无法求值：{node!r}')


def compile_expression(
    formula: str, *,
    variables: Iterable[str] | Mapping[str, Any] | None = None,
    aliases: Mapping[str, str] | None = None,
    functions: Iterable[str] | None = None,
    max_length: int = FORMULA_MAX_LENGTH,
) -> Callable[[Mapping[str, Any]], Any]:
    """编译公式 → ``row -> 原始值``（默认求值为布尔用 compile_formula）✓"""
    text = str(formula or '').strip()
    if not text:
        raise ValueError('公式不能为空')
    if len(text) > int(max_length):
        raise ValueError(f'公式太长（最多 {int(max_length)} 字符）')
    parsed = FormulaParser(
        text, variables=variables, aliases=aliases,
        functions=functions).parse()

    def evaluate(row: Mapping[str, Any]) -> Any:
        return eval_node(parsed, row)

    return evaluate


def compile_formula(
    formula: str, *,
    variables: Iterable[str] | Mapping[str, Any] | None = None,
    aliases: Mapping[str, str] | None = None,
    functions: Iterable[str] | None = None,
    max_length: int = FORMULA_MAX_LENGTH,
) -> Callable[[Mapping[str, Any]], bool]:
    """把公式编译成 ``row -> bool``（语法 / 函数名错误直接抛 ValueError）✓"""
    expression = compile_expression(
        formula, variables=variables, aliases=aliases, functions=functions,
        max_length=max_length)

    def evaluate(row: Mapping[str, Any]) -> bool:
        return truthy(expression(row))

    return evaluate


def formula_variables(
    formula: str, *,
    variables: Iterable[str] | Mapping[str, Any] | None = None,
    aliases: Mapping[str, str] | None = None,
) -> set[str]:
    """公式里出现的（已知）变量集合；没给 variables 则返回全部标识符 ✓"""
    known = (None if variables is None
             else {str(item).lower() for item in variables})
    alias_map = {str(key).lower(): str(value).lower()
                 for key, value in dict(aliases or {}).items()}
    names: set[str] = set()
    for token in re.findall(r'[A-Za-z_][A-Za-z0-9_]*',
                            str(formula or '')):
        key = token.lower()
        key = alias_map.get(key, key)
        if known is None or key in known:
            names.add(key)
    return names
