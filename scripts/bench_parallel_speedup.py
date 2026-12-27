#!/usr/bin/env python
"""真实策略参数网格并行加速基准（1 核 vs N 核）。

    python scripts/bench_parallel_speedup.py --tasks 4 --workers 4
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--tasks', type=int, default=4)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--out', default=None)
    parser.add_argument('--min-warm-speedup', type=float, default=0.0)
    args = parser.parse_args(argv)
    from minibt import Bt, Config, LocalDatas, Strategy
    from minibt.parallel import ParallelExecutor, run_param_grid

    class _Heavy(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)
        params = dict(k=1)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ma = self.data.close.sma(20)
            self.ema = self.data.close.ema(20)
            self.rsi = self.data.close.rsi(14)
            self.atr = self.data.close.atr(14)
            self.macd = self.data.close.macd()
            self.bb = self.data.close.bbands()
            self.cci = self.data.close.cci(10)
            self.stoch = self.data.close.stoch()
            self.adx = self.data.close.adx(14)
            self.kdj = self.data.close.kdj()

        def next(self):
            pass

    grid = [{'k': index + 1} for index in range(max(1, int(args.tasks)))]
    workers = max(1, int(args.workers))
    seq_start = time.perf_counter()
    seq = run_param_grid(_Heavy, grid, n_jobs=1, seed=1)
    seq_sec = time.perf_counter() - seq_start
    par_start = time.perf_counter()
    par = run_param_grid(_Heavy, grid, n_jobs=workers, seed=1)
    par_sec = time.perf_counter() - par_start
    with ParallelExecutor(n_jobs=workers) as executor:
        executor.map(abs, [0])          # warm up worker pool / imports
        warm_start = time.perf_counter()
        warm = run_param_grid(_Heavy, grid, seed=1, executor=executor)
        warm_sec = time.perf_counter() - warm_start
    same = ([item['final_equity'] for item in seq]
            == [item['final_equity'] for item in par]
            == [item['final_equity'] for item in warm])
    speedup = (seq_sec / par_sec) if par_sec > 0 else 0.0
    warm_speedup = (seq_sec / warm_sec) if warm_sec > 0 else 0.0
    payload = {
        'tasks': len(grid), 'workers': workers,
        'sequential_sec': round(seq_sec, 3),
        'parallel_sec': round(par_sec, 3),
        'speedup': round(speedup, 2),
        'warm_parallel_sec': round(warm_sec, 3),
        'warm_speedup': round(warm_speedup, 2),
        'deterministic': same,
        'min_warm_speedup': float(args.min_warm_speedup),
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + '\n', encoding='utf-8')
    print(text)
    passed = same and (not args.min_warm_speedup
                       or warm_speedup >= args.min_warm_speedup)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
