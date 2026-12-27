#!/usr/bin/env python
"""冻结 / 校验 ChartModel 结构快照（多合约 / 信号 / 蜡烛 / 表 / 带 / VP）。

用法::

    python scripts/freeze_chart_model_snapshots.py --write
    python scripts/freeze_chart_model_snapshots.py
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SNAPSHOT = ROOT / 'benchmarks' / 'chart_model_snapshots.json'


def _build_models():
    from minibt import (BandStyle, Bt, BtIndicator, Config, LocalDatas,
                        SpanStyle, Strategy, TableStyle, WaterMark)
    from minibt.viz.extract import extract_chart_model
    from minibt.viz import to_bokeh_payload, to_pylightcharts_payload

    class _SignalStrategy(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ma = self.data.close.sma(20)
            self.rsi = self.data.close.rsi(14)
            self.long_signal = self.data.close.cross_up(self.ma)
            self.short_signal = self.data.close.cross_down(self.ma)

        def next(self):
            pass

    class _EmaChannel(BtIndicator):
        lines = ('upper', 'lower', 'mid')
        overlap = True
        bandstyle = [BandStyle(lower='lower', upper='upper',
                               fill_color='#4dabf7', fill_alpha=0.18)]
        spanstyle = [SpanStyle(location=0.0)]
        watermark = WaterMark('chart-snapshot')
        def next(self):
            mid = self.close.ema(20)
            return mid * 1.01, mid * 0.99, mid

    class _BandStrategy(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ind = _EmaChannel(self.data)

        def next(self):
            pass

    class _Candles(BtIndicator):
        lines = ('open', 'high', 'low', 'close')
        overlap = True
        candlestyle = {'bull': '#26a69a', 'bear': '#ef5350'}
        def next(self):
            o = self.kline.open
            return o, o + 1, o - 1, o

    class _CandleStrategy(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ind = _Candles(self.data)

        def next(self):
            pass

    class _TableIndicator(BtIndicator):
        lines = ('ma_fast', 'ma_slow')
        overlap = True
        tablestyle = TableStyle(header='SnapTable', position='top-right',
                                headings=('项目', '值'))
        def next(self):
            return self.close.sma(5), self.close.sma(20)
        def table_rows(self):
            return [('rows', 10000), ('mode', 'snapshot')]

    class _TableStrategy(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ind = _TableIndicator(self.data)

        def next(self):
            pass

    class _VP(BtIndicator):
        lines = ('vp0', 'vp1', 'vp2')
        category = 'vp'
        overlap = True
        vpstyle = {'bar_color': 'skyblue', 'poc_color': 'orange'}
        def next(self):
            base = self.close.rolling(20).mean()
            return base * 0 + 1.0, base * 0 + 2.0, base * 0 + 3.0

    class _VPStrategy(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ind = _VP(self.data)

        def next(self):
            pass

    class _Multi(Strategy):
        config = Config(print_account=False, pprint=False, islog=False,
                        islogorder=False, take_time=False)

        def __init__(self):
            self.one = self.get_kline(LocalDatas.l2609_60)
            self.two = self.get_kline(LocalDatas.pp2609_60)
            self.ma1 = self.one.close.sma(10)
            self.ma2 = self.two.close.sma(10)

        def next(self):
            pass

    out = {}
    classes = {
        'signal': _SignalStrategy,
        'band_span_watermark': _BandStrategy,
        'candles': _CandleStrategy,
        'table': _TableStrategy,
        'vp': _VPStrategy,
        'multi_contract': _Multi,
    }
    for name, cls in classes.items():
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            bt = Bt(auto=False).addstrategy(cls)
            bt.run(isplot=False)
        strategy = bt.strategies[0]
        models = []
        pdatas = getattr(strategy, '_plot_datas', None)
        if pdatas and len(pdatas) >= 3 and pdatas[2]:
            indices = [i for i, group in enumerate(pdatas[2]) if group]
        else:
            indices = [0]
        for index in indices:
            models.append(extract_chart_model(strategy, contract_index=index))
        combined = {
            'models': len(models),
            'bars': sum(len(m.bars) for m in models),
            'panes': [len(m.panes) for m in models],
            'overlays': [sorted({o.get('kind') for o in m.overlays})
                         for m in models],
            'markers': [len(m.markers) for m in models],
            'hashes': [hashlib.sha256(m.to_json().encode('utf-8')).hexdigest()
                       for m in models],
            'pylightcharts_hashes': [
                hashlib.sha256(json.dumps(
                    to_pylightcharts_payload(m, validate=False),
                    ensure_ascii=False, sort_keys=True,
                    separators=(',', ':')).encode('utf-8')).hexdigest()
                for m in models],
            'bokeh_hashes': [
                hashlib.sha256(json.dumps(
                    to_bokeh_payload(m, validate=False),
                    ensure_ascii=False, sort_keys=True,
                    separators=(',', ':')).encode('utf-8')).hexdigest()
                for m in models],
        }
        out[name] = combined
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    current = _build_models()
    if args.write:
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n',
                            encoding='utf-8')
        print(f'chart snapshots written: {SNAPSHOT}')
        return 0
    if not SNAPSHOT.is_file():
        print('snapshot 文件不存在（先运行 --write）')
        return 2
    golden = json.loads(SNAPSHOT.read_text(encoding='utf-8'))
    if current != golden:
        print('ChartModel 结构快照不一致：')
        for key in sorted(set(current) | set(golden)):
            if current.get(key) != golden.get(key):
                print(' -', key, 'current=', str(current.get(key))[:200],
                      'golden=', str(golden.get(key))[:200])
        return 1
    print('chart snapshots OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
