"""交易时段 / 收盘状态识别（国内精确 + 国外按交易所时区 + 未知保守）。

只做**展示层 / 提示层**判断，不参与下单 / 回测逻辑。核心 API：

* :func:`market_of`：代码 → 市场大类（cn_futures / cn_stock / hk_stock /
  us_stock / crypto / global_futures / unknown）
* :func:`session_state`：给定代码与时间 → 是否开市、收盘时段 key、下一开盘时间
* :func:`closed_reason`：给前端状态条用的中文提示（含收盘 / 下一开盘时间）

国内期货按交易所 + 品种区分日盘 / 夜盘（夜盘跨午夜）；股票 / 港股 / 美股
按交易所本地时区（美股自动处理夏令时）；加密 24/7；外盘期货 / 未知品种
不硬猜，返回 ``open=None`` 让调用方使用保守提示（不误报「休市」）。
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import threading
from typing import Any

try:                                                    # pragma: no cover - fallback
    from zoneinfo import ZoneInfo
except Exception:                                       # noqa: BLE001
    ZoneInfo = None  # type: ignore[assignment]

_CN_TZ = _dt.timezone(_dt.timedelta(hours=8))


def _us_tz():
    if ZoneInfo is not None:
        try:
            return ZoneInfo('America/New_York')
        except Exception:                               # noqa: BLE001
            ...
    # Windows 没装 tzdata 时的兜底：按美东夏令时规则（3 月第二个周日 ~
    # 11 月第一个周日）动态切换 UTC-4 / UTC-5 ✓
    class _UsEastern(_dt.tzinfo):
        def utcoffset(self, dt):
            year = dt.year if dt else 1970
            # 3 月第二个周日 02:00 → 11 月第一个周日 02:00
            mar = _dt.datetime(year, 3, 1)
            second_sun = mar + _dt.timedelta(
                days=(6 - mar.weekday()) % 7 + 7)
            nov = _dt.datetime(year, 11, 1)
            first_sun = nov + _dt.timedelta(days=(6 - nov.weekday()) % 7)
            naive = dt.replace(tzinfo=None) if dt else _dt.datetime(1970, 1, 1)
            return _dt.timedelta(hours=-4 if second_sun <= naive < first_sun
                                 else -5)

        def dst(self, dt):
            return self.utcoffset(dt) - _dt.timedelta(hours=-5)

        def tzname(self, dt):
            return 'EDT' if self.dst(dt).total_seconds() else 'EST'

    return _UsEastern()


_US_TZ = _us_tz()

#: 默认交易所时区（G4：可被 register_session_override / 配置文件覆盖 ✓）
DEFAULT_TIMEZONES: dict[str, str] = {
    'cn_futures': 'Asia/Shanghai',
    'cn_stock': 'Asia/Shanghai',
    'hk_stock': 'Asia/Hong_Kong',
    'us_stock': 'America/New_York',
    # ---- 2026-12-25：日本 / 英国 / 欧洲 三个股票市场 ----
    'jp_stock': 'Asia/Tokyo',
    'tw_stock': 'Asia/Taipei',
    'uk_stock': 'Europe/London',
    'eu_stock': 'Europe/Berlin',
    'crypto': 'UTC',
    'global_futures': 'UTC',
    # ---- 2026-12-25：外汇现货（24×5）/ MT5 券商（FX 类按 24×5）----
    'fx': 'UTC',
    'mt5': 'UTC',
    'unknown': 'UTC',
}

#: 24×5 市场：外汇现货（Swissquote / Dukascopy）/ MT5 的 FX·贵金属品种 ✓
#:   UTC 周日 22:00 开盘 → 周五 22:00 收盘
_FX_OPEN_MIN = 22 * 60
_FX_EXCHANGES = {'FX', 'SWISSQUOTE'}
#: MT5 里像外汇 / 贵金属的符号（`EURUSD` / `XAUUSD`）→ 24×5 ✓
_FX_LIKE_RE = re.compile(r'^[A-Za-z]{6}$|^(XAU|XAG|XPT|XPD)[A-Za-z]{3}$',
                         re.IGNORECASE)
#: 三个字母的货币代码（判断 `IB.EUR.USD` 是不是外汇对 ✓）
_CCY_RE = re.compile(r'^[A-Z]{3}$')

#: ★ `GLOBAL.*` → 交易时段市场（只映射**确定性高**的；其余保持 unknown 保守 ✓）
#:   指数按所属交易所时段；加密 24x7；商品 / 外汇 / 美债收益率**不硬猜** ✓
_GLOBAL_SESSION_MARKETS: dict[str, str] = {
    'SPX': 'us_stock', 'NDX': 'us_stock', 'DJI': 'us_stock',
    'RUT': 'us_stock', 'VIX': 'us_stock', 'GSPTSE': 'us_stock',
    'BVSP': 'us_stock', 'MXX': 'us_stock',
    'HSI': 'hk_stock', 'SSEC': 'cn_stock',
    'N225': 'jp_stock',
    'FTSE': 'uk_stock',
    'DAX': 'eu_stock', 'SX5E': 'eu_stock', 'SSMI': 'eu_stock',
    'AEX': 'eu_stock', 'IBEX': 'eu_stock',
    'BTC': 'crypto', 'ETH': 'crypto',
}

#: 交易时段覆盖表（key：market / EXCHANGE / EXCHANGE.PRODUCT）
_SESSION_OVERRIDES: dict[str, dict[str, Any]] = {}
_OVERRIDE_LOCK = threading.RLock()
_SESSIONS_FILE_ENV = 'MINIBT_DESK_SESSIONS_FILE'


def _tz_named(name: Any):
    raw = str(name or '').strip()
    if not raw:
        return None
    upper = raw.upper()
    if upper in ('UTC', 'GMT', 'Z'):
        return _dt.timezone.utc
    if ZoneInfo is not None:
        try:
            return ZoneInfo(raw)
        except Exception:                               # noqa: BLE001
            ...
    if raw == 'America/New_York':
        return _US_TZ
    # Windows 未装 tzdata 时，国内 / 香港同 UTC+8
    if raw in ('Asia/Shanghai', 'Asia/Hong_Kong', 'Asia/Chongqing'):
        return _CN_TZ
    return None


def _norm_override_key(key: Any) -> str:
    raw = str(key or '').strip()
    if not raw:
        return ''
    lower = raw.lower()
    if lower in DEFAULT_TIMEZONES:
        return lower
    return raw.upper()


def _parse_minute(value: Any) -> int | None:
    if isinstance(value, (int, float)):
        number = int(value)
        return number if 0 <= number <= 48 * 60 else None
    text = str(value or '').strip()
    match = re.match(r'^(\d{1,2}):(\d{2})$', text)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 47 or minute > 59:
        return None
    return hour * 60 + minute


def _parse_intervals(raw: Any) -> list[tuple[int, int]] | None:
    """``['09:00-10:00', ...]`` / ``[[540, 600], ...]`` → 分钟区间 ✓"""
    if not isinstance(raw, (list, tuple)):
        return None
    out: list[tuple[int, int]] = []
    for item in raw:
        if isinstance(item, str):
            parts = item.split('-', 1)
            if len(parts) != 2:
                return None
            start = _parse_minute(parts[0])
            end = _parse_minute(parts[1])
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            start = _parse_minute(item[0])
            end = _parse_minute(item[1])
        else:
            return None
        if start is None or end is None:
            return None
        if end <= start:
            end += 24 * 60
        out.append((start, end))
    out.sort()
    return out


def register_session_override(key: str, config: dict[str, Any]) -> dict[str, Any]:
    """注册一个交易时段覆盖（G4 可配置：时区 / 时段 / 星期 / 未知保守）✓

    ``key``: market（如 ``us_stock``）/ 交易所（``HK``）/ 合约前缀（``SHFE.au``）。
    ``config`` 支持：``timezone``（IANA 名）、``intervals``（``HH:MM-HH:MM``
    或分钟区间列表）、``weekdays``（0=周一…6=周日）、``unknown``（True=保守
    不判定）、``market``（自定义交易所归类）。返回规范化后的覆盖项。
    """
    norm = _norm_override_key(key)
    if not norm:
        raise ValueError('session override key 不能为空')
    source = dict(config or {})
    entry: dict[str, Any] = {}
    if 'timezone' in source and source['timezone']:
        tz = str(source['timezone']).strip()
        if _tz_named(tz) is None:
            raise ValueError(f'未知时区：{tz}')
        entry['timezone'] = tz
    if 'market' in source and source['market']:
        entry['market'] = str(source['market']).strip()
    if 'intervals' in source:
        parsed = _parse_intervals(source['intervals'])
        if parsed is None:
            raise ValueError('intervals 格式不合法（应为 HH:MM-HH:MM 或 [start,end] 列表）')
        entry['intervals'] = parsed
    if 'weekdays' in source:
        days = []
        for item in source['weekdays'] or []:
            try:
                day = int(item)
            except (TypeError, ValueError):
                raise ValueError('weekdays 只能包含 0..6 的整数')
            if not 0 <= day <= 6:
                raise ValueError('weekdays 只能包含 0..6 的整数')
            days.append(day)
        entry['weekdays'] = sorted(set(days)) or [0, 1, 2, 3, 4]
    if 'unknown' in source:
        entry['unknown'] = bool(source['unknown'])
    with _OVERRIDE_LOCK:
        _SESSION_OVERRIDES[norm] = entry
    return dict(entry)


def clear_session_overrides(key: str = '') -> None:
    """清空全部 / 指定 key 的时段覆盖 ✓"""
    with _OVERRIDE_LOCK:
        if not key:
            _SESSION_OVERRIDES.clear()
            return
        norm = _norm_override_key(key)
        _SESSION_OVERRIDES.pop(norm, None)


def session_overrides() -> dict[str, dict[str, Any]]:
    with _OVERRIDE_LOCK:
        return {key: dict(value) for key, value in _SESSION_OVERRIDES.items()}


def load_session_overrides(path: str = '') -> dict[str, dict[str, Any]]:
    """从 JSON 文件加载时段覆盖（G4 配置化）✓

    支持 ``{"overrides": {"us_stock": {...}}}`` 或直接映射
    ``{"us_stock": {...}}``；文件不存在 / 损坏返回空表不抛错。
    """
    target = str(path or os.environ.get(_SESSIONS_FILE_ENV) or '').strip()
    if not target:
        return {}
    try:
        with open(target, encoding='utf-8') as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return {}
    block = raw.get('overrides') if isinstance(raw, dict) and isinstance(
        raw.get('overrides'), dict) else raw
    loaded: dict[str, dict[str, Any]] = {}
    if not isinstance(block, dict):
        return loaded
    for key, config in block.items():
        if not isinstance(config, dict):
            continue
        try:
            loaded[str(key)] = register_session_override(str(key), config)
        except ValueError:
            continue
    return loaded


def _find_override(market: str, symbol: str) -> tuple[dict[str, Any] | None, str]:
    exchange, product = _parse(symbol)
    candidates: list[str] = []
    if exchange:
        if product:
            candidates.append(f'{exchange}.{product}'.upper())
        candidates.append(exchange.upper())
    candidates.append(market.lower())
    with _OVERRIDE_LOCK:
        for candidate in candidates:
            entry = _SESSION_OVERRIDES.get(candidate)
            if entry is not None:
                return dict(entry), candidate
    return None, ''


def market_timezone(symbol_or_market: Any) -> str:
    """代码或市场名 → IANA 时区名（覆盖优先）✓"""
    text = str(symbol_or_market or '').strip()
    if text.lower() in DEFAULT_TIMEZONES:
        override, _key = _find_override(text.lower(), '')
        if override and override.get('timezone'):
            return str(override['timezone'])
        return DEFAULT_TIMEZONES[text.lower()]
    market = market_of(text)
    override, _key = _find_override(market, text)
    if override and override.get('timezone'):
        return str(override['timezone'])
    return DEFAULT_TIMEZONES.get(market, 'UTC')


#: 国内商品期货夜盘收盘时间（从当天 00:00 起算的分钟；21:00 开始）
_NIGHT_23 = 23 * 60
_NIGHT_01 = 25 * 60
_NIGHT_0230 = 26 * 60 + 30

_SHFE_NIGHT = {
    'au': _NIGHT_0230, 'ag': _NIGHT_0230,
    'cu': _NIGHT_01, 'al': _NIGHT_01, 'zn': _NIGHT_01, 'pb': _NIGHT_01,
    'ni': _NIGHT_01, 'sn': _NIGHT_01, 'ss': _NIGHT_01, 'ao': _NIGHT_01,
    'rb': _NIGHT_23, 'hc': _NIGHT_23, 'bu': _NIGHT_23, 'ru': _NIGHT_23,
    'sp': _NIGHT_23, 'fu': _NIGHT_23, 'br': _NIGHT_23, 'wr': _NIGHT_23,
}
_INE_NIGHT = {
    'sc': _NIGHT_0230, 'bc': _NIGHT_01,
    'lu': _NIGHT_23, 'nr': _NIGHT_23,
}
_DCE_NIGHT = {
    code: _NIGHT_23 for code in (
        'a', 'b', 'c', 'cs', 'm', 'y', 'p', 'i', 'j', 'jm', 'l', 'v',
        'pp', 'eg', 'eb', 'pg', 'rr')
}
_CZCE_NIGHT = {
    code.lower(): _NIGHT_23 for code in (
        'CF', 'CY', 'SR', 'TA', 'MA', 'OI', 'RM', 'ZC', 'FG', 'SA', 'UR',
        'PF', 'PK', 'SF', 'SM')
}
_GFEX_NIGHT = {code: _NIGHT_23 for code in ('si', 'lc', 'ps')}
_ALL_NIGHT = {}
for _table in (_SHFE_NIGHT, _INE_NIGHT, _DCE_NIGHT, _CZCE_NIGHT, _GFEX_NIGHT):
    _ALL_NIGHT.update(_table)

_CN_COMMODITY_EX = {'SHFE', 'DCE', 'CZCE', 'INE', 'GFEX'}
_CN_FUTURES_EX = _CN_COMMODITY_EX | {'CFFEX'}
_US_FUTURES_EX = {'CME', 'COMEX', 'NYMEX', 'CBOT', 'LME', 'SGX', 'OSE',
                  'HKFE', 'EUREX', 'ICE', 'ICEUS'}
_US_STOCK_EX = {'US', 'NASDAQ', 'NYSE', 'AMEX', 'ARCA'}
_HK_STOCK_EX = {'HK', 'HKEX'}
_CN_STOCK_EX = {'SSE', 'SZSE', 'BSE', 'SH', 'SZ'}
_CRYPTO_EX = {'BINANCE', 'BINANCEUM', 'BINANCECM', 'OKX', 'OKXSWAP',
              'BYBIT', 'BYBITLIN', 'GATE'}
#: 日本 / 英国 / 欧洲 交易所前缀（2026-12-25 加）✓
_JP_STOCK_EX = {'TSE', 'JPX', 'TYO', 'OSE_CASH'}
#: 台股（加权 / 个股 `TW.2330`）—— 09:00-13:30 Asia/Taipei ✓
_TW_STOCK_EX = {'TW', 'TWSE', 'TPEX'}
_UK_STOCK_EX = {'LSE', 'XLON'}
_EU_STOCK_EX = {'XETRA', 'FSE', 'EPA', 'AMS', 'SIX', 'BME', 'EURONEXT',
                'XPAR', 'XAMS', 'XSWX'}


def _unwrap(symbol: str) -> str:
    text = str(symbol or '').strip()
    if text.startswith('KQ.'):
        at = text.find('@')
        if at >= 0:
            return text[at + 1:]
    return text


def _parse(symbol: str) -> tuple[str, str]:
    """代码 → (交易所前缀, 品种小写) ✓"""
    text = _unwrap(symbol)
    head, sep, tail = text.partition('.')
    exchange = head.strip().upper() if sep else ''
    code = tail if sep else text
    match = re.match(r'^[A-Za-z]+', str(code or '').strip())
    product = match.group(0).lower() if match else ''
    return exchange, product


def market_of(symbol: str) -> str:
    if not str(symbol or '').strip():
        return 'unknown'
    exchange, _product = _parse(symbol)
    if exchange in _CRYPTO_EX or 'BINANCE' in exchange or 'OKX' in exchange:
        return 'crypto'
    if exchange in _CN_STOCK_EX:
        return 'cn_stock'
    if exchange in _HK_STOCK_EX:
        return 'hk_stock'
    if exchange in _US_STOCK_EX:
        return 'us_stock'
    # ---- 日本 / 英国 / 欧洲 本地前缀（如 `TSE.7203` / `LSE.VOD` / `XETRA.DAX`）----
    if exchange in _JP_STOCK_EX:
        return 'jp_stock'
    if exchange in _TW_STOCK_EX:
        return 'tw_stock'
    if exchange in _UK_STOCK_EX:
        return 'uk_stock'
    if exchange in _EU_STOCK_EX:
        return 'eu_stock'
    # ---- 2026-12-25：实时外汇 / 贵金属（Swissquote = `FX.`）+ MT5 券商 ✓ ----
    if exchange in _FX_EXCHANGES:
        return 'fx'
    if exchange == 'MT5':
        return 'mt5'
    # IB：外汇（`IB.EUR.USD`）按 24×5；股票不硬猜所属交易所（美股/港股都有）✓
    if exchange == 'IB':
        tail = _unwrap(symbol).partition('.')[2].strip().upper()
        left, sep, right = tail.partition('.')
        if sep and _CCY_RE.match(left) and _CCY_RE.match(right):
            return 'fx'
        return 'unknown'
    # ---- 全球（Yahoo）：只映射确定性高的（指数 / 加密），其余保守 unknown ✓
    if exchange == 'GLOBAL':
        tail = _unwrap(symbol).partition('.')[2].strip().upper()
        mapped = _GLOBAL_SESSION_MARKETS.get(tail)
        return mapped or 'unknown'
    if exchange in _CN_FUTURES_EX:
        return 'cn_futures'
    if exchange in _US_FUTURES_EX:
        return 'global_futures'
    # 没有交易所前缀 / 未知前缀：按原 desk 规则当国内期货；但外盘前缀
    # 不误判成国内期货（上面已经拦掉）；这里仅兜底。
    if not exchange:
        return 'cn_futures'
    return 'unknown'


def _tz_for(market: str):
    if market == 'us_stock':
        return _US_TZ
    name = DEFAULT_TIMEZONES.get(str(market or ''))
    if name:
        tz = _tz_named(name)                     # ZoneInfo（jp/uk/eu 靠它 ✓）
        if tz is not None:
            return tz
    if market in ('crypto', 'global_futures', 'unknown'):
        return _dt.timezone.utc
    return _CN_TZ


def _to_local(now: float | None, tz) -> _dt.datetime:
    if now is None:
        return _dt.datetime.now(tz)
    if isinstance(now, _dt.datetime):
        if now.tzinfo is None:
            return now.replace(tzinfo=tz)
        return now.astimezone(tz)
    return _dt.datetime.fromtimestamp(float(now), tz)


def _is_fx_market(market: str, symbol: str = '') -> bool:
    """这个品种该按 24×5（外汇 / 贵金属）算时段吗 ✓

    * `fx`（Swissquote 实时外汇）：一律 24×5；
    * `mt5`（券商）：像外汇 / 贵金属的符号才按 24×5；指数 / 商品 CFD 各家
      时段不同 → 保持 unknown，用 `register_session_override()` 自己填 ✓
    """
    if market == 'fx':
        return True
    if market == 'mt5':
        _exchange, code = _parse(symbol)
        return bool(_FX_LIKE_RE.match(str(code or '').strip()))
    return False


def _fx_intervals(local_date: _dt.date) -> list[tuple[int, int]]:
    """外汇 24×5 的当日分钟区间（UTC 日切）✓

    周一~周四 00:00-24:00；周五 00:00-22:00；周日 22:00-24:00；周六休市 ✓
    """
    weekday = local_date.weekday()
    if weekday <= 3:            # 周一 ~ 周四
        return [(0, 24 * 60)]
    if weekday == 4:            # 周五：22:00 UTC 收盘
        return [(0, _FX_OPEN_MIN)]
    if weekday == 6:            # 周日：22:00 UTC 开盘
        return [(_FX_OPEN_MIN, 24 * 60)]
    return []


def _day_intervals(market: str, symbol: str,
                   local_date: _dt.date,
                   override: dict[str, Any] | None = None
                   ) -> list[tuple[int, int]]:
    if override and 'intervals' in override:
        weekdays = override.get('weekdays') or [0, 1, 2, 3, 4]
        if local_date.weekday() not in weekdays:
            return []
        return list(override['intervals'])
    # ★ 24×5（外汇 / 贵金属）：**周日 22:00 UTC 开盘**、周五 22:00 UTC 收盘 ✓
    #   （以前走到 `weekday() >= 5 → []` → FX / MT5 全被判成 unknown ✗）
    if _is_fx_market(market, symbol):
        return _fx_intervals(local_date)
    if local_date.weekday() >= 5:
        return []
    if market == 'cn_stock':
        return [(9 * 60 + 30, 11 * 60 + 30), (13 * 60, 15 * 60)]
    if market == 'hk_stock':
        return [(9 * 60 + 30, 12 * 60), (13 * 60, 16 * 60)]
    if market == 'us_stock':
        return [(9 * 60 + 30, 16 * 60)]
    # ---- 2026-12-25：日本 / 英国 / 欧洲 股票时段（当地分钟）----
    if market == 'jp_stock':                 # TSE 09:00-11:30 / 12:30-15:00
        return [(9 * 60, 11 * 60 + 30), (12 * 60 + 30, 15 * 60)]
    if market == 'tw_stock':                 # TWSE 09:00-13:30（连续竞价）
        return [(9 * 60, 13 * 60 + 30)]
    if market == 'uk_stock':                 # LSE 08:00-16:30
        return [(8 * 60, 16 * 60 + 30)]
    if market == 'eu_stock':                 # XETRA / Euronext 09:00-17:30
        return [(9 * 60, 17 * 60 + 30)]
    if market == 'cn_futures':
        exchange, product = _parse(symbol)
        if exchange == 'CFFEX':
            if product in {'ts', 'tf', 't', 'tl'}:
                return [(9 * 60 + 30, 11 * 60 + 30),
                        (13 * 60, 15 * 60 + 15)]
            return [(9 * 60 + 30, 11 * 60 + 30), (13 * 60, 15 * 60)]
        intervals = [(9 * 60, 10 * 60 + 15),
                     (10 * 60 + 30, 11 * 60 + 30),
                     (13 * 60 + 30, 15 * 60)]
        night_end = _night_end(exchange, product)
        if night_end:
            intervals.append((21 * 60, night_end))
        return intervals
    return []


def _night_end(exchange: str, product: str) -> int:
    if not product:
        return 0
    table = {
        'SHFE': _SHFE_NIGHT, 'INE': _INE_NIGHT, 'DCE': _DCE_NIGHT,
        'CZCE': _CZCE_NIGHT, 'GFEX': _GFEX_NIGHT,
    }.get(exchange)
    if table is not None:
        return int(table.get(product, 0))
    return int(_ALL_NIGHT.get(product, 0))


def _in_common_night(dt: _dt.datetime) -> bool:
    minute = dt.hour * 60 + dt.minute
    return minute >= 21 * 60 or minute <= 3 * 60


def _dt_at(day: _dt.date, minute: int, tz) -> _dt.datetime:
    midnight = _dt.datetime(day.year, day.month, day.day, tzinfo=tz)
    return midnight + _dt.timedelta(minutes=int(minute))


def _unknown(symbol: str, market: str) -> dict[str, Any]:
    return {
        'symbol': str(symbol or ''), 'market': market, 'known': False,
        'open': None, 'phase': 'unknown', 'session_id': '',
        'trading_day': '', 'session_end': None, 'next_open': None,
        'notice_key': '',
    }


def session_state(symbol: str, now: float | _dt.datetime | None = None
                  ) -> dict[str, Any]:
    """返回某个代码在指定时间点的交易时段状态 ✓"""
    text = str(symbol or '').strip()
    market = market_of(text)
    exchange, product = _parse(text)
    override, _override_key = _find_override(market, text)
    if override and override.get('market'):
        market = str(override['market'])
    if override and override.get('unknown'):
        return _unknown(text, market)
    if market == 'crypto' and not (override and 'intervals' in override):
        return {
            'symbol': text, 'market': market, 'known': True,
            'open': True, 'phase': 'always', 'session_id': '24x7',
            'trading_day': '', 'session_end': None, 'next_open': None,
            'notice_key': '',
        }
    if market == 'unknown' and not (override and 'intervals' in override):
        return _unknown(text, market)
    if market in ('global_futures', 'mt5', 'fx') and not (
            override and 'intervals' in override) \
            and not _is_fx_market(market, text):
        return _unknown(text, market)

    tz = _tz_named((override or {}).get('timezone')) if override \
        and override.get('timezone') else _tz_for(market)
    if tz is None:
        tz = _tz_for(market)
    dt = _to_local(now, tz)
    intervals: list[tuple[_dt.datetime, _dt.datetime]] = []
    base_day = dt.date()
    for offset in range(-3, 15):
        day = base_day + _dt.timedelta(days=offset)
        for start_min, end_min in _day_intervals(
                market, text, day, override):
            intervals.append((_dt_at(day, start_min, tz),
                              _dt_at(day, end_min, tz)))
    active = next(((start, end) for start, end in intervals
                   if start <= dt < end), None)
    if active is not None:
        start, end = active
        trading_day = start.date()
        if market == 'cn_futures' and start.hour >= 18:
            nxt = start.date() + _dt.timedelta(days=1)
            while nxt.weekday() >= 5:
                nxt += _dt.timedelta(days=1)
            trading_day = nxt
        return {
            'symbol': text, 'market': market, 'known': True, 'open': True,
            'phase': 'open', 'session_id': f'{trading_day.isoformat()}',
            'trading_day': trading_day.isoformat(),
            'session_end': end.timestamp(), 'next_open': None,
            'notice_key': '',
        }

    # 国内商品期货：该品种没有夜盘映射时，夜间不武断判定休市（保守 unknown）
    if market == 'cn_futures' and not override \
            and exchange in _CN_COMMODITY_EX \
            and _night_end(exchange, product) <= 0 and _in_common_night(dt):
        return _unknown(text, 'global_futures' if False else market)

    prev = None
    nxt = None
    for start, end in intervals:
        if end <= dt and (prev is None or end > prev[1]):
            prev = (start, end)
        if start > dt and (nxt is None or start < nxt[0]):
            nxt = (start, end)
    if prev is None and nxt is None:
        return _unknown(text, market)
    phase = 'closed'
    if prev is not None and nxt is not None:
        prev_local = prev[1].astimezone(tz)
        next_local = nxt[0].astimezone(tz)
        gap_minutes = (nxt[0] - prev[1]).total_seconds() / 60.0
        # 同一天且间隔 <= 3 小时才算午间休市；下午收盘到夜盘 21:00 是已收盘 ✓
        if (prev_local.date() == next_local.date() == dt.date()
                and gap_minutes <= 180):
            phase = 'lunch'
        elif dt.weekday() >= 5:
            phase = 'weekend'
    elif dt.weekday() >= 5:
        phase = 'weekend'
    prev_start, prev_end = prev if prev is not None else (None, None)
    next_start, next_end = nxt if nxt is not None else (None, None)
    trading_day = ''
    if prev_start is not None:
        td = prev_start.date()
        if market == 'cn_futures' and prev_start.hour >= 18:
            td2 = td + _dt.timedelta(days=1)
            while td2.weekday() >= 5:
                td2 += _dt.timedelta(days=1)
            td = td2
        trading_day = td.isoformat()
    end_ts = prev_end.timestamp() if prev_end is not None else None
    next_ts = next_start.timestamp() if next_start is not None else None
    notice_key = ''
    if end_ts is not None:
        notice_key = f'{market}|{text}|{trading_day}|{int(end_ts)}'
    return {
        'symbol': text, 'market': market, 'known': True, 'open': False,
        'phase': phase, 'session_id': trading_day or str(base_day),
        'trading_day': trading_day, 'session_end': end_ts,
        'next_open': next_ts, 'notice_key': notice_key,
        'session_start': prev_start.timestamp()
        if prev_start is not None else None,
    }


def _fmt_time(ts: float | None, now_ts: float | None = None) -> str:
    if ts is None:
        return ''
    when = _dt.datetime.fromtimestamp(float(ts))
    now = _dt.datetime.fromtimestamp(
        float(now_ts) if now_ts is not None else float('nan')) \
        if now_ts is not None else _dt.datetime.now()
    try:
        same_day = when.date() == now.date()
    except Exception:                                   # noqa: BLE001
        same_day = True
    return when.strftime('%H:%M' if same_day else '%m-%d %H:%M')


def closed_reason(state: dict[str, Any], now: float | None = None) -> str:
    """收盘状态 → 带收盘 / 下一开盘时间的中文说明 ✓"""
    phase = str(state.get('phase') or 'closed')
    close_ts = state.get('session_end')
    next_ts = state.get('next_open')
    close_txt = _fmt_time(close_ts, now)
    next_txt = _fmt_time(next_ts, now)
    if phase == 'lunch':
        base = f'午间休市（{close_txt}）' if close_txt else '午间休市'
    elif phase == 'weekend':
        base = (f'周末休市（最后收盘 {close_txt}）'
                if close_txt else '周末休市')
    else:
        base = f'已收盘（{close_txt}）' if close_txt else '非交易时段 / 休市'
    if next_txt:
        return f'{base}，下一交易时段 {next_txt} 开盘，暂无新行情'
    return f'{base}，暂无新行情'


def closed_notice_key(state: dict[str, Any]) -> str:
    return str(state.get('notice_key') or '')


def session_supported(symbol: str) -> bool:
    return market_of(symbol) not in ('unknown', 'global_futures')


__all__ = [
    'market_of', 'session_state', 'closed_reason',
    'closed_notice_key', 'session_supported',
    'DEFAULT_TIMEZONES', 'market_timezone',
    'register_session_override', 'clear_session_overrides',
    'session_overrides', 'load_session_overrides',
]
