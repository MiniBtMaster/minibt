#!/usr/bin/env python
"""P5-5: compare current client budget JSON with baseline (growth threshold)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--current', default='benchmarks/client-budget.json')
    parser.add_argument('--baseline', default='benchmarks/client_budget_baseline.json')
    parser.add_argument('--max-growth-pct', type=float, default=5.0)
    args = parser.parse_args(argv)
    cur, base = Path(args.current), Path(args.baseline)
    if not cur.is_file() or not base.is_file():
        print('[skip] client budget current/baseline missing')
        return 0
    current = json.loads(cur.read_text(encoding='utf-8'))
    baseline = json.loads(base.read_text(encoding='utf-8'))
    base_rows = {(r.get('name'), r.get('metric')): r for r in baseline.get('checks', [])}
    failed = []
    for row in current.get('checks', []):
        old = base_rows.get((row.get('name'), row.get('metric')))
        if not old or not old.get('value'):
            continue
        growth = (float(row.get('value') or 0) / float(old['value']) - 1) * 100
        if growth > args.max_growth_pct:
            failed.append((row.get('name'), row.get('metric'), round(growth, 2)))
    if failed:
        print('client budget history FAILED: ' + str(failed), file=sys.stderr)
        return 1
    print('client budget history OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
