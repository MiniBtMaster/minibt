"""数据源治理第一期（只读治理；不改变实际取数路径）✓

包含四块：

* **coverage / gap**：``coverage_report(frame, ...)`` 按周期 / 交易日历 /
  显式 expected_times 找出中间缺口，返回可读元数据；
* **单序列单源**：``DataGovernance`` 把每个数据集的 ``source / revision /
  price_basis`` 记到 ``<datas>/.data_governance.json``；同一序列换源默认
  直接拒绝（``allow_mix=True`` 才允许并标记混合来源）；
* **付费源保护**：``estimate_fetch(plan)`` 做费用/体积 dry-run；
  ``guarded_fetch(plan, fetcher)`` 在付费源未显式确认时**不会调用** fetcher；
* **autoUpdate 开关**：``auto_update_enabled()`` 读取 ``user_prefs`` 设置，
  默认关闭；设置项 ``auto_update`` 已加入白名单。

本模块 phase 1 只做治理/估算，不触发任何网络请求、不自动补齐数据。
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import date, datetime
from typing import Any, Callable, Iterable, Optional

import numpy as np
import pandas as pd

#: 已内置声明的数据源计费属性（未登记的源按付费源保守处理 ✓）
DEFAULT_SOURCES: dict[str, dict[str, Any]] = {
    # 本地 / 自有源
    'local': {'billing': 'free', 'note': '本地文件（CSV / Parquet / TDX）'},
    'csv': {'billing': 'free', 'note': '本地 CSV'},
    'parquet': {'billing': 'free', 'note': '本地 Parquet'},
    'tdx': {'billing': 'free', 'note': '通达信本地数据'},
    'duckdb': {'billing': 'free', 'note': '本地 DuckDB'},
    # desk 已接入的实时行情源
    'tqsdk': {'billing': 'free', 'note': '天勤行情'},
    'futu': {'billing': 'free', 'note': '富途行情'},
    'ctp': {'billing': 'free', 'note': 'CTP 行情/交易'},
    'xtp': {'billing': 'free', 'note': 'XTP 交易'},
    'stocks': {'billing': 'free', 'note': '股票行情源'},
    'crypto': {'billing': 'free', 'note': '加密货币行情源'},
    'futures': {'billing': 'free', 'note': '期货行情源'},
    # 常见免费外部源
    'sina': {'billing': 'free'}, 'baostock': {'billing': 'free'},
    'eastmoney': {'billing': 'free'}, 'tencent': {'billing': 'free'},
    'yahoo': {'billing': 'free'},
    # ★ 用户 2026-12-25：外盘数据接入的新源（都是**免费、无需 key**）→
    #   以前没登记 → `source_info` 兜底成 `paid` + `unregistered`
    #   → `estimate_fetch` 要求确认、`guarded_fetch` 直接拒绝取数 ✗
    'swissquote': {'billing': 'free', 'note': 'Swissquote 实时外汇 / 贵金属 BBO'},
    'dukascopy': {'billing': 'free', 'note': 'Dukascopy 逐笔 / 历史（.bi5）'},
    'mt5': {'billing': 'free', 'note': 'MT5 券商行情（本地终端）'},
    'ib': {'billing': 'free', 'note': 'Interactive Brokers（本地 Gateway）'},
    'global': {'billing': 'free', 'note': '全球市场（Yahoo 汇总通道）'},
    'fx': {'billing': 'free', 'note': '外汇现货通道（Swissquote）'},
    'binance': {'billing': 'free'},
    'okx': {'billing': 'free'}, 'bybit': {'billing': 'free'},
    'gate': {'billing': 'free'}, 'coingecko': {'billing': 'free'},
    'hkex': {'billing': 'free'}, 'nasdaq': {'billing': 'free'},
    'wallstreetcn': {'billing': 'free'}, 'forexfactory': {'billing': 'free'},
    # 常见付费源（默认按付费保守处理；具体费率由调用方 plan / register 提供）
    'tushare': {'billing': 'paid'},
    'sharadar': {'billing': 'paid'},
    'alpaca': {'billing': 'paid'},
    'tardis': {'billing': 'paid'},
    'databento': {'billing': 'paid'},
}

#: 不同数据种类的默认每行字节估算（只用于 dry-run 体积估算）
DEFAULT_BYTES_PER_ROW = {
    'bars': 48, 'bar': 48, 'quotes': 48, 'quote': 48,
    'ticks': 64, 'tick': 64, 'trades': 64, 'trade': 64,
    'order_book': 160, 'orderbook': 160, 'book': 160,
    'fundamentals': 200, 'research': 200, 'events': 120,
}

_BILLING_LEVELS = ('free', 'paid')
_LOCK = threading.RLock()

# ---------------------------------------------------------------------------
# 跨市场交易日历 / 时区 / 日切（B2）
# ---------------------------------------------------------------------------
#: 内置市场配置：weekdays 用 0=周一 … 6=周日；day_start_hour 用于夜盘日切
MARKET_PROFILES: dict[str, dict[str, Any]] = {
    'cn': {
        'timezone': 'Asia/Shanghai',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 0,
        'note': '中国 A 股 / 期货日盘（周一至周五）',
    },
    'cn_futures': {
        'timezone': 'Asia/Shanghai',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 20,
        'note': '中国期货：夜盘 21:00 起计入下一交易日（日切 20:00）',
    },
    'hk': {
        'timezone': 'Asia/Hong_Kong',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 0,
        'note': '港股（周一至周五）',
    },
    'us': {
        'timezone': 'America/New_York',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 0,
        'note': '美股（周一至周五）',
    },
    'jp': {
        'timezone': 'Asia/Tokyo',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 0,
        'note': '日股（周一至周五）',
    },
    'uk': {
        'timezone': 'Europe/London',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 0,
        'note': '英股 / LME 等（周一至周五）',
    },
    'de': {
        'timezone': 'Europe/Berlin',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 0,
        'note': '德国 XETRA / 法兰克福（周一至周五）',
    },
    'fr': {
        'timezone': 'Europe/Paris',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 0,
        'note': '法国 Euronext Paris（周一至周五）',
    },
    'crypto': {
        'timezone': 'UTC',
        'weekdays': [0, 1, 2, 3, 4, 5, 6],
        'holidays': [],
        'day_start_hour': 0,
        'note': '加密货币（7×24，UTC 日切）',
    },
    # ★ 用户 2026-12-25：外盘接入后补的两个 profile（以前落进「未知市场」兜底）
    'fx': {
        'timezone': 'UTC',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 22,
        'note': '外汇 / 现货金银（24×5，日切 22:00 UTC ≈ 纽约 17:00）',
    },
    'global_futures': {
        'timezone': 'America/Chicago',
        'weekdays': [0, 1, 2, 3, 4],
        'holidays': [],
        'day_start_hour': 17,
        'note': '外盘期货（CME/NYMEX/COMEX/ICE 等，日切 17:00 芝加哥）',
    },
}

MARKET_ALIASES: dict[str, str] = {
    'a': 'cn', 'ashare': 'cn', 'a_share': 'cn', 'china': 'cn',
    'sh': 'cn', 'sz': 'cn', 'sse': 'cn', 'szse': 'cn', 'stock': 'cn',
    'futures': 'cn_futures', 'cn_future': 'cn_futures',
    'future': 'cn_futures', 'shfe': 'cn_futures', 'dce': 'cn_futures',
    'czce': 'cn_futures', 'cffex': 'cn_futures', 'ine': 'cn_futures',
    'gfex': 'cn_futures', 'hongkong': 'hk', 'hsi': 'hk',
    'america': 'us', 'nasdaq': 'us', 'nyse': 'us', 'cme': 'us',
    'japan': 'jp', 'tse': 'jp', 'jpx': 'jp', 'nikkei': 'jp',
    'london': 'uk', 'lse': 'uk', 'ftse': 'uk', 'britain': 'uk',
    'germany': 'de', 'xetra': 'de', 'dax': 'de', 'frankfurt': 'de',
    'france': 'fr', 'euronext': 'fr', 'cac': 'fr', 'paris': 'fr',
    'europe': 'de',
    'binance': 'crypto', 'okx': 'crypto', 'bybit': 'crypto',
    # ★ 外盘（2026-12-25）
    'forex': 'fx', 'swissquote': 'fx', 'xau': 'fx', 'xag': 'fx',
    'comex': 'global_futures', 'nymex': 'global_futures',
    'ice': 'global_futures', 'iceus': 'global_futures',
    'eurex': 'de', 'sgx': 'global_futures', 'ose': 'jp',
    'mt5': 'fx', 'ib': 'us',
}


def _pref_value(key: str, default: Any = None) -> Any:
    try:
        from . import user_prefs as _prefs
        return _prefs.settings().get(key, default)
    except Exception:                                            # noqa: BLE001
        return default


#: `market_holidays.json` 里有的市场键（`market_calendar` 的来源 ✓）
_HOLIDAY_MARKETS = ('CN', 'HK', 'US', 'JP', 'UK', 'DE', 'FR')


def _builtin_holidays(market: str) -> list[str]:
    """内置节假日（`market_holidays.json` → `market_calendar`）✓

    ★ 用户 2026-12-25：`MARKET_PROFILES` 里的 `holidays` 全是空表 →
      `coverage_report(market='us')` 把**感恩节**这类休市日算成「缺 1 根 K 线」
      （实测 2026-11-26 被报缺口 ✗）→ 这里把 `market_holidays.json` 并进来 ✓
    """
    key = str(market or '').strip().upper()
    if key not in _HOLIDAY_MARKETS:
        return []
    try:
        from . import market_calendar
        return _normalize_holidays(market_calendar.holiday_dates(key))
    except Exception:                                            # noqa: BLE001
        return []


def normalize_market(market: Any = None) -> str:
    """市场别名 → 内置 profile 名（未知值原样小写返回 ✓）"""
    raw = str(market or '').strip().lower().replace('-', '_')
    if not raw:
        raw = str(_pref_value('data_market', 'cn') or 'cn').strip().lower()
    raw = MARKET_ALIASES.get(raw, raw)
    if raw in MARKET_PROFILES:
        return raw
    return raw or 'cn'


def current_market() -> str:
    """当前默认市场（`user_prefs` 设置 `data_market`，默认 cn）✓"""
    return normalize_market('')


def _normalize_holidays(values: Any) -> list[str]:
    out: list[str] = []
    for item in values or []:
        text = str(item or '').strip()
        if not text:
            continue
        try:
            out.append(pd.Timestamp(text).date().isoformat())
        except Exception:                                        # noqa: BLE001
            continue
    return sorted(set(out))


def market_config(market: Any = None, *, timezone: str = '',
                  holidays: Any = None,
                  day_start_hour: Any = None) -> dict[str, Any]:
    """市场配置：内置 profile + 用户设置 / 参数覆盖（不联网 ✓）"""
    name = normalize_market(market)
    base = dict(MARKET_PROFILES.get(name) or {
        'timezone': 'UTC', 'weekdays': [0, 1, 2, 3, 4],
        'holidays': [], 'day_start_hour': 0, 'note': '',
    })
    if market in (None, ''):
        override_tz = str(_pref_value('data_timezone', '') or '').strip()
        if override_tz:
            base['timezone'] = override_tz
        override_cut = _pref_value('data_day_start_hour', None)
        if override_cut not in (None, ''):
            try:
                base['day_start_hour'] = int(float(override_cut))
            except (TypeError, ValueError):
                ...
        pref_holidays = _pref_value('data_holidays', None)
        if pref_holidays:
            base['holidays'] = _normalize_holidays(pref_holidays)
    # ★ 「跟着市场走」时用内置节假日表（`market_holidays.json`）兜底；
    #   用户设置 / 显式传入的 `holidays` 仍然优先（下面几行会覆盖）✓
    if not base.get('holidays'):
        base['holidays'] = _builtin_holidays(name)
    if timezone:
        base['timezone'] = str(timezone)
    if holidays is not None:
        base['holidays'] = _normalize_holidays(holidays)
    if day_start_hour not in (None, ''):
        try:
            base['day_start_hour'] = int(float(day_start_hour)) % 24
        except (TypeError, ValueError):
            ...
    base['market'] = name
    base['weekdays'] = [int(day) for day in (base.get('weekdays') or [])]
    base['holidays'] = _normalize_holidays(base.get('holidays'))
    base['day_start_hour'] = int(base.get('day_start_hour') or 0) % 24
    return base


def set_market_config(market: str = '', *, timezone: str = '',
                      day_start_hour: Any = None,
                      holidays: Any = None) -> dict[str, Any]:
    """写入市场 / 时区 / 日切 / 节假日设置（走 `user_prefs` 白名单）✓"""
    from . import user_prefs as _prefs
    if market:
        _prefs.set_setting('data_market', normalize_market(market))
    if timezone:
        _prefs.set_setting('data_timezone', str(timezone))
    if day_start_hour is not None:
        try:
            _prefs.set_setting('data_day_start_hour', int(float(day_start_hour)) % 24)
        except (TypeError, ValueError):
            ...
    if holidays is not None:
        _prefs.set_setting('data_holidays', _normalize_holidays(holidays))
    return market_config()


def market_timezone(market: Any = None) -> str:
    return str(market_config(market).get('timezone') or 'UTC')


def to_market_time(values: Any, market: Any = None):
    """时间戳 / Series 转成市场本地时间（tz-aware → 换算后去掉 tz；naive 保持）✓"""
    tz = market_timezone(market)
    stamps = pd.to_datetime(values, errors='coerce')
    if isinstance(stamps, pd.Series):
        try:
            if stamps.dt.tz is not None:
                return stamps.dt.tz_convert(tz).dt.tz_localize(None)
        except Exception:                                        # noqa: BLE001
            return stamps
        return stamps
    if isinstance(stamps, pd.DatetimeIndex):
        if stamps.tz is not None:
            try:
                return stamps.tz_convert(tz).tz_localize(None)
            except Exception:                                    # noqa: BLE001
                return stamps.tz_localize(None)
        return stamps
    try:
        stamp = pd.Timestamp(stamps)
    except Exception:                                            # noqa: BLE001
        return stamps
    if stamp.tzinfo is not None:
        try:
            return stamp.tz_convert(tz).tz_localize(None)
        except Exception:                                        # noqa: BLE001
            return stamp.tz_localize(None)
    return stamp


def day_cut(value: Any, market: Any = None,
            day_start_hour: Any = None) -> pd.Timestamp:
    """交易日切：夜盘时段归到下一交易日（如期货 20:00 / 21:00）✓"""
    cfg = market_config(market)
    hour = cfg['day_start_hour']
    if day_start_hour not in (None, ''):
        try:
            hour = int(float(day_start_hour)) % 24
        except (TypeError, ValueError):
            ...
    stamp = to_market_time(pd.Timestamp(value), market)
    stamp = pd.Timestamp(stamp)
    if pd.isna(stamp):
        return pd.NaT
    if hour:
        offset = 24 - hour
        if offset:
            stamp = stamp + pd.Timedelta(hours=offset)
    return stamp.normalize()


def _weekdays_of(market: Any = None, weekdays: Any = None) -> list[int]:
    if weekdays is not None:
        out: list[int] = []
        for item in weekdays or []:
            try:
                out.append(int(item) % 7)
            except (TypeError, ValueError):
                continue
        if out:
            return sorted(set(out))
    return list(market_config(market).get('weekdays') or [0, 1, 2, 3, 4])


def is_trading_day(day: Any, market: Any = None, *,
                   holidays: Any = None, weekdays: Any = None) -> bool:
    """按市场配置判断是否交易日（周末 + 节假日过滤）✓"""
    stamp = day_cut(day, market)
    if pd.isna(stamp):
        return False
    cfg = market_config(market, holidays=holidays)
    if stamp.weekday() not in _weekdays_of(market, weekdays):
        return False
    holiday_set = set(cfg.get('holidays') or [])
    return stamp.date().isoformat() not in holiday_set


def trading_days_between(start: Any, end: Any, market: Any = None, *,
                         holidays: Any = None,
                         weekdays: Any = None) -> list[pd.Timestamp]:
    """[start, end] 内交易日列表（按市场本地日期）✓"""
    cfg = market_config(market, holidays=holidays)
    start_day = day_cut(start, market)
    end_day = day_cut(end, market)
    if pd.isna(start_day) or pd.isna(end_day) or end_day < start_day:
        return []
    days = pd.date_range(start_day, end_day, freq='D')
    allowed = set(_weekdays_of(market, weekdays))
    holiday_set = set(cfg.get('holidays') or [])
    return [pd.Timestamp(item) for item in days
            if pd.Timestamp(item).weekday() in allowed
            and pd.Timestamp(item).date().isoformat() not in holiday_set]


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in ('1', 'true', 'yes', 'on')


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return str(value)
    if value is pd.NaT:
        return None
    return value


def default_governance_path() -> str:
    path = os.environ.get('MINIBT_DESK_GOVERNANCE', '').strip()
    if path:
        return path
    try:
        from .datahub import datas_dir
        folder = datas_dir()
    except Exception:                                            # noqa: BLE001
        folder = os.path.join(os.path.expanduser('~'), '.minibt', 'datas')
    return os.path.join(folder, '.data_governance.json')


def auto_update_enabled() -> bool:
    """全局自动补齐开关（默认关闭；设置项 ``auto_update`` ✓）"""
    try:
        from . import user_prefs as _prefs
        values = _prefs.settings()
        return bool(values.get('auto_update', False))
    except Exception:                                            # noqa: BLE001
        return False


def set_auto_update(enabled: bool) -> bool:
    """写 ``auto_update`` 设置（走 user_prefs 白名单 ✓）"""
    try:
        from . import user_prefs as _prefs
        value = bool(enabled)
        _prefs.set_setting('auto_update', value)
        return value
    except Exception:                                            # noqa: BLE001
        return bool(enabled)


# ---------------------------------------------------------------------------
# 数据源注册表 / 单序列单源
# ---------------------------------------------------------------------------
class DataGovernance:
    """数据集来源登记 + 数据源 billing 元数据（JSON 文件，无网络）✓"""

    def __init__(self, path: str = ''):
        self.path = str(path or default_governance_path())
        self._lock = _LOCK
        if self.path != ':memory:' and os.path.dirname(self.path):
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._data: Optional[dict[str, Any]] = None

    # ------------------------------------------------------------ 读写
    def _empty(self) -> dict[str, Any]:
        return {'version': 1, 'series': {}, 'sources': {}}

    def _load(self) -> dict[str, Any]:
        if self._data is not None:
            return self._data
        if self.path == ':memory:' or not os.path.isfile(self.path):
            self._data = self._empty()
            return self._data
        try:
            raw = json.loads(open(self.path, encoding='utf-8').read())
        except (OSError, ValueError):
            raw = self._empty()
        if not isinstance(raw, dict):
            raw = self._empty()
        if not isinstance(raw.get('series'), dict):
            raw['series'] = {}
        if not isinstance(raw.get('sources'), dict):
            raw['sources'] = {}
        self._data = raw
        return raw

    def _save(self) -> None:
        data = self._load()
        if self.path == ':memory:':
            return
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        temp = self.path + '.tmp'
        with open(temp, 'w', encoding='utf-8') as handle:
            json.dump(_json_safe(data), handle, ensure_ascii=False, indent=2)
        os.replace(temp, self.path)

    # ------------------------------------------------------------ 数据源
    def register_source(self, source: str, *, billing: str = 'free',
                        cost_per_row: Any = None, cost_per_gb: Any = None,
                        bytes_per_row: Any = None, currency: str = 'USD',
                        note: str = '') -> dict[str, Any]:
        key = str(source or '').strip().lower()
        if not key:
            raise ValueError('source 不能为空')
        level = str(billing or 'free').strip().lower()
        if level not in _BILLING_LEVELS:
            raise ValueError('billing 必须是 free / paid')
        info: dict[str, Any] = {'billing': level, 'currency': str(currency or 'USD')}
        if cost_per_row is not None:
            info['cost_per_row'] = float(cost_per_row)
        if cost_per_gb is not None:
            info['cost_per_gb'] = float(cost_per_gb)
        if bytes_per_row is not None:
            info['bytes_per_row'] = int(bytes_per_row)
        if note:
            info['note'] = str(note)
        with self._lock:
            data = self._load()
            data.setdefault('sources', {})[key] = info
            self._save()
        return dict(info)

    def source_info(self, source: str) -> dict[str, Any]:
        key = str(source or '').strip().lower()
        data = self._load()
        custom = (data.get('sources') or {}).get(key)
        if isinstance(custom, dict):
            base = dict(DEFAULT_SOURCES.get(key) or {})
            base.update(custom)
            return base
        builtin = DEFAULT_SOURCES.get(key)
        if isinstance(builtin, dict):
            return dict(builtin)
        return {
            'billing': 'paid',
            'unregistered': True,
            'note': '未登记数据源，按付费源保守处理；请先 register_source 声明',
        }

    def sources(self) -> dict[str, dict[str, Any]]:
        out = {key: dict(value) for key, value in DEFAULT_SOURCES.items()}
        for key, value in (self._load().get('sources') or {}).items():
            if isinstance(value, dict):
                merged = dict(out.get(str(key)) or {})
                merged.update(value)
                out[str(key)] = merged
        return out

    # ------------------------------------------------------------ 数据集系列
    def dataset(self, name: str) -> Optional[dict[str, Any]]:
        item = (self._load().get('series') or {}).get(str(name or ''))
        return dict(item) if isinstance(item, dict) else None

    def check_source(self, name: str, source: str, *,
                     allow_mix: bool = False) -> dict[str, Any]:
        key = str(name or '')
        new_source = str(source or '').strip()
        if not key:
            raise ValueError('数据集 name 不能为空')
        if not new_source:
            raise ValueError('source 不能为空')
        existing = self.dataset(key)
        if not existing:
            return {'ok': True, 'existing': None, 'source': new_source}
        old_source = str(existing.get('source') or '')
        if not old_source or old_source == new_source:
            return {'ok': True, 'existing': existing, 'source': new_source}
        if allow_mix:
            return {'ok': True, 'existing': existing, 'source': old_source,
                    'mixed': True}
        return {
            'ok': False,
            'existing': existing,
            'source': old_source,
            'reason': (f'数据集 {key} 已绑定数据源 {old_source}，'
                       f'禁止跨源拼接/换源（单序列单源）；'
                       f'新来源 {new_source} 被拒绝'),
        }

    def register_dataset(self, name: str, source: str, *,
                         revision: Any = '',
                         price_basis: str = '',
                         allow_mix: bool = False) -> dict[str, Any]:
        key = str(name or '').strip()
        if not key:
            raise ValueError('数据集 name 不能为空')
        new_source = str(source or '').strip()
        if not new_source:
            raise ValueError('source 不能为空')
        check = self.check_source(key, new_source, allow_mix=allow_mix)
        if not check.get('ok'):
            raise ValueError(str(check.get('reason') or '数据源冲突'))
        existing = check.get('existing') or {}
        sources = list(existing.get('sources') or [])
        old_source = str(existing.get('source') or '')
        if old_source and old_source != new_source:
            if old_source and old_source not in sources:
                sources.append(old_source)
            if new_source not in sources:
                sources.append(new_source)
            primary = old_source
            mixed = True
        else:
            primary = new_source
            if new_source not in sources:
                sources.append(new_source)
            mixed = bool(existing.get('mixed'))
        revision_value = (str(revision) if revision not in (None, '')
                          else str(existing.get('revision') or ''))
        info = {
            'name': key,
            'source': primary,
            'sources': sources,
            'mixed': mixed,
            'revision': revision_value,
            'price_basis': str(price_basis or existing.get('price_basis')
                               or 'last'),
            'billing': self.source_info(primary).get('billing', 'free'),
            'updated_at': datetime.now().isoformat(timespec='seconds'),
        }
        with self._lock:
            data = self._load()
            data.setdefault('series', {})[key] = info
            self._save()
        return dict(info)

    def verify_read(self, name: str, source: str = '', *,
                    allow_mix: bool = False) -> dict[str, Any]:
        """读取时校验：给了 source 但与此前登记不一致 → 抛 ValueError ✓"""
        existing = self.dataset(name)
        if not source:
            return existing or {}
        check = self.check_source(name, source, allow_mix=allow_mix)
        if not check.get('ok'):
            raise ValueError(str(check.get('reason') or '数据源冲突'))
        return existing or {}

    def snapshot(self) -> dict[str, Any]:
        data = self._load()
        return {
            'series': {str(key): dict(value) for key, value in
                       (data.get('series') or {}).items()
                       if isinstance(value, dict)},
            'sources': self.sources(),
            'auto_update': auto_update_enabled(),
            'market': market_config(),
            'path': self.path,
        }


# ---------------------------------------------------------------------------
# Coverage / gaps
# ---------------------------------------------------------------------------
def _stamps_from(frame: pd.DataFrame) -> pd.Series:
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.Series([], dtype='datetime64[ns]')
    if 'datetime' in frame.columns:
        values = frame['datetime']
    elif isinstance(frame.index, pd.DatetimeIndex):
        values = pd.Series(frame.index)
    else:
        return pd.Series([], dtype='datetime64[ns]')
    stamps = pd.to_datetime(values, errors='coerce').dropna()
    return stamps.sort_values().reset_index(drop=True)


def _iso(value: Any) -> str:
    if value is None:
        return ''
    try:
        return str(pd.Timestamp(value))
    except Exception:                                            # noqa: BLE001
        return str(value)


def _is_trading_day(day: Any, trading_days: Any) -> bool:
    stamp = pd.Timestamp(day)
    if trading_days is None:
        return stamp.weekday() < 5
    if callable(trading_days):
        try:
            return bool(trading_days(stamp))
        except Exception:                                        # noqa: BLE001
            try:
                return bool(trading_days(stamp.date()))
            except Exception:                                    # noqa: BLE001
                return True
    allowed = set()
    for item in trading_days or []:
        try:
            allowed.add(pd.Timestamp(item).date())
        except Exception:                                        # noqa: BLE001
            continue
    return stamp.date() in allowed


def _gap_groups(missing: list[Any], present: set[Any],
                all_expected: list[Any]) -> list[dict[str, Any]]:
    """连续缺失的预期时间 → 合并成缺口段 ✓"""
    if not missing:
        return []
    missing_set = set(missing)
    groups: list[list[Any]] = []
    current: list[Any] = []
    for stamp in all_expected:
        if stamp in missing_set:
            current.append(stamp)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    present_sorted = sorted(present)
    out: list[dict[str, Any]] = []
    for group in groups:
        first = group[0]
        last = group[-1]
        before = next((item for item in present_sorted if item > last), None)
        after = None
        for item in reversed(present_sorted):
            if item < first:
                after = item
                break
        seconds = 0.0
        if len(group) >= 2:
            try:
                seconds = (pd.Timestamp(last) -
                           pd.Timestamp(first)).total_seconds()
            except Exception:                                    # noqa: BLE001
                seconds = 0.0
        out.append({
            'after': _iso(after),
            'before': _iso(before),
            'first_missing': _iso(first),
            'last_missing': _iso(last),
            'missing': int(len(group)),
            'seconds': float(seconds),
        })
    return out


def coverage_report(
    frame: pd.DataFrame,
    *,
    period_seconds: Optional[float] = None,
    source: str = '',
    revision: Any = '',
    price_basis: str = 'last',
    expected_times: Optional[Iterable[Any]] = None,
    trading_days: Optional[Any] = None,
    market: Any = None,
    timezone: str = '',
    holidays: Any = None,
    day_start_hour: Any = None,
) -> dict[str, Any]:
    """序列覆盖 / 缺口报告（按周期 / 交易日历 / 显式 expected_times）✓

    返回 ``rows / from / to / period_seconds / source / revision /
    price_basis / gaps / missing / complete / market / timezone``；
    不请求网络、不修改数据。``market`` 决定周末 / 节假日 / 时区与日切配置。
    """
    cfg = market_config(market, timezone=timezone, holidays=holidays,
                        day_start_hour=day_start_hour)
    stamps = _stamps_from(frame)
    if len(stamps):
        try:
            stamps = to_market_time(stamps, market)
        except Exception:                                        # noqa: BLE001
            ...
    rows = len(stamps)
    report: dict[str, Any] = {
        'rows': int(rows),
        'from': _iso(stamps.iloc[0]) if rows else '',
        'to': _iso(stamps.iloc[-1]) if rows else '',
        'period_seconds': None,
        'source': str(source or ''),
        'revision': str(revision or ''),
        'price_basis': str(price_basis or 'last'),
        'market': cfg.get('market') or normalize_market(market),
        'timezone': cfg.get('timezone') or 'UTC',
        'day_start_hour': int(cfg.get('day_start_hour') or 0),
        'gaps': [],
        'missing': 0,
        'complete': True,
        'method': 'period',
    }
    if rows == 0:
        report['complete'] = True
        return report
    unique_stamps = sorted(set(stamps.tolist()))
    actual_set = set(unique_stamps)
    if expected_times is not None:
        expected = []
        for item in expected_times:
            try:
                expected.append(pd.Timestamp(item))
            except Exception:                                    # noqa: BLE001
                continue
        expected = sorted(set(expected))
        if expected:
            present = {item for item in expected if item in actual_set}
            missing = [item for item in expected if item not in actual_set]
            report['method'] = 'expected_times'
            report['gaps'] = _gap_groups(missing, present, expected)
            report['missing'] = int(len(missing))
            report['complete'] = not missing
            if period_seconds is not None:
                report['period_seconds'] = float(period_seconds)
            elif len(expected) >= 2:
                span = (pd.Timestamp(expected[-1]) -
                        pd.Timestamp(expected[0])).total_seconds()
                count = len(expected) - 1
                if count > 0:
                    report['period_seconds'] = round(span / count, 6)
            return report
    # 周期：显式给的优先，否则用相邻时间差中位数推断
    inferred = None
    if len(unique_stamps) >= 2:
        deltas = [
            (pd.Timestamp(unique_stamps[index]) -
             pd.Timestamp(unique_stamps[index - 1])).total_seconds()
            for index in range(1, len(unique_stamps))
        ]
        positive = [value for value in deltas if value > 0]
        if positive:
            inferred = float(np.median(positive))
    period = float(period_seconds) if period_seconds is not None else inferred
    if period is not None and period > 0:
        report['period_seconds'] = round(period, 6)
    # 日线及以上：优先按交易日历判定，避免周末被当成缺口 ✓
    if period is not None and period >= 86400:
        report['method'] = 'calendar'
        start_day = pd.Timestamp(unique_stamps[0]).normalize()
        end_day = pd.Timestamp(unique_stamps[-1]).normalize()
        calendars = pd.date_range(start_day, end_day, freq='D') \
            if (end_day - start_day).days >= 0 else []
        if trading_days is not None:
            expected_days = [stamp for stamp in calendars
                             if _is_trading_day(stamp, trading_days)]
        else:
            allowed = set(_weekdays_of(market))
            holiday_set = set(cfg.get('holidays') or [])
            expected_days = [stamp for stamp in calendars
                             if pd.Timestamp(stamp).weekday() in allowed
                             and pd.Timestamp(stamp).date().isoformat()
                             not in holiday_set]
        if expected_days:
            actual_dates = {pd.Timestamp(item).date()
                            for item in unique_stamps}
            present = {pd.Timestamp(item) for item in expected_days
                       if item.date() in actual_dates}
            missing = [pd.Timestamp(item) for item in expected_days
                       if item.date() not in actual_dates]
            report['gaps'] = _gap_groups(missing, present, expected_days)
            report['missing'] = int(len(missing))
            report['complete'] = not missing
            return report
    if period is not None and period > 0 and len(unique_stamps) >= 2:
        gaps: list[dict[str, Any]] = []
        missing_total = 0
        for index in range(1, len(unique_stamps)):
            before = pd.Timestamp(unique_stamps[index - 1])
            after = pd.Timestamp(unique_stamps[index])
            delta = (after - before).total_seconds()
            if delta <= period * 1.5:
                continue
            count = max(1, int(round(delta / period)) - 1)
            missing_total += count
            gaps.append({
                'after': _iso(before),
                'before': _iso(after),
                'first_missing': _iso(before + pd.to_timedelta(period, unit='s')),
                'last_missing': _iso(after - pd.to_timedelta(period, unit='s')),
                'missing': int(count),
                'seconds': float(delta),
            })
        report['gaps'] = gaps
        report['missing'] = int(missing_total)
        report['complete'] = not gaps
    return report


# ---------------------------------------------------------------------------
# 付费源保护 / dry-run 估算
# ---------------------------------------------------------------------------
def _parse_rows(plan: dict[str, Any]) -> Optional[int]:
    for key in ('rows', 'estimated_rows', 'n_rows'):
        value = plan.get(key)
        if value is not None:
            try:
                return max(0, int(float(value)))
            except (TypeError, ValueError):
                continue
    period = plan.get('period_seconds') or plan.get('period')
    start = plan.get('start') or plan.get('from')
    end = plan.get('end') or plan.get('to')
    if period and start is not None and end is not None:
        try:
            period_value = float(period)
            if period_value <= 0:
                return None
            span = (pd.Timestamp(end) - pd.Timestamp(start)).total_seconds()
            if span < 0:
                return None
            per_symbol = int(span // period_value) + 1
            symbols = plan.get('symbols') or plan.get('instruments') or []
            if isinstance(symbols, str):
                symbols = [item.strip() for item in symbols.split(',')
                           if item.strip()]
            count = int(plan.get('symbols_count') or max(1, len(symbols)))
            return max(0, per_symbol) * max(1, count)
        except Exception:                                        # noqa: BLE001
            return None
    bars = plan.get('bars') or plan.get('bars_per_symbol')
    if bars is not None:
        try:
            symbols = plan.get('symbols') or plan.get('instruments') or []
            if isinstance(symbols, str):
                symbols = [item.strip() for item in symbols.split(',')
                           if item.strip()]
            count = int(plan.get('symbols_count') or max(1, len(symbols)))
            return max(0, int(float(bars))) * max(1, count)
        except (TypeError, ValueError):
            return None
    return None


def estimate_fetch(plan: dict[str, Any],
                   *, governance: Optional[DataGovernance] = None
                   ) -> dict[str, Any]:
    """fetch dry-run：估算体积 / 行数 / 费用，并判断是否需要付费确认 ✓

    不发起任何请求。付费源（含未登记源保守处理）在 ``confirm_paid`` 为
    False 时返回 ``status='confirm_required'``、``can_fetch=False``。
    """
    if not isinstance(plan, dict):
        raise ValueError('estimate_fetch 需要 plan 字典')
    gov = governance or DataGovernance()
    source = str(plan.get('source') or plan.get('provider')
                 or 'unknown').strip().lower()
    info = gov.source_info(source)
    billing = str(info.get('billing') or 'paid').lower()
    kind = str(plan.get('kind') or plan.get('data_kind')
               or 'bars').lower()
    symbols = plan.get('symbols') or plan.get('instruments') or []
    if isinstance(symbols, str):
        symbols = [item.strip() for item in symbols.split(',')
                   if item.strip()]
    n_symbols = int(plan.get('symbols_count') or max(1, len(symbols or [])))
    rows = _parse_rows(plan)
    bytes_per_row = plan.get('bytes_per_row')
    if bytes_per_row is None:
        bytes_per_row = info.get('bytes_per_row')
    if bytes_per_row is None:
        bytes_per_row = DEFAULT_BYTES_PER_ROW.get(kind, 48)
    estimated_bytes = plan.get('estimated_bytes')
    if estimated_bytes is None and rows is not None:
        estimated_bytes = int(rows) * int(bytes_per_row)
    if estimated_bytes is not None:
        try:
            estimated_bytes = max(0, int(float(estimated_bytes)))
        except (TypeError, ValueError):
            estimated_bytes = None
    cost: Optional[float] = None
    if billing == 'free':
        cost = 0.0
    else:
        try:
            if plan.get('cost') is not None:
                cost = float(plan['cost'])
            elif plan.get('cost_per_row') is not None and rows is not None:
                cost = float(rows) * float(plan['cost_per_row'])
            elif info.get('cost_per_row') is not None and rows is not None:
                cost = float(rows) * float(info['cost_per_row'])
            elif plan.get('cost_per_gb') is not None \
                    and estimated_bytes is not None:
                cost = float(estimated_bytes) / 1e9 * float(
                    plan['cost_per_gb'])
            elif info.get('cost_per_gb') is not None \
                    and estimated_bytes is not None:
                cost = float(estimated_bytes) / 1e9 * float(
                    info['cost_per_gb'])
        except (TypeError, ValueError):
            cost = None
    confirmed = _truthy(plan.get('confirm_paid') or plan.get('confirmed')
                        or plan.get('confirm'))
    requires = billing == 'paid'
    can_fetch = (not requires) or confirmed
    status = ('free' if not requires else
              ('confirmed' if confirmed else 'confirm_required'))
    return {
        'source': source,
        'billing': billing,
        'kind': kind,
        'n_symbols': n_symbols,
        'estimated_rows': rows,
        'estimated_bytes': estimated_bytes,
        'estimated_cost': (round(float(cost), 6) if cost is not None else None),
        'currency': str(info.get('currency') or 'USD'),
        'requires_confirmation': requires,
        'confirmed': bool(confirmed),
        'can_fetch': bool(can_fetch),
        'status': status,
        'unregistered': bool(info.get('unregistered')),
        'note': str(info.get('note') or ''),
    }


def guarded_fetch(plan: dict[str, Any], fetcher: Callable[[dict[str, Any]], Any],
                  *, governance: Optional[DataGovernance] = None
                  ) -> dict[str, Any]:
    """付费源未确认时不调用 fetcher；免费或已确认才真正请求 ✓

    B2：如果 plan 带 ``name`` + ``source``，调用前先做单序列单源校验；
    已登记为其他来源且未显式 ``allow_mix`` → 直接拒绝，不调用 fetcher。
    """
    gov = governance or DataGovernance()
    estimate = estimate_fetch(plan, governance=gov)
    name = str(plan.get('name') or plan.get('dataset') or '').strip()
    source = str(plan.get('source') or plan.get('provider') or '').strip()
    if name and source:
        check = gov.check_source(name, source,
                                 allow_mix=bool(plan.get('allow_mix')))
        if not check.get('ok'):
            return {
                'ok': False,
                'status': 'source_conflict',
                'called': False,
                'estimate': estimate,
                'result': None,
                'reason': str(check.get('reason') or '数据源冲突'),
            }
    if not estimate.get('can_fetch'):
        return {
            'ok': False,
            'status': 'confirm_required',
            'called': False,
            'estimate': estimate,
            'result': None,
        }
    try:
        result = fetcher(plan)
    except Exception as error:                                  # noqa: BLE001
        return {
            'ok': False,
            'status': 'error',
            'called': True,
            'error': f'{type(error).__name__}: {error}',
            'estimate': estimate,
            'result': None,
        }
    return {
        'ok': True,
        'status': 'done',
        'called': True,
        'estimate': estimate,
        'result': result,
    }


__all__ = [
    'DEFAULT_SOURCES', 'DEFAULT_BYTES_PER_ROW', 'DataGovernance',
    'auto_update_enabled', 'set_auto_update', 'default_governance_path',
    'coverage_report', 'estimate_fetch', 'guarded_fetch',
]
