# coding: utf-8
"""生成轻量 SBOM（CycloneDX-like JSON）—— G10 本地信任材料。

标准库实现（Python >=3.11 用 tomllib，否则正则兜底），不联网、不上传。
默认读取仓库根 / 当前包 pyproject.toml 的 dependencies / optional-dependencies，
输出可直接附在 release 资产里的 `sbom.json`。

用法::

    python scripts/sbom.py --out sbom.json
    python scripts/sbom.py --installed --out sbom.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.metadata as md
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
REQ_RE = re.compile(
    r'^\s*([A-Za-z0-9_.-]+)\s*(\[[^\]]+\])?\s*(.*)$')


def _load_toml(path: str) -> dict:
    try:
        import tomllib  # type: ignore[import-not-found]
        with open(path, 'rb') as handle:
            return tomllib.load(handle)
    except Exception:                                      # noqa: BLE001
        return {}


def _fallback_deps(text: str) -> list[str]:
    deps: list[str] = []
    block = re.search(r'^dependencies\s*=\s*\[(.*?)^\]',
                      text, re.S | re.M)
    if block:
        deps.extend(re.findall(r'"([^"]+)"', block.group(1)))
    return deps


def normalize_requirement(raw: str) -> dict:
    text = str(raw or '').strip()
    match = REQ_RE.match(text)
    if not match:
        return {'name': text, 'requirement': text,
                'version_constraint': '', 'extra': ''}
    name = match.group(1)
    return {
        'name': name,
        'requirement': text,
        'version_constraint': match.group(3).strip(),
        'extra': (match.group(2) or '').strip('[]'),
    }


def project_metadata(pyproject: str = '') -> dict:
    path = str(pyproject or os.path.join(PKG, 'pyproject.toml'))
    if not os.path.isfile(path):
        parent = os.path.dirname(PKG)
        path = os.path.join(parent, 'pyproject.toml')
    data = _load_toml(path) if os.path.isfile(path) else {}
    project = data.get('project') or {}
    if not project and os.path.isfile(path):
        text = open(path, encoding='utf-8').read()
        deps = _fallback_deps(text)
        name = re.search(r'^name\s*=\s*"([^"]+)"', text, re.M)
        version = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
        return {
            'name': name.group(1) if name else 'minibt',
            'version': version.group(1) if version else '0.0.0',
            'license': 'Apache-2.0',
            'dependencies': deps,
            'optional_dependencies': {},
            'path': path,
        }
    return {
        'name': str(project.get('name') or 'minibt'),
        'version': str(project.get('version') or '0.0.0'),
        'license': str((project.get('license') or {}).get('text')
                       if isinstance(project.get('license'), dict)
                       else project.get('license') or ''),
        'dependencies': list(project.get('dependencies') or []),
        'optional_dependencies': dict(
            project.get('optional-dependencies') or {}),
        'path': path,
    }


def installed_versions(names: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in names:
        try:
            out[name.lower()] = md.version(name)
        except Exception:                                  # noqa: BLE001
            continue
    return out


def build_sbom(pyproject: str = '', installed: bool = False,
               timestamp: str = '') -> dict:
    meta = project_metadata(pyproject)
    requirements: list[tuple[str, str]] = [
        (str(item), 'required') for item in meta['dependencies']]
    for group, items in (meta.get('optional_dependencies') or {}).items():
        for item in items or []:
            requirements.append((str(item), f'optional:{group}'))
    names = [normalize_requirement(item)['name'] for item, _ in requirements]
    installed_map = installed_versions(names) if installed else {}
    components = []
    for raw, scope in requirements:
        item = normalize_requirement(raw)
        component = {
            'type': 'library',
            'name': item['name'],
            'scope': scope,
            'properties': [
                {'name': 'minibt:requirement', 'value': raw},
            ],
        }
        if item.get('version_constraint'):
            component['version'] = item['version_constraint'].lstrip('=<>!~ ')
        if installed and item['name'].lower() in installed_map:
            component['version'] = installed_map[item['name'].lower()]
        if item.get('extra'):
            component['properties'].append(
                {'name': 'minibt:extra', 'value': item['extra']})
        components.append(component)
    stamp = timestamp or dt.datetime.now(dt.timezone.utc).strftime(
        '%Y-%m-%dT%H:%M:%SZ')
    return {
        'bomFormat': 'CycloneDX',
        'specVersion': '1.5',
        'serialNumber': '',
        'version': 1,
        'metadata': {
            'timestamp': stamp,
            'tools': [{'name': 'minibt-sbom',
                       'version': meta.get('version', '')}],
            'component': {
                'type': 'application',
                'name': meta.get('name', 'minibt'),
                'version': meta.get('version', ''),
                'licenses': ([{'license': {'id': meta['license']}}]
                             if meta.get('license') else []),
            },
        },
        'components': components,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Generate minibt SBOM JSON')
    parser.add_argument('--pyproject', default='')
    parser.add_argument('--out', default='')
    parser.add_argument('--installed', action='store_true')
    parser.add_argument('--timestamp', default='')
    args = parser.parse_args(argv)
    data = build_sbom(args.pyproject, installed=args.installed,
                      timestamp=args.timestamp)
    text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    if args.out:
        target = os.path.abspath(args.out)
        os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
        with open(target, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
        print(f'wrote {target} ({len(data["components"])} components)')
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
