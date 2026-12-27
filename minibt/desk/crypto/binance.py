"""币安行情适配：现货 / U 本位 / 币本位（只读，不需要 API Key）✓

端点（同一个适配器按 `market` 换路径）：

========  ======================================  ==========================
市场      行情 / K 线                              合约清单
========  ======================================  ==========================
SPOT      ``/api/v3/ticker/24hr`` ``/api/v3/klines``  ``/api/v3/exchangeInfo``
UM        ``/fapi/v1/ticker/24hr`` ``/fapi/v1/klines``  ``/fapi/v1/exchangeInfo``
CM        ``/dapi/v1/ticker/24hr`` ``/dapi/v1/klines``  ``/dapi/v1/exchangeInfo``
========  ======================================  ==========================

⚠ 国内直连常 451 / 超时：SPOT 自动换 `data-api.binance.vision`；
  走代理请设 `MINIBT_DESK_CRYPTO_PROXY` 或在登录框里填 ✓
"""
from __future__ import annotations

from ..crypto.base import CryptoExchange
from ..crypto.http import HttpError
from ..crypto.symbols import display_name, finite, is_leveraged, make_symbol

#: 市场 → 端点配置
ROUTES = {
    'SPOT': {
        # ★ 公开行情优先走 `data-api.binance.vision`（官方「只看行情」域名，
        #   地区限制少、CDN 快）；连不上再回 api.binance.com ✓
        'hosts': ('https://data-api.binance.vision',
                  'https://api.binance.com'),
        'exchange_info': '/api/v3/exchangeInfo',
        'ticker': '/api/v3/ticker/24hr',
        'book': '/api/v3/ticker/bookTicker',
        'klines': '/api/v3/klines',
        'prefix': 'BINANCE',
        'label': '币安',
        # WebSocket 合并流（先试只看行情域名，连不上再换主站 ✓）
        'ws': ('wss://data-stream.binance.vision/stream',
               'wss://stream.binance.com:9443/stream'),
    },
    'UM': {
        'hosts': ('https://fapi.binance.com',),
        'exchange_info': '/fapi/v1/exchangeInfo',
        'ticker': '/fapi/v1/ticker/24hr',
        'book': '/fapi/v1/ticker/bookTicker',
        'klines': '/fapi/v1/klines',
        'prefix': 'BINANCEUM',
        'label': '币安',
        'ws': ('wss://fstream.binance.com/stream',),
    },
    'CM': {
        'hosts': ('https://dapi.binance.com',),
        'exchange_info': '/dapi/v1/exchangeInfo',
        'ticker': '/dapi/v1/ticker/24hr',
        'book': '/dapi/v1/ticker/bookTicker',
        'klines': '/dapi/v1/klines',
        'prefix': 'BINANCECM',
        'label': '币安',
        'ws': ('wss://dstream.binance.com/stream',),
    },
}

#: 现货计价资产（只保留主流，避免 2000+ 行全是冷门对 ✗）
SPOT_QUOTES = ('USDT', 'USDC', 'FDUSD', 'BTC', 'ETH')

#: U 本位计价资产
UM_QUOTES = ('USDT', 'USDC')

#: 一次请求最多带多少个 symbols（币安建议 ≤100）✓
BATCH = 100


def _float(value, default=0.0) -> float:
    number = finite(value)
    return default if number is None else number


def _filter_of(item: dict, name: str) -> dict:
    for entry in item.get('filters') or []:
        if str(entry.get('filterType') or '') == name:
            return entry
    return {}


class BinanceExchange(CryptoExchange):
    """币安（一个实例 = 一个市场：SPOT / UM / CM）✓"""

    name = 'binance'

    def __init__(self, market: str = 'SPOT', *, proxy: str = '',
                 host: str = '') -> None:
        market = str(market or 'SPOT').upper()
        route = ROUTES.get(market) or ROUTES['SPOT']
        super().__init__(proxy=proxy, host=host)
        self.market = market if market in ROUTES else 'SPOT'
        self.prefix = route['prefix']
        self.label = route['label']
        self.hosts = [host] if host else list(route['hosts'])

    def describe(self) -> str:
        return f'{self.label} · {self.market}'

    @property
    def stream_urls(self) -> tuple[str, ...]:
        """WebSocket 合并流地址（现货有备用域名 ✓）"""
        return tuple(ROUTES[self.market].get('ws') or ())

    @property
    def stream_proxy(self) -> str:
        return self.proxy

    # ------------------------------------------------------- 合约清单
    def fetch_instruments(self) -> list[dict]:
        route = ROUTES[self.market]
        payload = self.request_json(route['exchange_info'],
                                    weight=20 if self.market == 'SPOT' else 1,
                                    timeout=10.0)
        raw = payload.get('symbols') if isinstance(payload, dict) else None
        if not isinstance(raw, list):
            return []
        out: list[dict] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            if str(item.get('status') or '') != 'TRADING':
                continue
            native = str(item.get('symbol') or '').upper()
            base = str(item.get('baseAsset') or '').upper()
            quote = str(item.get('quoteAsset') or '').upper()
            if not native:
                continue
            contract = str(item.get('contractType') or '')
            if self.market == 'SPOT':
                if quote not in SPOT_QUOTES or not base:
                    continue
                if is_leveraged(base):
                    continue
                if item.get('isSpotTradingAllowed') is False:
                    continue
            elif self.market == 'UM':
                if contract != 'PERPETUAL' or quote not in UM_QUOTES:
                    continue
            else:                                   # CM
                if contract != 'PERPETUAL' or quote != 'USD':
                    continue
            tick = _float(_filter_of(item, 'PRICE_FILTER').get('tickSize'))
            step = _float(_filter_of(item, 'LOT_SIZE').get('stepSize'))
            out.append({
                'symbol': make_symbol(self.prefix, native),
                'native': native,
                'base': base,
                'quote': quote,
                'name': display_name(native, self.market, base, quote),
                'tick_size': tick or 0.01,
                'step_size': step,
                'market': self.market,
                'type': {'SPOT': 'CRYPTO_SPOT', 'UM': 'CRYPTO_UM',
                         'CM': 'CRYPTO_CM'}[self.market],
            })
        return out

    # ------------------------------------------------------------ 行情
    def fetch_tickers(self, natives: list[str]) -> dict[str, dict]:
        route = ROUTES[self.market]
        out: dict[str, dict] = {}
        codes = [str(item) for item in (natives or []) if item]
        if self.market == 'CM':
            # dapi 不支持 `symbols=[…]` → 一次拿全部（币本位只有几十个 ✓）
            try:
                payload = self.request_json(route['ticker'], weight=4,
                                            timeout=5.0)
            except HttpError:
                return {}
            for item in (payload if isinstance(payload, list) else [payload]):
                if isinstance(item, dict) and item.get('symbol'):
                    out[str(item['symbol']).upper()] = item
            return {code: out[code] for code in codes if code in out}
        for start in range(0, len(codes), BATCH):
            chunk = codes[start:start + BATCH]
            if not chunk:
                continue
            if len(chunk) == 1:
                params = {'symbol': chunk[0]}
            else:
                joined = '","'.join(chunk)
                params = {'symbols': f'["{joined}"]'}
            try:
                payload = self.request_json(route['ticker'], params,
                                            weight=4, timeout=5.0)
            except HttpError:
                continue
            rows = payload if isinstance(payload, list) else [payload]
            for item in rows or []:
                if not isinstance(item, dict):
                    continue
                native = str(item.get('symbol') or '').upper()
                if native:
                    out[native] = item
        return out

    def fetch_books(self, natives: list[str]) -> dict[str, dict]:
        route = ROUTES[self.market]
        out: dict[str, dict] = {}
        codes = [str(item) for item in (natives or []) if item]
        if self.market == 'CM':
            try:
                payload = self.request_json(route['book'], weight=4,
                                            timeout=5.0)
            except HttpError:
                return {}
            for item in (payload if isinstance(payload, list) else [payload]):
                if isinstance(item, dict) and item.get('symbol'):
                    out[str(item['symbol']).upper()] = item
            return {code: out[code] for code in codes if code in out}
        for start in range(0, len(codes), BATCH):
            chunk = codes[start:start + BATCH]
            if not chunk:
                continue
            joined = '","'.join(chunk)
            params = ({'symbol': chunk[0]} if len(chunk) == 1
                      else {'symbols': f'["{joined}"]'})
            try:
                payload = self.request_json(route['book'], params, weight=4,
                                            timeout=5.0)
            except HttpError:
                continue
            rows = payload if isinstance(payload, list) else [payload]
            for item in rows or []:
                if not isinstance(item, dict):
                    continue
                native = str(item.get('symbol') or '').upper()
                if native:
                    out[native] = item
        return out

    def fetch_klines(self, native: str, interval: str, limit: int,
                     end_ms: int = 0) -> list:
        route = ROUTES[self.market]
        params = {'symbol': str(native), 'interval': str(interval),
                  'limit': int(max(1, min(1000, limit)))}
        if end_ms:
            params['endTime'] = int(end_ms)
        try:
            payload = self.request_json(route['klines'], params, weight=2,
                                        timeout=6.0)
        except HttpError:
            return []
        return payload if isinstance(payload, list) else []
