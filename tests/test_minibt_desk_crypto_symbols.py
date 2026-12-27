"""加密分类：代码规范化 / 三级 chips / 行情源路由 ✓"""
from __future__ import annotations

from minibt.desk import symbols as _symbols
from minibt.desk.crypto.symbols import (
    display_name,
    is_leveraged,
    make_symbol,
    sort_key,
    split_symbol,
)


def test_split_and_make_symbol():
    assert split_symbol('BINANCE.BTCUSDT') == ('BINANCE', 'BTCUSDT', 'SPOT')
    assert split_symbol('BINANCEUM.BTCUSDT') == ('BINANCEUM', 'BTCUSDT', 'UM')
    assert split_symbol('BINANCECM.BTCUSD_PERP') == (
        'BINANCECM', 'BTCUSD_PERP', 'CM')
    # 非加密代码 → 空（不能把期货 / 股票误认成加密 ✓）
    assert split_symbol('SHFE.rb2610') == ('', '', '')
    assert split_symbol('SSE.600000') == ('', '', '')
    assert make_symbol('BINANCE', 'btcusdt') == 'BINANCE.BTCUSDT'
    assert make_symbol('', 'BTCUSDT') == ''


def test_display_name_and_leveraged():
    assert display_name('BTCUSDT', 'SPOT', 'BTC', 'USDT') == 'BTC/USDT'
    assert display_name('ETHUSDT', 'SPOT') == 'ETH/USDT'
    assert display_name('BTCUSDT', 'UM', 'BTC', 'USDT') == 'BTC/USDT U本位永续'
    assert is_leveraged('BTCUP') and is_leveraged('ETHDOWN')
    assert is_leveraged('BTC3L')
    assert not is_leveraged('BTC')


def test_sort_key_puts_majors_first():
    items = ['BINANCE.ZECUSDT', 'BINANCE.BTCUSDT', 'BINANCE.AAVEUSDC']
    assert min(items, key=sort_key) == 'BINANCE.BTCUSDT'


def test_symbols_tables_have_crypto():
    assert ('crypto', '加密货币') in _symbols.CATEGORIES
    assert [key for key, _ in _symbols.types_for('crypto')] == [
        'CRYPTO_SPOT', 'CRYPTO_UM', 'CRYPTO_CM']
    assert ('BINANCE', '币安') in _symbols.exchanges_for(
        'crypto', 'CRYPTO_SPOT')
    # 旧行为不能变：所有市场 = 原来的 6 个类型 ✓
    assert [key for key, _ in _symbols.types_for('')] == [
        'FUT', 'CONT', 'INDEX', 'OPTION', 'STOCK', 'CONT_MAIN']


def test_owner_of_and_owner_of_type():
    assert _symbols.owner_of('BINANCE.BTCUSDT') == 'crypto'
    assert _symbols.owner_of('OKX.BTC-USDT') == 'crypto'
    assert _symbols.owner_of('SSE.600000') == 'stocks'
    assert _symbols.owner_of('SHFE.rb2610') == 'futures'
    assert _symbols.owner_of('') == ''
    assert _symbols.owner_of_type('CRYPTO_UM') == 'crypto'
    assert _symbols.owner_of_type('STOCK') == 'stocks'
    assert _symbols.owner_of_type('FUT') == 'futures'
    assert _symbols.owner_of_type('UNKNOWN') == 'futures'


def test_pick_feed_routes_crypto_and_does_not_fall_back_to_futures():
    from minibt.desk.feeds import BaseFeed, pick_feed

    class FakeFeed(BaseFeed):
        def __init__(self, kind):
            super().__init__(object(), kind)
            self.kind = kind

        def available(self):
            return True

    futures = FakeFeed('futures')
    stocks = FakeFeed('stocks')
    crypto = FakeFeed('crypto')
    feeds = [futures, stocks, crypto]
    assert pick_feed(feeds, 'BINANCE.BTCUSDT') is crypto
    assert pick_feed(feeds, 'SSE.600000') is stocks
    assert pick_feed(feeds, 'SHFE.rb2610') is futures
    # 加密没连 → None（绝不能喂给天勤，否则行情泵报“不存在的合约”✗）
    assert pick_feed([futures, stocks], 'BINANCE.BTCUSDT') is None
    # 股票没连也不退回期货 ✓
    assert pick_feed([futures], 'SSE.600000') is None
    # 未知前缀仍走旧兜底（但只兜底期货系，不再拿股票源顶期货）✓
    assert pick_feed([futures], 'CACHED.1') is futures
    assert pick_feed([stocks], 'CACHED.1') is None


def test_known_exchanges_includes_crypto():
    names = _symbols.known_exchanges()
    for prefix in ('BINANCE', 'BINANCEUM', 'BINANCECM', 'OKX'):
        assert prefix in names
    # 缓存校验：加密行不会被当成“别的交易所的脏数据”丢掉 ✓
    assert _symbols.owner_of('BINANCE.BTCUSDT') == 'crypto'
    assert 'BINANCE' in names


def test_multi_venue_prefixes_are_crypto():
    """新增 OKX / Bybit 后，`split_symbol` / `owner_of` 必须都认 ✓"""
    cases = {
        'OKX.BTC-USDT': ('OKX', 'BTC-USDT', 'SPOT'),
        'OKXSWAP.BTC-USDT-SWAP': ('OKXSWAP', 'BTC-USDT-SWAP', 'UM'),
        'BYBIT.BTCUSDT': ('BYBIT', 'BTCUSDT', 'SPOT'),
        'BYBITLIN.BTCUSDT': ('BYBITLIN', 'BTCUSDT', 'UM'),
    }
    for symbol, expected in cases.items():
        assert split_symbol(symbol) == expected
        assert _symbols.owner_of(symbol) == 'crypto'
    assert _symbols.TYPE_LABELS['CRYPTO_UM'] == 'U本位永续'
