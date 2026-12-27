"""P2-1 巨类拆分护栏：文件行数不能超过 architecture_baseline.json。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_architecture_line_ratchet_passes():
    script = ROOT / 'scripts' / 'check_arch_ratchet.py'
    baseline = ROOT / 'benchmarks' / 'architecture_baseline.json'
    assert script.is_file() and baseline.is_file()
    proc = subprocess.run([sys.executable, str(script), '--check'],
                          cwd=str(ROOT), capture_output=True, text=True,
                          encoding='utf-8', errors='replace')
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(baseline.read_text(encoding='utf-8'))
    assert 'limits' in data and data['limits']
