# coding: utf-8
"""G13：策略 / 指标 / 适配器贡献模板的本地校验器。

只做离线静态校验（AST + manifest + adapter_template 规则），不执行网络、
不加载未知入口；供 `scripts/check_plugin_templates.py` 与测试复用。
"""
from __future__ import annotations

import ast
import json
import os
from typing import Any

from . import adapter_template as _adapter
from .. import plugins as _plugins

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
# 仓库布局：contrib 在仓库根；扁平打包布局：contrib 在包根（PKG）✓
_CONTRIB_CANDIDATES = (
    os.path.join(PKG, 'contrib'),
    os.path.join(os.path.dirname(PKG), 'contrib'),
)
CONTRIB_DIR = next((path for path in _CONTRIB_CANDIDATES
                    if os.path.isdir(path)), _CONTRIB_CANDIDATES[0])
TEMPLATES_DIR = os.path.join(CONTRIB_DIR, 'templates')
FIXTURES_DIR = os.path.join(CONTRIB_DIR, 'fixtures')

TEMPLATE_KINDS = ('adapter', 'strategy', 'indicator')


def template_dir(kind: str, base_dir: str = '') -> str:
    root = str(base_dir or TEMPLATES_DIR)
    return os.path.join(root, str(kind))


def template_files(kind: str, base_dir: str = '') -> dict[str, str]:
    folder = template_dir(kind, base_dir)
    out: dict[str, str] = {}
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        full = os.path.join(folder, name)
        if os.path.isfile(full):
            out[name] = full
    return out


def fixture_files() -> dict[str, str]:
    out: dict[str, str] = {}
    if not os.path.isdir(FIXTURES_DIR):
        return out
    for name in sorted(os.listdir(FIXTURES_DIR)):
        full = os.path.join(FIXTURES_DIR, name)
        if os.path.isfile(full):
            out[name] = full
    return out


def _parse_python(path: str, errors: list[str]) -> ast.Module | None:
    try:
        with open(path, encoding='utf-8') as handle:
            source = handle.read()
        return ast.parse(source, filename=path)
    except (OSError, SyntaxError, ValueError) as error:
        errors.append(f'{os.path.basename(path)}: 语法/读取失败：{error}')
        return None


def _load_json(path: str, errors: list[str]) -> Any:
    try:
        with open(path, encoding='utf-8') as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        errors.append(f'{os.path.basename(path)}: JSON 无效：{error}')
        return None


def _classes(tree: ast.Module) -> dict[str, ast.ClassDef]:
    return {node.name: node for node in tree.body
            if isinstance(node, ast.ClassDef)}


def _class_methods(node: ast.ClassDef) -> set[str]:
    return {child.name for child in node.body
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _class_bases(node: ast.ClassDef) -> set[str]:
    out: set[str] = set()
    for base in node.bases:
        if isinstance(base, ast.Name):
            out.add(base.id)
        elif isinstance(base, ast.Attribute):
            out.add(base.attr)
    return out


def _validate_adapter(base_dir: str) -> dict[str, Any]:
    errors: list[str] = []
    files = template_files('adapter', base_dir)
    manifest_path = files.get('adapter.json') or files.get('manifest.json')
    if not manifest_path:
        errors.append('缺少 adapter.json')
        spec: Any = None
        validation = {'ok': False, 'errors': errors, 'normalized': None}
    else:
        spec = _load_json(manifest_path, errors)
        validation = _adapter.validate_adapter_spec(spec)
        errors.extend(validation.get('errors') or [])
    py_path = files.get('minimal_feed.py')
    if not py_path:
        errors.append('缺少 minimal_feed.py')
    else:
        tree = _parse_python(py_path, errors)
        if tree is not None:
            classes = _classes(tree)
            cls = classes.get('MinimalFeed')
            if cls is None:
                errors.append('minimal_feed.py 缺少 MinimalFeed 类')
            else:
                if 'BaseFeed' not in _class_bases(cls):
                    errors.append('MinimalFeed 必须继承 BaseFeed')
                methods = _class_methods(cls)
                for name in ('available', 'quotes', 'klines', 'spec',
                             'contracts', 'warm'):
                    if name not in methods:
                        errors.append(f'MinimalFeed 缺少方法 {name}()')
    return {
        'kind': 'adapter',
        'ok': not errors,
        'errors': errors,
        'files': files,
        'manifest': validation.get('normalized'),
    }


def _validate_plugin(kind: str, base_dir: str) -> dict[str, Any]:
    errors: list[str] = []
    files = template_files(kind, base_dir)
    manifest_path = files.get('manifest.json')
    manifest = None
    if not manifest_path:
        errors.append('缺少 manifest.json')
    else:
        raw = _load_json(manifest_path, errors)
        if isinstance(raw, dict):
            try:
                manifest = _plugins.PluginManifest.from_dict(raw)
                if manifest.id and manifest.type != kind:
                    errors.append(
                        f'manifest type={manifest.type} 应为 {kind}')
                registry = _plugins.PluginRegistry()
                registry.register(manifest, entry=manifest.entry or object())
            except _plugins.PluginManifestError as error:
                errors.append(str(error))
            except Exception as error:                       # noqa: BLE001
                errors.append(f'manifest 无效：{error}')
        elif raw is not None:
            errors.append('manifest.json 必须是对象')
    py_name = {'strategy': 'ma_cross.py', 'indicator': 'sma.py'}[kind]
    py_path = files.get(py_name)
    if not py_path:
        errors.append(f'缺少 {py_name}')
    else:
        tree = _parse_python(py_path, errors)
        if tree is not None:
            classes = _classes(tree)
            if kind == 'strategy':
                cls = classes.get('TemplateMaCross')
                if cls is None:
                    errors.append('ma_cross.py 缺少 TemplateMaCross 类')
                else:
                    if 'Strategy' not in _class_bases(cls):
                        errors.append('TemplateMaCross 必须继承 Strategy')
                    methods = _class_methods(cls)
                    for name in ('__init__', 'next'):
                        if name not in methods:
                            errors.append(
                                f'TemplateMaCross 缺少方法 {name}()')
            else:
                cls = classes.get('TemplateSma')
                if cls is None:
                    errors.append('sma.py 缺少 TemplateSma 类')
                else:
                    if 'BtIndicator' not in _class_bases(cls):
                        errors.append('TemplateSma 必须继承 BtIndicator')
                    if 'next' not in _class_methods(cls):
                        errors.append('TemplateSma 缺少方法 next()')
                if not any(isinstance(node, ast.FunctionDef)
                           and node.name == 'template_sma'
                           for node in tree.body):
                    errors.append('sma.py 缺少函数 template_sma')
    return {
        'kind': kind,
        'ok': not errors,
        'errors': errors,
        'files': files,
        'manifest': (manifest.to_dict() if manifest is not None else None),
    }


def validate_plugin_template(kind: str, base_dir: str = '') -> dict[str, Any]:
    """校验某类模板（adapter / strategy / indicator）✓"""
    key = str(kind or '').strip().lower()
    if key == 'adapter':
        return _validate_adapter(base_dir)
    if key in ('strategy', 'indicator'):
        return _validate_plugin(key, base_dir)
    return {'kind': key, 'ok': False,
            'errors': [f'未知模板类型：{kind}'],
            'files': {}, 'manifest': None}


def validate_all_templates(base_dir: str = '') -> dict[str, Any]:
    results: dict[str, Any] = {}
    errors: list[str] = []
    fixtures = fixture_files()
    if 'sample_ohlcv.csv' not in fixtures:
        errors.append('缺少 fixtures/sample_ohlcv.csv')
    if 'adapter_spec.json' not in fixtures:
        errors.append('缺少 fixtures/adapter_spec.json')
    for kind in TEMPLATE_KINDS:
        result = validate_plugin_template(kind, base_dir)
        results[kind] = result
        if not result['ok']:
            errors.extend(f"{kind}: {item}" for item in result['errors'])
    return {
        'ok': not errors,
        'errors': errors,
        'templates': results,
        'fixtures': fixtures,
    }
