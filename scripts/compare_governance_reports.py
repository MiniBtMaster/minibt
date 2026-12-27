#!/usr/bin/env python
"""P4-4: compare two governance-report JSON snapshots (or markdown presence)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def compare(left: dict, right: dict) -> dict:
    diffs = []
    for key in sorted(set(left) | set(right)):
        if key in ('markdown',):
            continue
        if left.get(key) != right.get(key):
            diffs.append({'field': key, 'left': left.get(key),
                          'right': right.get(key)})
    return {'ok': not diffs, 'diffs': diffs}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('left')
    parser.add_argument('right')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--allow-diff', action='store_true')
    args = parser.parse_args(argv)
    lp, rp = Path(args.left), Path(args.right)
    if not lp.is_file() or not rp.is_file():
        print('[skip] governance report snapshot missing')
        return 0
    report = compare(json.loads(lp.read_text(encoding='utf-8')),
                     json.loads(rp.read_text(encoding='utf-8')))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print('governance reports: ' + ('OK' if report['ok'] else 'DIFF'))
        for item in report['diffs']:
            print(f"  {item['field']}: {item['left']} -> {item['right']}")
    if report['ok'] or args.allow_diff:
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
