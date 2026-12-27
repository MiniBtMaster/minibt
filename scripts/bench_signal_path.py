#!/usr/bin/env python
"""信号/向量化路径基准与结果契约检查（P1-4）。

    python scripts/bench_signal_path.py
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
    parser.add_argument('--out', default=None)
    parser.add_argument('--repro-out', default=None)
    parser.add_argument('--result-out', default=None,
                        help='额外写出 BacktestResult 结果 JSON')
    parser.add_argument('--as-of', default=None,
                        help='PIT as_of 截断时间')
    args = parser.parse_args(argv)
    from minibt import Config, LocalDatas, Strategy, run_backtest

    class _Signals(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            fast = self.data.close.sma(5)
            slow = self.data.close.sma(20)
            self.bt_from_signals(
                fast.cross_up(slow),
                -(fast.cross_down(slow)),
            )

        def next(self):
            pass

    started = time.perf_counter()
    result = run_backtest(_Signals, as_of=args.as_of)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    payload = {
        'bars': result.bars,
        'elapsed_ms': round(elapsed_ms, 1),
        'trade_count': result.trade_count,
        'final_equity': round(result.final_equity, 2),
        'has_metrics': bool(result.metrics),
        'data_fingerprint': result.data_fingerprint[:20],
        'result_fingerprint': result.reproducibility()['result_fingerprint'],
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + '\n', encoding='utf-8')
    if args.repro_out:
        result.save_repro(args.repro_out)
    if args.result_out:
        result.save(args.result_out, format='json')
    print(text)
    return 0 if (result.bars == 10000 and result.metrics
                 and result.trade_count > 0) else 1


if __name__ == '__main__':
    raise SystemExit(main())
