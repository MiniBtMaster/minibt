"""Asset audit: docs/assets referenced in docs and covered by MANIFEST.in."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "minibt" / "scripts" / "audit_assets.py"


def test_minibt_assets_audit():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=60)
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert "OK" in result.stdout
