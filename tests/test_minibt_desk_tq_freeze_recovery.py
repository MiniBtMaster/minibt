# -*- coding: utf-8 -*-
"""天勤重连后行情冻结 / 图表断线不恢复的回归测试（用户 2026-12-31）

现场：
* 重连后右侧行情源显示 live、快期模拟账户推送持续更新；
* 但行情报价 / K 线只拿到登录瞬间快照（09:57:29）后全部冻结；
* 图表左上角一直显示「行情断开」，只有再点重连才可能清掉。
"""
import time
from types import SimpleNamespace

from minibt.desk import feeds
from minibt.desk.app import Desk


def _desk():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append(
        (level, str(text)))
    desk._looks_like_session = lambda: True
    return desk


def test_mark_market_dirty_ignores_account_only_updates():
    feed = feeds.FuturesFeed(api=None, name='futures')
    quote_a = object()
    quote_b = object()
    feed._quote_refs = {'api_id': 1, 'items': {
        'DCE.l2705': quote_a, 'DCE.l2701': quote_b}}
    feed._kline_raw = {('DCE.l2705', 60, 2000): object()}

    class AccountOnlyApi:
        def is_changing(self, obj):
            return False

    feed._mark_market_dirty(AccountOnlyApi())
    assert feed.market_version == 0, '只有账户推送时行情版本不能上涨 ✓'

    class QuoteChangedApi:
        def is_changing(self, obj):
            return obj is quote_a

    feed._mark_market_dirty(QuoteChangedApi())
    assert feed.market_version == 1, '报价变化要推进行情版本 ✓'


def test_stale_watch_uses_market_version_when_tracked(monkeypatch):
    clock = {'t': 1000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    desk = _desk()
    calls = []
    desk._reconnect_feed = lambda feed: calls.append(feed)
    feed = SimpleNamespace(
        kind='futures', update_version=0, market_version=5,
        tracks_market_updates=True,
        api=SimpleNamespace(_requests={
            'klines': {(('DCE.l2705',), 60, 2000, None): object()},
            'quotes': {'DCE.l2705'}}))
    desk.feeds = [feed]
    desk._feed_stale_watch(feed)
    clock['t'] += desk.FEED_STALE_RECONNECT + 1.0
    feed.update_version += 100           # 账户推送不断，但行情版本不动
    desk._feed_stale_watch(feed)
    row = desk._feed_health_of(feed)
    assert row['state'] == 'recovering' and row['attempt'] == 1
    assert calls == []


def test_close_old_futures_connection_closes_previous_api():
    desk = _desk()
    closed = {'n': 0}

    class OldApi:
        def wait_update(self, deadline=None):
            return False

    class OldFeed:
        kind = 'futures'

        def __init__(self):
            self.api = OldApi()

        def close(self):
            closed['n'] += 1
            self.api = None

    old = OldFeed()
    desk.futures = old

    desk._close_old_futures_connection()

    assert closed['n'] == 1, '新连接建好后要立刻关闭旧 TqApi ✓'
    assert old.api is None


def test_after_connect_clears_disconnected_flags_on_page_infos():
    desk = _desk()
    desk.no_service = False
    desk.offline = False
    desk.trader = None
    desk.accounts = None
    desk._home_active = False
    desk._old_feed_pending = None
    desk._account_fp = ('sim',)
    desk._book_seen = {}
    desk.stocks = None
    desk.cryptos = None
    desk.ctp = None
    desk.stock_trader = None
    desk._apply_futures_login_default_account = lambda *a, **k: None
    desk._note_feed_health = lambda *a, **k: {}
    desk._reorder_feeds = lambda: None
    desk._on_market_sources = lambda payload: None
    desk.account_kind_payload = lambda: {}
    desk._push_all_account_panels = lambda: None
    desk.trading_state = lambda symbol='': {}

    class Feed:
        kind = 'futures'
        api = object()

        def available(self):
            return True

    feed = Feed()
    desk.futures = feed
    desk.feeds = [feed]
    tab_info = {'feed': feed, '_market_disconnected': True,
                '_market_disconnected_reason': '行情无数据',
                '_kline_feed_ver': 12, '_market_status_sig': ('failed',),
                '_cell_state': {'x': 1}}
    page_info = {'feed': feed, '_market_disconnected': True,
                 '_market_disconnected_reason': '行情无数据',
                 '_kline_feed_ver': 9, '_market_status_sig': ('failed',)}
    desk.tabs = {'DCE.l2705': tab_info}
    desk._page_infos = {'chart:DCE.l2705~2': page_info}

    desk._after_connect('futures', '天勤已连接')

    for info in (tab_info, page_info):
        assert not info.get('_market_disconnected')
        assert '_kline_feed_ver' not in info
        assert '_market_status_sig' not in info
        assert '_cell_state' not in info


def test_market_disconnected_auto_retries_when_feed_live():
    desk = _desk()
    desk.offline = False
    desk._login_busy = False

    class Feed:
        def available(self):
            return True

    feed = Feed()
    info = {'_market_disconnected': True,
            '_market_disconnected_reason': '行情无数据',
            '_market_disconnected_at': time.time() - 100.0,
            '_kline_feed_ver': 3}
    # 行情源 live 且已过冷却 → 自动清标记并重试 ✓
    assert desk._maybe_auto_retry_market_disconnected(info, feed) is False
    assert not info.get('_market_disconnected')
    assert info.get('_market_retry_pending') is True
    assert '_kline_feed_ver' not in info

    # 用户主动「停止加载」不自动重试 ✓
    cancelled = {'_market_disconnected': True, '_load_cancelled': True,
                 '_market_disconnected_at': time.time() - 100.0}
    assert desk._maybe_auto_retry_market_disconnected(cancelled, feed) is True
    assert cancelled.get('_market_disconnected') is True

    # 冷却期未到 / 行情源不可用 → 继续等待 ✓
    fresh = {'_market_disconnected': True,
             '_market_disconnected_at': time.time()}
    assert desk._maybe_auto_retry_market_disconnected(fresh, feed) is True
    assert fresh.get('_market_disconnected') is True

    class OfflineFeed:
        def available(self):
            return False

    waiting = {'_market_disconnected': True,
               '_market_disconnected_at': time.time() - 100.0}
    assert desk._maybe_auto_retry_market_disconnected(
        waiting, OfflineFeed()) is True
    assert waiting.get('_market_disconnected') is True
