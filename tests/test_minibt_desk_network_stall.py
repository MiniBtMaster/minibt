# coding: utf-8
"""网络断开时主线程不能被 TqSdk 30 秒内部等待拖死 + 停止/重试加载 ✓"""
from __future__ import annotations

import time

from minibt.desk.app import Desk
from minibt.desk import commands_chart  # noqa: F401
from minibt.desk import protocol


class _SlowTqApi:
    """模拟断线时 TqSDK get_position -> _ensure_symbol 的 30s 等待。"""
    def __init__(self):
        self.raw_calls = 0

    def wait_update(self, *args, **kwargs):  # mark as tqsdk-like
        return False

    def get_position(self, symbol, **kwargs):
        self.raw_calls += 1
        raise AssertionError('raw get_position should not run on main thread')


class _FastFeed:
    kind = 'futures'
    api = _SlowTqApi()

    def __init__(self):
        self.fast_calls = 0

    def available(self):
        return True

    def _fast_call(self, fn, *args, **kwargs):
        self.fast_calls += 1
        # 模拟 _fast_call 临时屏蔽 wait_update 后返回缓存的 Position
        class _Pos:
            pos_long = 2
            pos_short = 0
            position_price_long = 100.0
            open_price_long = 100.0
            float_profit_long = 10.0
            position_profit_long = 10.0
        return _Pos()


def test_position_payload_uses_fast_call_not_blocking_get_position():
    desk = Desk.__new__(Desk)
    feed = _FastFeed()
    desk.feeds = [feed]
    desk.futures = feed
    desk.replay_symbols = set()
    desk.trading = False
    desk.accounts = object()
    desk._last_rows = {'DCE.pp2701': {'last': 101.0}}
    desk._account_keys = {}
    desk._account_kind = 'kq'
    desk.tabs = {'DCE.pp2701': {}}
    payload = desk.position_payload('DCE.pp2701', feed)
    assert feed.fast_calls == 1
    assert feed.api.raw_calls == 0
    assert payload['long'] and payload['long']['volume'] == 2
    assert payload['symbol'] == 'DCE.pp2701'


class _CancelledDesk:
    _on_cancel_chart_load = Desk._on_cancel_chart_load
    _refresh_tabs = Desk._refresh_tabs

    def __init__(self):
        self.tabs = {'DCE.pp2701': {'cycle': 60}}
        self.pushed = []
        self.logs = []
        self._chart_load_cancelled = {}

    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))

    def _quotes_blocked(self):
        return False

    def _retry_pending_replays(self):
        raise AssertionError('cancelled tab should skip refresh')

    def _maybe_push_market_status(self, *args, **kwargs):
        raise AssertionError('cancelled tab should not refresh market status')


def test_cancel_chart_load_sets_flag_pushes_retry_status_and_skips_refresh():
    desk = _CancelledDesk()
    desk._on_cancel_chart_load({'symbol': 'DCE.pp2701',
                                'page': 'chart:DCE.pp2701'})
    info = desk.tabs['DCE.pp2701']
    assert info['_load_cancelled'] is True
    status = [p for p in desk.pushed if p.get('type') == 'market_status'][-1]
    assert status['status'] == 'cancelled' and status['retry'] is True
    assert '停止加载' in status['reason']
    # 已停止的页在 tick 中跳过全部取数 / 状态刷新
    desk._refresh_tabs()
    assert len(desk.pushed) == 1

    # 重试 / 重新 open_chart 时清掉取消标记（真实 Desk 离线流程）✓
    desk2 = Desk(offline=True)
    desk2.log_to_stdout = False
    desk2.log_to_ui = False
    desk2.sent = []
    desk2.sender = desk2.sent.append
    desk2._booted = True
    desk2.tabs['DCE.pp2701'] = {'_load_cancelled': True}
    desk2._on_open_chart({'symbol': 'DCE.pp2701',
                          'page': 'chart:DCE.pp2701'})
    assert '_load_cancelled' not in desk2.tabs['DCE.pp2701']


def test_feed_health_scope_and_retry_at_in_market_status():
    class Feed:
        kind = 'futures'

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    feed = Feed()
    desk.feeds = [feed]
    desk.tabs = {'DCE.pp2701': {'cycle': 60}}
    desk._feed_health = {}
    desk._page_infos = {}
    desk._note_feed_health(
        feed, 'recovering', reason='行情源长时间没有新数据，正在后台自动重连…',
        remedy='正在自动重连', retry_at=1234.5, scope='network')
    payload = desk.market_status_for('DCE.pp2701', desk.tabs['DCE.pp2701'],
                                     feed=feed)
    assert payload['status'] == 'recovering'
    assert payload['scope'] == 'network'
    assert payload['source'] == 'futures'
    assert payload['retry_at'] == 1234.5
    assert '网络' in payload['scope_label']
    assert payload['retry'] is True

    desk._note_feed_health(
        feed, 'failed', reason='天勤登录失败：网络错误',
        remedy='检查账号后重试', retry_at=2234.5, scope='source')
    failed = desk.market_status_for('DCE.pp2701', desk.tabs['DCE.pp2701'],
                                    feed=feed)
    assert failed['status'] == 'failed' and failed['scope'] == 'source'
    assert failed['reason'].startswith('天勤登录失败')
    assert failed['retry_at'] == 2234.5

    desk._note_feed_health(feed, 'live')
    live = desk.market_status_for('DCE.pp2701', desk.tabs['DCE.pp2701'],
                                  feed=feed)
    assert live['status'] == 'live' and live['scope'] == 'symbol'
    assert 'retry_at' not in live


def test_api_locked_times_out_instead_of_blocking_main_thread():
    import threading
    import pytest
    from minibt.desk.feeds import api_locked, api_lock

    api = object()
    lock = api_lock(api)
    holding = threading.Event()
    release = threading.Event()

    def holder():
        with lock:
            holding.set()
            release.wait(2.0)

    worker = threading.Thread(target=holder, daemon=True)
    worker.start()
    try:
        assert holding.wait(1.0)
        with pytest.raises(TimeoutError):
            with api_locked(api, timeout=0.02):
                pass
    finally:
        release.set()
        worker.join(1.0)
    # 锁空闲时正常进入
    entered = []
    with api_locked(api, timeout=0.05):
        entered.append(True)
    assert entered == [True]


def test_feed_backoff_is_capped_and_stops_after_max_retries():
    import pytest
    class Feed:
        kind = 'futures'

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    desk.feeds = [Feed()]
    desk.tabs = {}
    desk._page_infos = {}
    desk._feed_health = {}
    feed = desk.feeds[0]
    expected = [5.0, 10.0, 20.0, 40.0]
    for index, delay in enumerate(expected, 1):
        row = desk._schedule_feed_retry(
            feed, reason='行情中断', remedy='自动重连', scope='network')
        assert row['state'] == 'recovering'
        assert row['attempt'] == index
        assert row['auto_retry'] is True
        assert row['retry_at'] is not None
        assert delay - 1.0 <= row['retry_at'] - time.time() <= delay + 1.0
    # 第 5 次超过上限 → failed，不再自动重试
    row = desk._schedule_feed_retry(
        feed, reason='行情中断', remedy='自动重连', scope='network')
    assert row['state'] == 'failed'
    assert row['auto_retry'] is False
    assert row['retry_at'] is None
    assert '已自动重试' in row['reason']


def test_process_due_feed_retries_runs_reconnect_once_and_not_early():
    class Feed:
        kind = 'futures'

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    feed = Feed()
    desk.feeds = [feed]
    desk.tabs = {}
    desk._page_infos = {}
    desk._feed_health = {}
    desk._login_busy = False
    desk._connect_pending = None
    calls = []
    desk._reconnect_feed = lambda item: calls.append(item)
    desk.push_log = lambda *args, **kwargs: None
    # 还没到 retry_at → 不触发
    desk._note_feed_health(feed, 'recovering', reason='等待重连',
                           retry_at=time.time() + 30, scope='network',
                           attempt=1, auto_retry=True)
    desk._process_feed_retries()
    assert calls == []
    # 到期 → 只触发一次，状态变为连接中
    desk._note_feed_health(feed, 'recovering', reason='等待重连',
                           retry_at=time.time() - 1, scope='network',
                           attempt=2, auto_retry=True)
    desk._process_feed_retries()
    assert calls == [feed]
    row = desk._feed_health_of(feed)
    assert row['state'] == 'connecting'
    assert row['attempt'] == 2
    # 同一拍再跑不会重复（retry_at 已清）
    desk._process_feed_retries()
    assert calls == [feed]


def test_feed_outage_scope_distinguishes_single_source_vs_network():
    class Feed:
        def __init__(self, kind, available=True):
            self.kind = kind
            self._available = available

        def available(self):
            return self._available

    desk = Desk.__new__(Desk)
    f1 = Feed('futures', True)
    f2 = Feed('stocks', True)
    desk.feeds = [f1, f2]
    desk.tabs = {}
    desk._page_infos = {}
    desk._feed_health = {}
    desk._note_feed_health(f2, 'live')
    scope, label = desk._feed_outage_scope(f1, {'scope': 'network'})
    assert scope == 'source'
    assert '期货（天勤）' in label and '网络' in label
    desk._note_feed_health(f2, 'failed', reason='FutuOpenD 断开',
                           scope='source')
    scope2, label2 = desk._feed_outage_scope(f1, {'scope': 'network'})
    assert scope2 == 'network' and '多个行情源' in label2
    snapshot = desk._feed_health_snapshot()
    # 5 个登录接口固定显示（缺的用 unavailable 占位），其余源随后追加 ✓
    assert [row['kind'] for row in snapshot] == [
        'futures', 'stocks', 'crypto', 'ctp', 'xtp']
    assert snapshot[1]['label'] == '股票（FutuOpenD）'
    assert snapshot[1]['state'] == 'failed'
    assert snapshot[2]['label'] == '加密行情'
    assert snapshot[2]['state'] == 'unavailable'
    assert snapshot[2]['login_entry'] is True


def test_market_sources_command_and_reconnect_source():
    desk = Desk(offline=True)
    desk.log_to_stdout = False
    desk.log_to_ui = False
    pushed = []
    desk.push = lambda patch: pushed.append(patch)

    class Feed:
        kind = 'futures'

        def available(self):
            return True

    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    desk._feed_health = {}
    desk._note_feed_health(feed, 'recovering', reason='网络抖动',
                           remedy='稍后自动重连', retry_at=time.time() + 5,
                           scope='network', attempt=1, auto_retry=True)
    desk._on_market_sources({})
    patch = [row for row in pushed if row.get('type') == 'market_sources'][-1]
    assert patch['sources'][0]['kind'] == 'futures'
    assert patch['sources'][0]['state'] == 'recovering'
    assert patch['sources'][0]['label'] == '期货（天勤）'
    assert patch['sources'][0]['attempt'] == 1

    # 未保存凭据 → 弹 toast + 打开对应登录 tab（带错误 / 自动重试倒计时）
    desk._login_futures = {}
    pushed.clear()
    desk._on_reconnect_source({'kind': 'futures'})
    assert any(row.get('type') == 'toast' and row.get('level') == 'warning'
               for row in pushed)
    login_patch = [row for row in pushed if row.get('type') == 'open_login'][-1]
    assert login_patch['kind'] == 'futures'
    assert '登录' in login_patch['error']
    assert login_patch['retry_at']
    # 有凭据 → 调度重连（走 _reconnect_feed）
    desk._login_futures = {'username': 'u', 'password': 'p'}
    calls = []
    desk._reconnect_feed = lambda item: calls.append(item)
    desk._on_reconnect_source({'kind': 'futures'})
    assert calls == [feed]
    assert desk._feed_health_of(feed)['state'] == 'connecting'
    # 未知源 → 提示走登录面板
    pushed.clear()
    desk._on_reconnect_source({'kind': 'weird'})
    assert any(row.get('type') == 'toast' for row in pushed)


def test_reconnect_source_supports_all_reset_and_crypto_ctp():
    desk = Desk(offline=True)
    desk.log_to_stdout = False
    desk.log_to_ui = False
    pushed = []
    desk.push = lambda patch: pushed.append(patch)

    class Feed:
        def __init__(self, kind):
            self.kind = kind

        def available(self):
            return False

    futures = Feed('futures')
    crypto = Feed('crypto')
    desk.feeds = [futures, crypto]
    desk.futures = futures
    desk.cryptos = crypto
    desk._feed_health = {}
    desk._note_feed_health(futures, 'failed', reason='网络中断',
                           retry_at=time.time() + 99, scope='network',
                           attempt=4, auto_retry=True)
    desk._note_feed_health(crypto, 'recovering', reason='连接中断',
                           retry_at=time.time() + 99, scope='source',
                           attempt=2, auto_retry=True)

    # reset：清零失败计数，不提前触发重试
    desk._on_reconnect_source({'kind': 'reset'})
    row = desk._feed_health_of(futures)
    assert row['attempt'] == 0 and row['retry_at'] > time.time()
    # all：清零计数并把 retry_at 置为现在（下一拍依次重试）
    desk._on_reconnect_source({'kind': 'all'})
    row = desk._feed_health_of(futures)
    assert row['attempt'] == 0 and row['retry_at'] <= time.time() + 1
    assert any('全部异常行情源' in str(p.get('text') or '')
               for p in pushed if p.get('type') == 'toast')
    # crypto / ctp / xtp 走各自保存的登录信息重连
    calls = []
    desk._on_connect_crypto = lambda saved: calls.append(('crypto', saved))
    desk._on_connect_ctp = lambda saved: calls.append(('ctp', saved))
    desk._on_connect_xtp = lambda saved: calls.append(('xtp', saved))
    desk.login_payload = lambda kind='futures': (
        {'exchanges': ['binance'], 'markets': ['SPOT']}
        if kind == 'crypto' else {'front': 'tcp://x', 'password': 'pw'})
    desk._on_reconnect_source({'kind': 'crypto'})
    desk._on_reconnect_source({'kind': 'ctp'})
    desk._on_reconnect_source({'kind': 'xtp'})
    assert [row[0] for row in calls] == ['crypto', 'ctp', 'xtp']
    assert calls[0][1]['exchanges'] == ['binance']


def test_reconnect_source_missing_login_password_opens_login_tab():
    desk = Desk(offline=True)
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk.push = lambda patch: None
    pushed = []
    desk.push = lambda patch: pushed.append(patch)
    desk.login_payload = lambda kind='futures': {'front': 'tcp://x'}
    desk._on_connect_ctp = lambda saved: (_ for _ in ()).throw(
        AssertionError('should not connect without password'))
    desk._on_reconnect_source({'kind': 'ctp'})
    patch = [row for row in pushed if row.get('type') == 'open_login'][-1]
    assert patch['kind'] == 'ctp'
    assert '密码' in patch['error']


def test_feed_history_recovery_and_pause_auto_retry(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    class Feed:
        kind = 'futures'

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    feed = Feed()
    desk.feeds = [feed]
    desk.tabs = {}
    desk._page_infos = {}
    desk._feed_health = {}
    desk._login_busy = False
    desk._connect_pending = None
    desk.push_log = lambda *args, **kwargs: None
    # 连续失败 → 保留最近 5 条历史
    desk._note_feed_health(feed, 'failed', reason='第一次断线', attempt=1)
    desk._note_feed_health(feed, 'recovering', reason='第二次重连中',
                           retry_at=time.time() + 5, attempt=2,
                           auto_retry=True)
    desk._note_feed_health(feed, 'failed', reason='第三次失败',
                           attempt=3)
    row = desk._feed_health_of(feed)
    assert len(row['history']) == 3
    assert row['last_error'] == '第三次失败'
    # 恢复 live → 保留 last_error + recovered_at + live 历史
    desk._note_feed_health(feed, 'live', scope='source')
    row = desk._feed_health_of(feed)
    assert row['state'] == 'live'
    assert row['last_error'] == '第三次失败'
    assert row['recovered_at']
    assert any(item.get('state') == 'live'
               for item in row['history'])
    snapshot = desk._feed_health_snapshot()
    assert snapshot[0]['last_error'] == '第三次失败'
    assert snapshot[0]['recovered_at']

    # 暂停自动重试：即使 retry_at 已到期也不触发
    desk._note_feed_health(feed, 'recovering', reason='等待重连',
                           retry_at=time.time() - 1, scope='network',
                           attempt=1, auto_retry=True)
    calls = []
    desk._reconnect_feed = lambda item: calls.append(item)
    user_prefs.set_setting('feed_auto_retry_paused', True)
    desk._process_feed_retries()
    assert calls == []
    assert desk._feed_auto_retry_paused() is True
    # 解除暂停 → 立即按到期时间重试
    user_prefs.set_setting('feed_auto_retry_paused', False)
    desk._process_feed_retries()
    assert calls == [feed]


def test_feed_max_retry_duration_and_history_log(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    user_prefs.set_setting('feed_auto_retry_paused', False)
    class Feed:
        kind = 'futures'

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    feed = Feed()
    desk.feeds = [feed]
    desk.tabs = {}
    desk._page_infos = {}
    desk._feed_health = {}
    logs = []
    desk.push_log = lambda text, level='info': logs.append((level, text))
    desk._note_feed_health(feed, 'failed', reason='长时间断线',
                           error='timeout', scope='network', attempt=1)
    assert any('[行情源]' in text and '长时间断线' in text
               for _level, text in logs)
    # 模拟已经持续超过最长总时长 → 停止自动重试
    row = dict(desk._feed_health_of(feed))
    row['retry_started_at'] = time.time() - 400
    desk._feed_health['futures'] = row
    out = desk._schedule_feed_retry(
        feed, reason='仍然断线', remedy='手动重连', scope='network')
    assert out['state'] == 'failed'
    assert out['auto_retry'] is False
    assert '超过' in out['reason'] and '300' in out['reason']
    assert out['retry_at'] is None


def test_force_all_reconnect_bypasses_auto_retry_pause(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    user_prefs.set_setting('feed_auto_retry_paused', True)
    class Feed:
        kind = 'futures'

        def available(self):
            return True

    desk = Desk(offline=True)
    desk.log_to_stdout = False
    desk.log_to_ui = False
    pulled = []
    desk.push = lambda patch: pulled.append(patch)
    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    desk._feed_health = {}
    desk._feed_force_retry = set()
    desk._note_feed_health(feed, 'failed', reason='断线', scope='network',
                           attempt=2, auto_retry=True)
    requests = []
    desk._on_connect_futures = lambda payload: requests.append(payload)
    desk._login_futures = {'username': 'u', 'password': 'p'}
    # 普通暂停：到期后不会自动重试
    desk._note_feed_health(feed, 'recovering', reason='等待',
                           retry_at=time.time() - 1, scope='network',
                           attempt=2, auto_retry=True)
    desk._process_feed_retries()
    assert requests == []
    # 手动「全部重连」（即使暂停）→ 强制调度一次
    desk._on_reconnect_source({'kind': 'all'})
    assert 'futures' in desk._feed_force_retry
    row = desk._feed_health_of(feed)
    assert row['attempt'] == 0 and row['retry_at'] <= time.time() + 1
    desk._process_feed_retries()
    assert any(isinstance(req, dict) and req.get('force') is True
               for req in requests)
