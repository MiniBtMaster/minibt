"""指标源码追踪（标签「更多 → 原始码」）✓

目标不是只给一行 `inspect.getsource(func)`，而是尽量把：
  1. 指标入口文件 / 函数；
  2. `@tobtind` 装饰器本身；
  3. 被装饰的原始函数（`__wrapped__`）
一起拼成只读源码。

内置指标只读 minibt 包内文件；个人指标只读已登记目录；不读取任意路径。
"""
from __future__ import annotations

import ast
import inspect
import os
import re
from typing import Any

MAX_SOURCE = 500_000
SECTION_LINE = '# ' + '=' * 62


def _read(path: str) -> str:
    try:
        with open(path, encoding='utf-8') as handle:
            return handle.read(MAX_SOURCE)
    except OSError:
        return ''


def _section(title: str, path: str, text: str) -> str:
    if not text:
        return ''
    return (
        f'{SECTION_LINE}\n# {title}\n'
        f'# {path or "（内存代码）"}\n'
        f'{SECTION_LINE}\n{text.rstrip()}\n\n'
    )


def _entry_for_personal(key: str) -> dict[str, Any] | None:
    try:
        from . import personal
        for entry in personal.scan('indicator'):
            entry_key = str(entry.get('key') or '')
            if entry_key == key or entry_key.startswith(key + '#'):
                return entry
    except Exception:                                        # noqa: BLE001
        return None
    return None


def _function_source(func: Any) -> tuple[str, str]:
    """函数 / 类源码：优先源码文件里的精确片段，失败再 inspect ✓"""
    if func is None:
        return '', ''
    target = getattr(func, '__wrapped__', func)
    try:
        path = inspect.getsourcefile(target) or inspect.getfile(target)
    except (TypeError, OSError):
        path = ''
    text = ''
    try:
        text = inspect.getsource(target)
    except (OSError, TypeError, IndentationError):
        if path:
            text = _read(path)
    return path, text


def _builtin_function(key: str) -> Any | None:
    from . import indicator_catalog as catalog
    from minibt import IndicatorClass
    prefix = key.split('_', 1)[0]
    name = key.split('_', 1)[1] if '_' in key else key
    for attr, (mapped_prefix, _label) in (
            catalog.INDICATOR_CLASS_LIBS.items()):
        if mapped_prefix != prefix:
            continue
        library = getattr(IndicatorClass, attr, None)
        if library is None:
            continue
        return getattr(library, name, None)
    return None


def _node_source(path: str, name: str) -> str:
    """从文件里取指定函数 / 类的源码片段（比整文件更适合个人指标）✓"""
    text = _read(path)
    if not text:
        return ''
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)) and node.name == name:
            segment = ast.get_source_segment(text, node)
            if segment:
                return segment
    return text


def _add_nested_sources(sections: list[tuple[str, str, str]],
                         func: Any, seen: set[str]) -> None:
    """CoreFunc 方法体里调用的底层模块函数（`pta.sma` / `ta.xxx`）✓"""
    if func is None:
        return
    path, text = _function_source(func)
    for match in re.finditer(r'([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\(', text):
        module_name, attr = match.group(1), match.group(2)
        module = getattr(func, '__globals__', {}).get(module_name)
        if module is None:
            continue
        target = getattr(module, attr, None)
        if target is None or not callable(target):
            continue
        target_path, target_text = _function_source(target)
        title = f'底层实现：{module_name}.{attr}'
        if not target_text or title in seen:
            continue
        seen.add(title)
        sections.append((title, target_path, target_text))


def trace_indicator_source(key: str) -> dict[str, Any]:
    """返回 ``{name, path, source, sections}``；空 source = 没有可查看源码 ✓"""
    key = str(key or '').strip()
    if not key:
        return {}
    sections: list[tuple[str, str, str]] = []
    name = key
    path = ''
    # ---- 个人指标 ----
    if key.startswith('pi:'):
        entry = _entry_for_personal(key)
        if not entry:
            return {}
        name = str(entry.get('name') or key)
        path = str(entry.get('path') or '')
        text = _node_source(path, name) if path else ''
        sections.append((f'指标入口：{name}', path, text))
        # 被 @tobtind 装饰的原始函数（个人模块能 import 时）
        try:
            from . import personal as _pi
            module = _pi._import_file(path) if path else None
            func = getattr(module, name, None) if module is not None else None
            wrapped = getattr(func, '__wrapped__', None)
            if wrapped is not None:
                wrapped_path, wrapped_text = _function_source(wrapped)
                sections.append(('被装饰的原始函数', wrapped_path, wrapped_text))
        except Exception:                                    # noqa: BLE001
            ...
    # ---- 内置指标 ----
    elif not key.startswith('tv:'):
        func = _builtin_function(key)
        if func is None:
            return {}
        name = key
        # ① @tobtind 装饰的指标函数（优先 __wrapped__，否则类方法本身）
        path, text = _function_source(func)
        sections.append((f'指标函数：{key}', path, text))
        # ② CoreFunc 里的核心计算函数
        try:
            from minibt.core import CoreFunc
            core = getattr(CoreFunc, key, None)
        except Exception:                                    # noqa: BLE001
            core = None
        if core is not None:
            core_path, core_text = _function_source(core)
            if core_text and core_text != text:
                sections.append((f'CoreFunc：{key}', core_path, core_text))
            # ③ CoreFunc 调用的底层指标函数（如 pta.sma）
            _add_nested_sources(sections, core,
                                {title for title, _p, _t in sections})
    # ---- TradingView 指标走现有生成脚本 ----
    else:
        try:
            from . import tv_page
            data = tv_page.script_payload({'key': key, 'dry': True})
            if data.get('ok'):
                name = str(data.get('name') or key)
                path = str(data.get('path') or '')
                sections.append((f'指标源码：{name}', path,
                                 str(data.get('text') or '')))
            else:
                return {}
        except Exception:                                    # noqa: BLE001
            return {}
    # 用户要求：不附带 @tobtind 装饰器源码，只看指标自身的实现链 ✓
    source = ''.join(_section(title, path_t, text_t)
                     for title, path_t, text_t in sections)
    return {'name': name, 'path': path, 'source': source,
            'sections': [{'title': title, 'path': path_t}
                         for title, path_t, _text in sections]}
