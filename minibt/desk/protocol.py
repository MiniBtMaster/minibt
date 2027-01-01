"""desk 与 JS 之间的协议：**补丁下发** + **命令上报**。

* Python → JS：一条 JS 语句 ``window.__desk.applyPatch({...})``
* JS → Python：``window.callbackFunction('desk_~_<json>')``
  → :class:`~minibt.desk.app.Desk` 按 ``cmd`` 分发
"""
from __future__ import annotations  # noqa

import json
import math
import os
import threading
from typing import Any, Callable, Optional
from collections.abc import Iterable

from .i18n import LocalizedText, apply_fields

try:
    import orjson as _orjson
except Exception:                                            # noqa: BLE001
    _orjson = None

#: 显式禁用（排查 / 对比基准）：`MINIBT_DESK_ORJSON=0`
_ORJSON_DISABLED = str(os.environ.get('MINIBT_DESK_ORJSON') or '').strip() \
    .lower() in ('0', 'false', 'no', 'off')

#: 高频可去重补丁类型（内容完全相同时跳过编码 / 下发；带 force 的除外）
DEDUPE_PATCH_TYPES = frozenset({'book', 'position', 'orders'})


class PatchDeduper:
    """后台发送线程用的补丁去重器（只保存 (len, hash) 指纹，不存完整 JSON）✓"""

    def __init__(self, max_keys: int = 512):
        self.max_keys = max(32, int(max_keys or 512))
        self._cache: dict = {}
        self._lock = threading.Lock()

    def unchanged(self, patch: Any) -> bool:
        if not isinstance(patch, dict):
            return False
        if str(patch.get('type') or '') not in DEDUPE_PATCH_TYPES:
            return False
        if patch.get('force'):
            return False
        try:
            key = (
                str(patch.get('type') or ''),
                str(patch.get('page') or ''),
                str(patch.get('symbol') or ''),
                str(patch.get('cell')
                    if patch.get('cell') is not None else ''),
                str(patch.get('account') or ''),
            )
            text = _dumps(patch)
            fingerprint = (len(text), hash(text))
            with self._lock:
                if self._cache.get(key) == fingerprint:
                    return True
                self._cache[key] = fingerprint
                if len(self._cache) > self.max_keys:
                    for stale in list(self._cache)[:self.max_keys // 4]:
                        self._cache.pop(stale, None)
            return False
        except Exception:                                        # noqa: BLE001
            return False

    def reset(self) -> None:
        with self._lock:
            self._cache.clear()

#: 回调名（JS 侧固定用它，见 `jslib/src/desk/transport.ts`）
CALLBACK = 'desk'

#: 一次 ``rows`` 补丁最多多少行（首屏分块推送，避免 1~2 MB 卡住渲染 ✓）
ROWS_CHUNK = 500


def encode_patch(patch: dict[str, Any]) -> str:
    """补丁 → 可直接 ``run_script`` 的语句（紧凑 JSON ✓）

    ⚠ 标准 ``json.dumps`` 会写出 ``NaN`` / ``Infinity`` 这种**非法 JSON**：
    Qt 壳是 ``run_script``（JS 能认 NaN），但**浏览器壳 / SSE** 走的是
    ``JSON.parse`` → 一个 NaN 就让**整批补丁丢掉**（前端像卡死一样 ✗）。
    所以这里用 ``allow_nan=False`` 先试；只有真的含 NaN 才走清洗（平时零开销 ✓）。
    """
    return 'window.__desk.applyPatch(%s);' % _dumps(patch)  # noqa


def _dumps(payload: Any) -> str:
    """紧凑 JSON；含 NaN / inf 时自动转成 ``null`` ✓

    优先 ``orjson``（已安装时快 3~6×）；它原生把 NaN/inf 写成 ``null``、
    且支持 ``default=str`` + 非字符串 key，语义与标准库清洗路径一致。
    遇到不支持的边界类型 / 递归过深时回退标准库，保证行为不变 ✓
    """
    if _orjson is not None and not _ORJSON_DISABLED:
        try:
            return _orjson.dumps(
                payload, default=str,
                option=_orjson.OPT_NON_STR_KEYS).decode('utf-8')
        except Exception:                                    # noqa: BLE001
            pass
    try:
        return json.dumps(payload, ensure_ascii=False, default=str,
                          allow_nan=False, separators=(',', ':'))
    except (TypeError, ValueError):
        return json.dumps(_json_safe(payload), ensure_ascii=False,
                          default=str, allow_nan=False,
                          separators=(',', ':'))


def _loads(text: Any) -> Any:
    """JSON 解析：优先 ``orjson.loads``，异常 / 旧格式回退标准库 ✓"""
    if _orjson is not None and not _ORJSON_DISABLED:
        try:
            return _orjson.loads(text)
        except Exception:                                    # noqa: BLE001
            pass
    return json.loads(text)


def _json_safe(value: Any) -> Any:
    """递归把 NaN / inf 转成 ``None``（dict / list / tuple 都能处理 ✓）"""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def encode_command(payload: Any) -> str:
    """命令载荷 → ``callbackFunction`` 字符串（``desk_~_<json>``）"""
    return '%s_~_%s' % (CALLBACK, _dumps(payload))  # noqa


def decode_command(message: str) -> dict[str, Any]:
    """``desk_~_{"cmd":…}`` → dict（坏消息 → 空 dict ✓）"""
    text = str(message or '')
    marker = CALLBACK + '_~_'
    if text.startswith(marker):  # noqa
        text = text[len(marker):]
    try:
        payload = _loads(text)
    except (TypeError, ValueError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def chunked(items: Iterable[Any], size: int = ROWS_CHUNK) -> list[list]:
    """切块（首屏 6496 行 → 13 块 ✓）"""
    out: list[list] = []
    block: list = []
    for item in items:
        block.append(item)
        if len(block) >= int(size):
            out.append(block)
            block = []
    if block:
        out.append(block)
    return out


def patch_boot(theme: str = 'graphite', title: str = 'minibt桌面端',
               markets: Any = None, home: bool = False,
               version: str = '') -> dict[str, Any]:
    """`home=True` → 启动直接打开首页（只有**命令行带账号登录**时才为真 ✓）

    ``version`` = ``minibt.__version__``（设置 → 关于里显示，用户 2026-12-08：
    以前前端写死 1.3.3，实际版本是 1.4.0 ✗）
    """
    payload: dict[str, Any] = {'type': 'boot', 'theme': theme, 'title': title,
                               'markets': markets or {}, 'home': bool(home)}
    if version:
        payload['version'] = str(version)
    return payload


def patch_markets(markets: Any) -> dict[str, Any]:
    """连接状态变了（登录期货 / 连上富途 → 首页数据源 + 菜单立刻更新 ✓）"""
    return {'type': 'markets', 'markets': dict(markets or {})}


def patch_login(kind: str = 'futures', state: str = 'idle',
                ok: Optional[bool] = None, text: str = '',  # noqa
                saved: Any = None, *, i18n_key: str = '',
                params: Optional[dict] = None) -> dict[str, Any]:
    """登录状态（`pending` 登录中 / `ok` / `error` / `test` 测网关 ✓）"""
    patch: dict[str, Any] = {'type': 'login', 'kind': str(kind),
                             'state': str(state), 'text': ''}
    apply_fields(patch, 'text', value=text, i18n_key=i18n_key, params=params)
    if ok is not None:
        patch['ok'] = bool(ok)
    if saved is not None:
        patch['saved'] = dict(saved)
    return patch


def patch_chips(items, current: str = '', exchanges: bool = False) -> dict[str, Any]:
    return {'type': 'exchanges' if exchanges else 'types',
            'items': list(items or []), 'current': str(current or '')}


def patch_categories(items, current: str = '') -> dict[str, Any]:
    """「市场」chips（期货 / 股票 / 加密货币）

    ⚠ 类型名**不能**叫 `markets` —— 那个已经是「行情源连接状态」
      （`patch_markets`），撞名会让首页误判在线状态 ✗
    """
    return {'type': 'categories', 'items': list(items or []),
            'current': str(current or '')}


def patch_rows_loading(text: str = '正在加载合约…', *,
                       i18n_key: str = '',
                       params: Optional[dict] = None) -> dict[str, Any]:
    """报价表进入「加载中」（前端空表文案 + 状态栏 ✓）"""
    patch: dict[str, Any] = {'type': 'rows_loading'}
    return apply_fields(patch, 'text', value=text,
                        i18n_key=i18n_key, params=params)


def patch_rows(rows, replace: bool = True) -> dict[str, Any]:
    return {'type': 'rows', 'rows': list(rows or []), 'replace': bool(replace)}


def patch_rows_update(rows) -> dict[str, Any]:
    return {'type': 'rows_update', 'rows': list(rows or [])}


def patch_open_tab(symbol: str, name: str = '',
                   cycle: int | None = None) -> dict[str, Any]:
    return {'type': 'open_tab', 'symbol': symbol, 'name': name, 'cycle': cycle}


def patch_main_symbols(symbols) -> dict[str, Any]:
    """当前各交易所期货主力合约（真实合约代码，用于右上角 M 标记）✓"""
    return {'type': 'main_symbols',
            'symbols': sorted({str(item) for item in (symbols or []) if item})}


def patch_close_tab(symbol: str, page: str = '') -> dict[str, Any]:
    patch: dict[str, Any] = {'type': 'close_tab', 'symbol': symbol}
    if page:
        patch['page'] = page
    return patch


def patch_kline(symbol: str, bars, replace: bool = True) -> dict[str, Any]:
    return {'type': 'kline', 'symbol': symbol, 'bars': list(bars or []),
            'replace': bool(replace)}


def patch_toast(text: str, level: str = 'info', actions=None,
                detail: str = '', placement: str = '', *,
                i18n_key: str = '',
                params: Optional[dict] = None) -> dict[str, Any]:
    """轻提示（``actions`` = 按钮，``detail`` = 小字/悬浮完整路径，
    ``placement='top'`` = 顶部中间（切换合约失败等关键提醒 ✓））

    ``text`` 可为 :class:`~minibt.desk.i18n.LocalizedText`（``t(...)``），
    或显式传 ``i18n_key`` / ``params`` → 下发 ``i18nKey + params + text``。
    """
    patch: dict[str, Any] = {'type': 'toast', 'level': level}
    apply_fields(patch, 'text', value=text, i18n_key=i18n_key, params=params)
    if actions:
        patch['actions'] = [
            {**item, **({'label': str(item['label'])}
                        if isinstance(item.get('label'), LocalizedText) else {})}
            if isinstance(item, dict) else item
            for item in list(actions)
        ]
    if detail:
        patch['detail'] = str(detail)
    if placement in ('top', 'bottom'):
        patch['placement'] = placement
    return patch


def patch_status(text: str, *, i18n_key: str = '',
                 params: Optional[dict] = None) -> dict[str, Any]:
    patch: dict[str, Any] = {'type': 'status'}
    return apply_fields(patch, 'text', value=text,
                        i18n_key=i18n_key, params=params)


def patch_alert(title: Any = '提示', message: Any = '', detail: str = '',
                level: str = 'warning', *, i18n_key: str = '',
                params: Optional[dict] = None) -> dict[str, Any]:
    """模态提醒（体检不通过 / 策略错误等需要用户处理的错误 ✓）。"""
    patch: dict[str, Any] = {'type': 'alert', 'level': str(level or 'warning'),
                             'title': '', 'message': '', 'detail': ''}
    patch['title'] = str(title or '提示')
    if isinstance(title, LocalizedText):
        patch['titleI18nKey'] = title.template
        patch['titleParams'] = dict(title.params)
    apply_fields(patch, 'message', value=message, i18n_key=i18n_key,
                 params=params)
    patch['detail'] = str(detail or '')
    return patch


def to_seconds(value) -> int:
    """时间 → **unix 秒**（行情纳秒 int / `pd.Timestamp` / `datetime64` / `datetime` 都认 ✓）

    ⚠ `int(pd.Timestamp(...))` / `int(np.datetime64(...))` 会抛 `TypeError` ——
    以前各处直接 ``int(value) // 1_000_000_000`` 只对「天勤纳秒 int」有效，
    遇到 `LocalDatas` / CSV（`datetime64[ns]` → `.tolist()` 是 `Timestamp`）就
    全部变成 **0** → 指标 / 策略线的时间全是 1970，图上什么也画不出来 ✗。
    """
    if value is None:
        return 0
    candidates = []
    stamp = getattr(value, 'value', None)      # pd.Timestamp 的纳秒 ✓
    if stamp is not None and not isinstance(value, (int, float)):
        candidates.append(stamp)
    candidates.append(value)                   # 天勤纳秒 int ✓
    try:
        import pandas as _pd
        # datetime64 / datetime ✓
        candidates.append(_pd.Timestamp(value).value)
    except Exception:                                            # noqa: BLE001
        ...
    for candidate in candidates:
        try:
            seconds = int(candidate) // 1_000_000_000
        except (TypeError, ValueError, OverflowError):
            continue
        if seconds >= MIN_VALID_SECONDS:       # nan / NaT / 1970 年 → 无效 ✓
            return seconds
    return 0


#: 有效 K 线时间戳的下限（1980-01-01）——
#: 天勤 `get_kline_serial` 刚建好时是一张**定长占位表**（``datetime = 0``），
#: 而 `shift_timezone` 会统一 +8h → ``0`` 变成 ``28800``（1970-01-01 08:00）：
#: `seconds > 0` 拦不住 → 占位行被当成 10000 根真实 K 线推给图表，
#: LWC 看它们时间全一样 → **图上只剩一根 K 线 / 一根成交量，时间轴 1970** ✗
#: （用户 2026-12-26 实测）
MIN_VALID_SECONDS = 315_532_800


def _seconds_from_values(values, np) -> Any:
    """numpy 一维值 → unix 秒 int64（占位 / NaN / NaT = 0）✓"""
    try:
        array = np.asarray(values)
        kind = array.dtype.kind
        if kind == 'M':
            raw = array.astype('datetime64[ns]').astype('int64', copy=False)
            seconds = raw // 1_000_000_000
        elif kind in 'iu':
            raw = array.astype('int64', copy=False)
            seconds = raw // 1_000_000_000
        elif kind == 'f':
            seconds = np.zeros(len(array), dtype='int64')
            finite = np.isfinite(array)
            if finite.any():
                try:
                    ints = array[finite].astype('int64')
                except Exception:                                # noqa: BLE001
                    ints = np.array([
                        int(float(value)) for value in array[finite]
                    ], dtype='int64')
                seconds[finite] = ints // 1_000_000_000
        else:
            return np.asarray(
                [to_seconds(value) for value in array.tolist()],
                dtype='int64')
        seconds = seconds.astype('int64', copy=True)
        if len(seconds):
            seconds[seconds <= 0] = 0
        return seconds
    except Exception:                                            # noqa: BLE001
        try:
            return np.asarray(
                [to_seconds(value) for value in list(values)],
                dtype='int64')
        except Exception:                                        # noqa: BLE001
            return np.zeros(0, dtype='int64')


def frame_seconds_array(column):
    """日期列 → numpy int64 秒数组（供 bars / 占位过滤直接向量化 ✓）"""
    try:
        import numpy as np
        import pandas as pd
        values = (column.to_numpy(copy=False)
                  if isinstance(column, pd.Series) else np.asarray(column))
        return _seconds_from_values(values, np)
    except Exception:                                            # noqa: BLE001
        try:
            import numpy as np
            return np.asarray(
                [to_seconds(value) for value in list(column)],
                dtype='int64')
        except Exception:                                        # noqa: BLE001
            import numpy as np
            return np.zeros(0, dtype='int64')


def frame_seconds(column) -> list[int]:
    """日期列 → unix 秒（向量化；占位 / NaN / 无效 = 0）✓

    兼容天勤纳秒 int、pandas ``datetime64`` / ``Timestamp`` 和 CSV 时间列；
    ``bars_from_frame`` / 指标 ``_stamps`` / ``drop_placeholder_bars`` 共用。
    """
    try:
        return [int(value) for value in frame_seconds_array(column)]
    except Exception:                                            # noqa: BLE001
        try:
            return [to_seconds(value) for value in list(column)]
        except Exception:                                        # noqa: BLE001
            return []


def drop_placeholder_bars(frame):
    """丢掉天勤的**占位行**（datetime 无效 / 收盘价是 NaN）→ 只留真实 K 线 ✓

    天勤 ``get_kline_serial`` 返回**定长表**：还没到的行 ``datetime = 0``、OHLC
    全是 NaN。图表走 :func:`bars_from_frame` 已经把占位行丢掉（蜡烛正常 ✓），
    但**指标**以前是直接拿这张原始表算的：

    * 指标尾部多出一堆「时间 0 / 值 NaN」的点 → LWC ``setData`` 要求时间递增
      → 抛错 → **整条线画不出来**；
    * 图例取最后一个点 = ``null`` → 前端 ``Number(null)`` = 0 → 一直显示
      ``0.000``（用户 2026-12-17：布局1 格 1 的 ``kand.sma`` 只剩标签、值
      0.000、图上没有均线 ✗）。

    所以指标计算前统一过滤一次 ✓（本地 CSV / 回放 / 策略线的 frame 本来就没有
    占位行 → 原样返回，不额外拷贝 ✓）
    """
    if frame is None or not hasattr(frame, 'columns') or len(frame) == 0:
        return frame
    if 'datetime' not in frame.columns:
        return frame
    try:
        import pandas as _pd
    except Exception:                                        # noqa: BLE001
        return frame
    try:
        seconds = frame_seconds_array(frame['datetime'])
    except Exception:                                            # noqa: BLE001
        return frame
    try:
        import numpy as np
        valid = np.asarray(seconds, dtype='int64') > 0
        if 'close' in frame.columns:
            closes = _pd.to_numeric(frame['close'], errors='coerce').to_numpy(
                dtype='float64')
            valid = valid & np.isfinite(closes)
    except Exception:                                            # noqa: BLE001
        return frame
    keep = np.flatnonzero(valid)
    if len(keep) == len(seconds):
        return frame                                  # 全是真实 K 线 → 不动 ✓
    if not len(keep):
        return frame.iloc[:0]                         # 整张表都是占位行 → 空 ✓
    return frame.iloc[keep]


def _dedupe_bars(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """第 62 轮：输出严格递增且时间唯一的 K 线（重复时间保留最新）✓

    天勤历史窗口在换月 / 集合竞价边界偶发同一 datetime 两行（第 61 轮探针
    实见 3002 根含 2 个重复时间）；前端已兜底，但源头也不该把重复条数推过去。
    """
    out: list[dict[str, Any]] = []
    pos: dict[int, int] = {}
    last = 0
    for bar in bars:
        try:
            stamp = int(bar.get('time'))
        except (TypeError, ValueError):
            continue
        if not out or stamp > last:
            pos[stamp] = len(out)
            out.append(bar)
            last = stamp
        elif stamp == last:
            out[-1] = bar                 # 同时间 → 保留最新 ✓
        elif stamp in pos:
            out[pos[stamp]] = bar         # 乱序重复 → 覆盖原槽，顺序不变 ✓
    return out


def bars_from_frame(frame, bar_count: int = 0) -> list[dict[str, Any]]:
    """K 线 DataFrame → JS 的 ``{time, open, high, low, close, volume}`` ✓

    ``time`` 用**秒**（LWC 认 unix 秒；天勤给的是**纳秒** ✓）。

    ⚠ 天勤的 ``get_kline_serial`` 在数据还没到之前会返回一个**定长占位表**
    （``datetime = 0``，OHLC 全是 NaN；desk 用 ``_fast_call`` 不阻塞 UI，
    所以首拍拿到的就是这个）。以前这些占位行被当成 K 线推送：

      * 时间全是 0 / 价格是 NaN → LWC ``setData`` 直接报错 / 只画出 1~2 根；
      * 之后长度一直是 ``width``（占位行的数量）不变，后端便不再全量重推
        → 图表“打开只显示 2 根 K 线”就卡住了（用户实测 ✗）。

    所以这里直接**丢掉占位行**（时间无效 / 收盘价 NaN）✓。
    """
    # ⚠ `len(SimpleNamespace)` 会抛 TypeError（富途某些路径把 quote 当 frame 传
    #   进来 → 刷新节拍每 0.5s 报一次「刷新失败」✗）→ 先确认是表格 ✓
    if frame is None or not hasattr(frame, 'to_dict'):
        return []
    try:
        if len(frame) == 0:
            return []
    except TypeError:
        return []
    try:
        import numpy as np
        import pandas as pd
    except Exception:                                            # noqa: BLE001
        return _bars_from_frame_rows(frame, bar_count)
    if not isinstance(frame, pd.DataFrame):
        return _bars_from_frame_rows(frame, bar_count)
    try:
        if len(frame) == 0 or 'datetime' not in frame.columns \
                or 'close' not in frame.columns:
            return []
        length = len(frame)
        start = 0
        if bar_count:
            tail = int(bar_count)
            if tail <= 0:
                return []
            start = max(0, length - tail)
        if start >= length:
            return []

        def float_column(values):
            try:
                array = values.to_numpy(copy=False)
                if array.dtype.kind in 'iuf':
                    if array.dtype.kind == 'f' and array.dtype.itemsize == 8:
                        return array
                    return array.astype('float64', copy=False)
            except Exception:                                    # noqa: BLE001
                pass
            return pd.to_numeric(values, errors='coerce').to_numpy(
                dtype='float64')

        try:
            stamp_values = frame['datetime'].to_numpy(copy=False)[start:]
        except Exception:                                        # noqa: BLE001
            stamp_values = frame_seconds_array(
                frame['datetime'].iloc[start:])
        seconds = _seconds_from_values(stamp_values, np)
        # ★ 1970 年那种（占位行被 +8h 平移成 28800）一律作废 ✓
        if len(seconds):
            seconds = np.where(seconds < MIN_VALID_SECONDS, 0, seconds)
        close_all = float_column(frame['close'])
        if len(close_all) != length or len(seconds) != length - start:
            return _bars_from_frame_rows(frame, bar_count)
        close = close_all[start:]
        valid = (seconds > 0) & np.isfinite(close)
        if not valid.any():
            return []

        def field(name: str):
            if name not in frame.columns:
                return None
            values = float_column(frame[name])
            if len(values) != length:
                return None
            values = values[start:]
            if len(values) != len(close):
                return None
            return np.where(np.isfinite(values), values, 0.0)

        opens = field('open')
        highs = field('high')
        lows = field('low')
        volumes = field('volume')
        out: list[dict[str, Any]] = []
        for index in np.flatnonzero(valid):
            out.append({
                'time': int(seconds[index]),
                'open': float(opens[index]) if opens is not None else 0.0,
                'high': float(highs[index]) if highs is not None else 0.0,
                'low': float(lows[index]) if lows is not None else 0.0,
                'close': float(close[index]),
                'volume': float(volumes[index]) if volumes is not None else 0.0,
            })
        return _dedupe_bars(out)
    except Exception:                                            # noqa: BLE001
        return _bars_from_frame_rows(frame, bar_count)


def _bars_from_frame_rows(frame, bar_count: int = 0) -> list[dict[str, Any]]:
    """逐行兜底（非 pandas / 列类型异常时保持旧行为 ✓）"""
    rows = frame.tail(int(bar_count)).to_dict('records') if bar_count else \
        frame.to_dict('records')
    out: list[dict[str, Any]] = []
    for item in rows:
        stamp = item.get('datetime')
        if stamp is None:
            continue
        seconds = to_seconds(stamp)
        if not seconds:
            continue                      # NaN / 非数字 → 占位行 ✓
        if seconds <= 0:
            continue                      # 占位行（datetime = 0）✓
        if seconds < MIN_VALID_SECONDS:
            continue                      # 1970 年（时区平移后的占位行）✓
        close = _finite(item.get('close'))
        if close is None:
            continue                      # 没有成交价的占位行 ✓
        out.append({'time': seconds,
                    'open': _finite(item.get('open')) or 0.0,
                    'high': _finite(item.get('high')) or 0.0,
                    'low': _finite(item.get('low')) or 0.0,
                    'close': close,
                    'volume': _finite(item.get('volume')) or 0.0})
    return _dedupe_bars(out)


def _finite(value):
    """数值字段：``None`` / NaN / inf → ``None``（JSON 不能出现 NaN ✗）"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def valid_bars(frame, bar_count: int = 0) -> int:
    """这一帧里**真正有数据的** K 线根数（占位行不算 ✓）

    天勤那张表长度是**定长**（= 请求宽度），占位行会被真实数据从尾部逐步
    顶替；所以「根数变没变」不能看 ``len(frame)``，要看这个 ✓。
    """
    return len(bars_from_frame(frame, bar_count))


#: 右键周期菜单（与 `jslib/src/desk/chart-page.ts` 的 CYCLES 对齐 ✓）
PERIOD_MENU = (
    (30, '30秒'), (60, '1分'), (300, '5分'), (900, '15分'),
    (1800, '30分'), (3600, '1时'), (86400, '1日'),
)


def patch_preview(data: Optional[dict[str, Any]] = None,  # noqa
                  x: int = 0, y: int = 0, hide: bool = False) -> dict[str, Any]:
    """左键「合约概览」气泡（``hide=True`` → 关掉 ✓）"""
    return {'type': 'preview', 'data': data or {}, 'x': int(x), 'y': int(y),
            'hide': bool(hide)}


def patch_menu(x: int, y: int, symbol: str = '', name: str = '',
               items=None) -> dict[str, Any]:
    """右键菜单（点某项 → 前端直接 ``open_chart``，不用再来回 ✓）

    默认结构：``打开图表`` + ``周期 ›``（二级菜单里放所有周期 ✓）
    """
    return {'type': 'menu', 'x': int(x), 'y': int(y),
            'symbol': str(symbol or ''), 'name': str(name or ''),
            'items': list(items if items is not None else
                          default_menu_items())}


def default_menu_items() -> list[dict[str, Any]]:
    """行情报价右键菜单：打开图表 + 周期（**二级菜单** ✓）"""
    return [
        {'label': '打开图表', 'cycle': None},
        {'label': '周期', 'submenu': [
            {'label': label, 'cycle': cycle}
            for cycle, label in PERIOD_MENU]},
    ]


def patch_close_menu() -> dict[str, Any]:
    return {'type': 'close_menu'}


def patch_ticker(items) -> dict[str, Any]:
    return {'type': 'ticker', 'items': list(items or [])}


def make_router(table: dict[str, Callable]) -> Callable[[str], Any]:
    """命令表 → ``router(message)``（未知命令返回 None，不抛错 ✓）"""
    def dispatch(message: str):
        payload = decode_command(message)
        if not payload:
            return None
        handler = table.get(str(payload.get('cmd') or ''))
        if handler is None:
            return None
        return handler(payload.get('payload') if 'payload' in payload
                       else payload)
    return dispatch
