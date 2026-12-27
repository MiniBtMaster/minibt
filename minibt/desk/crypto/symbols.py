"""加密代码规范化：`BINANCE.BTCUSDT` ↔ 交易所原生 `BTCUSDT`。

desk 里所有代码都是 ``前缀.原生代码``（见 `symbols.PREFIX_OWNER`）：

* ``BINANCE.BTCUSDT``   → 币安**现货**
* ``BINANCEUM.BTCUSDT`` → 币安 **U 本位**永续
* ``BINANCECM.BTCUSD_PERP`` → 币安**币本位**永续

交易所原生代码**不改写**（`BTCUSDT` / `BTCUSD_PERP` 原样），
这样缓存键、自选、搜索索引、策略文件都能直接复用 ✓。
"""
from __future__ import annotations

import math

#: 市场 → desk 代码前缀（**默认所** = 币安；其它所直接查 `MARKET_BY_PREFIX` ✓）
PREFIX_BY_MARKET = {'SPOT': 'BINANCE', 'UM': 'BINANCEUM', 'CM': 'BINANCECM'}

#: desk 代码前缀 → 市场（**所有已接入的所**都要登记，否则 `split_symbol`
#: 会把 `OKX.*` / `BYBIT.*` 当成「不是加密代码」→ 行情源找不到 ✗）
MARKET_BY_PREFIX = {
    'BINANCE': 'SPOT', 'BINANCEUM': 'UM', 'BINANCECM': 'CM',
    'OKX': 'SPOT', 'OKXSWAP': 'UM',
    'BYBIT': 'SPOT', 'BYBITLIN': 'UM',
}

#: 市场 → desk 类型键（报价页 chips）
TYPE_BY_MARKET = {'SPOT': 'CRYPTO_SPOT', 'UM': 'CRYPTO_UM',
                  'CM': 'CRYPTO_CM'}

#: desk 类型键 → 市场
MARKET_BY_TYPE = {value: key for key, value in TYPE_BY_MARKET.items()}

#: 市场中文（日志 / 名称后缀）
MARKET_LABELS = {'SPOT': '现货', 'UM': 'U本位永续', 'CM': '币本位永续'}


def split_symbol(symbol: str) -> tuple[str, str, str]:
    """``BINANCE.BTCUSDT`` → ``('BINANCE', 'BTCUSDT', 'SPOT')``

    不是加密代码（前缀不认识）→ ``('', '', '')`` ✓
    """
    text = str(symbol or '').strip().upper()
    if '.' not in text:
        return '', '', ''
    head, native = text.split('.', 1)
    market = MARKET_BY_PREFIX.get(head, '')
    if not market or not native:
        return '', '', ''
    return head, native, market


def make_symbol(prefix: str, native: str) -> str:
    """``('BINANCE', 'BTCUSDT')`` → ``'BINANCE.BTCUSDT'`` ✓"""
    head = str(prefix or '').strip().upper()
    code = str(native or '').strip().upper()
    if not head or not code:
        return ''
    return f'{head}.{code}'


def type_of_prefix(prefix: str) -> str:
    """代码前缀 → desk 类型键（`BINANCE` → `CRYPTO_SPOT` ✓）"""
    market = MARKET_BY_PREFIX.get(str(prefix or '').strip().upper(), '')
    return TYPE_BY_MARKET.get(market, '')


def display_name(native: str, market: str = 'SPOT',
                 base: str = '', quote: str = '') -> str:
    """原生代码 → 人看的名字（``BTCUSDT`` → ``BTC/USDT`` ✓）"""
    code = str(native or '').strip().upper()
    head = str(base or '').strip().upper()
    tail = str(quote or '').strip().upper()
    if not (head and tail):
        known = ('USDT', 'USDC', 'FDUSD', 'TUSD', 'BUSD', 'BTC', 'ETH',
                 'BNB', 'USD')
        for item in known:
            if code.endswith(item) and len(code) > len(item):
                head, tail = code[:-len(item)], item
                break
    name = f'{head}/{tail}' if (head and tail) else code
    market = str(market or 'SPOT').upper()
    if market == 'SPOT':
        return name
    return f'{name} {MARKET_LABELS.get(market, market)}'


def is_leveraged(base: str) -> bool:
    """杠杆代币（`BTCUP` / `ETHDOWN` / `BTCBULL`）—— 不该出现在现货表 ✓"""
    text = str(base or '').upper()
    return any(text.endswith(suffix) for suffix in
               ('UP', 'DOWN', 'BULL', 'BEAR', '3L', '3S', '5L', '5S'))


def sort_key(symbol: str) -> tuple:
    """报价表排序：主流币优先 → 计价 USDT 优先 → 代码短的优先 → 字母序 ✓"""
    _head, native, _market = split_symbol(str(symbol or '').upper())
    if not native and '.' in str(symbol or ''):
        native = str(symbol).split('.', 1)[1].upper()
    majors = ('BTC', 'ETH', 'SOL', 'BNB', 'XRP', 'DOGE', 'ADA', 'TON',
              'AVAX', 'LINK')
    base = native
    for quote in ('USDT', 'USDC', 'FDUSD', 'USD', 'BTC', 'ETH'):
        if native.endswith(quote) and len(native) > len(quote):
            base = native[:-len(quote)]
            break
    rank = majors.index(base) if base in majors else len(majors)
    return (rank, len(native), native)


def finite(value, default=None):
    """安全转 float（NaN / inf / 空串 → ``default``）✓"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return number
