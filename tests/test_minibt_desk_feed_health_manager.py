# coding: utf-8
"""FeedHealthManager 独立单元测试：状态机 / backoff / 暂停 / 强制重试 ✓"""
from __future__ import annotations

import time

from minibt.desk.feed_health import FeedHealthManager


class _Feed:
    def __init__(self, kind: str, available: bool = True):
        self.kind = kind
        self._available = available

    def available(self):
        return self._available


class _Desk:
    def __init__(self):
        self.feeds = []
        self.tabs = {'DCE.pp2701': {'_market_status_sig': 'x'}}
        self._page_infos = {}
        self._feed_health = {}
        self._feed_force_retry = set()
        self._login_busy = False
        self._connect_pending = None
        self.logs = []
        self.reconnects = []
        self.source_reconnects = []

    def push_log(self, text, level='info'):
        self.logs.append((level, text))

    def _reconnect_feed(self, feed):
        self.reconnects.append(feed)

    def _on_reconnect_source(self, payload):
        self.source_reconnects.append(payload)


def test_manager_state_machine_history_and_scope(monkeypatch):
    desk = _Desk()
    f1 = _Feed('futures')
    f2 = _Feed('stocks')
    desk.feeds = [f1, f2]
    manager = FeedHealthManager(desk)
    row = manager.note(f1, 'failed', reason='网络断开', remedy='重试',
                       scope='network', error='timeout', attempt=2)
    assert row['state'] == 'failed'
    assert row['last_error'] == '网络断开'
    assert row['history'][-1]['state'] == 'failed'
    assert desk.tabs['DCE.pp2701'].get('_market_status_sig') is None
    # 另一个源健康 → 单源网络异常；多源异常 → 整体网络异常
    manager.note(f2, 'live')
    assert manager.outage_scope(f1, row) == ('source', '期货（天勤） 网络连接异常')
    manager.note(f2, 'failed', reason='OpenD 关闭', scope='source')
    assert '多个行情源' in manager.outage_scope(f1, row)[1]
    # 恢复保留上次错误 + 恢复时间
    manager.note(f1, 'live')
    live = manager.get(f1)
    assert live['state'] == 'live'
    assert live['last_error'] == '网络断开'
    assert live['recovered_at']
    assert manager.get(f1)['retry_started_at'] is None
    assert any('已恢复' in text for _level, text in desk.logs)


def test_manager_pause_and_force_retry(monkeypatch, tmp_path):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = _Desk()
    feed = _Feed('futures')
    desk.feeds = [feed]
    manager = FeedHealthManager(desk)
    manager.note(feed, 'recovering', reason='等待', retry_at=time.time() - 1,
                 scope='network', attempt=1, auto_retry=True)
    user_prefs.set_setting('feed_auto_retry_paused', True)
    assert manager.auto_retry_paused() is True
    manager.process_retries()
    assert desk.reconnects == []
    # 强制刷新集合 → 即使暂停也重试一次，且只消耗一次
    desk._feed_force_retry.add('futures')
    manager.process_retries()
    assert desk.reconnects == [feed]
    row = manager.get(feed)
    assert row['state'] == 'connecting' and row['retry_at'] is None
    assert 'futures' not in desk._feed_force_retry
    # 非期货源 → 交给 _on_reconnect_source
    src = _Feed('crypto')
    desk.feeds = [src]
    desk._feed_force_retry.clear()
    manager.note(src, 'recovering', reason='断线', retry_at=time.time() - 1,
                 auto_retry=True)
    user_prefs.set_setting('feed_auto_retry_paused', False)
    manager.process_retries()
    assert desk.source_reconnects == [{'kind': 'crypto'}]


def test_manager_backoff_caps_and_snapshot():
    desk = _Desk()
    feed = _Feed('futures')
    desk.feeds = [feed]
    manager = FeedHealthManager(desk)
    delays = []
    for _ in range(4):
        row = manager.schedule_retry(feed, reason='断线', scope='network')
        delays.append(round(row['retry_at'] - time.time()))
    assert delays == [5, 10, 20, 40]
    row = manager.schedule_retry(feed, reason='断线', scope='network')
    assert row['state'] == 'failed' and row['auto_retry'] is False
    snap = manager.snapshot()
    assert snap[0]['label'] == '期货（天勤）'
    assert snap[0]['history']
    assert 'retry_elapsed_seconds' in snap[0]
