#!/usr/bin/env python
"""P3 release docs / acceptance consistency check."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [
    'minibt_docs/docs/architecture/p3-release-notes.md',
    'minibt_docs/docs/architecture/p3-desk-facade.md',
    'minibt_docs/docs/architecture/license-matrix.md',
    'benchmarks/P3_ACCEPTANCE.md',
    'minibt_docs/docs/architecture/p3-migration.md',
]


def main() -> int:
    missing = [item for item in DOCS if not (ROOT / item).is_file()]
    if missing:
        print('missing P3 docs: ' + ', '.join(missing), file=sys.stderr)
        return 1
    nav = (ROOT / 'minibt_docs/mkdocs.yml').read_text(encoding='utf-8')
    for item in ('p3-release-notes.md', 'p3-desk-facade.md',
                 'license-matrix.md', 'p3-migration.md'):
        if item not in nav:
            print(f'mkdocs nav missing: {item}', file=sys.stderr)
            return 1
    changelog = (ROOT / 'minibt_docs/docs/changelog.md').read_text(
        encoding='utf-8')
    if 'P3 硬化' not in changelog:
        print('changelog missing P3 section', file=sys.stderr)
        return 1
    notes = (ROOT / DOCS[0]).read_text(encoding='utf-8')
    for keyword in ('LifecycleCommands', 'StateCommands', 'PluginAdminCommands',
                    'AuditedVenue', 'order_events_markdown',
                    'verify_repro_artifacts', 'license-matrix'):
        if keyword not in notes:
            print(f'release notes missing: {keyword}', file=sys.stderr)
            return 1
    print('P3 release docs OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
