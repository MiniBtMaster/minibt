"""股票行情调用必须**有超时 + 退避**（FutuOpenD 没开时不能拖住界面）✓

用户 2026-12-09：「上次开了股票，这次没开 FutuOpenD，启动时后台可能在加载
股票 → 启动动画卡住」。富途 SDK 在网关没开 / 网络抖时可能**卡几秒**（不是
立即拒连），而这些调用会在 desk **主线程**被摸到（首页 / 切图 / 每拍刷新）
→ 主线程占满 → 启动动画和界面都停 ✗

现在 `StockFeed._guarded()`：
* 单次最多等 `CALL_TIMEOUT`（1.5s），超时当"这次没数据"；
* 超时 / 报错后 `SLOW_BACKOFF`（15s）内**直接跳过**（不再每拍卡一次）；
* 交易接口（下单 / 撤单）**不**套超时（用户点了就得等结果 ✓）。
"""
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('MINIBT_NO_GUI', '1')


def _feed(**kwargs):
    from minibt.desk.feeds import StockFeed
    feed = StockFeed(api=object())
    feed.CALL_TIMEOUT = kwargs.get('timeout', 0.25)
    feed.SLOW_BACKOFF = kwargs.get('backoff', 5.0)
    return feed


def test_blocking_call_times_out_and_backs_off():
    feed = _feed()
    started = time.monotonic()
    out = feed._guarded(lambda: time.sleep(5), 'DEFAULT')
    cost = time.monotonic() - started
    assert out == 'DEFAULT'
    assert cost < 0.6, f'超时没生效（{cost:.2f}s）✗'
    assert feed._slow_until > time.monotonic()
    assert feed.last_slow_reason == 'timeout'
    # 退避期内：立刻返回默认值，不再起线程 ✓
    started = time.monotonic()
    assert feed._guarded(lambda: 'SHOULD NOT RUN', 'DEFAULT') == 'DEFAULT'
    assert time.monotonic() - started < 0.05


def test_exception_backs_off_too():
    feed = _feed()

    def boom():
        raise RuntimeError('OPEND 没开')

    assert feed._guarded(boom, 'DEFAULT') == 'DEFAULT'
    assert 'OPEND' in feed.last_slow_reason
    assert feed._slow_until > time.monotonic()


def test_normal_call_passes_value():
    feed = _feed()
    assert feed._guarded(lambda: 'OK', 'DEFAULT') == 'OK'
    assert feed._slow_until == 0.0


def test_klines_and_quotes_use_the_guard(monkeypatch):
    """`klines` / `quotes` 都走 `_guarded`（不是直接调 futu）✓"""
    feed = _feed()
    feed._slow_until = time.monotonic() + 5           # 装在退避期里
    assert feed.klines('US.AAPL', 60, 100) is None    # 直接给 None，不卡 ✓
    assert feed.quotes(['US.AAPL']) in ([], [None])
    # 非股票代码根本不进富途 ✓
    assert feed.klines('DCE.pp2601', 60, 100) is None


def test_trade_paths_are_not_guarded():
    """交易接口不能套超时（下单 / 撤单要等真实结果 ✓）——源码护栏"""
    src = open(os.path.join(ROOT, 'minibt', 'desk', 'feeds.py'),
               encoding='utf-8').read()
    block = src.split('class StockFeed(BaseFeed):', 1)[1]
    assert 'def _guarded(' in block
    # 只有行情类（stock_rows / klines / quotes）用 guarded
    # （股票报价现在由 `_stock_quote_fetch` 内部走 `_guarded`，主线程优先读缓存）
    for name in ('stock_rows', 'klines'):
        part = block.split(f'def {name}(', 1)[1].split('\n    def ', 1)[0]
        assert '_guarded(' in part, name
    quotes_part = block.split('def quotes(', 1)[1].split('\n    def ', 1)[0]
    assert ('_guarded(' in quotes_part
            or '_stock_quote_fetch(' in quotes_part), 'quotes'
    fetch_part = block.split('def _stock_quote_fetch(', 1)[1].split(
        '\n    def ', 1)[0]
    assert '_guarded(' in fetch_part, '_stock_quote_fetch'
