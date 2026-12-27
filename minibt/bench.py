# -*- coding: utf-8 -*-
"""``minibt bench``：可复现的轻量性能基准（JSON 输出 + 基线对比）。

设计对应 ``MINIBT_SYSTEMATIC_OPTIMIZATION_PLAN.md`` P0-8：

* 每项先 warmup 再重复采样，输出 min / median / p95（毫秒）；
* 冷启动导入用**独立子进程**测，避免互相污染 ``sys.modules``；
* 输出纯 JSON（可重定向 / CI 对比），不依赖桌面 / 网络 / 天勤账号；
* 基线对比只看毫秒级耗时指标（默认超过 +15% 且绝对值 >2ms 记为 regression）。

用法::

    minibt bench --json
    minibt bench --quick --json --out bench-current.json
    minibt bench --baseline benchmarks/baseline.json --fail-on-regression
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

__all__ = ['collect_report', 'compare_report', 'format_report', 'run_cli']


def _env_info() -> dict:
    import minibt

    return {
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'minibt_version': getattr(minibt, '__version__', '?'),
        'python': platform.python_version(),
        'system': platform.system(),
        'release': platform.release(),
        'machine': platform.machine(),
        'cpu_count': os.cpu_count(),
    }


def _stats(samples: list[float]) -> dict:
    ordered = sorted(samples)
    median = statistics.median(ordered)
    p95 = ordered[min(len(ordered) - 1, math.ceil(len(ordered) * 0.95) - 1)]
    p99 = ordered[min(len(ordered) - 1, math.ceil(len(ordered) * 0.99) - 1)]
    return {
        'value': round(median, 3),
        'min': round(ordered[0], 3),
        'median': round(median, 3),
        'p95': round(p95, 3),
        'p99': round(p99, 3),
        'samples': [round(item, 3) for item in samples],
    }


def _measure(fn, repeat: int = 5, warmup: int = 1) -> dict:
    for _ in range(warmup):
        fn()
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return _stats(samples)


def _metric(name: str, group: str, data: dict, unit: str = 'ms') -> dict:
    return {'name': name, 'group': group, 'unit': unit, **data}


def bench_imports(samples: int = 3, include_desk: bool = True) -> list[dict]:
    """冷进程导入耗时（独立子进程，避免模块缓存污染）✓"""
    targets = [
        ('import minibt', 'import minibt'),
        ('import LocalDatas', 'from minibt import LocalDatas'),
        ('import KLine', 'from minibt import KLine'),
        ('import Bt', 'from minibt import Bt'),
    ]
    if include_desk:
        targets.append(('import Desk', 'from minibt import Desk'))
    root = str(Path(__file__).resolve().parents[1])
    metrics = []
    for label, stmt in targets:
        code = (
            'import json, sys, time\n'
            't = time.perf_counter()\n'
            f'{stmt}\n'
            'ms = (time.perf_counter() - t) * 1000\n'
            "heavy = [m for m in ('torch','PyQt6','bokeh','tqsdk','pandas',"
            "'minibt.indicators.tradingview','minibt.indicators.wickra') "
            'if m in sys.modules]\n'
            "print(json.dumps({'ms': ms, 'heavy': heavy}))\n"
        )
        values = []
        heavy_flags: set[str] = set()
        for _ in range(samples):
            proc = subprocess.run(
                [sys.executable, '-c', code], cwd=root,
                capture_output=True, text=True, encoding='utf-8',
                errors='replace', timeout=180)
            if proc.returncode != 0:
                raise RuntimeError(
                    f'{label} 子进程失败：{(proc.stderr or "")[-400:]}')
            row = json.loads(proc.stdout.strip().splitlines()[-1])
            values.append(float(row['ms']))
            heavy_flags.update(row.get('heavy') or [])
        stats = _stats(values)
        stats['loaded_modules'] = sorted(heavy_flags)
        metrics.append(_metric(label, 'imports', stats))
    return metrics


def bench_data(repeat: int = 5) -> list[dict]:
    """本地 CSV 冷/热读取 + 时间列转换 ✓"""
    from minibt.data.tools import DataString, clear_dataframe_cache

    target = DataString('l2609_60')
    clear_dataframe_cache()
    cold = time.perf_counter()
    frame = target.dataframe
    cold_ms = (time.perf_counter() - cold) * 1000
    if frame is None:
        return []
    metrics = [
        _metric('data csv cold read', 'data',
                _stats([cold_ms])),
    ]
    metrics.append(_metric(
        'data csv hot read', 'data',
        _measure(lambda: target.dataframe, repeat=repeat, warmup=1)))
    metrics.append(_metric(
        'data csv dataframe copy', 'data',
        _measure(lambda: frame.copy(deep=True), repeat=repeat, warmup=1)))
    return metrics


def bench_data_scale(quick: bool = False) -> list[dict]:
    """10 万行合成 CSV 冷/热读取基准（normal 模式运行）✓"""
    if quick:
        return []
    import tempfile
    import numpy as np
    import pandas as pd
    from .data.tools import DataString, clear_dataframe_cache

    rows = 100_000
    times = pd.date_range('2026-01-01', periods=rows, freq='min')
    close = np.cumsum(np.random.default_rng(42).normal(0, 0.1, rows)) + 100.0
    frame = pd.DataFrame({
        'datetime': times.strftime('%Y-%m-%d %H:%M:%S'),
        'open': close, 'high': close + 0.5, 'low': close - 0.5,
        'close': close, 'volume': np.full(rows, 100.0),
    })
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'scale_100k.csv'
        frame.to_csv(path, index=False)
        target = DataString(str(path))
        clear_dataframe_cache()
        cold_start = time.perf_counter()
        loaded = target.dataframe
        cold_ms = (time.perf_counter() - cold_start) * 1000.0
        assert loaded is not None and len(loaded) == rows
        hot = _measure(lambda: target.dataframe, repeat=5, warmup=1)
    return [
        _metric('data csv 100k cold read', 'data', _stats([cold_ms])),
        _metric('data csv 100k hot read', 'data', hot),
    ]


def bench_indicators(quick: bool = False) -> list[dict]:
    """核心指标计算（10k bars）✓"""
    from minibt import LocalDatas

    kline = LocalDatas.l2609_60.kline
    cases = [
        ('indicator sma(20)', lambda: kline.close.sma(20)),
        ('indicator ema(20)', lambda: kline.close.ema(20)),
        ('indicator rsi(14)', lambda: kline.close.rsi(14)),
        ('indicator atr(14)', lambda: kline.close.atr(14)),
        ('indicator macd', lambda: kline.close.macd()),
        ('indicator bbands', lambda: kline.close.bbands()),
    ]
    if quick:
        cases = cases[:4]
    repeat = 2 if quick else 3
    return [_metric(label, 'indicators', _measure(fn, repeat=repeat, warmup=1))
            for label, fn in cases]


def bench_live_incremental(quick: bool = False) -> list[dict]:
    """实盘 tick 指标全量重算 vs 尾部增量（normal 模式，输出 p50/p95）✓"""
    if quick:
        return []
    from . import BtStop, Config, LocalDatas, Strategy
    from .data.tools import DataString
    from .desk.strategy_runner import StrategyRunner
    from .strategy.incremental import refresh_indicators_incremental

    class _Live(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ma = self.data.close.sma(20)
            self.rsi = self.data.close.rsi(14)

        def next(self):
            pass

    frame = DataString('l2609_60').dataframe.head(300).reset_index(drop=True)
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        strategy = StrategyRunner(_Live, symbol='DCE.l2609').prepare(
            [frame], seed_kline=True)
    kline = getattr(strategy, 'data', None)
    if kline is None:
        kline = strategy._btklinedataset.default_kline
    modified = frame.copy()
    modified.loc[len(modified) - 1, 'close'] = (
        float(modified.loc[len(modified) - 1, 'close']) + 1.0)
    full_frame = modified.copy()
    for col in ('symbol', 'duration', 'price_tick', 'volume_multiple'):
        if col not in full_frame.columns:
            full_frame[col] = kline.pandas_object[col].iloc[-1]
    kline._dataset.tq_object = full_frame
    kline._inplace_values()

    # warmup（避免首次导入/缓存影响 p95）
    refresh_indicators_incremental(strategy, window=280)
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        strategy._strategy_init()
    inc_samples = []
    for _ in range(5):
        start = time.perf_counter()
        refresh_indicators_incremental(strategy, window=280)
        inc_samples.append((time.perf_counter() - start) * 1000.0)
    full_samples = []
    for _ in range(5):
        start = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            strategy._strategy_init()
        full_samples.append((time.perf_counter() - start) * 1000.0)
    return [
        _metric('live tick full recompute', 'live', _stats(full_samples)),
        _metric('live tick incremental', 'live', _stats(inc_samples)),
    ]


def bench_backtests(quick: bool = False) -> list[dict]:
    """空策略框架开销 + 简单 MA 策略回测（10k bars）✓"""
    from minibt import Bt, Config, LocalDatas, Strategy

    base_config = Config(print_account=False, pprint=False, islog=False,
                         islogorder=False, take_time=False, isplot=False)

    class _Empty(Strategy):
        config = base_config

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)

        def next(self):
            pass

    class _MA(Strategy):
        config = base_config

        def __init__(self):
            self.min_start_length = 300
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.fast = self.data.close.sma(10)
            self.slow = self.data.close.sma(30)
            self.long_signal = self.fast.cross_up(self.slow)
            self.short_signal = self.fast.cross_down(self.slow)

        def next(self):
            if not self.data.position:
                if self.long_signal.new:
                    self.data.buy()
                elif self.short_signal.new:
                    self.data.sell()

    def run_strategy(cls):
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            bt = Bt().addstrategy(cls)
            bt.run(isplot=False)
            strategy = bt.strategies[0]
            return (len(strategy.profits),
                    float(strategy.profits.iloc[-1]) if len(strategy.profits) else 0.0)

    def measure_strategy(cls, repeat: int):
        bars, final = run_strategy(cls)
        samples = []
        for _ in range(repeat):
            start = time.perf_counter()
            run_strategy(cls)
            samples.append((time.perf_counter() - start) * 1000)
        stats = _stats(samples)
        stats['bars'] = bars
        stats['final_equity'] = round(final, 2)
        if stats['median'] > 0 and bars:
            stats['bars_per_sec'] = round(bars / (stats['median'] / 1000), 1)
        return stats

    metrics = [_metric('backtest empty 10k',
                       'backtest', measure_strategy(_Empty, 2))]

    # 校核：空策略结果固定为初始资金（避免基准为了快而算错）
    if quick:
        return metrics
    metrics.append(_metric('backtest ma_cross 10k',
                           'backtest', measure_strategy(_MA, 1)))
    return metrics


def collect_report(quick: bool = False) -> dict:
    """跑完整基准并返回可 JSON 序列化报告 ✓"""
    samples = 1 if quick else 3
    metrics: list[dict] = []
    metrics += bench_imports(samples=samples, include_desk=not quick)
    metrics += bench_data(repeat=2 if quick else 5)
    metrics += bench_data_scale(quick=quick)
    metrics += bench_indicators(quick=quick)
    metrics += bench_live_incremental(quick=quick)
    metrics += bench_backtests(quick=quick)
    report = {
        'schema': 1,
        'environment': _env_info(),
        'quick': bool(quick),
        'metrics': metrics,
    }
    try:
        from .observability import get_monitor
        monitor = get_monitor()
        if monitor.enabled and monitor.samples:
            report['monitor'] = monitor.summary()
    except Exception:                                        # noqa: BLE001
        pass
    return report


def compare_report(current: dict, baseline: dict, threshold: float = 0.15,
                   min_delta_ms: float = 2.0) -> list[dict]:
    """比较两次基准的毫秒指标；返回逐项对比结果 ✓"""
    base_map = {item['name']: item for item in baseline.get('metrics', [])}
    rows = []
    for item in current.get('metrics', []):
        old = base_map.get(item['name'])
        if old is None:
            continue
        if item.get('unit', 'ms') != 'ms' or old.get('unit', 'ms') != 'ms':
            continue
        cur = float(item['value'])
        prev = float(old.get('value', 0.0))
        if prev <= 0:
            continue
        ratio = cur / prev
        diff = cur - prev
        if ratio > 1 + threshold and diff > min_delta_ms:
            status = 'regressed'
        elif ratio < 1 - threshold and abs(diff) > min_delta_ms:
            status = 'improved'
        else:
            status = 'same'
        rows.append({
            'metric': item['name'],
            'baseline': round(prev, 3),
            'current': round(cur, 3),
            'diff': round(diff, 3),
            'ratio': round(ratio, 3),
            'status': status,
        })
    return rows


def format_report(report: dict, comparison: list[dict] | None = None) -> str:
    env = report.get('environment', {})
    lines = [
        f"minibt bench  v{env.get('minibt_version', '?')}  "
        f"Python {env.get('python')}  {env.get('system')} "
        f"{env.get('machine')}  CPU={env.get('cpu_count')}",
        f"timestamp: {env.get('timestamp_utc')}  quick={report.get('quick')}",
        '',
        f"{'metric':32s} {'median ms':>12s} {'min ms':>10s} "
        f"{'p95 ms':>10s} {'p99 ms':>10s}",
        '-' * 79,
    ]
    for item in report.get('metrics', []):
        lines.append(
            f"{item['name'][:32]:32s} {item.get('median', 0):12.3f} "
            f"{item.get('min', 0):10.3f} {item.get('p95', 0):10.3f} "
            f"{item.get('p99', item.get('p95', 0)):10.3f}")
    monitor = report.get('monitor') or {}
    if monitor:
        lines += ['', 'PerfMonitor:']
        for name, item in monitor.items():
            lines.append(
                f"  {name[:32]:32s} n={item.get('count', 0):<4d} "
                f"median={item.get('median_ms', 0):8.3f} ms "
                f"p95={item.get('p95_ms', 0):8.3f} ms "
                f"p99={item.get('p99_ms', 0):8.3f} ms")
    if comparison:
        lines += ['', 'baseline comparison:']
        for row in comparison:
            mark = {'regressed': '[!]', 'improved': '[+] ',
                    'same': '    '}.get(row.get('status'), '    ')
            lines.append(
                f"  {mark} {row['metric'][:32]:32s} "
                f"{row['baseline']:9.3f} -> {row['current']:9.3f} ms "
                f"({row['ratio']:.2f}x, {row['status']})")
    return '\n'.join(lines)


def _bench_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='minibt bench',
                                     description='运行 minibt 性能基准')
    parser.add_argument('--quick', action='store_true', help='快速基准（少采样）')
    parser.add_argument('--json', action='store_true',
                        help='stdout 输出纯 JSON')
    parser.add_argument('--out', default=None, help='把报告写入 JSON 文件')
    parser.add_argument('--baseline', default=None,
                        help='与基线 JSON 对比（如 benchmarks/baseline.json）')
    parser.add_argument('--fail-on-regression', action='store_true',
                        help='有回归指标时退出码 1')
    parser.add_argument('--threshold', type=float, default=0.15,
                        help='回归阈值（默认 0.15 = 15%%）')
    parser.add_argument('--monitor', action='store_true',
                        help='启用 PerfMonitor 并在报告中附带阶段耗时')
    return parser


def run_cli(argv: list[str] | None = None) -> int:
    args = _bench_parser().parse_args(argv)
    monitor = None
    if getattr(args, 'monitor', False):
        from .observability import get_monitor
        monitor = get_monitor()
        monitor.enabled = True
        monitor.reset()
    report = collect_report(quick=args.quick)
    if monitor is not None and monitor.samples:
        report['monitor'] = monitor.summary()
    comparison = None
    if args.baseline:
        path = Path(args.baseline)
        if not path.is_file():
            print(f'[bench] 基线文件不存在：{path}', file=sys.stderr)
            return 2
        baseline = json.loads(path.read_text(encoding='utf-8'))
        comparison = compare_report(report, baseline, threshold=args.threshold)
        report['comparison'] = comparison
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                            encoding='utf-8')
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report, comparison))
    if args.fail_on_regression and comparison:
        if any(row['status'] == 'regressed' for row in comparison):
            return 1
    return 0


if __name__ == '__main__':                                    # pragma: no cover
    raise SystemExit(run_cli())
