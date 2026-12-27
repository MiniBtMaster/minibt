#!/usr/bin/env python
"""P3 CI governance check: fast tests / perf / governance / install / release."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github' / 'workflows'


def main() -> int:
    opt = (WORKFLOWS / 'minibt-optimization.yml').read_text(encoding='utf-8')
    matrix = (WORKFLOWS / 'install-matrix.yml').read_text(encoding='utf-8')
    release = (WORKFLOWS / 'release-repro.yml').read_text(encoding='utf-8')
    checks = {
        'fast tests': 'scripts/run_fast_tests.py' in opt,
        'perf budgets': 'check_p1_perf_budgets.py' in opt,
        'nightly governance': 'build_governance_report.py' in opt,
        'nightly governance diff': 'compare_governance_reports.py' in opt,
        'frontend budget job': 'frontend-budget:' in opt,
        'route budget json': 'node scripts/check-route-budget.mjs --json' in opt,
        'route budget history': 'check_route_budget_history.py' in opt,
        'longtask budget json': 'node scripts/check-longtask-budget.mjs --json' in opt,
        'client budget history': 'check_client_budget_history.py' in opt,
        'repro verify': 'verify_all_repro_artifacts.py' in opt,
        'install matrix python': "python-version: ['3.12', '3.13', '3.14']" in matrix,
        'install matrix 3.14 experimental': 'continue-on-error' in matrix,
        'install matrix extras': "extra: ['', 'desk', 'plot', 'research']" in matrix,
        'release repro': 'verify_all_repro_artifacts.py' in release,
        'release governance': 'build_governance_report.py' in release,
        'release readiness': 'check_p4_release_readiness.py' in release,
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        print('CI governance missing: ' + ', '.join(failed), file=sys.stderr)
        return 1
    print(f'CI governance OK ({len(checks)} checks)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
