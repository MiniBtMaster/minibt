# coding: utf-8
"""天勤自动重连稳定性回归：凭据回退 / 重试不死锁 / 不休市误重连 / 旧连接安全关闭 ✓"""
from __future__ import annotations

import time
from types import SimpleNamespace

from minibt.desk import feeds
from minibt.desk.app import Desk
from minibt.desk.feed_health import FeedHealthManager


class _Feed:
    def __init__(self, kind: str = 'futures'):
        self.kind = kind
        self.api = object()

    def available(self):
        return True


class _DeskStub:
    def __init__(self):
        self.feeds = []
        self.tabs = {}
        self._page_infos = {}
        self._feed_health = {}
        self._feed_force_retry = set()
        self._login_busy = False
        self._connect_pending = None
        self.logs = []

    def push_log(self, text, level='info'):
        self.logs.append((level, str(text)))


def test_reconnect_feed_falls_back_to_saved_login_and_queues():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, str(text)))
    desk._login_futures = {}
    desk.login_payload = lambda kind: {
        'username': 'user-a', 'password': 'secret', 'remember': True,
        'real': False, 'broker': '', 'account': '',
    }
    got = []

    def fake_connect(payload):
        got.append(dict(payload))
        desk._connect_pending = ('futures', dict(payload))

    desk._on_connect_futures = fake_connect
    ok = desk._reconnect_feed(_Feed('futures'))
    assert ok is True
    assert got and got[0]['username'] == 'user-a'
    assert got[0]['password'] == 'secret'
    assert got[0]['force'] is True
    assert desk._connect_pending[0] == 'futures'


def test_reconnect_feed_missing_password_marks_failed_not_silent():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, str(text)))
    desk._login_futures = {}
    desk.login_payload = lambda kind: {}
    desk._feed_health = {}
    feed = _Feed('futures')
    ok = desk._reconnect_feed(feed)
    assert ok is False
    row = desk._feed_health_of('futures')
    assert row.get('state') == 'failed'
    assert row.get('auto_retry') is False
    assert '缺少天勤' in str(row.get('reason') or '')
    assert any(isinstance(p, dict) and p.get('type') == 'open_login'
               for p in desk.pushed)
    assert desk._futures_creds_invalid is True


def test_process_retries_reschedules_when_reconnect_not_queued():
    desk = _DeskStub()
    feed = _Feed('futures')
    desk.feeds = [feed]
    calls = []

    def reconnect_not_queued(_feed):
        calls.append(_feed)
        return False

    desk._reconnect_feed = reconnect_not_queued
    manager = FeedHealthManager(desk)
    manager.note(feed, 'recovering', reason='断线',
                 retry_at=time.time() - 1, scope='network',
                 attempt=1, auto_retry=True)
    manager.process_retries()
    row = manager.get(feed)
    assert calls == [feed]
    # 不能停在 connecting + retry_at=None；必须已排下一次退避重试
    assert row['state'] == 'recovering'
    assert row['auto_retry'] is True
    assert row['attempt'] == 2
    assert row['retry_at'] and row['retry_at'] > time.time()


def test_schedule_retry_starts_new_cycle_after_failed():
    desk = _DeskStub()
    feed = _Feed('futures')
    desk.feeds = [feed]
    manager = FeedHealthManager(desk)
    for _ in range(4):
        manager.schedule_retry(feed, reason='断线', scope='network')
    failed = manager.schedule_retry(feed, reason='断线', scope='network')
    assert failed['state'] == 'failed' and failed['auto_retry'] is False
    fresh = manager.schedule_retry(feed, reason='断线', scope='network')
    assert fresh['state'] == 'recovering'
    assert fresh['attempt'] == 1
    assert fresh['auto_retry'] is True
    assert fresh['retry_at'] and fresh['retry_at'] > time.time()


def _stale_desk():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, str(text)))
    desk._looks_like_session = lambda: True
    desk.tabs = {}
    desk._page_infos = {}
    desk._feed_health = {}
    return desk


def test_stale_watch_ignores_invalid_tv_only_subscriptions(monkeypatch):
    clock = {'t': 5000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    desk = _stale_desk()
    feed = SimpleNamespace(
        kind='futures', update_version=0, market_version=1,
        tracks_market_updates=True,
        api=SimpleNamespace(_requests={
            'klines': {(('tv:ADX_and_DI#mycohk8l',), 60, 2000, None): object()},
            'quotes': {'tv:ADX_and_DI#mycohk8l', '2'},
        }))
    desk.feeds = [feed]
    desk._feed_stale_watch(feed)
    clock['t'] += desk.FEED_STALE_RECONNECT + 1.0
    desk._feed_stale_watch(feed)
    assert desk._feed_health_of(feed).get('state') is None
    assert not any('已安排自动重连' in text for _lvl, text in desk.logs)


def test_stale_watch_skips_cn_public_holiday(monkeypatch):
    clock = {'t': 6000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    from minibt.desk import cn_holidays
    monkeypatch.setattr(cn_holidays, 'is_holiday_now', lambda now=None: True)
    desk = _stale_desk()
    desk._cn_holidays_enabled = True
    feed = SimpleNamespace(
        kind='futures', update_version=0, market_version=1,
        tracks_market_updates=True,
        api=SimpleNamespace(_requests={
            'klines': {(('DCE.p2705',), 60, 2000, None): object()},
            'quotes': {'DCE.p2705'},
        }))
    desk.feeds = [feed]
    desk._feed_stale_watch(feed)
    clock['t'] += desk.FEED_STALE_RECONNECT + 1.0
    desk._feed_stale_watch(feed)
    assert desk._feed_health_of(feed).get('state') is None


def test_retire_feed_defers_close_while_pump_holds_api_lock():
    desk = Desk.__new__(Desk)
    desk.logs = []
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk._retired_feeds = []
    closed = {'n': 0}
    api = object()
    lock = feeds.api_lock(api)

    class OldFeed:
        kind = 'futures'

        def __init__(self):
            self.api = api

        def close(self):
            closed['n'] += 1
            self.api = None

    old = OldFeed()
    held = __import__('threading').Event()
    release = __import__('threading').Event()

    def hold_lock():
        lock.acquire()
        held.set()
        release.wait(2.0)
        lock.release()

    holder = __import__('threading').Thread(target=hold_lock, daemon=True)
    holder.start()
    assert held.wait(1.0)
    try:
        desk._retire_feed(old)
        assert closed['n'] == 0, '泵持锁时不能并发 close 旧 TqApi ✓'
        assert old in desk._retired_feeds
    finally:
        release.set()
        holder.join(1.0)
    desk._close_retired_feeds()
    assert closed['n'] == 1
    assert old.api is None
    assert desk._retired_feeds == []
