#!/usr/bin/env python
"""P3 acceptance artifact check (docs, governance artifacts, budget baselines)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    'benchmarks/P3_ACCEPTANCE.md',
    'benchmarks/P3_PROGRESS.md',
    'benchmarks/plugin_index.json',
    'benchmarks/plugin_index.json',
    'benchmarks/route_budget_baseline.json',
    'benchmarks/desk_client_perf.json',
    'benchmarks/order-events-demo.json',
    'benchmarks/lookahead-demo.json',
    'benchmarks/governance-report.md',
    'minibt_docs/docs/architecture/p3-desk-facade.md',
    'minibt_docs/docs/architecture/license-matrix.md',
    'minibt_docs/docs/architecture/p3-release-notes.md',
]


def main() -> int:
    missing = [item for item in REQUIRED if not (ROOT / item).is_file()]
    if missing:
        print('missing P3 artifacts: ' + ', '.join(missing), file=sys.stderr)
        return 1
    plugin = json.loads((ROOT / 'benchmarks/plugin_index.json').read_text(
        encoding='utf-8'))
    budget = json.loads((ROOT / 'benchmarks/route_budget_baseline.json').read_text(
        encoding='utf-8'))
    if not plugin.get('count'):
        print('plugin_index empty', file=sys.stderr)
        return 1
    if not budget.get('ok'):
        print('route budget baseline not ok', file=sys.stderr)
        return 1
    report = (ROOT / 'benchmarks/governance-report.md').read_text(
        encoding='utf-8')
    for section in ('## Repro Artifacts', '## Lookahead',
                    '## Order Events', '## Metadata'):
        if section not in report:
            print(f'governance report missing: {section}', file=sys.stderr)
            return 1
    print(f"P3 acceptance OK ({len(REQUIRED)} artifacts)")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
