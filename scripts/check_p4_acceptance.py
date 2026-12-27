#!/usr/bin/env python
"""P4 acceptance / 2.0 readiness check."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    'minibt/deprecations.py',
    'benchmarks/P4_ROADMAP.md',
    'benchmarks/P4_PROGRESS.md',
    'benchmarks/P4_ACCEPTANCE.md',
    'scripts/check_p4_compat.py',
    'scripts/compare_governance_reports.py',
    'benchmarks/governance-report.md',
    'benchmarks/governance_baseline.json',
    'minibt_docs/docs/architecture/p3-migration.md',
    'minibt_docs/docs/architecture/p4-release-notes.md',
    'benchmarks/route_budget_baseline.json',
    'benchmarks/desk_client_perf.json',
]


def main() -> int:
    missing = [item for item in REQUIRED if not (ROOT / item).is_file()]
    if missing:
        print('missing P4 artifacts: ' + ', '.join(missing), file=sys.stderr)
        return 1
    changelog = (ROOT / 'minibt_docs/docs/changelog.md').read_text(
        encoding='utf-8')
    if '## [P4 准备]' not in changelog:
        print('changelog missing P4 section', file=sys.stderr)
        return 1
    plugin = json.loads((ROOT / 'benchmarks/plugin_index.json').read_text(
        encoding='utf-8'))
    budget = json.loads((ROOT / 'benchmarks/route_budget_baseline.json').read_text(
        encoding='utf-8'))
    if not plugin.get('count') or not budget.get('ok'):
        print('P4 plugin/budget artifact invalid', file=sys.stderr)
        return 1
    print(f'P4 acceptance OK ({len(REQUIRED)} artifacts)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
