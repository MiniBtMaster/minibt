"""OKX（欧易）行情适配：现货 / U 本位永续（只读，不需要 API Key）✓

端点（`market` 决定参数）：

* 合约清单：``GET /api/v5/public/instruments?instType=SPOT|SWAP``
* 行情：``GET /api/v5/market/tickers?instType=SPOT``（一次拿全市场，**含买一/卖一**）
* K 线：``GET /api/v5/market/candles?instId=&bar=&limit=&after=``

注意：

* OKX 的 K 线单次**最多 300 根**（要更多就往 ``after`` 翻页）✓
* 行情 / K 线的数组是**从新到旧**（`CryptoFeed` 会排序）✓
* 现货 `instId` 是 ``BTC-USDT``（desk 代码 ``OKX.BTC-USDT``）✓
"""
from __future__ import annotations

import json

from .base import CryptoExchange
from .http import HttpError
from .symbols import display_name, finite, is_leveraged, make_symbol
from .ws import StreamBase, _open_socket

#: 市场 → 端点 / 前缀
ROUTES = {
    'SPOT': {
        'hosts': ('https://www.okx.com', 'https://aws.okx.com'),
        'prefix': 'OKX',
        'label': '欧易',
        'inst_type': 'SPOT',
        'ws': ('wss://ws.okx.com:8443/ws/v5/public',),
    },
    'UM': {
        'hosts': ('https://www.okx.com', 'https://aws.okx.com'),
        'prefix': 'OKXSWAP',
        'label': '欧易',
        'inst_type': 'SWAP',
        'ws': ('wss://ws.okx.com:8443/ws/v5/public',),
    },
}

#: 现货计价资产
SPOT_QUOTES = ('USDT', 'USDC', 'BTC', 'ETH')

#: 单次 K 线上限（OKX 官方：/market/candles 最多 300 根 ✓）
MAX_KLINES = 300

#: desk 周期（秒）→ OKX bar（`1H` / `1D` 大小写敏感 ✓）
CYCLE_BARS = {
    30: '1m', 60: '1m', 180: '3m', 300: '5m', 900: '15m', 1800: '30m',
    3600: '1H', 7200: '2H', 14400: '4H', 21600: '6H', 43200: '12H',
    86400: '1D', 604800: '1W',
}


def normalize_ticker(item: dict) -> dict:
    """OKX ticker → 通用字段（`lastPrice` / `priceChange` …）✓"""
    last = finite(item.get('last'))
    open24 = finite(item.get('open24h'))
    change = (last - open24) if (last is not None and open24 is not None) \
        else None
    percent = (change / open24 * 100.0) if (change is not None and open24) \
        else None
    return {
        'lastPrice': last,
        'priceChange': change,
        'priceChangePercent': percent,
        'openPrice': open24,
        'highPrice': finite(item.get('high24h')),
        'lowPrice': finite(item.get('low24h')),
        'volume': finite(item.get('vol24h')),
        'closeTime': finite(item.get('ts')),
        'bidPrice': finite(item.get('bidPx')),
        'bidQty': finite(item.get('bidSz')),
        'askPrice': finite(item.get('askPx')),
        'askQty': finite(item.get('askSz')),
    }


class OkxStream(StreamBase):
    """OKX 公共频道：订阅 ``{"channel":"tickers","instId":"BTC-USDT"}`` ✓"""

    def _args(self, names: list[str]) -> list[dict]:
        out = []
        for name in names:
            channel, _, inst_id = name.partition(':')
            if channel and inst_id:
                out.append({'channel': channel, 'instId': inst_id})
        return out

    def _open(self, base: str, wanted: set[str]):
        ws = _open_socket(base, self.proxy)
        args = self._args(sorted(wanted))
        if args:
            ws.send(json.dumps({'op': 'subscribe', 'args': args}))
        return ws

    def _apply_diff(self, ws) -> None:
        add, drop = self._diff_sets()
        if add:
            ws.send(json.dumps({'op': 'subscribe',
                                'args': self._args(add)}))
        if drop:
            ws.send(json.dumps({'op': 'unsubscribe',
                                'args': self._args(drop)}))
        self._mark_sent()

    def _heartbeat(self, ws) -> None:
        self._send_ping(ws, 'ping')

    def parse(self, raw: str) -> list[tuple[str, str, dict]]:
        if str(raw).strip() == 'pong':
            return []
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return []
        arg = payload.get('arg') or {}
        channel = str(arg.get('channel') or '')
        data = payload.get('data')
        if channel != 'tickers' or not isinstance(data, list):
            return []
        out = []
        for item in data:
            if not isinstance(item, dict):
                continue
            native = str(item.get('instId') or '').upper()
            if not native:
                continue
            out.append(('ticker', native, normalize_ticker(item)))
        return out


class OkxExchange(CryptoExchange):
    """OKX（`market='SPOT'` 或 `'UM'`）✓"""

    name = 'okx'
    max_klines = MAX_KLINES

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

    def interval_of(self, cycle: int) -> str:
        return CYCLE_BARS.get(int(cycle or 60), '1m')

    def spot_symbol(self, base: str, quote: str = 'USDT') -> tuple[str, str]:
        base = str(base or '').upper()
        quote = str(quote or 'USDT').upper()
        return (f'{self.prefix}.{base}-{quote}', f'{base}/{quote}')

    # ------------------------------------------------------- 合约清单
    def fetch_instruments(self) -> list[dict]:
        route = ROUTES[self.market]
        payload = self.request_json(
            '/api/v5/public/instruments',
            {'instType': route['inst_type']}, weight=4, timeout=10.0)
        if str(payload.get('code') or '0') not in ('0', '200'):
            return []
        rows = payload.get('data') if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            return []
        out: list[dict] = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            if str(item.get('state') or '') != 'live':
                continue
            native = str(item.get('instId') or '').upper()
            base = str(item.get('baseCcy') or '').upper()
            quote = str(item.get('quoteCcy') or item.get('settleCcy')
                        or '').upper()
            if not native:
                continue
            if self.market == 'SPOT':
                if not base or quote not in SPOT_QUOTES:
                    continue
                if is_leveraged(base):
                    continue
            else:
                # SWAP 的 `baseCcy` 是空的 → 从 `instId` 拆（BTC-USDT-SWAP）✓
                base = base or native.split('-')[0]
                quote = quote or native.split('-')[1]
                if not base or quote not in ('USDT', 'USDC'):
                    continue
            tick = finite(item.get('tickSz')) or 0.01
            out.append({
                'symbol': make_symbol(self.prefix, native),
                'native': native,
                'base': base, 'quote': quote,
                'name': display_name(native.replace('-', ''),
                                     self.market, base, quote),
                'tick_size': tick,
                'step_size': finite(item.get('lotSz')) or 0.0,
                'market': self.market,
                'type': 'CRYPTO_SPOT' if self.market == 'SPOT'
                        else 'CRYPTO_UM',
            })
        return out

    # ------------------------------------------------------------ 行情
    def fetch_tickers(self, natives: list[str]) -> dict[str, dict]:
        route = ROUTES[self.market]
        try:
            payload = self.request_json(
                '/api/v5/market/tickers',
                {'instType': route['inst_type']}, weight=4, timeout=6.0)
        except HttpError:
            return {}
        rows = payload.get('data') if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            return {}
        wanted = {str(item).upper() for item in (natives or [])}
        out: dict[str, dict] = {}
        for item in rows:
            if not isinstance(item, dict):
                continue
            native = str(item.get('instId') or '').upper()
            if native in wanted:
                out[native] = normalize_ticker(item)
        return out

    # ------------------------------------------------------------ K 线
    def fetch_klines(self, native: str, interval: str, limit: int,
                     end_ms: int = 0) -> list:
        params = {'instId': str(native), 'bar': str(interval),
                  'limit': int(max(1, min(MAX_KLINES, limit)))}
        if end_ms:
            # OKX `after` = 返回**比这个时间更早**的数据（含边界 → -1 避免重复）
            params['after'] = str(int(end_ms) - 1)
        try:
            payload = self.request_json('/api/v5/market/candles', params,
                                        weight=2, timeout=6.0)
        except HttpError:
            return []
        rows = payload.get('data') if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            return []
        out = []
        for item in rows:
            if not isinstance(item, (list, tuple)) or len(item) < 6:
                continue
            try:
                out.append([int(item[0]), item[1], item[2], item[3],
                            item[4], item[5]])
            except (TypeError, ValueError):
                continue
        return out

    # ------------------------------------------------------------- WS
    def stream_names(self, tickers: set[str], books: set[str]) -> set[str]:
        # OKX ticker 自带买一/卖一 → 不需要单独订阅盘口 ✓
        return {f'tickers:{native}' for native in (tickers or set())}

    def make_stream(self, on_event, *, proxy: str = '') -> OkxStream | None:
        if not (ROUTES.get(self.market) or {}).get('ws'):
            return None
        return OkxStream(ROUTES[self.market]['ws'], on_event=on_event,
                         proxy=proxy or self.proxy,
                         label=f'okx-{self.market}')
