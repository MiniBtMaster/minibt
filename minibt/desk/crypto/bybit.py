"""Bybit 行情适配：现货 / U 本位永续（只读，不需要 API Key）✓

端点（`category` 由 `market` 决定）：

* 合约清单：``GET /v5/market/instruments-info?category=spot|linear``
* 行情：``GET /v5/market/tickers?category=spot``（一次拿全市场，含买一/卖一）
* K 线：``GET /v5/market/kline?category=&symbol=&interval=&limit=``

注意：

* K 线单次**最多 1000 根**，返回**从新到旧**（`CryptoFeed` 会排序）✓
* ``interval`` 用分钟数（1 / 5 / 15 / 60 / 240 / D / W）✓
* 现货 symbol 形如 ``BTCUSDT``（desk 代码 ``BYBIT.BTCUSDT``）✓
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
        'hosts': ('https://api.bybit.com', 'https://api.bytick.com'),
        'prefix': 'BYBIT',
        'label': 'Bybit',
        'category': 'spot',
        'ws': ('wss://stream.bybit.com/v5/public/spot',),
    },
    'UM': {
        'hosts': ('https://api.bybit.com', 'https://api.bytick.com'),
        'prefix': 'BYBITLIN',
        'label': 'Bybit',
        'category': 'linear',
        'ws': ('wss://stream.bybit.com/v5/public/linear',),
    },
}

#: 现货计价资产
SPOT_QUOTES = ('USDT', 'USDC', 'BTC', 'ETH')

#: 单次 K 线上限
MAX_KLINES = 1000

#: desk 周期（秒）→ Bybit interval（分钟数；`D` / `W` 是字符串 ✓）
CYCLE_INTERVALS = {
    30: '1', 60: '1', 180: '3', 300: '5', 900: '15', 1800: '30',
    3600: '60', 7200: '120', 14400: '240', 21600: '360', 43200: '720',
    86400: 'D', 604800: 'W',
}


def normalize_ticker(item: dict) -> dict:
    """Bybit ticker → 通用字段（`price24hPcnt` 是**小数比例** → ×100 ✓）"""
    last = finite(item.get('lastPrice'))
    prev = finite(item.get('prevPrice24h'))
    change = (last - prev) if (last is not None and prev is not None) else None
    ratio = finite(item.get('price24hPcnt'))
    percent = (ratio * 100.0) if ratio is not None else (
        (change / prev * 100.0) if (change is not None and prev) else None)
    return {
        'lastPrice': last,
        'priceChange': change,
        'priceChangePercent': percent,
        'openPrice': prev,
        'highPrice': finite(item.get('highPrice24h')),
        'lowPrice': finite(item.get('lowPrice24h')),
        'volume': finite(item.get('volume24h')),
        'closeTime': 0,
        'bidPrice': finite(item.get('bid1Price')),
        'bidQty': finite(item.get('bid1Size')),
        'askPrice': finite(item.get('ask1Price')),
        'askQty': finite(item.get('ask1Size')),
    }


class BybitStream(StreamBase):
    """Bybit v5 公共流：``{"op":"subscribe","args":["tickers.BTCUSDT"]}`` ✓"""

    def _open(self, base: str, wanted: set[str]):
        ws = _open_socket(base, self.proxy)
        ws.send(json.dumps({'op': 'subscribe',
                            'args': sorted(wanted)}))
        return ws

    def _apply_diff(self, ws) -> None:
        add, drop = self._diff_sets()
        if add:
            ws.send(json.dumps({'op': 'subscribe', 'args': add}))
        if drop:
            ws.send(json.dumps({'op': 'unsubscribe', 'args': drop}))
        self._mark_sent()

    def _heartbeat(self, ws) -> None:
        self._send_ping(ws, '{"op":"ping"}')

    def parse(self, raw: str) -> list[tuple[str, str, dict]]:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return []
        topic = str(payload.get('topic') or '')
        if not topic.startswith('tickers.'):
            return []
        native = str(topic.split('.', 1)[1]).upper()
        data = payload.get('data')
        rows = data if isinstance(data, list) else [data]
        out = []
        for item in rows or []:
            if not isinstance(item, dict):
                continue
            out.append(('ticker', native, normalize_ticker(item)))
        return out


class BybitExchange(CryptoExchange):
    """Bybit（`market='SPOT'` 或 `'UM'`）✓"""

    name = 'bybit'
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
        return CYCLE_INTERVALS.get(int(cycle or 60), '1')

    # ------------------------------------------------------- 合约清单
    def fetch_instruments(self) -> list[dict]:
        route = ROUTES[self.market]
        payload = self.request_json(
            '/v5/market/instruments-info',
            {'category': route['category'], 'limit': 1000},
            weight=4, timeout=10.0)
        if str(payload.get('retCode') or '0') != '0':
            return []
        result = payload.get('result') if isinstance(payload, dict) else None
        rows = result.get('list') if isinstance(result, dict) else None
        if not isinstance(rows, list):
            return []
        out: list[dict] = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            if str(item.get('status') or '') != 'Trading':
                continue
            native = str(item.get('symbol') or '').upper()
            base = str(item.get('baseCoin') or '').upper()
            quote = str(item.get('quoteCoin') or '').upper()
            if not native or not base:
                continue
            if self.market == 'SPOT':
                # 现货接口只该有现货；带 `-` 的是交割合约（防御性过滤 ✓）
                if '-' in native:
                    continue
                if quote not in SPOT_QUOTES or is_leveraged(base):
                    continue
            else:
                if str(item.get('contractType') or '') != 'LinearPerpetual':
                    continue
                if quote not in ('USDT', 'USDC'):
                    continue
            tick = finite(
                (item.get('priceFilter') or {}).get('tickSize')) or 0.01
            out.append({
                'symbol': make_symbol(self.prefix, native),
                'native': native,
                'base': base, 'quote': quote,
                'name': display_name(native, self.market, base, quote),
                'tick_size': tick,
                'step_size': finite(
                    (item.get('lotSizeFilter') or {}).get('basePrecision'))
                or 0.0,
                'market': self.market,
                'type': 'CRYPTO_SPOT' if self.market == 'SPOT'
                        else 'CRYPTO_UM',
            })
        return out

    # ------------------------------------------------------------ 行情
    def fetch_tickers(self, natives: list[str]) -> dict[str, dict]:
        route = ROUTES[self.market]
        try:
            payload = self.request_json('/v5/market/tickers',
                                        {'category': route['category']},
                                        weight=4, timeout=6.0)
        except HttpError:
            return {}
        result = payload.get('result') if isinstance(payload, dict) else None
        rows = result.get('list') if isinstance(result, dict) else None
        if not isinstance(rows, list):
            return {}
        wanted = {str(item).upper() for item in (natives or [])}
        out: dict[str, dict] = {}
        for item in rows:
            if not isinstance(item, dict):
                continue
            native = str(item.get('symbol') or '').upper()
            if native in wanted:
                out[native] = normalize_ticker(item)
        return out

    # ------------------------------------------------------------ K 线
    def fetch_klines(self, native: str, interval: str, limit: int,
                     end_ms: int = 0) -> list:
        route = ROUTES[self.market]
        params = {'category': route['category'], 'symbol': str(native),
                  'interval': str(interval),
                  'limit': int(max(1, min(MAX_KLINES, limit)))}
        if end_ms:
            params['end'] = int(end_ms) - 1
        try:
            payload = self.request_json('/v5/market/kline', params,
                                        weight=2, timeout=6.0)
        except HttpError:
            return []
        result = payload.get('result') if isinstance(payload, dict) else None
        rows = result.get('list') if isinstance(result, dict) else None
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
        # Bybit ticker 自带买一/卖一 → 不需要单独订阅盘口 ✓
        return {f'tickers.{native}' for native in (tickers or set())}

    def make_stream(self, on_event, *, proxy: str = '') -> BybitStream | None:
        if not (ROUTES.get(self.market) or {}).get('ws'):
            return None
        return BybitStream(ROUTES[self.market]['ws'], on_event=on_event,
                           proxy=proxy or self.proxy,
                           label=f'bybit-{self.market}')
