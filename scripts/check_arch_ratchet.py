#!/usr/bin/env python
"""P2-1 巨类行数棘轮：只允许下降，不允许新增膨胀。

    python scripts/check_arch_ratchet.py --check
    python scripts/check_arch_ratchet.py --write
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'benchmarks' / 'architecture_baseline.json'
TARGETS = (
    'minibt/core.py',
    'minibt/indicators/core.py',
    'minibt/indicators/base.py',
    'minibt/strategy/base.py',
    'minibt/strategy/realtime.py',
    'minibt/desk/app.py',
)


def current_lines() -> dict[str, int]:
    out = {}
    for rel in TARGETS:
        path = ROOT / rel
        out[rel] = len(path.read_text(encoding='utf-8').splitlines()) if path.is_file() else 0
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    current = current_lines()
    if args.write or not BASELINE.is_file():
        payload = {'schema': 1, 'limits': current}
        BASELINE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n',
                            encoding='utf-8')
        print(f'arch ratchet written: {BASELINE}')
        return 0
    baseline = json.loads(BASELINE.read_text(encoding='utf-8')).get('limits') or {}
    problems = []
    for rel, count in current.items():
        limit = int(baseline.get(rel, count))
        if count > limit:
            problems.append(f'{rel}: {count} > limit {limit} (+{count - limit})')
    if problems:
        print('architecture ratchet FAILED:')
        for item in problems:
            print(' -', item)
        return 1
    print('architecture ratchet OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
