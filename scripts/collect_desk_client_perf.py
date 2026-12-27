#!/usr/bin/env python
"""Collect desk client perf artifact into benchmarks/desk_client_perf.json."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default=None)
    parser.add_argument('--out', default='benchmarks/desk_client_perf.json')
    parser.add_argument('--check', action='store_true',
                        help='按 longtask / chart open / source-to-screen 预算校验')
    args = parser.parse_args(argv)
    source = args.source or os.environ.get('MINIBT_DESK_CLIENT_PERF_FILE') or ''
    if not source:
        for candidate in (Path.home() / '.minibt' / 'client_perf.json',
                          Path.home() / '.minibt' / 'desk_client_perf.json'):
            if candidate.is_file():
                source = str(candidate)
                break
    if not source or not Path(source).is_file():
        print(f'[skip] client perf source not found: {source or "(env MINIBT_DESK_CLIENT_PERF_FILE)"}')
        return 0
    raw = json.loads(Path(source).read_text(encoding='utf-8'))
    if isinstance(raw, list):
        raw = {'metrics': raw}
    if not isinstance(raw, dict):
        raise SystemExit('client perf artifact must be a JSON object or list')
    metrics = raw.get('metrics')
    if metrics is None:
        metrics = [raw]
    elif isinstance(metrics, dict):
        metrics = [metrics]
    if not isinstance(metrics, list):
        raise SystemExit('client perf metrics must be list or object')
    allowed = {'longtask_p99_ms', 'chart_open_ms',
               'source_to_screen_p99_ms'}
    for item in metrics:
        if not isinstance(item, dict):
            raise SystemExit('client perf metric entry must be object')
        for key in allowed:
            if key in item and item[key] is not None:
                try:
                    float(item[key])
                except (TypeError, ValueError):
                    raise SystemExit(f'client perf {key} must be numeric')
    raw['metrics'] = metrics
    raw.setdefault('schema', 1)
    raw.setdefault('source', source)
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + '\n',
                      encoding='utf-8')
    print(f'client perf written: {target}')
    if args.check:
        budgets = {'longtask_p99_ms': 50.0, 'chart_open_ms': 500.0,
                   'source_to_screen_p99_ms': 100.0}
        over = []
        for item in raw.get('metrics') or []:
            for key, limit in budgets.items():
                if key in item and item[key] is not None:
                    value = float(item[key])
                    if value > limit:
                        over.append(f'{key}={value}>{limit}')
        if over:
            print('client perf budget FAILED: ' + ', '.join(over),
                  file=sys.stderr)
            return 1
        print('client perf budget OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
