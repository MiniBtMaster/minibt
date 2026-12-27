# -*- coding: utf-8 -*-
"""重构护栏：desk 域 mixin 拆分 / 移动后，`self._xxx()` 调用必须都有定义。

背景：app.py 持续按域拆成 `commands_*.py`，某次拆分中出现过
`self._cache_kline_frame` / `self._PageInfo` 之类方法或类属性被搬走但调用点
没同步的情况（只有运行到对应分支才炸）。这里做纯静态扫描，CI 必跑 ✓。
"""
from __future__ import annotations

import io
import pathlib
import re
import tokenize

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'minibt' / 'desk'

#: 允许由 Python / 基类自动提供、不需要显式 def 的名字
ALLOWED = {
    '__init__', '__enter__', '__exit__', '__getattr__', '__getattribute__',
    '__setattr__', '__delattr__', '__call__', '__len__', '__iter__',
    '__next__', '__contains__', '__getitem__', '__setitem__', '__bool__',
    '__str__', '__repr__', '__hash__', '__eq__', '__lt__', '__le__',
    '__gt__', '__ge__', '__add__', '__sub__', '__mul__', '__truediv__',
    '__del__', '__copy__', '__deepcopy__',
}


def _sources() -> dict[str, str]:
    return {path.name: path.read_text(encoding='utf-8')
            for path in sorted(DESK.glob('*.py'))}


def _type_checking_names(text: str) -> set[str]:
    names: set[str] = set()
    for block in re.finditer(r'if TYPE_CHECKING:\n((?:[ \t]+.*\n?)+)', text):
        for line in block.group(1).splitlines():
            m = re.match(r'\s*from\s+\S+\s+import\s+(.+)', line)
            if m:
                for part in m.group(1).split(','):
                    alias = part.strip().split(' as ')[-1].strip()
                    if alias:
                        names.add(alias)
            m = re.match(r'\s*import\s+(\w+)', line)
            if m:
                names.add(m.group(1))
    return names


def _runtime_imported_names(text: str) -> set[str]:
    names: set[str] = set()
    stripped = re.sub(r'if TYPE_CHECKING:\n(?:[ \t]+.*\n?)+', '', text)
    for line in stripped.splitlines():
        code = line.split('#', 1)[0]
        if not re.match(r'\s*(from\s+\S+\s+)?import\s+', code):
            continue
        m = re.match(r'\s*from\s+\S+\s+import\s+(.+)', code)
        if m:
            for part in m.group(1).split(','):
                alias = part.strip().split(' as ')[-1].strip()
                if alias:
                    names.add(alias)
            continue
        m = re.match(r'\s*import\s+(.+)', code)
        if m:
            for part in m.group(1).split(','):
                alias = part.strip().split(' as ')[-1].strip()
                if alias:
                    names.add(alias)
    return names


def _runtime_name_uses(text: str) -> list[tuple[int, str]]:
    """返回 (行号, 名字)：运行时出现的 `Name.` / `Name(` 用法（忽略字符串/注释）✓"""
    out: list[tuple[int, str]] = []
    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    significant = [
        tok for tok in tokens
        if tok.type not in (
            tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
            tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING,
            tokenize.ENDMARKER,
        )
    ]
    for index, tok in enumerate(significant):
        if tok.type != tokenize.NAME:
            continue
        # 跳过字符串（tokenize 把普通字符串放 STRING，不会进 NAME）
        nxt = significant[index + 1] if index + 1 < len(significant) else None
        prev = significant[index - 1] if index > 0 else None
        if nxt is not None and nxt.type == tokenize.OP and nxt.string in ('.', '('):
            # `from X import Name` 里的 NAME 后面不是 . / (，不会命中 ✓
            if prev is not None and prev.string == 'def':
                continue
            out.append((tok.start[0], tok.string))
        # isinstance(x, Name) 也属于运行时引用
        if (nxt is not None and nxt.string == ')' and prev is not None
                and prev.string == ','):
            # 太宽（普通元组/参数），只关心名字集合过滤后的结果
            out.append((tok.start[0], tok.string))
    return out


def test_private_method_calls_have_definitions():
    sources = _sources()
    defined: set[str] = set()
    for text in sources.values():
        defined.update(re.findall(
            r'^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(', text, re.M))
        defined.update(re.findall(
            r'^\s*class\s+([A-Za-z_]\w*)\b', text, re.M))
    calls: dict[str, set[str]] = {}
    for name, text in sources.items():
        for match in re.finditer(r'\bself\.(_[A-Za-z0-9_]+)\s*\(', text):
            calls.setdefault(match.group(1), set()).add(name)
    missing = {key: sorted(files) for key, files in calls.items()
               if key not in defined and key not in ALLOWED}
    assert not missing, f'self._xxx() 没有定义：{missing}'


def test_type_checking_imports_not_used_at_runtime():
    """`if TYPE_CHECKING:` 下导入的名字不能在运行时被引用。

    例：`commands_ui._drain_commands` 曾写 `type(self).handle is not Desk.handle`
    → `Desk` 只在 TYPE_CHECKING 下导入 → 真实启动 `NameError`。
    """
    problems: list[str] = []
    for name, text in _sources().items():
        checking = _type_checking_names(text)
        if not checking:
            continue
        runtime_imports = _runtime_imported_names(text)
        only_checking = checking - runtime_imports
        if not only_checking:
            continue
        for line, used in _runtime_name_uses(text):
            if used in only_checking:
                problems.append(f'{name}:{line}: {used}')
    assert not problems, 'TYPE_CHECKING 名字在运行时被引用：\n' + '\n'.join(
        problems)
