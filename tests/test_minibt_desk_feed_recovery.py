# coding: utf-8
"""断线恢复后的补偿刷新与可观测性记录 ✓"""
from __future__ import annotations

import json
import time

import pandas as pd

from minibt.desk.feed_health import FeedHealthManager
from minibt.desk.feed_recovery import FeedRecoveryManager


def _frame(times, cycle=60, close=100.0):
    return pd.DataFrame({
        'datetime': [int(t * 1e9) for t in times],
        'duration': [cycle] * len(times),
        'open': [close] * len(times), 'high': [close + 1] * len(times),
        'low': [close - 1] * len(times), 'close': [close] * len(times),
        'volume': [10] * len(times),
    })


class _Feed:
    def __init__(self, kind='futures', available=True):
        self.kind = kind
        self._available = available

    def available(self):
        return self._available


class _Desk:
    def __init__(self, events_path):
        self.feeds = []
        self.tabs = {}
        self._feed_health = {}
        self._feed_force_retry = set()
        self._login_busy = False
        self.logs = []
        self.pushed = []
        self.reloads = []
        self.watch_pushes = []
        self.feed_health = FeedHealthManager(self)
        self.feed_recovery = FeedRecoveryManager(self, events_path)

    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))

    def _on_feed_health_transition(self, kind, prev_state, state, row, appended):
        self.feed_recovery.observe(kind, prev_state, state, row, appended)

    def _reload_tab_klines(self, symbol, info):
        self.reloads.append(symbol)
        # 模拟补抓：新增后两根 K 线 → 补齐 2 根
        info['_last_frame'] = (symbol, 60, _frame(
            [1700000000, 1700000060, 1700000120, 1700000180]))

    def _push_watch_payloads(self, symbol, cell0_symbol, feed, timed=None):
        self.watch_pushes.append((symbol, cell0_symbol, feed))


def test_outage_event_lifecycle_compensation_and_persistence(tmp_path):
    path = tmp_path / 'feed-events.jsonl'
    desk = _Desk(str(path))
    feed = _Feed('futures')
    info = {
        'feed': feed, 'cycle': 60,
        '_last_frame': ('DCE.pp2701', 60,
                        _frame([1700000000, 1700000060])),
    }
    desk.feeds = [feed]
    desk.tabs = {'DCE.pp2701': info}
    health = desk.feed_health

    health.note(feed, 'failed', reason='网络断开', error='timeout',
                remedy='稍后自动重试', scope='network', attempt=1)
    assert 'futures' in desk.feed_recovery.active_outages()
    event = desk.feed_recovery.recent(1)[0]
    assert event['status'] == 'active'
    assert event['kind'] == 'futures' and event['label'] == '期货（天勤）'
    assert event['started_at'] > 0
    assert event['error'] == 'timeout'
    assert event['attempts'] == 1
    assert any('断线开始' in text for _lvl, text in desk.logs)

    health.note(feed, 'recovering', reason='网络断开', retry_at=time.time() + 5,
                scope='network', attempt=2)
    event = desk.feed_recovery.recent(1)[0]
    assert event['attempts'] == 2
    assert any('第 2 次重试' in text for _lvl, text in desk.logs)

    health.note(feed, 'live', scope='source')
    assert desk.feed_recovery.active_outages() == {}
    event = desk.feed_recovery.recent(1)[0]
    assert event['status'] == 'recovered'
    assert event['recovered_at'] >= event['started_at']
    assert event['duration_seconds'] >= 0
    assert event['attempts'] == 2
    comp = event['compensation']
    assert comp['status'] == 'running'
    assert comp['pages'] == 1
    assert desk.feed_recovery.queue_size() == 1
    assert any('已恢复' in text and '开始补偿刷新 1 个图表页' in text
               for _lvl, text in desk.logs)

    assert desk.feed_recovery.process_one() is True
    assert desk.reloads == ['DCE.pp2701']
    assert desk.watch_pushes
    event = desk.feed_recovery.recent(1)[0]
    comp = event['compensation']
    assert comp['status'] == 'done'
    entry = comp['tabs'][0]
    assert entry['symbol'] == 'DCE.pp2701'
    assert entry['filled_bars'] == 2
    assert entry['book_refreshed'] is True
    assert entry['gap_after'] == 0
    assert comp['filled_bars'] == 2
    assert comp['book_refreshed_pages'] == 1
    assert any('补偿刷新完成' in text for _lvl, text in desk.logs)
    # 持久化 JSONL 含完整事件（含补偿结果）
    lines = [json.loads(line) for line in
             path.read_text(encoding='utf-8').splitlines() if line.strip()]
    assert lines and lines[-1]['id'] == event['id']
    assert lines[-1]['compensation']['status'] == 'done'
    assert lines[-1]['compensation']['filled_bars'] == 2
    # 发布过 feed_recovery 事件补丁
    assert any(p.get('type') == 'feed_recovery' for p in desk.pushed)


def test_outage_without_tabs_completes_without_queue_and_gap_repair(tmp_path):
    path = tmp_path / 'feed-events.jsonl'
    desk = _Desk(str(path))
    feed = _Feed('stocks')
    desk.feeds = [feed]
    # 旧帧有缺口（10 和 40 之间缺 3 根）→ 恢复后新帧补全缺口
    info = {'feed': feed, 'cycle': 60, '_last_frame': (
        'US.AAPL', 60, _frame([1700000000, 1700000060, 1700000240]))}
    desk.tabs = {'US.AAPL': info}
    health = desk.feed_health
    health.note(feed, 'failed', reason='OpenD 已关闭', attempt=1)
    # 恢复前模拟缺口的质量快照在断线开始时已记录（旧帧 gap=1）
    health.note(feed, 'live')
    event = desk.feed_recovery.recent(1)[0]
    assert event['compensation']['gap_before'] == 1
    assert event['compensation']['pages'] == 1
    # 新帧补全中间缺口：old last_ts = 1700000240 → filled 按新帧 > old 计算为 0
    # 但缺口修复（gap_after 0）；补偿仍完成
    desk._reload_tab_klines = lambda symbol, info_: info_.__setitem__(
        '_last_frame', (symbol, 60, _frame(
            [1700000000, 1700000060, 1700000120, 1700000180, 1700000240])))
    desk.feed_recovery.process_one()
    event = desk.feed_recovery.recent(1)[0]
    assert event['compensation']['gap_before'] == 1
    assert event['compensation']['gap_after'] == 0
    assert event['compensation']['status'] == 'done'

    # 没有打开的图表的源 → 恢复直接完成，不排补偿队列
    crypto = _Feed('crypto')
    desk.feeds = [crypto]
    health.note(crypto, 'failed', reason='WS 断开')
    health.note(crypto, 'live')
    event = desk.feed_recovery.recent(1)[0]
    assert event['compensation']['status'] == 'done'
    assert event['compensation']['pages'] == 0
    assert desk.feed_recovery.queue_size() == 0


def test_compensation_skips_closed_tab_and_redacts_secrets(tmp_path):
    path = tmp_path / 'feed-events.jsonl'
    desk = _Desk(str(path))
    feed = _Feed('futures')
    info = {'feed': feed, 'cycle': 60,
            '_last_frame': ('DCE.v2701', 60, _frame([1700000000]))}
    desk.feeds = [feed]
    desk.tabs = {'DCE.v2701': info}
    desk.feed_health.note(
        feed, 'failed', reason='登录失败 password=supersecret token=abc123',
        attempt=1)
    event = desk.feed_recovery.recent(1)[0]
    assert 'supersecret' not in event['reason']
    assert 'password=***' in event['reason']
    assert 'token=***' in event['reason']
    desk.feed_health.note(feed, 'live')
    desk.tabs = {}      # 补偿前页面被关闭
    desk.feed_recovery.process_one()
    entry = desk.feed_recovery.recent(1)[0]['compensation']['tabs'][0]
    assert entry['status'] == 'skipped'
    assert '页面已关闭' in entry['error']
    assert desk.reloads == []
    # JSONL 不泄漏密钥
    raw = path.read_text(encoding='utf-8')
    assert 'supersecret' not in raw and 'abc123' not in raw


def test_real_desk_transition_bridge_and_diagnostics(tmp_path, monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import diagnostics

    monkeypatch.setenv('MINIBT_DESK_FEED_EVENTS_FILE', str(tmp_path / 'ev.jsonl'))
    desk = Desk.__new__(Desk)
    desk.feeds = []
    desk.tabs = {}
    desk._feed_health = {}
    desk._feed_force_retry = set()
    desk._login_busy = False
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk._log_lines = []
    desk.push_log = lambda text, level='info': desk._log_lines.append(text)
    feed = _Feed('futures')
    desk.feeds = [feed]
    desk._note_feed_health(feed, 'failed', reason='网络断开', attempt=1,
                           scope='network')
    assert desk.feed_recovery.active_outages()
    desk._note_feed_health(feed, 'live', scope='source')
    event = desk.feed_recovery.recent(1)[0]
    assert event['status'] == 'recovered'
    assert event['compensation']['status'] == 'done'
    assert desk._process_feed_compensation() == 0

    data = diagnostics.collect(desk)
    assert data['feed_health']
    assert data['feed_outages']
    assert data['feed_recovery']['events_count'] >= 1
    assert data['feed_outages'][-1]['kind'] == 'futures'
    text = json.dumps(data, ensure_ascii=False, default=str)
    assert 'password' not in text.lower() or '***' in text
