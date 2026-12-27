"""Verify the generated English static site is consistent (skip if markdown missing)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "minibt" / "scripts" / "build_en_docs.py"
SITE = ROOT / "minibt" / "docs" / "en" / "site"


def test_build_en_docs_site():
    pytest.importorskip("markdown")
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=str(ROOT),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60)
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    index = (SITE / "index.html").read_text(encoding="utf-8")
    search = (SITE / "search.html").read_text(encoding="utf-8")
    assert "On this page" in (SITE / "quickstart-backtest.html").read_text(encoding="utf-8")
    assert "const IDX=" in search and "ArrowDown" in search and "No matches" in search
    assert "Search" in index and "Visual overview" in index
