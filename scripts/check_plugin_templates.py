# coding: utf-8
"""Validate contribution templates (G13).

Usage::

    python scripts/check_plugin_templates.py
    python scripts/check_plugin_templates.py --json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
ROOT = os.path.dirname(PKG)
for path in (ROOT, PKG):
    if path not in sys.path:
        sys.path.insert(0, path)

from minibt.desk import plugin_templates as _templates  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--base-dir', default='')
    args = parser.parse_args(argv)
    result = _templates.validate_all_templates(args.base_dir)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for kind, row in result['templates'].items():
            state = 'OK  ' if row['ok'] else 'FAIL'
            print(f'{state} template/{kind}')
            for error in row['errors']:
                print(f'     - {error}')
        for name in result.get('fixtures') or {}:
            print(f'OK   fixture/{name}')
        if not result['ok']:
            print('FAILED')
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
