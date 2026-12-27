#!/usr/bin/env python
"""百万行 CSV 冷/热读 / 内存基准（可选脚本，不进 quick bench）。

    python scripts/bench_data_scale.py --rows 1000000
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
    parser.add_argument('--rows', type=int, default=1_000_000)
    parser.add_argument('--out', default=None)
    args = parser.parse_args(argv)
    import numpy as np
    import pandas as pd
    from minibt.data.tools import DataString, clear_dataframe_cache

    rows = int(args.rows)
    times = pd.date_range('2020-01-01', periods=rows, freq='min')
    rng = np.random.default_rng(42)
    close = 100.0 + np.cumsum(rng.normal(0, 0.1, rows))
    frame = pd.DataFrame({
        'datetime': times.strftime('%Y-%m-%d %H:%M:%S'),
        'open': close, 'high': close + 0.5, 'low': close - 0.5,
        'close': close, 'volume': rng.integers(1, 1000, rows),
    })
    with tempfile.TemporaryDirectory(prefix='minibt-scale-') as folder:
        path = Path(folder) / f'scale_{rows}.csv'
        write_start = time.perf_counter()
        frame.to_csv(path, index=False)
        write_ms = (time.perf_counter() - write_start) * 1000.0
        target = DataString(str(path))
        clear_dataframe_cache()
        cold_start = time.perf_counter()
        loaded = target.dataframe
        cold_ms = (time.perf_counter() - cold_start) * 1000.0
        if loaded is None or len(loaded) != rows:
            print('读取结果行数异常', 0 if loaded is None else len(loaded))
            return 1
        hot_samples = []
        for _ in range(3):
            start = time.perf_counter()
            target.dataframe
            hot_samples.append((time.perf_counter() - start) * 1000.0)
        rss_mb = None
        try:
            import psutil
            rss_mb = round(psutil.Process().memory_info().rss / 1024 / 1024, 1)
        except Exception:                                        # noqa: BLE001
            pass
        result = {
            'rows': rows,
            'file_mb': round(path.stat().st_size / 1024 / 1024, 2),
            'write_ms': round(write_ms, 1),
            'cold_read_ms': round(cold_ms, 1),
            'hot_read_median_ms': round(sorted(hot_samples)[len(hot_samples) // 2], 2),
            'rss_mb': rss_mb,
        }
        text = json.dumps(result, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(text + '\n', encoding='utf-8')
        print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
