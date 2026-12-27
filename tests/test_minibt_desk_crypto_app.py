"""desk 接线：加密分类 / 行情源切换 / 只读交易护栏 ✓"""
from __future__ import annotations

import pytest

from minibt.desk.app import Desk
from minibt.desk.crypto import CryptoFeed
from minibt.desk.crypto.base import CryptoExchange

INSTRUMENTS = [
    {'symbol': 'BINANCE.BTCUSDT', 'native': 'BTCUSDT', 'base': 'BTC',
     'quote': 'USDT', 'name': 'BTC/USDT', 'tick_size': 0.01,
     'market': 'SPOT', 'type': 'CRYPTO_SPOT'},
    {'symbol': 'BINANCE.ETHUSDT', 'native': 'ETHUSDT', 'base': 'ETH',
     'quote': 'USDT', 'name': 'ETH/USDT', 'tick_size': 0.01,
     'market': 'SPOT', 'type': 'CRYPTO_SPOT'},
]


class FakeExchange(CryptoExchange):
    name = 'fake'
    label = '测试所'
    market = 'SPOT'
    prefix = 'BINANCE'

    def __init__(self):
        super().__init__(host='http://fake.local')
        self.save_instruments(INSTRUMENTS)

    def fetch_instruments(self):
        return list(INSTRUMENTS)

    def fetch_tickers(self, natives):
        return {code: {'symbol': code, 'lastPrice': '10',
                       'priceChange': '1', 'priceChangePercent': '10',
                       'openPrice': '9', 'highPrice': '11', 'lowPrice': '8',
                       'volume': '100', 'closeTime': 1760000000000}
                for code in natives}

    def fetch_klines(self, *args, **kwargs):
        return []


@pytest.fixture()
def desk():
    item = Desk(offline=True, log_to_stdout=False)
    item.offline = False
    item.no_service = False
    item.cryptos = CryptoFeed([FakeExchange()], offline=True)
    item.cryptos._offline = False
    item.feeds = [item.cryptos]
    item.filter.update({'market': 'crypto', 'type': 'CRYPTO_SPOT',
                        'exchange': 'BINANCE'})
    yield item
    if item.cryptos is not None:
        item.cryptos.close()


def test_market_map_reports_crypto(desk):
    markets = desk.market_map()
    assert markets['crypto'] is True
    assert 'crypto_detail' in markets
    assert markets['futures'] is False and markets['stocks'] is False


def test_current_feed_routes_by_type(desk):
    assert desk.current_feed() is desk.cryptos
    desk.filter['type'] = 'FUT'
    assert desk.current_feed() is None        # 天勤没连 → None（不落到加密 ✓）
    desk.filter['type'] = 'STOCK'
    assert desk.current_feed() is None


def test_exchanges_for_crypto_is_data_driven(desk):
    assert desk._exchanges_for('CRYPTO_SPOT') == [('BINANCE', '测试所')]
    # 期货 / 股票仍是老清单 ✓
    assert ('SHFE', '上期所') in desk._exchanges_for('FUT')
    assert ('SSE', '上交所') in desk._exchanges_for('STOCK')


def test_fetch_rows_returns_crypto_symbols_with_names(desk):
    rows = desk._fetch_rows(desk.cryptos)
    symbols = [item['symbol'] for item in rows]
    assert symbols == ['BINANCE.BTCUSDT', 'BINANCE.ETHUSDT']
    assert rows[0]['name'] == 'BTC/USDT'
    # 名称不是期货那套「query_symbol_info」补的 ✓
    assert desk._name_queue == []


def test_filter_switch_to_crypto_picks_first_type(monkeypatch, desk):
    monkeypatch.setattr(desk, 'reload_rows', lambda: None)
    desk.filter.update({'market': '', 'type': 'FUT'})
    desk._on_filter({'market': 'crypto', 'type': 'FUT', 'exchange': ''})
    assert desk.filter['market'] == 'crypto'
    assert desk.filter['type'] == 'CRYPTO_SPOT'    # 自动落到第一个类型 ✓
    assert desk.filter['exchange'] == 'BINANCE'
    desk._on_filter({'market': 'futures', 'type': 'CRYPTO_UM',
                     'exchange': ''})
    assert desk.filter['type'] == 'FUT'
    assert desk.filter['exchange'] == 'CFFEX'


def test_categories_patch_is_not_markets(desk):
    from minibt.desk import protocol

    patch = protocol.patch_categories([{'key': 'crypto', 'label': '加密货币'}],
                                      'crypto')
    assert patch['type'] == 'categories'
    # ★ 和「行情源连接状态」的 `markets` 必须区分开 ✓
    assert protocol.patch_markets({'futures': True})['type'] == 'markets'


def test_chart_symbols_include_layout_cells(desk):
    desk.tabs = {'BINANCE.BTCUSDT': {
        'symbol': 'BINANCE.BTCUSDT', 'cycle': 60,
        'layout': {'symbols': ['BINANCE.BTCUSDT', 'BINANCE.ETHUSDT']}}}
    charts = desk._chart_symbols()
    assert charts == ['BINANCE.BTCUSDT', 'BINANCE.ETHUSDT']
    desk._sync_chart_subscriptions()
    assert desk.cryptos._charts == {'BINANCE.BTCUSDT', 'BINANCE.ETHUSDT'}


def test_crypto_is_read_only_for_trading(desk):
    trader = desk.trading_view()
    reason = trader.read_only_reason('BINANCE.BTCUSDT')
    assert '只读' in reason
    assert trader.ready('BINANCE.BTCUSDT') is False
    assert '只读' in trader.insert('BINANCE.BTCUSDT', 'buy', 'open', 1)
    assert '只读' in trader.action('close', 'BINANCE.BTCUSDT')
    assert trader.is_real('BINANCE.BTCUSDT') is False
    assert '只读' in trader.account_label('BINANCE.BTCUSDT')


def test_home_pairs_crypto_when_only_crypto_connected(desk):
    source, indices, _watch = desk._home_pairs()
    assert source == 'crypto'
    assert indices and indices[0][0] == 'BINANCE.BTCUSDT'


def test_connect_crypto_parses_markets_and_reconnect(monkeypatch, desk):
    saved: dict = {}
    monkeypatch.setattr(desk, '_login_saved',
                        lambda kind, values: saved.update({kind: values}))
    pushed = []
    desk.sender = pushed.append
    desk.cryptos = None
    desk._on_connect_crypto({'markets': 'SPOT,UM', 'exchanges': 'binance,okx',
                             'proxy': 'http://127.0.0.1:7890', 'ttl': 2})
    assert saved['crypto'] == {'exchanges': 'binance,okx',
                               'markets': 'SPOT,UM',
                               'proxy': 'http://127.0.0.1:7890',
                               'ttl': 2.0,
                               'auto_login': False}
    kind, params = desk._connect_pending
    assert kind == 'crypto'
    assert params['markets'] == ['SPOT', 'UM']
    assert params['names'] == ['binance', 'okx']
    assert params['proxy'] == 'http://127.0.0.1:7890'
    assert abs(params['ttl'] - 2.0) < 1e-9
    # 非法市场 / 交易所被丢掉；全空 → 退回现货 + 币安 ✓
    desk._on_connect_crypto({'markets': 'XXX', 'exchanges': 'nope'})
    params = desk._connect_pending[1]
    assert params['markets'] == ['SPOT'] and params['names'] == ['binance']


def test_auto_login_crypto_on_boot(monkeypatch, desk):
    from minibt.desk import user_prefs as prefs

    monkeypatch.setattr(prefs, 'login', lambda: {'crypto': {
        'exchanges': 'binance,okx', 'markets': 'SPOT,UM',
        'proxy': 'http://p:1', 'ttl': 2, 'auto_login': True}})
    saved = {}
    monkeypatch.setattr(desk, '_login_saved',
                        lambda kind, values: saved.update({kind: values}))
    desk.cryptos = None
    desk.sender = lambda script: None
    desk._connect_pending = None
    desk._auto_login_crypto_on_boot()
    assert desk._connect_pending[0] == 'crypto'
    params = desk._connect_pending[1]
    assert params['names'] == ['binance', 'okx']
    assert params['markets'] == ['SPOT', 'UM']
    assert params['ttl'] == 2.0
    assert saved['crypto']['auto_login'] is True
    assert desk._crypto_auto_cfg['names'] == {'binance', 'okx'}
    # 只尝试一次；失败 / 重连不会每拍重复触发 ✓
    desk._connect_pending = None
    desk._auto_login_crypto_on_boot()
    assert desk._connect_pending is None


def test_run_connect_builds_crypto_feed(monkeypatch, desk):
    import minibt.desk.crypto as crypto_pkg

    created = {}

    def fake_enabled(markets=None, proxy='', names=None):
        created['markets'] = set(markets or ())
        created['proxy'] = proxy
        created['names'] = list(names or ())
        return [FakeExchange()]

    monkeypatch.setattr(crypto_pkg, 'enabled_exchanges', fake_enabled)
    desk.cryptos = None
    desk.feeds = []
    desk._connect_pending = ('crypto', {'markets': ['SPOT'],
                                        'names': ['okx'],
                                        'proxy': 'http://p:1', 'ttl': 0})
    desk._run_connect()
    assert desk.cryptos is not None
    assert desk.feeds and desk.feeds[0] is desk.cryptos
    assert created == {'markets': {'SPOT'}, 'proxy': 'http://p:1',
                       'names': ['okx']}
    assert desk._after_connect_pending[0] == 'crypto'
    assert desk._crypto_markets == ('SPOT',)
    assert desk._crypto_names == ('okx',)
    assert desk._crypto_proxy == 'http://p:1'
    desk.cryptos.close()


def test_multi_venue_exchanges_and_rows(desk):
    """币安 + 欧易同时连 → chips / 合约 / 报价都按所区分 ✓"""
    from minibt.desk.crypto.okx import OkxExchange

    class OkxFake(OkxExchange):
        def __init__(self):
            super().__init__('SPOT')
            self.save_instruments([
                {'symbol': 'OKX.BTC-USDT', 'native': 'BTC-USDT',
                 'base': 'BTC', 'quote': 'USDT', 'name': 'BTC/USDT',
                 'tick_size': 0.1, 'market': 'SPOT',
                 'type': 'CRYPTO_SPOT'}])

        def fetch_tickers(self, natives):
            return {code: {'lastPrice': 200.0, 'priceChange': 2.0,
                           'priceChangePercent': 1.0, 'openPrice': 198.0,
                           'highPrice': 201.0, 'lowPrice': 197.0,
                           'volume': 10.0, 'closeTime': 1760000000000,
                           'bidPrice': 199.9, 'askPrice': 200.1}
                    for code in natives}

        def stream_names(self, tickers, books):
            return set()

    okx = OkxFake()
    feed = CryptoFeed([desk.cryptos.exchanges_list[0], okx], offline=True)
    feed._offline = False
    feed._ws_enabled = False
    desk.cryptos = feed
    desk.feeds = [feed]
    try:
        pairs = desk._exchanges_for('CRYPTO_SPOT')
        assert ('BINANCE', '测试所') in pairs
        assert ('OKX', '欧易') in pairs
        symbols = feed.contracts('CRYPTO_SPOT', 'OKX')
        assert symbols == ['OKX.BTC-USDT']
        feed.set_visible(['BINANCE.BTCUSDT', 'OKX.BTC-USDT'])
        feed._step()
        rows = {item['symbol']: item for item in
                feed.quotes(['BINANCE.BTCUSDT', 'OKX.BTC-USDT'])}
        assert rows['OKX.BTC-USDT']['last'] == 200.0
        assert rows['BINANCE.BTCUSDT']['last'] == 10.0
        # 首页兜底按「第一路现货所」的代码风格 ✓
        assert feed.fallback_indices(2)[0][0] == 'BINANCE.BTCUSDT'
    finally:
        feed.close()
