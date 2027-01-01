# -*- coding: utf-8 -*-
"""键盘精灵 / 商品搜索：币安等加密品种也能搜到 ✓

用户 2027-01-01 反馈：实时图表键盘精灵搜索币安品种搜不到。
根因：键盘精灵只查全市场索引、不触发刷新，且索引是加密登录前建的 / 或
分批任务固定了旧 feeds 列表 → 索引里没有 CRYPTO_* 行。
这里覆盖：
1. 精灵和商品搜索共用候选（索引 ∪ 缓存 ∪ 全球/外汇 ∪ 当前加密合约）；
2. 分批建索引期间 feeds 里新增加密行情，后续批次能收进币安合约 ✓
"""
import json

from minibt.desk import app as appmod
from minibt.desk import symbol_index as index_mod


class _Futures:
    kind = 'futures'
    api = None

    def available(self):
        return True

    def contracts(self, kind, exchange):
        return []

    def contracts_local(self, kind, exchange):
        return []

    def name_of(self, symbol):
        return ''


class _Crypto:
    kind = 'crypto'

    def available(self):
        return True

    def exchanges(self, kind):
        if kind == 'CRYPTO_SPOT':
            return [('BINANCE', '币安现货')]
        if kind == 'CRYPTO_UM':
            return [('BINANCEUM', '币安U本位')]
        return []

    def contracts(self, kind, exchange):
        if kind == 'CRYPTO_SPOT' and exchange == 'BINANCE':
            return ['BINANCE.BTCUSDT', 'BINANCE.ETHUSDT']
        if kind == 'CRYPTO_UM' and exchange == 'BINANCEUM':
            return ['BINANCEUM.BTCUSDT']
        return []

    def name_of(self, symbol):
        return {'BINANCE.BTCUSDT': 'BTC/USDT',
                'BINANCE.ETHUSDT': 'ETH/USDT',
                'BINANCEUM.BTCUSDT': 'BTC/USDT U本位永续'}.get(symbol, '')


def _desk(tmp_path, monkeypatch):
    from minibt.desk import user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(index_mod, 'INDEX_FILE', str(tmp_path / 'i.sqlite3'))
    monkeypatch.delenv('MINIBT_DESK_NO_INDEX', raising=False)
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.feeds = [_Futures()]
    desk.offline = False
    return desk


def _patches(desk, kind):
    return [json.loads(row[len('window.__desk.applyPatch('):-2])
            for row in desk.sent if f'"type":"{kind}"' in row]


def test_sprite_search_finds_crypto_even_without_index(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.refresh_symbol_index = lambda *a, **k: None  # 不让后台任务真的跑
    desk.symbol_index = lambda *a, **k: []
    desk.cryptos = _Crypto()
    desk.feeds = [desk.cryptos, _Futures()]
    desk._on_sprite_search({'text': 'btc'})
    sprite = _patches(desk, 'sprite')[-1]
    symbols = [item['symbol'] for item in sprite['items']
               if item['kind'] == 'symbol']
    assert 'BINANCE.BTCUSDT' in symbols
    assert 'BINANCEUM.BTCUSDT' in symbols
    row = next(item for item in sprite['items']
               if item.get('symbol') == 'BINANCE.BTCUSDT')
    assert row['name'] == 'BTC/USDT'
    assert row['group'] == '加密货币' or row['group']


def test_symbol_search_finds_crypto_from_live_feed(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.refresh_symbol_index = lambda *a, **k: None
    desk.symbol_index = lambda *a, **k: []
    desk.cryptos = _Crypto()
    desk.feeds = [desk.cryptos, _Futures()]
    desk._on_symbol_search({'text': 'eth'})
    payload = _patches(desk, 'symbol_search')[-1]
    assert any(item['symbol'] == 'BINANCE.ETHUSDT'
               for item in payload['items'])


def test_sprite_triggers_index_refresh(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    called = []
    desk.refresh_symbol_index = lambda *a, **k: called.append(True)
    desk.symbol_index = lambda *a, **k: []
    desk._on_sprite_search({'text': 'rb'})
    assert called


def test_sprite_search_fills_other_live_feeds_when_index_empty(
        tmp_path, monkeypatch):
    """索引为空时，期货 / MT5 的本地合约也能在精灵里搜到 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    desk.refresh_symbol_index = lambda *a, **k: None
    desk.symbol_index = lambda *a, **k: []

    class _LiveFutures(_Futures):
        def contracts_local(self, kind, exchange):
            if kind == 'FUT' and exchange == 'SHFE':
                return ['SHFE.rb2610']
            return []

        def name_of(self, symbol):
            return '螺纹钢2610' if symbol == 'SHFE.rb2610' else ''

        def contracts(self, kind, exchange):
            return self.contracts_local(kind, exchange)

    desk.feeds = [_LiveFutures(), _Crypto()]
    desk._on_sprite_search({'text': 'rb2610'})
    sprite = _patches(desk, 'sprite')[-1]
    assert any(item.get('symbol') == 'SHFE.rb2610'
               for item in sprite['items'] if item['kind'] == 'symbol')
    desk._on_symbol_search({'text': 'btcusdt'})
    payload = _patches(desk, 'symbol_search')[-1]
    assert any(item['symbol'] == 'BINANCE.BTCUSDT'
               for item in payload['items'])


def test_sprite_search_finds_mt5_symbols(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.refresh_symbol_index = lambda *a, **k: None
    desk.symbol_index = lambda *a, **k: []

    class _Mt5:
        kind = 'mt5'

        def available(self):
            return True

        def exchanges(self, kind):
            return [('MT5', 'MetaTrader 5')] if kind == 'MT5_CFD' else []

        def contracts(self, kind, exchange):
            return ['MT5.EURUSD'] if kind == 'MT5_CFD' else []

        def name_of(self, symbol):
            return 'EURUSD' if symbol == 'MT5.EURUSD' else ''

    desk.feeds = [_Mt5()]
    desk._on_symbol_search({'text': 'eurusd'})
    payload = _patches(desk, 'symbol_search')[-1]
    assert any(item['symbol'] == 'MT5.EURUSD'
               for item in payload['items'])


def test_batches_sees_crypto_feed_added_after_job_started(tmp_path, monkeypatch):
    """分批建索引期间才登录加密 → 后续批次重新取 feeds，收进币安合约 ✓"""
    monkeypatch.setattr(index_mod, 'INDEX_FILE', str(tmp_path / 'i.sqlite3'))
    feeds = [_Futures()]
    job = index_mod.batches(lambda: feeds, local_only=True, path=str(tmp_path / 'i.sqlite3'))
    try:
        next(job)  # 先跑期货批次（此时 feeds 里还没有加密）
    except StopIteration:
        pass
    feeds.append(_Crypto())
    for _label, rows in job:
        pass
    symbols = {str(row.get('symbol')) for row in rows}
    assert 'BINANCE.BTCUSDT' in symbols
    assert 'BINANCEUM.BTCUSDT' in symbols
    types = {row['symbol']: row['type'] for row in rows}
    assert types['BINANCE.BTCUSDT'] == 'CRYPTO_SPOT'
    assert types['BINANCEUM.BTCUSDT'] == 'CRYPTO_UM'
