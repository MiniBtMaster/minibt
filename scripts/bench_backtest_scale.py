#!/usr/bin/env python
"""大 bar 数回测吞吐基准（P1-2）。

    python scripts/bench_backtest_scale.py --bars 100000
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--bars', type=int, default=100_000)
    parser.add_argument('--out', default=None)
    parser.add_argument('--repro-out', default=None,
                        help='额外写出 BacktestResult 复现清单 JSON')
    parser.add_argument('--result-out', default=None,
                        help='额外写出 BacktestResult 结果 JSON（clips repro verify）')
    args = parser.parse_args(argv)
    import numpy as np
    import pandas as pd
    from minibt import Bt, Config, Strategy
    from minibt.data.tools import DataString

    rows = max(100, int(args.bars))
    times = pd.date_range('2026-01-01', periods=rows, freq='min')
    rng = np.random.default_rng(7)
    close = 100.0 + np.cumsum(rng.normal(0, 0.1, rows))
    frame = pd.DataFrame({
        'datetime': times.strftime('%Y-%m-%d %H:%M:%S'),
        'open': close, 'high': close + 0.5, 'low': close - 0.5,
        'close': close, 'volume': np.full(rows, 100.0),
    })
    with tempfile.TemporaryDirectory(prefix='minibt-bt-scale-') as folder:
        path = Path(folder) / f'bt_{rows}.csv'
        frame.to_csv(path, index=False)

        class _Empty(Strategy):
            config = Config(print_account=False, pprint=False, islog=False,
                            islogorder=False, take_time=False)

            def __init__(self):
                self.data = self.get_kline(DataString(str(path)))
                self.ma = self.data.close.sma(20)

            def next(self):
                pass

        started = time.perf_counter()
        bt = Bt(auto=False).addstrategy(_Empty).run(isplot=False)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        result = bt.result
        try:
            import psutil
            rss_mb = round(psutil.Process().memory_info().rss / 1024 / 1024, 1)
        except Exception:                                        # noqa: BLE001
            rss_mb = None
        payload = {
            'bars': rows,
            'elapsed_ms': round(elapsed_ms, 1),
            'loop_ms': result.timings.get('loop_ms'),
            'rss_mb': rss_mb,
            'trade_count': result.trade_count,
            'data_fingerprint': result.data_fingerprint[:20],
            'result_fingerprint': result.reproducibility()['result_fingerprint'],
        }
        if args.repro_out:
            result.save_repro(args.repro_out)
        if args.result_out:
            result.save(args.result_out, format='json')
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(text + '\n', encoding='utf-8')
        print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
