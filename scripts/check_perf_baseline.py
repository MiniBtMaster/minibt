#!/usr/bin/env python
"""发布前性能基线检查：红线校验 + 与固定基线对比摘要。

用法::

    python scripts/check_perf_baseline.py
    python scripts/check_perf_baseline.py --write   # 复测后刷新基线
    python scripts/check_perf_baseline.py --fail-on-regression

默认读取 ``_ab_shell`` 下最近一次稳态快照，与
``_ab_shell/perf_baseline.json`` 对比并打印差异；任何红线失败返回 1。
仓库外（没有 ``_ab_shell`` 的 sdist 环境）会提示并返回 0。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AB_SHELL = ROOT / '_ab_shell'
SCRIPT = AB_SHELL / 'perf_baseline.py'
BASELINE = AB_SHELL / 'perf_baseline.json'


def _load_tool():
    spec = importlib.util.spec_from_file_location('perf_baseline', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', default=str(BASELINE),
                        help='固定基线 JSON（默认 _ab_shell/perf_baseline.json）')
    parser.add_argument('--folder', default=str(AB_SHELL),
                        help='稳态快照目录（默认 _ab_shell）')
    parser.add_argument('--write', action='store_true',
                        help='重新生成固定基线（复测后使用）')
    parser.add_argument('--fail-on-regression', action='store_true',
                        help='比旧基线变慢时返回 1')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args(argv)

    if not SCRIPT.is_file():
        if not args.quiet:
            print('[perf] 未找到 _ab_shell/perf_baseline.py，跳过基线检查')
        return 0
    tool = _load_tool()
    current = tool.collect_baseline(Path(args.folder))
    baseline_path = Path(args.baseline)

    if args.write:
        baseline_path.write_text(
            json.dumps(current, indent=2, ensure_ascii=False),
            encoding='utf-8')
        if not args.quiet:
            print(tool.format_report(current))
            print(f'baseline written: {baseline_path}')
        return 0 if current.get('pass') else 1

    previous = {}
    if baseline_path.is_file():
        try:
            previous = json.loads(baseline_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            previous = {}
    comparison = None
    if isinstance(previous, dict) and previous:
        comparison = tool.compare_baseline(current, previous)
    if not args.quiet:
        print(tool.format_report(current, comparison))
    regressed = [row for row in (comparison or [])
                 if row.get('status') == 'regressed']
    if not current.get('pass'):
        return 1
    if args.fail_on_regression and regressed:
        if not args.quiet:
            print('regressed metrics: '
                  + ', '.join(row['metric'] for row in regressed))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
