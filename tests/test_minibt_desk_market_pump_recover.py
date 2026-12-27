# -*- coding: utf-8 -*-
"""行情泵停摆 / 僵死 → 自愈（用户 2026-12-23）

现场（2026-12-23 11:49 实测）：
* `desk_market klines` 三个合约都是 202 行全 NaN / `1970-01-01` 的占位表；
* `desk_market depth` 买卖价全 null，`quote` 只是 `_quote_cache` 的旧值；
* 网络到天勤很快（TCP 40~56ms / TLS 100ms）；
* **独立新开一条 TqApi：2.5s 连上、0.59s 拿到 K 线**（i2701 653.5，买 653.5 / 卖 654.0）
  → 天勤 / 账号正常，是 desk 这条连接 / 泵出问题了 ✗

三处自愈（本文件验的）：
1. `BaseFeed.pump_update()` 自愈 `loop.is_running`（以前只自愈 `wait_update`）→
   假实现留下时 `loop.is_running()` 永远 True → `TqApi.wait_update()` 每次抛
   「不能在协程中调用 wait_update」→ 泵每拍失败 → **报价 / K 线全没数据** ✗
2. `Desk._feed_stale_watch()`：有订阅却 90 秒没有新数据 → 自动重连天勤 ✓
3. `Desk._ensure_market_pump()`：泵线程死了 → `tick()` 里重新拉起 ✓
"""
import time
from types import SimpleNamespace

from minibt.desk import feeds
from minibt.desk.app import Desk
from minibt.desk.commands_login import LoginCommands


def _desk():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append(
        (level, str(text)))
    # 看门狗只在交易时段重连；测试不依赖当前时间（周末 / 午休）✓
    desk._looks_like_session = lambda: True
    return desk


# ------------------------------------------------ ① loop.is_running 自愈
class _Loop:
    def __init__(self):
        self.runs = 0

    def is_running(self):
        self.runs += 1
        return True


class _FakeApi:
    def __init__(self):
        self._loop = _Loop()
        self._requests = {}

    def wait_update(self, deadline=None):
        return False


def test_pump_update_restores_polluted_loop_is_running():
    api = _FakeApi()
    # 模拟线程竞争留下的假实现（普通函数 → 没有 `__self__`）
    api._loop.is_running = lambda: True
    feed = feeds.FuturesFeed(api=api, name='futures')
    feed.pump_update(0.01)
    restored = getattr(api._loop.is_running, '__self__', None)
    assert restored is api._loop, 'loop.is_running 没有自愈（泵会一直抛异常 ✗）'


def test_mark_kline_dirty_keeps_global_until_real_kline_change():
    """首次只有报价更新时不能过早切到按合约版本（会把版本冻在 0）✓"""
    feed = feeds.FuturesFeed(api=None, name='futures')
    feed.update_version = 7
    feed._kline_raw = {('DCE.v2701', 60, 200): object()}

    class Quiet:
        def is_changing(self, raw):
            return False

    feed._mark_kline_dirty(Quiet())
    assert feed._per_symbol_dirty is False
    assert feed.symbol_version('DCE.v2701') == 7

    class Busy:
        def is_changing(self, raw):
            return True

    feed._mark_kline_dirty(Busy())
    assert feed._per_symbol_dirty is True
    assert feed.symbol_version('DCE.v2701') == 1


def test_pump_update_restores_polluted_wait_update():
    api = _FakeApi()
    api.wait_update = lambda deadline=None: False       # 被污染
    feed = feeds.FuturesFeed(api=api, name='futures')
    feed.pump_update(0.01)
    assert getattr(api.wait_update, '__self__', None) is api
    assert api.wait_update is not None


# ------------------------------------------------ ② 僵死看门狗
def _stub_feed(**kwargs):
    base = {'kind': 'futures', 'update_version': 0,
            'api': SimpleNamespace(_requests={
                'klines': {(('DCE.i2701',), 60, 200, None): object()}})}
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_feed_stale_watch_reconnects_after_threshold(monkeypatch):
    clock = {'t': 1000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    desk = _desk()
    calls = []
    desk._reconnect_feed = lambda feed: calls.append(feed)
    feed = _stub_feed()
    desk.feeds = [feed]
    desk._feed_stale_watch(feed)              # 初始化计时
    clock['t'] += 10.0
    desk._feed_stale_watch(feed)              # 还没到 90s
    assert calls == []
    clock['t'] += desk.FEED_STALE_RECONNECT + 1.0
    desk._feed_stale_watch(feed)
    # Talyx 风格：先登记 capped backoff，不立刻踢连接 ✓
    row = desk._feed_health_of(feed)
    assert row['state'] == 'recovering' and row['auto_retry'] is True
    assert row['attempt'] == 1 and row['retry_at']
    assert calls == []
    # 到期后由主线程 tick 调度重连一次 ✓
    row = dict(desk._feed_health_of(feed))
    row['retry_at'] = time.time() - 1.0
    desk._feed_health['futures'] = row
    desk._process_feed_retries()
    assert calls == [feed]
    assert any('没有新数据' in text for _level, text in desk.logs)


def test_feed_stale_watch_ignores_when_data_flows(monkeypatch):
    clock = {'t': 1000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    desk = _desk()
    calls = []
    desk._reconnect_feed = lambda feed: calls.append(feed)
    feed = _stub_feed()
    desk._feed_stale_watch(feed)
    for step in range(10):
        clock['t'] += 30.0
        feed.update_version += 1              # 有数据在推进 ✓
        desk._feed_stale_watch(feed)
    assert calls == []


def test_feed_stale_watch_ignores_when_no_subscription(monkeypatch):
    clock = {'t': 1000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    desk = _desk()
    calls = []
    desk._reconnect_feed = lambda feed: calls.append(feed)
    feed = _stub_feed(api=SimpleNamespace(_requests={'klines': {},
                                                     'quotes': {}}))
    desk._feed_stale_watch(feed)
    clock['t'] += desk.FEED_STALE_RECONNECT + 5.0
    desk._feed_stale_watch(feed)
    assert calls == [], '没订阅（没有图表 / 报价）不该重连 ✓'


def test_feed_stale_watch_skips_reconnect_outside_session(monkeypatch):
    clock = {'t': 1000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    desk = _desk()
    desk._looks_like_session = lambda: False
    calls = []
    desk._reconnect_feed = lambda feed: calls.append(feed)
    feed = _stub_feed()
    desk._feed_stale_watch(feed)
    clock['t'] += desk.FEED_STALE_RECONNECT + 5.0
    desk._feed_stale_watch(feed)
    assert calls == [], '午休 / 非交易时段不该误判僵死重连 ✓'


def test_feed_stale_watch_throttles_retry(monkeypatch):
    clock = {'t': 1000.0}
    monkeypatch.setattr(time, 'monotonic', lambda: clock['t'])
    desk = _desk()
    calls = []
    desk._reconnect_feed = lambda feed: calls.append(feed)
    feed = _stub_feed()
    desk.feeds = [feed]
    desk._feed_stale_watch(feed)
    clock['t'] += desk.FEED_STALE_RECONNECT + 1.0
    desk._feed_stale_watch(feed)
    row = desk._feed_health_of(feed)
    assert row['attempt'] == 1 and calls == []
    # 冷却期后再次触发看门狗 → 只提升 capped backoff 计数，不会立刻踢连接 ✓
    clock['t'] += desk.FEED_STALE_RETRY_GAP + 1.0
    desk._feed_stale_watch(feed)
    assert calls == []
    row = desk._feed_health_of(feed)
    assert row['attempt'] == 2
    assert row['retry_at'] - time.time() > 9.0
    # 到期执行第一次重试；未到期不重复调用 ✓
    row = dict(row)
    row['retry_at'] = time.time() - 1.0
    desk._feed_health['futures'] = row
    desk._process_feed_retries()
    assert len(calls) == 1
    desk._process_feed_retries()
    assert len(calls) == 1
    # 失败后继续递增 backoff（第 3 次约 20s）✓
    desk._schedule_feed_retry(feed, reason='重试失败', scope='network')
    row3 = desk._feed_health_of(feed)
    assert row3['attempt'] == 3
    assert row3['retry_at'] - time.time() > 19.0
    desk._feed_health['futures']['retry_at'] = time.time() - 1.0
    desk._process_feed_retries()
    assert len(calls) == 2


def test_reconnect_feed_reuses_saved_login(monkeypatch):
    desk = _desk()
    desk._login_futures = {'username': 'owenhellen', 'password': 'pw',
                           'remember': True, 'real': False}
    seen = []
    desk._on_connect_futures = lambda payload: seen.append(payload)
    desk._reconnect_feed(SimpleNamespace(kind='futures'))
    assert seen and seen[0]['force'] is True
    assert seen[0]['username'] == 'owenhellen'
    # 非期货源不动 ✓
    desk._reconnect_feed(SimpleNamespace(kind='stocks'))
    assert len(seen) == 1


def test_reconnect_feed_skips_without_credentials():
    desk = _desk()
    desk._login_futures = {}
    seen = []
    desk._on_connect_futures = lambda payload: seen.append(payload)
    desk._reconnect_feed(SimpleNamespace(kind='futures'))
    assert seen == []


# ------------------------------------------------ ③ 泵线程重启
def test_ensure_market_pump_restarts_dead_thread(monkeypatch):
    desk = _desk()
    desk._closed = False
    desk.futures = SimpleNamespace(api=object())
    started = []
    desk.start_market_pump = lambda: started.append(1) or 'THREAD'
    desk._market_pump_thread = SimpleNamespace(is_alive=lambda: False)
    desk._ensure_market_pump()
    assert started, '泵线程死了没有重启 ✗'


def test_ensure_market_pump_keeps_alive_thread():
    desk = _desk()
    desk._closed = False
    desk.futures = SimpleNamespace(api=object())
    started = []
    desk.start_market_pump = lambda: started.append(1)
    desk._market_pump_thread = SimpleNamespace(is_alive=lambda: True)
    desk._ensure_market_pump()
    assert started == []


def test_ensure_market_pump_skips_without_api():
    desk = _desk()
    desk._closed = False
    desk.futures = SimpleNamespace(api=None)
    started = []
    desk.start_market_pump = lambda: started.append(1)
    desk._market_pump_thread = None
    desk._ensure_market_pump()
    assert started == []


# ------------------------------------------------ ④ 重连同一账户
def _login_stub():
    stub = SimpleNamespace()
    stub.pushes = []
    stub.push = lambda patch: stub.pushes.append(patch)
    stub.push_log = lambda *a, **k: None
    stub._login_saved = lambda *a, **k: None
    stub.login_payload = lambda kind='futures': {'kind': kind}
    stub._account_fp = ('owenhellen', '', '')
    stub.futures = SimpleNamespace(available=lambda: True)
    stub._real_login = False
    stub._apply_futures_login_default_account = lambda real: ''
    stub.account_kind_payload = lambda: {'type': 'account_kind'}
    stub._home_active = False
    stub.current_account_identity = lambda: 'sim'
    stub._connect_pending = None
    return stub


def test_connect_futures_same_account_no_reconnect():
    stub = _login_stub()
    LoginCommands._on_connect_futures(stub, {
        'username': 'owenhellen', 'password': 'pw', 'remember': True,
        'real': False})
    assert stub._connect_pending is None, '同一账户不该重连 ✓'


def test_connect_futures_force_reconnects_same_account():
    stub = _login_stub()
    LoginCommands._on_connect_futures(stub, {
        'username': 'owenhellen', 'password': 'pw', 'remember': True,
        'real': False, 'force': True})
    assert stub._connect_pending is not None
    assert stub._connect_pending[0] == 'futures'


# ------------------------------------------------ ⑤ 泵卡住别拖死主线程
def test_fast_call_does_not_block_gui_thread():
    """泵线程拿着行情锁 → `_fast_call` 最多等 `FAST_LOCK_TIMEOUT` 就放弃 ✓"""
    import threading

    api = _FakeApi()
    feed = feeds.FuturesFeed(api=api, name='futures')
    feed.FAST_LOCK_TIMEOUT = 0.15
    lock = feeds.api_lock(api)
    holding = threading.Event()
    release = threading.Event()

    def hold():
        lock.acquire()
        holding.set()
        release.wait(3.0)
        lock.release()

    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    assert holding.wait(1.0)
    try:
        started = time.time()
        result = feed._fast_call(lambda: 'X')
        spent = time.time() - started
    finally:
        release.set()
        thread.join(1.0)
    assert result is None, '拿不到锁就该放弃这一拍（返回 None）✓'
    assert spent < 1.0, spent
    # 锁放了以后要能正常用 ✓
    assert feed._fast_call(lambda: 'OK') == 'OK'


# ------------------------------------------------ ⑥ 重连后清掉旧 feed 缓存
def test_drop_stale_feed_refs_clears_cached_feed():
    """重连 / 换账户后：tab 里缓存的**旧 feed** 要摘掉（否则 K 线永远占位）✓"""
    desk = _desk()
    old = SimpleNamespace(kind='futures')
    new = SimpleNamespace(kind='futures')
    desk.feeds = [new]
    desk.tabs = {
        'DCE.v2701': {'feed': old, '_cell_state': {1: ('x',)},
                      '_kline_time': 5, 'cycle': 60},
        'DCE.pp2701': {'feed': new, 'cycle': 120},
    }
    desk._page_infos = {'chart:DCE.v2701~2': {'feed': old}}
    desk._drop_stale_feed_refs()
    assert 'feed' not in desk.tabs['DCE.v2701']
    assert '_cell_state' not in desk.tabs['DCE.v2701']
    assert '_kline_time' not in desk.tabs['DCE.v2701']
    assert desk.tabs['DCE.v2701']['cycle'] == 60        # 别的状态不动 ✓
    assert desk.tabs['DCE.pp2701']['feed'] is new       # 新的不动 ✓
    assert 'feed' not in desk._page_infos['chart:DCE.v2701~2']
    assert any('旧行情源' in text for _level, text in desk.logs)


def test_drop_stale_feed_refs_noop_when_feed_alive():
    desk = _desk()
    new = SimpleNamespace(kind='futures')
    desk.feeds = [new]
    desk.tabs = {'DCE.i2701': {'feed': new}}
    desk._drop_stale_feed_refs()
    assert desk.tabs['DCE.i2701']['feed'] is new
    assert desk.logs == []
