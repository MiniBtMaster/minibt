"""运行 P0 快速测试子集（架构护栏 + 核心优化回归 + 本地 CSV/时间口径）。

用法::

    python scripts/run_fast_tests.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FAST_TESTS = (
    'tests/test_arch_imports.py',
    'tests/test_arch_ratchet.py',
    'tests/test_minibt_p0_optimization.py',
    'tests/test_minibt_golden.py',
    'tests/test_minibt_chart_model_snapshots.py',
    'tests/test_minibt_p1_contracts.py',
    'tests/test_minibt_p1_acceptance.py',
    'tests/test_minibt_p2_repro.py',
    'tests/test_minibt_p2_services.py',
    'tests/test_minibt_p2_execution.py',
    'tests/test_minibt_p2_plugins.py',
    'tests/test_minibt_p2_profiles.py',
    'tests/test_minibt_p3_governance.py',
    'tests/test_minibt_local_csv_time.py',
    'tests/test_public_api.py',
)


def main() -> int:
    cmd = [sys.executable, '-m', 'pytest', '-q', *FAST_TESTS]
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == '__main__':
    raise SystemExit(main())
