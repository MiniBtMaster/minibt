#!/usr/bin/env python
"""P3-5: check pyproject dependencies against license matrix doc."""
from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / 'minibt_docs' / 'docs' / 'architecture' / 'license-matrix.md'


def main() -> int:
    data = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    deps = set()
    for raw in data.get('project', {}).get('dependencies', []):
        deps.add(re.split(r'[<>=!~;\[]', raw, 1)[0].strip().lower())
    for values in (data.get('project', {}).get('optional-dependencies', {}) or {}).values():
        for raw in values or []:
            deps.add(re.split(r'[<>=!~;\[]', raw, 1)[0].strip().lower())
    text = DOC.read_text(encoding='utf-8')
    missing = sorted(dep for dep in deps if dep and dep not in text.lower())
    if missing:
        print('license matrix missing deps: ' + ', '.join(missing), file=sys.stderr)
        return 1
    print(f'license matrix OK ({len(deps)} deps)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
