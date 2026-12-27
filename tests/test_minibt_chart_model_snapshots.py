"""ChartModel + 适配器结构快照回归（多合约/信号/蜡烛/表/带/VP）✓"""
from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / 'benchmarks' / 'chart_model_snapshots.json'
SCRIPT = ROOT / 'scripts' / 'freeze_chart_model_snapshots.py'


def _snapshot_module():
    spec = importlib.util.spec_from_file_location(
        'freeze_chart_model_snapshots', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.data
def test_chart_model_snapshots_match():
    assert SNAPSHOT.is_file(), (
        '缺少 ChartModel 快照文件，运行 '
        'python scripts/freeze_chart_model_snapshots.py --write')
    golden = json.loads(SNAPSHOT.read_text(encoding='utf-8'))
    current = _snapshot_module()._build_models()
    assert current == golden
