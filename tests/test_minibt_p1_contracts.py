"""P1 起步契约回归：BacktestResult / DataCatalog / ChartModel /
并行参数网格 / 实盘指标增量原型。"""
from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import time

import numpy as np
import pandas as pd
import pytest

from minibt import (Bt, BtStop, ChartModel, Config, DataCatalog, LocalDatas,
                    Strategy, extract_chart_model, run_backtest)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _config():
    return Config(print_account=False, pprint=False, islog=False,
                  islogorder=False, take_time=False)


def _make_trade_strategy(name='_P1Trade'):
    class _Trade(Strategy):
        config = _config()
        params = dict(fast=5, slow=20)

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ma = self.data.close.sma(20)
            self.rsi = self.data.close.rsi(14)

        def next(self):
            index = int(self.data.btindex)
            if index == 100:
                self.data.buy(stop=BtStop.SegmentationTracking)
            elif index == 150:
                self.data.sell()

    _Trade.__name__ = name
    return _Trade


@pytest.mark.integration
def test_backtest_result_and_run_backtest(tmp_path):
    cls = _make_trade_strategy()
    with contextlib.redirect_stdout(io.StringIO()):
        bt = Bt(auto=False).addstrategy(cls)
        bt.run(isplot=False)
        legacy = bt.result
        result = run_backtest(cls, params={'fast': 9})
    assert legacy.strategy_name == cls.__name__
    assert legacy.bars == 10000
    assert legacy.trade_count >= 2
    assert list(legacy.trades.columns) == [
        'symbol', 'open_index', 'close_index', 'open_time', 'close_time',
        'side', 'size', 'pnl']
    assert len(legacy.positions) == 10000
    assert legacy.data_fingerprint.startswith('sha256:')
    assert isinstance(legacy.metrics, dict) and legacy.metrics
    assert 'sharpe' in legacy.metrics
    assert result.params['fast'] == 9
    assert result.params['slow'] == 20
    html = legacy.to_html(tmp_path / 'result.html')
    assert 'Backtest Result' in html
    assert (tmp_path / 'result.html').is_file()
    encoded = legacy.to_dict()
    assert encoded['trade_count'] == legacy.trade_count
    json.dumps(encoded)
    json_text = legacy.to_json(tmp_path / 'result.json')
    legacy.save(tmp_path / 'saved.json')
    legacy.save(tmp_path / 'saved.html')
    legacy.save(tmp_path / 'saved.md')
    assert (tmp_path / 'saved.json').is_file()
    assert 'Backtest Result' in (tmp_path / 'saved.html').read_text(encoding='utf-8')
    assert '# ' in (tmp_path / 'saved.md').read_text(encoding='utf-8')
    assert legacy.summary()['bars'] == 10000
    assert 'strategy_name' in json.loads(json_text)
    # 分阶段耗时 + Bt 结果对象 / 报告导出
    assert legacy.timings.get('loop_ms', 0) >= 0
    assert len(bt.results_objects) == 1
    report_path = bt.export_report(str(tmp_path / 'bt-report.html'))
    assert pathlib.Path(report_path).is_file()
    # BacktestResult -> Bokeh 结果路径（只构建模型，不保存/不打开浏览器）
    from minibt.strategy.bokeh_plot import plot, plot_result
    tabs = plot_result(legacy, build_only=True, plot_width=600)
    assert tabs is not None
    assert plot(legacy, build_only=True, plot_width=600) is not None
    assert plot(legacy.strategy, build_only=True, plot_width=600) is not None
    assert bt.bokeh_plot_result(build_only=True, plot_width=600) is not None

    from minibt import run_backtests
    with contextlib.redirect_stdout(io.StringIO()):
        many = run_backtests([cls, cls], params=[{'fast': 2}, {'fast': 3}])
    assert len(many) == 2
    assert [item.params['fast'] for item in many] == [2, 3]
    assert all(item.timings.get('total_ms', 0) >= 0 for item in many)

    # 无交易策略：trades/positions 空结构仍稳定
    class _NoTrade(Strategy):
        config = _config()

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)

        def next(self):
            pass

    with contextlib.redirect_stdout(io.StringIO()):
        empty = run_backtests([_NoTrade])[0]
    assert empty.trade_count == 0
    assert list(empty.trades.columns)[0] == 'symbol'
    assert empty.timings.get('loop_ms', 0) >= 0


@pytest.mark.integration
def test_backtest_result_from_signals_engine():
    class _Signals(Strategy):
        config = _config()

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.data.close.sma(5)
            slow = self.data.close.sma(20)
            entries = self.data.close.cross_up(slow)
            exits = -(self.data.close.cross_down(slow))
            self.bt_from_signals(entries, exits)

        def next(self):
            pass

    with contextlib.redirect_stdout(io.StringIO()):
        result = run_backtest(_Signals)
    assert result.bars == 10000
    assert len(result.equity) == 10000
    assert result.trade_count > 0
    assert list(result.trades.columns)[0] == 'symbol'
    assert result.data_fingerprint.startswith('sha256:')
    assert 'final_equity' in result.summary()


@pytest.mark.integration
def test_backtest_result_multicontract_positions_and_trades():
    class _Multi(Strategy):
        config = _config()

        def __init__(self):
            self.one = self.get_kline(LocalDatas.l2609_60)
            self.two = self.get_kline(LocalDatas.pp2609_60)

        def next(self):
            i = int(self.one.btindex)
            if i == 100:
                self.one.buy()
            elif i == 150:
                self.one.sell()
            if i == 120:
                self.two.sell()
            elif i == 180:
                self.two.buy()

    with contextlib.redirect_stdout(io.StringIO()):
        bt = Bt(auto=False).addstrategy(_Multi)
        bt.run(isplot=False)
    result = bt.result
    assert result.trade_count >= 2
    assert set(result.trades['symbol']) >= {'DCE.l2609', 'DCE.pp2609'}
    assert 'contract' in result.positions.columns
    assert set(result.positions['contract']) >= {'DCE.l2609', 'DCE.pp2609'}
    assert result.data_fingerprint.startswith('sha256:')


@pytest.mark.unit
def test_backtest_result_engine_facade():
    from minibt import BacktestEngine
    cls = _make_trade_strategy('_P1Engine')
    with contextlib.redirect_stdout(io.StringIO()):
        result = BacktestEngine(cls, params={'fast': 6}).run()
    assert result.params['fast'] == 6
    assert result.final_equity > 0


@pytest.mark.data
def test_data_catalog_prototype(tmp_path):
    frame = pd.DataFrame({
        'date': pd.date_range('2026-01-01', periods=6, freq='min')
        .strftime('%Y-%m-%d %H:%M:%S'),
        'open': np.arange(6, dtype=float) + 10,
        'high': np.arange(6, dtype=float) + 11,
        'low': np.arange(6, dtype=float) + 9,
        'close': np.arange(6, dtype=float) + 10.5,
        'vol': np.full(6, 100.0),
    })
    path = tmp_path / 'catalog_case.csv'
    frame.to_csv(path, index=False)
    catalog = DataCatalog()
    loaded = catalog.get_bars(str(path), start='2026-01-01 00:02:00',
                              end='2026-01-01 00:04:00')
    assert list(loaded.columns[:6]) == [
        'datetime', 'open', 'high', 'low', 'close', 'volume']
    assert len(loaded) == 3
    assert pd.api.types.is_datetime64_any_dtype(loaded['datetime'])
    fp1 = catalog.fingerprint(str(path))
    fp2 = catalog.fingerprint(str(path))
    assert fp1.startswith('sha256:') and fp1 == fp2
    from minibt.contracts.data import DataRequest as _DataRequest
    with pytest.raises(ValueError):
        catalog.load(_DataRequest(symbol=str(path), cycle=0))
    assert loaded.attrs['data_fingerprint'].startswith('sha256:')
    quality = catalog.quality(str(path))
    assert quality['rows'] == 6 and quality['ok'] is True
    assert quality['missing_total'] == 0 and quality['invalid_ohlc'] == 0
    meta = catalog.metadata(str(path))
    assert meta['rows'] == 6 and meta['start'] < meta['end']
    assert meta['timezone'] and meta['data_fingerprint'].startswith('sha256:')
    assert meta['size_bytes'] > 0 and meta['mtime_ns'] > 0
    assert meta['cycle'] == 60 and meta['source_path'] == str(path)
    assert loaded.attrs['symbol'] == str(path)
    # 修改文件 → 指纹变化
    frame.loc[0, 'close'] = 999.0
    frame.to_csv(path, index=False)
    assert catalog.fingerprint(str(path)) != fp1
    catalog.clear_cache()
    assert catalog.fingerprint(str(path)).startswith('sha256:')
    # 与 LocalDatas/DataString 共用解析缓存（同一份 CSV）
    from minibt.data.tools import DataString
    sample = catalog.get_bars('l2609_60', limit=20)
    direct = DataString('l2609_60').dataframe.tail(20).reset_index(drop=True)
    assert np.allclose(sample['close'].to_numpy(),
                       direct['close'].to_numpy())
    assert sample.attrs['data_fingerprint'].startswith('sha256:')

    # 复权：adj_factor 列 + DataRequest.adjust
    adj_frame = frame.copy()
    adj_frame['adj_factor'] = [1.0, 2.0, 4.0, 1.0, 2.0, 4.0]
    adj_path = tmp_path / 'adj_case.csv'
    adj_frame.to_csv(adj_path, index=False)
    from minibt import DataRequest
    raw_adj = catalog.load(DataRequest(symbol=str(adj_path)))
    assert raw_adj.attrs['source_path'] == str(adj_path)
    assert raw_adj.attrs['adjust'] == 'none'
    assert raw_adj.attrs['timezone']
    qfq = catalog.load(DataRequest(symbol=str(adj_path), adjust='qfq'))
    assert qfq.attrs['adjust'] == 'qfq'
    hfq = catalog.load(DataRequest(symbol=str(adj_path), adjust='hfq'))
    assert float(qfq['close'].iloc[0]) == pytest.approx(
        float(raw_adj['close'].iloc[0]) * 1.0 / 4.0)
    assert float(hfq['close'].iloc[0]) == pytest.approx(
        float(raw_adj['close'].iloc[0]) * 1.0)

    # 旁路 .adjust.json 因子（与 desk adjust.py 同格式）
    side_frame = adj_frame.drop(columns=['adj_factor'])
    side_path = tmp_path / 'side_case.csv'
    side_frame.to_csv(side_path, index=False)
    (tmp_path / 'side_case.adjust.json').write_text(
        json.dumps({'factors': [{'date': '2026-01-01 00:03:00',
                                 'adjust_factor': 2.0}]}), encoding='utf-8')
    raw_side = catalog.load(DataRequest(symbol=str(side_path)))
    qfq_side = catalog.load(DataRequest(symbol=str(side_path), adjust='qfq'))
    hfq_side = catalog.load(DataRequest(symbol=str(side_path), adjust='hfq'))
    assert float(qfq_side['close'].iloc[-1]) == pytest.approx(
        float(raw_side['close'].iloc[-1]))
    assert float(qfq_side['close'].iloc[0]) == pytest.approx(
        float(raw_side['close'].iloc[0]) * 0.5)
    assert float(hfq_side['close'].iloc[-1]) == pytest.approx(
        float(raw_side['close'].iloc[-1]) * 2.0)

    # TSV 直接读取
    tsv = tmp_path / 'tsv_case.tsv'
    frame.to_csv(tsv, index=False, sep='\t')
    tsv_loaded = catalog.get_bars(str(tsv))
    assert len(tsv_loaded) == 6
    assert list(tsv_loaded.columns[:6]) == [
        'datetime', 'open', 'high', 'low', 'close', 'volume']

    # Parquet 直接读取（有 pyarrow/fastparquet 时）
    from minibt.data.catalog import (clear_parquet_cache,
                                     parquet_available)
    if parquet_available():
        parquet = tmp_path / 'case.parquet'
        frame.to_parquet(parquet, index=False)
        pq_loaded = catalog.get_bars(str(parquet))
        assert len(pq_loaded) == 6
        assert float(pq_loaded['close'].iloc[-1]) == pytest.approx(
            float(frame['close'].iloc[-1]))
    if parquet_available():
        monkeypatch_env = {'MINIBT_PARQUET_CACHE_DIR': str(tmp_path / 'pq')}
        old_env = {key: os.environ.get(key) for key in monkeypatch_env}
        try:
            os.environ.update(monkeypatch_env)
            first = catalog.store.load('l2609_60', parquet_cache=True)
            second = catalog.store.load('l2609_60', parquet_cache=True)
            assert first.equals(second)
            assert list((tmp_path / 'pq').glob('*.parquet'))
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            clear_parquet_cache()


@pytest.mark.integration
def test_chart_model_extract_and_validate(tmp_path):
    cls = _make_trade_strategy('_P1Chart')
    with contextlib.redirect_stdout(io.StringIO()):
        bt = Bt(auto=False).addstrategy(cls)
        bt.run(isplot=False)
    model = extract_chart_model(bt.strategies[0])
    assert isinstance(model, ChartModel)
    assert ChartModel.from_strategy(bt.strategies[0]).meta['bars'] == model.meta['bars']
    assert model.version == '1'
    assert len(model.bars) == 10000
    assert model.panes and model.panes[0]['id'] == 'main'
    kinds = {item['kind'] for item in model.overlays}
    assert 'indicator' in kinds and 'stop' in kinds
    assert 'equity' in kinds and 'drawdown' in kinds
    equity_overlay = next(item for item in model.overlays
                          if item['kind'] == 'equity')
    drawdown_overlay = next(item for item in model.overlays
                            if item['kind'] == 'drawdown')
    assert len(equity_overlay['values']) == 10000
    assert min(v for _t, v in drawdown_overlay['values'] if v is not None) <= 0.0
    assert any(item['name'] == 'stop_price'
               for item in model.overlays if item['kind'] == 'stop')
    assert len(model.markers) >= 2
    open_markers = [m for m in model.markers if m['action'] == 'open']
    close_markers = [m for m in model.markers if m['action'] == 'close']
    assert open_markers and close_markers
    model.validate()
    text = model.to_json(tmp_path / 'chart.json')
    loaded = json.loads(text)
    assert loaded['meta']['strategy'] == cls.__name__
    assert ChartModel.from_dict(loaded).to_dict() == loaded
    assert len(loaded['bars']) == len(model.bars)

    # ChartModel 适配器：pylightcharts payload / Bokeh payload + figure
    from minibt.viz import (to_bokeh_figure, to_bokeh_payload,
                            to_pylightcharts_payload)
    payload = to_pylightcharts_payload(model)
    assert len(payload['bars']) == len(model.bars)
    assert payload['indicators'] and payload['markers']
    bokeh_payload = to_bokeh_payload(model)
    assert len(bokeh_payload['x']) == len(model.bars)
    assert bokeh_payload['overlays']
    assert to_bokeh_figure(model) is not None
    # Bt / BacktestResult 新入口也能拿到同一份 ChartModel
    assert bt.chart_model.meta['bars'] == model.meta['bars']
    assert bt.result.to_chart_model().meta['strategy'] == cls.__name__
    assert ChartModel.from_result(bt.result).meta['bars'] == model.meta['bars']
    assert bt.result.chart_model.meta['bars'] == model.meta['bars']
    assert bt.result.to_pylightcharts_payload()['bars']
    assert bt.result.to_bokeh_payload()['overlays']
    assert 'Backtest Result' in bt.result.report()

    # 信号线 → ChartModel 信号 markers（cross_up / cross_down）
    class _SignalStrategy(Strategy):
        config = _config()

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.fast = self.data.close.sma(5)
            self.slow = self.data.close.sma(20)
            self.long_signal = self.fast.cross_up(self.slow)
            self.short_signal = self.fast.cross_down(self.slow)

        def next(self):
            pass

    with contextlib.redirect_stdout(io.StringIO()):
        sig_bt = Bt(auto=False).addstrategy(_SignalStrategy)
        sig_bt.run(isplot=False)
    sig_model = extract_chart_model(sig_bt.strategies[0])
    signal_markers = [item for item in sig_model.markers
                      if item.get('kind') == 'signal']
    assert signal_markers
    assert {item['side'] for item in signal_markers} <= {'long', 'short'}
    sig_model.validate()

    # bandstyle → ChartModel band overlay（默认新路径）
    from minibt import BandStyle, BtIndicator
    class _EmaChannel(BtIndicator):
        lines = ('upper', 'lower', 'mid')
        overlap = True
        bandstyle = [BandStyle(lower='lower', upper='upper',
                               fill_color='#4dabf7', fill_alpha=0.18)]
        def next(self):
            mid = self.close.ema(20)
            return mid * 1.01, mid * 0.99, mid
    class _BandStrategy(Strategy):
        config = _config()
        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ind = _EmaChannel(self.data)
        def next(self):
            pass
    with contextlib.redirect_stdout(io.StringIO()):
        band_bt = Bt(auto=False).addstrategy(_BandStrategy)
        band_bt.run(isplot=False)
    band_model = extract_chart_model(band_bt.strategies[0])
    assert any(item['kind'] == 'band' for item in band_model.overlays)

    # 蜡烛型指标 → ChartModel kind='candles'
    class _Candles(BtIndicator):
        lines = ('open', 'high', 'low', 'close')
        overlap = True
        candlestyle = {'bull': '#26a69a', 'bear': '#ef5350'}
        def next(self):
            o = self.kline.open
            return o, o + 1, o - 1, o
    class _CandleStrategy(Strategy):
        config = _config()
        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ind = _Candles(self.data)
        def next(self):
            pass
    with contextlib.redirect_stdout(io.StringIO()):
        candle_bt = Bt(auto=False).addstrategy(_CandleStrategy)
        candle_bt.run(isplot=False)
    candle_model = extract_chart_model(candle_bt.strategies[0])
    assert any(item['kind'] == 'candles' for item in candle_model.overlays)

    # 静态/动态表格 → ChartModel table overlay
    from minibt import TableStyle
    class _TableIndicator(BtIndicator):
        lines = ('ma_fast', 'ma_slow')
        overlap = True
        tablestyle = TableStyle(header='DemoTable', position='top-right',
                                headings=('项目', '值'))
        def next(self):
            fast = self.close.sma(5)
            slow = self.close.sma(20)
            return fast, slow
        def table_rows(self):
            return [('bars', 123), ('mode', 'demo')]
    class _TableStrategy(Strategy):
        config = _config()
        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ind = _TableIndicator(self.data)
        def next(self):
            pass
    with contextlib.redirect_stdout(io.StringIO()):
        table_bt = Bt(auto=False).addstrategy(_TableStrategy)
        table_bt.run(isplot=False)
    table_model = extract_chart_model(table_bt.strategies[0])
    assert any(item['kind'] == 'table' for item in table_model.overlays)


@pytest.mark.unit
def test_contracts_errors_plugins_observability_and_desk_fingerprint(tmp_path):
    from minibt import (DataNotFoundError, MinibtError, PerfMonitor,
                        PluginManifest, PluginRegistry)
    from minibt.desk.datahub import DataCatalog as DeskCatalog
    from minibt.desk.local_data import LocalStore

    registry = PluginRegistry()
    manifest = PluginManifest(id='demo.indicator', type='indicator',
                              version='1.0.0', api_version='1.0')
    registry.register(manifest, entry=object())
    assert [item.id for item in registry.list('indicator')] == ['demo.indicator']
    assert registry.resolve('demo.indicator').__class__ is object
    with pytest.raises(ValueError):
        registry.register(PluginManifest(id='bad', api_version='2.0'))
    roundtrip = PluginManifest.from_dict(manifest.to_dict())
    assert roundtrip == manifest
    from minibt.plugins import manifest_from_module_meta
    bridged = manifest_from_module_meta({
        'name': 'legacy.demo', 'version': '1.2.0', 'type': 'package',
        'ui': {'panels': []}, 'permissions': ['ui'],
    })
    assert bridged.id == 'legacy.demo'
    assert bridged.type == 'viz'
    assert 'ui' in bridged.capabilities

    from minibt.plugins import manifest_from_feed
    class _Feed:
        kind = 'futures'
        label = '期货'
        supports_trade = True
        read_only_reason = ''
    feed_manifest = manifest_from_feed(_Feed())
    assert feed_manifest.type == 'data'
    assert feed_manifest.id == 'feed.futures'
    assert feed_manifest.capabilities['supports_trade'] is True
    from minibt.packs import PACKS
    from minibt.plugins import manifest_from_pack
    pack_manifest = manifest_from_pack(PACKS['stats'])
    assert pack_manifest.id == 'pack.stats'
    assert pack_manifest.capabilities['download_mb'] > 0
    from minibt.plugins import get_default_registry, register_builtin_plugins
    assert isinstance(get_default_registry(), PluginRegistry)
    assert any(item.id == 'pack.core' for item in register_builtin_plugins(registry))
    packs = registry.register_packs()
    assert any(item.id == 'pack.stats' for item in packs)
    feeds = registry.register_feeds([_Feed()])
    assert [item.id for item in feeds] == ['feed.futures']
    assert registry.disable('demo.indicator') is True
    assert registry.is_enabled('demo.indicator') is False
    assert registry.list('indicator') == []
    with pytest.raises(KeyError):
        registry.resolve('demo.indicator')
    assert registry.enable('demo.indicator') is True
    assert registry.resolve('demo.indicator') is not None
    assert registry.uninstall('demo.indicator') is True
    assert registry.manifest('demo.indicator') is None

    from minibt import BarSchema, Config, ConfigError, DataRequest
    assert BarSchema().validate().timezone == 'UTC'
    assert BarSchema.from_dict(BarSchema().to_dict()) == BarSchema()
    assert DataRequest.from_dict(
        DataRequest(symbol='x', cycle=30, limit=5).to_dict()
    ) == DataRequest(symbol='x', cycle=30, limit=5)
    assert DataRequest(symbol='x').validate().cycle == 60
    with pytest.raises(ValueError):
        BarSchema(time='').validate()
    with pytest.raises(ValueError):
        DataRequest(symbol='', cycle=0).validate()
    assert Config(value=1000, margin_rate=0.05).validate().value == 1000
    with pytest.raises(ConfigError):
        Config(value=-1).validate()
    assert (ROOT / 'minibt' / 'py.typed').is_file()

    monitor = PerfMonitor(enabled=True)
    with monitor.section('stage'):
        sum(range(10))
    summary = monitor.summary()['stage']
    assert summary['count'] == 1 and summary['median_ms'] >= 0
    assert summary['p95_ms'] >= 0 and summary['p99_ms'] >= 0
    from minibt.observability import get_monitor
    _m = get_monitor()
    _was = _m.enabled
    try:
        _m.enabled = False
        os.environ['MINIBT_PERF_MONITOR'] = '1'
        assert get_monitor().enabled is True
    finally:
        os.environ.pop('MINIBT_PERF_MONITOR', None)
        _m.enabled = _was

    with pytest.raises(DataNotFoundError) as info:
        DataCatalog().get_bars('__definitely_missing__')
    assert isinstance(info.value, MinibtError)
    assert isinstance(info.value, FileNotFoundError)
    assert '修复建议' in str(info.value)
    assert info.value.to_dict()['hint']

    # desk LocalStore / datahub 与库侧共享同口径文件指纹
    csv = tmp_path / 'fp_case.csv'
    pd.DataFrame({
        'datetime': ['2026-01-01 00:00:00', '2026-01-01 00:01:00'],
        'open': [1.0, 1.0], 'high': [2.0, 2.0], 'low': [1.0, 1.0],
        'close': [1.5, 1.5], 'volume': [10.0, 10.0],
    }).to_csv(csv, index=False)
    library_fp = DataCatalog().fingerprint(str(csv))
    store = LocalStore()
    store.folders = [str(tmp_path)]
    assert store.fingerprint('fp_case') == library_fp
    desk_catalog = DeskCatalog([str(tmp_path)], recursive=False)
    loaded = desk_catalog.load('fp_case')
    assert loaded.attrs['data_fingerprint'].startswith('sha256:')
    item = next(i for i in desk_catalog.items() if i['name'] == 'fp_case')
    assert item['fingerprint'] == library_fp


@pytest.mark.integration
def test_bt_run_param_grid_and_incremental_fallback():
    from minibt.parallel import run_param_grid
    cls = _make_trade_strategy('_P1BtParallel')
    with contextlib.redirect_stdout(io.StringIO()):
        bt = Bt(auto=False).addstrategy(cls)
        rows = bt.run_param_grid([{'fast': 1}, {'fast': 2}], n_jobs=1, seed=1)
    assert len(rows) == 2
    assert [row['params']['fast'] for row in rows] == [1, 2]
    assert rows[0]['strategy_name'] and 'loop_ms' in rows[0]['timings']
    with contextlib.redirect_stdout(io.StringIO()):
        optimized = Bt(auto=False).addstrategy(cls).optimize_grid(
            [{'fast': 1}, {'fast': 2}], target='final_equity', n_jobs=1)
    assert optimized['target'] == 'final_equity'
    assert optimized['best'] is not None and len(optimized['results']) == 2

    # 超时（串行分支也生效）
    from minibt.parallel import parallel_map
    with pytest.raises(TimeoutError):
        parallel_map(lambda x: (time.sleep(0.05), x)[1], [1, 2],
                     n_jobs=1, timeout=0.01)
    seen = []
    assert parallel_map(lambda x: x * 2, [1, 2, 3], n_jobs=1,
                        progress=lambda done, total: seen.append((done, total))) == [2, 4, 6]
    assert seen == [(1, 3), (2, 3), (3, 3)]
    from minibt.parallel import (ParallelExecutor, get_default_executor,
                                 shutdown_default_executors)
    with ParallelExecutor(n_jobs=2) as pool:
        assert pool.map(lambda x: x + 1, [1, 2]) == [2, 3]
        assert pool.map(lambda x: x + 2, [1, 2]) == [3, 4]
    assert get_default_executor(1) is get_default_executor(1)
    shutdown_default_executors()
    # auto：单任务串行；多任务结果一致
    from minibt.parallel import choose_n_jobs
    assert choose_n_jobs('auto', 1) == 1
    assert choose_n_jobs('auto', 2) >= 1
    assert choose_n_jobs(0, 4) == 1
    assert parallel_map(lambda x: x + 1, [1], n_jobs='auto') == [2]
    assert parallel_map(lambda x: x + 1, [1, 2], n_jobs='auto') == [2, 3]
    import threading
    from concurrent.futures import CancelledError
    event = threading.Event()
    event.set()
    with pytest.raises(CancelledError):
        parallel_map(lambda x: x, [1, 2], n_jobs=1, cancel_event=event)
    with pytest.raises(CancelledError):
        Bt(auto=False).addstrategy(cls).optimize_grid(
            [{'fast': 1}, {'fast': 2}], target='final_equity',
            n_jobs=1, cancel_event=event)

    # Optuna 进程 worker 的目标值提取（单目标 / 多目标）
    from minibt.parallel import _optuna_trial_worker
    values = _optuna_trial_worker({
        'strategy_cls': cls, 'params': {'fast': 1},
        'target': ['final_equity', 'profit', 'sharpe'],
    })
    assert len(values) == 3
    assert values[0] > 0 and isinstance(values[1], float)
    assert isinstance(values[2], float)

    # 含跨指标信号（无法安全尾部增量）→ 返回 False，调用方回退全量
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt.strategy.incremental import refresh_indicators_incremental

    class _Cross(Strategy):
        config = _config()

        def __init__(self):
            self.data = self.get_kline(LocalDatas.l2609_60)
            self.ma = self.data.close.sma(20)
            self.cross = self.data.close.cross_up(self.ma)

        def next(self):
            pass

    frame = DataString('l2609_60').dataframe.head(120).reset_index(drop=True)
    with contextlib.redirect_stdout(io.StringIO()):
        strategy = StrategyRunner(_Cross, symbol='DCE.l2609').prepare(
            [frame], seed_kline=True)
    assert refresh_indicators_incremental(strategy, window=100) is True

    # desk strategy_overlay 默认走 ChartModel 新路径（use_chart_model=True）
    from minibt.desk.local_data import LocalStore
    from minibt.desk.strategy_overlay import run_overlay
    frame = LocalStore().frame('l2609_60')
    result = run_overlay(frame, cls, symbol='DCE.l2609', cycle=60,
                         use_chart_model=True)
    assert result['ok'] is True
    assert result.get('chart_model_version') == '1'
    default_result = run_overlay(frame, cls, symbol='DCE.l2609', cycle=60)
    assert default_result['ok'] is True
    assert default_result.get('chart_model_version') == '1'
    assert result['items']
    assert any(item['kind'] in ('line', 'marker') for item in result['items'])


@pytest.mark.integration
def test_parallel_param_grid_is_deterministic():
    from minibt.parallel import parallel_map, run_param_grid

    assert parallel_map(lambda x: x * x, [1, 2, 3, 4], n_jobs=2) == \
        [1, 4, 9, 16]

    cls = _make_trade_strategy('_P1Parallel')
    grid = [{'fast': 3}, {'fast': 5}, {'fast': 7}]
    seq = run_param_grid(cls, grid, n_jobs=1, seed=42)
    par = run_param_grid(cls, grid, n_jobs=2, seed=42)
    assert [item['params'] for item in seq] == \
        [item['params'] for item in par] == grid
    assert [item['final_equity'] for item in seq] == \
        [item['final_equity'] for item in par]
    assert [item['trade_count'] for item in seq] == \
        [item['trade_count'] for item in par]


@pytest.mark.integration
def test_incremental_multicontract_and_random_ticks():
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt.strategy.incremental import refresh_indicators_incremental

    class _MultiInc(Strategy):
        config = _config()

        def __init__(self):
            self.one = self.get_kline(LocalDatas.l2609_60)
            self.two = self.get_kline(LocalDatas.pp2609_60)
            self.ma1 = self.one.close.sma(20)
            self.ma2 = self.two.close.sma(20)

        def next(self):
            pass

    f1 = DataString('l2609_60').dataframe.head(200).reset_index(drop=True)
    f2 = DataString('pp2609_60').dataframe.head(200).reset_index(drop=True)
    rng = np.random.default_rng(7)
    with contextlib.redirect_stdout(io.StringIO()):
        old = StrategyRunner(_MultiInc, symbol='X').prepare(
            [('DCE.l2609', f1), ('DCE.pp2609', f2)], seed_kline=True)
    for tick in range(3):
        m1 = f1.copy()
        m2 = f2.copy()
        m1.loc[len(m1) - 1, 'close'] += float(rng.normal(0, 5))
        m2.loc[len(m2) - 1, 'close'] += float(rng.normal(0, 5))
        for attr, mod in (('one', m1), ('two', m2)):
            kline = getattr(old, attr)
            full = mod.copy()
            for col in ('symbol', 'duration', 'price_tick', 'volume_multiple'):
                if col not in full.columns:
                    full[col] = kline.pandas_object[col].iloc[-1]
            kline._dataset.tq_object = full
            kline._inplace_values()
        with contextlib.redirect_stdout(io.StringIO()):
            fresh = StrategyRunner(_MultiInc, symbol='X').prepare(
                [('DCE.l2609', m1), ('DCE.pp2609', m2)], seed_kline=True)
        assert refresh_indicators_incremental(
            old, window=150 if tick == 0 else 160) is True
        assert float(old.ma1.values[-1]) == pytest.approx(
            float(fresh.ma1.values[-1]), abs=1e-6)
        assert float(old.ma2.values[-1]) == pytest.approx(
            float(fresh.ma2.values[-1]), abs=1e-6)


@pytest.mark.integration
def test_incremental_append_new_bar():
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt.strategy.incremental import refresh_indicators_incremental

    cls = _make_trade_strategy('_P1IncrementalAppend')
    data = DataString('l2609_60').dataframe
    f0 = data.head(300).reset_index(drop=True)
    f1 = data.head(301).reset_index(drop=True)
    with contextlib.redirect_stdout(io.StringIO()):
        old = StrategyRunner(cls, symbol='DCE.l2609').prepare(
            [f0], seed_kline=True)

    def _set_frame(frame):
        kline = old.data
        full = frame.copy()
        for col in ('symbol', 'duration', 'price_tick', 'volume_multiple'):
            if col not in full.columns:
                full[col] = kline.pandas_object[col].iloc[-1]
        kline._dataset.tq_object = full
        kline._inplace_values()

    _set_frame(f0)
    assert refresh_indicators_incremental(old, window=280) is True
    with contextlib.redirect_stdout(io.StringIO()):
        fresh = StrategyRunner(cls, symbol='DCE.l2609').prepare(
            [f1], seed_kline=True)
    _set_frame(f1)
    assert len(old.ma) == 300 and len(old.data.pandas_object) == 301
    assert refresh_indicators_incremental(old, window=280) is True
    assert len(old.ma) == 301
    assert float(old.ma.values[-1]) == pytest.approx(
        float(fresh.ma.values[-1]), abs=1e-6)
    assert float(old.rsi.values[-1]) == pytest.approx(
        float(fresh.rsi.values[-1]), abs=1e-5)


@pytest.mark.integration
def test_strategy_runner_advance_incremental_opt_in():
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner

    cls = _make_trade_strategy('_P1RunnerIncremental')
    frame = DataString('l2609_60').dataframe.head(120).reset_index(drop=True)
    modified = frame.copy()
    modified.loc[len(modified) - 1, 'close'] += 25.0
    runner = StrategyRunner(cls, symbol='DCE.l2609')
    with contextlib.redirect_stdout(io.StringIO()):
        strategy = runner.prepare([frame], seed_kline=True)
        fresh = StrategyRunner(cls, symbol='DCE.l2609').prepare(
            [modified], seed_kline=True)
    strategy.incremental_indicators = True
    assert runner.advance([modified]) is True
    assert float(strategy.ma.values[-1]) == pytest.approx(
        float(fresh.ma.values[-1]), abs=1e-6)
    assert float(strategy.rsi.values[-1]) == pytest.approx(
        float(fresh.rsi.values[-1]), abs=1e-5)


@pytest.mark.integration
def test_optuna_process_path_subprocess(tmp_path):
    """Optuna process=True 在真实脚本入口下并行跑完试验（Windows spawn 兼容）✓"""
    import subprocess
    import sys
    script = tmp_path / 'optuna_proc_case.py'
    script.write_text(
        'import sys, contextlib, io\n'
        f'sys.path.insert(0, {str(ROOT)!r})\n'
        'from minibt import Bt, Config, LocalDatas, Strategy\n'
        'class S(Strategy):\n'
        '    config = Config(print_account=False, pprint=False, islog=False,\n'
        '                    islogorder=False, take_time=False)\n'
        '    params = dict(a=1)\n'
        '    def __init__(self):\n'
        '        self.data = self.get_kline(LocalDatas.l2609_60)\n'
        '    def next(self):\n'
        '        i = int(self.data.btindex)\n'
        '        if i == 100: self.data.buy()\n'
        '        elif i == 150: self.data.sell()\n'
        'if __name__ == "__main__":\n'
        '    with contextlib.redirect_stdout(io.StringIO()):\n'
        '        bt = Bt(auto=False).addstrategy(S).optstrategy(\n'
        '            target="final_equity", weights=1.,\n'
        '            opconfig=({"n_trials": 2, "n_jobs": 2, "process": True,\n'
        '                       "show_progress_bar": False},\n'
        '                      {"sampler": "TPESampler", "logging": False,\n'
        '                       "study_name": "pytest_proc"}),\n'
        '            op_method="optuna", show_bar=False, a=[1, 2])\n'
        '        bt.run(isplot=False)\n'
        '    print("TRIALS", len(bt.op_study.trials))\n',
        encoding='utf-8')
    proc = subprocess.run([sys.executable, str(script)], cwd=str(ROOT),
                          capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=120)
    assert proc.returncode == 0, proc.stderr[-1200:]
    assert 'TRIALS 2' in proc.stdout, (proc.stdout, proc.stderr)


@pytest.mark.integration
def test_incremental_multicontract_append():
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt.strategy.incremental import refresh_indicators_incremental

    class _MultiAppend(Strategy):
        config = _config()

        def __init__(self):
            self.one = self.get_kline(LocalDatas.l2609_60)
            self.two = self.get_kline(LocalDatas.pp2609_60)
            self.ma1 = self.one.close.sma(20)
            self.ma2 = self.two.close.sma(20)

        def next(self):
            pass

    f1 = DataString('l2609_60').dataframe.head(150).reset_index(drop=True)
    f2 = DataString('pp2609_60').dataframe.head(150).reset_index(drop=True)
    f1_next = DataString('l2609_60').dataframe.head(151).reset_index(drop=True)
    f2_next = DataString('pp2609_60').dataframe.head(151).reset_index(drop=True)
    with contextlib.redirect_stdout(io.StringIO()):
        old = StrategyRunner(_MultiAppend, symbol='X').prepare(
            [('DCE.l2609', f1), ('DCE.pp2609', f2)], seed_kline=True)

    def _set(attr, frame):
        kline = getattr(old, attr)
        full = frame.copy()
        for col in ('symbol', 'duration', 'price_tick', 'volume_multiple'):
            if col not in full.columns:
                full[col] = kline.pandas_object[col].iloc[-1]
        kline._dataset.tq_object = full
        kline._inplace_values()

    _set('one', f1)
    _set('two', f2)
    with contextlib.redirect_stdout(io.StringIO()):
        assert refresh_indicators_incremental(old, window=140) is True
        fresh = StrategyRunner(_MultiAppend, symbol='X').prepare(
            [('DCE.l2609', f1_next), ('DCE.pp2609', f2_next)],
            seed_kline=True)
    _set('one', f1_next)
    _set('two', f2_next)
    assert len(old.ma1) == 150 and len(old.one.pandas_object) == 151
    assert refresh_indicators_incremental(old, window=140) is True
    assert len(old.ma1) == 151 and len(old.ma2) == 151
    assert float(old.ma1.values[-1]) == pytest.approx(
        float(fresh.ma1.values[-1]), abs=1e-6)
    assert float(old.ma2.values[-1]) == pytest.approx(
        float(fresh.ma2.values[-1]), abs=1e-6)


@pytest.mark.integration
def test_incremental_multicontract_cross_signal():
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt.strategy.incremental import refresh_indicators_incremental

    class _MultiCross(Strategy):
        config = _config()

        def __init__(self):
            self.one = self.get_kline(LocalDatas.l2609_60)
            self.two = self.get_kline(LocalDatas.pp2609_60)
            self.ma1 = self.one.close.sma(20)
            self.ma2 = self.two.close.sma(20)
            self.cross1 = self.one.close.cross_up(self.ma1)
            self.cross2 = self.two.close.cross_up(self.ma2)

        def next(self):
            pass

    f1 = DataString('l2609_60').dataframe.head(150).reset_index(drop=True)
    f2 = DataString('pp2609_60').dataframe.head(150).reset_index(drop=True)
    m1 = f1.copy()
    m2 = f2.copy()
    m1.loc[len(m1) - 1, 'close'] += 100.0
    m2.loc[len(m2) - 1, 'close'] += 100.0
    with contextlib.redirect_stdout(io.StringIO()):
        old = StrategyRunner(_MultiCross, symbol='X').prepare(
            [('DCE.l2609', f1), ('DCE.pp2609', f2)], seed_kline=True)
        fresh = StrategyRunner(_MultiCross, symbol='X').prepare(
            [('DCE.l2609', m1), ('DCE.pp2609', m2)], seed_kline=True)
    for attr, mod in (('one', m1), ('two', m2)):
        kline = getattr(old, attr)
        full = mod.copy()
        for col in ('symbol', 'duration', 'price_tick', 'volume_multiple'):
            if col not in full.columns:
                full[col] = kline.pandas_object[col].iloc[-1]
        kline._dataset.tq_object = full
        kline._inplace_values()
    assert refresh_indicators_incremental(old, window=140) is True
    for name in ('cross1', 'cross2'):
        assert np.allclose(np.asarray(old._btindicatordataset[name].values[-5:],
                                      dtype=float),
                           np.asarray(getattr(fresh, name).values[-5:],
                                      dtype=float))


@pytest.mark.integration
def test_incremental_indicator_matches_full_recompute():
    from minibt.data.tools import DataString
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt.strategy.incremental import refresh_indicators_incremental

    cls = _make_trade_strategy('_P1Incremental')
    frame = DataString('l2609_60').dataframe.head(300).reset_index(drop=True)
    modified = frame.copy()
    modified.loc[len(modified) - 1, 'close'] = (
        float(modified.loc[len(modified) - 1, 'close']) + 100.0)

    with contextlib.redirect_stdout(io.StringIO()):
        fresh = StrategyRunner(cls, symbol='DCE.l2609').prepare(
            [modified], seed_kline=True)
        old = StrategyRunner(cls, symbol='DCE.l2609').prepare(
            [frame], seed_kline=True)
    kline = old.data
    full = modified.copy()
    for col in ('symbol', 'duration', 'price_tick', 'volume_multiple'):
        if col not in full.columns:
            full[col] = kline.pandas_object[col].iloc[-1]
    kline._dataset.tq_object = full
    kline._inplace_values()
    assert refresh_indicators_incremental(old, window=280) is True
    assert float(old.ma.values[-1]) == pytest.approx(
        float(fresh.ma.values[-1]), abs=1e-6)
    assert float(old.rsi.values[-1]) == pytest.approx(
        float(fresh.rsi.values[-1]), abs=1e-5)
    # 窗口整体滑动（首根时间变化）不能再只改最后一根 → 必须回退全量
    shifted = DataString('l2609_60').dataframe.head(301).iloc[1:].reset_index(drop=True)
    full_shifted = shifted.copy()
    for col in ('symbol', 'duration', 'price_tick', 'volume_multiple'):
        if col not in full_shifted.columns:
            full_shifted[col] = kline.pandas_object[col].iloc[-1]
    old.data._dataset.tq_object = full_shifted
    old.data._inplace_values()
    assert refresh_indicators_incremental(old, window=280) is False
