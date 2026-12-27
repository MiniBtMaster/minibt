"""多周期 K 线：**声明 / 检测 / 按主周期切片**（用户 2026-11-26）。

## 怎么"声明"两条数据是多周期关系？

minibt 里一条 K 线自带两个身份字段，**不需要额外声明表**：

* ``symbol``：合约（如 ``DCE.v2701``；本地 CSV 里就是 ``symbol`` 列）
* ``cycle``：周期（秒，``60`` / ``300`` …）

于是规则很简单：

1. **同一个 `symbol`、不同 `cycle`** → 同一合约的多周期；
2. 想让它在图表上和主图**放在同一页** → 给它 ``ismain = True``
   （`self.k5.ismain = True`，或 `get_kline(..., ismain=True)`）；
3. **不写 `ismain`** → 仍然按"独立合约页 / 独立格子"显示（desk 本地图表
   默认就是多布局，不需要 `ismain` ✓）。

外部导入的真实多周期数据（不是 `resample` 出来的）也走同一套：

```python
self.k1 = self.get_kline(LocalDatas.DCE_v2701_60)      # 1 分钟（主周期）
self.k5 = self.get_kline(LocalDatas.DCE_v2701_300)     # 真实 5 分钟（duration=300）
self.k5.ismain = True                                  # 和主图同页显示
```

`symbol`/`cycle` 来自 CSV 的 ``symbol`` / ``duration`` 列（缺省时由
`get_kline(..., duration_seconds=…)` 补上）。

## 需要"检测"吗？

需要，但只做**提示**（不阻断运行）：周期是不是整数倍、时间轴是否对得上、
覆盖范围是否重叠、同合约同周期是否重复。全部集中在 :func:`validate()`，
策略初始化后由 :func:`ensure_validated` 只打印一次。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

__all__ = [
    'klines_of', 'main_kline_of', 'period_group', 'main_of', 'siblings',
    'ismain_siblings', 'validate', 'ensure_validated', 'display_frames',
    'progressive_frame', 'progressive_ohlcv',
]

#: 已经打印过检测结论的策略（避免每拍刷屏 ✓）
_VALIDATED: set = set()


def klines_of(strategy: Any) -> List[Any]:
    """策略里所有 K 线（按加载顺序；第 0 条就是主周期 ✓）"""
    dataset = getattr(strategy, '_btklinedataset', None) or {}
    try:
        return list(dataset.values())
    except Exception:                                            # noqa: BLE001
        return []


def main_kline_of(strategy: Any) -> Optional[Any]:
    items = klines_of(strategy)
    return items[0] if items else None


def period_group(strategy: Any, kline: Any = None) -> List[Any]:
    """同一 ``symbol`` 的全部 K 线（含自己；按 cycle 升序）✓"""
    items = klines_of(strategy)
    if kline is None:
        return items
    symbol = str(getattr(kline, 'symbol', '') or '')
    if not symbol:
        return [kline]
    return [item for item in items
            if str(getattr(item, 'symbol', '') or '') == symbol]


def main_of(strategy: Any, kline: Any) -> Optional[Any]:
    """同一合约里**周期最小**的那条（= 主周期；同周期取先加载的）"""
    group = period_group(strategy, kline)
    if not group:
        return None
    return min(group, key=lambda item: (int(getattr(item, 'cycle', 0) or 0),
                                        klines_of(strategy).index(item)))


def siblings(strategy: Any, kline: Any = None) -> List[Any]:
    """同合约、**其它周期**的 K 线（不含自己）✓"""
    base = kline if kline is not None else main_kline_of(strategy)
    if base is None:
        return []
    current = int(getattr(base, 'cycle', 0) or 0)
    return [item for item in period_group(strategy, base)
            if int(getattr(item, 'cycle', 0) or 0) != current]


def ismain_siblings(strategy: Any, kline: Any = None) -> List[Any]:
    """声明了 ``ismain=True`` 的多周期 K 线（要和主图同页显示的那些）✓"""
    return [item for item in siblings(strategy, kline)
            if bool(getattr(item, 'ismain', False))]


# ------------------------------------------------------------------ 检测
def grid_tiles(count: int, vertical: bool = False) -> List[tuple]:
    """N 个图 → **默认多格布局**（和 desk 加载策略的默认布局一致 ✓）

    * 1 → 单图；2 → 左右；3 → 上面 1 个满宽 + 下面 2 个（1 上 1 左下 1 右下）；
      4 → 2 × 2；5+ → 尽量方的网格（``ceil(sqrt(n))`` 列）。

    ``vertical=True``（**pylightcharts 默认**，用户 2026-11-26）：
    2 格改成**上下**（各占一半高度、整宽）；3 / 4 格保持上面的规则不变。

    返回 ``[(宽, 高), …]``（0..1 的小数，`Layout.arrange_tiles()` 直接用 ✓）。
    顺序 = 传入的合约顺序（第 1 格永远是主合约 / 最小周期）。
    """
    count = max(1, int(count or 1))
    if count == 1:
        return [(1.0, 1.0)]
    if count == 2:
        if vertical:
            return [(1.0, 0.5), (1.0, 0.5)]
        return [(0.5, 1.0), (0.5, 1.0)]
    if count == 3:
        return [(1.0, 0.5), (0.5, 0.5), (0.5, 0.5)]
    if count == 4:
        return [(0.5, 0.5)] * 4
    cols = int(np.ceil(np.sqrt(count)))
    rows = int(np.ceil(count / cols))
    tiles: List[tuple] = []
    remaining = count
    for _row in range(rows):
        take = min(cols, remaining)
        remaining -= take
        # 最后一行不满时**均分这一行**（5 个 → 上 3 下 2 ✓）
        width = 1.0 / take if take else 1.0
        tiles.extend([(width, 1.0 / rows)] * take)
    return tiles


def validate(strategy: Any) -> List[str]:
    """检查多周期关系是否合理 → 返回**人话提示**（空 = 没问题 ✓）

    检查项（都只提示、不 raise，避免"数据有点小瑕疵就跑不了"✗）：

    1. **周期倍数**：大周期必须是同合约最小周期的整数倍（否则无法对齐）；
    2. **时间对齐**：大周期的每根起始时间应落在主周期的时间轴上；
    3. **覆盖范围**：大周期应覆盖主周期的区间（差太多会"回放时半根"）；
    4. **重复周期**：同合约同周期出现两次 → 无法判断谁是主，提示改用布局/命名区分。
    """
    notes: List[str] = []
    items = klines_of(strategy)
    if len(items) < 2:
        return notes
    # 按 symbol 分组
    groups: Dict[str, List[Any]] = {}
    for item in items:
        groups.setdefault(str(item.symbol or ''), []).append(item)
    for symbol, group in groups.items():
        if len(group) < 2:
            continue
        cycles = [int(getattr(item, 'cycle', 0) or 0) for item in group]
        if len(set(cycles)) != len(cycles):
            notes.append(
                f'{symbol}：同周期（{sorted({c for c in cycles if cycles.count(c) > 1})} '
                '秒）加载了多次 → 多周期关系无法判断，建议只保留一条，'
                '或用不同 CSV 名（各周期一份文件）')
        base = group[0]
        base_cycle = int(getattr(base, 'cycle', 0) or 0)
        base_times = _times_of(base)
        for item in group[1:]:
            cycle = int(getattr(item, 'cycle', 0) or 0)
            if base_cycle and cycle % base_cycle and cycle > base_cycle:
                notes.append(
                    f'{symbol}：{cycle} 秒不是 {base_cycle} 秒的整数倍 → '
                    '重采样 / 回放时无法逐根对齐')
            times = _times_of(item)
            if times is None or base_times is None or not len(times):
                continue
            # 时间对齐：大周期每根起点应在主周期时间轴上
            try:
                aligned = np.isin(times.values.astype('datetime64[s]'),
                                  base_times.values.astype('datetime64[s]'))
                if aligned.mean() < 0.9:
                    notes.append(
                        f'{symbol} {cycle} 秒：只有 '
                        f'{aligned.mean() * 100:.0f}% 的起始时间能对上 '
                        f'{base_cycle} 秒 K 线（检查时区 / 数据源是否同一天）')
            except Exception:                                    # noqa: BLE001
                pass
            # 覆盖范围
            try:
                if times.min() < base_times.min() - pd.Timedelta(days=1) \
                        or times.max() > base_times.max() + pd.Timedelta(days=1):
                    notes.append(
                        f'{symbol} {cycle} 秒：时间和 {base_cycle} 秒不完全重叠'
                        '（回放时超出部分会被裁掉）')
            except Exception:                                    # noqa: BLE001
                pass
        # 声明了 ismain 但周期更小（多周期应"大周期并入小周期"）
        for item in group[1:]:
            if bool(getattr(item, 'ismain', False)) and \
                    int(getattr(item, 'cycle', 0) or 0) < base_cycle:
                notes.append(
                    f'{symbol}：被声明为 ismain 的 {item.cycle} 秒比主周期 '
                    f'{base_cycle} 秒还小 → 主周期应按**最小周期**放在第 1 条')
    return notes


def ensure_validated(strategy: Any) -> List[str]:
    """`validate()` 的"每个策略只打印一次"版本（策略初始化后调用 ✓）"""
    key = id(strategy)
    if key in _VALIDATED:
        return []
    _VALIDATED.add(key)
    try:
        notes = validate(strategy)
    except Exception:                                            # noqa: BLE001
        return []
    for note in notes:
        print(f'[minibt] 多周期检测：{note}')
    return notes


# ------------------------------------------------------- 按主周期切片 / 合成
def _times_of(kline: Any) -> Optional[pd.Series]:
    try:
        frame = kline.pandas_object
        if frame is None or 'datetime' not in frame.columns:
            return None
        return pd.to_datetime(pd.Series(frame['datetime']).reset_index(drop=True))
    except Exception:                                            # noqa: BLE001
        return None


def _plot_index(kline: Any) -> Optional[List[int]]:
    """重采样 K 线的 `plot_index`（大周期 → 主周期 bar 下标起点）✓"""
    setting = getattr(kline, '_klinesetting', None)
    values = getattr(setting, 'plot_index', None)
    if values is None:
        return None
    try:
        return [int(item) for item in values]
    except (TypeError, ValueError):
        return None


def progressive_frame(main: Any, kline: Any) -> pd.DataFrame:
    """把大周期 K 线**逐根累加**成和主周期等长的 frame（多周期回放用 ✓）。

    与 `KLine.resample(cycle, replay=True)` 等价，但可以对**任意来源**的大周期
    数据（含外部导入的真实 5 分钟 CSV）生成"正在合成"的那根：用主周期的
    K 线在组内累加（`plot_index` 给分组边界）。

    Returns: 列 = ``datetime, open, high, low, close, volume``，行数 == 主周期行数
             （同一根大周期内 `datetime` 相同 → 画图前用
             :func:`display_frames` 去重 ✓）
    """
    main_frame = getattr(main, 'pandas_object', None)
    coarse_frame = getattr(kline, 'pandas_object', None)
    if main_frame is None or coarse_frame is None or main_frame.empty:
        return pd.DataFrame()
    plot_index = _plot_index(kline)
    if plot_index is None:
        # 没有重采样映射（真实外部大周期数据）→ 用主周期时间反推分组
        plot_index = _group_starts(main_frame, coarse_frame)
    if not plot_index:
        return pd.DataFrame()
    total = len(main_frame)
    starts = np.asarray([min(max(int(i), 0), max(0, total - 1))
                         for i in plot_index], dtype=int)
    order = np.argsort(starts, kind='stable')
    starts = starts[order]
    group_of = np.searchsorted(starts, np.arange(total), side='right') - 1
    group_of = np.clip(group_of, 0, len(starts) - 1)
    base = main_frame[['datetime', 'open', 'high', 'low', 'close',
                       'volume']].reset_index(drop=True)
    values = base.values.copy()
    out = values.copy()
    for group in range(len(starts)):
        idx = np.nonzero(group_of == group)[0]
        if not len(idx):
            continue
        first = int(idx[0])
        out[idx, 0] = values[first, 0]
        out[idx, 1] = values[first, 1]
        out[idx, 2] = np.maximum.accumulate(values[idx, 2])
        out[idx, 3] = np.minimum.accumulate(values[idx, 3])
        out[idx, 4] = values[idx, 4]
        out[idx, 5] = np.cumsum(values[idx, 5])
    return pd.DataFrame(out, columns=base.columns)


def progressive_ohlcv(main_frame: pd.DataFrame, coarse_frame: pd.DataFrame,
                      plot_index: Optional[List[int]] = None) -> np.ndarray:
    """DataFrame 版：大周期 K 线在主周期**逐根累加**后的 OHLCV（行数 == 主周期）✓

    给 bokeh 回放这类"手里只有 DataFrame"的地方用（KLine 版见
    :func:`progressive_frame`）。返回 `(n, 6)`：datetime/open/high/low/close/volume。
    """
    if main_frame is None or coarse_frame is None or main_frame.empty:
        return np.empty((0, 6))
    if plot_index is None:
        plot_index = _group_starts(main_frame, coarse_frame)
    if not plot_index:
        return np.empty((0, 6))
    total = len(main_frame)
    starts = np.asarray([min(max(int(i), 0), max(0, total - 1))
                         for i in plot_index], dtype=int)
    starts = np.sort(starts, kind='stable')
    group_of = np.searchsorted(starts, np.arange(total), side='right') - 1
    group_of = np.clip(group_of, 0, len(starts) - 1)
    base = main_frame[['datetime', 'open', 'high', 'low', 'close',
                       'volume']].reset_index(drop=True)
    values = base.values.copy()
    out = values.copy()
    for group in range(len(starts)):
        idx = np.nonzero(group_of == group)[0]
        if not len(idx):
            continue
        first = int(idx[0])
        out[idx, 0] = values[first, 0]
        out[idx, 1] = values[first, 1]
        out[idx, 2] = np.maximum.accumulate(values[idx, 2])
        out[idx, 3] = np.minimum.accumulate(values[idx, 3])
        out[idx, 4] = values[idx, 4]
        out[idx, 5] = np.cumsum(values[idx, 5])
    return out


def _group_starts(main_frame: pd.DataFrame,
                  coarse_frame: pd.DataFrame) -> List[int]:
    """真实多周期数据（没有 plot_index）→ 按时间找每根大周期在主周期里的起点"""
    try:
        main_times = pd.to_datetime(pd.Series(main_frame['datetime'])).values
        coarse = pd.to_datetime(pd.Series(coarse_frame['datetime'])).values
    except Exception:                                            # noqa: BLE001
        return []
    if not len(main_times) or not len(coarse):
        return []
    positions = np.searchsorted(main_times, coarse, side='left')
    positions = np.clip(positions, 0, len(main_times) - 1)
    return [int(item) for item in positions]


def make_recompute_kline(kline: Any, frame: pd.DataFrame):
    """为增量重算构造临时 KLine（同一拍同一 K 线可复用以省 ~8ms/指标）✓"""
    if frame is None or getattr(frame, 'empty', True):
        return None
    try:
        from ..indicators.core import KLine as _KLine
        columns = [col for col in ('datetime', 'open', 'high', 'low',
                                   'close', 'volume') if col in frame.columns]
        data = frame[columns].reset_index(drop=True).copy()
        base = getattr(kline, 'pandas_object', None)
        if base is not None:
            extra = {}
            for col in base.columns:
                if col in data.columns:
                    continue
                try:
                    extra[col] = base[col].iloc[-1]
                except Exception:                            # noqa: BLE001
                    continue
            if extra:
                data = data.assign(**extra)
        temp = getattr(kline, '_incremental_temp_kline', None)
        if temp is not None:
            try:
                old = getattr(temp, 'pandas_object', None)
                if old is not None and len(old) == len(data):
                    temp._update_replace(data)
                    return temp
            except Exception:                                # noqa: BLE001
                ...
        temp = _KLine(data)
        try:
            kline._incremental_temp_kline = temp
        except Exception:                                    # noqa: BLE001
            ...
        return temp
    except Exception:                                            # noqa: BLE001
        return None


def recompute_indicator_last(dataset: Any, kline: Any,
                             frame: pd.DataFrame, *,
                             temp_kline: Any = None) -> Optional[np.ndarray]:
    """用"逐根累加"的大周期 frame **重算指标**，返回最后一根的值 ✓

    多周期回放的指标精度（需求④，方案①「全量预算 + 尾部替换」）：

    * 指标本身是全量预计算的（图表用 `pandas_object` 里的值）；
    * 回放中"正在合成"的那根大周期 K 线，用本函数按**当前合成值**重算一次
      → 它的指标（MA / RSI / MACD…）和实时图表一样会在这根内变化 ✓

    实现：`tobtind` 会把「原始调用」记在 `_bt_recompute`（wrapper + call +
    source），这里造一个**临时 KLine**（数据 = 传进来的 frame）→ 取同名列 →
    用同一个 wrapper + 同样参数重跑。任何一步失败都返回 ``None``
    （调用方退回用预计算的旧值，绝不因为"重算失败"把图画崩 ✓）。

    Args:
        dataset: 指标对象（`IndSeries` / `IndFrame`，来自 `_btindicatordataset`）
        kline: 该指标所属的大周期 K 线（提供 symbol / cycle / 列名）
        frame: 逐根累加后的 OHLCV（列同 `pandas_object`；行 = 已合成到当前根）

    Returns:
        `np.ndarray`（最后一根的线值；多维指标就是一行）或 ``None``。
    """
    meta = getattr(dataset, '_bt_recompute', None)
    if not isinstance(meta, dict):
        return None
    wrapper = meta.get('wrapper')
    call = meta.get('call')
    if wrapper is None or not call:
        return None
    if frame is None or getattr(frame, 'empty', True):
        return None
    temp = (temp_kline if temp_kline is not None
            else make_recompute_kline(kline, frame))
    if temp is None:
        return None
    args, kwargs = call
    if not args:
        return None
    source = args[0]
    name = str(getattr(source, 'sname', '') or '')
    line = getattr(temp, name, None) if name else temp
    if line is None:
        return None
    params = dict(kwargs or {})
    try:
        params.update(dict(getattr(dataset, 'params', None) or {}))
    except Exception:                                            # noqa: BLE001
        ...
    params.pop('id', None)
    try:
        new = wrapper(line, *tuple(args[1:]), **params)
    except Exception as error:                                   # noqa: BLE001
        print(f'[multi_period] 指标回放重算失败（{name or "?"}）：{error!r}')
        return None
    try:
        values = np.asarray(getattr(new, 'values', new), dtype=float)
    except (TypeError, ValueError):
        return None
    if values.ndim == 0:
        return values.reshape(1)
    if not len(values):
        return None
    return values[-1]


def display_frames(strategy: Any, main_contract: str = '',
                   index: Optional[int] = None) -> Dict[str, pd.DataFrame]:
    """回放/实时：给每条多周期 K 线算"**当前**该显示的蜡烛" ✓

    * `index`：主周期已经走到第几根（None = 全部）。回放逐根推进时传当前下标，
      正在合成的那根大周期 K 线会按小周期累加到这一根为止（细节回放 ✓）；
    * 返回 ``{合约名: frame}``，frame 已按时间去重（每组留最后一行）、
      可直接交给 `StrategyWindow.update_ismain_overlays(frames=…)`；
    * 合约名 = ``f'{symbol}_{cycle}'``（和 `strategy_contracts()` 一致）。
    """
    items = klines_of(strategy)
    if not items:
        return {}
    main = main_kline_of(strategy)
    if main_contract:
        for item in items:
            if f'{item.symbol}_{item.cycle}' == main_contract:
                main = item
                break
    targets = ismain_siblings(strategy, main)
    if not targets:
        return {}
    frames: Dict[str, pd.DataFrame] = {}
    for item in targets:
        frame = progressive_frame(main, item)
        if frame is None or frame.empty:
            # 逐根合成失败（数据异常）→ 退回它自己的（大周期）蜡烛
            frame = getattr(item, 'pandas_object', None)
            if frame is None or frame.empty:
                continue
            frame = frame[['datetime', 'open', 'high', 'low', 'close',
                           'volume']].reset_index(drop=True)
        if index is not None:
            frame = frame.iloc[:max(0, int(index) + 1)]
        if frame.empty:
            continue
        frame = frame.rename(columns={'datetime': 'time'})
        frame['time'] = pd.to_datetime(frame['time'])
        if frame['time'].duplicated().any():
            frame = frame.drop_duplicates('time', keep='last')
        frames[f'{item.symbol}_{item.cycle}'] = frame.reset_index(drop=True)
    return frames
