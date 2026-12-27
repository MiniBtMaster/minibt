# coding: utf-8
"""货币展示配置（G4）：符号 / 小数位 / 可选折算。

只负责**展示层**格式化；不做真实汇率抓取。汇率折算必须由调用方 /
`currency_display` 设置显式提供 `rates`（每 1 单位基准货币对应的目标货币
数量，例如 base=CNY、rates={"CNY": 1, "USD": 0.14}）。不提供 rates 时
只按原币种格式化。
"""
from __future__ import annotations

import copy
import json
import math
import os
import time
import urllib.parse
import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from . import market_sessions as _sessions

#: 内置货币元数据：代码 → (符号, 默认小数位, 名称)
DEFAULT_CURRENCIES: dict[str, dict[str, Any]] = {
    'CNY': {'symbol': '¥', 'decimals': 2, 'name': 'Chinese Yuan'},
    'USD': {'symbol': '$', 'decimals': 2, 'name': 'US Dollar'},
    'HKD': {'symbol': 'HK$', 'decimals': 2, 'name': 'Hong Kong Dollar'},
    'JPY': {'symbol': '¥', 'decimals': 0, 'name': 'Japanese Yen'},
    'EUR': {'symbol': '€', 'decimals': 2, 'name': 'Euro'},
    'GBP': {'symbol': '£', 'decimals': 2, 'name': 'British Pound'},
    'BTC': {'symbol': '₿', 'decimals': 6, 'name': 'Bitcoin'},
    'USDT': {'symbol': '₮', 'decimals': 2, 'name': 'Tether'},
    # ---- 2026-12-25：面向全球使用者补齐主要币种 ----
    'SGD': {'symbol': 'S$', 'decimals': 2, 'name': 'Singapore Dollar'},
    'KRW': {'symbol': '₩', 'decimals': 0, 'name': 'South Korean Won'},
    'INR': {'symbol': '₹', 'decimals': 2, 'name': 'Indian Rupee'},
    'TWD': {'symbol': 'NT$', 'decimals': 2, 'name': 'New Taiwan Dollar'},
    'BRL': {'symbol': 'R$', 'decimals': 2, 'name': 'Brazilian Real'},
    'MXN': {'symbol': 'MX$', 'decimals': 2, 'name': 'Mexican Peso'},
    'AUD': {'symbol': 'A$', 'decimals': 2, 'name': 'Australian Dollar'},
    'NZD': {'symbol': 'NZ$', 'decimals': 2, 'name': 'New Zealand Dollar'},
    'CAD': {'symbol': 'C$', 'decimals': 2, 'name': 'Canadian Dollar'},
    'CHF': {'symbol': 'CHF', 'decimals': 2, 'name': 'Swiss Franc'},
    'SEK': {'symbol': 'kr', 'decimals': 2, 'name': 'Swedish Krona'},
    'NOK': {'symbol': 'kr', 'decimals': 2, 'name': 'Norwegian Krone'},
    'ZAR': {'symbol': 'R', 'decimals': 2, 'name': 'South African Rand'},
    'MYR': {'symbol': 'RM', 'decimals': 2, 'name': 'Malaysian Ringgit'},
    'IDR': {'symbol': 'Rp', 'decimals': 0, 'name': 'Indonesian Rupiah'},
}

#: 汇率查询用的 Yahoo 代码：**1 美元 = ? 该币种**（实测全部可用 ✓）
FX_USD_PAIRS: dict[str, str] = {
    'CNY': 'USDCNY=X', 'JPY': 'USDJPY=X', 'HKD': 'USDHKD=X',
    'SGD': 'USDSGD=X', 'KRW': 'USDKRW=X', 'INR': 'USDINR=X',
    'TWD': 'USDTWD=X', 'BRL': 'USDBRL=X', 'MXN': 'USDMXN=X',
    'CHF': 'USDCHF=X', 'CAD': 'USDCAD=X', 'SEK': 'USDSEK=X',
    'NOK': 'USDNOK=X', 'ZAR': 'USDZAR=X', 'MYR': 'USDMYR=X',
    'IDR': 'USDIDR=X', 'AUD': 'USDAUD=X', 'EUR': 'USDEUR=X',
    'GBP': 'USDGBP=X', 'NZD': 'USDNZD=X',
}

#: 汇率磁盘缓存（`{at, rates}`；6 小时有效 ✓）
FX_CACHE_FILE = os.path.join(os.path.expanduser('~'), '.minibt',
                             'fx_rates.json')
FX_TTL = 6 * 3600.0
_FX_MEMO: dict[str, Any] = {'at': 0.0, 'rates': {}}

#: 全球品种 → 展示货币（`GLOBAL.DAX` → EUR 等）✓
GLOBAL_CURRENCY: dict[str, str] = {
    'GLOBAL.SPX': 'USD', 'GLOBAL.NDX': 'USD', 'GLOBAL.DJI': 'USD',
    'GLOBAL.RUT': 'USD', 'GLOBAL.VIX': 'USD',
    'GLOBAL.US2Y': 'USD', 'GLOBAL.US3M': 'USD', 'GLOBAL.US5Y': 'USD',
    'GLOBAL.US10Y': 'USD', 'GLOBAL.US30Y': 'USD',
    'GLOBAL.DXY': 'USD', 'GLOBAL.CL': 'USD', 'GLOBAL.BZ': 'USD',
    'GLOBAL.GC': 'USD', 'GLOBAL.SI': 'USD', 'GLOBAL.HG': 'USD',
    'GLOBAL.NG': 'USD', 'GLOBAL.PL': 'USD', 'GLOBAL.PA': 'USD',
    'GLOBAL.ZC': 'USD', 'GLOBAL.ZS': 'USD', 'GLOBAL.ZW': 'USD',
    'GLOBAL.KC': 'USD', 'GLOBAL.SB': 'USD', 'GLOBAL.CT': 'USD',
    'GLOBAL.BTC': 'USD', 'GLOBAL.ETH': 'USD',
    'GLOBAL.GSPTSE': 'CAD', 'GLOBAL.BVSP': 'BRL', 'GLOBAL.MXX': 'MXN',
    'GLOBAL.HSI': 'HKD', 'GLOBAL.SSEC': 'CNY', 'GLOBAL.N225': 'JPY',
    'GLOBAL.TWII': 'TWD', 'GLOBAL.KS11': 'KRW', 'GLOBAL.KS200': 'KRW',
    'GLOBAL.AXJO': 'AUD', 'GLOBAL.STI': 'SGD', 'GLOBAL.KLSE': 'MYR',
    'GLOBAL.JKSE': 'IDR', 'GLOBAL.NSEI': 'INR', 'GLOBAL.BSESN': 'INR',
    'GLOBAL.DAX': 'EUR', 'GLOBAL.SX5E': 'EUR', 'GLOBAL.AEX': 'EUR',
    'GLOBAL.IBEX': 'EUR', 'GLOBAL.FTSE': 'GBP', 'GLOBAL.SSMI': 'CHF',
    'GLOBAL.EURUSD': 'USD', 'GLOBAL.USDJPY': 'JPY',
    'GLOBAL.GBPUSD': 'USD', 'GLOBAL.USDCNY': 'CNY',
}

DEFAULT_CONFIG: dict[str, Any] = {
    'base': 'CNY',
    'symbols': {},
    'decimals': {},
    'rates': {},
    'symbol_position': 'prefix',
    'thousands': True,
    #: 没显式给 `rates` 时用**本地缓存**的汇率补上（不联网 ✓）
    'auto_rates': True,
}


def _safe_code(value: Any) -> str:
    return str(value or '').strip().upper()


def _safe_decimals(value: Any, fallback: int = 2) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(0, min(8, number))


def _safe_rate(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def normalize_currency_config(raw: Any = None) -> dict[str, Any]:
    """规范化货币展示配置（非法项忽略 / 回落默认 ✓）"""
    out = copy.deepcopy(DEFAULT_CONFIG)
    # 兼容 settings 里包一层 {"currency_display": {...}}
    source = raw
    if isinstance(raw, dict) and isinstance(raw.get('currency_display'), dict):
        source = raw.get('currency_display')
    if isinstance(source, str):
        text = source.strip()
        if text:
            try:
                source = json.loads(text)
            except ValueError:
                source = None
        else:
            source = None
    if not isinstance(source, dict):
        return out
    base = _safe_code(source.get('base'))
    if base:
        out['base'] = base
    symbols = source.get('symbols')
    if isinstance(symbols, dict):
        for code, symbol in symbols.items():
            key = _safe_code(code)
            if key and str(symbol or '').strip():
                out['symbols'][key] = str(symbol).strip()
    decimals = source.get('decimals')
    if isinstance(decimals, dict):
        for code, value in decimals.items():
            key = _safe_code(code)
            if key:
                out['decimals'][key] = _safe_decimals(value)
    rates = source.get('rates')
    if isinstance(rates, dict):
        for code, value in rates.items():
            key = _safe_code(code)
            rate = _safe_rate(value)
            if key and rate is not None:
                out['rates'][key] = rate
    pos = str(source.get('symbol_position') or 'prefix').lower()
    out['symbol_position'] = 'suffix' if pos == 'suffix' else 'prefix'
    if 'thousands' in source:
        out['thousands'] = source.get('thousands') is not False
    if 'auto_rates' in source:
        out['auto_rates'] = source.get('auto_rates') is not False
    return out


# ------------------------------------------------------------ 汇率（Yahoo）
def _fx_cache_path() -> str:
    return FX_CACHE_FILE


def fx_rates(*, refresh: bool = False, timeout: float = 8.0) -> dict[str, float]:
    """美元汇率 `{CODE: 1 美元 = ? 该币种}`（含 `USD: 1.0`）✓

    顺序：内存 → 磁盘 `~/.minibt/fx_rates.json`（6 小时有效）→
    **只有 `refresh=True`** 才联网（Yahoo `USD<CODE>=X`，走 `global_market._http_json`
    → 自动带代理 ✓）。
    """
    now = time.time()
    memo = _FX_MEMO.get('rates') or {}
    if not refresh and memo and now - float(_FX_MEMO.get('at') or 0) < FX_TTL:
        return dict(memo)
    if not refresh:
        rates: dict[str, float] = {}
        try:
            with open(_fx_cache_path(), encoding='utf-8') as handle:
                data = json.load(handle)
            at = float(data.get('at') or 0)
            rates = {str(k).upper(): float(v)
                     for k, v in (data.get('rates') or {}).items()
                     if _safe_rate(v) is not None}
            if rates and now - at < FX_TTL:
                _FX_MEMO.update({'at': at, 'rates': rates})
                return dict(rates)
        except Exception:                                        # noqa: BLE001
            ...
        # 过期的也先用着（总比没有强 ✓）
        if rates:
            return dict(rates)
        return {}
    fetched = _fetch_fx_rates(timeout=timeout)
    if not fetched:
        return dict(memo)
    return dict(fetched)


def _fetch_fx_rates(timeout: float = 8.0) -> dict[str, float]:
    """联网拉一次汇率（Yahoo spark 批量；失败 → {} ✓）"""
    try:
        from .global_market import SPARK_URL, _http_json
    except Exception:                                            # noqa: BLE001
        return {}
    codes = list(FX_USD_PAIRS)
    joined = ','.join(FX_USD_PAIRS[code] for code in codes)
    url = (SPARK_URL + '?symbols=' + urllib.parse.quote(joined, safe='')
           + '&range=1d&interval=5m')
    try:
        payload = _http_json(url, timeout=timeout)
    except Exception:                                            # noqa: BLE001
        return {}
    by_pair = {FX_USD_PAIRS[code]: code for code in codes}
    rates: dict[str, float] = {'USD': 1.0}
    for pair, value in (payload or {}).items():
        code = by_pair.get(str(pair))
        if not code or not isinstance(value, dict):
            continue
        price = _safe_rate(value.get('fulldayPrice'))
        if price is None:
            closes = [item for item in (value.get('close') or [])
                      if _safe_rate(item) is not None]
            price = _safe_rate(closes[-1]) if closes else None
        if price:
            rates[code] = float(price)
    if len(rates) <= 1:
        return {}
    now = time.time()
    _FX_MEMO.update({'at': now, 'rates': rates})
    try:
        folder = os.path.dirname(_fx_cache_path())
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = _fx_cache_path() + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump({'at': now, 'rates': rates}, handle,
                      ensure_ascii=False, indent=2)
        os.replace(tmp, _fx_cache_path())
    except Exception:                                            # noqa: BLE001
        ...
    return rates


def refresh_fx_rates(timeout: float = 8.0) -> dict[str, float]:
    """强制联网刷新汇率（设置页「刷新汇率」/ 后台任务用）✓"""
    return fx_rates(refresh=True, timeout=timeout)


def rates_for_base(base: str = 'CNY',
                   rates: dict[str, float] | None = None) -> dict[str, float]:
    """转成 `currency_display.rates` 需要的「1 单位基准 = ? 目标币种」✓

    例：base=CNY、USDCNY=6.68 → `{'USD': 0.1496, 'CNY': 1.0, 'JPY': 24.2, …}`
    """
    usd = dict(rates or fx_rates())
    base = _safe_code(base) or 'CNY'
    base_rate = _safe_rate(usd.get(base)) or (1.0 if base == 'USD' else None)
    if not base_rate:
        return {}
    out: dict[str, float] = {}
    for code, value in usd.items():
        rate = _safe_rate(value)
        if rate:
            out[code] = rate / base_rate
    return out


def _apply_auto_rates(cfg: dict[str, Any]) -> dict[str, Any]:
    """`auto_rates` 且 `rates` 为空 → 用**本地缓存**的汇率补上（不联网 ✓）"""
    if not cfg.get('auto_rates') or cfg.get('rates'):
        return cfg
    cached = fx_rates()                       # 只读缓存（内存 / 磁盘）
    if not cached:
        return cfg
    rates = rates_for_base(str(cfg.get('base') or 'CNY'), cached)
    if rates:
        cfg = dict(cfg)
        cfg['rates'] = rates
    return cfg


def config_from_settings(settings: Any = None) -> dict[str, Any]:
    """从 user_prefs settings 读取 `currency_display`（`auto_rates` 会自动补汇率）✓"""
    if isinstance(settings, dict):
        cfg = normalize_currency_config(settings.get('currency_display'))
    else:
        cfg = normalize_currency_config(None)
    return _apply_auto_rates(cfg)


def _env_config() -> dict[str, Any]:
    raw = os.environ.get('MINIBT_DESK_CURRENCY_DISPLAY') or ''
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def currency_for_symbol(symbol: str) -> str:
    """代码 → 展示货币（国内期货/股票 CNY；港股 HKD；美股 USD；加密按计价）✓

    全球品种（`GLOBAL.*`）按品种所在市场 → USD / EUR / GBP / JPY / HKD /
    CNY / KRW / TWD / INR / BRL / CAD / MXN / AUD / SGD / MYR / IDR / CHF ✓
    """
    text = str(symbol or '').strip()
    if text.upper().startswith('GLOBAL.'):
        code = GLOBAL_CURRENCY.get(text.upper(), '')
        if code:
            return code
    market = _sessions.market_of(text)
    if market in ('cn_futures', 'cn_stock'):
        return 'CNY'
    if market == 'hk_stock':
        return 'HKD'
    if market == 'us_stock':
        return 'USD'
    if market == 'crypto':
        upper = text.upper()
        if 'USDT' in upper or upper.startswith('USDT'):
            return 'USDT'
        if 'BTC' in upper and upper.endswith('BTC'):
            return 'BTC'
        return 'USD'
    if market == 'global_futures':
        return 'USD'
    return ''


def currency_symbol(code: str, config: Any = None) -> str:
    cfg = normalize_currency_config(config)
    key = _safe_code(code)
    if key in cfg['symbols']:
        return str(cfg['symbols'][key])
    if key in DEFAULT_CURRENCIES:
        return str(DEFAULT_CURRENCIES[key]['symbol'])
    return key


def currency_decimals(code: str, config: Any = None) -> int:
    cfg = normalize_currency_config(config)
    key = _safe_code(code)
    if key in cfg['decimals']:
        return _safe_decimals(cfg['decimals'][key])
    if key in DEFAULT_CURRENCIES:
        return int(DEFAULT_CURRENCIES[key]['decimals'])
    return 2


def convert_amount(value: Any, from_code: str, to_code: str,
                   config: Any = None) -> float | None:
    """按显式 rates 折算；缺少汇率 / 非有限值返回 None ✓

    ``rates[code]`` = 每 1 单位基准货币对应的该货币数量。
    """
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(amount):
        return None
    source = _safe_code(from_code)
    target = _safe_code(to_code)
    if not source or not target:
        return None
    if source == target:
        return amount
    cfg = normalize_currency_config(config)
    rates = cfg['rates']
    from_rate = _safe_rate(rates.get(source))
    to_rate = _safe_rate(rates.get(target))
    if from_rate is None or to_rate is None:
        return None
    return amount * to_rate / from_rate


def format_money(value: Any, currency: str = 'CNY',
                 config: Any = None) -> str:
    """格式化金额：符号 + 千分位 + 币种小数位（invalid → '--'）✓"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return '--'
    if not math.isfinite(number):
        return '--'
    cfg = normalize_currency_config(config)
    code = _safe_code(currency) or _safe_code(cfg.get('base')) or 'CNY'
    decimals = currency_decimals(code, cfg)
    try:
        rounded = Decimal(str(abs(number))).quantize(
            Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    except Exception:                                      # noqa: BLE001
        return '--'
    if cfg.get('thousands') is not False:
        body = f'{rounded:,.{decimals}f}'
    else:
        body = f'{rounded:.{decimals}f}'
    sign = '-' if number < 0 and rounded != 0 else ''
    symbol = currency_symbol(code, cfg)
    known = code in DEFAULT_CURRENCIES or code in cfg['symbols']
    if cfg.get('symbol_position') == 'suffix':
        if known and symbol:
            return f'{sign}{body} {symbol}'
        return f'{sign}{body} {code}'.strip()
    if known and symbol:
        return f'{sign}{symbol}{body}'
    return f'{sign}{body} {code}'.strip()


def format_symbol_price(symbol: str, value: Any,
                        config: Any = None) -> str:
    """按代码所属市场选择货币后格式化 ✓"""
    code = currency_for_symbol(symbol) or normalize_currency_config(
        config).get('base') or 'CNY'
    return format_money(value, code, config)
