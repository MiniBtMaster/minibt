#!/usr/bin/env python
"""实盘/回放增量指标 p50/p95/p99 对比（P1-3 / P1-8）。

    python scripts/bench_incremental_live.py --ticks 60
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _stats(samples: list[float]) -> dict:
    ordered = sorted(samples)
    n = len(ordered)

    def pct(q):
        return round(ordered[min(n - 1, math.ceil(n * q) - 1)], 3)

    return {
        'count': n,
        'p50_ms': round(statistics.median(ordered), 3),
        'p95_ms': pct(0.95),
        'p99_ms': pct(0.99),
        'max_ms': round(ordered[-1], 3),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--ticks', type=int, default=60)
    parser.add_argument('--out', default=None)
    args = parser.parse_args(argv)
    from minibt import Config, LocalDatas, Strategy
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner

    class _Live(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False,
                        replay_indicator_window=200)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ma = self.data.close.sma(20)
            self.ema = self.data.close.ema(20)
            self.rsi = self.data.close.rsi(14)
            self.atr = self.data.close.atr(14)
            self.macd = self.data.close.macd()
            self.bb = self.data.close.bbands()

        def next(self):
            pass

    frame = DataString('l2609_60').dataframe.head(400).reset_index(drop=True)

    def _run(incremental: bool):
        runner = StrategyRunner(_Live, symbol='DCE.l2609')
        with contextlib.redirect_stdout(io.StringIO()):
            strategy = runner.prepare([frame], seed_kline=True)
        strategy.incremental_indicators = bool(incremental)
        # 预热（首次构造临时 KLine / 懒加载不计入稳态）
        for index in range(5):
            warmed = frame.copy()
            warmed.loc[len(warmed) - 1, 'close'] = (
                float(frame['close'].iloc[-1]) + index * 0.25)
            runner.advance([warmed])
        samples = []
        modified = frame.copy()
        for index in range(max(1, args.ticks)):
            modified = modified.copy()
            modified.loc[len(modified) - 1, 'close'] = (
                float(frame['close'].iloc[-1]) + (index % 7) * 0.5)
            start = time.perf_counter()
            runner.advance([modified])
            samples.append((time.perf_counter() - start) * 1000.0)
        return _stats(samples)

    full = _run(False)
    incr = _run(True)
    speedup = (full['p95_ms'] / incr['p95_ms']
               if incr['p95_ms'] > 0 else 0.0)
    payload = {
        'ticks': args.ticks,
        'incremental': incr,
        'full': full,
        'p95_speedup': round(speedup, 2),
        'pass': bool(incr['p99_ms'] <= 30.0),
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + '\n', encoding='utf-8')
    print(text)
    return 0 if incr['p99_ms'] <= 30.0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
