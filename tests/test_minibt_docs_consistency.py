"""Docs/asset consistency checks for the minibt package (see scripts/check_docs.py)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "minibt" / "scripts" / "check_docs.py"


def test_minibt_docs_links_and_samples():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=60)
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert "OK" in result.stdout
