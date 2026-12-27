# -*- coding: utf-8 -*-
"""黄金回归基线计算（P0 收尾）：数据 / 指标 / 回测结果的确定性指纹。

用于在 P1/P2 重构前后对比，确保默认回测结果不漂移。只依赖包内自带的
``minibt/data/test`` 样本数据，不需要网络 / 天勤账号。
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

__all__ = ['build_golden_results', 'GOLDEN_PATH']

GOLDEN_PATH = Path(__file__).resolve().parents[1] / 'benchmarks' / 'golden_results.json'


def _round(value, digits: int = 8):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def _hash_series(series) -> str:
    from .data.catalog import fingerprint_dataframe
    frame = pd.DataFrame({'value': pd.Series(series).reset_index(drop=True)})
    return fingerprint_dataframe(frame)


def _hash_frame(frame) -> str:
    from .data.catalog import fingerprint_dataframe
    return fingerprint_dataframe(frame)


def _quiet_run(strategy_cls):
    from .bt import Bt
    from .contracts.backtest import build_backtest_result
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        bt = Bt(auto=False).addstrategy(strategy_cls)
        bt.run(isplot=False)
        strategy = bt.strategies[0]
        result = build_backtest_result(strategy, include_metrics=True)
    return strategy, result


def _run_data_and_indicators() -> dict:
    from . import LocalDatas
    from .data.tools import DataString, clear_dataframe_cache

    clear_dataframe_cache()
    frame = DataString('l2609_60').dataframe
    data_hash = _hash_frame(frame)
    kline = LocalDatas.l2609_60.kline
    indicators = {}
    cases = {
        'sma20': lambda: kline.close.sma(20),
        'ema20': lambda: kline.close.ema(20),
        'rsi14': lambda: kline.close.rsi(14),
        'atr14': lambda: kline.close.atr(14),
        'macd': lambda: kline.close.macd(),
        'bbands': lambda: kline.close.bbands(),
    }
    for name, fn in cases.items():
        value = fn()
        obj = getattr(value, 'pandas_object', value)
        if isinstance(obj, pd.DataFrame):
            indicators[name] = _hash_frame(obj)
        else:
            indicators[name] = _hash_series(obj)
    # 时间列与首尾值（可读性兜底）
    return {
        'data': {
            'l2609_60_hash': data_hash,
            'rows': int(len(frame)),
            'first_datetime': str(frame['datetime'].iloc[0]),
            'last_datetime': str(frame['datetime'].iloc[-1]),
            'first_close': _round(frame['close'].iloc[0]),
            'last_close': _round(frame['close'].iloc[-1]),
        },
        'indicators': indicators,
    }


def _run_backtests() -> dict:
    from . import BtStop, Config, LocalDatas, Strategy

    base_config = Config(print_account=False, pprint=False, islog=False,
                         islogorder=False, take_time=False)

    class _Empty(Strategy):
        config = base_config

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)

        def next(self):
            pass

    class _MAStop(Strategy):
        config = base_config

        def __init__(self):
            self.min_start_length = 0
            self.data = self.get_kline(LocalDatas.l2609_60)

        def next(self):
            index = int(self.data.btindex)
            if index == 100:
                self.data.buy(stop=BtStop.SegmentationTracking)
            elif index == 150:
                self.data.sell()

    class _Multi(Strategy):
        config = base_config

        def __init__(self):
            self.one = self.get_kline(LocalDatas.l2609_60)
            self.two = self.get_kline(LocalDatas.pp2609_60)

        def next(self):
            index = int(self.one.btindex)
            if index == 50:
                self.one.buy()
                self.two.sell()
            elif index == 80:
                self.one.sell()
                self.two.buy()

    out: dict[str, Any] = {}
    strategy, result = _quiet_run(_Empty)
    out['empty'] = {
        'bars': result.bars,
        'final_equity': _round(result.final_equity),
        'trade_count': result.trade_count,
        'equity_hash': _hash_series(result.equity),
        'positions_hash': _hash_frame(result.positions),
    }

    strategy, result = _quiet_run(_MAStop)
    from .viz.extract import extract_chart_model
    model = extract_chart_model(strategy)
    model_json = model.to_json().encode('utf-8')
    out['ma_stop'] = {
        'bars': result.bars,
        'final_equity': _round(result.final_equity),
        'trade_count': result.trade_count,
        'equity_hash': _hash_series(result.equity),
        'positions_hash': _hash_frame(result.positions),
        'trades': [
            {
                'open_index': int(row['open_index']),
                'close_index': int(row['close_index']),
                'side': row['side'],
                'size': _round(row['size']),
                'pnl': _round(row['pnl']),
            }
            for row in result.trades.to_dict('records')
        ],
        'metrics': {
            key: _round(result.metrics.get(key, 0.0))
            for key in ('final_return', 'compounded', 'sharpe',
                        'max_drawdown', 'trade_count', 'win_rate')
        },
        'data_fingerprint': result.data_fingerprint,
        'chart_model': {
            'bars': len(model.bars),
            'panes': [pane.get('id') for pane in model.panes],
            'overlay_kinds': sorted({item.get('kind')
                                     for item in model.overlays}),
            'markers': len(model.markers),
            'json_hash': 'sha256:' + hashlib.sha256(model_json).hexdigest(),
        },
    }

    strategy, result = _quiet_run(_Multi)
    out['multi'] = {
        'bars': result.bars,
        'final_equity': _round(result.final_equity),
        'trade_count': result.trade_count,
        'positions_hash': _hash_frame(result.positions),
        'contracts': sorted(
            str(name) for name in
            (getattr(strategy, '_btklinedataset', {}) or {}).keys()),
    }
    return out


def build_golden_results(extended: bool = False) -> dict:
    """计算当前代码的黄金结果字典 ✓"""
    import minibt

    payload: dict[str, Any] = {
        'schema': 1,
        'minibt_version': getattr(minibt, '__version__', '?'),
        **_run_data_and_indicators(),
        'backtests': _run_backtests(),
    }
    if extended:
        extended_out = {}
        root = Path(__file__).resolve().parents[1]
        for name, rel, cls_name in (
                ('cci', 'tutorials/strategies/cci.py', 'CCIStrategy'),
                ('cmo', 'tutorials/strategies/cmo.py', 'CMOStrategy')):
            path = root / rel
            if not path.is_file():
                continue
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                f'_minibt_golden_{name}', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cls = getattr(module, cls_name)
            _strategy, result = _quiet_run(cls)
            extended_out[name] = {
                'bars': result.bars,
                'final_equity': _round(result.final_equity),
                'trade_count': result.trade_count,
                'equity_hash': _hash_series(result.equity),
            }
        payload['extended'] = extended_out
    return payload


def compare_golden(current: dict, golden: dict) -> list[str]:
    """返回不一致项列表（空列表 = 一致）✓"""
    mismatches: list[str] = []

    def walk(path: str, left, right):
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(set(left) | set(right)):
                if key in ('minibt_version', 'timestamp'):
                    continue
                if key not in left:
                    mismatches.append(f'{path}.{key}: 缺少（golden={right[key]!r}）')
                elif key not in right:
                    mismatches.append(f'{path}.{key}: golden 缺少（current={left[key]!r}）')
                else:
                    walk(f'{path}.{key}', left[key], right[key])
            return
        if isinstance(left, list) and isinstance(right, list):
            if len(left) != len(right):
                mismatches.append(f'{path}: 列表长度 {len(left)} != {len(right)}')
                return
            for index, (a, b) in enumerate(zip(left, right)):
                walk(f'{path}[{index}]', a, b)
            return
        if isinstance(left, float) and isinstance(right, float):
            if not math.isclose(left, right, rel_tol=1e-7, abs_tol=1e-8):
                mismatches.append(f'{path}: {left!r} != {right!r}')
            return
        if left != right:
            mismatches.append(f'{path}: {left!r} != {right!r}')

    walk('$', current, golden)
    return mismatches


if __name__ == '__main__':                                    # pragma: no cover
    print(json.dumps(build_golden_results(), ensure_ascii=False, indent=2))
