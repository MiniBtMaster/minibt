#!/usr/bin/env python
"""P5 readiness check: docs, plugin UI payload, order event report."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    required = [
        'benchmarks/P5_ROADMAP.md',
        'benchmarks/P5_PROGRESS.md',
        'minibt/desk/commands_plugins.py',
        'minibt/execution/audit.py',
        'jslib/src/desk/plugin-manager.ts',
        'jslib/test/plugin-manager.test.ts',
        'benchmarks/P5_ACCEPTANCE.md',
        'minibt_docs/docs/architecture/p5-release-notes.md',
        'benchmarks/client_budget_baseline.json',
        'benchmarks/governance_baseline.json',
        'benchmarks/route_budget_baseline.json',
    ]
    missing = [item for item in required if not (ROOT / item).is_file()]
    if missing:
        print('missing P5 artifacts: ' + ', '.join(missing), file=sys.stderr)
        return 1
    changelog = (ROOT / 'minibt_docs/docs/changelog.md').read_text(
        encoding='utf-8')
    if '## [P5 生态与规模化]' not in changelog:
        print('changelog missing P5 section', file=sys.stderr)
        return 1
    from minibt.desk.app import Desk
    if not callable(getattr(Desk, 'plugin_manager_ui_payload', None)):
        print('missing plugin_manager_ui_payload', file=sys.stderr)
        return 1
    if not callable(getattr(Desk, 'plugin_manager_validate_index', None)):
        print('missing plugin_manager_validate_index', file=sys.stderr)
        return 1
    print('P5 readiness OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
