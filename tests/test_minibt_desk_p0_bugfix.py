"""P0-4 回归：行情泵 wait_update 串行化 + 旧个人指标 key 迁移。"""
from __future__ import annotations

import threading
import time

import pandas as pd


def test_api_lock_serializes_wait_update_and_fast_call():
    from minibt.desk.feeds import BaseFeed, api_lock

    active = {'n': 0, 'max': 0}
    guard = threading.Lock()

    class _Api:
        _loop = None

        def wait_update(self, deadline=None):
            with guard:
                active['n'] += 1
                active['max'] = max(active['max'], active['n'])
            time.sleep(0.05)
            with guard:
                active['n'] -= 1
            return True

        def get_kline_serial(self, *args, **kwargs):
            with guard:
                active['n'] += 1
                active['max'] = max(active['max'], active['n'])
            time.sleep(0.01)
            with guard:
                active['n'] -= 1
            return 'frame'

    api = _Api()
    feed = BaseFeed(api)
    assert api_lock(api) is api_lock(api)
    errors = []

    def pump():
        try:
            for _ in range(3):
                if feed.pump_update(0.01) is not None:
                    errors.append('pump error')
        except Exception as error:                               # noqa: BLE001
            errors.append(error)

    thread = threading.Thread(target=pump)
    thread.start()
    for _ in range(6):
        feed._fast_call(api.get_kline_serial, 'X', 60)
    thread.join(3.0)
    assert not errors
    assert active['max'] == 1, 'wait_update / _fast_call 不能并发进入'


def test_pump_update_retries_coroutine_error_without_warning():
    from minibt.desk.feeds import BaseFeed

    class _Api:
        _loop = None

        def __init__(self):
            self.calls = 0

        def wait_update(self, deadline=None):
            self.calls += 1
            if self.calls == 1:
                raise Exception(
                    '不能在协程中调用 wait_update, 如需在协程中等待业务数据更新'
                    '请使用 register_update_notify')
            return True

    api = _Api()
    feed = BaseFeed(api)
    # 第一次遇到 loop 被占用的提示 → 不交给 _pump_error，重试一次成功 ✓
    assert feed.pump_update(0.01) is None
    assert api.calls == 2


def test_legacy_personal_indicator_key_resolves_to_class(tmp_path, monkeypatch):
    from minibt.desk import personal as pi

    root = tmp_path / 'personal'
    folder = root / 'indicators' / 'basic'
    folder.mkdir(parents=True)
    (folder / 'live_trading_modes.py').write_text(
        "from minibt import BtIndicator\n\n\n"
        "class CCI(BtIndicator):\n"
        "    params = dict(length=10)\n"
        "    def next(self):\n"
        "        return self.close.sma(self.params.length)\n"
        "", encoding='utf-8')
    monkeypatch.setattr(pi, 'PERSONAL_ROOT', str(root))
    monkeypatch.setattr(pi, 'CONFIG_FILE', str(tmp_path / 'personal.json'))
    assert pi.add_directory(str(folder), kind='indicator',
                            category='basic')['ok'] is True
    pi._ALIAS_CACHE.clear()

    legacy = 'pi:basic/live_trading_modes'
    resolved = pi.resolve_key(legacy)
    assert resolved != legacy and resolved.endswith('CCI')
    assert pi.resolve_key(resolved) == resolved

    rows = 40
    close = [100.0 + index for index in range(rows)]
    frame = pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                     for i in range(rows)],
        'open': close, 'high': close, 'low': close, 'close': close,
        'volume': [1.0] * rows,
    })
    items = pi.compute(frame, legacy)
    assert items, '旧 key 也要能算出个人指标'


def test_add_indicator_migrates_legacy_key(tmp_path, monkeypatch):
    from minibt.desk import personal as pi
    from minibt.desk.app import Desk

    root = tmp_path / 'personal'
    folder = root / 'indicators' / 'basic'
    folder.mkdir(parents=True)
    (folder / 'live_trading_modes.py').write_text(
        "from minibt import BtIndicator\n\n\n"
        "class CCI(BtIndicator):\n"
        "    params = dict(length=10)\n"
        "    def next(self):\n"
        "        return self.close.sma(self.params.length)\n"
        "", encoding='utf-8')
    monkeypatch.setattr(pi, 'PERSONAL_ROOT', str(root))
    monkeypatch.setattr(pi, 'CONFIG_FILE', str(tmp_path / 'personal.json'))
    assert pi.add_directory(str(folder), kind='indicator',
                            category='basic')['ok'] is True
    pi._ALIAS_CACHE.clear()

    rows = 80
    close = [100.0 + index for index in range(rows)]
    frame = pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                     for i in range(rows)],
        'open': close, 'high': close, 'low': close, 'close': close,
        'volume': [1.0] * rows,
        'symbol': 'SHFE.demo', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10.0,
    })

    class _Feed:
        kind = 'futures'
        channel = 'futures'
        api = None

        def available(self):
            return True

        def klines(self, *args, **kwargs):
            return frame

        def quotes(self, keys):
            return []

        def spec(self, symbol):
            return None

        def name_of(self, symbol):
            return symbol

        def valid_symbol(self, symbol):
            return True

        def set_visible(self, symbols):
            return None

        def set_charts(self, symbols):
            return None

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    feed = _Feed()
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    desk._booted = True
    desk.sender = lambda _script: None
    desk.tabs['SHFE.demo'] = {'feed': feed, 'cycle': 60, 'indicators': []}
    assert desk._on_add_indicator({
        'symbol': 'SHFE.demo', 'key': 'pi:basic/live_trading_modes',
        'cell': 0,
    }) is True
    assert any('CCI' in str(item.get('key') or '')
               for item in desk.tabs['SHFE.demo'].get('indicators') or [])
    try:
        desk.close()
    except Exception:
        ...
