#!/usr/bin/env python
"""CI 基准护栏：黄金结果 + 快速性能基准 + 惰性导入红线。

用法::

    python scripts/check_minibt_baselines.py
    python scripts/check_minibt_baselines.py --out benchmarks/current.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from minibt.regression import (GOLDEN_PATH, build_golden_results,  # noqa: E402
                               compare_golden)


def _check_golden() -> list[str]:
    if not GOLDEN_PATH.is_file():
        return [f'缺少黄金基线：{GOLDEN_PATH}']
    golden = json.loads(GOLDEN_PATH.read_text(encoding='utf-8'))
    current = build_golden_results(extended=False)
    cmp_golden = dict(golden)
    if 'extended' not in current:
        cmp_golden.pop('extended', None)
    return compare_golden(current, cmp_golden)


def _check_bench(report: dict) -> list[str]:
    problems: list[str] = []
    metrics = {item['name']: item for item in report.get('metrics', [])}

    def require(name):
        item = metrics.get(name)
        if item is None:
            problems.append(f'基准缺少指标：{name}')
        return item

    for required in ('import minibt', 'import KLine', 'import Bt',
                     'data csv cold read', 'data csv hot read',
                     'backtest empty 10k'):
        require(required)
    if metrics.get('import minibt', {}).get('loaded_modules'):
        heavy = set(metrics['import minibt']['loaded_modules'])
        forbidden = {'torch', 'PyQt6', 'bokeh', 'tqsdk', 'pandas'}
        bad = sorted(heavy & forbidden)
        if bad:
            problems.append(f'import minibt 加载了重依赖：{bad}')
    kline_loaded = set(metrics.get('import KLine', {}).get('loaded_modules', []))
    bad = sorted(kline_loaded & {
        'minibt.indicators.tradingview', 'minibt.indicators.wickra',
        'torch', 'PyQt6', 'bokeh', 'tqsdk'})
    if bad:
        problems.append(f'import KLine 不应加载：{bad}')
    cold = metrics.get('data csv cold read', {}).get('value')
    hot = metrics.get('data csv hot read', {}).get('value')
    if cold is not None and hot is not None:
        if hot >= cold:
            problems.append(
                f'CSV 热读未快于冷读：hot={hot}ms cold={cold}ms')
        if hot > 5.0:
            problems.append(f'CSV 热读过慢：{hot}ms (>5ms)')
    empty = metrics.get('backtest empty 10k', {})
    if empty and empty.get('final_equity') != 1000000.0:
        problems.append(
            f'空策略最终权益异常：{empty.get("final_equity")}')
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=None,
                        help='把此次快速基准 JSON 写到文件')
    parser.add_argument('--skip-golden', action='store_true')
    args = parser.parse_args(argv)

    problems: list[str] = []
    if not args.skip_golden:
        problems += _check_golden()

    from minibt.bench import collect_report
    report = collect_report(quick=True)
    problems += _check_bench(report)
    if args.out:
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                        encoding='utf-8')
    if problems:
        print('minibt baselines FAILED:')
        for item in problems[:40]:
            print(' -', item)
        return 1
    print('minibt baselines OK '
          f'({len(report.get("metrics", []))} quick bench metrics)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
