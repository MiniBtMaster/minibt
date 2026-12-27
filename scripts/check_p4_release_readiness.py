#!/usr/bin/env python
"""P4 one-shot release readiness check (P3/P4 acceptance + compat + CI)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = [
    'scripts/check_p3_acceptance.py',
    'scripts/check_p4_acceptance.py',
    'scripts/check_p4_compat.py',
    'scripts/check_p3_release_docs.py',
    'scripts/check_ci_governance.py',
    'scripts/check_install_profiles.py',
    'scripts/check_license_matrix.py',
    'scripts/check_p5_acceptance.py',
]


def main() -> int:
    failed = []
    for script in CHECKS:
        proc = subprocess.run([sys.executable, str(ROOT / script)],
                              cwd=str(ROOT), capture_output=True, text=True)
        if proc.returncode != 0:
            failed.append(script)
            print(f'FAIL {script}', file=sys.stderr)
            if proc.stderr:
                print(proc.stderr, file=sys.stderr)
            if proc.stdout:
                print(proc.stdout, file=sys.stderr)
    if failed:
        print('P4 release readiness FAILED: ' + ', '.join(failed),
              file=sys.stderr)
        return 1
    print(f'P4 release readiness OK ({len(CHECKS)} checks)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
