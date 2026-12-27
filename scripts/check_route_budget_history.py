#!/usr/bin/env python
"""P3-3: 对比当前 route-budget JSON 与基线（仅在超出阈值 / 基线时报警）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def compare(current: dict, baseline: dict, *, max_growth_pct: float = 3.0) -> dict:
    base_rows = {item.get('name'): item for item in baseline.get('entries', [])}
    rows = []
    ok = bool(current.get('ok', True))
    for item in current.get('entries', []):
        name = item.get('name')
        size = item.get('size_kb')
        old = (base_rows.get(name) or {}).get('size_kb')
        delta = None
        if size is not None and old:
            delta = round((float(size) - float(old)) / float(old) * 100.0, 2)
            if delta > max_growth_pct:
                ok = False
        rows.append({'name': name, 'size_kb': size, 'baseline_kb': old,
                     'growth_pct': delta, 'ok': item.get('ok', True)})
    return {'ok': ok, 'max_growth_pct': max_growth_pct, 'entries': rows}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--current', default='benchmarks/route-budget.json')
    parser.add_argument('--baseline', default='benchmarks/route_budget_baseline.json')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--max-growth-pct', type=float, default=3.0)
    args = parser.parse_args(argv)
    cur_path, base_path = Path(args.current), Path(args.baseline)
    if not cur_path.is_file() or not base_path.is_file():
        print('[skip] route budget current/baseline json missing')
        return 0
    report = compare(json.loads(cur_path.read_text(encoding='utf-8')),
                     json.loads(base_path.read_text(encoding='utf-8')),
                     max_growth_pct=args.max_growth_pct)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"route budget history: {'OK' if report['ok'] else 'FAILED'}")
        for row in report['entries']:
            if row['growth_pct'] is not None:
                print(f"  {row['name']}: {row['size_kb']} KB "
                      f"({row['growth_pct']:+.2f}%)")
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
