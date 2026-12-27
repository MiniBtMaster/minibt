"""黄金结果基线回归（数据 / 指标 / 回测）✓"""
from __future__ import annotations

import json
import pathlib

import pytest

from minibt.regression import (GOLDEN_PATH, build_golden_results,
                               compare_golden)

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.mark.data
def test_golden_results_match_baseline():
    assert GOLDEN_PATH.is_file(), (
        f'缺少黄金基线 {GOLDEN_PATH}，运行 python scripts/freeze_golden.py --write')
    golden = json.loads(GOLDEN_PATH.read_text(encoding='utf-8'))
    current = build_golden_results(extended=False)
    # 基线若包含 extended（教程策略）而本次未计算，则忽略该段
    golden_cmp = dict(golden)
    if 'extended' not in current:
        golden_cmp.pop('extended', None)
    mismatches = compare_golden(current, golden_cmp)
    assert not mismatches, '黄金结果发生变化：\n' + '\n'.join(mismatches[:30])
