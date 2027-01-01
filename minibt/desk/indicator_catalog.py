"""完整指标库目录（P6）：把 `minibt.indicators` 反射成可搜索的目录。

`minibt` 的指标是 `@tobtind` 装饰的方法，分布在几个库里：

| 前缀 | 库 | 数量（本机） |
| --- | --- | --- |
| `pta_` | PandasTA | ~170 |
| `ti_` | TuLip | ~100 |
| `tqta_` | 天勤 TA | ~60 |
| `pine_` | Pine | ~57 |
| `btind_` | BtInd | ~36 |
| `tqfunc_` | 天勤函数 | ~27 |

装饰器会把 `_decorator_args`（含 `overlap`）挂到 wrapper 上，参数表用
`inspect.signature(wrapper.__wrapped__)` 反射 —— 所以新增指标**不用改本文件** ✓。

目录会缓存到 ``~/.minibt/desk_indicators.json``（minibt 版本变化时自动重建）。
"""
from __future__ import annotations  # noqa: I001

import inspect
import json
import os
import threading
import time
from functools import lru_cache
from typing import Any,  Optional

#: 前缀 → (minibt 类名, 展示名)
LIBS = (
    ('pta', 'PandasTa', 'PandasTA'),
    ('ti', 'TuLip', 'TuLip'),
    ('tqta', 'TqTa', '天勤TA'),
    ('pine', 'Pine', 'Pine'),
    ('btind', 'BtInd', 'BtInd'),
    ('tqfunc', 'TqFunc', '天勤函数'),
    ('talib', 'TaLib', 'TA-Lib'),
    ('finta', 'FinTa', 'FinTa'),
    ('pair', 'Pair', 'Pair'),
    ('factor', 'Factors', 'Factors'),
    # ★ py-alpha-lib（Rust，**可选依赖**）：没装时整类自动消失 ✓
    ('alpha', 'Alpha', 'Alpha库'),
    # ★ Alpha101 / Alpha191 因子（同上，来自 py-alpha-lib 官方示例 ✓）
    ('kand', 'Kand', 'Kand'),
    ('wickra', 'Wickra', 'Wickra'),
    ('vta', 'VectorTa', 'VectorTA'),
    ('ferro', 'FerroTa', 'FerroTA'),
    ('tulip', 'TulipRS', 'TulipRS'),
    ('pta_rs', 'PtaRs', 'PtaRS'),
    ('alpha101', 'Alpha101', 'Alpha101'),
    ('alpha191', 'Alpha191', 'Alpha191'),
)

#: **多合约**库：指标 / 衡量标准 / 策略内置指标都不加载（用户要求 ✓）
EXCLUDED_PREFIXES = {'pair', 'factor'}

#: 前缀 → minibt 类名（用来读各库的 `NON_KLINE_INDICATORS` ✓）
PREFIX_CLASS = {prefix: class_name for prefix, class_name, _ in LIBS}


@lru_cache(maxsize=None)
def _non_kline_names(prefix: str) -> frozenset:
    """某个库声明为「不是 K 线指标」的方法名（数学 / 逻辑 / 时间工具）✓

    目录构建会对上千个条目重复调用 → 按 prefix 缓存，避免每次重新反射库类 ✓
    """
    class_name = PREFIX_CLASS.get(str(prefix or ''))
    if not class_name:
        return frozenset()
    try:
        import minibt
        root = getattr(minibt, 'IndicatorClass', None)
        library = getattr(root, class_name, None) if root is not None else None
        return frozenset(getattr(library, 'NON_KLINE_INDICATORS', ()) or ())
    except Exception:                                        # noqa: BLE001
        return frozenset()


def _catalog_allowed(item: dict[str, Any]) -> bool:
    """目录最终过滤：Pair/Factors + 各库 NON_KLINE_INDICATORS ✓"""
    prefix = str(item.get('prefix') or '')
    if prefix in EXCLUDED_PREFIXES:
        return False
    if prefix in ('tradingview', 'tv'):
        return True
    name = str(item.get('name') or '')
    return name not in _non_kline_names(prefix)


#: 目录前缀 → **KLine 上的访问器**（`.pta` / `.talib` / `.pine` …）
#:
#: ⚠ 目录里的 key 是 `pta_bbands` / `talib_SMA` 这种「前缀_名字」，而
#: `CoreIndicators(...).indicators.pta_bbands()` 返回的只是**裸 DataFrame**
#: （**没有 `PlotInfo`**）→ desk 以前拿不到样式，只能全部当副图 + 全是折线 ✗。
#: 真正带样式的入口是 `kline.pta.bbands()` / `kline.talib.SMA()` →
#: 返回 **`IndFrame` / `IndSeries`，带 `_plotinfo`**（overlap / isplot /
#: linestyle / bandstyle / signalstyle / tablestyle ✓）——和 miniqt 同源。
ACCESSOR_OF = {
    'pta': 'pta', 'tqta': 'tqta', 'tqfunc': 'tqfunc', 'ti': 'tulip',
    'btind': 'btind', 'talib': 'talib', 'finta': 'finta', 'pine': 'pine',
    'pair': 'pairtrading', 'factor': 'factors',
    'alpha': 'alpha',
    'kand': 'kand',
    'wickra': 'wickra',
    'vta': 'vta',
    'ferro': 'ferro',
    # ★ tulip-rs 是**大写方法名**的 TulipRS；`kline.tulip` 是 tulipy 的 TuLip
    #   （小写）→ 这里必须指向 `tulip_rs`，否则目录里的 `tulip_SMA`
    #   会去调 `kline.tulip.SMA` → AttributeError ✗
    'tulip': 'tulip_rs',
    'pta_rs': 'pta_rs',
    'alpha101': 'alpha101',
    'alpha191': 'alpha191',
    # ★ 交易系统（只出信号，`kline.tradingsystem.<分类>_<系统>()` ✓）
    'ts': 'tradingsystem',
}

#: `line_dash` → Lightweight Charts 的 `LineStyle` 数值（0 实线 / 1 点 / 2 虚）
#: `LineDash` → Lightweight Charts 线型（0 实 / 1 点 / 2 虚 / 3 长虚 / 4 稀疏点）
#: ⚠ 必须覆盖 ``minibt.utils.LineDash`` 的**全部**取值 —— 少一个就会
#: 静默退回实线（以前 `dotdash` / `large_dashed` 就是画成实线的 ✗）
DASH_STYLE = {
    'solid': 0, 'dotted': 1, 'dot': 1, 'dashed': 2, 'dash': 2,
    'large_dash': 3, 'large-dash': 3, 'large_dashed': 3, 'large-dashed': 3,
    'longdash': 3, 'long_dash': 3, 'dashdot': 2, 'dotdash': 2,
    'dash_dot': 2, 'dot_dash': 2,
    'sparse_dotted': 4, 'sparse-dotted': 4, 'sparse_dot': 4,
}

#: 信号箭头形状（`SignalStyle.marker`）→ LWC 的 `shape`
MARKER_SHAPE = {
    'arrowup': 'arrowUp', 'arrow_up': 'arrowUp', 'triangleup': 'arrowUp',
    'triangle': 'arrowUp', 'triangle_dot': 'arrowUp',
    'arrowdown': 'arrowDown', 'arrow_down': 'arrowDown',
    'triangledown': 'arrowDown', 'inverted_triangle': 'arrowDown',
    'circle': 'circle', 'circle_dot': 'circle', 'circle_cross': 'circle',
    'circle_x': 'circle', 'circle_y': 'circle', 'dot': 'circle',
    'square': 'square', 'square_cross': 'square', 'square_x': 'square',
    'cross': 'square', 'asterisk': 'square', 'dash': 'square',
}

#: TradingView 组（`BtIndicator` 子类；计算时传 **KLine** ✓）
TRADINGVIEW_PREFIX = 'tv:'

#: 缓存文件（和别的 desk 数据放一起 ✓）
CACHE_FILE = os.path.join(os.path.expanduser('~'), '.minibt',
                          'desk_indicators.json')

#: 反射时忽略的参数名（框架内部）
_SKIP_PARAMS = {'self', 'source', 'data', 'df', 'index', 'replay',
                'isreplay', 'lines', 'overlap', 'isplot', 'category',
                'ismain', 'isresample', 'iscustom', 'plot_index', 'name'}

_LOCK = threading.Lock()
_MEMORY: dict[str, Any] = {'items': None, 'stamp': None}

#: 指标库源码指纹缓存：每个指标补丁都算一次 glob+stat 太贵 ✓
_FINGERPRINT_TTL = 2.0
_FINGERPRINT_CACHE: dict[str, Any] = {'root': None, 'at': 0.0, 'value': None}
_FINGERPRINT_LOCK = threading.Lock()

#: 目录 key → item 索引（`entry()` 不再线性扫描 1800 项 ✓）
_ENTRY_INDEX: dict[str, Any] = {'items': None, 'by_key': {}}

#: ★ 结构版本：**目录结构 / 分组 / 参数区间规则**变了就 +1，
#: 这样即使 minibt 版本号没动也不会命中旧缓存 ✓（P16 那次就是踩到这一点）
#:
#: 8：加 `_modules_fingerprint()` —— 指标库文件一变（新增 / 删除指标）就
#:    自动重建缓存（用户 2026-11-08：v1.3.6 追加了 BtInd / TuLip 指标，
#:    版本号没变 → 读到旧缓存 → 「内置指标少了很多」✗）
CATALOG_SCHEMA = 11

#: 名字一看就是**画在价格轴上**的指标（元数据缺失时兜底，比如 TuLip ✓）
_OVERLAY_NAMES = {
    'ma', 'sma', 'ema', 'wma', 'dema', 'tema', 'trima', 'kama', 'zlema',
    'hma', 'alma', 't3', 'vwma', 'vwap', 'rma', 'expma', 'dma', 'bias',
    'boll', 'bbands', 'bband', 'envelope', 'env', 'keltner', 'donchian',
    'dc', 'supertrend', 'sar', 'pmax', 'midpoint', 'midprice', 'avgprice',
    'hl2', 'hlc3', 'ohlc4', 'ichimoku', 'alligator', 'rngfilt', 'linreg',
    'linreg_slope', 'trendline', 'price', 'pricechannel', 'ma_envelope',
}


def _guess_overlay(name: str) -> bool:
    """主图叠加启发式（只在元数据说“不是”时兜底 ✓）"""
    key = str(name or '').strip().lower()
    if not key:
        return False
    if key in _OVERLAY_NAMES:
        return True
    # ma20 / ema5 / boll20 / sma60 …
    for token in ('ma', 'sma', 'ema', 'wma', 'dema', 'tema', 'boll', 'bbands'):
        rest = key[len(token):]
        if key.startswith(token) and rest.isdigit():
            return True
    for token in ('_ma', '_ema', '_sma', '_wma', '_boll', '_vwap', '_sar'):
        if key.endswith(token):
            return True
    return False


#: 信号线名字提示（`long_signal` / `short_signal` / `buy`…）
SIGNAL_HINTS = ('signal', 'arrow', 'marker', 'entry', 'exit', 'trigger',
                'buy', 'sell', 'long', 'short')

#: 名字里带这些的是**数据列 / 风控线**，不能按名字猜成信号箭头 ✓
#: 典型：DivergenceMany / AutoChartPatterns 的 `long_code` / `short_code`
#: （bitmask，供 signal_text 解码）、TwinOptimizedTrendTracker 的
#: `buy_label` / `sell_label`（原码画面标记，真正信号是 long/short_signal）
NON_SIGNAL_HINTS = ('_code', '_label', '_stop', 'price', 'margin', 'value')

#: 买卖箭头颜色（和迷你 K 线图一致 ✓）
SIGNAL_BUY_COLOR = '#26a69a'
SIGNAL_SELL_COLOR = '#ef5350'


def minibt_version() -> str:
    try:
        import minibt
        return str(getattr(minibt, '__version__', '?'))
    except Exception:                                            # noqa: BLE001
        return '?'


def _modules_fingerprint() -> str:
    """指标库源码指纹（文件名 + mtime + 大小 → 短 hash）✓

    只靠 ``minibt.__version__`` 不够：**同版本号里加指标**时旧缓存会一直命中，
    用户看到的就是「内置指标少了很多」（2026-11-08 实测 ✗）。这里对
    ``minibt/indicators/*.py`` + 本文件取指纹，任何一个文件改动都会重建 ✓
    """
    import glob
    import hashlib
    import os

    root = _minibt_root() or ''
    now = time.monotonic()
    with _FINGERPRINT_LOCK:
        cached = _FINGERPRINT_CACHE
        if (cached.get('root') == root
                and cached.get('value') is not None
                and now - float(cached.get('at') or 0.0)
                < _FINGERPRINT_TTL):
            return str(cached['value'])

    rows: list[str] = []
    patterns = [os.path.join(root, 'indicators', '*.py'),
                os.path.join(root, 'tradingsymtem', '*.py'),
                __file__]
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            try:
                stat = os.stat(path)
            except OSError:
                continue
            rows.append(f'{os.path.basename(path)}:{int(stat.st_mtime)}:'
                        f'{stat.st_size}')
    if not rows:
        value = '-'
    else:
        digest = hashlib.sha1(';'.join(rows).encode('utf-8')).hexdigest()
        value = digest[:12]
    with _FINGERPRINT_LOCK:
        _FINGERPRINT_CACHE.update(
            root=root, at=time.monotonic(), value=value)
    return value


def schema_stamp() -> str:
    """缓存版本 = minibt 版本 + **目录结构版本** + 库/分组定义 + 源码指纹 ✓"""
    parts = [
        minibt_version(),
        f'schema{CATALOG_SCHEMA}',
        _modules_fingerprint(),
        ','.join(f'{prefix}:{name}:{label}' for prefix, name, label in LIBS),
        TRADINGVIEW_PREFIX,
        ','.join(SIGNAL_HINTS),
        ','.join(sorted(_SKIP_PARAMS)),
    ]
    return '|'.join(parts)


# ---------------------------------------------------------------- 目录
#: 后台构建中的标记（`catalog_async()` 用；避免重复起线程 ✓）
_BUILDING: dict[str, bool] = {}


def catalog_async(on_ready=None, refresh: bool = False) -> list[dict[str, Any]]:
    """**非阻塞**取目录：有缓存立刻返回，没有就返回 ``[]`` 并在后台构建 ✓

    为什么要它（用户 2026-12-09：「启动动画卡着不动、鼠标一直转圈」）：
    首次 `catalog()` 要反射 8 个指标库（实测 2~5s），而启动时前端立刻就要
    「指标」菜单 → Qt 主线程被占满 → 启动动画停住、界面假死 ✗。
    现在：先给缓存（可能空），后台建完再 `on_ready(items)` 让调用方补推 ✓
    """
    stamp = schema_stamp()
    with _LOCK:
        if not refresh and _MEMORY['items'] is not None                 and _MEMORY['stamp'] == stamp:
            return _MEMORY['items']
        busy = bool(_BUILDING.get('catalog'))
        _BUILDING['catalog'] = True
    if busy:
        # 已经有一个在后台建 → 这次先给内存里那份（可能空）✓
        with _LOCK:
            return list(_MEMORY['items'] or [])
    cached = None if refresh else _read_cache(stamp)

    def work() -> None:
        import threading as _threading  # noqa: F401  (保持可读性)
        items: list = []
        try:
            items = cached if cached is not None else _build()
            if cached is None:
                _write_cache(stamp, items)
            with _LOCK:
                _MEMORY['items'] = items
                _MEMORY['stamp'] = stamp
        except Exception:                                        # noqa: BLE001
            items = []
        finally:
            _BUILDING['catalog'] = False
        if on_ready is not None:
            try:
                on_ready(list(items))
            except Exception:                                    # noqa: BLE001
                ...

    if cached is not None:
        # 磁盘缓存命中 → 不用起线程（只赋值，几十微秒 ✓）
        with _LOCK:
            _MEMORY['items'] = cached
            _MEMORY['stamp'] = stamp
        _BUILDING['catalog'] = False
        return list(cached)
    threading.Thread(target=work, name='indicator-catalog-build',
                     daemon=True).start()
    with _LOCK:
        return list(_MEMORY['items'] or [])


def catalog(refresh: bool = False) -> list[dict[str, Any]]:
    """完整目录（带缓存；``refresh=True`` 强制重建 ✓）"""
    stamp = schema_stamp()
    with _LOCK:
        if not refresh and _MEMORY['items'] is not None \
                and _MEMORY['stamp'] == stamp:
            return _MEMORY['items']
    items = None if refresh else _read_cache(stamp)
    if items is None:
        items = _build()
        _write_cache(stamp, items)
    with _LOCK:
        _MEMORY['items'] = items
        _MEMORY['stamp'] = stamp
    return items


def catalog_index() -> dict[str, dict[str, Any]]:
    """目录 key → item 的读索引（随 catalog 结果缓存 ✓）"""
    items = catalog()
    with _LOCK:
        if _ENTRY_INDEX.get('items') is not items:
            _ENTRY_INDEX['items'] = items
            _ENTRY_INDEX['by_key'] = {
                str(item.get('key') or ''): item for item in items}
        return _ENTRY_INDEX['by_key']


def entry(key: str) -> Optional[dict[str, Any]]:  # noqa: UP045
    """按 key（``pta_sma``）查目录项（哈希索引，不再线性扫描 ✓）"""
    return catalog_index().get(str(key or ''))


def _build() -> list[dict[str, Any]]:
    """构建完整目录（**miniqt 同源** ✓）

    `minibt.IndicatorClass` 的每个属性就是一个指标库（PandasTa / TqTa / …），
    `dir(库)` 里的 callable 就是指标 —— 和 `MiniBtInitWorker` 完全一致；
    拿不到 `IndicatorClass`（极旧版本）才退回模块反射 ✓
    """
    items: list[dict[str, Any]] = []
    try:
        items.extend(_build_from_indicator_class())
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] IndicatorClass 枚举失败（退回模块反射）: {error!r}')
    # ★ 再补一遍模块反射（`IndicatorClass` 只暴露一部分，比如 TqFunc 12/27）
    seen = {item['key'] for item in items}
    try:
        for entry in _build_from_modules():
            if entry['key'] not in seen:
                seen.add(entry['key'])
                items.append(entry)
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] 模块反射失败: {error!r}')
    # ★ 最后一层兜底：直接枚举 `CoreIndicators(...).indicators`（compute 用的
    #   就是它）—— 前面两条路都失败时（用户实测「指标目录为空」✗）也能列出来
    seen_now = {item['key'] for item in items}
    try:
        for entry in _build_from_core():
            if entry['key'] not in seen_now:
                seen_now.add(entry['key'])
                items.append(entry)
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] CoreIndicators 枚举失败: {error!r}')
    # ★ 交易系统（只出信号；不画指标线 ✓）—— 前缀 `ts`，访问器 `kline.tradingsystem`
    seen_ts = {item['key'] for item in items}
    try:
        for entry in _build_from_trading_system():
            if entry['key'] not in seen_ts:
                seen_ts.add(entry['key'])
                items.append(entry)
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] 交易系统枚举失败: {error!r}')
    tv = _tradingview_items()
    if tv:
        have = {item['key'] for item in items}
        items.extend([entry for entry in tv if entry['key'] not in have])
    else:
        try:
            _ensure_tradingview_names(items)      # 兜底：只有名字（无参数）
        except Exception:                                        # noqa: BLE001
            ...
    # ★ 最后统一过滤：Pair / Factors 是多合约专用；各库的数学 / 逻辑 /
    #   时间工具在 NON_KLINE_INDICATORS 里，不是可画的 K 线指标 ✓
    items = [item for item in items if _catalog_allowed(item)]
    items.sort(key=lambda item: (item['group'], item['name'].lower()))
    return items


#: 库类名 → **具体模块**（`minibt.indicators.xxx`）
#:
#: ⚠ 用户机器上出现过
#: ``ImportError: cannot import name 'CoreIndicators' from 'minibt.indicators'
#: (unknown location)`` —— 说明 `minibt.indicators` 是个**没加载成功的包**
#: （namespace package / `__init__` 没跑完）。所以这里一律**直接 import 子模块**
#: （`minibt.indicators.core` 之类），不依赖包级 `__init__` ✓
LIB_MODULES = {
    'PandasTa': 'pandas_ta',
    'TqTa': 'tqta',
    'TqFunc': 'tqfunc',
    'TuLip': 'tulip',
    'BtInd': 'btind',
    'TaLib': 'talib',
    'FinTa': 'finta',
    'Pair': 'pair',
    'Factors': 'factors',
    'Pine': 'pine',
    'TradingView': 'tradingview',
}


def _submodule(name: str):
    """`import minibt.indicators.<name>`（绕开包级 `__init__` ✓）

    再兜一层：**按文件路径加载**（`minibt/indicators/<name>.py`）——
    有的安装里 `minibt.indicators` 目录在、但 `.py` 没被装进去 / 包是 namespace
    形式，`import` 会报 `No module named 'minibt.indicators.xxx'`（用户实测 ✗）。
    """
    import importlib
    import importlib.util

    try:
        return importlib.import_module(f'minibt.indicators.{name}')
    except Exception as error:
        path = _module_file(name)
        if path is None:
            raise error           # noqa: TRY201
        # ★ 用**真实包名**注册进 sys.modules —— `core.py` 里有
        #   `from .factors import Factors` 这种相对导入，名字不对就会炸 ✗
        full = f'minibt.indicators.{name}'
        spec = importlib.util.spec_from_file_location(full, path)
        if spec is None or spec.loader is None:
            raise error           # noqa: TRY201
        cached = _FILE_MODULES.get(name)
        if cached is not None:
            return cached
        module = importlib.util.module_from_spec(spec)
        import sys as _sys
        previous = _sys.modules.get(full)
        _sys.modules[full] = module      # 相对导入（`from .factors import …`）需要 ✓
        try:
            spec.loader.exec_module(module)
        except Exception:
            if previous is not None:
                _sys.modules[full] = previous
            else:
                _sys.modules.pop(full, None)
            raise
        finally:
            # ⚠ 用完**还原**：别把 sys.modules 里的真模块换掉 ——
            #   否则 `BtIndicator` 变成两个不同的类，`issubclass` 全 False，
            #   TradingView 指标会整批消失（参数/overlap 也没了 ✗）
            if previous is not None:
                _sys.modules[full] = previous
            else:
                _sys.modules.pop(full, None)
        _FILE_MODULES[name] = module
        return module


def _module_file(name: str) -> Optional[str]:  # noqa: UP045
    """找 `minibt/indicators/<name>.py` 的真实路径（安装不完整时也能用 ✓）"""
    import os

    folder = os.path.join(_minibt_root() or '', 'indicators')
    if not folder or not os.path.isdir(folder):
        return None
    for candidate in (f'{name}.py', os.path.join(name, '__init__.py')):
        path = os.path.join(folder, candidate)
        if os.path.isfile(path):
            return path
    return None


def _minibt_root() -> Optional[str]:  # noqa: UP045
    """`minibt` 包所在目录（拿不到 → None）✓"""
    import os

    try:
        import minibt
        path = getattr(minibt, '__file__', None)
        if path:
            return os.path.dirname(os.path.abspath(path))
        paths = list(getattr(minibt, '__path__', []) or [])
        return os.path.abspath(paths[0]) if paths else None
    except Exception:                                            # noqa: BLE001
        return None


def _library(class_name: str):
    """取库类（PandasTa / TaLib / …）—— 多条路都试一遍 ✓"""
    # 1) 包级属性（正常情况最快）
    try:
        import minibt.indicators as package
        value = getattr(package, class_name, None)
        if value is not None:
            return value
    except Exception:                                            # noqa: BLE001
        ...
    # 2) 具体子模块（包 __init__ 坏了也能用 ✓）
    module_name = LIB_MODULES.get(class_name)
    if module_name:
        try:
            module = _submodule(module_name)
            value = getattr(module, class_name, None)
            if value is not None:
                return value
        except Exception as error:                               # noqa: BLE001
            _warn_install(error)
    # 3) `minibt` 顶层（`from minibt import PandasTa`）
    try:
        import minibt
        return getattr(minibt, class_name, None)
    except Exception:                                            # noqa: BLE001
        return None


def core_indicators():
    """取 `CoreIndicators` 类（**不**依赖包级 `__init__` ✓）"""
    try:
        from minibt.indicators import CoreIndicators
        return CoreIndicators
    except Exception:                                            # noqa: BLE001
        ...
    module = _submodule('core')            # ← 关键：直接进 `core.py`
    return getattr(module, 'CoreIndicators')  # noqa: B009


#: `minibt.IndicatorClass` 属性名 → (prefix, 中文标签)；顺序同 miniqt ✓
INDICATOR_CLASS_LIBS = {
    'PandasTa': ('pta', 'PandasTA'),
    'TqTa': ('tqta', '天勤TA'),
    'TqFunc': ('tqfunc', '天勤函数'),
    'TuLip': ('ti', 'TuLip'),
    'BtInd': ('btind', 'BtInd'),
    'TaLib': ('talib', 'TA-Lib'),
    'FinTa': ('finta', 'FinTa'),
    'Pair': ('pair', 'Pair'),
    'Factors': ('factor', 'Factors'),
    'Alpha': ('alpha', 'Alpha'),
    'Kand': ('kand', 'Kand'),
    'Wickra': ('wickra', 'Wickra'),
    'VectorTa': ('vta', 'VectorTA'),
    'FerroTa': ('ferro', 'FerroTA'),
    'TulipRS': ('tulip', 'TulipRS'),
    'PtaRs': ('pta_rs', 'PtaRS'),
    'Alpha101': ('alpha101', 'Alpha101'),
    'Alpha191': ('alpha191', 'Alpha191'),
}

#: miniqt 直接排除的库（`Pair`/`Factors`/`FinTa`/`TuLip` 不画在 K 线上）
#: —— desk 还是列出来（只是画的时候可能没线），和之前一致 ✓


def _build_from_indicator_class() -> list[dict[str, Any]]:
    """用 `minibt.IndicatorClass` 枚举（miniqt `MiniBtInitWorker` 同源 ✓）"""
    import minibt

    root = getattr(minibt, 'IndicatorClass', None)
    if root is None:
        return []
    items: list[dict[str, Any]] = []
    for attr_name in dir(root):
        if attr_name.startswith('_'):
            continue
        mapping = INDICATOR_CLASS_LIBS.get(attr_name)
        if mapping is None:
            continue
        prefix, label = mapping
        library = getattr(root, attr_name, None)
        if library is None:
            continue
        skip = set(getattr(library, 'NON_KLINE_INDICATORS', ()) or ())
        for name in dir(library):
            if name.startswith('_') or name in skip:
                continue
            func = getattr(library, name, None)
            if func is None or not callable(func):
                continue
            args = getattr(func, '_decorator_args', None) or {}
            overlap = args.get('overlap', False)
            if isinstance(overlap, dict):
                overlap = any(bool(value) for value in overlap.values())
            if not overlap:
                overlap = _guess_overlay(name)      # 元数据缺失时兜底 ✓
            # 信号来源优先级：装饰器 `signals=` > 类的 `SIGNALS` 表 > 全局表 ✓
            signals = dict(args.get('signals') or {})
            if not signals:
                table = getattr(library, 'SIGNALS', None) or {}
                entry = table.get(name) or {}
                signals = dict(entry.get('signals') or entry or {})
            if not signals:
                try:
                    from ..signals import builtin_signals as _builtin
                    signals = _builtin(f'{prefix}_{name}', bool(overlap))
                except Exception:                            # noqa: BLE001
                    signals = {}
            items.append({
                'key': f'{prefix}_{name}',
                'prefix': prefix,
                'name': name,
                'label': f'{name} · {label}',
                'group': label,
                'overlap': bool(overlap),
                'params': _params_of(func),
                # ★ v1.3.7-73：带信号的指标可以在技术分析插件里选 ✓
                'has_signal': bool(signals),
                'signal_spec': {str(key): _signal_spec(value)
                                for key, value in signals.items()},
            })
    return items


def _ensure_tradingview_names(items: list[dict[str, Any]]) -> None:
    """把 TradingView 的指标名也补上（若 `_tradingview_items()` 掏不到类 ✓）

    只在 `TradingView` 门面上有、但模块里反射不到时用（给个「名字 + 参数」占位）。
    """
    known = {item['key'] for item in items if item['group'] == 'TradingView'}
    if known:
        return
    try:
        facade = getattr(_submodule('tradingview'), 'TradingView')  # noqa: B009
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] TradingView 门面导入失败: {error!r}')
        return
    for name in dir(facade):
        if name.startswith('_'):
            continue
        func = getattr(facade, name, None)
        if func is None or not callable(func):
            continue
        items.append({
            'key': f'{TRADINGVIEW_PREFIX}{name}',
            'prefix': 'tradingview',
            'name': name,
            'label': f'{name} · TradingView',
            'group': 'TradingView',
            'overlap': _guess_overlay(name),
            'params': [],
        })


def _build_from_modules() -> list[dict[str, Any]]:
    """老路：反射 `minibt.indicators.<类>`（`IndicatorClass` 不可用时才走 ✓）"""
    items: list[dict[str, Any]] = []
    for prefix, class_name, label in LIBS:
        library = _library(class_name)
        if library is None:
            continue
        for name, func in vars(library).items():
            if name.startswith('_') or not callable(func):
                continue
            if not hasattr(func, '_decorator_args'):
                continue
            overlap = func._decorator_args.get('overlap', False)
            if isinstance(overlap, dict):
                overlap = any(bool(value) for value in overlap.values())
            if not overlap:
                overlap = _guess_overlay(name)
            items.append({
                'key': f'{prefix}_{name}',
                'prefix': prefix,
                'name': name,
                'label': f'{name} · {label}',
                'group': label,
                'overlap': bool(overlap),
                'params': _params_of(func),
            })
    return items


def _tradingview_items() -> list[dict[str, Any]]:
    """`BtIndicator` 子类（minibt 的 TradingView 指标库 ✓）"""
    try:
        import inspect
        module = _submodule('tradingview')
        BtIndicator = getattr(_submodule('core'), 'BtIndicator')  # noqa: B009
    except Exception:                                            # noqa: BLE001
        return []
    items = []
    for name, cls in sorted(vars(module).items()):
        if not inspect.isclass(cls) or cls is BtIndicator:
            continue
        if not issubclass(cls, BtIndicator):
            continue
        if getattr(cls, '__module__', '') != module.__name__:
            continue
        params = []
        for param_name, default in (getattr(cls, 'params', {}) or {}).items():
            safe = _jsonable(default)
            if safe is _SKIP:
                continue
            kind = ('float' if isinstance(safe, float)
                    else ('int' if isinstance(safe, int)
                          and not isinstance(safe, bool)
                          else ('bool' if isinstance(safe, bool) else 'str')))
            param = {'name': str(param_name), 'default': safe, 'type': kind}
            if kind == 'int':
                param.update(min=max(1, int(safe)), max=max(int(safe) * 4, 100),
                             step=1)
            elif kind == 'float':
                param.update(min=0.0, max=max(abs(float(safe)) * 4, 10.0),
                             step=0.1)
            params.append(param)
        doc = (inspect.getdoc(cls) or '').strip().split('\n')[0][:80]
        overlap = bool(getattr(cls, 'overlap', False)) or _guess_overlay(name)
        items.append({
            'key': f'{TRADINGVIEW_PREFIX}{name}',
            'prefix': 'tradingview',
            'name': name,
            'label': f'{name} · TradingView',
            'group': 'TradingView',
            'overlap': overlap,
            'params': params,
            'desc': doc,
            'kind': 'class',
        })
    return items


def _build_from_trading_system() -> list[dict[str, Any]]:
    """`minibt.tradingsymtem` 交易系统（只出信号）→ 目录项 ✓

    key 形如 ``ts_momentum_rsi_reversal``；访问器是 ``kline.tradingsystem``
    （前缀 ``ts``）；`section` 是 ``ts_<分类>``（左栏「交易系统」下按类分组）。
    """
    try:
        from minibt.tradingsymtem.tradingsystem import SYSTEMS
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] 导入交易系统失败: {error!r}')
        return []
    items: list[dict[str, Any]] = []
    for category, table in SYSTEMS.items():
        for name, spec in table.items():
            params = _trading_system_params(spec.get('params') or {})
            title = str(spec.get('title') or name)
            items.append({
                'key': f'ts_{category}_{name}',
                'prefix': 'ts',
                'name': f'{category}_{name}',
                'label': title,
                'group': '交易系统',
                'section': f'ts_{category}',
                'overlap': False,
                'params': params,
                'desc': title,
                'kind': 'tradingsystem',
            })
    return items


def _trading_system_params(params: dict) -> list[dict[str, Any]]:
    """交易系统配方参数 → 目录参数表单（int / float / bool / str ✓）"""
    out: list[dict[str, Any]] = []
    for name, value in (params or {}).items():
        safe = _jsonable(value)
        if safe is _SKIP:
            continue
        kind = ('float' if isinstance(safe, float)
                else ('int' if isinstance(safe, int)
                      and not isinstance(safe, bool)
                      else ('bool' if isinstance(safe, bool) else 'str')))
        param = {'name': str(name), 'default': safe, 'type': kind}
        if kind == 'int':
            param.update(min=max(1, int(safe)), max=max(int(safe) * 4, 100),
                         step=1)
        elif kind == 'float':
            param.update(min=0.0, max=max(abs(float(safe)) * 4, 10.0),
                         step=0.1)
        out.append(param)
    return out


def _signal_spec(value) -> dict[str, Any]:
    """信号声明 → 可序列化 dict（模板 / 前端用；callable 只标 custom ✓）"""
    try:
        from ..signals import spec_of
        return spec_of(value)
    except Exception:                                        # noqa: BLE001
        return {'kind': 'custom'}


def _params_of(func) -> list[dict[str, Any]]:
    target = getattr(func, '__wrapped__', func)
    try:
        signature = inspect.signature(target)
    except (TypeError, ValueError):
        return []
    params = []
    for name, parameter in signature.parameters.items():
        if name in _SKIP_PARAMS or name.startswith('_'):
            continue
        if parameter.kind in (inspect.Parameter.VAR_POSITIONAL,
                              inspect.Parameter.VAR_KEYWORD):
            continue
        default = parameter.default
        if default is inspect.Parameter.empty:
            continue
        default = _jsonable(default)
        if default is _SKIP:
            continue                     # 默认值是个类/对象 → 没法填表单 ✗
        annotation = str(getattr(parameter, 'annotation', '') or '').lower()
        if default is None and annotation:
            # `default=None` 但签名标了真类型（`int | None` → int）✓
            kind = ('bool' if 'bool' in annotation else
                    'int' if 'int' in annotation else
                    'float' if 'float' in annotation else 'str')
        else:
            kind = 'float' if isinstance(default, float) else (
                'int' if isinstance(default, int)
                and not isinstance(default, bool)
                else ('bool' if isinstance(default, bool) else 'str'))
        param = {'name': name, 'default': default, 'type': kind}
        # ★ 装饰器显式声明区间优先（`af_alpha191(no=1)` 编号上限 191 ✓）
        ranges = getattr(func, '_decorator_args', None) or {}
        ranges = ranges.get('param_ranges') or {}
        if name in ranges:
            low, high = ranges[name]
            param.update(min=int(low), max=int(high), step=1)
            params.append(param)
            continue
        if default is None:                # 可选参数：留空 + 给定区间 ✓
            param.update(min=1 if kind == 'int' else 0.0,
                         max=1000 if kind == 'int' else 10.0,
                         step=1 if kind == 'int' else 0.1)
            params.append(param)
            continue
        # ★ 参数区间（模板 / 参数优化入口用 ✓）
        if kind == 'int':
            param.update(min=max(1, int(default)), max=max(int(default) * 4, 100),
                         step=1)
        elif kind == 'float':
            param.update(min=0.0, max=max(abs(float(default)) * 4, 10.0),
                         step=0.1)
        params.append(param)
    return params


#: 标记：默认值不可 JSON 化
_SKIP = object()


def _jsonable(value):
    """默认值 → 能在 JSON 里传的原语（numpy 标量也转 ✓）"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    try:
        import numpy as np
        if isinstance(value, np.generic):
            return value.item()
    except Exception:                                            # noqa: BLE001
        ...
    return _SKIP


def defaults(item: dict[str, Any]) -> dict[str, Any]:
    return {param['name']: param['default'] for param in item.get('params', [])}


# ---------------------------------------------------------------- 计算
def _coerce_params(item: dict[str, Any],
                   overrides: dict[str, Any] | None) -> dict[str, Any]:
    """用户填的参数 → 类型正确的值（desk 表单会传 '' / "20" ✓）

    * 空字符串 → **默认值**（清空参数框 = 用默认，不然 int('') 直接炸 ✗）；
    * 数字字符串 → int / float（旧偏好里存的是字符串）；
    * `None`（可选参数没填）→ **不传**，让库自己用默认。
    """
    table = {str(param.get('name')): param for param in item.get('params') or []}
    values = {**defaults(item), **(overrides or {})}
    out: dict[str, Any] = {}
    for name, value in values.items():
        param = table.get(name) or {}
        kind = param.get('type')
        default = param.get('default')
        if isinstance(value, str):
            text = value.strip()
            if not text:
                value = default
            elif kind == 'int':
                try:
                    value = int(float(text))
                except (TypeError, ValueError):
                    value = default
            elif kind == 'float':
                try:
                    value = float(text)
                except (TypeError, ValueError):
                    value = default
            elif kind == 'bool':
                lowered = text.lower()
                if lowered in ('1', 'true', 'yes', 'on'):
                    value = True
                elif lowered in ('0', 'false', 'no', 'off'):
                    value = False
                else:
                    value = default
        if value is None:
            continue                # 可选参数留空 → 用库默认 ✓
        out[name] = value
    return out


def compute(frame, keys: list[str],
            params: Optional[dict[str, dict[str, Any]]] = None,  # noqa: UP045
            limit: int = 600,
            errors: Optional[dict[str, str]] = None  # noqa: UP045
            ) -> list[dict[str, Any]]:
    """按目录 key 算指标（返回 `indicator.ts` 的 items ✓）

    Args:
        frame: K 线 DataFrame（需含 ``datetime`` / OHLCV）
        keys: ``['pta_sma', 'tqta_BOLL']``
        params: ``{'pta_sma': {'length': 20}}``（缺省 → 目录默认值）
        errors: 出错时填 ``{key: 错误信息}``（调用方据此不把指标加到图上 ✓）
    """
    import numpy as np

    if frame is None or len(frame) == 0 or not keys:
        return []
    # ★ 天勤的占位行（datetime=0 / close=NaN）先剔掉：不然指标尾部是一串
    #   「时间 0 / 值 null」→ 图例显示 0.000、线还画不出来（用户 2026-12-17 ✗）
    try:
        from .protocol import drop_placeholder_bars
        frame = drop_placeholder_bars(frame)
    except Exception:                                        # noqa: BLE001
        ...
    if frame is None or len(frame) == 0:
        return []
    CoreIndicators = core_indicators()

    stamps = _stamps(frame)
    core = CoreIndicators(frame)
    calculator = getattr(core, 'indicators', core)
    kline = None
    last_error = None
    output: list[dict[str, Any]] = []
    for key in keys:
        item = entry(key)
        if item is None:
            continue
        if str(key).startswith(TRADINGVIEW_PREFIX):
            # ★ TradingView 指标需要 KLine（不是裸 DataFrame ✓）
            if kline is None:
                kline = _kline_of(frame)
            values = _coerce_params(item, (params or {}).get(key))
            if kline is None:
                if errors is not None:
                    errors[str(key)] = '构造 KLine 失败（TradingView 指标需要它）'
                continue
            try:
                result = _tv_class(key)(kline, **values)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] TradingView 指标 {key} 计算失败: {error!r}')
                if errors is not None:
                    errors[str(key)] = f'{type(error).__name__}: {error}'
                continue
            # TradingView 指标（minibt 内置）也带 `PlotInfo` —— 主/副图、色带、
            # 信号箭头、统计表全在它身上（用户要求按样式加载 ✓）
            output.extend(_to_items(key, item, _pandas_of(result), stamps, np,
                                    limit, frame,
                                    getattr(result, '_plotinfo', None)))
            continue
        overrides = (params or {}).get(key) or {}
        values = _coerce_params(item, overrides)
        # ★ 优先走 `kline.<访问器>.<名字>()` —— 只有它返回**带 `PlotInfo`** 的
        #   `IndFrame`（主/副图、线型、色带、信号、表格全在里面 ✓）；
        #   `CoreIndicators(...).indicators.xxx()` 是裸 DataFrame（没样式 ✗）
        result = None
        if kline is None:
            kline = _kline_of(frame)       # 带 PlotInfo 的计算入口要它 ✓
        for call in (_plotinfo_calls(kline, key, values),
                     _plain_calls(calculator, key, values)):
            for function in call:
                try:
                    result = function()
                except Exception as error:                       # noqa: BLE001
                    result = None
                    last_error = error
                    continue
                if result is not None:
                    break
            if result is not None:
                break
        if result is None:
            # ★ v1.3.7-104：**数据不足**（指标返回 None，常见于 K 线不够长）
            #   不是 bug —— 只记一次、并且不打整段堆栈（以前每次刷新都刷屏 ✗）
            text = f'{type(last_error).__name__}: {last_error}'
            if 'NoneType' in text:
                _note_once(key, '数据不足（K 线还不够）')
            else:
                _note_once(key, f'计算失败：{text[:120]}')
            if errors is not None:
                errors[str(key)] = (f'{type(last_error).__name__}: {last_error}'
                                    if last_error is not None else '没有可用的计算入口')
            continue
        plotinfo = getattr(result, '_plotinfo', None)
        output.extend(_to_items(key, item, result, stamps, np, limit, frame,
                                plotinfo))
    return output


#: 同一指标的同一类失败只打一次（每次刷新都刷屏很吵 ✓ v1.3.7-104）
_NOTE_SEEN: set = set()


def _note_once(key: str, text: str) -> None:
    tag = f'{key}|{text[:40]}'
    if tag in _NOTE_SEEN:
        return
    _NOTE_SEEN.add(tag)
    print(f'[desk] 指标 {key}：{text}')


#: 个人指标里最常见的写法错误 → 一句话提示（附在报错后面 ✓）
_ERROR_HINTS = (
    ('cannot unpack non-iterable',
     '`self.xxx` 是**方法**（没调用），要写成 `self.xxx()`'),
    ('should return None',
     '`__init__` 不能 return 值：指标线请用 `next()` 返回元组，'
     '或在 `__init__` 里赋给 `self.lines.<名字>`'),
    ('返回数据格式',
     '`__init__` 里 return 的元组**不会被当成指标线**：有 `__init__` 就请在里面'
     ' `self.lines.<名字> = ...`（不要 return），或者写成 `next()` 返回元组'),
    ('not enough values to unpack',
     '返回的线条数比 `lines = (...)` 声明的少 → 逐条对齐'),
    ('too many values to unpack',
     '返回的线条数比 `lines = (...)` 声明的多 → 逐条对齐'),
    ('is not iterable',
     '这里需要一个序列 / Series（别把方法名当结果用）'),
)


def error_text(error: BaseException) -> str:
    """异常 → ``类型: 信息（常见写法提示）``（个人指标报错用 ✓）

    用户实测（2026-10-31）：`self.ha` 忘了加括号 → 只看到
    ``TypeError: cannot unpack non-iterable method object``，不知道改哪。
    这里把最常见的几类写法错误直接翻译成「怎么改」。
    """
    text = f'{type(error).__name__}: {error}'
    blob = f'{type(error).__name__}: {error}'
    for needle, hint in _ERROR_HINTS:
        if needle in blob:
            return f'{text}（{hint}）'
    return text


def _split_key(key: str):
    """``pta_bbands`` → ``('pta', 'bbands')``（前缀 + 指标名 ✓）"""
    text = str(key)
    for prefix in sorted(ACCESSOR_OF, key=len, reverse=True):
        if text.startswith(prefix + '_'):
            return prefix, text[len(prefix) + 1:]
    return '', text


def _plotinfo_calls(kline, key: str, values: dict[str, Any]) -> list[Any]:
    """走 KLine 访问器（**带 `PlotInfo`** 的唯一入口 ✓）

    例：``pta_bbands`` → ``kline.pta.bbands(**values)``
    """
    if kline is None:
        return []
    prefix, name = _split_key(key)
    accessor = ACCESSOR_OF.get(prefix)
    if not accessor or not name:
        return []
    try:
        group = getattr(kline, accessor, None)
        function = getattr(group, name, None)
    except Exception:                                            # noqa: BLE001
        return []
    if not callable(function):
        return []

    def call():
        return function(**values)

    return [call]


def _plain_calls(calculator, key: str, values: dict[str, Any]) -> list[Any]:
    """老路：裸 DataFrame（**没有 PlotInfo**，只在访问器不可用时兜底 ✓）"""
    try:
        function = getattr(calculator, key, None)
    except Exception:                                            # noqa: BLE001
        return []
    if not callable(function):
        return []

    def call():
        return function(**values)

    return [call]


def _line_style(plotinfo, name: str) -> dict[str, Any]:
    """取某根线的 `LineStyle`（`PlotInfo.linestyle[name]` ✓）"""
    styles = getattr(plotinfo, 'linestyle', None) or {}
    try:
        style = styles.get(name) if hasattr(styles, 'get') else styles[name]
    except Exception:                                            # noqa: BLE001
        style = None
    if style is None:
        return {}
    return {key: getattr(style, key, None)
            for key in ('line_dash', 'line_width', 'line_color', 'vbar_base',
                        'vbar_up_color', 'vbar_down_color', 'vbar_color_base',
                        'price_line', 'price_label')}


def _per_line(value, name: str, index: int, default=None):
    """`PlotInfo.overlap` / `isplot` 三种写法都支持 ✓

    ``True/False``（全体）· ``{'线名': bool}``（按名）· ``[bool, ...]``（按序）
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, dict):
        return value.get(name, default)
    if isinstance(value, (list, tuple)):
        return value[index] if index < len(value) else default
    return bool(value)


def _iter_styles(raw) -> list[Any]:
    """`BandList` / `SpanList` / 单个对象 / dict → ``[对象, ...]`` ✓"""
    if raw is None:
        return []
    if isinstance(raw, dict):
        return list(raw.values())
    vars_ = getattr(raw, 'vars', None)
    if isinstance(vars_, dict):
        return list(vars_.values())
    if isinstance(raw, (list, tuple, set)):
        return list(raw)
    return [raw]


def _style_of(style, *keys):
    """按多个别名取样式字段（`fill_color` / `line_color` …）✓"""
    for key in keys:
        value = getattr(style, key, None)
        if value not in (None, ''):
            return value
    return None


#: 常见 CSS 命名色（`BandStyle(fill_color='limegreen')` 那种）→ RGB ✓
_NAMED_RGB = {
    'limegreen': (50, 205, 50), 'green': (0, 128, 0), 'lime': (0, 255, 0),
    'steelblue': (70, 130, 180), 'blue': (0, 0, 255), 'navy': (0, 0, 128),
    'red': (255, 0, 0), 'crimson': (220, 20, 60), 'tomato': (255, 99, 71),
    'orange': (255, 165, 0), 'gold': (255, 215, 0), 'yellow': (255, 255, 0),
    'purple': (128, 0, 128), 'violet': (238, 130, 238), 'magenta': (255, 0, 255),
    'teal': (0, 128, 128), 'cyan': (0, 255, 255), 'turquoise': (64, 224, 208),
    'white': (255, 255, 255), 'black': (0, 0, 0), 'gray': (128, 128, 128),
    'grey': (128, 128, 128), 'silver': (192, 192, 192), 'brown': (165, 42, 42),
    'pink': (255, 192, 203), 'khaki': (240, 230, 140), 'olive': (128, 128, 0),
    'indigo': (75, 0, 130), 'salmon': (250, 128, 114),
}


def _named_rgb(text: str):
    """命名色 / 十六进制 → (r, g, b)；认不出 → None ✓"""
    key = str(text or '').strip().lower()
    if not key:
        return None
    if key in _NAMED_RGB:
        return _NAMED_RGB[key]
    if key.startswith('#'):
        raw = key[1:]
        if len(raw) == 3:
            raw = ''.join(char * 2 for char in raw)
        if len(raw) == 6:
            try:
                return (int(raw[0:2], 16), int(raw[2:4], 16),
                        int(raw[4:6], 16))
            except ValueError:
                return None
    if key.startswith(('rgb(', 'rgba(')):
        try:
            body = key[key.index('(') + 1:key.rindex(')')]
            parts = [part.strip() for part in body.split(',') if part.strip()]
            if len(parts) >= 3:
                return tuple(int(round(float(part))) for part in parts[:3])
        except (ValueError, IndexError):
            return None
    try:                                    # matplotlib 兜底（认更多命名色 ✓）
        from matplotlib.colors import to_rgb
        red, green, blue = to_rgb(key)
        return (int(round(red * 255)), int(round(green * 255)),
                int(round(blue * 255)))
    except Exception:                                            # noqa: BLE001
        return None


def _rgba(color: str, alpha: float) -> str:
    """任意颜色 + alpha → `rgba(r,g,b,a)`（LWC 的填充色要带透明度 ✓）

    ★ 以前只认 `#rrggbb` —— `BandStyle(fill_color='limegreen', fill_alpha=0.01)`
      这种**命名色**原样返回（没有 alpha）→ 填充变成**完全不透明**，
      `fill_alpha` 看起来没生效（用户实测 2026-11-19 ✗）。
      现在：命名色 / `rgb()` / `rgba()` / 十六进制都统一转成 `rgba()` ✓
    """
    text = str(color or '').strip()
    try:
        alpha = max(0.0, min(1.0, float(alpha)))
    except (TypeError, ValueError):
        alpha = 0.15
    rgb = _named_rgb(text)
    if rgb:
        return f'rgba({rgb[0]},{rgb[1]},{rgb[2]},{alpha:.3f})'
    return text


def _signal_color(label: str, index: int, colors) -> str:
    """信号线配色：买 / 多 → 绿，卖 / 空 → 红，其它轮转 ✓"""
    name = str(label).lower()
    if any(hint in name for hint in ('long', 'buy', 'bull', 'up')):
        return SIGNAL_BUY_COLOR
    if any(hint in name for hint in ('short', 'sell', 'bear', 'down')):
        return SIGNAL_SELL_COLOR
    return colors[index % len(colors)]


def _is_signal_line(label: str, values: list[float]) -> bool:
    """是不是**信号列**（`long_signal` / `short_signal` / `buy`…）

    两道门槛：名字里有信号提示词 **且** 取值是离散的少数状态
    （1 / -1 / 0、100 / -100、形态编号…）→ 当箭头画 ✓
    """
    name = str(label).lower()
    if not any(hint in name for hint in SIGNAL_HINTS):
        return False
    # 编码列 / 文本标记 / 风控线不是交易信号（否则会和 *_signal 重复画箭头 ✗）
    if any(hint in name for hint in NON_SIGNAL_HINTS):
        return False
    distinct = {round(float(value), 6) for value in values
                if value is not None}
    distinct.discard(0.0)
    if not distinct or len(distinct) > 24:  # noqa: SIM103
        return False
    return True


def signal_is_buy(name: str, value: float,
                  above: Optional[bool] = None) -> bool:  # noqa: UP045
    """信号线方向：long/short 开仓 + exitlong/exitshort 离场都正确 ✓

    * `long_signal` → 向上（买入开多）
    * `short_signal` → 向下（卖出开空）
    * `exitlong_signal` → 向下（卖出平多）
    * `exitshort_signal` → 向上（买入平空）
    """
    if above is not None:
        return not above
    low = str(name or '').lower()
    if 'exit' in low:
        if 'short' in low or 'sell' in low:
            return True
        if 'long' in low or 'buy' in low:
            return False
    if any(word in low for word in ('short', 'sell')):
        return float(value) < 0
    if any(word in low for word in ('long', 'buy')):
        return float(value) > 0
    return float(value) > 0


def _signal_markers(values: list[list[float]], frame,
                    above: Optional[bool] = None,  # noqa: UP045
                    name: str = '',
                    size: Optional[int] = None,  # noqa: UP045
                    glyph: Optional[str] = None,  # noqa: UP045
                    label_size: Optional[int] = None,  # noqa: UP045
                    label_color: Optional[str] = None) -> list[dict[str, Any]]:  # noqa: UP045
    """信号值 → LWC markers

    ``above`` 为 ``None`` 时按取值符号判断（正=下方买 / 负=上方卖）；
    指标用 ``SignalStyle.key`` 声明了位置就以它为准 ✓
    """
    markers: list[dict[str, Any]] = []
    highs: dict[int, float] = {}
    lows: dict[int, float] = {}
    if frame is not None:
        try:
            for stamp, high, low in zip(_stamps(frame),
                                        frame['high'].tolist(),
                                        frame['low'].tolist()):
                highs[int(stamp)] = float(high)
                lows[int(stamp)] = float(low)
        except Exception:                                        # noqa: BLE001
            highs, lows = {}, {}
    for stamp, value in values:
        stamp = int(stamp)
        if not value or value != value:          # 0 / NaN = 没有信号 ✓
            continue
        # ★ 方向优先看**信号名**：`short_signal` 的值也是 +1，
        #   只按正负判断会把空头画成向上箭头 ✗
        buy = signal_is_buy(name, value, above)
        price = lows.get(stamp) if buy else highs.get(stamp)
        markers.append({
            'time': stamp,
            'position': 'belowBar' if buy else 'aboveBar',
            'shape': 'arrowUp' if buy else 'arrowDown',
            'color': SIGNAL_BUY_COLOR if buy else SIGNAL_SELL_COLOR,
            'text': 'B' if buy else 'S',
            'price': price,
            'buy': buy,
            'size': size,          # `SignalStyle(size=8)` ✓
            # 自定义序列的 glyph：`arrow_up` / `triangle` / `inverted_triangle`…
            'glyph': (str(glyph).strip() if glyph else
                      ('arrow_up' if buy else 'arrow_down')),
            'textSize': label_size,
            'textColor': label_color,
        })
    return markers


def _candle_item(columns, matrix, stamps, item, plotinfo, key, np):
    """四列 OHLC → 蜡烛型指标（`candlestyle` 配色 ✓）

    `btplot`/bokeh 一直支持"蜡烛型指标"（如 Heikin-Ashi、CDV），desk 之前
    **没有渲染** → 加了指标却一根线都不画（用户实测 ✗）。这里把
    `open/high/low/close` 四列转成前端能画的 `kind='candles'`。

    判定：列名（不区分大小写、去掉前缀）同时含 open/high/low/close ✓
    """
    try:
        names = [str(column).strip().lower() for column in columns]
    except Exception:                                            # noqa: BLE001
        return None
    index: dict[str, int] = {}
    for position, name in enumerate(names):
        short = name.split('.')[-1].split('_')[-1]
        for want in ('open', 'high', 'low', 'close'):
            if want in index:
                continue
            if short == want or name == want or name.endswith('.' + want):
                index[want] = position
    if len(index) < 4:
        return None
    style = getattr(plotinfo, 'candlestyle', None)
    bull = str(getattr(style, 'bull', '') or '') or '#26a69a'
    bear = str(getattr(style, 'bear', '') or '') or '#ef5350'
    rows = matrix.shape[0]
    offset = max(0, len(stamps) - rows)
    data: list[list] = []
    for row in range(rows):
        position = offset + row
        if position >= len(stamps):
            break
        try:
            o = float(matrix[row][index['open']])
            h = float(matrix[row][index['high']])
            lo = float(matrix[row][index['low']])
            c = float(matrix[row][index['close']])
        except (TypeError, ValueError, IndexError):
            continue
        if o != o or c != c:                     # NaN
            continue
        data.append([stamps[position], [o, h, lo, c]])
    if not data:
        return None
    return {
        'key': f'{key}:candles',
        'label': str(item.get('name') or key),
        'kind': 'candles',
        'overlay': bool(item.get('overlap')),
        # ⚠ 叠加主图时 `pane` 必须和其它主图指标一致（空/同名都行，
        #   前端按 `overlay → paneIndex 0` 处理 ✓）
        'pane': '' if item.get('overlap') else str(item.get('name') or key),
        'color': _norm_color(bull),
        'upColor': _norm_color(bull),
        'downColor': _norm_color(bear),
        'priceLine': False,
        'priceLabel': False,
        'legend': True,
        'source': key,
        'data': data,               # [time, [open, high, low, close]] ✓
    }


def _norm_color(value):
    """颜色规范化：`rgba(r,g,b,100)`（minibt 的 0~255 alpha）→ 0~1 ✓

    Lightweight Charts 把 `rgba()` 的第 4 个参数当 **0~1** 用，直接下发
    `100` 会被夹成实色 → 用户设的半透明涨跌色（`Colors.bull_color` 等）
    看起来和主题默认色一样（“颜色没生效”✗）。
    """
    if value is None or value == '':
        return None
    try:
        from pylightcharts.colors import normalize_color
        return normalize_color(str(getattr(value, 'value', value)))
    except Exception:                                            # noqa: BLE001
        return str(getattr(value, 'value', value))


#: VP 横条的"满量程"按多少根 K 线宽算（`profile_frac × 它` = 最长那档 ✓）
VP_SPAN_BARS = 60
#: VP 档数上限（参考 Talyx `MAX_VOLUME_PROFILE_BINS = 500`）✓
MAX_VP_BINS = 500


def _cap_vp_matrix(matrix, limit: int = MAX_VP_BINS):
    """档数超过上限时把相邻档合并（保持总成交量 / 价格区间）✓"""
    try:
        cols = int(matrix.shape[1])
    except Exception:                                            # noqa: BLE001
        return matrix, 0
    if limit <= 0 or cols <= limit:
        return matrix, cols
    try:
        import numpy as _np
        rows = int(matrix.shape[0])
        out = _np.zeros((rows, limit), dtype=float)
        index = _np.arange(cols)
        bucket = _np.clip((index * limit) // cols, 0, limit - 1)
        for col in range(limit):
            mask = bucket == col
            if mask.any():
                out[:, col] = matrix[:, mask].sum(axis=1)
        return out, limit
    except Exception:                                            # noqa: BLE001
        return matrix, cols


def _vp_item(columns, matrix, stamps, frame, item, plotinfo, key, np,
             result_params=None, axis_values=None, mixed=False):
    """成交量分布（Volume Profile）→ `shapeRows` 里的**横向矩形条** ✓

    minibt 的约定（`RollingVolumeProfile` / `VPStyle`）：

    * 指标输出 ``(K 线根数, 档数)`` 的矩阵，列 = 等宽价格档；
    * 第 i 行的价格区间 = ``[min(low[i-price_bars+1:i+1]), max(high[...])]``，
      第 j 档中心 = ``lo + (j + 0.5) * (hi - lo) / N``；
    * 位置固定在**可视最右端**（这里画在**最后一根 K 线**上），向左生长。

    配色/尺寸全部取 `vpstyle`（`bar_color` / `poc_color` / `fill_alpha` /
    `bin_ratio` / `profile_frac` / `line_color` / `line_width`）✓
    """
    try:
        names = [str(column).strip().lower() for column in columns]
    except Exception:                                            # noqa: BLE001
        return None
    category = str(getattr(plotinfo, 'category', '') or '').strip().lower()
    looks_vp = category == 'vp' or (
        names and all(name.startswith('vp') for name in names[:3]))
    if not looks_vp or matrix.shape[1] < 2:
        return None
    matrix, _capped = _cap_vp_matrix(matrix, MAX_VP_BINS)
    if int(matrix.shape[1]) < 2:
        return None
    bins = int(matrix.shape[1])
    if not len(stamps):
        return None
    try:
        from ..utils import vp_style_values
        style = vp_style_values(getattr(plotinfo, 'vpstyle', None))
    except Exception:                                            # noqa: BLE001
        style = {'bar_color': '#3498db', 'poc_color': '#f39c12',
                 'highlight_poc': True, 'fill_alpha': 0.6,
                 'line_color': 'white', 'line_width': 0.4,
                 'profile_frac': 0.30, 'bin_ratio': 0.88,
                 'price_bars': None}
    # ★ 档区窗口必须和**指标自己**用的一致（`RollingVolumeProfile` 默认
    #   `price_bars=500`）。这里以前 `or 120` → 矩阵按 500 根分档、绘图却按
    #   120 根还原档位价格 → 分布被压扁、整体挤在价格区间下半部分 ✗
    #   （用户实测 2026-11-03：VP 柱体跑到了十字线下方）
    # ★ 优先级：`VPStyle.price_bars` 显式配置 → 指标自身 `params.price_bars`
    #   （`StyleZoo_VP` 默认 120）→ 500（RollingVolumeProfile 默认）。
    #   以前只看 VPStyle / 500 → StyleZoo_VP 的矩阵按 120 根分档、绘图按
    #   500 根还原档位价格 → 分布被压扁/错位（用户 2026-12-28 实测 ✗）。
    price_bars = style.get('price_bars')
    if not price_bars:
        try:
            params_map = result_params
            if params_map is not None:
                price_bars = params_map.get('price_bars')
        except Exception:                                        # noqa: BLE001
            price_bars = None
    price_bars = price_bars or 500
    try:
        price_bars = int(price_bars)
    except (TypeError, ValueError):
        price_bars = 500
    rows = int(matrix.shape[0])
    row = rows - 1                      # 最后一根（`shapeRows` 用它 ✓）
    lo_arr: list[float] = []
    hi_arr: list[float] = []
    try:
        import numpy as _np
        if axis_values is not None:
            # ★ 自定义纵轴（如 MACD 柱体 VP）：档区取该列最近 price_bars 根
            #   的 min/max，而不是 K 线的 low/high 价格区间 ✓
            axis = _np.asarray(axis_values, dtype=float)
            if axis.ndim != 1 or not len(axis):
                return None
            offset = max(0, len(axis) - rows)
            roll = 0 if (price_bars <= 0 or price_bars >= len(axis)) else price_bars
            for index in range(rows):
                position = offset + index
                start = 0 if not roll else max(0, position - roll + 1)
                window = axis[start:position + 1]
                window = window[_np.isfinite(window)]
                if not len(window):
                    lo_arr.append(float('nan'))
                    hi_arr.append(float('nan'))
                    continue
                lo_arr.append(float(window.min()))
                hi_arr.append(float(window.max()))
        else:
            lows = frame['low'].to_numpy(dtype=float)
            highs = frame['high'].to_numpy(dtype=float)
            if not len(lows):
                return None
            # `frame` 可能比矩阵短（只取末尾一段）→ 按末尾对齐 ✓
            offset = max(0, len(lows) - rows)
            roll = 0 if (price_bars <= 0 or price_bars >= len(lows)) else price_bars
            for index in range(rows):
                position = offset + index
                start = 0 if not roll else max(0, position - roll + 1)
                lo_arr.append(float(_np.nanmin(lows[start:position + 1])))
                hi_arr.append(float(_np.nanmax(highs[start:position + 1])))
    except Exception:                                            # noqa: BLE001
        return None
    lo = lo_arr[-1] if lo_arr else None
    hi = hi_arr[-1] if hi_arr else None
    if lo is None or hi is None or not (hi > lo):
        return None
    try:
        values = [float(value) for value in matrix[row]]
    except Exception:                                            # noqa: BLE001
        return None
    peak = max(values) if values else 0.0
    if peak <= 0:
        return None
    p_uniform = (hi - lo) / bins
    bar_color = str(style.get('bar_color') or '#3498db')
    poc_color = str(style.get('poc_color') or '#f39c12')
    alpha = float(style.get('fill_alpha') or 0.6)
    border = style.get('line_color')
    border_width = float(style.get('line_width') or 0.4)
    frac = float(style.get('profile_frac') or 0.30)
    bin_ratio = float(style.get('bin_ratio') or 0.88)

    _NAMED = {
        'skyblue': (135, 206, 235), 'orange': (255, 165, 0),
        'lime': (0, 255, 0), 'tomato': (255, 99, 71),
        'white': (255, 255, 255), 'red': (255, 0, 0),
        'green': (0, 128, 0), 'blue': (0, 0, 255),
        'gold': (255, 215, 0), 'steelblue': (70, 130, 180),
        'gray': (128, 128, 128), 'grey': (128, 128, 128),
    }

    def _rgba(color: str) -> str:
        text = str(color or '').strip()
        named = _NAMED.get(text.lower())
        if named:
            return f'rgba({named[0]}, {named[1]}, {named[2]}, {alpha:.2f})'
        if text.startswith('#') and len(text) == 7:
            try:
                r = int(text[1:3], 16)
                g = int(text[3:5], 16)
                b = int(text[5:7], 16)
                return f'rgba({r}, {g}, {b}, {alpha:.2f})'
            except ValueError:
                return text
        return text

    peak_index = values.index(peak)
    shapes: list[dict[str, Any]] = []
    for index, value in enumerate(values):
        if value <= 0:
            continue
        center = lo + (index + 0.5) * p_uniform
        half = p_uniform * bin_ratio / 2.0
        # 宽度：`profile_frac` × **固定可视跨度（约 60 根）** × 量占比
        # （以前按档数算出来只有 0.1 根宽 → 看着像小刻度 ✗）
        width = max(1.5, frac * float(VP_SPAN_BARS) * (value / peak))
        color = (_rgba(poc_color)
                 if style.get('highlight_poc', True) and index == peak_index
                 else _rgba(bar_color))
        shape = {'type': 'rect', 'from': center - half, 'to': center + half,
                 'left': -width, 'right': 0.0, 'fillColor': color}
        if border and border_width:
            shape['borderColor'] = str(border)
            shape['borderWidth'] = max(0.1, border_width)
        shapes.append(shape)
    if not shapes:
        return None
    # ★ 整张矩阵 + 每根的滚动档区（`[lo, hi]`）一起下发：
    #   前端要画"**鼠标所在那根**的分布"（minibt `_vp_interactive` 同款 ✓），
    #   只发最后一行是做不到的 ✗
    _lo_arr, _hi_arr = lo_arr, hi_arr
    vp_overlay = bool(_per_line(
        getattr(plotinfo, 'overlap', None),
        names[0] if names else 'vp0', 0, bool(item.get('overlap'))))
    pane_name = str(item.get('name') or key)
    base_label = str(item.get('name') or key)
    return {
        'key': f'{key}:vp',
        'label': f'{base_label}.vp' if mixed else base_label,
        'kind': 'vp',            # ★ 前端特殊处理：贴**可视范围右边缘** ✓
        'overlay': vp_overlay,         # True = 叠主图；False = 叠同指标副图 ✓
        'pane': '' if vp_overlay else pane_name,
        'source': key,
        'color': bar_color,
        'data': [],
        'markers': [],
        'shapeRows': [{'time': int(stamps[-1]), 'value': float(lo + (hi - lo) / 2),
                       'shapes': shapes}],
        # ★ VP 自绘层（前端 canvas，贴右边缘 + 鼠标跟随 ✓）
        'vpMatrix': [[float(v) for v in row] for row in matrix.tolist()],
        # ★ 每行对应的时间（鼠标按时间定位行，跨"无限历史"也不会错位 ✓）
        'vpTimes': [int(value) for value in stamps[-int(matrix.shape[0]):]],
        'vpLo': [float(v) for v in _lo_arr],
        'vpHi': [float(v) for v in _hi_arr],
        'vpStyle': dict(style),
        'vpBars': int(price_bars),
    }


def _signal_shape_rows(markers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """LWC 原生 marker → **自定义序列**的数据行（`minibt.markers.Markers` ✓）

    输出 ``[{time, value, shapes: [{type:'marker', marker:'triangle', …}]}]``，
    和回测图 `apply_signals` 用的格式一致 —— 缩放跟手、回放能截断 ✓
    """
    try:
        from ..markers import Markers
    except Exception:                                            # noqa: BLE001
        return []
    payload = []
    for marker in markers or []:
        price = marker.get('price')
        if price is None:
            continue
        payload.append({
            'time': marker.get('time'),
            'price': price,
            'up': bool(marker.get('buy', True)),
            'color': marker.get('color'),
            'text': marker.get('text') or '',
            # `SignalStyle(size=…)` ✓
            'size': int(marker.get('size') or 0),
            'shape': marker.get('glyph'),              # `SignalStyle.marker` ✓
            'textSize': marker.get('textSize'),        # `set_label("B", 14)` ✓
            'textColor': marker.get('textColor'),
        })
    return Markers.series(payload)


def raw(frame, key: str,
        params: Optional[dict[str, Any]] = None):  # noqa: UP045
    """按目录 key 算**原始**指标结果（`IndSeries` / `IndFrame` / DataFrame）

    和 :func:`compute` 走同一套入口（`kline.<库>.<名字>()` 优先，保留
    `PlotInfo`），但**不转成图表 items** —— 策略实验室要拿数值序列做因子 ✓

    Args:
        frame: K 线 DataFrame（需含 ``datetime`` / OHLCV；直接传
            ``load_frame`` 的结果也可以，会自动把索引还原成列）
        key: 目录 key（``pta_rsi`` / ``tqta_BOLL`` …）
        params: 指标参数（缺省 → 目录默认值）

    Returns:
        原始指标对象；key 不存在 / 数据不足时返回 ``None``。
    """
    if frame is None or len(frame) == 0 or not key:
        return None
    item = entry(key)
    if item is None:
        return None
    data = frame
    if 'datetime' not in getattr(data, 'columns', ()):
        try:
            index_name = str(getattr(data.index, 'name', '') or '')
            data = data.reset_index()
            if index_name and index_name in data.columns:
                pass
            elif 'index' in data.columns:
                data = data.rename(columns={'index': 'datetime'})
        except Exception:                                        # noqa: BLE001
            return None
    values = _coerce_params(item, params)
    try:
        if str(key).startswith(TRADINGVIEW_PREFIX):
            kline = _kline_of(data)
            if kline is None:
                return None
            return _tv_class(key)(kline, **values)
        CoreIndicators = core_indicators()
        core = CoreIndicators(data)
        calculator = getattr(core, 'indicators', core)
        kline = _kline_of(data)
        for call in (_plotinfo_calls(kline, key, values),
                     _plain_calls(calculator, key, values)):
            for function in call:
                try:
                    result = function()
                except Exception:                                # noqa: BLE001
                    result = None
                if result is not None:
                    return result
    except Exception:                                            # noqa: BLE001
        return None
    return None


def _to_items(key: str, item: dict, result, stamps: list[int], np,
              limit: int, frame=None, plotinfo=None) -> list[dict[str, Any]]:
    """Series / DataFrame / ndarray → 若干条线（**按 `PlotInfo` 出样式** ✓）

    `PlotInfo` 决定的东西（和 miniqt 看盘窗口完全一致）：

    * ``overlap``：``True`` → **主图叠加**（画在 K 线上）/ ``False`` → 副图；
      也支持 ``{'线名': bool}`` → 同一指标**有的线在主图、有的在副图** ✓
    * ``isplot``：``False`` 的列**不画**（只是数据列）✓
    * ``linestyle[name]``：颜色 / 线宽 / ``line_dash``
      （``vbar`` → **柱状**，也带 `vbar_base` / 涨跌色）✓
    * ``bandstyle``：两条线之间**填充**（`kind: 'band'`）✓
    * ``signalstyle``：信号线 → **买卖箭头** ✓
    * ``tablestyle``：指标自带统计表（`kind: 'table'`）✓
    """
    colors = ('#f6c343', '#2196f3', '#e91e63', '#26a69a', '#9c27b0',
              '#ff9800', '#00bcd4', '#8bc34a')
    columns: list[str] = []
    matrix = None
    if hasattr(result, 'columns'):                     # DataFrame
        columns = [str(column) for column in result.columns]
        matrix = result.to_numpy()
    elif isinstance(result, np.ndarray):
        matrix = result if result.ndim == 2 else result.reshape(-1, 1)
    elif hasattr(result, 'to_numpy'):                  # Series
        matrix = result.to_numpy().reshape(-1, 1)
    else:
        return []
    if matrix is None or not len(matrix):
        return []
    lines = [str(name) for name in (getattr(plotinfo, 'lines', None) or [])]
    # ★ **蜡烛型指标**：四列 open/high/low/close → 一条 `kind='candles'`
    #   （配色取 `candlestyle.bull / bear`，没配就跟随主题 ✓）
    candle = _candle_item(columns, matrix, stamps, item, plotinfo, key, np)
    if candle is not None:
        return [candle]
    # ★ **成交量分布**（`category='vp'` / `vp0..vpN` 列）→ 横向直方图。
    #   带其它指标列（如 MACD 的 dif/dea/hist + vp0..vpN）时拆开：
    #   普通列照常出线/柱，VP 列额外生成一个 `kind='vp'` 项（可叠在副图）。
    vp_item = None
    vp_indices: set[int] = set()
    lower_cols = [str(col).strip().lower() for col in columns]
    vp_cols = [idx for idx, name in enumerate(lower_cols)
               if name.startswith('vp')]
    if (not vp_cols and columns
            and str(getattr(plotinfo, 'category', '') or '').strip().lower() == 'vp'):
        vp_cols = list(range(matrix.shape[1]))
    if len(vp_cols) >= 2:
        vp_set = set(vp_cols)
        non_vp_cols = [i for i in range(matrix.shape[1]) if i not in vp_set]
        vp_indices = vp_set
        axis_values = None
        try:
            from ..utils import vp_style_values
            probe_style = vp_style_values(getattr(plotinfo, 'vpstyle', None))
            axis_name = str(probe_style.get('axis_column') or '').strip().lower()
            if axis_name:
                for col_index, col_name in enumerate(lower_cols):
                    if col_name == axis_name:
                        axis_values = matrix[:, col_index]
                        break
        except Exception:                                        # noqa: BLE001
            axis_values = None
        vp_columns = [columns[i] for i in vp_cols] if columns else []
        vp = _vp_item(vp_columns, matrix[:, vp_cols], stamps, frame, item,
                      plotinfo, key, np,
                      result_params=getattr(result, 'params', None),
                      axis_values=axis_values, mixed=bool(non_vp_cols))
        if vp is not None:
            vp_item = vp
            if not non_vp_cols:
                return [vp]
        elif not non_vp_cols:
            return []
    pane_name = str(item.get('name') or key)
    rows = matrix.shape[0]
    offset = max(0, len(stamps) - rows)                # 尾部对齐 ✓
    out: list[dict[str, Any]] = []
    series_by_name: dict[str, list[list]] = {}
    column_indices = [i for i in range(matrix.shape[1])
                      if i not in vp_indices]
    # `isplot=False` 的列是**纯数据列**、不画 ✓；但有的指标（AutoChartPatterns
    # 这类只在 `signalstyle` 里画图形的）**所有列**都是 False —— 那时一根线都
    # 不画等于「点了没反应」✗，所以全 False 时退回「都画」✓
    plot_flags = []
    for index in range(matrix.shape[1]):
        label = columns[index] if index < len(columns) else item['name']
        style_name = label if label in lines else (
            lines[index] if index < len(lines) else label)
        plot_flags.append(_per_line(getattr(plotinfo, 'isplot', None),
                                    style_name, index, True) is not False)
    if column_indices and not any(plot_flags[i] for i in column_indices):
        for index in column_indices:
            plot_flags[index] = True
    for index in column_indices:
        label = columns[index] if index < len(columns) else item['name']
        # `PlotInfo` 的线名和列名可能差一个 `_` 前缀（`line_filed` = `_xxx` ✓）
        style_name = label if label in lines else (
            lines[index] if index < len(lines) else label)
        # ★ `isplot=False` 的**信号列**仍然要处理：它们是箭头载体，
        #   不是普通折线（ScalpingPullBackTool 的 long_signal/short_signal ✓）。
        #   以前这里先 continue，导致 `signalstyle` 完全失效 ✗。
        series: list[list] = []
        for row in range(rows):
            try:
                number = float(matrix[row][index])
            except (TypeError, ValueError, IndexError):
                number = None
            position = offset + row
            if position >= len(stamps):
                break
            # ★ NaN 也要保留成空白点：LWC 只有看到 `{time}` 才断线；
            #   直接丢掉会让缺口两边连起来（Chandelier_Exit 等指标 ✗）
            if number is None or number != number:
                series.append([stamps[position], None])
                continue
            series.append([stamps[position], number])
        if not series:
            continue
        name = f'{item["name"]}.{label}' if len(columns) > 1 else item['name']
        style = _line_style(
            plotinfo, style_name) if plotinfo is not None else {}
        dash = str(style.get('line_dash') or '').strip().lower()
        color = style.get('line_color') or _signal_color(label, index, colors)
        width = style.get('line_width')
        overlay = _per_line(getattr(plotinfo, 'overlap', None), style_name,
                            index, bool(item.get('overlap')))
        trimmed = series[-int(limit):]
        series_by_name[style_name] = trimmed
        base = {
            'key': f'{key}:{label}',
            'label': name,
            'overlay': bool(overlay),
            # ★ 主图叠加 → pane 必须为空（前端按 `overlay → paneIndex 0`）；
            #   副图 → 同一指标的线共用一个 pane ✓
            'pane': '' if overlay else pane_name,
            'color': color,
            'lineWidth': max(1, int(round(float(width or 1.3)))),  # noqa: RUF046
            'lineStyle': DASH_STYLE.get(dash, 0),
            'seriesName': style_name,
            # `LineStyle.price_line/price_label`：右侧价格线 / 价格标签 ✓
            'priceLine': bool(style.get('price_line', True)),
            'priceLabel': bool(style.get('price_label', True)),
            # `PlotInfo.legend`：False 时不生成图例行（线照样画 ✓）
            'legend': _per_line(getattr(plotinfo, 'legend', None),
                                style_name, index, True) is not False,
            # ★ 删菜单按「指标」分组（一个指标可能有好几条线 ✓）
            'source': key,
        }
        # ---- 信号列：`SignalStyle` 指到的线 → 买卖箭头 ✓
        declared = _signal_style_of(plotinfo, style_name)
        heuristic = _is_signal_line(label, [value for _, value in trimmed])
        if declared or heuristic:
            markers = _signal_markers(trimmed, frame,
                                      declared.get('above'), str(label),
                                      declared.get('size'),
                                      declared.get('marker'),
                                      declared.get('label_size'),
                                      declared.get('label_color'))
            texts = _signal_texts_of(
                plotinfo, style_name, rows, offset, stamps)
            fixed = declared.get('text') or ''
            for marker in markers:
                marker['shape'] = declared.get('shape') or marker['shape']
                marker['color'] = declared.get('color') or marker['color']
                # 逐点文字 > `SignalStyle.label` 固定文字 > 默认 B/S ✓
                marker['text'] = (texts.get(int(marker['time']))
                                  or fixed or marker.get('text') or '')
            # ★ 信号列**永远**只当箭头：`SignalStyle` 声明了就算一条信号都没有
            #   也不画线（以前没有箭头时会退化成一条 0/1 的平线 ✗）
            # ★ 用**自定义序列**画（`kind='shapes'`）而不是 LWC 原生 marker：
            #   原生 marker 不计入缩放、回放截不掉（用户实测 ✗）
            # 自定义序列的数据行（前端支持 `kind='shapes'` 后直接切过去 ✓）
            # ⚠ 变量别叫 `rows`：上面 `rows = matrix.shape[0]` 是循环上界 ✗
            shape_rows = _signal_shape_rows(markers)
            out.append({**base, 'kind': 'marker', 'overlay': True,
                        'pane': 'main',        # 箭头永远在主图 ✓
                        'markers': markers,    # 原生 marker（当前前端用）
                        'shapeRows': shape_rows,   # 自定义序列行（前端切 shapes 用 ✓）
                        'data': []})
            continue
        if not plot_flags[index]:
            continue                                   # 普通数据列 → 不画 ✓
        # ---- `line_dash='vbar'` → 柱状（MACD 柱 / 成交量 ✓）
        if dash in ('vbar', 'bar', 'histogram', 'column'):
            hist = dict(base)
            hist['kind'] = 'hist'
            hist['base'] = _num_or(style.get('vbar_base'), 0.0)
            # 没配涨跌色（或只配了调色板默认的半透明色）→ 留空，
            # 前端按主题的**K 线涨跌色**上色 ✓
            # （默认柱体：`vbar_base` 以上上涨色、以下下跌色，base 默认 0）
            hist['upColor'] = _vbar_color(style.get('vbar_up_color'))
            hist['downColor'] = _vbar_color(style.get('vbar_down_color'))
            hist['data'] = trimmed
            out.append(hist)
            continue
        out.append({**base, 'kind': 'line', 'data': trimmed})
    # VP 项放在普通线后面（同一指标的线 + 副图 VP 可以同时存在 ✓）
    if vp_item is not None:
        out.append(vp_item)
    # ---- `bandstyle`：两条线之间填充 ✓
    for band in _iter_styles(getattr(plotinfo, 'bandstyle', None)):
        lower = str(_style_of(band, 'lower', 'lower_line') or '')
        upper = str(_style_of(band, 'upper', 'upper_line') or '')
        if not lower or not upper:
            continue
        if not series_by_name.get(lower) or not series_by_name.get(upper):
            continue                              # 两端都画出来才填 ✓
        try:
            alpha = float(_style_of(band, 'fill_alpha', 'alpha') or 0.15)
        except (TypeError, ValueError):
            alpha = 0.15
        band_overlay = bool(_per_line(
            getattr(plotinfo, 'overlap', None), upper, 0, True))
        out.append({
            'key': f'{key}:band:{lower}:{upper}',
            'label': f'{item["name"]} 色带',
            'kind': 'band',
            'overlay': band_overlay,
            'pane': '' if band_overlay else pane_name,
            'color': _rgba(_style_of(band, 'fill_color', 'color') or '#4682B4',
                           alpha),
            'lowerKey': f'{key}:{_column_of(columns, lower)}',
            'upperKey': f'{key}:{_column_of(columns, upper)}',
            'data': [],
        })
    # ---- `spanstyle`：水平参考线（0 / 30 / 70 这种 ✓）
    spans = _spans_of(plotinfo)
    if spans:
        overlay = _per_line(getattr(plotinfo, 'overlap', None), '', 0,
                            bool(item.get('overlap')))
        out.append({
            'key': f'{key}:span',
            'label': f'{item["name"]} 参考线',
            'kind': 'span',
            'overlay': bool(overlay),
            'pane': '' if overlay else pane_name,
            'color': spans[0].get('color') or '',
            'source': key,
            'spans': spans,
            'data': [],
        })
    # ---- `watermark`：图表大水印 ✓
    mark = getattr(plotinfo, 'watermark', None)
    text = str(getattr(mark, 'text', '') or '').strip() if mark else ''
    if text:
        out.append({
            'key': f'{key}:watermark',
            'label': text,
            'kind': 'watermark',
            'overlay': True,
            'pane': '',
            'color': '',
            'fontSize': int(_num_or(getattr(mark, 'font_size', 44), 44)),
            'source': key,
            'data': [],
        })
    # ---- `tablestyle`：指标自带统计表 ✓
    table = _table_of(plotinfo, item, key)
    if table:
        out.append(table)
    return out


def _spans_of(plotinfo) -> list[dict[str, Any]]:
    """`PlotInfo.spanstyle` → 水平参考线（`kind: 'span'`）✓

    每个 `SpanStyle` 的 ``location`` 是**数值**（价格 / 振荡值），
    不是 K 线时间 → 图表侧用 LWC 的 `createPriceLine` 画一条横线 ✓
    """
    out: list[dict[str, Any]] = []
    for style in _iter_styles(getattr(plotinfo, 'spanstyle', None)):
        try:
            location = float(_style_of(style, 'location', 'value'))
        except (TypeError, ValueError):
            continue
        if location != location:                     # NaN → 跳过 ✓ # noqa: PLR0124
            continue
        dash = str(_style_of(style, 'line_dash', 'lineStyle')
                   or '').strip().lower()
        try:
            width = float(_style_of(style, 'line_width', 'width') or 1)
        except (TypeError, ValueError):
            width = 1.0
        out.append({
            'price': location,
            'color': str(_style_of(style, 'line_color', 'color')
                         or '#666666'),
            'lineStyle': DASH_STYLE.get(dash, 2),
            'lineWidth': max(1, min(4, int(round(width)))),  # noqa: RUF046
        })
    return out


#: minibt 调色板里的**默认涨 / 跌色**（`minibt.constant.Colors.bull_color` /
#: `bear_color`）—— alpha 100/255 ≈ 0.39 的**半透明**色。
#:
#: 库里几乎所有指标都拿它们当柱体默认色（`pandas_ta.py` 的 macd、
#: `tradingview.py` 的 MACD / AO / …），结果 desk 的柱体又暗又偏色，看着
#: 和主图**成交量**一个样 ✗。
#: 用户 2026-11-03 要求：所有**默认**柱体 → `vbar_base` 以上用 K 线**上涨**色、
#: 以下用**下跌**色（`vbar_base` 默认 0，用户设了就按用户的），
#: **除非用户自己指定了颜色**。→ 命中这两个调色板值的**一律当"没设置"**，
#: 由前端取主题的 K 线涨跌色（不透明、和蜡烛一致 ✓）。
_PALETTE_DEFAULT_COLORS = {
    'rgba(39,157,130,100)', 'rgba(39,157,130,0.392)', '#279d82',     # bull
    'rgba(200,97,100,100)', 'rgba(200,97,100,0.392)', '#c86164',      # bear
}


def is_palette_default_vbar(value) -> bool:
    """这个颜色是不是**调色板默认的涨 / 跌色**（＝"用户没设置"）✓"""
    text = _norm_color(value)
    if not text:
        return True
    return str(text).replace(' ', '').lower() in _PALETTE_DEFAULT_COLORS


def _vbar_color(value):
    """柱体涨跌色：调色板**默认色**当作"没设置"（→ 主题 K 线涨跌色 ✓）

    - `None` / 空 → `None`（前端用主题涨跌色）
    - `Colors.bull_color` / `Colors.bear_color`（半透明默认值）→ `None`
    - 其它（用户 `vbar_up_color='#ff0000'` / `Colors.red` …）→ 原样返回 ✓
    """
    text = _norm_color(value)
    if not text:
        return None
    key = str(text).replace(' ', '').lower()
    if key in _PALETTE_DEFAULT_COLORS:
        return None
    return text


def _num_or(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _column_of(columns: list[str], style_name: str) -> str:
    """`PlotInfo` 的线名 → 实际列名（列名可能是 `_xxx` ✓）"""
    if style_name in columns:
        return style_name
    for column in columns:
        if column.lstrip('_') == style_name.lstrip('_'):
            return column
    return style_name


def _signal_texts_of(plotinfo, name: str, rows: int,
                     offset: int, stamps: list[int]) -> dict[int, str]:
    """`PlotInfo.signal_texts[name]` → `{时间戳: 文本}`（逐点信号文字 ✓）

    minibt 里它是**和 K 线等长**的 object 数组，没文字的位置是 NaN；
    这里按行位置换算成时间戳，图表侧直接挂到箭头 `text` 上 ✓
    """
    raw = getattr(plotinfo, 'signal_texts', None)
    if not raw:
        return {}
    try:
        column = raw.get(name) if hasattr(raw, 'get') else raw[name]
    except Exception:                                            # noqa: BLE001
        return {}
    if column is None:
        return {}
    try:
        values = list(column)
    except TypeError:
        return {}
    out: dict[int, str] = {}
    for row in range(min(rows, len(values))):
        value = values[row]
        if value is None:
            continue
        try:
            if isinstance(value, float) and value != value:       # NaN # noqa: PLR0124
                continue
        except Exception:                                        # noqa: BLE001
            ...
        text = str(value).strip()
        if not text or text.lower() == 'nan':
            continue
        position = offset + row
        if 0 <= position < len(stamps):
            out[int(stamps[position])] = text
    return out


def _signal_text(value) -> Optional[str]:  # noqa: UP045
    """`set_label("B")` 可能是 `SignalLabel(text='B')` → 取 `.text` ✓"""
    if value is None:
        return None
    text = str(getattr(value, 'text', value) or '').strip()
    return text or None


def _signal_glyph(marker) -> str:
    """`SignalStyle.marker` → 自定义序列的 glyph

    ⚠ `Markers.triangle` / `inverted_triangle` 在**信号**里一直是箭头
    （和 LWC 原生 `arrowUp` / `arrowDown` 同观感），所以这里映射成箭头；
    `Markers` 本身的三角形语义不变（散点图仍可用 triangle ✓）
    """
    text = str(marker or '').strip()
    return {'triangle': 'arrow_up', 'triangle_dot': 'arrow_up',
            'inverted_triangle': 'arrow_down',
            'arrowup': 'arrow_up', 'arrowdown': 'arrow_down',
            'arrow_up': 'arrow_up', 'arrow_down': 'arrow_down',
            }.get(text, text or 'arrow_up')


def _signal_style_of(plotinfo, name: str) -> dict[str, Any]:
    """`PlotInfo.signalstyle[name]` → `{color, shape, size}` ✓"""
    styles = getattr(plotinfo, 'signalstyle', None) or {}
    try:
        style = styles.get(name)
    except Exception:                                            # noqa: BLE001
        style = None
    if style is None or getattr(style, 'show', True) is False:
        return {}
    marker = str(getattr(style, 'marker', '') or '').strip().lower()
    # `SignalStyle.key`：'low' = 画在下方（买）/ 'high' = 画在上方（卖）✓
    key_name = str(getattr(style, 'key', '') or '').strip().lower()
    label = getattr(style, 'label', None)
    label_text = getattr(label, 'text', None) or (
        label if isinstance(label, str) else None)
    return {
        'color': getattr(style, 'color', None),
        'shape': MARKER_SHAPE.get(marker),
        # 默认按引擎取（pylightcharts 8 / bokeh 12）✓
        'size': (style.resolved_size('pylightcharts')
                 if hasattr(style, 'resolved_size')
                 else getattr(style, 'size', None)),
        'marker': _signal_glyph(getattr(style, 'marker', '')),
        'above': True if key_name == 'high' else (
            False if key_name == 'low' else None),
        'text': _signal_text(label_text),
        # set_label("B", 14)
        'label_size': getattr(label_text, 'size', None),
        'label_color': getattr(label_text, 'color', None),
    }


#: 动态表格钩子（`table_rows(index=None)`）—— `compute()` 时登记，
#: `table_row_at` 命令按 key 取出来按**鼠标所在行**重算 ✓
TABLE_HOOKS: dict[str, Any] = {}


def table_rows_at(key: str, index: Optional[int]) -> list[list[str]]:  # noqa: UP045
    """按行号取动态表格（`index=None` → 最后一根，与实时一致 ✓）"""
    hook = TABLE_HOOKS.get(key)
    if not callable(hook):
        return []
    try:
        dynamic = hook(index=index) or [
        ] if index is not None else hook() or []
    except Exception:                                            # noqa: BLE001
        try:
            dynamic = hook() or []
        except Exception:                                        # noqa: BLE001
            return []
    rows: list[list[str]] = []
    for row in dynamic:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            rows.append([str(row[0]), str(row[1])])
        elif isinstance(row, dict):
            rows.append([str(row.get('label') or row.get('name') or ''),
                         str(row.get('value', ''))])
    return rows


def _table_of(plotinfo, item: dict, key: str) -> Optional[dict[str, Any]]:  # noqa: UP045
    """`PlotInfo.tablestyle` → 前端可以画的表格（`kind: 'table'` ✓）"""
    style = getattr(plotinfo, 'tablestyle', None)
    if style is None or getattr(style, 'show', True) is False:
        return None
    headings = [str(text) for text in (getattr(style, 'headings', ()) or ())]
    raw_rows = getattr(style, 'rows', None)
    rows: list[list] = []
    if isinstance(raw_rows, (list, tuple)):
        for row in raw_rows:
            if isinstance(row, (list, tuple)):
                rows.append([str(cell) for cell in row])
    # ★ 动态表格：`def table_rows(self, index=None, values=None)` 钩子
    #   （minibt 把它绑在 IndFrame 上；`tradingview` 指标用它显示当前形态/状态 ✓）
    hook = getattr(plotinfo, 'table_rows', None)
    if callable(hook):
        TABLE_HOOKS[key] = hook          # ★ 登记：鼠标移动时按行号重算 ✓
    if callable(hook) and not rows:
        try:
            dynamic = hook() or []
        except Exception:                                        # noqa: BLE001
            dynamic = []
        for row in dynamic:
            if isinstance(row, (list, tuple)) and len(row) >= 2:
                rows.append([str(row[0]), str(row[1])])
            elif isinstance(row, dict):
                label = row.get('label') or row.get('name') or ''
                value = row.get('value', '')
                rows.append([str(label), str(value)])
        if rows and not headings:
            headings = ['项目', '值']
    if not headings and not rows:
        return None
    return {
        'key': f'{key}:table',
        'label': str(getattr(style, 'header', None) or item.get('name') or key),
        'kind': 'table',
        'overlay': True,
        'pane': '',
        'color': '',
        'position': str(getattr(style, 'position', 'top-right') or 'top-right'),
        'headings': headings,
        'rows': rows,
        'data': [],
    }


def _stamps(frame) -> list[int]:
    from .protocol import frame_seconds
    try:
        return frame_seconds(frame['datetime'])
    except Exception:                                            # noqa: BLE001
        return []


# ---------------------------------------------------------------- 缓存
def _cache_stamp_matches(cached: Any, stamp: str) -> bool:
    """缓存戳是否兼容当前 schema / 源码指纹 ✓

    `schema_stamp()` 形如 `<minibt版本>|schema<n>|源码指纹|库定义|...`。
    只升级 patch 版本号时，目录结构与指标源码都没变（源码指纹已经覆盖
    指标库 / 本文件改动）→ 不应该让旧缓存整份作废并重反射 1798 项
    （用户 2026-12-28：1.4.2 升级后第一次加 pta_ha 在 worker 里重建
    目录 + 首次 scipy 导入，等了很久才出图 ✗）。
    因此：版本号前缀可以不同，`|` 后面的结构 / 指纹必须完全一致 ✓。
    """
    old = str(cached or '')
    if old == str(stamp or ''):
        return True
    if '|' not in old or '|' not in str(stamp or ''):
        return False
    return old.split('|', 1)[1] == str(stamp).split('|', 1)[1]


def _read_cache(stamp: str) -> Optional[list[dict]]:  # noqa: UP045
    try:
        with open(CACHE_FILE, encoding='utf-8') as handle:
            data = json.load(handle)
    except Exception:                                            # noqa: BLE001
        return None
    if not isinstance(data, dict) or not _cache_stamp_matches(
            data.get('version'), stamp):
        return None
    items = data.get('items')
    return items if isinstance(items, list) and items else None


def _write_cache(stamp: str, items: list[dict]) -> None:
    """**先序列化再写**：序列化失败时不会留下半截 JSON ✓"""
    try:
        payload = json.dumps({'version': stamp, 'items': items},
                             ensure_ascii=False)
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] 指标目录序列化失败: {error!r}')
        return
    try:
        folder = os.path.dirname(CACHE_FILE)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(CACHE_FILE, 'w', encoding='utf-8') as handle:
            handle.write(payload)
    except Exception:                                            # noqa: BLE001
        ...


_KLINE_CACHE: dict[Any, Any] = {}


def _tv_class(key: str):
    """`tv:Xxx` → `BtIndicator` 子类 ✓"""
    import inspect
    module = _submodule('tradingview')
    name = str(key)[len(TRADINGVIEW_PREFIX):]
    cls = getattr(module, name, None)
    if not inspect.isclass(cls):
        raise KeyError(f'未知 TradingView 指标 {name}')
    return cls


def _kline_of(frame):
    """DataFrame → KLine（带缓存；缺列自动补默认 ✓）

    缓存 key 必须包含 **首尾时间 + 长度 + 最后 close**：
    * 旧实现只看最后一根时间 → 同一根 K 线内 close 更新时一直用旧 KLine ✗；
    * 增量计算用「尾部窗口」时长度不同，旧实现还会误复用全量 KLine ✗。
    """
    try:
        data = frame.copy()
        if 'symbol' not in data.columns:
            data['symbol'] = 'DESK'
        if 'duration' not in data.columns:
            data['duration'] = 60
        if 'price_tick' not in data.columns:
            data['price_tick'] = 0.01
        if 'volume_multiple' not in data.columns:
            data['volume_multiple'] = 1.0
        first = data['datetime'].iloc[0]
        last = data['datetime'].iloc[-1]
        # 可能是 Timestamp（.value = ns）或 int ns ✓
        first_stamp = int(getattr(first, 'value', first))
        last_stamp = int(getattr(last, 'value', last))
        try:
            last_close = round(float(data['close'].iloc[-1]), 8)
        except Exception:                                    # noqa: BLE001
            last_close = 0.0
        symbol = str(data['symbol'].iloc[0] if 'symbol' in data else '')
        signature = (symbol, first_stamp, last_stamp, len(data), last_close)
        cached = _KLINE_CACHE.get(signature)
        if cached is not None:
            return cached
        KLine = getattr(_submodule('core'), 'KLine')  # noqa: B009
        kline = KLine(data)
        if len(_KLINE_CACHE) >= 8:
            _KLINE_CACHE.clear()
        _KLINE_CACHE[signature] = kline
        return kline
    except Exception as error:                                   # noqa: BLE001
        print(f'[desk] 构造 KLine 失败（TradingView 指标需要它）: {error!r}')
        return None


def _pandas_of(result):
    """IndSeries / IndFrame → pandas 对象（给 `_to_items` 用 ✓）"""
    for attr in ('pandas_object', '_df'):
        value = getattr(result, attr, None)
        if value is not None:
            return value
    return result


#: `CoreIndicators.indicators` 的名字前缀 → (prefix, 标签) ✓
CORE_PREFIXES = (
    ('pta_', 'pta', 'PandasTA'),
    ('talib_', 'talib', 'TA-Lib'),
    ('finta_', 'finta', 'FinTa'),
    ('tqta_', 'tqta', '天勤TA'),
    ('tqfunc_', 'tqfunc', '天勤函数'),
    ('ti_', 'ti', 'TuLip'),
    ('btind_', 'btind', 'BtInd'),
    ('pine_', 'pine', 'Pine'),
    ('pair_', 'pair', 'Pair'),
    ('factor_', 'factor', 'Factors'),
    ('alpha_', 'alpha', 'Alpha库'),
)

#: 造一个只够反射用的最小 K 线（**不联网** ✓）
_CORE_TINY = None


def _tiny_frame():
    """2 根假 K 线（反射指标签名用，代价很小 ✓）"""
    global _CORE_TINY
    if _CORE_TINY is not None:
        return _CORE_TINY
    import numpy as np
    import pandas as pd

    close = np.array([100.0, 101.0])
    _CORE_TINY = pd.DataFrame({
        'datetime': [1_700_000_000 * 10 ** 9, 1_700_000_060 * 10 ** 9],
        'open': close - 0.5, 'high': close + 1.0, 'low': close - 1.0,
        'close': close, 'volume': np.ones(2),
        'symbol': 'TINY', 'duration': 60, 'price_tick': 0.01,
        'volume_multiple': 1.0,
    })
    return _CORE_TINY


def _build_from_core() -> list[dict[str, Any]]:
    """枚举 `CoreIndicators(...).indicators`（= 计算时真正用的入口 ✓）"""
    CoreIndicators = core_indicators()

    core = CoreIndicators(_tiny_frame())
    calculator = getattr(core, 'indicators', core)
    names = [name for name in dir(calculator) if not name.startswith('_')]
    items: list[dict[str, Any]] = []
    for name in names:
        for raw_prefix, prefix, label in CORE_PREFIXES:
            if not name.startswith(raw_prefix):
                continue
            short = name[len(raw_prefix):]
            func = getattr(calculator, name, None)
            if not callable(func):
                continue
            items.append({
                'key': f'{prefix}_{short}',
                'prefix': prefix,
                'name': short,
                'label': f'{short} · {label}',
                'group': label,
                'overlap': _guess_overlay(short),
                'params': _params_of(func),
            })
            break
    return items


_WARNED: set = set()

#: 按文件加载过的模块（缓存，别重复 exec ✓）
_FILE_MODULES: dict[str, Any] = {}


def _warn_install(error) -> None:
    """指标模块缺失 → 提示一次「怎么修」（用户机器上是安装不完整 ✓）"""
    key = str(error)[:80]
    if key in _WARNED:
        return
    _WARNED.add(key)
    print(f'[desk] 指标模块加载失败: {error!r}')
    print('[desk] ⚠ 当前 `minibt` 安装里缺少指标实现文件。修复（任选一种）：')
    print('[desk]   1) 清残留目录（最常见）：删掉 site-packages 里的')
    print('[desk]      site-packages/minibt（只剩 __pycache__ 的那种），再 '
          '`pip install -e minibt`')
    print('[desk]      —— 这个空目录会让 `minibt` 变成 namespace 包，'
          '报 (unknown location) ✗')
    print('[desk]   2) 重装：cd <repo>/minibt && '
          'python -m pip install -e .')
    print('[desk]   3) 直接用源码跑：cd <repo> && '
          'python -m minibt desk …')


def diagnose() -> dict[str, Any]:
    """诊断：哪个库可用 / 缺什么（`--check` 与选择器错误提示用 ✓）"""
    import os

    root = _minibt_root()
    folder = os.path.join(root or '', 'indicators')
    files = []
    if folder and os.path.isdir(folder):
        files = sorted(name for name in os.listdir(
            folder) if name.endswith('.py'))
    missing = []
    for class_name, module_name in LIB_MODULES.items():
        if _library(class_name) is None:
            missing.append(f'{class_name}({module_name})')
    return {'root': root, 'indicators_dir': folder, 'files': files,
            'missing': missing, 'ok': not missing}


#: 目录里**必须有**的库（Pair / Factors 是多合约专用，不进目录 ✓）
AUDIT_LIBS = ('BtInd', 'TqFunc', 'TqTa', 'TuLip', 'PandasTa', 'TaLib',
              'FinTa', 'Pine', 'Alpha', 'Alpha101', 'Alpha191', 'PtaRs',
              'Kand', 'Wickra', 'VectorTa', 'FerroTa', 'TulipRS')


def missing_indicators(threshold: int = 1) -> dict[str, list[str]]:
    """**完整性自查**：目录 vs `minibt.<库>` 的指标差集 ✓

    判定标准（用户 2026-11-08 要求）：

    * 以 **`minibt.<库>` 类里带 `@tobtind` 的方法**为准；
    * 各库自己声明的 ``NON_KLINE_INDICATORS``（数学 / 逻辑 / 时间工具）
      **排除在外**，它们本来就不是可画的 K 线指标。

    返回 ``{'BtInd': ['xxx', ...], ...}``（空字典 = 一个都不缺 ✓）。
    ``threshold`` 只是为了过滤 1~2 个的噪声，默认 1（全部报出来）。
    """
    import minibt

    try:
        have = {str(item.get('key') or '') for item in catalog()}
    except Exception:                                            # noqa: BLE001
        return {}
    root = getattr(minibt, 'IndicatorClass', None)
    result: dict[str, list[str]] = {}
    for attr_name in AUDIT_LIBS:
        mapping = INDICATOR_CLASS_LIBS.get(attr_name)
        library = getattr(root, attr_name, None) if root is not None else None
        if mapping is None or library is None:
            continue
        prefix = mapping[0]
        skip = set(getattr(library, 'NON_KLINE_INDICATORS', ()) or ())
        absent: list[str] = []
        for name in dir(library):
            if name.startswith('_'):
                continue
            func = getattr(library, name, None)
            if func is None or not callable(func):
                continue
            if getattr(func, '_decorator_args', None) is None:
                continue
            if name in skip:
                continue
            if f'{prefix}_{name}' not in have:
                absent.append(name)
        if len(absent) >= max(1, int(threshold)):
            result[attr_name] = sorted(absent)
    return result
