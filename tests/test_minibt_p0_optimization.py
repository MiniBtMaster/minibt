"""P0系统性优化回归测试（2026-12-24）：

* 指标包惰性导入 / 第三方指标库按需加载 / `_EXT_SPECS` 拆分懒加载；
* 本地 CSV 解析缓存 + 时间列向量化（与 `time_to_datetime` 口径一致）；
* 回测账户历史轻量队列 / 空策略结果一致性；
* `minibt doctor --json` 与 `minibt bench` 基准对比工具。
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _kline_frame(rows: int = 8, close_offset: float = 0.0) -> pd.DataFrame:
    times = pd.date_range('2026-01-01', periods=rows, freq='min')
    return pd.DataFrame({
        'datetime': times.strftime('%Y-%m-%d %H:%M:%S'),
        'open': np.arange(rows, dtype=float) + 10.0 + close_offset,
        'high': np.arange(rows, dtype=float) + 11.0 + close_offset,
        'low': np.arange(rows, dtype=float) + 9.0 + close_offset,
        'close': np.arange(rows, dtype=float) + 10.5 + close_offset,
        'volume': np.full(rows, 100.0),
    })


@pytest.mark.unit
def test_indicator_package_is_lazy():
    code = (
        'import json, sys\n'
        'from minibt import KLine\n'
        'from minibt.indicators import TradingView, Wickra\n'
        'from minibt.indicators import KLine as KLine2\n'
        'import minibt.indicators as pkg\n'
        'import minibt.core as core\n'
        'import minibt\n'
        'ic = minibt.IndicatorClass\n'
        'out = {\n'
        '  "kline_same": KLine is KLine2,\n'
        '  "tradingview_loaded": "minibt.indicators.tradingview" in sys.modules,\n'
        '  "wickra_loaded": "minibt.indicators.wickra" in sys.modules,\n'
        '  "has_kand_in_dir": "Kand" in dir(ic),\n'
        '  "kand": ic.Kand.__name__,\n'
        '  "wickra": Wickra.__name__,\n'
        '  "tv": TradingView.__name__,\n'
        '  "spec_keys": sorted(core._EXT_SPECS["kand"])[:2],\n'
        '}\n'
        'print(json.dumps(out))\n'
    )
    proc = subprocess.run([sys.executable, '-c', code], cwd=str(ROOT),
                          capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=120)
    assert proc.returncode == 0, proc.stderr[-800:]
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out['kline_same'] is True
    assert out['tradingview_loaded'] is True
    assert out['wickra_loaded'] is True
    assert out['has_kand_in_dir'] is True
    assert out['kand'] == 'Kand'
    assert out['wickra'] == 'Wickra'
    assert out['tv'] == 'TradingView'
    assert out['spec_keys']


@pytest.mark.unit
def test_kline_import_does_not_pull_heavy_indicator_libs():
    code = (
        'import json, sys\n'
        'from minibt import KLine, Bt\n'
        'print(json.dumps({\n'
        '  "tradingview": "minibt.indicators.tradingview" in sys.modules,\n'
        '  "wickra": "minibt.indicators.wickra" in sys.modules,\n'
        '  "pine": "minibt.indicators.pine" in sys.modules,\n'
        '  "torch": "torch" in sys.modules,\n'
        '  "qt": "PyQt6" in sys.modules,\n'
        '  "bokeh": "bokeh" in sys.modules,\n'
        '}))\n'
    )
    proc = subprocess.run([sys.executable, '-c', code], cwd=str(ROOT),
                          capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=120)
    assert proc.returncode == 0, proc.stderr[-800:]
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert not any(out.values()), out


@pytest.mark.unit
def test_ext_specs_are_split_and_lazy():
    import minibt.core as core
    from minibt.indicators._ext_specs import EXT_SPEC_LIBS, load_ext_specs

    for lib in EXT_SPEC_LIBS:
        specs = load_ext_specs(lib)
        assert isinstance(specs, dict) and specs, lib
        assert core._EXT_SPECS[lib] is specs
    # 数据文件应为多行 JSON（不再有 1 MB 单行字面量）
    data_dir = ROOT / 'minibt' / 'indicators' / '_ext_specs_data'
    for lib in EXT_SPEC_LIBS:
        text = (data_dir / f'{lib}.json').read_text(encoding='utf-8')
        assert max(len(line) for line in text.splitlines()) < 20_000


@pytest.mark.data
def test_dataframe_cache_and_file_invalidation(tmp_path):
    from minibt.data.tools import DataString, clear_dataframe_cache

    path = tmp_path / 'cache_case.csv'
    _kline_frame(4).to_csv(path, index=False)
    ds = DataString(str(path))
    clear_dataframe_cache()

    first = ds.dataframe
    assert first is not None and len(first) == 4
    assert pd.api.types.is_datetime64_any_dtype(first['datetime'])
    assert first['datetime'].iloc[0] == pd.Timestamp('2026-01-01 00:00:00')

    # 返回的是隔离副本：改返回值不会污染缓存
    first.loc[0, 'close'] = 999999.0
    second = ds.dataframe
    assert second is not first
    assert float(second.loc[0, 'close']) != 999999.0

    # 文件变化（size/mtime 变化）后缓存失效
    _kline_frame(6, close_offset=100.0).to_csv(path, index=False)
    third = ds.dataframe
    assert len(third) == 6
    assert float(third['close'].iloc[0]) > 100.0


@pytest.mark.data
def test_numeric_ns_datetime_matches_time_to_datetime(tmp_path):
    from minibt.data.tools import DataString, clear_dataframe_cache
    from minibt.other import time_to_datetime

    stamps = [1776683100000000000, 1776683160000000000,
              1776683220000000000]
    frame = _kline_frame(3)
    frame['datetime'] = stamps
    path = tmp_path / 'ns_case.csv'
    frame.to_csv(path, index=False)
    clear_dataframe_cache()
    got = DataString(str(path)).dataframe['datetime'].tolist()
    expected = [time_to_datetime(value) for value in stamps]
    assert [pd.Timestamp(value) for value in got] == \
        [pd.Timestamp(value) for value in expected]


@pytest.mark.integration
def test_backtest_history_queue_output_unchanged():
    import contextlib
    import io

    from minibt import Bt, LocalDatas, Strategy

    class Empty(Strategy):
        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)

        def next(self):
            pass

    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        bt = Bt().addstrategy(Empty)
        bt.run(isplot=False)
    strategy = bt.strategies[0]
    broker = strategy._account.brokers[0]
    assert len(broker.history_queue.queue) == len(strategy.profits)
    assert len(strategy.profits) == 10000
    assert float(strategy.profits.iloc[-1]) == 1000000.0
    assert float(strategy._account.balance) == 1000000.0


@pytest.mark.unit
def test_doctor_report_json_contract():
    from minibt.doctor import collect_report

    report = collect_report()
    assert report['packages']['core']['ok'] is True
    assert report['minibt']['version']
    assert report['data']['package_csv_count'] >= 1
    json.dumps(report)  # 必须可 JSON 序列化


@pytest.mark.unit
def test_bench_compare_report_statuses():
    from minibt.bench import compare_report

    base = {'metrics': [
        {'name': 'x', 'unit': 'ms', 'value': 100.0},
        {'name': 'y', 'unit': 'ms', 'value': 100.0},
        {'name': 'z', 'unit': 'ms', 'value': 100.0},
    ]}
    cur = {'metrics': [
        {'name': 'x', 'unit': 'ms', 'value': 130.0},
        {'name': 'y', 'unit': 'ms', 'value': 110.0},
        {'name': 'z', 'unit': 'ms', 'value': 70.0},
    ]}
    rows = {row['metric']: row for row in compare_report(cur, base)}
    assert rows['x']['status'] == 'regressed'
    assert rows['y']['status'] == 'same'
    assert rows['z']['status'] == 'improved'
