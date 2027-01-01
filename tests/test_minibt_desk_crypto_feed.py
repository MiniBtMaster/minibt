"""`CryptoFeed` / 币安适配器：只看缓存、不阻塞主线程 ✓

这些测试**不联网**：用 `FakeExchange` 造行情，手动调 `_step()`，
模拟 desk 主线程每 0.5 秒那一拍（`quotes()` / `klines()` 必须立即返回 ✓）。
"""
from __future__ import annotations

import time

import pytest

from minibt.desk.crypto import CryptoFeed
from minibt.desk.crypto.base import CryptoExchange
from minibt.desk.crypto.symbols import make_symbol

INSTRUMENTS = [
    {'symbol': 'BINANCE.ETHUSDT', 'native': 'ETHUSDT', 'base': 'ETH',
     'quote': 'USDT', 'name': 'ETH/USDT', 'tick_size': 0.01,
     'market': 'SPOT', 'type': 'CRYPTO_SPOT'},
    {'symbol': 'BINANCE.BTCUSDT', 'native': 'BTCUSDT', 'base': 'BTC',
     'quote': 'USDT', 'name': 'BTC/USDT', 'tick_size': 0.01,
     'market': 'SPOT', 'type': 'CRYPTO_SPOT'},
]

TICKERS = {
    'BTCUSDT': {'symbol': 'BTCUSDT', 'lastPrice': '100.00',
                'priceChange': '5.00', 'priceChangePercent': '5.263',
                'openPrice': '95.00', 'highPrice': '101.00',
                'lowPrice': '94.00', 'volume': '1234.5',
                'closeTime': 1760000000000},
    'ETHUSDT': {'symbol': 'ETHUSDT', 'lastPrice': '20.00',
                'priceChange': '-1.00', 'priceChangePercent': '-4.762',
                'openPrice': '21.00', 'highPrice': '21.50',
                'lowPrice': '19.50', 'volume': '999',
                'closeTime': 1760000000000},
}

BOOKS = {
    'BTCUSDT': {'bidPrice': '99.9', 'bidQty': '2', 'askPrice': '100.1',
                'askQty': '3'},
}


class FakeExchange(CryptoExchange):
    """假交易所：K 线按 ``endTime`` 往前翻页（验证分页 ✓）"""

    name = 'fake'
    label = '测试所'
    market = 'SPOT'
    prefix = 'BINANCE'

    def __init__(self, *, kline_rows: int = 0):
        super().__init__(host='http://fake.local')
        self.kline_rows = int(kline_rows or 0)
        self.kline_calls: list[tuple] = []
        self.save_instruments(INSTRUMENTS)

    def fetch_instruments(self):
        return list(INSTRUMENTS)

    def fetch_tickers(self, natives):
        return {code: TICKERS[code] for code in natives if code in TICKERS}

    def fetch_books(self, natives):
        return {code: BOOKS[code] for code in natives if code in BOOKS}

    def fetch_klines(self, native, interval, limit, end_ms=0):
        self.kline_calls.append((native, interval, limit, end_ms))
        limit = min(int(limit), 1000)
        if not end_ms:
            end_ms = 1_760_000_000_000
        step = 60_000
        out = []
        for index in range(limit):
            open_time = end_ms - (limit - 1 - index) * step
            out.append([open_time, '1', '2', '0.5', '1.5', '10'])
        return out


def _feed(exchange=None, **kwargs) -> CryptoFeed:
    feed = CryptoFeed([exchange or FakeExchange()], offline=True, **kwargs)
    feed._offline = False          # 不启线程，但允许手动 _step() 拉数据 ✓
    return feed


def test_contracts_only_reads_cache_and_sorts_majors_first():
    feed = _feed()
    rows = feed.contracts('CRYPTO_SPOT', 'BINANCE')
    assert rows == ['BINANCE.BTCUSDT', 'BINANCE.ETHUSDT']
    assert feed.name_of('BINANCE.BTCUSDT') == 'BTC/USDT'
    assert feed.exchanges('CRYPTO_SPOT') == [('BINANCE', '测试所')]
    assert feed.exchanges('CRYPTO_UM') == []      # 市场不匹配 → 不出现 ✓


def test_quotes_and_books_come_from_cache():
    feed = _feed()
    symbols = feed.contracts('CRYPTO_SPOT', 'BINANCE')
    assert feed.quotes(symbols) == []             # 还没拉过 → 空（不联网 ✓）
    feed.set_visible(symbols)
    feed._step()
    rows = feed.quotes(symbols)
    by_symbol = {item['symbol']: item for item in rows}
    btc = by_symbol['BINANCE.BTCUSDT']
    assert btc['last'] == 100.0
    assert btc['chg'] == 5.0 and round(btc['chg_pct'], 3) == 5.263
    assert btc['pre_close'] == 95.0               # 24h 涨跌基准 ✓
    assert btc['high'] == 101.0 and btc['low'] == 94.0
    assert btc['upper_limit'] is None             # 币安没有涨跌停 ✓
    assert btc['price_tick'] == 0.01 and btc['decimals'] == 2
    assert btc['quote_time'].count(':') == 2      # HH:MM:SS（北京时间 ✓）
    assert btc['bid_price1'] == 99.9 and btc['ask_volume1'] == 3
    # 盘口没返回的代码也不能缺行 ✓
    assert by_symbol['BINANCE.ETHUSDT']['last'] == 20.0


def test_spec_shapes_like_tq_quote():
    feed = _feed()
    symbols = feed.contracts('CRYPTO_SPOT', 'BINANCE')
    assert feed.spec(symbols[0]) is None          # 未拉过 → None（不联网 ✓）
    feed.set_visible(symbols)
    feed._step()
    spec = feed.spec('BINANCE.BTCUSDT')
    assert spec.last_price == 100.0
    assert spec.instrument_name == 'BTC/USDT'
    assert spec.price_tick == 0.01


def test_klines_do_not_block_and_shift_timezone():
    feed = _feed(FakeExchange(kline_rows=300))
    symbol = 'BINANCE.BTCUSDT'
    assert feed.klines(symbol, 60, 300) is None    # 未命中 → None + 唤醒 ✓
    feed._step()
    frame = feed.klines(symbol, 60, 300)
    assert frame is not None and len(frame) == 300
    assert list(frame.columns) == ['datetime', 'open', 'high', 'low', 'close',
                                   'volume']
    # 币安时间戳是 UTC → 图表要 +8 小时（和期货一致 ✓）
    import pandas as pd

    last = pd.to_datetime(int(frame['datetime'].iloc[-1]))
    raw = pd.to_datetime(1_760_000_000_000, unit='ms')
    assert int((last - raw).total_seconds()) == 8 * 3600
    # 第二次只补增量（不是整段重拉 ✓）
    before = len(feed.exchanges_list[0].kline_calls)
    time.sleep(0.01)
    feed._frames[(symbol, 60)]['at'] = 0.0         # 绕过 1 秒节流（测试用）
    feed._step()
    calls = feed.exchanges_list[0].kline_calls[before:]
    assert calls and calls[-1][2] == 2             # 只请求最后 2 根 ✓


def test_klines_page_backwards_for_more_history():
    feed = _feed(FakeExchange(kline_rows=2500))
    feed._wanted[('BINANCE.BTCUSDT', 60)] = 2500
    feed._refresh_frame('BINANCE.BTCUSDT', 60, 2500)
    frame = feed.klines('BINANCE.BTCUSDT', 60, 2500)
    assert frame is not None and len(frame) == 2500
    calls = feed.exchanges_list[0].kline_calls
    assert len(calls) >= 3                         # 1000 + 1000 + 500 ✓
    assert calls[0][3] == 0                        # 第一次不带 endTime ✓
    assert calls[1][3] > 0                         # 之后往前翻 ✓


def test_incremental_merge_trims_frame_to_max_kline(monkeypatch):
    """增量合并只追加不截断 → 必须裁到 MAX_KLINE 根，止住长跑内存增长 ✓"""
    from minibt.desk.crypto import feed as feed_mod

    class GrowingExchange(FakeExchange):
        def __init__(self):
            super().__init__(kline_rows=0)
            self.cursor = 1_760_000_000_000

        def fetch_klines(self, native, interval, limit, end_ms=0):
            self.kline_calls.append((native, interval, limit, end_ms))
            limit = int(limit)
            out = []
            for index in range(limit):
                open_time = self.cursor - (limit - 1 - index) * 60_000
                out.append([open_time, '1', '2', '0.5', '1.5', '10'])
            self.cursor += 60_000
            return out

    monkeypatch.setattr(feed_mod, 'MAX_KLINE', 4)
    feed = _feed(GrowingExchange())
    symbol = 'BINANCE.BTCUSDT'
    feed._refresh_frame(symbol, 60, 4)
    first = feed._frames[(symbol, 60)]['frame']
    assert len(first) == 4
    last_before = int(first['datetime'].iloc[-1])
    feed._frames[(symbol, 60)]['at'] = 0.0     # 绕过 1 秒节流（测试用）
    feed._refresh_frame(symbol, 60, 4)
    frame = feed._frames[(symbol, 60)]['frame']
    assert len(frame) == 4                     # 合并后裁回上限 ✓
    assert int(frame['datetime'].iloc[-1]) > last_before


def test_30s_cycle_falls_back_to_1m():
    feed = _feed(FakeExchange(kline_rows=10))
    feed._refresh_frame('BINANCE.BTCUSDT', 30, 10)
    assert feed.exchanges_list[0].kline_calls[-1][1] == '1m'


def test_close_is_idempotent():
    feed = _feed()
    feed.close()
    feed.close()
    assert feed.available() is False


# ------------------------------------------------------------ 币安适配器
def test_binance_instruments_filter_and_parse(monkeypatch):
    from minibt.desk.crypto.binance import BinanceExchange

    payload = {'symbols': [
        {'symbol': 'BTCUSDT', 'status': 'TRADING', 'baseAsset': 'BTC',
         'quoteAsset': 'USDT', 'isSpotTradingAllowed': True,
         'filters': [{'filterType': 'PRICE_FILTER', 'tickSize': '0.010000'},
                     {'filterType': 'LOT_SIZE', 'stepSize': '0.00001'}]},
        {'symbol': 'BTCUPUSDT', 'status': 'TRADING', 'baseAsset': 'BTCUP',
         'quoteAsset': 'USDT', 'isSpotTradingAllowed': True, 'filters': []},
        {'symbol': 'ETHBUSD', 'status': 'TRADING', 'baseAsset': 'ETH',
         'quoteAsset': 'BUSD', 'isSpotTradingAllowed': True, 'filters': []},
        {'symbol': 'XRPUSDT', 'status': 'BREAK', 'baseAsset': 'XRP',
         'quoteAsset': 'USDT', 'isSpotTradingAllowed': True, 'filters': []},
    ]}
    exchange = BinanceExchange('SPOT')
    monkeypatch.setattr(exchange, 'request_json',
                        lambda *a, **k: payload)
    items = exchange.fetch_instruments()
    assert [item['native'] for item in items] == ['BTCUSDT']
    assert items[0]['symbol'] == 'BINANCE.BTCUSDT'
    assert items[0]['name'] == 'BTC/USDT'
    assert items[0]['tick_size'] == 0.01


def test_binance_um_only_perpetual(monkeypatch):
    from minibt.desk.crypto.binance import BinanceExchange

    payload = {'symbols': [
        {'symbol': 'BTCUSDT', 'status': 'TRADING', 'contractType': 'PERPETUAL',
         'baseAsset': 'BTC', 'quoteAsset': 'USDT', 'filters': []},
        {'symbol': 'BTCUSDT_250926', 'status': 'TRADING',
         'contractType': 'CURRENT_QUARTER', 'baseAsset': 'BTC',
         'quoteAsset': 'USDT', 'filters': []},
    ]}
    exchange = BinanceExchange('UM')
    monkeypatch.setattr(exchange, 'request_json', lambda *a, **k: payload)
    items = exchange.fetch_instruments()
    assert [item['native'] for item in items] == ['BTCUSDT']
    assert items[0]['type'] == 'CRYPTO_UM'


def test_binance_ticker_batches_symbols(monkeypatch):
    from minibt.desk.crypto.binance import BinanceExchange

    seen = []

    def fake(path, params=None, **kwargs):
        seen.append(params or {})
        return [{'symbol': code, 'lastPrice': '1'}
                for code in ('AUSDT', 'BUSDT')]

    exchange = BinanceExchange('SPOT')
    monkeypatch.setattr(exchange, 'request_json', fake)
    data = exchange.fetch_tickers(['AUSDT', 'BUSDT'])
    assert set(data) == {'AUSDT', 'BUSDT'}
    assert 'symbols' in seen[0] and 'AUSDT' in seen[0]['symbols']


def test_binance_http_error_is_swallowed_for_quotes(monkeypatch):
    from minibt.desk.crypto.binance import BinanceExchange
    from minibt.desk.crypto.http import HttpError

    def boom(*args, **kwargs):
        raise HttpError(451, 'https://api.binance.com', 'restricted')

    exchange = BinanceExchange('SPOT')
    monkeypatch.setattr(exchange, 'request_json', boom)
    assert exchange.fetch_tickers(['BTCUSDT']) == {}   # 不抛错 → 界面不炸 ✓
    assert exchange.fetch_klines('BTCUSDT', '1m', 2) == []


def test_budget_blocks_when_over_limit():
    from minibt.desk.crypto.http import Budget

    budget = Budget(per_minute=60)
    for _ in range(60):
        assert budget.acquire(1)
    assert budget.acquire(1, block=False) is False


def test_feed_worker_thread_is_optional():
    """offline 模式不建线程（单测 / 断网演示 ✓）"""
    feed = CryptoFeed([FakeExchange()], offline=True)
    assert feed._thread is None
    feed.close()


def test_feed_thread_starts_and_stops():
    pytest.importorskip('pandas')
    feed = CryptoFeed([FakeExchange(kline_rows=5)])   # 真实线程（假交易所）
    assert feed._thread is not None and feed._thread.is_alive()
    feed.close()
    assert not feed._thread.is_alive()


def test_make_symbol_matches_instrument_symbol():
    assert make_symbol('BINANCE', 'BTCUSDT') == INSTRUMENTS[1]['symbol']


# ------------------------------------------------------------ WebSocket
def test_parse_proxy_for_websocket():
    from minibt.desk.crypto.ws import parse_proxy

    assert parse_proxy('') == {}
    parsed = parse_proxy('http://127.0.0.1:7890')
    assert parsed == {'http_proxy_host': '127.0.0.1',
                      'http_proxy_port': 7890}
    assert parse_proxy('127.0.0.1:1080')['http_proxy_port'] == 1080
    assert parse_proxy('socks5://h:1')['http_proxy_host'] == 'h'


def test_stream_event_updates_rows_without_network():
    """WS 推送 → 只更新缓存（主线程下一拍就能读到 ✓）"""
    feed = _feed()
    symbols = feed.contracts('CRYPTO_SPOT', 'BINANCE')
    assert symbols
    # 适配器已经**归一化**过（券安 / OKX / Bybit 统一字段名 ✓）
    feed._on_stream_event('BINANCE', 'ticker', 'BTCUSDT', {
        'lastPrice': 123.45, 'priceChange': 3.45,
        'priceChangePercent': 2.875, 'openPrice': 120.0,
        'highPrice': 125.0, 'lowPrice': 119.0, 'volume': 99.5,
        'closeTime': 1760000000000})
    row = feed.quotes(['BINANCE.BTCUSDT'])[0]
    assert row['last'] == 123.45
    assert row['chg'] == 3.45 and round(row['chg_pct'], 3) == 2.875
    assert row['pre_close'] == 120.0
    feed._on_stream_event('BINANCE', 'book', 'BTCUSDT', {
        'bidPrice': 123.4, 'bidQty': 5, 'askPrice': 123.5, 'askQty': 7})
    row = feed.quotes(['BINANCE.BTCUSDT'])[0]
    assert row['bid_price1'] == 123.4 and row['ask_volume1'] == 7
    # 坏数据不能抛错（WS 线程不能死 ✓）
    feed._on_stream_event('BINANCE', 'ticker', 'UNKNOWN', {})
    feed._on_stream_event('BINANCE', 'ticker', '', {'lastPrice': 1})


def test_status_reports_mode_rest_without_streams():
    feed = _feed()
    assert feed.status()['mode'] == 'rest'
    assert feed.status()['ws_error'] == ''


def test_ws_disabled_in_offline_mode(monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_CRYPTO_WS', '1')
    feed = CryptoFeed([FakeExchange()], offline=True)
    assert feed._ws_enabled is False
    feed.close()


def test_ws_disabled_by_env(monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_CRYPTO_WS', '0')
    feed = CryptoFeed([FakeExchange()])
    try:
        assert feed._ws_enabled is False
    finally:
        feed.close()
