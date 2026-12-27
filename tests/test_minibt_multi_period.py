"""多周期（K 线 `ismain=True`）显示：pylightcharts / bokeh 回归测试。

用户 2026-11-26（`tutorials/basic/multcyle.py`）：

* pylightcharts 里多周期 K 线**不能和主图同页显示**；
* bokeh 直接报错 `TypeError: 'NoneType' object is not callable`
  （`self.kline1.ismain = True` 把 K 线当成“指标”去做上采样 ✗）。

修法：

1. `IndicatorsBase.ismain` 对 **K 线**（有 `_klinesetting`）只打标记，
   不再走 `upsample()/ _multi_indicator_resample()`；
2. pylightcharts：`StrategyWindow` 把 `ismain` 的多周期 K 线**叠加画在主图**上
   （同品种同价格轴，时间轴天然对齐）；
3. bokeh：多周期图用 `_klinesetting.plot_index` 当 x（落在主周期 bar 位置上），
   并与主图共享 x_range；布局改成**上下**（多周期在上、主周期在下）。
"""
from __future__ import annotations

import pathlib
from typing import Any, Dict, List

import numpy as np
import pandas as pd
import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]


def _read(*parts) -> str:
    return REPO.joinpath(*parts).read_text(encoding='utf-8')


# ------------------------------------------------------- 1. ismain 不再崩
def test_kline_ismain_marks_only_without_upsample():
    """K 线的 `ismain=True` 只打标记（以前当指标上采样 → TypeError ✗）"""
    from minibt import LocalDatas

    kline = LocalDatas.l2609_60.kline
    higher = kline.resample(300)
    assert higher.ismain is False
    higher.ismain = True                      # 不能抛异常
    assert higher.ismain is True
    assert higher.isresample is True
    # 仍然是"那条 K 线"：行数没被上采样改写 ✓
    assert len(higher) == len(kline) // 5
    assert higher.cycle == 300


def test_multicycle_tutorial_initialises():
    """`tutorials/basic/multcyle.py` 的 `__init__` 必须能跑通 ✓"""
    from minibt import Bt

    bt = Bt(auto=False)
    bt.addstrategy(str(REPO / 'tutorials' / 'basic' / 'multcyle.py'))
    bt.run(isplot=False)
    strategy = bt.strategies[0]
    klines = list(strategy._btklinedataset.values())
    assert len(klines) == 2
    assert klines[1].ismain is True
    assert klines[1].cycle == 300 and klines[0].cycle == 60


# --------------------------------------------- 2. pylightcharts 叠加在主图
class _Series:
    def __init__(self, kind: str, name: str, options: Dict[str, Any]):
        self.kind = kind
        self.name = name
        self.options = options
        self.frames: List[pd.DataFrame] = []
        self.deleted = False

    def set(self, frame: pd.DataFrame) -> None:
        self.frames.append(frame)

    def delete(self) -> None:
        self.deleted = True


class _Chart:
    def __init__(self, times):
        self.candle_data = pd.DataFrame({'time': list(times)})
        self.created: List[_Series] = []

    def add_series(self, kind: str, name: str = '', pane_index=None,
                   **options) -> _Series:
        series = _Series(kind, name, options)
        self.created.append(series)
        return series


def _window_stub(main_times, per_contract_frames, ismain=('B_300',)):
    from minibt.strategy.strategy_window import StrategyWindow

    class _Stub:
        pass

    for name in ('_ismain_contracts_for', '_ismain_frame',
                 '_build_ismain_overlays', '_clear_ismain_overlays',
                 '_clear_ismain_grid',
                 '_clear_ismain_indicators',
                 'update_ismain_overlays', '_main_contract_name',
                 '_contract_widget', '_refresh_legend_widths', '_bar_items',
                 '_setup_grid_toolboxes', '_install_toolbox_switch',
                 '_apply_toolbox_visibility', '_drawing_groups',
                 '_draw_chart_of', '_on_cell_drawings', '_mirror_drawings',
                 '_clear_drawings_on'):
        setattr(_Stub, name, getattr(StrategyWindow, name))
    stub = _Stub()
    stub.chart = _Chart(main_times)
    stub.strategy = 'S'
    stub.contracts_of = lambda strategy: ['A_60', 'B_300']
    stub.loader = lambda strategy, contract: per_contract_frames[contract]
    stub.ismain_contracts = lambda contract: list(ismain)
    stub.ismain_series = {}
    stub.ismain_indicator_managers = {}
    stub.ismain_grid = {}
    stub._ismain_grid_len = {}
    stub._ismain_for = ''
    stub._kline_contract = 'A_60'
    stub.multi_period_layout = 'overlay'
    return stub


def test_ismain_overlay_only_on_main_contract():
    main = pd.date_range('2026-01-01 09:00', periods=10, freq='1min')
    coarse = pd.date_range('2026-01-01 09:04', periods=2, freq='5min')
    frames = {
        'A_60': pd.DataFrame({'time': main, 'open': 1.0, 'high': 1.0,
                              'low': 1.0, 'close': 1.0, 'volume': 1.0}),
        'B_300': pd.DataFrame({'time': coarse, 'open': 2.0, 'high': 2.0,
                               'low': 2.0, 'close': 2.0, 'volume': 2.0}),
    }
    stub = _window_stub(main, frames)
    # 主合约页 → 叠
    assert stub._ismain_contracts_for('A_60') == ['B_300']
    stub._build_ismain_overlays('A_60')
    assert list(stub.ismain_series) == ['B_300']
    series = stub.ismain_series['B_300']
    assert series.kind == 'Candlestick'
    assert series.options.get('legend') is False
    assert len(series.frames[-1]) == 2
    # 现在也带 `volume`（少了它多周期那格只剩一根成交量柱 ✗）
    assert list(series.frames[-1].columns) == [
        'time', 'open', 'high', 'low', 'close', 'volume']
    # 非主合约页 → 不叠 ✓
    assert stub._ismain_contracts_for('B_300') == []
    # 切换页面要清掉 ✓
    stub._clear_ismain_overlays()
    assert series.deleted is True and not stub.ismain_series


def test_ismain_frame_trims_rows_beyond_main_axis():
    """多周期行落在主图时间轴之外 → 裁掉（不然引擎会凭空拉长时间轴 ✗）"""
    main = pd.date_range('2026-01-01 09:00', periods=3, freq='1min')
    coarse = pd.date_range('2026-01-01 09:00', periods=5, freq='5min')
    frames = {
        'A_60': pd.DataFrame({'time': main}),
        'B_300': pd.DataFrame({'time': coarse, 'open': 2.0, 'high': 2.0,
                               'low': 2.0, 'close': 2.0}),
    }
    stub = _window_stub(main, frames)
    out = stub._ismain_frame('B_300')
    assert len(out) == 1, out
    assert out['time'].iloc[0] == main[0]


def test_update_ismain_overlays_pushes_replay_frames():
    """回放：调用方可以给"正在合成"的大周期 K 线，直接推上去 ✓"""
    main = pd.date_range('2026-01-01 09:00', periods=10, freq='1min')
    frames = {
        'A_60': pd.DataFrame({'time': main, 'open': 1.0, 'high': 1.0,
                              'low': 1.0, 'close': 1.0}),
        'B_300': pd.DataFrame({'time': main[:1], 'open': 2.0, 'high': 2.0,
                               'low': 2.0, 'close': 2.0}),
    }
    stub = _window_stub(main, frames)
    stub._build_ismain_overlays('A_60')
    series = stub.ismain_series['B_300']
    before = len(series.frames)
    replay_frame = pd.DataFrame({
        'time': list(main[:2]), 'open': 3.0, 'high': 3.0,
        'low': 3.0, 'close': 3.0})
    stub.update_ismain_overlays('A_60', {'B_300': replay_frame})
    assert len(series.frames) == before + 1
    assert float(series.frames[-1]['close'].iloc[-1]) == 3.0


# ------------------------------------------------------------ 3. bokeh
def test_bokeh_multiperiod_uses_plot_index_and_vertical_layout():
    plot = _read('minibt', 'strategy', 'bokeh_plot.py')
    # x 用重采样映射（否则多周期挤在主图最左边 ✗）
    assert "_klinesetting', None), 'plot_index'" in plot
    assert 'index = pd.Index([int(item) for item in _plot_index])' in plot
    # ismain 图与主图共享 x_range（不再要求长度一致）
    assert 'if main_x_range is not None:' in plot
    # 上下布局：多周期在上、主周期在下（以前是 row 左右排 ✗）
    #   ⚠ 比较前先压平空白：源码里这行可能被换行包过
    flat = ' '.join(plot.split())
    assert 'controls = column( *row_plots' in flat or 'controls = column(*row_plots' in flat
    assert '_lay = column(children=list(row_figs) + list(first_plot)' in plot


def test_bokeh_multiperiod_renders(tmp_path):
    """真的渲染一次 bokeh 图（`multcyle.py`）：以前 `__init__` 就崩 ✗"""
    import minibt.strategy.bokeh_plot as bp
    from minibt import Bt

    saved = bp.show
    bp.show = lambda *a, **k: None
    try:
        bt = Bt(auto=False)
        bt.addstrategy(str(REPO / 'tutorials' / 'basic' / 'multcyle.py'))
        bt.run(isplot=False)
        bt.bokeh_plot(save_plot=True, plot_cwd=str(tmp_path))
    finally:
        bp.show = saved
    html = next(tmp_path.glob('*bokeh_plot.html')).read_text(encoding='utf-8')
    assert 'bk-' in html and len(html) > 10000


# ------------------------------------------- 4. 多周期回放数据（逐根合成）
def test_resample_replay_is_progressive():
    """`resample(300, replay=True)`：和主周期等长、同一根大周期不断累加 ✓

    用户 2026-11-26 的多周期回放需求：1 分钟逐根回放时，5 分钟那根要像实时
    行情一样**在同一根上更新**（10:01 时是 10:00..10:01 的合成，10:04 时这根
    走完 == 普通 `resample()` 的最终值）。
    """
    from minibt import LocalDatas
    from minibt.indicators import FILED

    kline = LocalDatas.l2609_60.kline
    progress = kline.resample(300, replay=True)
    final = kline.resample(300)
    assert len(progress) == len(kline), '必须和主周期等长（逐根更新）'
    assert progress.cycle == 300 and progress.isresample is True
    frame = progress.pandas_object
    # 同一根 5 分钟：时间相同、high/low/volume 累加、close 取当前根
    group = frame.iloc[:5]
    assert len(set(group['datetime'])) == 1
    assert list(group['close']) == list(kline.pandas_object['close'].iloc[:5])
    assert group['high'].is_monotonic_increasing
    assert group['low'].is_monotonic_decreasing
    assert group['volume'].is_monotonic_increasing
    # 这一根走完 = 普通重采样的最终值 ✓
    end = frame.iloc[4]
    target = final.pandas_object.iloc[0]
    for col in ('open', 'high', 'low', 'close', 'volume'):
        assert float(end[col]) == float(target[col]), col
    # 下一根从新的一组开始 ✓
    assert frame['datetime'].iloc[5] > frame['datetime'].iloc[4]


def test_progressive_klines_are_deduped_for_display():
    """逐根累加数据画图前要去重（同一时间只能留一行，否则引擎拒绝 ✗）"""
    from minibt import LocalDatas

    main = pd.date_range('2026-01-01 09:00', periods=10, freq='1min')
    coarse = pd.to_datetime(['2026-01-01 09:00'] * 5
                            + ['2026-01-01 09:05'] * 5)
    frames = {
        'A_60': pd.DataFrame({'time': main, 'open': 1.0, 'high': 1.0,
                              'low': 1.0, 'close': 1.0}),
        'B_300': pd.DataFrame({'time': coarse, 'open': 2.0,
                               'high': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
                               'low': 2.0,
                               'close': [2.1, 2.2, 2.3, 2.4, 2.5,
                                         2.6, 2.7, 2.8, 2.9, 3.0]}),
    }
    stub = _window_stub(main, frames)
    out = stub._ismain_frame('B_300')
    assert len(out) == 2, out
    assert list(out['close']) == [2.5, 3.0], '要保留每组的**最后一行** ✓'


# ------------------------------- 5. 多周期"声明 / 检测 / 按主周期切片"
def _mini_strategy(with_ismain=True, coarse_cycle=300):
    from minibt import Bt, Config, LocalDatas, Strategy

    class Mini(Strategy):
        config = Config(islog=False)

        def __init__(self):
            self.k1 = self.get_kline(LocalDatas.l2609_60)
            self.k5 = self.k1.resample(coarse_cycle)
            if with_ismain:
                self.k5.ismain = True

        def next(self):
            ...

    bt = Bt(auto=False)
    bt.addstrategy(Mini)
    bt.run(isplot=False)
    return bt.strategies[0]


def test_period_group_and_siblings_by_symbol_cycle():
    """**声明方式**：不需要额外表 —— 同 `symbol` + 不同 `cycle` 就是多周期 ✓"""
    from minibt.strategy import multi_period as mp

    strategy = _mini_strategy()
    klines = mp.klines_of(strategy)
    assert len(klines) == 2
    main = mp.main_kline_of(strategy)
    assert main.cycle == 60
    # 同合约 → 同一组；siblings 不含自己
    assert [item.cycle for item in mp.period_group(strategy, main)] == [60, 300]
    assert [item.cycle for item in mp.siblings(strategy, main)] == [300]
    # ismain 声明 → 出现在"要和主图同页"的名单里
    assert [item.cycle for item in mp.ismain_siblings(strategy)] == [300]


def test_ismain_not_required_for_multi_layout():
    """没写 `ismain` → 多周期仍是一条独立 K 线（desk 默认多布局 ✓）"""
    from minibt.strategy import multi_period as mp

    strategy = _mini_strategy(with_ismain=False)
    assert [item.cycle for item in mp.siblings(strategy)] == [300]
    assert mp.ismain_siblings(strategy) == []
    assert mp.display_frames(strategy) == {}


def test_validate_flags_non_multiple_cycle():
    """检测：大周期不是最小周期的整数倍 → 给提示（不抛异常 ✓）"""
    from minibt.strategy import multi_period as mp
    from types import SimpleNamespace

    obj = SimpleNamespace()
    obj._btklinedataset = {
        'kline': SimpleNamespace(symbol='X', cycle=60, pandas_object=None),
        'kline1': SimpleNamespace(symbol='X', cycle=90, pandas_object=None),
    }
    notes = mp.validate(obj)
    assert any('整数倍' in note for note in notes), notes


def test_validate_flags_duplicate_cycle():
    """检测：同合约同周期出现两次 → 无法判断多周期关系，提示 ✓"""
    from minibt.strategy import multi_period as mp
    from types import SimpleNamespace

    obj = SimpleNamespace()
    obj._btklinedataset = {
        'kline': SimpleNamespace(symbol='X', cycle=60, pandas_object=None),
        'kline1': SimpleNamespace(symbol='X', cycle=60, pandas_object=None),
    }
    notes = mp.validate(obj)
    assert any('同周期' in note for note in notes), notes


def test_validate_flags_time_misalignment():
    """检测：大周期起始时间对不上主周期时间轴（时区 / 数据源不同）✓"""
    from minibt.strategy import multi_period as mp

    main_times = pd.date_range('2026-01-01 09:00', periods=10, freq='1min')
    shift = pd.Timedelta(hours=7)          # 整体错位 → 对不上
    coarse_times = pd.date_range('2026-01-01 09:04', periods=2, freq='5min') + shift
    obj = type('S', (), {})()
    obj._btklinedataset = {
        'kline': type('K', (), {'symbol': 'X', 'cycle': 60,
                                'pandas_object': pd.DataFrame(
                                    {'datetime': main_times,
                                     'open': 1.0, 'high': 1.0, 'low': 1.0,
                                     'close': 1.0, 'volume': 1.0})})(),
        'kline1': type('K', (), {'symbol': 'X', 'cycle': 300,
                                 'pandas_object': pd.DataFrame(
                                     {'datetime': coarse_times,
                                      'open': 1.0, 'high': 1.0, 'low': 1.0,
                                      'close': 1.0, 'volume': 1.0})})(),
    }
    notes = mp.validate(obj)
    assert any('起始时间' in note for note in notes), notes


def test_display_frames_progressive_from_main():
    """回放切片：`display_frames(index=…)` 只放到当前根，且大周期按小周期累加 ✓"""
    from minibt.strategy import multi_period as mp

    strategy = _mini_strategy()
    main = mp.main_kline_of(strategy)
    full = mp.display_frames(strategy)
    key = f'{main.symbol}_300'
    assert key in full
    early = mp.display_frames(strategy, index=1)      # 第 2 根 1 分钟
    assert len(early[key]) == 1, early[key]
    row = early[key].iloc[0]
    # 这根 5 分钟只有 2 根 1 分钟的合成值：close = 第 2 根的 close ✓
    closes = list(main.pandas_object['close'].iloc[:2])
    assert float(row['close']) == float(closes[-1])
    # 时间轴已去重、升序 ✓
    times = pd.to_datetime(full[key]['time'])
    assert times.is_monotonic_increasing and not times.duplicated().any()


def test_external_multi_period_csv_is_real_dataset(tmp_path, monkeypatch):
    """外部导入的多周期数据：`get_kline('DCE.v2701', 300)` 找本地 CSV ✓

    **不需要**从 1 分钟 resample —— 5 分钟 CSV（`duration=300`）直接当真实
    多周期数据用（`isresample=False`）；`ismain=True` 让它和主图同页 ✓
    """
    settings = tmp_path / 'setting.json'
    datas = tmp_path / 'datas'
    datas.mkdir(parents=True)
    monkeypatch.setenv('MINIBT_SETTINGS', str(settings))

    src = REPO / 'minibt' / 'data' / 'test' / 'l2609_60.csv'
    frame = pd.read_csv(src)
    frame['symbol'] = 'DCE.v2701'
    five = frame.iloc[::5].copy()
    five['duration'] = 300
    frame.to_csv(datas / 'DCE.v2701_60.csv', index=False)
    five.to_csv(datas / 'DCE.v2701_300.csv', index=False)

    from minibt import Bt, Config, Strategy

    class Mini(Strategy):
        config = Config(islog=False)

        def __init__(self):
            self.k1 = self.get_kline('DCE.v2701', 60)
            self.k5 = self.get_kline('DCE.v2701', 300, ismain=True)

        def next(self):
            ...

    bt = Bt(auto=False)
    bt.addstrategy(Mini)
    bt.run(isplot=False)
    strategy = bt.strategies[0]
    klines = {item.cycle: item for item in
              strategy._btklinedataset.values()}
    assert set(klines) == {60, 300}
    assert klines[300].isresample is False, '真实 5 分钟数据不该是 resample ✗'
    assert klines[300].ismain is True
    assert klines[300].symbol == klines[60].symbol == 'DCE.v2701'

    from minibt.strategy import multi_period as mp
    assert [item.cycle for item in mp.ismain_siblings(strategy)] == [300]
    frames = mp.display_frames(strategy, index=9)
    assert f'DCE.v2701_300' in frames


def test_replay_window_pushes_progressive_frames():
    """回放：每放出一根 1 分钟，就按当前进度重算大周期那根并推给窗口 ✓"""
    from minibt.strategy.replay_window import ReplayWindow

    strategy = _mini_strategy()
    captured: Dict[str, Any] = {}

    class _Win:
        strategy = 'S'
        contract = 'DCE_l2609_60'

        def update_ismain_overlays(self, contract=None, frames=None):
            captured['contract'] = contract
            captured['frames'] = frames

    stub = type('R', (), {})()
    stub.window = _Win()
    stub.index = 3
    stub._strategy_by_name = lambda name: strategy
    stub._reslice_ismain_indicators = lambda frames: None
    ReplayWindow._refresh_ismain(stub)
    frames = captured.get('frames') or {}
    key = [name for name in frames if name.endswith('_300')]
    assert key, frames
    # 只放到第 3 根 1 分钟 → 大周期那根是前 3 根的合成（1 行，去重后）
    frame = frames[key[0]]
    assert len(frame) == 1
    main = [item for item in strategy._btklinedataset.values()
            if item.cycle == 60][0]
    assert float(frame['close'].iloc[0]) == float(
        main.pandas_object['close'].iloc[2])


# ------------------------------------- 6. desk 本地图表：多周期不限制回放长度
def test_desk_replay_clock_follows_main_period():
    """desk 回放的时钟 = **主周期**（以前取 min(len) → 卡在 5 分钟那根 ✗）

    1 分钟 10000 根 + resample 出来的 5 分钟 2000 根：回放必须还能放到第
    10000 根（大周期那格放完就停在自己的最后一根，不越界 ✓）。
    """
    from minibt.desk.strategy_runner import _safe_btindex

    strategy = _mini_strategy()
    klines = list(strategy._btklinedataset.values())
    assert [len(item) for item in klines] == [10000, 2000]
    assert _safe_btindex(klines) == 9999
    # 空 / 坏数据不炸 ✓
    assert _safe_btindex([]) == -1
    assert _safe_btindex([None]) == -1


# --------------------------- 7. bokeh 回放：正在合成的大周期那根要 patch ✓
def test_progressive_ohlcv_matches_kline_version():
    from minibt import LocalDatas
    from minibt.strategy import multi_period as mp

    kline = LocalDatas.l2609_60.kline
    coarse = kline.resample(300)
    by_kline = mp.progressive_frame(kline, coarse)
    by_frame = mp.progressive_ohlcv(kline.pandas_object,
                                    coarse.pandas_object,
                                    coarse._klinesetting.plot_index)
    assert len(by_kline) == len(by_frame) == len(kline)
    for col, offset in (('open', 1), ('high', 2), ('low', 3), ('close', 4)):
        left = np.asarray(by_kline[col], dtype=float)
        right = np.asarray(by_frame[:, offset], dtype=float)
        assert np.allclose(left, right), col


def test_bokeh_replay_patches_forming_multi_period_bar():
    """bokeh 回放：5 分钟那根在"没走完"时就要按 1 分钟累加显示 ✓

    用户 2026-11-26 的「多周期细节回放」：1 分钟推进到第 4 根时，5 分钟那根
    也在同一根上更新（close = 第 4 根 1 分钟的 close），而不是等它收线才跳。
    """
    import minibt.strategy.bokeh_plot as bp
    from minibt import Bt

    saved = bp.show
    bp.show = lambda *a, **k: None
    try:
        bt = Bt(auto=False)
        bt.addstrategy(str(REPO / 'tutorials' / 'basic' / 'multcyle.py'))
        bt.run(isplot=False)
        reg: Dict[str, Any] = {}
        bp.plot(bt.strategies, True, None, False, None, '', 'x', False,
                volume_mode='sub', theme='light', live_sources=reg)
    finally:
        bp.show = saved

    prog = reg.get('multi_progressive') or {}
    assert prog, '多周期数据源没登记 ✗'
    expected = next(iter(prog.values()))
    keys = ('index', 'open', 'high', 'low', 'close')
    for current in (0, 4, 9, 23):
        bp.reveal_sources(reg, current)
        cds = next(item for item in reg['cds'] if item.id in prog)
        data = cds.data
        assert all(len(data[key]) == len(data['index']) for key in keys)
        assert int(data['index'][-1]) <= current
        assert abs(float(data['close'][-1])
                   - float(expected[current][4])) < 1e-6, current
        assert abs(float(data['open'][-1])
                   - float(expected[current][1])) < 1e-6, current


# ------------------------- 8. 多周期回放：粗周期页按时间切 + 合成根 + 指标重算
def _two_period_strategy(sma=3):
    from minibt import Bt, Config, LocalDatas, Strategy

    class Mini(Strategy):
        config = Config(islog=False, indicator_recompute=True)

        def __init__(self):
            self.k1 = self.get_kline(LocalDatas.l2609_60)
            self.k5 = self.k1.resample(300)
            self.ma = self.k5.close.sma(sma)

        def next(self):
            ...

    bt = Bt(auto=False)
    bt.addstrategy(Mini)
    bt.run(isplot=False)
    return bt.strategies[0]


def test_replay_slices_coarse_contract_by_time():
    """大周期页按**时间**切到主图当前那根（以前按主周期根数切 → 一次放完 ✗）"""
    from minibt.strategy.replay_window import ReplayWindow

    strategy = _two_period_strategy()
    main, coarse = list(strategy._btklinedataset.values())
    stub = type('S', (), {})()
    stub.frame = main.pandas_object
    stub.index = 13                      # 主图放到第 13 根（11:17）
    sliced = ReplayWindow._slice_by_time(
        stub, coarse.pandas_object.reset_index(drop=True))
    assert len(sliced) == 3, sliced      # 11:05 / 11:10 / 11:15
    assert list(sliced['datetime'].dt.strftime('%H:%M')) == [
        '11:05', '11:10', '11:15']


def test_replay_forming_bar_uses_finer_accumulation():
    """正在合成的那根大周期 K 线 = 小周期累加值（和实时图表一样 ✓）"""
    from minibt.strategy.replay_window import ReplayWindow

    strategy = _two_period_strategy()
    main, coarse = list(strategy._btklinedataset.values())
    stub = type('S', (), {})()
    stub.frame = main.pandas_object
    stub.index = 13
    sliced = ReplayWindow._slice_by_time(
        stub, coarse.pandas_object.reset_index(drop=True))
    out = ReplayWindow._forming_bar(stub, sliced)
    last = out.iloc[-1]
    rows = main.pandas_object.iloc[10:13]        # 11:15..11:17
    assert float(last['open']) == float(rows['open'].iloc[0])
    assert float(last['high']) == float(rows['high'].max())
    assert float(last['low']) == float(rows['low'].min())
    assert float(last['close']) == float(rows['close'].iloc[-1])
    assert float(last['volume']) == float(rows['volume'].sum())


def test_recompute_indicator_last_matches_manual():
    """指标回放精度 ①：按"正在合成"的 frame 重算指标最后值 ✓"""
    from minibt.strategy import multi_period as mp
    from minibt.indicators.core import KLine

    strategy = _two_period_strategy(sma=3)
    main, coarse = list(strategy._btklinedataset.values())
    datasets = strategy._btindicatordataset
    dataset = datasets[list(datasets)[-1]]
    frame = mp.progressive_frame(main, coarse).iloc[:12]
    frame = frame.drop_duplicates('datetime', keep='last').reset_index(drop=True)
    value = mp.recompute_indicator_last(dataset, coarse, frame)
    assert value is not None and np.isfinite(float(value))
    # 手工验证：同样 3 根大周期收盘价的 sma(3) ✓
    manual_frame = coarse.pandas_object.iloc[:len(frame)].reset_index(drop=True)
    manual_frame = manual_frame.assign(
        close=frame['close'].to_numpy()[:len(manual_frame)])
    manual = KLine(manual_frame)
    expected = float(np.asarray(manual.close.sma(3))[-1])
    assert abs(float(value) - expected) < 1e-6, (value, expected)


def test_recompute_indicator_last_is_safe_without_recipe():
    """没有重算元信息 / 坏 frame → 返回 None（调用方退回预计算值 ✓）"""
    from minibt.strategy import multi_period as mp

    class _Plain:
        pass

    assert mp.recompute_indicator_last(_Plain(), None, None) is None
    assert mp.recompute_indicator_last(_Plain(), None,
                                       pd.DataFrame({'close': [1.0]})) is None


def test_reslice_applies_replay_last_override():
    """`IndicatorSpec.replay_last=(位置, 值)` 要盖到切片后的值上 ✓"""
    from types import SimpleNamespace
    from minibt.strategy.realtime import IndicatorManager

    spec = SimpleNamespace(replay_last=(2, 99.0))
    values = np.array([1.0, 2.0, 3.0, 4.0])
    out = IndicatorManager._apply_replay_last(spec, values, len(values))
    assert list(out) == [1.0, 2.0, 99.0, 4.0]
    # 位置越界 / 没设置 → 原样返回 ✓
    spec.replay_last = (10, 1.0)
    assert list(IndicatorManager._apply_replay_last(
        spec, values, len(values))) == [1.0, 2.0, 3.0, 4.0]
    spec.replay_last = None
    assert list(IndicatorManager._apply_replay_last(
        spec, values, len(values))) == [1.0, 2.0, 3.0, 4.0]


def test_replay_indicator_window_matches_full_history_for_ma():
    """方案②：只取最后 N 根重算，对 MA 这类有限记忆指标结果一致 ✓"""
    from minibt.strategy import multi_period as mp

    strategy = _two_period_strategy(sma=3)
    main, coarse = list(strategy._btklinedataset.values())
    dataset = strategy._btindicatordataset[
        list(strategy._btindicatordataset)[-1]]
    frame = mp.progressive_frame(main, coarse).iloc[:60]
    frame = frame.drop_duplicates('datetime', keep='last').reset_index(drop=True)
    full = mp.recompute_indicator_last(dataset, coarse, frame)
    window = mp.recompute_indicator_last(dataset, coarse, frame.iloc[-10:])
    assert full is not None and window is not None
    assert abs(float(full) - float(window)) < 1e-6, (full, window)


def test_replay_config_switches():
    """`Config.replay_indicator_recompute` / `replay_indicator_window` 两个开关 ✓"""
    from minibt import Config

    config = Config()
    assert config.replay_indicator_recompute is True
    assert int(config.replay_indicator_window) == 600
    source = (REPO / 'minibt' / 'strategy' / 'replay_window.py').read_text(
        encoding='utf-8')
    assert 'replay_indicator_recompute' in source
    assert 'replay_indicator_window' in source


def test_desk_local_replay_slices_coarse_cell_by_time():
    """desk 本地图表回放：多周期格按**时间**切 + 合成根（JS 源码护栏）✓

    用户 2026-11-26 需求⑦：desk 本地图表（编辑器加策略 → 回放）里，1 分钟是
    主时钟，5 分钟格那根要跟着"在同一根上更新"，而不是一次性放出一大段。
    """
    page = (REPO / 'jslib' / 'src' / 'desk' / 'local-chart-page.ts').read_text(
        encoding='utf-8')
    block = page.split('const mainCycle = this.cycleOfCell(0);', 1)[1]
    block = block.split('this.cellBars[index] = bars.slice(0, step);', 1)[0]
    assert 'const coarse = this.cycleOfCell(index) > mainCycle;' in block
    assert 'if (Number(bar.time) > mainTime) break;' in block
    assert 'h = Math.max(h, Number(fine.high) || 0);' in block
    assert 'v += Number(fine.volume) || 0;' in block
    assert 'shown[shown.length - 1] = {' in block


def test_desk_replay_last_override_channel():
    """desk 多周期回放的**指标覆盖**通道（后端算 → 前端覆盖最后一点）✓"""
    from desk_source import legacy_app_source
    app = legacy_app_source()
    # 后端：算 + 推
    assert 'def _local_replay_last_items(' in app
    assert "'type': 'local_replay_last'" in app
    assert 'recompute_indicator_last' in app
    # 前端：收 + 应用
    page = (REPO / 'jslib' / 'src' / 'desk' / 'local-chart-page.ts').read_text(
        encoding='utf-8')
    assert 'applyReplayLast(' in page
    assert 'replayLastOverrides' in page
    assert 'sliced[at] = [override.time, override.value];' in page
    app_ts = (REPO / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    assert "case 'local_replay_last': {" in app_ts
    assert 'page.applyReplayLast(patch as never);' in app_ts


# ------------------------------- 9. 多周期独立 pane（Config.multi_period_layout）
def test_config_multi_period_layout_default_grid():
    from minibt import Config

    assert Config().multi_period_layout == 'grid'


class _PaneChart:
    """记录 `add_pane` / `pane_add_series` / `swap_panes` 调用的假图表 ✓"""

    def __init__(self, times):
        self.candle_data = pd.DataFrame({'time': list(times)})
        self.calls: List[Any] = []
        self._panes = 1

    def add_pane(self, preserve_empty: bool = False) -> int:
        index = self._panes
        self._panes += 1
        self.calls.append(('add_pane', index))
        return index

    def pane_add_series(self, index: int, kind: str, name: str = '',
                        **options):
        series = _Series(kind, name, options)
        self.calls.append(('series', index, kind, name))
        return series

    def swap_panes(self, first: int, second: int):
        self.calls.append(('swap', first, second))


def test_ismain_pane_above_main_order():
    """`pane` 模式：多周期 pane 建在 1..k → swap 后主图在下面（顺序对）✓"""
    from minibt.strategy.strategy_window import StrategyWindow

    main = pd.date_range('2026-01-01 09:00', periods=10, freq='1min')
    coarse = pd.date_range('2026-01-01 09:04', periods=2, freq='5min')
    frames = {
        'A_60': pd.DataFrame({'time': main, 'open': 1.0, 'high': 1.0,
                              'low': 1.0, 'close': 1.0}),
        'B_300': pd.DataFrame({'time': coarse, 'open': 2.0, 'high': 2.0,
                               'low': 2.0, 'close': 2.0}),
    }

    class _Stub:
        pass

    for name in ('_ismain_contracts_for', '_ismain_frame',
                 '_build_ismain_panes', '_clear_ismain_overlays',
                 '_clear_ismain_grid',
                 '_clear_ismain_indicators',
                 'update_ismain_overlays', '_main_contract_name',
                 '_contract_widget',
                 '_refresh_legend_widths', '_bar_items',
                 '_setup_grid_toolboxes', '_install_toolbox_switch',
                 '_apply_toolbox_visibility', '_drawing_groups',
                 '_draw_chart_of', '_on_cell_drawings', '_mirror_drawings',
                 '_clear_drawings_on',
                 '_on_contract', '_apply_pane_stretch'):
        setattr(_Stub, name, getattr(StrategyWindow, name))
    stub = _Stub()
    stub.chart = _PaneChart(main)
    stub.strategy = 'S'
    stub.contracts_of = lambda strategy: ['A_60', 'B_300']
    stub.loader = lambda strategy, contract: frames[contract]
    stub.ismain_contracts = lambda contract: ['B_300']
    stub.ismain_series = {}
    stub.ismain_indicator_managers = {}
    stub.ismain_grid = {}
    stub._ismain_grid_len = {}
    stub._ismain_for = ''
    stub._main_pane_index = 0
    stub._kline_contract = 'A_60'
    stub.multi_period_layout = 'pane'

    stub._build_ismain_panes('A_60')
    kinds = [call[0] for call in stub.chart.calls]
    assert kinds == ['add_pane', 'series', 'swap'], kinds
    assert stub.chart.calls[0][1] == 1                 # 多周期 pane = 1
    assert stub.chart.calls[1][1] == 1
    assert stub.chart.calls[1][2:] == ('Candlestick', 'B_300')
    assert stub.chart.calls[2] == ('swap', 0, 1)        # 多周期换到上面
    assert stub._main_pane_index == 1                   # 主图现在在 index 1 ✓
    # 主图比例按 `_main_pane_index`（不再写死 0）✓
    stretches: List[Any] = []
    stub.chart.pane_count = lambda: 3
    stub.chart.set_pane_stretch = lambda index, factor: stretches.append(
        (index, factor))
    stub._apply_pane_stretch()
    assert stretches == [(0, 1.0), (1, 3.0), (2, 1.0)], stretches
    # 切页/换合约要清掉 ✓
    stub._clear_ismain_overlays()
    assert stub._main_pane_index == 0 and not stub.ismain_series


def test_pane_mode_wired_from_config():
    """两个入口都按 `Config.multi_period_layout` 切换模式 ✓"""
    for path in ('minibt/strategy/realtime.py',
                 'minibt/strategy/replay_window.py'):
        source = (REPO / path).read_text(encoding='utf-8')
        assert 'multi_period_layout' in source, path
        assert 'set_contract(self.window.contract, force=True)' in source, path


# ----------------------- 10. 多周期"自己那个周期"的指标也要画
def test_ismain_indicators_use_their_own_period():
    """多周期指标按**它自己的周期**算（5 分钟 MA 用 5 分钟收盘价）✓"""
    from minibt.strategy import multi_period as mp

    strategy = _two_period_strategy(sma=3)
    main, coarse = list(strategy._btklinedataset.values())
    datasets = strategy._btindicatordataset
    dataset = datasets[list(datasets)[-1]]
    # 指标挂在**大周期**那条 K 线上（plot_id 不同）✓
    assert int(getattr(dataset, 'plot_id', -1)) == int(getattr(
        coarse, 'plot_id', -2))
    assert int(getattr(dataset, 'plot_id', -1)) != int(getattr(
        main, 'plot_id', -1))
    # 用大周期自己的 frame 重算 → 行数/时间都是大周期的 ✓
    frame = mp.progressive_frame(main, coarse).iloc[:12]
    frame = frame.drop_duplicates('datetime', keep='last').reset_index(drop=True)
    value = mp.recompute_indicator_last(dataset, coarse, frame)
    assert value is not None and np.isfinite(float(value))


def test_window_builds_ismain_indicator_managers():
    """`StrategyWindow` 会用策略对象建"多周期指标管理器"（两种模式都建）✓"""
    source = (REPO / 'minibt' / 'strategy' / 'strategy_window.py').read_text(
        encoding='utf-8')
    assert 'self.strategy_lookup' in source
    assert 'def _build_ismain_indicators(' in source
    assert 'def reslice_ismain_indicators(' in source
    assert 'def _clear_ismain_indicators(' in source
    # pane 模式：指标画进它那块 pane；overlay 模式：新建副图
    assert "self._build_ismain_indicators(\n                    contract, pane_of=getattr(self, '_ismain_pane_of', None))" in source
    assert "_build_ismain_indicators(contract)" in source
    # 两个入口都注入查表函数
    for path in ('minibt/strategy/realtime.py',
                 'minibt/strategy/replay_window.py'):
        text = (REPO / path).read_text(encoding='utf-8')
        assert 'strategy_lookup' in text, path
    # 回放：每根推进多周期指标（切片 + 最后一点覆盖）
    replay = (REPO / 'minibt' / 'strategy' / 'replay_window.py').read_text(
        encoding='utf-8')
    assert 'def _reslice_ismain_indicators(' in replay
    assert '_ismain_overrides(' in replay
    # 实时：每拍刷新
    realtime = (REPO / 'minibt' / 'strategy' / 'realtime.py').read_text(
        encoding='utf-8')
    assert 'reslice_ismain_indicators(' in realtime


class _IndSeries:
    def __init__(self, kind: str, name: str):
        self.kind = kind
        self.name = name
        self.frames: List[pd.DataFrame] = []

    def set(self, frame, *a, **k):
        self.frames.append(frame)

    def update(self, *a, **k): pass
    def delete(self): pass
    def applyOptions(self, *a, **k): pass
    def apply_options(self, *a, **k): pass
    def color_by(self, *a, **k): pass
    def options(self): return {}


class _IndChart:
    def __init__(self):
        self.series: List[_IndSeries] = []

    def add_series(self, kind, name='', pane_index=None, **options):
        series = _IndSeries(kind, name)
        self.series.append(series)
        return series

    def pane_add_series(self, index, kind, name='', **options):
        series = _IndSeries(kind, name)
        self.series.append(series)
        return series

    def add_pane(self, *a, **k):
        return 1


def _indicator_window_stub(strategy, main, coarse):
    from minibt.strategy.strategy_window import StrategyWindow

    class _Stub:
        pass

    for name in ('_ismain_contracts_for', '_ismain_frame',
                 '_build_ismain_indicators', '_clear_ismain_indicators',
                 '_strategy_object', '_ismain_kline', '_main_contract_name'):
        setattr(_Stub, name, getattr(StrategyWindow, name))
    stub = _Stub()
    stub.chart = _IndChart()
    stub.strategy = 'S'
    stub.contracts_of = lambda s: [f'{main.symbol}_{main.cycle}',
                                   f'{coarse.symbol}_{coarse.cycle}']
    stub.loader = lambda s, c: (main if c.endswith(str(main.cycle))
                                else coarse).pandas_object
    stub.ismain_contracts = lambda c: [f'{coarse.symbol}_{coarse.cycle}']
    stub.strategy_lookup = lambda name: strategy
    stub.ismain_indicator_managers = {}
    stub._kline_contract = f'{main.symbol}_{main.cycle}'
    return stub


def test_window_builds_ismain_indicators_with_coarse_times():
    """多周期指标按**大周期自己的时间轴**创建（5 分钟 = 2000 根）✓"""
    strategy = _two_period_strategy(sma=3)
    main, coarse = list(strategy._btklinedataset.values())
    stub = _indicator_window_stub(strategy, main, coarse)
    stub._build_ismain_indicators(f'{main.symbol}_{main.cycle}')

    key = f'{coarse.symbol}_{coarse.cycle}'
    assert list(stub.ismain_indicator_managers) == [key]
    manager, specs, kline = stub.ismain_indicator_managers[key]
    assert kline is coarse
    assert [spec.name for spec in specs] == ['pta_sma']
    assert manager.series, '没有创建指标序列 ✗'
    frame = manager.series[0].frames[-1]
    assert len(frame) == len(coarse), (len(frame), len(coarse))
    times = pd.to_datetime(frame['time'])
    assert times.is_monotonic_increasing
    gaps = times.diff().dropna().unique()
    assert all(gap >= pd.Timedelta(minutes=5) for gap in gaps), gaps[:3]
    # 清理 ✓
    stub._clear_ismain_indicators()
    assert stub.ismain_indicator_managers == {}


def test_ismain_frame_adds_time_column():
    """loader 只给 `datetime` 时也要补出 `time`（不然指标静默不画 ✗）"""
    strategy = _two_period_strategy(sma=3)
    main, coarse = list(strategy._btklinedataset.values())
    stub = _indicator_window_stub(strategy, main, coarse)
    frame = stub._ismain_frame(f'{coarse.symbol}_{coarse.cycle}')
    assert 'time' in frame.columns
    assert 'datetime' not in frame.columns


# ------------------- 11. desk 本地图表：多周期 = 多布局（一格一条 K 线）
def _load_tutorial_module(name: str = 'tutorials_basic_multcyle_t'):
    import importlib.util
    import sys as _sys

    path = REPO / 'tutorials' / 'basic' / 'multcyle.py'
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    _sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        _sys.modules.pop(spec.name, None)
    return module


def test_desk_local_chart_builds_two_cells_for_multi_period():
    """desk 加载多周期策略 → 自动左右两格：1 分钟 + 5 分钟各一格 ✓

    示例现在用的是 `tutorials/basic/datas/` 里**从天勤下载的真实数据**
    （1 分钟 + 5 分钟两份 CSV，各自都是独立数据集）。desk 按策略静态分析
    出的 2 个数据名 → 左右两格 + 每格自己的 K 线 / 均线 / RSI ✓
    """
    from minibt import LocalDatas
    from minibt.desk.app import Desk

    # 数据目录登记过（示例在 import 时就 `LocalDatas.add(…, rewrite=False)`）
    LocalDatas.add(str(REPO / 'tutorials' / 'basic' / 'datas'), rewrite=False)
    module = _load_tutorial_module()

    from minibt.desk import strategy_plan
    plan = strategy_plan.analyze(str(REPO / 'tutorials' / 'basic' / 'multcyle.py'))
    assert plan['contracts'] == ['DCE_v2701_60', 'DCE_v2701_300'], plan

    desk = Desk(offline=True)
    sent: List[Any] = []
    desk.sender = sent.append
    desk.push = lambda payload=None: sent.append(payload)

    store = desk.local_store()
    frames = [(name, pd.read_csv(store.path_of(name)))
              for name in plan['contracts']]
    desk._on_local_load({'name': frames[0][0], 'cell': 0, 'page': ''})
    desk._auto_layout_local(list(plan['contracts']), current=frames[0][0])
    sent.clear()

    job = 1
    desk._local_strategy_jobs[frames[0][0]] = job
    desk._run_local_strategy_overlay(
        frames[0][0], 0, str(REPO / 'tutorials' / 'basic' / 'multcyle.py'),
        module.Multicycle, frames, job, '', list(plan['contracts']), False)

    # 1) 两格：1 分钟 + 5 分钟（都是真实 CSV，没有虚拟数据）✓
    cells = dict(desk._local_cell_names)
    assert set(cells.values()) == {'DCE_v2701_60', 'DCE_v2701_300'}, cells
    assert not [name for name in cells.values() if '#' in str(name)], cells
    assert not store.virtual_names(), '真实多周期数据不该再注册虚拟数据集 ✗'
    # 2) 每格都有自己的指标：主图 MA + 副图 RSI ✓
    indicators = {}
    for patch in sent:
        if isinstance(patch, dict) and patch.get('type') == 'local_indicator':
            indicators[int(patch.get('cell') or 0)] = [
                (item.get('label'), item.get('pane'))
                for item in (patch.get('items') or [])]
    assert {0, 1} <= set(indicators), indicators
    for cell, items in indicators.items():
        assert [item[0] for item in items] == ['pta_sma', 'pta_rsi'], items
        assert items[0][1] == '', items          # MA 叠在主图
        assert items[1][1].startswith('strategy:rsi'), items
    # 3) 两条线的数据行数 = 各自 CSV 的根数（5 分钟那格 2000 根）✓
    lengths = {}
    for patch in sent:
        if not (isinstance(patch, dict)
                and patch.get('type') == 'local_indicator'):
            continue
        cell = int(patch.get('cell') or 0)
        lengths[cell] = {item.get('label'): len(item.get('data') or [])
                         for item in (patch.get('items') or [])}
    assert max(lengths[0].values()) > 9000, lengths          # 1 分钟 ~10000
    assert 1800 < max(lengths[1].values()) <= 2000, lengths  # 5 分钟 2000


def test_desk_virtual_period_for_resampled_strategy():
    """`resample()` 出来的派生周期仍然支持（注册虚拟数据 → 也是一格）✓"""
    from minibt import LocalDatas
    from minibt.desk.app import Desk
    from minibt.desk import strategy_overlay as so

    from minibt import Config, Strategy

    class Mini(Strategy):
        config = Config(islog=False)
        params = {'length': 20}

        def __init__(self):
            self.k1 = self.get_kline('DCE_v2701_60')
            self.k5 = self.k1.resample(300)
            self.ma5 = self.k5.close.sma(20, overlap=True)

        def next(self):
            ...

    frame = (REPO / 'tutorials' / 'basic' / 'datas'
             / 'DCE_v2701_60.csv')
    frame = pd.read_csv(frame)
    desk = Desk(offline=True)
    desk.push = lambda payload=None: None
    desk._on_local_load({'name': 'DCE_v2701_60', 'cell': 0, 'page': ''})
    result = so.run_overlay(frame, Mini, 'DCE_v2701_60', 60, replay=True,
                            replay_bars=640,
                            frames=[('DCE_v2701_60', frame)])
    assert result.get('ok'), result.get('error')
    extra = desk._register_derived_periods(
        result['runner'], 'DCE_v2701_60', [('DCE_v2701_60', frame)])
    assert extra and extra[0].endswith('#300'), extra
    assert extra[0] in desk.local_store().virtual_names()
    assert result['runner'].dataset_alias, '别名没设 → 指标会堆到主图 ✗'



def test_desk_frontend_keeps_derived_cell_bars():
    """前端：布局补丁晚于 K 线时，**不能**把多周期那一格的 K 线覆盖掉 ✓

    用户 2026-11-26（`tradingview/1.png`）：5 分钟那格的 K 线"闪一下就没了"。
    根因：`setLayoutSpec()` 会按"新格子 = 第一格数据"初始化 → 刚刚收到的
    5 分钟 K 线被 1 分钟数据覆盖；另外虚拟数据名（`<CSV>#<周期>`）没有页面
    "正在显示"它 → `local_kline` 按名字路由找不到页面、补丁被丢弃 ✗。
    """
    page = (REPO / 'jslib' / 'src' / 'desk' / 'local-chart-page.ts').read_text(
        encoding='utf-8')
    # ★ 按**数据名**存（以前按格号 → 关掉一格后重放会把第 1 格重置 ✗）
    assert 'private localKlinePatches = new Map<string, Record<string, unknown>>();' in page
    # 收到补丁就记下来（按名字）
    assert 'this.localKlinePatches.set(' in page
    assert "const key = String(payload.name || payload.symbol" in page
    # 格数不够 → 先把布局补出来（否则 cell 被夹回 0 ✗）
    assert 'if (this.attached && !this._reapplyingKline' in page
    assert '&& rawCell >= this.cells.length) {' in page
    assert 'this.setLayoutSpec(layoutSpecForCount(rawCell + 1), false);' in page
    # 布局重建后**按名字**找到它现在在第几格再重放（对不上就跳过 ✓）
    assert 'for (const [name, payload] of [...this.localKlinePatches]) {' in page
    assert 'const at = this.cellSymbols.findIndex(' in page
    assert 'if (at < 0 || at >= total) continue;' in page
    # 重放时不重复 toast / 不清线 / 不退出回放
    assert 'if (!this._reapplyingKline) this.toast(' in page
    # 布局补丁里"有名字但没 K 线"的格 → 主动向后端要一次（keep_indicators ✓）
    assert "if ((this.cellBars[index] || []).length) return;   // 已经有数据" in page
    assert "this.options.onCommand?.('local_load', {" in page
    assert 'keep_indicators: true, active: false,' in page
    # 路由：虚拟数据名找不到页面 → 兜底给当前页 ✓
    app_ts = (REPO / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    assert app_ts.count('if (!pages.length && !target) {') >= 2
    assert 'if (active instanceof LocalChartPage) pages = [active];' in app_ts


def test_desk_replay_pushes_indicators_for_every_cell():
    """进入回放时后端把**每一格**的指标重推一遍（5 分钟那格不能没指标 ✓）"""
    from desk_source import legacy_app_source
    app = legacy_app_source()
    block = app.split('def _on_replay_price(', 1)[1].split(
        'def _runner_bar_index', 1)[0]
    assert 'if reset and cells:' in block
    assert '_local_indicator_payload(' in block
    assert 'for cell_index, cell_name in list(' in block
    # 前端：startReplay 每一格都带（缺的用 localBarsByCell / localIndicators 兜底）
    page = (REPO / 'jslib' / 'src' / 'desk' / 'local-chart-page.ts').read_text(
        encoding='utf-8')
    assert 'const total = Math.max(this.cells.length, this.cellBars.length);' in page
    assert '|| this.localBarsByCell[index] || []).slice();' in page
    # 回放指标：这一格不在 replayCells 里 / 还没放出 K 线时不能把指标全过滤掉
    assert "|| (this.localIndicators[index]?.items as" in page
    assert 'const first = head ? Number(head.time) : -Infinity;' in page
    assert 'const last = tail ? Number(tail.time) : Infinity;' in page


def test_desk_ctrl_c_exits_quietly():
    """Ctrl+C 关闭 desk 不要打 traceback（用户 2026-11-26 报的 `flush_outbox` ✗）"""
    window = (REPO / 'minibt' / 'desk' / 'app_window.py').read_text(
        encoding='utf-8')
    # 定时器槽包一层（截住 KeyboardInterrupt → 优雅退出）
    assert 'self._outbox_timer.timeout.connect(self._flush_outbox_safe)' in window
    assert 'def _flush_outbox_safe(self) -> None:' in window
    assert 'except KeyboardInterrupt:' in window
    # 装了 SIGINT handler + 让 Qt 定期回到解释器的"信号泵"
    assert 'def _install_sigint_handler(self) -> None:' in window
    assert 'signal.signal(signal.SIGINT, _handler)' in window
    assert 'self._signal_timer.timeout.connect(lambda: None)' in window
    assert "print('[desk] 收到 Ctrl+C → 正在退出…', flush=True)" in window
    # Qt 事件循环 + 补丁发送 都兜住
    from desk_source import legacy_app_source
    app = legacy_app_source()
    assert "print('[desk] 收到 Ctrl+C → 已退出', flush=True)" in app
    flush = app.split('def flush_outbox(', 1)[1].split('def _push_now', 1)[0]
    assert 'except KeyboardInterrupt:' in flush


# ------------------- 12. 多周期指标的时间轴 / 慢速回放
def test_derived_period_indicators_use_their_own_timestamps():
    """派生周期（`resample`）的指标必须贴**它自己**的时间戳 ✓

    用户 2026-11-26（`tradingview/2.png`）：主图均线出现一个"明显不对"的折点、
    回放时大周期没有指标。根因：`StrategyRunner.frame(plot_id)` 按数据源名找
    数帧，派生周期没有 CSV → 退回**主周期**的 frame → 5 分钟的指标值被贴上
    1 分钟的时间戳 ✗（图上位置错；回放里那些时间点在 5 分钟图上不存在 →
    LWC 直接不画）。
    """
    from minibt import Config, LocalDatas, Strategy
    from minibt.desk import strategy_overlay as so

    LocalDatas.add(str(REPO / 'tutorials' / 'basic' / 'datas'),
                   rewrite=False)

    class Mini(Strategy):
        config = Config(islog=False)
        params = {'length': 20}

        def __init__(self):
            self.k1 = self.get_kline('DCE_v2701_60')
            self.k5 = self.k1.resample(300)
            self.ma1 = self.k1.close.sma(20, overlap=True)
            self.ma5 = self.k5.close.sma(20, overlap=True)

        def next(self):
            ...

    frame = pd.read_csv(REPO / 'tutorials' / 'basic' / 'datas'
                        / 'DCE_v2701_60.csv')
    result = so.run_overlay(frame, Mini, 'DCE_v2701_60', 60,
                            replay=True, replay_bars=640,
                            frames=[('DCE_v2701_60', frame)])
    assert result.get('ok'), result.get('error')
    # 每条线的采样间隔：1 分钟那条 60s，5 分钟那条 300s ✓
    #   （`source_of` 对派生周期的分组由 desk 的 `dataset_alias` 决定，
    #    这里只校验**时间轴**，所以按所有分组一起看 ✓）
    steps = []
    for group in (result.get('groups') or {}).values():
        for item in group:
            data = item['data']
            gaps = {int(data[i + 1][0]) - int(data[i][0])
                    for i in range(min(len(data) - 1, 40))}
            steps.append(gaps)
    assert any(gaps and max(gaps) == 60 for gaps in steps), steps
    assert any(300 in gaps for gaps in steps), steps


def test_replay_speeds_include_slow_gears():
    """慢速档 0.1x / 0.2x（用户 2026-11-26 要求）✓"""
    replay = (REPO / 'jslib' / 'src' / 'desk' / 'replay.ts').read_text(
        encoding='utf-8')
    assert "['0.1x', 0.5], ['0.2x', 1], ['0.5x', 2]" in replay
    # 小数速度不能被夹成 1（以前 `Math.max(1, …)` ✗）
    assert 'Math.max(0.1, Number(speed) || 5)' in replay
    assert 'Math.max(0.1, Number(perSecond) || 5)' in replay


def test_replay_last_override_only_targets_coarse_cell():
    """回放"合成根"的指标覆盖：**只能**落在大周期格，且时间是 5 分钟整点 ✓

    用户 2026-11-26（`tradingview/1.png`）：1 分钟主图的均线最后一点明显不对
    （变成 5 分钟 MA 的值 9287，而价格 9333）。根因：
    `Desk._local_replay_last_items()` 里 `runner.source_of()` 对"策略自己
    `get_kline` 拿到的真实 CSV"有时返回 '' → 兜底成了**第 0 格** → 5 分钟的
    指标值被覆盖到 1 分钟主图最后一根上 ✗。另外覆盖点用了主周期的时间 →
    在 5 分钟线上多出一个"半路"时间点（线多抖一下）✗。
    """
    import importlib.util
    import sys as _sys

    from minibt.desk import strategy_overlay as so
    from minibt.desk.app import Desk

    path = REPO / 'tutorials' / 'basic' / 'multcyle.py'
    spec = importlib.util.spec_from_file_location('t.ovr_t', str(path))
    module = importlib.util.module_from_spec(spec)
    _sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        _sys.modules.pop(spec.name, None)

    datas = REPO / 'tutorials' / 'basic' / 'datas'
    f60 = pd.read_csv(datas / 'DCE_v2701_60.csv')
    f300 = pd.read_csv(datas / 'DCE_v2701_300.csv')
    frames = [('DCE_v2701_60', f60), ('DCE_v2701_300', f300)]
    result = so.run_overlay(f60, module.Multicycle, 'DCE_v2701_60', 60,
                            replay=True, replay_bars=640, frames=frames)
    assert result.get('ok'), result.get('error')
    runner = result['runner']
    # ★ 模拟真实流程里出现过的情况：source_of 返回 ''
    runner.source_of = lambda pid: ''
    desk = Desk(offline=True)
    desk.push = lambda payload=None: None
    desk._local_cell_names = {0: 'DCE_v2701_60', 1: 'DCE_v2701_300'}
    info = {'runner': runner, 'frames': frames, 'orders': 0,
            'targets': 0, 'steps': 0, 'replay_index': 100}
    desk._replay_last_at = 0
    cells = desk._local_replay_last_items(info, 3000)
    assert cells, '大周期格的指标覆盖丢了 ✗'
    assert [item['cell'] for item in cells] == [1], cells   # 只能是第 2 格 ✓
    for item in cells[0]['items']:
        assert item['time'] % 300 == 0, item                # 5 分钟整点 ✓
        assert item['value'] == item['value'], item         # 不是 NaN ✓
    # 前端：主周期格不参与覆盖 / 时间对不上时改最后一点的值、不追加时间点
    page = (REPO / 'jslib' / 'src' / 'desk' / 'local-chart-page.ts').read_text(
        encoding='utf-8')
    assert 'if (this.cycleOfCell(index) <= mainCycle) continue;' in page
    assert 'sliced[sliced.length - 1] =\n                                [lastRow[0], override.value];' in page \
        or '[lastRow[0], override.value]' in page


def test_replay_last_uses_main_time_and_caches_progress(monkeypatch=None):
    """回放指标重算：给**主图时间**就与行号无关；`progressive_frame` 只建一次 ✓

    用户 2026-11-26：5 分钟指标"只有收线才更新"。前端以前把**鼠标那格**的下标
    当主图行号传给后端（点 5 分钟格时是 600）→ 后端按主图第 600 根切 → 算出来
    是回放开头的值 → 时间对不上被前端丢掉 ✗。现在前端传主图行号 + `main_time`，
    后端优先按时间切；另外 `progressive_frame()`（2000 组 python 循环，万行
    ~100ms）以前每拍重建 → 现在缓存（第二次起 ~34ms / 2 个指标）。
    """
    import importlib.util
    import sys as _sys
    import time as _time

    from minibt.desk import strategy_overlay as so
    from minibt.desk.app import Desk
    from minibt.strategy import multi_period as mp

    path = REPO / 'tutorials' / 'basic' / 'multcyle.py'
    spec = importlib.util.spec_from_file_location('t.ovr_mt', str(path))
    module = importlib.util.module_from_spec(spec)
    _sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        _sys.modules.pop(spec.name, None)

    datas = REPO / 'tutorials' / 'basic' / 'datas'
    f60 = pd.read_csv(datas / 'DCE_v2701_60.csv')
    f300 = pd.read_csv(datas / 'DCE_v2701_300.csv')
    frames = [('DCE_v2701_60', f60), ('DCE_v2701_300', f300)]
    result = so.run_overlay(f60, module.Multicycle, 'DCE_v2701_60', 60,
                            replay=True, replay_bars=640, frames=frames)
    runner = result['runner']
    desk = Desk(offline=True)
    desk.push = lambda payload=None: None
    desk._local_cell_names = {0: 'DCE_v2701_60', 1: 'DCE_v2701_300'}
    info = {'runner': runner, 'frames': frames, 'orders': 0,
            'targets': 0, 'steps': 0, 'replay_index': 100}
    main_time = int(pd.Timestamp(f60['datetime'].iloc[3004]).timestamp())

    # ① 行号给错（5 分钟格的下标）但带 main_time → 结果和正确行号一致 ✓
    desk._replay_last_at = 0
    right = desk._local_replay_last_items(info, 3004, '', main_time=main_time)
    desk._replay_last_at = 0
    wrong = desk._local_replay_last_items(info, 600, '', main_time=main_time)
    assert right and wrong
    assert right[0]['items'][0]['value'] == wrong[0]['items'][0]['value']

    # ② 同一根大周期内（逐根推进）值会跟着合成 K 线变化 ✓
    values = []
    for index in (3004, 3008, 3011):
        stamp = int(pd.Timestamp(f60['datetime'].iloc[index]).timestamp())
        desk._replay_last_at = 0
        cells = desk._local_replay_last_items(info, index, '', main_time=stamp)
        values.append(cells[0]['items'][0]['value'] if cells else None)
    assert len({round(item, 6) for item in values if item is not None}) >= 2, values

    # ③ 缓存：`progressive_frame` 只建一次（第二次起明显更快）✓
    calls = {'n': 0}
    origin = mp.progressive_frame

    def counted(*args, **kwargs):
        calls['n'] += 1
        return origin(*args, **kwargs)

    mp.progressive_frame = counted
    try:
        desk._replay_progress_cache = {}      # 清缓存 → 只应重建一次 ✓
        stamps = [int(pd.Timestamp(f60['datetime'].iloc[i]).timestamp())
                  for i in (3012, 3013, 3014)]
        for stamp in stamps:
            desk._replay_last_at = 0
            desk._local_replay_last_items(info, 0, '', main_time=stamp)
        built = calls['n']
        assert built >= 1, calls
        for index in (3015, 3016):
            desk._replay_last_at = 0
            desk._local_replay_last_items(
                info, 0, '',
                main_time=int(pd.Timestamp(
                    f60['datetime'].iloc[index]).timestamp()))
        # 后面的拍不再重建（缓存命中）✓
        assert calls['n'] == built, calls
        # ④ 前端：`replay_price` 带的是**主图行号** + `main_time` ✓
        page = (REPO / 'jslib' / 'src' / 'desk' /
                'local-chart-page.ts').read_text(encoding='utf-8')
        assert 'index: Math.max(0,\n                                (this.cellBars[0] || []).length - 1),' in page
        assert 'main_time: mainTime,' in page
    finally:
        mp.progressive_frame = origin


# --------------------- 11. pylightcharts：多周期走**多格布局**（grid）
def _grid_stub(frames, ismain_names):
    """把 `StrategyWindow` 的 grid 方法绑到一个用**真 pylightcharts** 的桩上 ✓"""
    from pylightcharts.abstract import AbstractChart, Window
    from minibt.strategy.strategy_window import StrategyWindow

    captured: List[str] = []
    win = Window(script_func=captured.append)
    win.loaded = True
    chart = AbstractChart(win)

    class _Stub:
        pass

    for name in ('_ismain_contracts_for', '_ismain_frame', '_build_ismain_grid',
                 '_build_ismain_grid_indicators', '_clear_ismain_grid',
                 '_update_ismain_grid', '_clear_ismain_indicators',
                 '_clear_ismain_overlays', '_ismain_kline', '_strategy_object',
                 '_main_contract_name',
                 '_contract_widget',
                 '_refresh_legend_widths', '_bar_items', '_on_contract',
                 '_setup_grid_toolboxes', '_install_toolbox_switch',
                 '_apply_toolbox_visibility', '_drawing_groups',
                 '_draw_chart_of', '_on_cell_drawings', '_mirror_drawings',
                 '_clear_drawings_on',
                 'update_ismain_overlays'):
        setattr(_Stub, name, getattr(StrategyWindow, name))
    stub = _Stub()
    stub.chart = chart
    stub.strategy = 'S'
    stub.contracts_of = lambda strategy: list(frames)
    stub.loader = lambda strategy, contract: frames[contract]
    # ★ provider 的入参是**策略名**（不是合约名）→ 直接返回即可 ✓
    stub.ismain_contracts = lambda strategy: list(ismain_names)
    stub.ismain_series = {}
    stub.ismain_indicator_managers = {}
    stub.ismain_grid = {}
    stub._ismain_grid_len = {}
    stub._ismain_for = ''
    stub._main_pane_index = 0
    stub._kline_contract = list(frames)[0]
    stub.strategy_lookup = None
    stub.multi_period_layout = 'grid'
    stub.captured = captured
    stub.window = win

    class _Widget:
        def update_items(self, *items):
            return None

        def run_script(self, script):
            return None

    class _PageBar:
        _widgets = {}

        def switcher(self, *args, **kwargs):
            return None

        def __getitem__(self, key):
            return self._widgets[key]

    stub.page_bar = _PageBar()
    stub._font_size = 12
    stub.info_pages = False
    stub._has_backtest = lambda strategy=None: False
    stub._toolbox_on = False
    stub._grid_toolboxes = {}
    return stub, chart, win


def _grid_frame(times, price):
    return pd.DataFrame({'time': list(times), 'open': price, 'high': price,
                         'low': price, 'close': price, 'volume': 10.0})


def test_ismain_grid_two_cells_stacked():
    """`ismain` 的 5 分钟 → **上下两格**（第 1 格 = 主合约），不再单独占一页 ✓"""
    main = pd.date_range('2026-01-01 09:00', periods=10, freq='1min')
    coarse = pd.date_range('2026-01-01 09:04', periods=2, freq='5min')
    frames = {'A_60': _grid_frame(main, 1.0),
              'B_300': _grid_frame(coarse, 2.0)}
    stub, chart, win = _grid_stub(frames, ['B_300'])
    assert stub._build_ismain_grid('A_60') is True
    charts = win.layout.charts
    assert len(charts) == 2, charts
    assert charts[0] is chart                       # 第 1 格 = 主合约 ✓
    assert stub.ismain_grid['B_300'] is charts[1]
    assert len(charts[1].candle_data) == 2          # 那一格自己的 5 分钟 K 线 ✓
    # ★ 两格之间**不要工具栏**：子图不建图表顶栏；合约切换挪到页面顶栏
    #   （各格等高、无间隔；用户 2026-11-26）
    assert not getattr(charts[1].topbar, '_widgets', {}),         '多周期那一格不该再有图表顶栏（否则两格间多一条工具栏 ✗）'
    # 合约 tab 留在**主图第二个顶栏**（页面顶栏不放：切「账户」会被藏起来 ✗）
    assert stub.page_bar._widgets == {}, '页面顶栏不该有合约切换器'
    # 多周期 K 线自带成交量（少了它那格只剩一根成交量柱 ✗）
    assert 'volume' in list(charts[1].candle_data.columns)
    js = '\n'.join(stub.captured).replace(' ', '')
    assert 'setLayoutTiles' in js
    # 2 格 = **上下**（pylightcharts 默认，用户 2026-11-26）
    assert '[[0.0,0.0,1.0,0.5],[0.0,0.5,1.0,0.5]]' in js
    # 收起 → 只剩主图（其它格隐藏）✓
    stub._clear_ismain_grid()
    assert stub.ismain_grid == {} and len(win.layout.charts) == 1


def test_ismain_grid_three_cells_one_top_two_bottom():
    """3 格 = **上 1 满宽 + 下 2 并排**（和 desk 默认布局一致 ✓）"""
    main = pd.date_range('2026-01-01 09:00', periods=10, freq='1min')
    coarse = pd.date_range('2026-01-01 09:04', periods=2, freq='5min')
    other = pd.date_range('2026-01-01 09:00', periods=5, freq='1min')
    frames = {'A_60': _grid_frame(main, 1.0),
              'B_300': _grid_frame(coarse, 2.0),
              'C_60': _grid_frame(other, 3.0)}
    stub, chart, win = _grid_stub(frames, ['B_300', 'C_60'])
    assert stub._build_ismain_grid('A_60') is True
    assert len(win.layout.charts) == 3
    js = '\n'.join(stub.captured).replace(' ', '')
    assert '[0.0,0.0,1.0,0.5]' in js                # 上：满宽
    assert '[0.0,0.5,0.5,0.5]' in js                # 左下
    assert '[0.5,0.5,0.5,0.5]' in js                # 右下


def test_ismain_grid_tiles_match_desk_defaults():
    """`grid_tiles` 与 desk 的默认布局（2 左右 / 3 上 1 下 2 / 4 四宫格）一致 ✓"""
    from minibt.strategy import multi_period as mp

    assert mp.grid_tiles(1) == [(1.0, 1.0)]
    assert mp.grid_tiles(2) == [(0.5, 1.0), (0.5, 1.0)]
    # pylightcharts 默认：2 格**上下**；3 / 4 不变 ✓
    assert mp.grid_tiles(2, vertical=True) == [(1.0, 0.5), (1.0, 0.5)]
    assert mp.grid_tiles(3, vertical=True) == [(1.0, 0.5), (0.5, 0.5),
                                              (0.5, 0.5)]
    assert mp.grid_tiles(4, vertical=True) == [(0.5, 0.5)] * 4
    assert mp.grid_tiles(3) == [(1.0, 0.5), (0.5, 0.5), (0.5, 0.5)]
    assert mp.grid_tiles(4) == [(0.5, 0.5)] * 4
    assert len(mp.grid_tiles(5)) == 5 and len(mp.grid_tiles(6)) == 6


def test_ismain_grid_is_the_default_layout():
    """`Config.multi_period_layout` 默认 `grid`；两个入口都认它 ✓"""
    from minibt import Config

    assert Config().multi_period_layout == 'grid'
    for path in ('minibt/strategy/realtime.py',
                 'minibt/strategy/replay_window.py'):
        source = (REPO / path).read_text(encoding='utf-8')
        assert "'grid', 'pane', 'overlay'" in source, path
    # desk 的 3 格默认也是「上 1 下 2」
    from minibt.desk.app import Desk
    assert Desk._layout_for_count(3) == ('t1b2', 2, 2)


def test_bokeh_multi_period_x_uses_main_bar_index():
    """bokeh 多周期：x 用**主周期 bar 下标** → 同一时刻两张图落在同一竖线 ✓

    用户 2026-11-26（tradingview/2.png）：外部导入的 5 分钟数据没有 `plot_index`
    → x 直接 0..1999，和主图 0..9999 不是一套坐标 → 时间对不上 ✗。
    """
    from minibt.strategy import multi_period as mp

    datas = REPO / 'tutorials' / 'basic' / 'datas'
    f60 = pd.read_csv(datas / 'DCE_v2701_60.csv')
    f300 = pd.read_csv(datas / 'DCE_v2701_300.csv')
    f60['datetime'] = pd.to_datetime(f60['datetime'])
    f300['datetime'] = pd.to_datetime(f300['datetime'])
    starts = mp._group_starts(f60, f300)
    assert len(starts) == len(f300)
    # 每根 5 分钟的 x 就是主图里**同一时刻**那根 1 分钟的下标 ✓
    assert all(f60['datetime'].iloc[int(x)] == t
               for x, t in zip(starts, f300['datetime']))
    source = (REPO / 'minibt/strategy/bokeh_plot.py').read_text(encoding='utf-8')
    assert '_mp._group_starts(' in source
    assert "_main_dt = source[ik][0].data.get('datetime')" in source
    assert '_bar_w = BAR_WIDTH * _step' in source


# --------------------- 12. 线名撞上框架属性（`line`）不能把 KLine 弄坏
def test_indicator_line_named_line_does_not_break_kline():
    """指标线名叫 `line` 时**不能**顶掉 `KLine.line` 属性（2026-11-26）✓

    `IndicatorsBase` 建每条线时会 `set_property(cls, 线名)`。ta-lib 里就有
    叫 `line` 的输出 → 以前会把它变成 `property(getattr(self,'_line'))`（None）
    → 之后**所有** KLine 的 `.line` 都是 None →
    `Strategy.__setattr__` 里 `[*value.line, value]` 抛
    `TypeError: Value after * must be an iterable, not NoneType`
    （用户 2026-11-26：某些指标跑过之后，多周期策略「策略初始化失败」✗）。
    """
    from minibt.indicators.core import KLine
    from minibt.utils import _PROPERTY_RESERVED, set_property

    frame = pd.DataFrame({
        'datetime': pd.date_range('2026-01-01', periods=5, freq='1min'),
        'open': 1.0, 'high': 2.0, 'low': 0.5, 'close': 1.5, 'volume': 1.0})
    kline = KLine(frame)
    assert isinstance(kline.line, list) and kline.line
    for name in ('line', 'lines', 'close', 'values'):
        assert name in _PROPERTY_RESERVED, name
        set_property(KLine, name)
        # 框架属性还在（没被换成 `_line` 之类的私有字段 ✓）
        assert getattr(KLine, name) is not None
    assert isinstance(kline.line, list) and kline.line
    # 普通线名**仍然**会建属性（功能不能退化 ✓）
    set_property(KLine, 'ma_test_123')
    assert isinstance(getattr(KLine, 'ma_test_123'), property)


# --------------------- 13. pylightcharts：多周期**真的**建成多格（回归）
def test_ismain_contracts_are_merged_after_injection():
    """注入 `ismain_contracts` 之后必须重建当前页 → 多格布局才会出现 ✓

    用户 2026-11-26：`tutorials/basic/multcyle.py` 用 pylightcharts 打开，
    5 分钟**还是单独一页**。根因：`StrategyWindow` 构造时
    `ismain_contracts` 还是 None（那时建的是单图），而 `RealtimeChart` /
    `ReplayWindow` 只在"布局模式变了"时才 `set_contract(force=True)` ——
    配置默认就是 `'grid'` → 模式没变 → **永远不重建** ✗
    """
    for path in ('minibt/strategy/realtime.py', 'minibt/strategy/replay_window.py'):
        source = (REPO / path).read_text(encoding='utf-8')
        assert 'merged = list(ismain_contracts(self.window.strategy) or [])' in source \
            or 'has_merge' in source, path
        assert 'previous = str(self.window.multi_period_layout' in source, path
    # 合约列表去重（seed + 策略自取会重复两次 ✓）
    from minibt.strategy.realtime import strategy_contracts

    class _K:
        def __init__(self, symbol, cycle):
            self.symbol = symbol
            self.cycle = cycle

    class _S:
        _btklinedataset = {'a': _K('DCE.v2701', 60), 'b': _K('DCE.v2701', 300),
                           'c': _K('DCE.v2701', 60), 'd': _K('DCE.v2701', 300)}

    assert strategy_contracts(_S()) == ['DCE.v2701_60', 'DCE.v2701_300']


def test_grid_mode_hides_merged_contract_page():
    """grid 模式下 `ismain` 的合约并进第 1 页 → 顶栏不再多一页 ✓"""
    from minibt.strategy.strategy_window import StrategyWindow

    class _Stub:
        pass

    for name in ('_bar_items', '_ismain_contracts_for', '_main_contract_name'):
        setattr(_Stub, name, getattr(StrategyWindow, name))
    stub = _Stub()
    stub.strategy = 'S'
    stub.contracts_of = lambda strategy: ['A_60', 'B_300']
    stub.ismain_contracts = lambda contract: ['B_300']
    stub.multi_period_layout = 'grid'
    stub.info_pages = False
    stub._has_backtest = lambda strategy=None: False
    assert stub._bar_items() == ['A_60']
    # overlay / pane 模式仍然保留两个页面（可以单独看大周期 ✓）
    for mode in ('overlay', 'pane'):
        stub.multi_period_layout = mode
        assert stub._bar_items() == ['A_60', 'B_300'], mode


# --------------------- 14. bokeh 多周期：成交量 x / 时间轴 / 主图对齐
def test_bokeh_multi_period_volume_uses_main_bar_index():
    """多周期图的**成交量**也要用主周期 bar 下标（否则全挤在左边 ✗）✓"""
    source = (REPO / 'minibt/strategy/bokeh_plot.py').read_text(encoding='utf-8')
    assert '_vol_x = np.asarray(index, dtype=np.float64)' in source
    assert "index=_vol_x," in source
    # 柱宽按周期倍数（5 分钟 = 5 个 bar 宽）
    assert "_vol_r = fig_ohlc.vbar('index', _bar_w," in source
    assert "r_volume = fig_volume.vbar(\n                'index', _bar_w," in source


# --------------------- 15. pylightcharts：时间列单位 / 那条 KLine 的挑法
def test_as_datetime_handles_epoch_seconds():
    """`candle_data['time']` 是**秒**；`_ismain_frame` 裁剪不能再裁成空 ✓

    用户 2026-11-26：pylightcharts 里多周期那格**一片空白**。根因：
    `_ismain_frame()` 用 `pd.to_datetime(main['time'].iloc[-1])`（秒 → 按**纳秒**
    解释 → 1970）→ 所有大周期行都被裁掉 ✗
    """
    from minibt.strategy.strategy_window import _as_datetime

    seconds = pd.Series([1793935200, 1793935260])
    out = _as_datetime(seconds)
    assert out.iloc[0] == pd.Timestamp('2026-11-06 03:20:00')
    nanos = pd.Series([1793935200 * 10 ** 9])
    assert _as_datetime(nanos).iloc[0] == pd.Timestamp('2026-11-06 03:20:00')
    stamps = pd.Series(pd.to_datetime(['2026-11-12 10:00', '2026-11-12 10:05']))
    assert _as_datetime(stamps).iloc[1] == pd.Timestamp('2026-11-12 10:05')

    main = pd.DataFrame({'time': [1793935200 + i * 60 for i in range(10)]})
    out = pd.DataFrame({'time': [1793935200 + i * 300 for i in range(3)]})
    last = _as_datetime(main['time']).iloc[-1]
    keep = _as_datetime(out['time']) <= last
    assert bool(keep.any()), '裁剪后不能是空表 ✗'


def test_ismain_kline_prefers_the_one_with_indicators():
    """同 `{symbol}_{cycle}` 有 seed 和策略自建两条 → 要挑**带指标**的那条 ✓"""
    from minibt.strategy.strategy_window import StrategyWindow

    class _K:
        def __init__(self, symbol, cycle, plot_id, ismain=False):
            self.symbol = symbol
            self.cycle = cycle
            self.plot_id = plot_id
            self.ismain = ismain

    class _D:
        def __init__(self, plot_id):
            self.plot_id = plot_id

    seed = _K('DCE.v2701', 300, 1, ismain=False)      # prepare 的 seed：没指标
    real = _K('DCE.v2701', 300, 3, ismain=True)       # 策略自建：带指标
    strategy = type('S', (), {
        '_btklinedataset': {'a': seed, 'b': real},
        '_btindicatordataset': {'ma5': _D(3), 'rsi5': _D(3)},
    })()

    class _Stub:
        pass

    _Stub._ismain_kline = StrategyWindow._ismain_kline
    _Stub._strategy_object = lambda self: strategy
    stub = _Stub()
    assert stub._ismain_kline('DCE.v2701_300') is real


def test_ismain_grid_sync_uses_time_range_not_logical():
    """多格布局按**时间区间**联动：联动逻辑区间会让根数少的那格空白 ✗"""
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    assert "arrange_tiles(tiles, sync=_sync)" in source
    assert "_sync = 'time' if bool(getattr(self, 'link_charts', True)) else None"         in source
    assert 'arrange_tiles(tiles, sync=True)' not in source


# --------------------- 16. bokeh 多周期：缩放后 Y 轴要跟着变（自动缩放）
def test_autoscale_callback_is_wired_for_ismain_and_uses_x_step():
    """多周期图也要挂"按可见 X 范围重算 Y 轴"的回调，并按 `x_step` 换算行号 ✓

    用户 2026-11-26：多周期图缩放后 K 线仍然贴在全数据最高/最低附近 ——
    ① 以前 ismain 图**不挂**自动缩放回调；② 回调里 `source.data['High']`
    的切片用的是主周期下标（0..9999），而这根 K 线的数组只有 2000 行 →
    切片为空 → ±Infinity → Y 轴不动 ✗。
    """
    source = (REPO / 'minibt/strategy/bokeh_plot.py').read_text(encoding='utf-8')
    assert '_auto_args = dict(custom_js_args)' in source
    assert "_auto_args['key'] = f'{ik}_{id}'" in source
    assert "_auto_args['x_step'] = int(_x_step)" in source
    # 不能再有"ismain 不挂回调"的分支
    assert '不添加自动缩放回调' not in source

    js = (REPO / 'minibt/strategy/autoscale_cb.js').read_text(encoding='utf-8')
    assert "Math.floor(cb_obj.start / _step)" in js
    assert "Math.ceil(cb_obj.end / _step) + 1" in js
    # 每张图独立 debounce（共用 x_range 时不会互相 cancel ✓）
    assert "_bt_autoscale_timeout_' + key" in js

    # 数值验证：x 窗口 [4000, 4500] 映射到 5 分钟图的行号不越界、且非空 ✓
    n_main, step = 10000, 5
    start, end = 4000, 4500
    i = max(int(start // step), 0)
    j = min(int(-(-end // step)) + 1, n_main // step)
    assert 0 <= i < j <= n_main // step, (i, j)


# --------------------- 17. `ismain_contracts` 提供者的入参是**策略名**
def test_ismain_provider_is_called_with_strategy_name():
    """`_ismain_contracts_for()` 传的是**策略名**（不是合约名）✓

    用户 2026-11-26：`tutorials/basic/multcyle.py` 在 pylightcharts 里
    5 分钟**还是单独一页**。根因：`RealtimeChart` 注入的 provider 是
    `ismain_contracts(策略名)` → `_by_name[策略名]`；而这里以前传的是
    `contract`（如 `DCE.v2701_60`）→ provider 恒返回 [] → 多格布局 / 叠加
    一次都没生效 ✗
    """
    from minibt.strategy.strategy_window import StrategyWindow

    calls: List[str] = []

    class _Stub:
        pass

    _Stub._ismain_contracts_for = StrategyWindow._ismain_contracts_for
    _Stub._main_contract_name = lambda self: 'A_60'
    stub = _Stub()
    stub.strategy = 'Multicycle'
    stub.contracts_of = lambda name: ['A_60', 'B_300']

    def provider(name):
        calls.append(name)
        return ['A_60', 'B_300']

    stub.ismain_contracts = provider
    assert stub._ismain_contracts_for('A_60') == ['B_300']
    assert calls == ['Multicycle'], calls          # 传策略名 ✓
    calls.clear()
    assert stub._ismain_contracts_for('B_300') == []   # 只有主合约页才并 ✓


# --------------------- 18. HeadlessChart：回调 shim 必须在图表脚本之前
def test_headless_export_defines_callback_function_before_scripts():
    """`CALLBACK_SHIM` 要在图表脚本**之前**（否则顶栏回调把后续脚本打断 ✗）"""
    source = (REPO / 'pylightcharts/headless.py').read_text(encoding='utf-8')
    shim_at = source.index("f'{CALLBACK_SHIM}'")
    scripts_at = source.index("f'{self._scripts_html()}'")
    assert shim_at < scripts_at, '回调 shim 必须排在脚本前 ✓'


def test_contract_plot_id_prefers_the_kline_with_indicators():
    """`_contract_plot_id()` 要挑**带指标**的那条 K 线（seed 没有指标 ✓）

    用户 2026-11-26：多格布局里主图那格没有 MA/RSI —— `StrategyRunner.prepare(
    seed_kline=True)` 把 frames 注册成 seed（plot_id 0/1，没指标），策略里再
    `get_kline()` 一次（plot_id 2/3，带指标）→ 以前用 `contracts.index()` 当
    plot_id → 永远取到 seed → 一条指标都没有 ✗
    """
    from minibt.strategy.realtime import RealtimeChart

    class _K:
        def __init__(self, symbol, cycle, plot_id):
            self.symbol = symbol
            self.cycle = cycle
            self.plot_id = plot_id

    class _D:
        def __init__(self, plot_id):
            self.plot_id = plot_id

    strategy = type('S', (), {
        '_btklinedataset': {
            'seed60': _K('DCE.v2701', 60, 0),
            'seed300': _K('DCE.v2701', 300, 1),
            'kline': _K('DCE.v2701', 60, 2),
            'kline5': _K('DCE.v2701', 300, 3),
        },
        '_btindicatordataset': {'ma': _D(2), 'rsi': _D(2),
                                'ma5': _D(3), 'rsi5': _D(3)},
    })()

    chart = RealtimeChart.__new__(RealtimeChart)
    chart._strategy_obj = lambda: strategy          # type: ignore[assignment]
    assert RealtimeChart._contract_plot_id(chart, 'DCE.v2701_60') == 2
    assert RealtimeChart._contract_plot_id(chart, 'DCE.v2701_300') == 3


# --------------------- 19. bokeh hover：标签要用**本图**的数据源 + x/step 映射
def test_bokeh_overlay_uses_own_source_and_step():
    """bokeh 左上角标签：多周期图位移要用 `step` 换算，数据取**本图**的数据源 ✓

    用户 2026-11-26：多周期图上只有 K 线信息行的 Y 跟着动，OHLC / RSI 都是
    固定值 —— hover 回调拿"被 hover 的 renderer 的 data_source"，并用
    `Math.round(x)`（x 是主周期下标 0..9999，数组只有 2000 行）→ 永远取最后一根 ✗
    """
    from minibt.btplot import OVERLAY_SETUP_JS, OVERLAY_UPDATE_JS

    # 建 overlay 时记住本图的主数据源 + x 步长
    assert 'source: _src, step: _step' in OVERLAY_SETUP_JS
    # hover 时用本图的数据源（副图悬停才不会错位）
    assert 'var _src = e.source || (cb_data && cb_data.renderer &&' in OVERLAY_UPDATE_JS
    assert 'Math.round(x / step)' in OVERLAY_UPDATE_JS
    assert 'function _nearest(arr, val)' in OVERLAY_UPDATE_JS
    # X 显示鼠标真实 x（两张图一致）
    assert "'X ' + Math.round(x)" in OVERLAY_UPDATE_JS


# --------------------- 20. pylightcharts：按**时间**联动缩放 / 平移
def test_layout_time_sync_scripts():
    """`arrange_tiles(sync='time')` 要联动可见时间区间（缩放 / 平移）✓"""
    from pylightcharts.abstract import AbstractChart, Window
    from pylightcharts.layout import SYNC_TIME, _sync_mode

    assert _sync_mode('time') == SYNC_TIME
    captured: List[str] = []
    win = Window(script_func=captured.append)
    win.loaded = True
    AbstractChart(win)
    charts = win.layout.arrange_tiles([(1.0, 0.5), (1.0, 0.5)], sync='time')
    assert len(charts) == 2
    js = '\n'.join(captured)
    assert 'subscribeVisibleTimeRangeChange' in js
    assert 'setVisibleRange' in js
    assert win.layout._mode == SYNC_TIME
    # 关掉：拆订阅
    captured.clear()
    win.layout.set_time_sync(False, charts=charts)
    js = '\n'.join(captured)
    assert 'unsubscribeVisibleTimeRangeChange' in js
    assert 'if (!false) { return; }' in js.replace('false;', 'false')


def test_chart_link_default_on_and_settings_menu_toggle():
    """多格布局默认联动；顶栏「设置」菜单里可以关掉 ✓"""
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    assert 'self.link_charts: bool = True' in source
    assert "_sync = 'time' if bool(getattr(self, 'link_charts', True)) else None" in source
    assert "'图表联动（开）', '图表联动（关）'" in source
    assert 'def set_chart_link(self, enabled: bool = True)' in source
    assert 'layout.set_time_sync(self.link_charts, charts=charts)' in source
    # 子图也要图例（左上角 K 线信息行 + 指标标签）✓
    assert "visible=True, font_size=self._font_size, text=''," in source
    # 从「账户 / 指标记录」页回来：K 线可见性必须恢复 ✓
    assert 'self.chart.show_data()' in source


def test_ismain_frame_keeps_volume_and_legend_uses_theme_color():
    """多周期帧要带 `volume`；子图图例颜色跟主题（不然浅色下很暗 ✗）"""
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    assert "cols = [c for c in ('time', 'open', 'high', 'low', 'close', 'volume')" \
        in source
    assert "color=_theme.get('text', 'rgb(191, 195, 203)')" in source
    # 图例最大宽度要按每格**当前**宽度重算（子图创建时是 0.5 → 42vw → 换行 ✗）
    assert 'legend.div.style.maxWidth' in source
    assert 'def _refresh_legend_widths' in source
    # 合约 / 账户 tab 统一从 `_contract_widget()` 取（= 主图第二个顶栏）
    assert 'def _contract_widget' in source
    assert "return self.chart.topbar['contract']" in source
    # 「账户」是那一栏的一个 tab（不然切进去就回不来 ✗）
    assert 'items.append(ACCOUNT_PAGE)' in source


def test_ismain_indicators_use_palette():
    """多周期指标必须给调色板，否则两条线**同色 + 线宽 3**（LWC 默认）✗

    用户 2026-11-26：pylightcharts 里 5 分钟那格的 pta_sma / pta_rsi 长得一样
    （同色、都像 3px），而 bokeh 正常。原因：`IndicatorManager.build()` 只有在
    `spec.color` 有值时才下发样式；`extract_minibt_indicators()` 的 spec 默认
    `color=None` → 两个序列都用 LWC 默认色 + `lineWidth: 3` ✗。
    `RealtimeChart` 主图传了 `palette_for(chart)`，多周期这条路径漏了。
    """
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    # 两条多周期指标路径（overlay/pane + grid）都要带调色板
    assert source.count('palette=palette_for(') >= 2, source.count(
        'palette=palette_for(')
    assert 'from .realtime import (IndicatorManager, extract_minibt_indicators,' \
        in source
    # 不能再用"裸 build(frame, specs)"（那就会退化成默认色/线宽 ✗）
    assert 'manager.build(frame, specs)\n' not in source


def test_account_is_a_tab_in_the_contract_bar():
    """「账户」是第二个顶栏上的一个 **tab**（点合约 tab 能切回图表 ✓）

    用户 2026-11-26（tradingview/2.png）：以前「账户」只是右侧按钮 + 盖在图表上的
    浮层 —— 而且多格布局时代码把合约切换器迁移到**页面顶栏**，切到账户页时
    页面顶栏那个控件被隐藏 → **再也回不到图表** ✗。
    现在：合约 / 账户 / 信息页都在主图第二个顶栏上（同一个 switcher ✓）。
    """
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    # 账户页出现在这一栏的选项里，但**懒创建**（点了按钮才建 ✓）
    assert 'items.append(ACCOUNT_PAGE)' in source
    assert 'self._account_tab_open: bool = False' in source
    assert "_account_tab_open', False))" in source
    assert 'self._account_tab_open = True' in source
    # 选中态要跟随（信息页 / 账户页也是 tab）
    assert 'elif contract in getattr(widget, \'options\', []) or []:' in source
    # 合约切换器只在图表顶栏上（不再迁到页面顶栏）
    assert 'def _contract_widget' in source
    assert "return self.chart.topbar['contract']" in source
    assert '_use_page_contract_bar' not in source
    # 账户页是整页 HTML：画线工具要收起（否则压在报表左边 ✗）
    assert 'self._hide_toolbox()\n        self._hide_info()' in source


def test_account_tab_is_created_lazily():
    """「账户」页签**懒创建**：点了顶栏「账户」按钮才出现 ✓（用户 2026-11-26）"""
    from minibt.strategy.strategy_window import StrategyWindow

    class _Stub:
        pass

    for name in ('_bar_items', '_ismain_contracts_for', '_main_contract_name'):
        setattr(_Stub, name, getattr(StrategyWindow, name))
    stub = _Stub()
    stub.strategy = 'S'
    stub.contracts_of = lambda strategy: ['A_60']
    stub.ismain_contracts = None
    stub.multi_period_layout = 'grid'
    stub.info_pages = False
    stub._has_backtest = lambda strategy=None: False
    stub.show_account_page = True
    # 一开始没有「账户」页签（也没建 AccountPage ✓）
    stub._account_tab_open = False
    assert stub._bar_items() == ['A_60']
    # 点过「账户」按钮之后才有
    stub._account_tab_open = True
    assert stub._bar_items() == ['A_60', '账户']


# --------------------- 21. 多格布局的画线工具（共享一个 / 跟随鼠标所在格）
def test_grid_toolbox_shared_and_follows_active_cell():
    """多格：**每格一个 ToolBox，只显示鼠标所在那一格** ✓

    用户 2026-11-26：
    * 初始化不该出现画线工具（由 `Config.toolbox` 决定）；
    * 多周期合约共用**一个**画线工具（界面上只有一条工具栏）；
    * 以鼠标最后点的那一格为对象（点小周期就只在小周期上画）；
    * 大周期那格以前**根本没法画**（它没有 ToolBox）。
    """
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    # 建完工具箱立刻按开关设一次（否则 createToolBox 默认可见 → 闪一下 ✗）
    assert 'self._apply_toolbox_visibility(self._toolbox_on)\n        self._grid_toolboxes = {}' \
        in source
    # 每格一个 ToolBox + 共用同一份 drawings 字典（按合约名分开存 ✓）
    assert 'def _setup_grid_toolboxes' in source
    assert 'box = ToolBox(chart)' in source
    assert 'box.drawings = canonical' in source
    assert 'save_drawings_under(SimpleNamespace(value=str(name)))' in source
    # 共享一条工具栏：JS 按「开关 + 鼠标所在格」决定显示哪一个
    assert 'def _install_toolbox_switch' in source
    assert '__pl_toolbox_apply__' in source
    assert "__pl_toolbox_active__ = h.id" in source
    assert "window.__pl_toolbox_on__ = " in source
    # grid 建好后要装一次 + 按开关应用
    assert 'self._setup_grid_toolboxes()' in source


def test_toolbox_initial_visibility_follows_config():
    """画线工具初始化是否出现，只看 `config.toolbox` / `self.toolbox` ✓"""
    from minibt import Config
    from minibt.utils import resolve_toolbox

    assert Config().toolbox is False
    assert resolve_toolbox(None) is False

    class _S:
        config = Config(toolbox=True)

    assert resolve_toolbox(_S()) is True
    # 教程里显式打开了 `ismain`（多周期同页）——被注释掉过，加个护栏 ✓
    tutorial = (REPO / 'tutorials' / 'basic' / 'multcyle.py').read_text(
        encoding='utf-8')
    assert 'self.kline5.ismain = True' in tutorial
    assert '# self.kline5.ismain = True' not in tutorial


def test_toolbox_css_fallback_hides_it_at_startup():
    """初始化不该看到画线工具：除了 display，还要一条 CSS 兜底 ✓

    `createToolBox()` 在引擎的 load / rAF 里建 → 只靠 `display='none'` 会闪一下
    （甚至一直显示 ✗ 用户 2026-11-26）。现在 `_apply_toolbox_visibility()` 会：
    * 给 `<html>` 加/去 `pl-toolbox-off` 类；
    * 首次注入 CSS `html.pl-toolbox-off .toolbox { display: none !important; }`
    这样工具箱**一建出来就是隐藏的**（不依赖创建时序）✓
    """
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    assert "pl-toolbox-css" in source
    assert "html.pl-toolbox-off .toolbox" in source
    assert "document.documentElement.classList.toggle(" in source
    assert "'pl-toolbox-off'" in source


# --------------------- 22. 画线：清除当前 / 清除全部（多格都要清干净）
def test_clear_drawings_covers_every_grid_cell():
    """「清空当前画线」= 鼠标所在那一格；「清空所有」= 当前页**每一格** ✓

    用户 2026-11-26：多布局下「清空所有画线」只清了主图 → **大周期那格怎么都
    删不掉** ✗。另外「清空当前」也该以鼠标最后点击的那一格为对象。
    """
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    assert 'def _active_draw_chart' in source
    assert 'def _clear_drawings_on' in source
    assert 'def _grid_contract_of' in source
    # 清空当前：按"当前格"的合约名 + 只清那一张画布
    assert "chart = self._active_draw_chart()\n        key = self._grid_contract_of(chart)" \
        in source
    # 清空所有：每一格都 clearDrawings
    assert 'charts = [self.chart, *[c for c in (self.ismain_grid or {}).values()' \
        in source
    # 鼠标在哪一格：JS → Python 回调（不要在 mousedown 里做，会吃掉 click ✗）
    assert "window.callbackFunction(\n                            \"minibt_toolbox_active\" + '_~_' + h.id)" \
        in source or "'minibt_toolbox_active'" in source
    assert "['mouseover', 'touchstart'].forEach(" in source
    assert "['mouseover', 'mousedown', 'touchstart']" not in source


def test_toolbox_click_subscription_is_rebound_after_rebuild():
    """页面重建后要把画线工具的 click / crosshair 订阅**重绑**到当前图 ✓

    用户 2026-11-26：多格布局里小周期**选好工具点左键画不上**（鼠标移出再移入
    才有几率）。原因：`DrawingTool` 只在建工具箱时 `subscribeClick` 一次，
    `chart.set()` / 多格重建之后订阅丢了 → 点击不再回调。
    现在 `__pl_toolbox_apply__()` 每次都会
    `unsubscribeClick + subscribeClick`（幂等），并且
    `set_contract()` 重建完页面再调一次 `_apply_toolbox_visibility()`。
    """
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    # 解绑要用**引擎当初订阅的那个引用**（`__pl_orig_click__`），否则解不掉 ✗
    assert 'dt.__pl_orig_click__ = dt._clickHandler' in source
    assert 'h.chart.unsubscribeClick(dt.__pl_orig_click__)' in source
    assert 'h.chart.subscribeCrosshairMove(dt._moveHandler)' in source
    # 引擎合成 click 不再订阅（统一走 DOM 兜底，避免一次点击送两个点）
    assert 'h.chart.subscribeClick(dt._clickHandler)' not in source
    # ★ 兜底：直接在图上收 pointerup（引擎的 click 合成会偶发丢失）
    assert "host.addEventListener('pointerup'" in source
    assert "__pl_last_click__" in source            # 引擎已回调过就跳过（不重复画点）
    assert 'dt._clickHandler({point: {x: x, y: y}, logical: logical,' in source
    # ★★ 同一次点击只允许一个点：引擎 + 兜底可能都送达 → 在最内层 _onClick 去重
    assert '__pl_onclick_patched__' in source
    assert 'dt.__pl_last_pt__' in source
    assert 'return origOnClick.call(dt, param);' in source
    # 初始化就装一次（单图也能用 apply 重绑）
    assert "self._install_toolbox_switch()\n        except Exception as error:" in source
    # 每次重建页面后（toolbox 开着）再应用一次
    assert "if self._toolbox_on:\n                try:\n                    self._apply_toolbox_visibility(True)" \
        in source


# --------------------- 23. 策略里指定 desk 布局（desk_layout）
def test_desk_layout_class_and_resolution():
    """`DeskLayout` / `desk_layout` 属性：格数不符时回退默认 ✓

    用户 2026-11-26：想让策略自己决定加到 desk 时的多图布局。
    """
    from minibt import DeskLayout, Strategy
    from minibt.utils import (DESK_LAYOUTS, desk_layout, desk_layout_for_count,
                              resolve_desk_layout, strategy_desk_layout)

    from minibt import LayoutKey

    # 三种写法等价：裸字符串 / LayoutKey.h2（纯 str 常量）/ DeskLayout.h2（对象）✓
    assert LayoutKey.h2 == 'h2'
    assert desk_layout(LayoutKey.h2).key == 'h2'
    assert desk_layout(DeskLayout.h2).key == 'h2'
    assert DeskLayout.keys() == tuple(DESK_LAYOUTS)
    assert DeskLayout.presets()['grid4'].count == 4
    assert DeskLayout.default_for(6).key == 'grid6'
    assert DeskLayout.resolve(3, 'grid9').key == 't1b2'      # 格数不符 → 默认
    assert DeskLayout.grid4.count == 4 and 'grid4' in repr(DeskLayout.grid4)

    # 预设 key 与前端 `DESK_LAYOUTS` 同名（前端按 key 找预设 ✓）
    for key in ('single', 'h2', 'v2', 't1b2', 't2b1', 'h3', 'v3', 'v4',
                'grid4', 'grid6', 'grid9', 'h5', 'h6'):
        assert key in DESK_LAYOUTS, key
        assert DESK_LAYOUTS[key].key == key

    # 格数 → 默认布局（1..4 与旧行为一致；5+ 网格 ✓）
    assert [desk_layout_for_count(n).key
            for n in (1, 2, 3, 4)] == ['single', 'h2', 't1b2', 'grid4']
    assert desk_layout_for_count(5).key == 'h5'
    assert desk_layout_for_count(6).key == 'grid6'
    # ★ 没有整格预设的格数 → **流式网格**（格数严格相等，不再借 9 格 / 排一行 ✗）
    #   （用户 2026-11-27：9 图关掉一格应该变 8 图，而不是掉回 2×2）
    eight = desk_layout_for_count(8)
    assert eight.count == 8 and eight.key == 'flow4x2'
    assert desk_layout_for_count(7).count == 7
    twelve = desk_layout_for_count(12)
    assert twelve.count == 12 and twelve.flow_cols == 4

    # 策略里写 `desk_layout`
    from minibt import Config

    class Demo(Strategy):
        config = Config(islog=False)
        desk_layout = 'grid4'

    assert strategy_desk_layout(Demo) is DESK_LAYOUTS['grid4']
    assert resolve_desk_layout(4, Demo.desk_layout).key == 'grid4'
    # 格数不符 → 回退默认（并打印提示 ✓）
    assert resolve_desk_layout(2, Demo.desk_layout).key == 'h2'

    # 自定义布局（不在预设里 → 前端用 `cells` 摆 ✓）
    custom = DeskLayout('custom', '上 2 下 1', 2, 2,
                        ((0, 0, 1, 1), (1, 0, 1, 1), (0, 1, 2, 1)))
    assert custom.count == 3
    assert resolve_desk_layout(3, custom).tiles == (
        (0.5, 0.5), (0.5, 0.5), (1.0, 0.5))
    # 默认属性是 None（不指定 → desk 默认布局 ✓）
    assert getattr(Strategy, 'desk_layout', 'missing') is None


def test_desk_uses_strategy_layout_override():
    """desk：策略给了 `desk_layout` 且格数对得上 → 用它，否则回退 ✓"""
    from minibt import Config, DeskLayout, Strategy
    from minibt.desk.app import Desk

    class Demo(Strategy):
        config = Config(islog=False)
        desk_layout = 'grid4'

    class Bad(Strategy):
        config = Config(islog=False)
        desk_layout = 'grid4'          # 只有 2 个合约 → 回退 h2

    class Custom(Strategy):
        config = Config(islog=False)
        desk_layout = DeskLayout('custom', '上 1 下 2', 2, 2,
                                 ((0, 0, 2, 1), (0, 1, 1, 1), (1, 1, 1, 1)))

    assert Desk._layout_override(Demo, 4) == ('grid4', 2, 2)
    assert Desk._layout_override(Bad, 2) is None
    assert Desk._layout_override(Custom, 3) == ('custom', 2, 2)
    assert Desk._layout_override(Strategy, 2) is None
    # >4 个合约：默认用网格（不再只有 4 图 ✓）
    assert Desk._layout_for_count(6) == ('grid6', 2, 3)
    assert Desk._layout_for_count(9) == ('grid9', 3, 3)
    assert Desk._layout_for_count(5) == ('h5', 5, 1)


# --------------------- 24. 画线跨周期共享（同合约 1m / 5m）
def test_drawings_are_mirrored_across_periods():
    """同一合约不同周期的画线**共享**（画一次两边都有），无 time 的点夹 logical ✓

    用户 2026-11-26：多周期里 1 分钟画的趋势线，5 分钟那格也该在同一时间显示。
    """
    import json as _json
    from types import SimpleNamespace

    from pylightcharts.abstract import AbstractChart, Window
    from minibt.strategy.strategy_window import StrategyWindow

    captured: List[str] = []
    win = Window(script_func=captured.append)
    win.loaded = True
    main = AbstractChart(win)
    sub = AbstractChart(win)
    main.toolbox = SimpleNamespace(drawings={})
    payload = [{'type': 'TrendLine',
                'points': [{'time': 1793974800, 'logical': 100, 'price': 5100},
                           {'time': 1793975400, 'logical': 110, 'price': 5120}],
                'options': {}},
               {'type': 'HorizontalLine',
                'points': [{'time': None, 'logical': 99999, 'price': 5000}],
                'options': {}}]

    class _Stub:
        pass

    _Stub._mirror_drawings = StrategyWindow._mirror_drawings
    _Stub._draw_chart_of = StrategyWindow._draw_chart_of
    _Stub._clear_drawings_on = StrategyWindow._clear_drawings_on
    stub = _Stub()
    stub.chart = main
    stub.link_drawings = True
    stub._draw_groups = {'DCE.v2701': ['DCE.v2701_60', 'DCE.v2701_300']}
    stub._grid_toolboxes = {}
    stub.ismain_grid = {'DCE.v2701_60': main, 'DCE.v2701_300': sub}
    stub.ismain_series = {}
    stub.ismain_indicator_managers = {}
    stub._save_drawings = lambda: None

    # 给子图一点 K 线（水平线 logical 会夹到它范围内 ✓）
    sub.set(pd.DataFrame({
        'time': pd.date_range('2026-12-02 06:00', periods=5, freq='5min'),
        'open': 1.0, 'high': 2.0, 'low': 0.5, 'close': 1.5}))
    captured.clear()

    stub._mirror_drawings('DCE.v2701_60', _json.dumps(payload))
    mirrored = main.toolbox.drawings.get('DCE.v2701_300')
    assert mirrored and len(mirrored) == 2, mirrored
    # 带 time 的点原样保留（两张图时间轴相同 ✓）
    assert mirrored[0]['points'][0]['time'] == 1793974800
    # 没有 time 的点 → logical 夹到对方范围内（不越界 ✗）
    assert mirrored[1]['points'][0]['logical'] == 4, mirrored[1]['points']
    js = '\n'.join(captured)
    assert 'clearDrawings' in js and 'loadDrawings' in js

    # 关掉开关就不镜像 ✓
    main.toolbox.drawings.clear()
    stub.link_drawings = False
    stub._mirror_drawings('DCE.v2701_60', _json.dumps(payload))
    assert not main.toolbox.drawings.get('DCE.v2701_300')

    # 源码约束：主图那格也挂镜像保存、清空当前画线清整组 ✓
    source = (REPO / 'minibt/strategy/strategy_window.py').read_text(
        encoding='utf-8')
    assert 'def _on_cell_drawings' in source
    assert 'self.link_drawings: bool = True' in source
    assert 'def _drawing_groups' in source
    assert 'names = next((items for items in (self._draw_groups or {}).values()' \
        in source
