#!/usr/bin/env python
"""desk 8 格实时 tick 性能预算检查（P1-8：p99 <= 20ms）。

    python scripts/bench_desk_ticks.py --tabs 8 --ticks 40
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _Feed:
    kind = 'futures'
    channel = 'futures'
    api = None

    def __init__(self):
        import numpy as np
        import pandas as pd
        close = 3600 + np.arange(120, dtype=float)
        self.frame = pd.DataFrame({
            'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                         for i in range(120)],
            'open': close - 1, 'high': close + 2, 'low': close - 2,
            'close': close, 'volume': np.ones(120),
            'symbol': 'SHFE.demo', 'duration': 60,
            'price_tick': 1.0, 'volume_multiple': 10.0,
        })
        self.calls = []

    def available(self): return True
    def contracts(self, ins_class, exchange): return []
    def contracts_local(self, ins_class, exchange): return []
    def fill_names(self, symbols): return None
    def name_of(self, symbol): return symbol
    def quotes(self, keys): return []
    def spec(self, symbol): return None
    def valid_symbol(self, symbol): return True
    def set_visible(self, symbols): return None
    def set_charts(self, symbols): return None
    def warm(self): return None

    def klines(self, symbol, cycle, length=500):
        self.calls.append(symbol)
        return self.frame


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--tabs', type=int, default=8)
    parser.add_argument('--ticks', type=int, default=40)
    parser.add_argument('--out', default=None)
    args = parser.parse_args(argv)
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    desk.sent = []
    desk.sender = desk.sent.append
    feed = _Feed()
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    desk.no_service = False
    desk._booted = True
    symbols = [f'SHFE.rb{2610 + i:04d}' for i in range(args.tabs)]
    for symbol in symbols:
        desk.tabs[symbol] = {'feed': feed, 'cycle': 60, 'indicators': []}
    desk.ui_state = {'home': False, 'quote': False, 'chart': True,
                     'page': f'chart:{symbols[0]}', 'symbol': symbols[0]}
    try:
        # 预热：首次 tick 含懒加载 / 首帧对齐，不计入稳态预算
        for _ in range(5):
            desk.feed_windows().clear()
            desk._tick_at = 0.0
            desk.tick()
        desk._perf.reset()
        for _ in range(max(1, args.ticks)):
            desk.feed_windows().clear()
            desk._tick_at = 0.0
            desk.tick()
        report = desk.perf_report()
        row = (report.get('stats') or {}).get('tick.total') or {}
        p50 = float(row.get('p50_ms', 0.0))
        p95 = float(row.get('p95_ms', 0.0))
        p99 = float(row.get('p99_ms', 0.0))
        payload = {
            'tabs': args.tabs,
            'ticks': args.ticks,
            'p50_ms': p50,
            'p95_ms': p95,
            'p99_ms': p99,
            'pass': bool(p99 <= 20.0),
            'hidden_rotation_calls': sum(
                feed.calls.count(sym) for sym in symbols[1:]),
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(text + '\n', encoding='utf-8')
        print(text)
        return 0 if p99 <= 20.0 else 1
    finally:
        desk.close()


if __name__ == '__main__':
    raise SystemExit(main())
