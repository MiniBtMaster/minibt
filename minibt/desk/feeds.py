"""行情源：期货（tqsdk ``TqApi``）+ 股票（``StockApi`` / 富途 OpenD）统一成一张表。

两边都是"tqsdk 形状"的 api，所以这里只做三件事：

1. **合约清单**：期货 ``query_quotes(ins_class, exchange_id)``；股票走
   :mod:`minibt.desk.stocks`（futu ``get_stock_basicinfo``）；
2. **报价**：``get_quote_list`` / futu 快照，批量（期货返回 live ``Quote``
   引用，股票每次重取 ✓）；
3. **行模型**：统一成 :data:`minibt.desk.symbols.ROW_FIELDS`。
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Mapping
from contextlib import contextmanager
from typing import Any, Optional

from .symbols import quote_row, row
from .rate_limit import RequestGate


def desk_print(message: str, *, flush: bool = True) -> None:
    """后台线程的控制台日志：窗口关闭 / stdout 已关闭时不抛异常 ✓

    用户 2026-12-28 实测：关窗时 Qt 已关闭 stdout，全球行情后台线程正好
    网络超时 → `_warn()` 里 `print` 抛 `ValueError: I/O operation on closed file`，
    异常逃到 `_loop()` 的 `print` 再抛一次 → 后台线程带 Traceback 退出。
    """
    try:
        print(message, flush=flush)
    except (AttributeError, OSError, ValueError):
        ...

#: 一次最多拉多少只的报价（股票快照单次上限 ~400，留余量 ✓）
QUOTE_CHUNK = 200

#: 每个 tqsdk / futu `api` 一把可重入锁：**所有同步 API 调用都串行化**
#: （后台行情泵线程、主线程取 K 线 / 报价、交易下单、账户查询共享同一把锁）。
#: tqsdk 的 `TqApi` 内部 asyncio loop 不是线程安全的：两个线程同时进
#: `wait_update` / 取数，会有一个看到 `loop.is_running()==True` 并抛
#: 「不能在协程中调用 wait_update」→ 行情断更 ✗
_API_LOCKS: dict[int, threading.RLock] = {}
_API_LOCKS_GUARD = threading.Lock()
_DUMMY_API_LOCK = threading.RLock()


def _desk_no_wait(*_args, **_kwargs):
    """TqSdk 内部 wait_update 的立即返回替身（带标记便于嵌套识别）✓"""
    return False


def _desk_running():
    return True


_desk_no_wait._minibt_no_wait = True          # type: ignore[attr-defined]
_desk_running._minibt_running = True           # type: ignore[attr-defined]


@contextmanager
def api_locked(api, timeout: float = 0.35):
    """主线程调用 tqsdk/futu API 的统一保护（Talyx 式 non-blocking guard）✓

    1. 抢 `api_lock` 最多等 `timeout` 秒，拿不到直接 `TimeoutError`；
    2. 在作用域内临时把 `api.wait_update` 换成立即返回 False，并把
       `loop.is_running()` 伪装成 True —— 即使某条分支漏了 `_fast_call`，
       也不会触发 TqSdk 的 30 秒内部等待；
    3. 嵌套调用识别已打补丁，只由最外层恢复，避免互相踩坏 ✓。
    """
    lock = api_lock(api)
    try:
        acquired = lock.acquire(timeout=float(timeout))
    except TypeError:
        acquired = lock.acquire(False)
    if not acquired:
        raise TimeoutError('行情 API 正忙（后台刷新中），本次跳过')
    patched_wait = False
    old_wait = None
    patched_loop = False
    loop = None
    old_running = None
    try:
        if api is not None:
            wait = getattr(api, 'wait_update', None)
            if callable(wait) and not getattr(
                    wait, '_minibt_no_wait', False):
                # 自愈：旧版本线程竞争可能把 wait_update 留成普通函数
                if getattr(wait, '__self__', None) is None:
                    real = _real_attr(api, 'wait_update')
                    if callable(real):
                        try:
                            api.wait_update = real
                            wait = real
                        except Exception:                # noqa: BLE001
                            ...
                old_wait = wait
                try:
                    api.wait_update = _desk_no_wait
                    patched_wait = True
                except Exception:                    # noqa: BLE001
                    patched_wait = False
            loop = getattr(api, '_loop', None)
            running = getattr(loop, 'is_running', None) if loop else None
            if loop is not None and callable(running) and not getattr(
                    running, '_minibt_running', False):
                if getattr(running, '__self__', None) is None:
                    real_running = _real_attr(loop, 'is_running')
                    if callable(real_running):
                        try:
                            loop.is_running = real_running
                            running = real_running
                        except Exception:            # noqa: BLE001
                            ...
                old_running = running
                try:
                    loop.is_running = _desk_running
                    patched_loop = True
                except Exception:                    # noqa: BLE001
                    patched_loop = False
        yield
    finally:
        if patched_wait and api is not None:
            try:
                api.wait_update = old_wait
            except Exception:                        # noqa: BLE001
                ...
        if patched_loop and loop is not None:
            try:
                loop.is_running = old_running
            except Exception:                        # noqa: BLE001
                ...
        try:
            lock.release()
        except Exception:                            # noqa: BLE001
            ...


def api_lock(api) -> threading.RLock:
    """取这个 api 的专属重入锁（None / 假 api 返回 dummy）✓"""
    if api is None:
        return _DUMMY_API_LOCK
    key = id(api)
    lock = _API_LOCKS.get(key)
    if lock is not None:
        return lock
    with _API_LOCKS_GUARD:
        lock = _API_LOCKS.get(key)
        if lock is None:
            lock = _API_LOCKS[key] = threading.RLock()
        return lock

#: 天勤的 `datetime` 是 **UTC 纳秒**，图表要按**东八区**显示 ✓
#: （股票那路 futu 给的 `time_key` 本来就是本地时间，**不能**再偏移 ✗）
TZ_OFFSET_HOURS = int(os.environ.get('MINIBT_DESK_TZ', '8') or 8)
TZ_OFFSET_NS = TZ_OFFSET_HOURS * 3600 * 10 ** 9


#: 图表「实际对数」坐标：只在**返回给图表 / 指标 / 策略**的 frame 副本上
#: 对 OHLC 四列取 ln；天勤原始 serial 绝不修改 ✓
_PRICE_TRANSFORM_MODE: Optional[str] = None


def set_price_transform(mode: Any) -> None:
    global _PRICE_TRANSFORM_MODE
    _PRICE_TRANSFORM_MODE = str(mode or '')


def price_transform_enabled() -> bool:
    global _PRICE_TRANSFORM_MODE
    if _PRICE_TRANSFORM_MODE is None:
        try:
            from . import user_prefs as _prefs
            _PRICE_TRANSFORM_MODE = str(
                (_prefs.settings() or {}).get('chart_price_transform') or '')
        except Exception:                                        # noqa: BLE001
            _PRICE_TRANSFORM_MODE = ''
    return _PRICE_TRANSFORM_MODE in ('log', 'real-log', 'true', '1')


def transform_ohlc_frame(frame):
    """实际对数转换：复制 frame，只对 OHLC 取 ln，其他列原样 ✓"""
    if not price_transform_enabled() or frame is None:
        return frame
    try:
        import numpy as np
        import pandas as pd
    except Exception:                                            # noqa: BLE001
        return frame
    if not hasattr(frame, 'columns') or len(frame) == 0:
        return frame
    cols = [c for c in ('open', 'high', 'low', 'close')
            if c in frame.columns]
    if not cols:
        return frame
    out = frame.copy()
    for col in cols:
        values = pd.to_numeric(out[col], errors='coerce')
        out[col] = np.log(values.where(values > 0))
    return out


#: desk 的类型键 → 天勤 `ins_class`（`query_quotes` 只认右边这些 ✓）
TQ_INS_CLASS = {
    'FUT': 'FUTURE',
    'CONT_MAIN': 'CONT',
    'STOCK': 'STOCK',
    'INDEX': 'INDEX',
    'CONT': 'CONT',
    'OPTION': 'OPTION',
}


def _local_symbols(api) -> dict[str, Any]:
    """`TqApi` 已经下载好的合约字典（不发请求 ✓）

    ⚠ tqsdk 的 `api._data` 是 ``Entity``（``MutableMapping``，**不是 dict**）
    —— 以前只认 `isinstance(data, dict)` → 实盘永远读不到本地 symbols，
    报价页「主连 / 期货」只能等异步查询，常常一直 0 行 ✗（用户 2026-11-24）。
    """
    data = getattr(api, '_data', None)
    if not isinstance(data, Mapping):
        return {}
    symbols = data.get('symbols')
    return symbols if isinstance(symbols, Mapping) else {}


def _field_of(item, name: str) -> str:
    value = item.get(name) if isinstance(item, dict) else getattr(
        item, name, None)
    return str(value or '')


def _real_attr(owner, name: str):
    """取 `owner` **类上**的真实现（把实例上被临时换掉的属性恢复回来 ✓）

    天勤的 `api.wait_update` / `loop.is_running` 是**绑定方法**（有 `__self__`）；
    `BaseFeed._fast_call()` 临时把它们换成普通函数。若进程被旧版本的线程竞争
    弄坏（或外部直接把假实现设上去），这里能从类上重新拿到真实现，
    不需要重启 desk ✓
    """
    attr = getattr(type(owner), name, None)
    if not callable(attr):
        return None
    try:
        return attr.__get__(owner, type(owner))
    except Exception:                                            # noqa: BLE001
        return None


def _filter_symbols(symbols: dict[str, Any], ins_class: str,
                    exchange: str) -> list[str]:
    """按类型 / 交易所筛本地符号（主连 `KQ.m@…` 也算 CONT ✓）"""
    # desk 的 ins_class ↔ tqsdk 的 instrument_class（FUT → FUTURE ✓）
    want_class = {'CONT_MAIN': 'CONT', 'FUT': 'FUTURE'}.get(
        ins_class, ins_class)
    out = []
    for symbol, info in symbols.items():
        symbol = str(symbol or '')
        if not symbol:
            continue
        # ★ `TqApi._data['symbols']` 不只存合约，还会存 **query 结果**，
        #   键是 `PYSDK_api_<uuid>`（异步合约查询的 query_id）。
        #   以前把整个 mapping 当合约字典 → query_id 也被当成合约返回，
        #   随后 `get_quote('PYSDK_api_...')` 触发：
        #   `variable instrument_id ... contains non-existent instrument`，
        #   行情泵每拍报错，首页 / 自选全都不更新 ✗。
        #   正常天勤合约一定是 `EXCHANGE.instrument`（含点），query_id 不含点 ✓。
        if '.' not in symbol:
            continue
        info_id = _field_of(info, 'instrument_id')
        if info_id and info_id != symbol:
            continue
        klass = _field_of(info, 'instrument_class').upper()
        ex = _field_of(info, 'exchange_id').upper()
        expired = info.get('expired') if isinstance(info, dict) else getattr(
            info, 'expired', False)
        if expired:
            continue                       # 已下市 → 不要（订阅会超时 ✗）
        if exchange and ex and ex != exchange.upper():
            continue
        if want_class:
            if want_class == 'CONT':
                if not symbol.startswith('KQ.m@'):
                    continue
            elif klass and klass != want_class.upper():
                continue
        out.append(symbol)
    return out


class BaseFeed:
    """一路行情源（期货 / 股票 / 加密各一个实例）

    ★ **网络铁律**：`quotes()` / `klines()` / `spec()` / `contracts()` 可能在
      desk **主线程**被调用（`tick()` 里 0.5s 一拍）——它们**只能读缓存**、
      立即返回；所有网络请求走 `warm()` / 自己的后台线程 ✓。
      天勤用 `_fast_call()`（禁止内部 wait_update）达成的效果同理 ✓。
    """

    kind = 'base'
    #: 行情「通道」：同通道的源共享同一批代码（期货 / 股票 / 加密）✓
    #:   `futures`（天勤）与 `ctp`（期货柜台）**同属** `futures` 通道 →
    #:   按 `Desk.feeds` 的顺序决定优先级（默认天勤优先 ✓）
    #:   默认 = `kind`（子类写 `channel = '...'` 可覆盖）
    @property
    def channel(self) -> str:
        return self.kind
    #: 首页 / 菜单 / 数据源卡片显示的名字 ✓
    label = '基础'
    #: 能不能下单（只读行情源 → False，`trading` 会直接拒单 ✓）
    supports_trade = False
    #: 拒单时给人看的原因（`supports_trade = False` 时用 ✓）
    read_only_reason = ''
    #: 数据源标识（插件 manifest / 行级 `source` / MCP 工具用它说清数据哪来 ✓）
    source_id = ''
    #: 行情新鲜度：`realtime` = 实时；`delayed` = **延迟**（如 Yahoo 15~30 分钟）✓
    live = 'realtime'
    #: 延迟时长（ISO8601；只有 `live='delayed'` 才有意义，例如 `PT30M`）✓
    publish_delay = ''
    #: 有没有五档盘口（Yahoo 只有最新价 / 涨跌 → False）✓
    has_book = True
    #: 价格基准：`''` = 交易所原始价；`adjusted` = **已复权**（Yahoo 股票/ETF）✓
    price_basis = ''
    #: 是否启用“行情专属版本”（期货源为 True；账户推送不推它）✓
    tracks_market_updates = False
    #: 独立交易通道（XTP / IB / CTP …）：**行情与交易可以分开** ✓
    #:   行情走富途（`api`），交易挂 `trader`（tqsdk 兼容 shim）；
    #:   `Trading.api()` 优先返回 `trader` —— 见 `minibt/desk/trading.py`。
    trader = None

    def __init__(self, api=None, name: str = ''):
        self.api = api
        self.name = name
        #: 正在查询的合约列表（`SymbolList`，异步填充 ✓）
        self._symbol_lists = {}
        #: 异步合约查询的发起时间（不要 2 秒就把它重置，TqSdk 有些交易所
        #: `query_quotes` 需要几秒才回来 ✓）
        self._symbol_started: dict[Any, float] = {}
        self._names: dict[str, str] = {}
        #: 通过 `query_quotes` / 本地 symbols 确认存在的合约 ✓
        self._known_symbols: set = set()
        self._bad_symbols: set = set()
        self._lock = threading.Lock()
        # ★ `_fast_call()` 会临时把 `api.wait_update` / `loop.is_running` 换成
        #   假实现 —— 两个线程（pump 节拍 vs 命令线程，例如“换周期”）
        #   同时进来就会互相覆盖：后进的那个把别人刚换上的 `_no_wait` 当成
        #   “原函数”存下来，先出去的那个再恢复原函数、后出去的又把
        #   `_no_wait` 恢复回去 → **api.wait_update 永久失效** → 之后
        #   所有新周期都只能拿到占位表（切周期“时好时坏”✗）。
        #   用可重入锁把这段打补丁串行化（调用本身是非阻塞的，不会影响流畅度 ✓）
        self._fast_lock = threading.RLock()
        #: 第 8 项：请求节流 / 失败退避（断线 / 429 时不刷屏、不拖主线程）✓
        self._gate = RequestGate()
        #: 行情更新版本（pump_update 收到业务数据更新时递增；tick 据此跳过未变化 K 线重算）
        self.update_version = 0
        #: 真正的**行情**更新版本：账户 / 成交推送也会让 update_version +1，
        #: 但行情报价 / K 线冻结时它不会动 → 看门狗用它判断“行情僵死” ✓
        self.market_version = 0
        #: 按 symbol 的 K 线脏版本（能用 api.is_changing 判定时启用；否则退回全局版本）
        self._kline_raw: dict = {}
        self._symbol_versions: dict = {}
        self._per_symbol_dirty = False

    # ------------------------------------------------------------ 清单
    def available(self) -> bool:
        return self.api is not None

    # ------------------------------------------------------- 能力声明
    def exchanges(self, ins_class: str) -> list:
        """该类型下**已启用**的交易所（默认读 `symbols` 的三级表 ✓）"""
        from . import symbols as _symbols
        return _symbols.exchanges_for('', ins_class)

    def set_visible(self, symbols: list[str]) -> None:
        """报价页当前**可见**的代码（订阅 / 拉取集合；后台线程自己用 ✓）"""

    def set_charts(self, symbols: list[str]) -> None:
        """正在画图的代码（永不被可见集合挤掉 ✓）"""

    def warm(self) -> None:
        """后台预热（合约清单 / 元数据）；tick 里只调用，**不等结果** ✓"""

    def valid_symbol(self, symbol: str) -> bool:
        """合约是否值得订阅（默认都行；期货按本地符号字典过滤 ✓）"""
        return True

    #: `_fast_call` 等行情锁最多多久（秒）——超过就当这一拍没数据 ✓
    FAST_LOCK_TIMEOUT = 0.4

    def _fast_call(self, fn, *args, **kwargs):
        """调用 TqSdk 时**禁止内部 wait_update 等网络**（防主线程卡死）

        TqSdk 的 `get_quote_list` / `get_kline_serial` 在首次/断线时会内部
        `wait_update` 最多 25~30 秒（用户实测断线后整个报价窗口冻住 ✗）。
        这里临时把 `api.wait_update` 换成立即返回 False：
        调用会马上抛超时 / 返回空，任务仍在，下一次 `pump()` 继续填充；
        界面保持流畅，最多暂时没有新报价 / K 线。
        """
        api = self.api
        if api is None:
            return None
        gate = getattr(self, '_gate', None)
        if gate is not None and not gate.allow():
            return None

        def _no_wait(*_a, **_k):
            return False

        def _running():
            return True

        # ★ 必须串行（可重入锁）：两个线程同时进来会互相把对方临时换上的
        #   `_no_wait` 当成“原函数”存下来，出去时再恢复回去 →
        #   `api.wait_update` 永久变成 `_no_wait`，天勤从此不再等数据，
        #   新周期的 K 线永远只有占位行（“切周期时好时坏”的真实原因之一 ✗）
        #   （`__new__` 造的对象 / 老代码子类没有 `__init__` → 这里现建 ✓）
        lock = api_lock(api)
        self._fast_lock = lock
        # ★ 泵线程卡在 `wait_update` 里时，**不能**把 GUI 主线程一起拖死：
        #   `api_lock` 是普通 RLock，以前一句 `with lock:` 无限等 →
        #   界面冻住（K 线 / 报价 / PI 回执全推不出去 ✗ 用户 2026-12-23）
        if not lock.acquire(timeout=float(self.FAST_LOCK_TIMEOUT)):
            return None
        try:
            wait = getattr(api, 'wait_update', None)
            # ★ 自愈：如果上次线程竞争（旧版本）把 `wait_update` 留成了
            #   普通函数（没有 `__self__`），先恢复 TqSdk 的真实现 ——
            #   否则会把假的当“原函数”存下来，天勤从此不再等数据，
            #   新周期永远只有占位表（切周期“时好时坏”✗）
            if callable(wait) and getattr(wait, '__self__', None) is None:
                real = _real_attr(api, 'wait_update')
                if callable(real):
                    try:
                        api.wait_update = real
                        wait = real
                    except Exception:                        # noqa: BLE001
                        ...
            loop = getattr(api, '_loop', None)
            old_running = getattr(loop, 'is_running', None) if loop else None
            if loop is not None and callable(old_running) \
                    and getattr(old_running, '__self__', None) is None:
                real = _real_attr(loop, 'is_running')
                if callable(real):
                    try:
                        loop.is_running = real
                        old_running = real
                    except Exception:                        # noqa: BLE001
                        ...
            try:
                # ★ 关键：TqSdk 的 `get_quote_list` 在 `loop.is_running()` 为
                #   False 时会 `while not task.done(): wait_update()`。以前只把
                #   wait_update 换成 False → 立刻 TqTimeoutError，返回空表，
                #   首页 / 报价永远没有价格 ✗。
                #   这里让它**以为 loop 正在跑** → 直接返回 QuoteList / DataFrame，
                #   真实的订阅任务交给下一拍 `pump()` 继续填充 ✓。
                if loop is not None and callable(old_running):
                    loop.is_running = _running
                if callable(wait):
                    api.wait_update = _no_wait
                try:
                    result = fn(*args, **kwargs)
                except Exception as error:                   # noqa: BLE001
                    if gate is not None:
                        gate.failure(error)
                    raise
                if gate is not None:
                    gate.success()
                return result
            finally:
                if loop is not None and callable(old_running):
                    loop.is_running = old_running
                if callable(wait):
                    api.wait_update = wait
        finally:
            try:
                lock.release()
            except Exception:                                    # noqa: BLE001
                ...

    def pump_update(self, span: float = 0.05):
        """后台行情泵：在 `_fast_lock` 内跑一次 `wait_update` ✓

        和 `_fast_call()` 共用同一把可重入锁：主线程临时把 `api.wait_update`
        换成 `_no_wait` 时，后台泵不会抢进来把假函数当成原函数保存 / 恢复；
        反过来后台泵在等 12ms 时，主线程的 `_fast_call` 最多等这一小段。
        返回 None = 正常；返回异常对象 = 交给 Desk 的 `_pump_error` 处理。
        """
        api = self.api
        if api is None:
            return None
        lock = api_lock(api)
        self._fast_lock = lock
        with lock:
            wait = getattr(api, 'wait_update', None)
            if not callable(wait):
                return None
            # 自愈：旧版本线程竞争留下的普通函数 → 恢复 TqSdk 真实现
            if getattr(wait, '__self__', None) is None:
                real = _real_attr(api, 'wait_update')
                if callable(real):
                    try:
                        api.wait_update = real
                        wait = real
                    except Exception:                        # noqa: BLE001
                        ...
            # ★ 同上：`_fast_call()` 把 `loop.is_running` 也临时换成了普通函数 →
            #   线程竞争（或异常退出）留下假实现时，`loop.is_running()` 永远 True
            #   → `TqApi.wait_update()` 每次都抛「不能在协程中调用 wait_update」
            #   → 行情泵每拍失败 → **报价 / K 线全都没有数据** ✗
            #   （用户 2026-12-23：切 9 格布局后所有合约都没数据、报价也空）
            try:
                loop = getattr(api, '_loop', None)
                running = getattr(loop, 'is_running', None) if loop else None
                if callable(running) and getattr(
                        running, '__self__', None) is None:
                    real_running = _real_attr(loop, 'is_running')
                    if callable(real_running):
                        loop.is_running = real_running
            except Exception:                                    # noqa: BLE001
                ...
            for attempt in range(2):
                deadline = (span if hasattr(api, 'poll_interval')
                            else time.time() + float(span))
                try:
                    updated = wait(deadline=deadline)
                    # tqsdk：有业务数据更新返回 True，仅超时返回 False；
                    # 没有返回值（旧假实现）也按“可能有更新”保守计数
                    if updated is not False:
                        self.update_version = int(
                            getattr(self, 'update_version', 0) or 0) + 1
                        self._mark_kline_dirty(api)
                        self._mark_market_dirty(api)
                    return None
                except Exception as error:                   # noqa: BLE001
                    text = str(error)
                    # 极端情况：其它线程（旧代码 / 用户脚本）正在跑 tqsdk loop
                    # → 这条不是订阅错误，重试一次；不要交给 `_pump_error`
                    # 去刷警告 / 清订阅 ✗
                    if '不能在协程中调用 wait_update' in text:
                        time.sleep(0.005)
                        continue
                    return error
            return None

    def _mark_market_dirty(self, api) -> None:
        """记录**行情**（报价 / K 线）是否真的变化，忽略账户推送 ✓

        天勤同一连接里账户 / 成交推送也会让 ``wait_update`` 返回 True；
        若只看 ``update_version``，md 行情静默冻结时看门狗会误以为一切正常。
        这里用 ``is_changing`` 只盯 Quote 与 K 线序列：全都没变就不涨
        ``market_version``，让 ``_feed_stale_watch`` 及时自动重连。
        """
        if not getattr(self, 'tracks_market_updates', False):
            return
        is_changing = getattr(api, 'is_changing', None)
        refs: list[Any] = []
        quote_store = getattr(self, '_quote_refs', None)
        if isinstance(quote_store, dict):
            items = quote_store.get('items')
            if isinstance(items, dict):
                refs.extend(items.values())
        raw_map = getattr(self, '_kline_raw', None)
        if isinstance(raw_map, dict):
            refs.extend(raw_map.values())
        if not callable(is_changing) or not refs:
            # 还没有订阅对象 / 测试替身：保守按“有行情更新”处理，避免误重连
            self.market_version = int(
                getattr(self, 'market_version', 0) or 0) + 1
            return
        checked = 0
        failed = 0
        for obj in refs:
            try:
                checked += 1
                if is_changing(obj):
                    self.market_version = int(
                        getattr(self, 'market_version', 0) or 0) + 1
                    return
            except Exception:                                    # noqa: BLE001
                failed += 1
        if checked and failed == checked:
            self.market_version = int(
                getattr(self, 'market_version', 0) or 0) + 1

    def _fast_query(self, api) -> None:
        """把 `api._get_symbol_list` 换成**不等待**的版本 ✓

        tqsdk 原版：`if not self._loop.is_running(): while not done: wait_update()`
        → 主线程最多阻塞 **30 秒**（实盘实测：查询迟迟不回 → 整个终端卡死 ✗）。
        它返回的本来就是个 `SymbolList`（list 子类，任务异步填充）——
        我们只要**不等待**，让它随 `pump()` 慢慢填，几拍之后就能读到 ✓。
        全程在**主线程**（tqsdk 只支持单线程），不碰后台线程 ✗。
        """
        if getattr(api, '_desk_fast_lists', False):
            return
        try:
            from tqsdk.objs_not_entity import SymbolList
            from tqsdk.utils import _generate_uuid
        except Exception:                                        # noqa: BLE001
            return

        def fast(query: str, filter_=None, **kwargs):
            # ★ TqSdk 是以关键字 `filter=...` 调 `_get_symbol_list` 的；
            #   以前参数名写成 `filter_`，这里会 TypeError，导致所有
            #   query_quotes/query_cont_quotes 直接返回 None（DCE 永远空表 ✗）。
            actual = filter_ if filter_ is not None else kwargs.get('filter')
            return SymbolList(api, query_id=_generate_uuid("PYSDK_api"),
                              query=query, filter=actual)

        try:
            api._get_symbol_list = fast
            api._desk_fast_lists = True
        except Exception:                                        # noqa: BLE001
            ...

    def start_symbols(self, ins_class: str, exchange: str):
        """发起一次**异步**合约查询（几拍后 `poll_symbols()` 取结果 ✓）"""
        api = self.api
        if api is None:
            return None
        gate = getattr(self, '_gate', None)
        if gate is not None and not gate.allow():
            return None
        self._fast_query(api)
        key = (ins_class, exchange)
        try:
            pending = self._symbol_lists.get((ins_class, exchange))
            if pending is not None:
                # 已有异步查询在跑 → 先把当前读到的给出去（可能是空 ✓）
                return list(pending or [])
            # ★ 不在主线程无超时等 api_lock，也不让 TqSdk 内部 wait_update
            #   阻塞（行情断线时 query 会卡到 30 秒 ✗）→ 统一走 _fast_call
            if ins_class == 'CONT_MAIN':
                result = self._fast_call(api.query_cont_quotes, exchange)
            elif ins_class == 'OPTION':
                return None
            else:
                result = self._fast_call(
                    api.query_quotes,
                    TQ_INS_CLASS.get(ins_class, ins_class), exchange,
                    expired=False)
        except Exception as error:                               # noqa: BLE001
            if gate is not None:
                gate.failure(error)
            return None
        if gate is not None:
            gate.success()
        self._symbol_lists[key] = result
        self._symbol_started[key] = __import__('time').monotonic()
        return result

    def reset_symbols(self, ins_class: str = '',
                      exchange: str = '', force: bool = False) -> None:
        """清掉某次异步查询；默认至少保留 180 秒（天勤全量查询可能很慢）✓

        DCE / CZCE 的 `query_quotes` 在 miniqt 实测要 1~2 分钟才回；
        自动重试不能把还在跑的查询重置掉。只有用户手动刷新才 force=True。
        """
        import time as _time
        if ins_class:
            key = (ins_class, exchange)
            started = float(self._symbol_started.get(key) or 0.0)
            if (not force and started
                    and _time.monotonic() - started < 180.0):
                return
            self._symbol_lists.pop(key, None)
            self._symbol_started.pop(key, None)
        else:
            self._symbol_lists.clear()
            self._symbol_started.clear()

    def poll_symbols(self):
        """已就绪的合约列表（`{}` = 还没有 ✓）"""
        out = {}
        for key, result in list(self._symbol_lists.items()):
            try:
                symbols = list(result or [])
            except Exception:                                    # noqa: BLE001 S112
                continue
            if not symbols:
                continue
            out[key] = symbols
            self._symbol_lists.pop(key, None)
        return out

    def contracts(self, ins_class: str, exchange: str) -> list[str]:
        """该类型/交易所下的合约代码（子类实现）"""
        return []

    def contracts_local(self, ins_class: str,
                        exchange: str) -> list[str]:
        """**只读本地缓存**的合约（不会触发网络请求；没有就返回空 ✓）"""
        return []

    def stock_rows(self, market: str) -> list[dict]:
        """股票/期权元数据行（没有该市场 → 空）"""
        return []

    # ------------------------------------------------------------ 报价
    #: 用 `get_quote_list` 批量取（期货默认**不用**：实盘里批量接口偶尔
    #: 会卡 30 秒 → 改成逐个 `get_quote`，和 trade.py / 官方示例一致 ✓）
    use_quote_list = False

    def drop_symbol(self, symbol: str) -> None:
        """TqSdk 服务端报“不存在”时，把它从订阅里移除（避免每拍都报错 ✓）"""
        api = self.api
        with api_locked(api, timeout=0.35):
            symbol = str(symbol or '')
            if not symbol:
                return
            self._known_symbols.discard(symbol)
            self._bad_symbols.add(symbol)
            requests = getattr(api, '_requests', None)
            if isinstance(requests, dict):
                quotes = requests.get('quotes')
                if isinstance(quotes, set):
                    for item in list(quotes):
                        if str(item) == symbol or str(item).endswith('.' + symbol):
                            quotes.discard(item)
                    try:
                        api._send_pack({
                            'aid': 'subscribe_quote',
                            'ins_list': ','.join(sorted(quotes)),
                        })
                    except Exception:                            # noqa: BLE001
                        ...
            data = getattr(api, '_data', None)
            if isinstance(data, dict):
                quotes = data.get('quotes')
                if isinstance(quotes, dict):
                    # 连带移除“主连 KQ.m@… → 这个标的”的订阅；否则主连
                    # 仍会继续请求不存在的标的（rb2701）✗
                    bad_keys = []
                    for item, quote in list(quotes.items()):
                        underlying = str(
                            getattr(quote, 'underlying_symbol', '') or '')
                        if (str(item) == symbol
                                or str(item).endswith('.' + symbol)
                                or underlying == symbol
                                or underlying.endswith('.' + symbol)):
                            bad_keys.append(str(item))
                    for item in bad_keys:
                        quotes.pop(item, None)
                        if isinstance(requests, dict):
                            req = requests.get('quotes')
                            if isinstance(req, set):
                                req.discard(item)
            if isinstance(requests, dict):
                req = requests.get('quotes')
                if isinstance(req, set):
                    try:
                        api._send_pack({
                            'aid': 'subscribe_quote',
                            'ins_list': ','.join(sorted(req)),
                        })
                    except Exception:                            # noqa: BLE001
                        ...
            # ★ K 线 / 分笔序列（`set_chart`）**也要**退订：以前只清报价订阅 →
            #   已经建好的 K 线序列仍每拍向后端要这个不存在的合约 →
            #   行情泵一直报 `non-existent instrument`（"稍后重试"刷屏 ✗）
            self._drop_serials(api, symbol)

    def _drop_serials(self, api, symbol: str) -> int:
        """退订某个代码的 K 线 / 分笔序列（`set_chart`），返回退订条数 ✓

        TqSdk 的 `set_chart` 传 `ins_list=''` 即释放这个 chart_id ✓
        （见 tqsdk ``data_series.py`` 释放 chart 资源那段）
        """
        requests = getattr(api, '_requests', None)
        if not isinstance(requests, dict):
            return 0
        symbol = str(symbol or '')
        dropped = 0
        for bucket in ('klines', 'ticks'):
            reqs = requests.get(bucket)
            if not isinstance(reqs, dict):
                continue
            for key in list(reqs):
                names = key[0] if isinstance(key, tuple) else key
                if isinstance(names, str):
                    names = (names,)
                if not isinstance(names, (list, tuple, set)):
                    continue
                if not any(str(name) == symbol
                           or str(name).endswith('.' + symbol)
                           for name in names):
                    continue
                serial = reqs.pop(key, None)
                if serial is None:
                    continue
                dropped += 1
                chart = serial.get('chart') if hasattr(serial, 'get') else None
                chart = chart if isinstance(chart, Mapping) else {}
                chart_id = str(chart.get('chart_id') or '')
                if not chart_id:
                    continue
                try:
                    api._send_pack({
                        'aid': 'set_chart',
                        'chart_id': chart_id,
                        'ins_list': '',
                        'duration': int(chart.get('duration') or 0),
                        'view_width': int(chart.get('view_width') or 2000),
                    })
                except Exception:                                # noqa: BLE001
                    ...
        return dropped

    def quotes(self, symbols: list[str]) -> list[dict]:
        """批量报价（顺序与 ``symbols`` 对齐；取不到的跳过 ✓）

        ★ 默认**逐个** `get_quote`：
          * 官方推荐用法（trade.py / miniqt 都这么用）✓
          * 实盘里 `get_quote_list` 在某些时序下会**卡 30 秒** ✗
          * 第二次之后 tqsdk 直接返回缓存的 Quote 实体，几乎零成本 ✓
        """
        api = self.api
        if api is None or not symbols:
            return []
        # ★ 天勤遇到不存在的合约（旧 tab 里的 `ag2701` 之类）会让
        #   `wait_update` 抛 GraphQL 错误 → 报价泵一直异常；先按本地
        #   symbols 过滤掉（只在 symbols 已下载后生效，刚登录不拦 ✓）。
        symbols = [symbol for symbol in symbols
                   if self.valid_symbol(str(symbol))]
        if not symbols:
            return []
        out: list[dict] = []
        if self.use_quote_list:
            for start in range(0, len(symbols), QUOTE_CHUNK):
                chunk = symbols[start:start + QUOTE_CHUNK]
                try:
                    items = self._fast_call(api.get_quote_list, chunk)
                except Exception:                                # noqa: BLE001
                    items = []
                for symbol, quote in zip(chunk, items or []):
                    if quote is not None:
                        out.append(self.row_of(symbol, quote))
            return out
        # ★ 天勤 `Quote` 是**就地更新的引用**：首次 `get_quote` 订阅后缓存
        #   实体，后续每拍只读它（不再逐个抢 api_lock / 走 _fast_call）✓
        #   换 api（重连 / 切账户）自动失效；`use_quote_list` 分支不受影响。
        for symbol in symbols:
            try:
                quote = self._quote_ref(symbol, api=api)
            except Exception:                                # noqa: BLE001 S112
                continue
            if quote is None:
                continue
            out.append(self.row_of(symbol, quote))
        return out

    def _quote_ref(self, symbol: str, api=None):
        """单合约天勤 Quote 引用（按 api 实例缓存；原地更新）✓"""
        symbol = str(symbol or '')
        if not symbol or not self.valid_symbol(symbol):
            # 本地指标 / 策略代号（tv:ADX…、2）送进 TqApi 会触发
            # “contains non-existent instrument”，还会污染行情请求队列 ✗
            return None
        api = api if api is not None else self.api
        if api is None:
            return None
        refs = self.__dict__.get('_quote_refs')
        api_id = id(api)
        if (not isinstance(refs, dict)
                or refs.get('api_id') != api_id):
            refs = {'api_id': api_id, 'items': {}}
            self._quote_refs = refs
        cached = refs['items']
        quote = cached.get(str(symbol))
        if quote is None:
            quote = self._fast_call(api.get_quote, str(symbol))
            if quote is None:
                return None
            cached[str(symbol)] = quote
        return quote

    def spec(self, symbol: str):
        """单个合约的 ``get_quote``（图表用；期货是 live 引用 ✓）"""
        api = self.api
        if api is None or not self.valid_symbol(str(symbol)):
            return None
        try:
            return self._quote_ref(str(symbol), api=api)
        except Exception:                                        # noqa: BLE001
            return None

    def symbol_version(self, symbol: str):
        """该合约的 K 线脏版本；能用 is_changing 判定时按 symbol 精确追踪 ✓"""
        if getattr(self, '_per_symbol_dirty', False):
            versions = getattr(self, '_symbol_versions', None) or {}
            return int(versions.get(str(symbol), 0) or 0)
        return getattr(self, 'update_version', None)

    def _mark_kline_dirty(self, api) -> None:
        """wait_update 返回后，用 api.is_changing(kline_serial) 标记真正更新的合约 ✓"""
        raw_map = getattr(self, '_kline_raw', None)
        if not raw_map:
            return
        is_changing = getattr(api, 'is_changing', None)
        if not callable(is_changing):
            return
        versions = getattr(self, '_symbol_versions', None)
        if versions is None:
            versions = self._symbol_versions = {}
        changed: set = set()
        checked = 0
        failed = 0
        for key, raw in list(raw_map.items()):
            try:
                checked += 1
                if is_changing(raw):
                    changed.add(str(key[0]))
            except Exception:                                # noqa: BLE001
                failed += 1
                continue
        if checked and failed == checked:
            # `is_changing(raw)` 全部异常 → 不能启用按合约版本，否则版本永远 0 ✗
            return
        if not changed and not getattr(self, '_per_symbol_dirty', False):
            # ★ 还没见过真正的 K 线变化（例如首次只有报价 / 账户数据）→
            #   继续用全局 update_version，**不要**过早切到按合约版本：
            #   那时 `versions[sym]` 还是 0，首帧加载后 `_kline_feed_ver` 也会
            #   被写成 0 → 之后每拍都跳过取数，K 线停在初始数据 ✗
            return
        for sym in changed:
            versions[sym] = int(versions.get(sym, 0) or 0) + 1
        # 见过 K 线变化后再按 symbol 精确追踪；之后只有报价更新（changed 为空）
        # 也不再因无关合约更新重算全部 K 线 ✓
        self._per_symbol_dirty = True

    #: `get_kline_serial` 的 `data_length` 只能是这些档位（同一个 (合约, 周期)
    #: 复用**一条**序列）—— 订阅键带 data_length，随便换个长度就新建一条 ✗
    SERIAL_LENGTHS = (200, 500, 1000, 2000, 4000, 8000, 10000)

    @classmethod
    def serial_length(cls, length: int) -> int:
        """要 `length` 根 → 实际订阅哪一档（向上取整，最大 10000 根）✓"""
        try:
            want = int(length or 0)
        except (TypeError, ValueError):
            want = 0
        if want <= 0:
            return cls.SERIAL_LENGTHS[0]
        for bucket in cls.SERIAL_LENGTHS:
            if want <= bucket:
                return bucket
        return cls.SERIAL_LENGTHS[-1]

    def ensure_klines(self, symbol: str, cycle: int, length: int = 500,
                      timeout: float = 3.0):
        """**同步**取 K 线（缓存型源会等后台线程填好，最多 `timeout` 秒）✓

        * 天勤 / 富途这类同步源：直接 `klines()`（本来就是同步取数）；
        * 加密 / 全球（Yahoo）这类「只读缓存 + 后台线程」源覆盖本方法 →
          没缓存就等一会儿（给 MCP 工具 / 回测 / 策略用）✓

        ⚠ 主线程（tick）**不要**调它 —— 那里只能调只读的 `klines()`。
        """
        del timeout
        return self.klines(symbol, cycle, length)

    def capabilities(self) -> dict[str, Any]:
        """**能力声明**（UI / MCP 工具 / 选源 用它判断「能不能画、要不要标延迟」）✓

        * `live`：`realtime` / `delayed`（延迟时 `publish_delay` 给 ISO8601 时长）
        * `has_book`：有没有五档盘口（没有 → `book_payload` 不返空 5 档）
        * `price_basis`：`adjusted` = 价格已复权（Yahoo 股票 / ETF）
        """
        kind = str(getattr(self, 'kind', '') or 'base')
        live = str(getattr(self, 'live', 'realtime') or 'realtime')
        return {
            'kind': kind,
            'channel': str(getattr(self, 'channel', kind) or kind),
            'label': str(getattr(self, 'label', '') or kind),
            'source': str(getattr(self, 'source_id', '') or kind),
            'live': live,
            'delayed': live != 'realtime',
            'publish_delay': str(getattr(self, 'publish_delay', '') or ''),
            'has_book': bool(getattr(self, 'has_book', True)),
            'supports_trade': bool(getattr(self, 'supports_trade', False)),
            'read_only_reason': str(getattr(self, 'read_only_reason', '') or ''),
            'price_basis': str(getattr(self, 'price_basis', '') or ''),
            # ★ 2026-12-25：这个源**支持哪些周期**（秒）；空 = 跟随全局
            #   `CYCLES_SUPPORTED`。前端 / MCP 可据此禁用不支持的周期档 ✓
            'cycles': self.supported_cycles(),
            'available': bool(self.available()),
        }

    #: 支持的周期（秒）；空元组 = 不限（跟随全局列表）✓
    cycles: tuple[int, ...] = ()

    def supported_cycles(self) -> list[int]:
        return [int(item) for item in (getattr(self, 'cycles', ()) or ())]

    def klines(self, symbol: str, cycle: int, length: int = 500):
        """K 线 DataFrame（期货 ``get_kline_serial`` / 股票同形 ✓）

        ⚠ 天勤的 `datetime` 是 **UTC 纳秒** → 这里加 ``TZ_OFFSET_HOURS``（默认 8），
        否则图表 X 轴比实际行情**少 8 小时**（用户实测 ✗）

        ★ `data_length` 走**固定档位**（`serial_length`）：天勤的订阅键带长度 →
          长度一变就新建一条序列 / 一个 `chart_id`，9 格布局 + 反复「加载更多
          历史」很快把订阅额度耗光 → 全都变成占位行（用户 2026-12-23 ✗）
        """
        api = self.api
        if api is None or not self.valid_symbol(str(symbol)):
            return None
        bucket = self.serial_length(length)
        try:
            frame = self._fast_call(
                api.get_kline_serial, symbol, int(cycle), int(bucket))
        except Exception:                                    # noqa: BLE001
            return None
        # 记录原始 serial 引用：pump_update 用 api.is_changing(serial) 精确标记脏合约 ✓
        try:
            raw_map = getattr(self, '_kline_raw', None)
            if raw_map is None:
                raw_map = self._kline_raw = {}
            raw_map[(str(symbol), int(cycle), int(bucket))] = frame
            while len(raw_map) > 32:      # ★ 128 → 32：每份 1 万行，别攒着 ✓
                raw_map.pop(next(iter(raw_map)), None)
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 期货 UTC 要 +8；股票 Futu `time_key` 已是本地时间 → 必须 0
        #   以前这里用默认 +8，股票 09:30 会显示成 17:30 ✗
        frame = transform_ohlc_frame(frame)
        frame = shift_timezone(frame, offset_hours=self.time_shift_hours)
        # 订阅的是档位（可能比要的更长）→ 给调用方的还是他要的根数 ✓
        try:
            want = int(length or 0)
            if frame is not None and want > 0 and len(frame) > want:
                frame = frame.tail(want)
        except Exception:                                        # noqa: BLE001
            ...
        return frame

    def export_dataset(self, symbol: str, cycle: int = 86400,
                       name: str = '', timeout: float = 8.0,
                       bars: int = 2000) -> dict[str, Any]:
        """把这段 K 线导出成**本地数据集**（回测 / 回放直接用）✓

        ★ 用户 2026-12-25：以前只有 `GlobalFeed` 实现 → `FX.*` / `MT5.*`
          导数据集直接没有这个方法 ✗ → 提到 `BaseFeed`，所有源都能导 ✓
        返回 ``{'ok', 'name', 'path', 'rows', 'symbol', 'cycle'}``。
        """
        symbol = str(symbol or '')
        try:
            frame = self.ensure_klines(symbol, int(cycle), int(bars),
                                       timeout=float(timeout))
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': f'取 K 线失败：{error!r}'}
        if frame is None or not len(frame):
            return {'ok': False,
                    'error': f'{symbol} 没有 K 线（未连接 / 这个周期不支持？）'}
        from .global_market import cycle_label, export_csv
        label = str(name or '').strip() or (
            f"{symbol.replace('.', '_')}_{cycle_label(cycle)}")
        try:
            path = export_csv(frame, label)
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': f'写 CSV 失败：{error!r}'}
        return {'ok': True, 'name': label, 'path': path,
                'rows': int(len(frame)), 'symbol': symbol,
                'cycle': int(cycle)}

    def gate_state(self) -> dict[str, Any]:
        gate = getattr(self, '_gate', None)
        return gate.state() if gate is not None else {}

    def close(self) -> None:
        """关掉行情源（tqsdk / futu 的 api 都要 `close()` ✓）

        不关的话进程退出时 asyncio 任务还挂着，会刷一屏
        `Task was destroyed but it is pending!` / `Event loop is closed`（用户实测 ✗）
        """
        api = self.api
        self.api = None
        if api is None:
            return
        # ★ 富途 SDK 在正常 close 时会打一行 info：
        #   `Disconnected: conn=... reason=CallClose`（看起来像报错，其实是主动关闭）。
        #   只过滤这个正常断开提示，其它 warning 保留 ✓
        if str(getattr(self, 'kind', '')) == 'stocks':
            try:
                import logging
                futu_log = logging.getLogger('FTConsoleLog')
                if not getattr(futu_log, '_desk_callclose_filter', False):
                    def _keep(record):
                        text = record.getMessage()
                        return not ('Disconnected:' in text
                                    and 'reason=CallClose' in text)
                    futu_log.addFilter(_keep)
                    futu_log._desk_callclose_filter = True
            except Exception:                                # noqa: BLE001
                ...
        closer = getattr(api, 'close', None)
        if not callable(closer):
            return
        try:
            closer()
        except Exception as error:                               # noqa: BLE001
            text = str(error)
            # tqsdk：`不能在协程中调用 close` → 先让 wait_update 返回再关 ✓
            # ★ 关窗口时 TargetPosTask / InsertOrderTask 还没跑完是**正常**的
            #   （天勤内部 task 随 api 一起销毁）→ 不打一屏红字 ✗
            if ('InsertOrderTask' in text or 'TargetPosTask' in text
                    or '执行超时' in text):
                return
            if '协程' in text or 'coroutine' in text.lower():
                try:
                    wait = getattr(api, 'wait_update', None)
                    if callable(wait):
                        import time as _time
                        wait(deadline=_time.time() + 0.05)
                    closer()
                    return
                except Exception:                                # noqa: BLE001
                    ...
            desk_print(f'[desk] 关闭行情源失败（{self.kind}）：{error!r}')

    def name_of(self, symbol: str) -> str:
        with self._lock:
            return self._names.get(symbol, '')

    def remember(self, mapping: dict[str, str]) -> None:
        with self._lock:
            self._names.update({str(k): str(v or '')
                               for k, v in mapping.items()})

    #: 报价里的 `datetime` 要不要按东八区平移（期货 = UTC，股票已经是本地 ✓）
    time_shift_hours = 0

    #: **报价行**的 `quote_time` 要不要平移 —— 天勤 ``Quote.datetime``
    #: 本来就是**北京时间**（tqsdk 文档原文），只有 K 线是 UTC 纳秒；
    #: 以前报价也 +8 → 「行情更新时间」比实际晚 8 小时（用户看到
    #: 18:42 显示成 02:42，以为只有隔夜缓存 ✗）。所以这里固定 0 ✓
    quote_shift_hours = 0

    def row_of(self, symbol: str, quote) -> dict:
        # ★ 天勤报价自带 `instrument_name` → 不用再发 `query_symbol_info` ✓
        #   （那个接口会把 ins_query 通道搞乱，实盘里导致后续查询 30 秒超时 ✗）
        name = self.name_of(symbol) or str(
            getattr(quote, 'instrument_name', '') or '')
        if name and not self.name_of(symbol):
            self.remember({symbol: name})
        return quote_row(symbol, name, quote,
                         shift_hours=self.quote_shift_hours)


class FuturesFeed(BaseFeed):
    """期货：天勤 ``TqApi``（模拟盘 / 实盘）"""

    kind = 'futures'
    source_id = 'tqsdk'
    channel = 'futures'
    label = '期货（天勤）'
    supports_trade = True
    #: 账户推送与行情共用一条连接 → 启用行情专属版本，防止报价 / K 线冻结被掩盖 ✓
    tracks_market_updates = True
    #: 天勤 `datetime` 是 UTC → 行情更新时间显示要 +8 ✓
    time_shift_hours = TZ_OFFSET_HOURS

    def name_of(self, symbol: str) -> str:
        """期货名称：内存 → TqApi 本地 symbols → get_quote ✓

        板块打开的图表不一定在报价页可见集合里；只靠 `_names` 会一直空，
        水印 / 商品搜索就退回代码（用户实测 2026-12-10 ✗）。
        """
        # ★ 股票 / 加密代码绝不能进天勤查询（会报“账户不支持 SSE.xxx 行情”
        #   并把整个行情泵带死 ✗）→ 这里直接返回空，交给富途 / 加密源 ✓
        from . import symbols as _symbols
        if (_looks_stock(str(symbol)) or _symbols.looks_crypto(str(symbol))):
            return ''
        name = super().name_of(symbol)
        if name:
            return name
        api = self.api
        if api is None:
            return ''
        try:
            symbols = _local_symbols(api)
            row = symbols.get(str(symbol)) if symbols else None
            name = _field_of(row, 'instrument_name') if row else ''
            if name:
                self.remember({str(symbol): name})
                return name
        except Exception:                                    # noqa: BLE001
            ...
        try:
            quote = self.spec(str(symbol))
            name = str(getattr(quote, 'instrument_name', '') or '')
            if name:
                self.remember({str(symbol): name})
        except Exception:                                    # noqa: BLE001
            ...
        return name

    def valid_symbol(self, symbol: str) -> bool:
        """过滤已下市 / 根本不存在的合约（`ag2701` 会让 TqSdk 查询报错 ✓）

        本地 symbols / 已查到的合约清单都还没有时返回 True（登录刚开始
        不拦合法新合约）；主连 `KQ.` 单独放行（本地字典里不一定有）。
        """
        symbol = str(symbol or '')
        if not symbol:
            return True
        # ★ 股票 / 加密代码不属于期货源：不查询、不订阅、不补名称 ✓
        from . import symbols as _symbols
        if _looks_stock(symbol) or _symbols.looks_crypto(symbol):
            return False
        # ★ 本地数据集名 / 其它非合约代码（`l2609_60` / `pp2609_60` / `test`）：
        #   天勤根本没有这个 instrument → 送进去只会让 `wait_update` 抛
        #   `contains non-existent instrument`，行情泵每拍告警 ✗
        #   → 这里直接拒绝，**不订阅**（本地数据只走本地图表 ✓）
        if not looks_like_contract(symbol):
            return False
        # ★ 只有行情泵明确报过“不存在”的合约才拉黑；
        #   不能拿 `_data['symbols']` 做白名单：它可能只包含本次 query
        #   的部分结果，会把缓存里的合法合约全部挡掉 → 有行但价格不更新 ✗。
        bad = getattr(self, '_bad_symbols', set())
        return not (symbol in bad or any(symbol.endswith('.' + str(item))
                                         for item in bad))

    def contracts(self, ins_class: str, exchange: str) -> list[str]:
        """合约清单（**优先本地**，不触发网络请求 ✓）

        ⚠ 实盘里 `query_quotes` / `query_cont_quotes` 会向后端发请求并
        **阻塞到 30 秒超时**（没权限 / 连接异常时）→ 以前整窗卡死 ✗。
        现在先读 `TqApi` **已经下载好的**合约字典（`api._data['symbols']`，
        `query_quotes` 内部也是从这里筛的），拿不到才退回官方接口。
        """
        api = self.api
        if api is None:
            return []
        symbols = _local_symbols(api)
        if symbols:
            rows = _filter_symbols(symbols, ins_class, exchange)
            if rows:
                self._known_symbols.update(rows)
                return rows
            # 本地字典里没有这个分类（例如本地只有 FUTURE、没有主连）
            # → 继续走异步 query_cont_quotes ✓
        try:
            # ★ 用 `start_symbols` 缓存**同一个** `SymbolList`：
            #   TqSdk 的 query 是异步的，第一次 `list(...)` 必然为空；
            #   如果每次都新建查询，下一拍还是空 → DCE/CZCE 永远 0 行 ✗。
            #   缓存后下一拍 pump 把它填满，2 秒重试就能读到 ✓。
            rows = self.start_symbols(ins_class, exchange)
            if rows is None:
                return []                    # OPTION 懒加载 ✓
            rows = list(rows or [])
            if rows:
                self._known_symbols.update(str(item) for item in rows)
            return rows
        except Exception:                                        # noqa: BLE001
            return []

    def contracts_local(self, ins_class: str,
                        exchange: str) -> list[str]:
        """本地符号字典里筛（`TqApi` 启动时就下载好了）✓"""
        symbols = _local_symbols(self.api)
        if not symbols:
            return []
        rows = _filter_symbols(symbols, ins_class, exchange)
        if rows:
            self._known_symbols.update(rows)
        return rows

    def fill_names(self, symbols: list[str]) -> None:
        """``query_symbol_info`` 补名称（合约清单一次就够 ✓）"""
        from . import symbols as _symbols
        api = self.api
        # ★ 这里也过滤 query_id（`PYSDK_api_...`）：旧缓存 / 旧名称队列
        #   可能残留它；如果传给 query_symbol_info，会再次触发
        #   `variable instrument_id ... contains non-existent instrument`
        #   → 行情泵报错、首页 / 自选 / 图表全部停在缓存 ✗
        symbols = [str(symbol) for symbol in (symbols or [])
                   if '.' in str(symbol)
                   and not str(symbol).startswith('PYSDK_')
                   and not _looks_stock(str(symbol))
                   and not _symbols.looks_crypto(str(symbol))]
        if api is None or not symbols:
            return
        gate = getattr(self, '_gate', None)
        if gate is not None and not gate.allow():
            return
        try:
            frame = self._fast_call(api.query_symbol_info, symbols)
        except Exception:                                        # noqa: BLE001
            return
        if frame is None:
            return
        mapping = {}
        try:
            for item in frame.to_dict('records'):
                mapping[str(item.get('instrument_id') or '')] = str(
                    item.get('instrument_name') or '')
        except Exception:                                        # noqa: BLE001
            return
        mapping.pop('', None)
        self.remember(mapping)


class StockFeed(BaseFeed):
    """股票：``StockApi``（富途 OpenD；``sim_account`` 决定本地模拟盘账本 ✓）

    ★ 用户 2026-12-09：「上次开了股票，这次没开 FutuOpenD，启动时后台在加载
      股票 → 启动动画卡住」——富途的 SDK 在网关没开 / 网络抖的时候**可能卡几秒**
      （不是立即拒连）。这些调用会在 desk 主线程被摸到（首页 / 切图 / 每拍刷新）
      → 主线程被占满 → 启动动画和整个界面都停 ✗
      所以股票源的**行情类**调用统一走 `_guarded()`：
      * 最多等 `CALL_TIMEOUT`（1.5s），超时就当"这次没数据"返回默认值；
      * 超时 / 抛错后 `SLOW_BACKOFF`（15s）内**直接跳过**，别每拍都去卡一次 ✓
    下单 / 撤单这类**交易**接口不套超时（用户点了就得等结果 ✓）。
    """

    kind = 'stocks'
    channel = 'stocks'
    label = '股票（富途）'
    source_id = 'futu'
    supports_trade = True

    #: 单次行情调用最多等多久（秒）——超过就当没数据，**绝不**拖住界面 ✓
    CALL_TIMEOUT = 1.5
    #: 卡过 / 报错后这段时间（秒）内直接跳过，避免每拍都卡 ✓
    SLOW_BACKOFF = 15.0
    #: 股票快照缓存有效时间：首次同步取；后续先返回缓存并后台刷新 ✓
    QUOTE_CACHE_TTL = 0.8

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._slow_until = 0.0
        #: 最近一次卡住的原因（`timeout` / 异常 repr；诊断用 ✓）
        self.last_slow_reason = ''
        self._guard_lock = threading.Lock()
        # ★ 富途 SDK 正常连接时会打两条 INFO：
        #   `_init_connect_sync: New connect ready: conn=...`
        #   看着像报错，其实只是行情 / 交易上下文建连成功。只过滤这条
        #   正常 INFO；warning / error 仍然保留 ✓
        try:
            import logging
            futu_log = logging.getLogger('FTConsoleLog')
            if not getattr(futu_log, '_desk_connect_filter', False):
                noise_at = {'last': 0.0}

                def _keep_connect(record):
                    message = record.getMessage()
                    if '_init_connect_sync: New connect ready' in message:
                        return False
                    # OpenD 关闭 / 更新时 futu 内部每 8 秒重连刷屏 → 60 秒最多
                    # 留一条（真正的断开提醒由 desk 侧统一发 ✓）
                    if ('_connect_sync: Connect fail' in message
                            or 'on_disconnect: Disconnected' in message):
                        now = time.monotonic()
                        if now - float(noise_at.get('last') or 0.0) < 60.0:
                            return False
                        noise_at['last'] = now
                    return True

                futu_log.addFilter(_keep_connect)
                futu_log._desk_connect_filter = True
        except Exception:                                    # noqa: BLE001
            ...

    def available(self) -> bool:
        """股票连接是否可用（OpenD 断开熔断后立即返回 False ✓）"""
        api = getattr(self, 'api', None)
        if api is None:
            return False
        checker = getattr(api, 'connected', None)
        if callable(checker):
            try:
                return bool(checker())
            except Exception:                                    # noqa: BLE001
                return False
        return True

    def healthy(self) -> bool:
        """连接是否已验证健康（恢复后要等 futu 调用成功才算 ✓）"""
        api = getattr(self, 'api', None)
        if api is None:
            return False
        checker = getattr(api, 'healthy', None)
        if callable(checker):
            try:
                return bool(checker())
            except Exception:                                    # noqa: BLE001
                return False
        return self.available()

    def _guarded(self, fn, default, *, timeout: Optional[float] = None):
        """跑一个 futu 行情调用：**有超时**，卡过一次就退避（见类注释）✓"""
        now = time.monotonic()
        if not self.available():
            return default
        if now < self._slow_until:
            return default
        limit = self.CALL_TIMEOUT if timeout is None else float(timeout)
        box: dict[str, Any] = {}

        def work() -> None:
            try:
                box['value'] = fn()
            except Exception as error:                           # noqa: BLE001
                box['error'] = error

        thread = threading.Thread(target=work, name='desk-stock-call',
                                  daemon=True)
        thread.start()
        thread.join(limit)
        if thread.is_alive():
            # 卡住了（网关没开 / 网络抖）→ 记下退避，往后 15s 不再尝试 ✓
            was_slow = self._slow_until > time.monotonic()
            self._slow_until = time.monotonic() + self.SLOW_BACKOFF
            self.last_slow_reason = 'timeout'
            if not was_slow:
                # 只提示一次（否则每拍刷屏 ✗）——富途网关没开时用户能看到原因
                desk_print(f'[desk] 股票行情超时（>{limit:.1f}s）→ {self.SLOW_BACKOFF:.0f}s '
                           '内跳过（FutuOpenD 开了吗？）')
            return default
        if 'error' in box:
            self._slow_until = time.monotonic() + self.SLOW_BACKOFF
            self.last_slow_reason = repr(box['error'])
            return default
        return box.get('value', default)

    def name_of(self, symbol: str) -> str:
        """名称优先走富途快照（不要求报价页 / 股票交易所页打开 ✓）"""
        name = super().name_of(symbol)
        if name:
            return name
        getter = getattr(self.api, 'name_of', None)
        if callable(getter):
            name = str(self._guarded(
                lambda: getter(str(symbol)), '') or '')
            if name:
                self.remember({str(symbol): name})
        return name

    def stock_rows(self, market: str) -> list[dict]:
        """股票清单（A 股 / 港股 / 美股；只给代码 + 名称，报价另取 ✓）"""
        from . import stocks as _stocks
        rows = self._guarded(
            lambda: _stocks.basic_rows(self.api, market), []) or []
        for item in rows:
            self.remember({item['symbol']: item.get('name') or ''})
        return [row(symbol=item['symbol'], name=item.get('name') or '')
                for item in rows]

    @staticmethod
    def _only_stocks(symbols):
        """股票源只接股票代码（`DCE.PP2701` 这类必须交给天勤 ✓）"""
        out = []
        for symbol in symbols or []:
            head = str(symbol or '').split('.')[0].upper()
            if head in ('SSE', 'SZSE', 'SH', 'SZ', 'HK', 'US', 'BSE'):
                out.append(symbol)
        return out

    def set_adjust_type(self, mode: str = 'none') -> str | None:
        """切换富途 K 线复权方式（none / qfq / hfq）✓"""
        api = getattr(self, 'api', None)
        setter = getattr(api, 'set_adjust_type', None)
        if not callable(setter):
            return None
        try:
            value = str(setter(str(mode or 'none')))
        except Exception:                                        # noqa: BLE001
            return None
        raw = getattr(self, '_kline_raw', None)
        if isinstance(raw, dict):
            raw.clear()
        return value

    def klines(self, symbol: str, cycle: int, length: int = 500):
        """非股票代码直接返回 None（**绝不**喂给富途 ✗）；带超时 ✓"""
        if not self._only_stocks([symbol]):
            return None
        return self._guarded(
            lambda: super(StockFeed, self).klines(symbol, cycle, length), None)

    def probe(self, symbol: str, cycle: int = 60) -> bool:
        """切换合约前的股票行情体检：最多 0.8 秒，拿不到 K 线返回 False ✓

        富途 OpenD 没开 / 没登录时不能把主线程卡死，也不能切过去后空白 ✗
        """
        if self.api is None or not self._only_stocks([symbol]):
            return False
        if time.monotonic() < self._slow_until:
            return False
        try:
            frame = self._guarded(
                lambda: BaseFeed.klines(self, symbol, cycle, 30), None,
                timeout=0.8)
            return frame is not None and len(frame) > 0
        except Exception:                                        # noqa: BLE001
            return False

    def _stock_quote_fetch(self, symbols: list[str]) -> dict:
        """同步取一批股票快照并写入缓存（调用方保证在有超时保护里）✓"""
        from . import stocks as _stocks
        symbols = [str(item) for item in (symbols or []) if str(item)]
        if not symbols:
            return {}
        items = self._guarded(
            lambda: _stocks.quotes(self.api, symbols), None)
        if not isinstance(items, list):
            return {}
        cache = self.__dict__.setdefault('_stock_quote_cache', {})
        now = time.monotonic()
        out = {}
        for symbol, quote in zip(symbols, items):
            if quote is None:
                continue
            cache[symbol] = (now, quote)
            out[symbol] = quote
        return out

    def _schedule_stock_quote_refresh(self, symbols: list[str]) -> None:
        """后台刷新股票快照（主线程只读缓存；同一时刻最多一个后台线程）✓"""
        symbols = [str(item) for item in (symbols or []) if str(item)]
        if not symbols:
            return
        lock = self.__dict__.get('_stock_quote_lock')
        if lock is None:
            lock = self._stock_quote_lock = threading.Lock()
        pending = self.__dict__.get('_stock_quote_pending')
        if pending is None:
            pending = self._stock_quote_pending = set()
        with lock:
            pending.update(symbols)
            if self.__dict__.get('_stock_quote_busy'):
                return
            self._stock_quote_busy = True

        def work() -> None:
            try:
                while True:
                    with lock:
                        batch = list(pending)
                        pending.clear()
                        if not batch:
                            self._stock_quote_busy = False
                            return
                    try:
                        self._stock_quote_fetch(batch)
                    except Exception:                        # noqa: BLE001
                        ...
            except Exception:                                # noqa: BLE001
                with lock:
                    self._stock_quote_busy = False

        try:
            threading.Thread(target=work, name='desk-stock-quotes',
                             daemon=True).start()
        except Exception:                                    # noqa: BLE001
            with lock:
                self._stock_quote_busy = False

    def quotes(self, symbols: list[str]) -> list[dict]:
        """股票报价：首次同步取；之后优先返回缓存，过期后台刷新 ✓

        富途 `get_market_snapshot` 在主线程同步调用可能卡到 `CALL_TIMEOUT`；
        现在缓存有效期内（`QUOTE_CACHE_TTL`）直接复用，过期只触发后台刷新，
        主线程不再每拍阻塞；首次 / 新符号仍同步取一次保证首屏有数 ✓
        """
        symbols = self._only_stocks(symbols)
        if not symbols:
            return []
        cache = self.__dict__.setdefault('_stock_quote_cache', {})
        cold = [symbol for symbol in symbols if symbol not in cache]
        if cold:
            self._stock_quote_fetch(cold)
        now = time.monotonic()
        stale = []
        for symbol in symbols:
            entry = cache.get(symbol)
            if not isinstance(entry, tuple) or len(entry) < 2:
                continue
            if now - float(entry[0] or 0.0) >= float(self.QUOTE_CACHE_TTL):
                stale.append(symbol)
        if stale:
            self._schedule_stock_quote_refresh(stale)
        out = []
        for symbol in symbols:
            entry = cache.get(symbol)
            if not isinstance(entry, tuple) or len(entry) < 2:
                continue
            try:
                out.append(self.row_of(symbol, entry[1]))
            except Exception:                                # noqa: BLE001
                ...
        return out


def offline_rows(count: int = 60) -> list[dict]:
    """离线演示数据（不连网也能看 UI ✓）"""
    rows = []
    for index in range(count):
        base = 3600.0 + index * 7.5
        rows.append(row(
            symbol=f'SHFE.demo{index:02d}', name=f'演示{index:02d}',
            last=base, bid_price1=base - 1, bid_volume1=3 + index % 5,
            ask_price1=base + 1, ask_volume1=2 + index % 4,
            upper_limit=base * 1.1, lower_limit=base * 0.9,
            chg=index - count / 2, chg_pct=(index - count / 2) / 10.0,
            volume=10000 + index * 137, open=base - 3, high=base + 12,
            low=base - 9, pre_close=base - 5, pre_settlement=base - 4,
            quote_time='09:31:00', price_tick=0.5,
        ))
    return rows


#: 天勤合约代码：`SHFE.rb2601` / `DCE.a2601&a2605` / `KQ.m@DCE.i` / 裸代码 `rb2601` ✓
_CONTRACT_RE = re.compile(r'^[A-Za-z]{2,8}\.[^\s]+$')
#: 裸代码（旧代码 / 旧缓存里偶尔只写 `ag2612`）：1~3 位字母 + 3~4 位数字 ✓
_BARE_CONTRACT_RE = re.compile(r'^[A-Za-z]{1,3}\d{3,4}$')


def looks_like_contract(symbol: str) -> bool:
    """是否像**合约代码**（能交给 TqSdk 订阅）✓

    ★ 本地数据集名字（`l2609_60` / `pp2609_60` / `test`）**不像**合约：
      它们只在本地图表里读 CSV，天勤那侧根本查不到 →
      `get_quote('l2609_60')` 会让 `wait_update` 抛
      `contains non-existent instrument: l2609_60`，行情泵每拍告警 ✗
      （用户 2026-12-23：首页「最近打开」里有本地数据 → 日志刷这条 warning）
    """
    text = str(symbol or '').strip()
    if not text:
        return False
    if '.' in text:
        return bool(_CONTRACT_RE.match(text))
    return bool(_BARE_CONTRACT_RE.match(text))


def pick_feed(feeds: list[BaseFeed], symbol: str) -> BaseFeed | None:
    """按代码路由到行情源（`SHFE.` → 期货，`SSE.`/`HK.` → 股票，
    `BINANCE.` → 加密 ✓）

    ★ 股票 / 加密代码**绝不**退回到期货源：天勤 `get_quote('BINANCE.BTCUSDT')`
      会报 `non-existent instrument`，把整个行情泵带死 ✗。
    """
    from . import symbols as _symbols

    symbol = str(symbol or '')
    channel = _symbols.owner_of(symbol)
    for feed in feeds or []:
        if not feed.available():
            continue
        # ★ 同通道按 `feeds` 顺序取第一个 → 期货「天勤 vs CTP」的优先级
        #   就由列表顺序决定（默认天勤在前 ✓）
        if str(getattr(feed, 'channel', getattr(feed, 'kind', ''))) == channel:
            return feed
    # ★ 用户 2026-12-25：股票源（富途 OpenD）没连 → `US.AAPL` / `HK.00700` /
    #   `TSE.7203` / `TW.2330` … 退到「全球（Yahoo）」兜底（延迟 15~30 分钟）
    #   **只认本源 `valid_symbol()` 说能取的** → 期货代码不会被送来（`SHFE.rb`
    #   的 `valid_symbol` 是 False）✓
    if channel != 'global':
        for feed in feeds or []:
            if not feed.available():
                continue
            if str(getattr(feed, 'channel', '')) != 'global':
                continue
            try:
                if feed.valid_symbol(symbol):
                    return feed
            except Exception:                                # noqa: BLE001
                continue
    # 这一类源没连（或没装）→ 股票 / 加密 / 全球 返回 None，
    # 界面用缓存 / 演示数据 ✓
    # ★ 绝不能回落到期货源：`GLOBAL.SPX` 送进天勤会报
    #   `non-existent instrument`，把行情泵带死 ✗（用户 2026-12-23 同款事故）
    if channel in ('stocks', 'crypto', 'global', 'fx', 'mt5'):
        return None
    # 期货 / 未知前缀：沿用旧兜底（任何可用的**期货系**源）✓
    # ★ 用户 2026-12-25：以前是「任何可用源」→ 天勤没连时会拿**只读的全球（Yahoo）**
    #   或加密源去顶期货单（`get_kline_serial` 全炸 / Yahoo 404）✗ → 排除掉 ✓
    _other = ('global', 'fx', 'mt5', 'ib', 'stocks', 'crypto')
    for feed in feeds or []:
        if not feed.available():
            continue
        if str(getattr(feed, 'channel', getattr(feed, 'kind', ''))) in _other:
            continue
        return feed
    return None


#: 股票市场前缀（desk 里股票统一写成 `SSE.` / `SZSE.` / `HK.` / `US.` ✓；
#: 早期还有 `SH.` / `SZ.` 的写法，一起认）
STOCK_MARKETS = ('SSE', 'SZSE', 'BSE', 'SH', 'SZ', 'HK', 'US')


def _looks_stock(symbol: str) -> bool:
    """`SSE.600000` / `HK.00700` / `US.AAPL` → 股票 ✓

    ⚠ 以前只认 `SH/SZ/HK/US`，而 desk 的股票代码前缀是 **`SSE.` / `SZSE.`** ——
    于是股票单被路由到**天勤**（期货）接口下单（用户实测：股票成交跑到期货 ✗）
    """
    head = str(symbol or '').split('.')[0].upper()
    return head in STOCK_MARKETS


#: 时区平移缓存（只存 datetime 列，不持有原始 frame）
_TZ_SHIFT_CACHE: dict = {}
_TZ_SHIFT_LOCK = threading.Lock()


def shift_timezone(frame, offset_hours: int | None = None):
    """把 ``datetime``（纳秒 UTC）平移成**东八区**（浅层新帧，失败则原样返回 ✓）

    优化：以前每拍都 ``frame.copy()`` 整张表 + ``pd.to_numeric``，真实行情下
    活跃 tab 每 500ms 都深拷贝一次 K 线（8 档列 × 上千行）。时区只依赖
    datetime 列：缓存平移后的 datetime（按 frame 身份 / 长度 / 首尾时间戳），
    其他列用共享结构的新帧，既正确避免改到 tqsdk 原始 serial，又省掉深拷贝 ✓
    """
    if frame is None or not hasattr(frame, 'columns'):
        return frame
    if 'datetime' not in getattr(frame, 'columns', ()):
        return frame
    hours = TZ_OFFSET_HOURS if offset_hours is None else int(offset_hours)
    if not hours:
        return frame
    try:
        import pandas as pd

        # 缓存键含 id / 行数 / 首尾时间戳：新增 bar 或换合约都会失效
        column = frame['datetime']
        length = int(len(frame))
        first = column.iloc[0] if length else None
        last = column.iloc[-1] if length else None
        sig = (id(frame), length, first, last, hours)
        cache_key = (id(frame), hours)
        cached = _TZ_SHIFT_CACHE.get(cache_key)
        if cached is not None and cached[0] == sig:
            shifted = cached[1]
        else:
            shifted = pd.to_numeric(column, errors='coerce') \
                + hours * 3600 * 10 ** 9
            with _TZ_SHIFT_LOCK:
                _TZ_SHIFT_CACHE[cache_key] = (sig, shifted)
                if len(_TZ_SHIFT_CACHE) > 64:
                    for stale in list(_TZ_SHIFT_CACHE)[:-48]:
                        _TZ_SHIFT_CACHE.pop(stale, None)
        return frame.assign(datetime=shifted.to_numpy(copy=False))
    except Exception as error:                                   # noqa: BLE001
        desk_print(f'[desk] 时区平移失败（保持原样）: {error!r}')
        return frame
