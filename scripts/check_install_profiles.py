# -*- coding: utf-8 -*-
"""校验 pyproject.toml 中安装 profile extras 与安装文档保持一致。"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ('desk', 'plot', 'live', 'research', 'all')
KEEP = ('qt', 'news', 'jupyter', 'test', 'e2e', 'docs', 'terminal', 'dev')
DOC = ROOT / 'minibt_docs' / 'docs' / 'minibt_basic' / '1.32minibt_install_profiles.md'


def main() -> int:
    data = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    extras = data.get('project', {}).get('optional-dependencies', {})
    missing = [key for key in (*REQUIRED, *KEEP) if key not in extras]
    if missing:
        print(f'缺少 extras: {missing}', file=sys.stderr)
        return 1
    if not DOC.exists():
        print(f'缺少安装分档文档: {DOC}', file=sys.stderr)
        return 1
    text = DOC.read_text(encoding='utf-8')
    absent = [key for key in REQUIRED if f'[{key}]' not in text]
    if absent:
        print(f'安装文档未说明分档: {absent}', file=sys.stderr)
        return 1
    print('install profiles OK:', ', '.join(REQUIRED))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
