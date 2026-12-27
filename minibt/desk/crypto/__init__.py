"""加密行情：多交易所适配（币安 / OKX / Bybit …）。

与 `feeds.py` 的分工：

* :mod:`minibt.desk.crypto.base` —— 交易所抽象（每个所 ~150 行）✓
* :mod:`minibt.desk.crypto.binance` / `okx` / `bybit` —— 各所实现 ✓
* :mod:`minibt.desk.crypto.feed` —— :class:`CryptoFeed`（`BaseFeed` 子类，
  **唯一网络线程 + 内存缓存**，desk 主线程只读缓存 ✓）
* :mod:`minibt.desk.crypto.ws` —— 合并流 + 订阅 diff + 重连 ✓
"""
from __future__ import annotations

import importlib
import os
from typing import Any

from .base import CryptoExchange
from .feed import CryptoFeed
from .symbols import (
    MARKET_BY_TYPE,
    PREFIX_BY_MARKET,
    make_symbol,
    split_symbol,
    type_of_prefix,
)

__all__ = [
    'FACTORIES',
    'MARKET_BY_TYPE',
    'PREFIX_BY_MARKET',
    'CryptoExchange',
    'CryptoFeed',
    'enabled_exchanges',
    'make_exchange',
    'make_symbol',
    'split_symbol',
    'type_of_prefix',
]

#: 已接入的交易所 → ``(模块名, 类名, 支持的市场)``
FACTORIES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    'binance': ('binance', 'BinanceExchange', ('SPOT', 'UM', 'CM')),
    'okx': ('okx', 'OkxExchange', ('SPOT', 'UM')),
    'bybit': ('bybit', 'BybitExchange', ('SPOT', 'UM')),
}


def make_exchange(name: str, market: str = 'SPOT', *,
                  proxy: str = '') -> Any | None:
    """按名字造一个适配器（`binance` / `okx` / `bybit`；未知 → ``None`` ✓）"""
    entry = FACTORIES.get(str(name or '').lower())
    if entry is None:
        return None
    market = str(market or 'SPOT').upper()
    if market not in entry[2]:
        return None
    module = importlib.import_module(f'.{entry[0]}', __package__)
    maker = getattr(module, entry[1])
    return maker(market=market, proxy=proxy)


def enabled_exchanges(markets=None, proxy: str = '',
                      names: str | list | None = None) -> list:
    """建启用的交易所（显式 `names` 优先，其次 `MINIBT_DESK_CRYPTO`）✓

    ``markets``：``{'SPOT', 'UM', 'CM'}`` 子集；默认读
    ``MINIBT_DESK_CRYPTO_MARKETS``（再默认 ``SPOT,UM``）。
    ``names``：`'binance,okx'` / `['binance', 'bybit']`（登录框里勾的 ✓）。
    每个「所 × 市场」一个适配器；该所不支持的市场自动跳过 ✓
    """
    if names is None:
        names = str(os.environ.get('MINIBT_DESK_CRYPTO') or 'binance')
    if isinstance(names, str):
        names = [item.strip().lower() for item in names.split(',')
                 if item.strip()]
    else:
        names = [str(item).strip().lower() for item in (names or [])
                 if str(item).strip()]
    if not names:
        names = ['binance']
    if markets is None:
        text = str(os.environ.get('MINIBT_DESK_CRYPTO_MARKETS') or 'SPOT,UM')
        markets = {item.strip().upper() for item in text.split(',')
                   if item.strip()}
    markets = {str(item).upper() for item in (markets or {'SPOT'})}
    out = []
    for name in names:
        entry = FACTORIES.get(name)
        if entry is None:
            continue
        for market in sorted(markets & set(entry[2])):
            try:
                # 每个市场可单独配代理：SPOT 直连、UM 走代理 ✓
                market_proxy = str(proxy or os.environ.get(
                    f'MINIBT_DESK_CRYPTO_{market}_PROXY') or '')
                exchange = make_exchange(name, market, proxy=market_proxy)
            except Exception as error:                       # noqa: BLE001
                print(f'[desk] 加密行情源创建失败（{name}/{market}）：'
                      f'{error!r}', flush=True)
                continue
            if exchange is not None:
                out.append(exchange)
    return out
