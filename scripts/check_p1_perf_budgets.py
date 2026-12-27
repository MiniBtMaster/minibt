#!/usr/bin/env python
"""P1 nightly 性能预算检查（读取各基准 JSON，硬阈值失败）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str | None) -> dict | None:
    if not path:
        return None
    target = Path(path)
    if not target.is_file():
        return None
    return json.loads(target.read_text(encoding='utf-8'))


def main(argv: list[str] | None = None) -> int:
    args = list(argv or sys.argv[1:])
    paths = {
        'data': args[0] if len(args) > 0 else None,
        'backtest': args[1] if len(args) > 1 else None,
        'desk': args[2] if len(args) > 2 else None,
        'incremental': args[3] if len(args) > 3 else None,
        'parallel': args[4] if len(args) > 4 else None,
    }
    problems: list[str] = []
    data = _load(paths['data'])
    if data is not None:
        if float(data.get('cold_read_ms', 0)) > 5000.0:
            problems.append(f"data cold_read_ms={data.get('cold_read_ms')} > 5000")
        if float(data.get('hot_read_median_ms', 0)) > 100.0:
            problems.append(f"data hot_read_median_ms={data.get('hot_read_median_ms')} > 100")
        if data.get('rss_mb') is not None and float(data['rss_mb']) > 1500.0:
            problems.append(f"data rss_mb={data['rss_mb']} > 1500")
    backtest = _load(paths['backtest'])
    if backtest is not None:
        bars = int(backtest.get('bars') or 0)
        limit = 10000.0 if bars >= 1_000_000 else 5000.0
        if float(backtest.get('elapsed_ms', 0)) > limit:
            problems.append(
                f"backtest elapsed_ms={backtest.get('elapsed_ms')} > {limit} for bars={bars}")
        if backtest.get('rss_mb') is not None and float(backtest['rss_mb']) > 1000.0:
            problems.append(f"backtest rss_mb={backtest['rss_mb']} > 1000")
    desk = _load(paths['desk'])
    if desk is not None and float(desk.get('p99_ms', 999)) > 20.0:
        problems.append(f"desk tick p99_ms={desk.get('p99_ms')} > 20")
    incr = _load(paths['incremental'])
    if incr is not None:
        p99 = float((incr.get('incremental') or {}).get('p99_ms', 999))
        if p99 > 30.0:
            problems.append(f"incremental p99_ms={p99} > 30")
    parallel = _load(paths['parallel'])
    if parallel is not None:
        if not parallel.get('deterministic'):
            problems.append('parallel result not deterministic')
        if int(parallel.get('tasks') or 0) >= 8 and float(parallel.get('warm_speedup') or 0) < 2.5:
            problems.append(
                f"parallel warm_speedup={parallel.get('warm_speedup')} < 2.5")
    if problems:
        print('P1 perf budgets FAILED:')
        for item in problems:
            print(' -', item)
        return 1
    print('P1 perf budgets OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
