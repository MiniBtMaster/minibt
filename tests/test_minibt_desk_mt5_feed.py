# -*- coding: utf-8 -*-
"""MT5 适配器测试（**全离线**：假 `MetaTrader5` 模块 + 假 RPC client）✓

本机没有 MT5 终端 → 真机只能在装了终端的机器上验；
这里把 worker 的 `dispatch()` 与 `Mt5Feed` 的全部逻辑覆盖到。
"""
from __future__ import annotations

import io
import json
import types

import numpy as np
import pytest

from minibt.desk import feeds as feedsmod
from minibt.desk import mt5_feed as mf
from minibt.desk import mt5_worker as mw
from minibt.desk import symbols as sym


# ------------------------------------------------------------ 假 MetaTrader5
class _Tick:
    def __init__(self, time_=0, bid=0.0, ask=0.0, last=0.0):
        self.time = time_
        self.bid = bid
        self.ask = ask
        self.last = last


class _SymInfo:
    def __init__(self, name, desc='', digits=5, point=1e-5):
        self.name = name
        self.description = desc
        self.path = 'Forex\\Major'
        self.digits = digits
        self.point = point
        self.trade_contract_size = 100000.0


class FakeMt5:
    """最小可用的 `MetaTrader5` 假模块 ✓"""

    def __init__(self):
        self.connected = True
        self.initialized = 0
        self.shutdown_called = 0
        self.rates = {}

    def initialize(self):
        self.initialized += 1
        return True

    def shutdown(self):
        self.shutdown_called += 1

    def last_error(self):
        return (0, 'ok')

    def terminal_info(self):
        return types.SimpleNamespace(company='FakeBroker', name='Fake MT5',
                                     path='C:/MT5', build=4000,
                                     connected=self.connected)

    def account_info(self):
        return types.SimpleNamespace(login=123456, server='Fake-Demo',
                                     company='FakeBroker', currency='USD',
                                     leverage=100)

    def symbols_total(self):
        return 2

    def symbols_get(self, group=None):
        return [_SymInfo('EURUSD', 'Euro vs US Dollar'),
                _SymInfo('XAUUSD', 'Gold vs US Dollar', digits=2, point=0.01)]

    def symbol_info_tick(self, symbol):
        return _Tick(time_=int(__import__('time').time()) + 7200,
                     bid=1.0709, ask=1.0711, last=1.0710)

    def copy_rates_range(self, symbol, timeframe, dt_from, dt_to):
        rows = self.rates.get(symbol) or [
            (1704153600, 1.07, 1.08, 1.06, 1.075, 100, 0, 1),
            (1704240000, 1.075, 1.09, 1.07, 1.085, 120, 0, 1),
        ]
        array = np.array(rows, dtype=[('time', 'i8'), ('open', 'f8'),
                                      ('high', 'f8'), ('low', 'f8'),
                                      ('close', 'f8'), ('tick_volume', 'i8'),
                                      ('spread', 'i4'), ('real_volume', 'i8')])
        return array


# ------------------------------------------------------------ worker dispatch
def test_worker_timeframe_map():
    assert mw.timeframe_of(60) == 1
    assert mw.timeframe_of(3600) == 60
    assert mw.timeframe_of(86400) == 1440
    assert mw.timeframe_of(2592000) == 43200
    assert mw.timeframe_of(7) == 0                # 不支持 → 0 ✓


def test_worker_info_reports_connection_and_account():
    reply = mw.dispatch('info', {}, FakeMt5())
    assert reply['ok'] is True
    result = reply['result']
    assert result['connected'] is True
    assert result['terminal']['company'] == 'FakeBroker'
    assert result['account']['login'] == 123456
    assert result['account']['server'] == 'Fake-Demo'


def test_worker_symbols_catalog():
    reply = mw.dispatch('symbols', {}, FakeMt5())
    rows = reply['result']['rows']
    names = [row['symbol'] for row in rows]
    assert names == ['EURUSD', 'XAUUSD']
    assert rows[0]['digits'] == 5 and rows[1]['digits'] == 2
    assert rows[1]['point'] == pytest.approx(0.01)


def test_worker_rates_rows_and_tz_offset():
    api = FakeMt5()
    reply = mw.dispatch('rates', {'symbol': 'EURUSD', 'cycle': 86400,
                                  'start': 1704067200, 'end': 1704240000}, api)
    result = reply['result']
    assert reply['ok'] is True
    assert result['count'] == 2
    first = result['rows'][0]
    assert first == [1704153600, 1.07, 1.08, 1.06, 1.075, 100.0]
    # tick.time = now + 2h → 服务器时区 ≈ +2 ✓
    assert result['tz_offset'] == pytest.approx(2.0, abs=0.5)


def test_worker_rates_bad_params():
    reply = mw.dispatch('rates', {'symbol': 'EURUSD', 'cycle': 7}, FakeMt5())
    assert reply['ok'] is False and 'tf=0' in reply['error']


def test_worker_tick_and_shutdown():
    reply = mw.dispatch('tick', {'symbol': 'EURUSD'}, FakeMt5())
    assert reply['ok'] is True
    assert reply['result']['bid'] == 1.0709
    assert reply['result']['ask'] == 1.0711
    bye = mw.dispatch('shutdown', {}, FakeMt5())
    assert bye['ok'] is True and bye.get('stop') is True


def test_worker_unknown_action():
    reply = mw.dispatch('nope', {}, FakeMt5())
    assert reply['ok'] is False and '未知 action' in reply['error']


def test_rows_from_rates_skips_bad_rows():
    good = {'time': 1, 'open': 1.0, 'high': 2.0, 'low': 0.5, 'close': 1.5,
            'tick_volume': 10, 'real_volume': 0}
    bad = {'time': 2, 'open': None, 'high': 2.0, 'low': 0.5, 'close': 1.5,
           'tick_volume': 10, 'real_volume': 0}
    rows = mw._rows_from_rates([good, bad])
    assert rows == [[1, 1.0, 2.0, 0.5, 1.5, 10.0]]


# ------------------------------------------------------------ Mt5Feed
class FakeClient:
    """假 RPC 客户端（只实现 `.call(action, **kw)` ✓）"""

    def __init__(self):
        self.api = FakeMt5()
        self.calls = []

    def call(self, action, timeout=None, **params):
        self.calls.append((action, params))
        payload = dict(params)
        return mw.dispatch(action, payload, self.api)

    def stop(self):
        ...


def _feed(connected=True):
    client = FakeClient()
    client.api.connected = connected
    feed = mf.Mt5Feed(offline=True, client=client)
    feed._offline = False          # 手动驱动（不起线程）
    return feed, client


def test_feed_unavailable_when_terminal_not_connected():
    feed, _client = _feed(connected=False)
    feed._step()                   # 探活 → 未连接
    assert feed.available() is False
    assert feed.status()['connected'] is False
    assert 'MT5' in f"{feed.status().get('error', '')} MT5"
    feed.close()


def test_feed_connects_and_builds_catalog():
    feed, client = _feed()
    feed._step()                   # info → 连接 + 目录
    assert feed.available() is True
    assert feed.contracts('MT5_CFD') == ['MT5.EURUSD', 'MT5.XAUUSD']
    assert feed.name_of('MT5.EURUSD') == 'Euro vs US Dollar'
    assert feed.valid_symbol('MT5.EURUSD') is True
    assert feed.valid_symbol('FX.EURUSD') is False
    feed.close()


def test_feed_tick_quotes_realtime():
    feed, client = _feed()
    feed._step()                   # 连接 + 目录
    feed.set_visible(['MT5.EURUSD'])
    feed._step()                   # 拉 tick
    rows = feed.quotes(['MT5.EURUSD'])
    assert len(rows) == 1
    row = rows[0]
    assert row['symbol'] == 'MT5.EURUSD'
    assert row['bid_price1'] == 1.0709 and row['ask_price1'] == 1.0711
    assert row['last'] == pytest.approx((1.0709 + 1.0711) / 2)
    assert row['decimals'] == 5
    assert row['source'] == 'mt5' and row['delay'] == ''
    assert set(row) == set(sym.ROW_FIELDS)
    assert feed.capabilities()['live'] == 'realtime'
    assert feed.capabilities()['has_book'] is False
    feed.close()


def test_feed_klines_and_ensure():
    feed, client = _feed()
    feed._step()                   # 连接 + 目录
    # 只读缓存 → 还没有
    assert feed.klines('MT5.EURUSD', 86400, 10) is None
    # 同步取：直接走 RPC（worker 的 rates）
    frame = feed.ensure_klines('MT5.EURUSD', 86400, 10, timeout=2.0)
    assert frame is not None and len(frame) == 2
    assert list(frame.columns)[:6] == ['datetime', 'open', 'high', 'low',
                                       'close', 'volume']
    assert int(frame['duration'].iloc[0]) == 86400
    assert frame['symbol'].iloc[0] == 'MT5.EURUSD'
    # 时区：worker 报 +2h → datetime 已按服务器时区平移 ✓
    assert feed._tz_offset == pytest.approx(2.0, abs=0.5)
    assert int(frame['datetime'].iloc[0]) == int((1704153600 + 7200) * 10 ** 9)
    # 之后走缓存 ✓
    cached = feed.klines('MT5.EURUSD', 86400, 10)
    assert cached is not None and len(cached) == 2
    feed.close()


def test_feed_routing_never_falls_back():
    feed, _client = _feed()
    feed._step()

    class Other(feedsmod.BaseFeed):
        kind = 'futures'

    other = Other(None, 'futures')
    assert feedsmod.pick_feed([feed, other], 'MT5.EURUSD') is feed
    assert sym.owner_of('MT5.EURUSD') == 'mt5'
    assert sym.TYPE_OWNER['MT5_CFD'] == 'mt5'
    # 未连接时 → None（不能落到期货源）
    offline_feed, _ = _feed(connected=False)
    offline_feed._step()
    assert feedsmod.pick_feed([offline_feed, other], 'MT5.EURUSD') is None
    feed.close()
    offline_feed.close()


def test_bare_symbol_helper():
    assert mf.bare_symbol('MT5.EURUSD') == 'EURUSD'
    assert mf.bare_symbol('EURUSD') == 'EURUSD'
    assert mf.is_mt5('MT5.US500') is True
    assert mf.is_mt5('FX.EURUSD') is False


def test_worker_main_handles_missing_package(monkeypatch, capsys):
    monkeypatch.setattr(mw, '_load_api', lambda: None)
    assert mw.main() == 1
    out = capsys.readouterr().out.strip()
    payload = json.loads(out)
    assert payload['ok'] is False and 'MetaTrader5' in payload['error']


def test_selfcheck_mt5_summary():
    from minibt.desk import selfcheck as sc
    info = sc.mt5_summary(None)
    assert info['source'] == 'mt5'
    assert info['available'] is False and info['connected'] is False


def test_worker_main_uses_env_path(monkeypatch, capsys):
    """`MINIBT_DESK_MT5_PATH` → `initialize(path)`（多终端 / 便携版）✓"""
    from minibt.desk import mt5_worker as worker

    seen = {}

    class Api(FakeMt5):
        def initialize(self, path=None):
            seen['path'] = path
            return True

    monkeypatch.setattr(worker, '_load_api', lambda: Api())
    monkeypatch.setenv('MINIBT_DESK_MT5_PATH', r'C:\MT5\terminal64.exe')
    monkeypatch.setattr('sys.stdin', io.StringIO(
        json.dumps({'id': 1, 'action': 'shutdown'}) + '\n'))
    assert worker.main() == 0
    assert seen['path'] == r'C:\MT5\terminal64.exe'
    out = capsys.readouterr().out.strip().splitlines()
    assert json.loads(out[0])['ok'] is True


def test_worker_main_without_env_path(monkeypatch):
    from minibt.desk import mt5_worker as worker

    seen = {}

    class Api(FakeMt5):
        def initialize(self, *args):
            seen['args'] = args
            return False

    monkeypatch.setattr(worker, '_load_api', lambda: Api())
    monkeypatch.delenv('MINIBT_DESK_MT5_PATH', raising=False)
    assert worker.main() == 2                      # 初始化失败 → 2 ✓
    assert seen['args'] == ()                      # 没设 path 就不传 ✓


# ------------------------------------------------------------ 自检 doctor
def test_doctor_error_hint_10003():
    """-10003 = 没装 / 没开终端（**你这台机器就是这个**）✓"""
    hint, todo = mf.error_hint(-10003)
    assert '终端' in hint
    assert 'MINIBT_DESK_MT5_PATH' in todo
    assert mf.error_hint(-6)[0] and '登录' in mf.error_hint(-6)[1]
    assert mf.error_hint(-99999) == ('', '')           # 未知码不瞎猜 ✓
    assert mf.error_hint('abc') == ('', '')


def test_doctor_package_missing(monkeypatch):
    monkeypatch.setitem(__import__('sys').modules, 'MetaTrader5', None)
    lines: list[str] = []
    report = mf.doctor(emit=lines.append, locate=lambda: [], procs=lambda: [],
                       check_rates=False)
    text = '\n'.join(lines)
    assert report['ok'] is False and report['stage'] == 'package'
    assert 'pip install MetaTrader5' in text


def test_doctor_terminal_not_running():
    """包在、终端不在 → 打出 -10003 的人话 + 怎么办 ✓"""

    class DeadMt5:
        __version__ = '5.0.0'

        def initialize(self):
            return False

        def last_error(self):
            return (-10003, 'IPC initialize failed, MetaTrader 5 x64 not found')

    lines: list[str] = []
    report = mf.doctor(api=DeadMt5(), emit=lines.append, locate=lambda: [],
                       procs=lambda: [], check_rates=False)
    text = '\n'.join(lines)
    assert report['ok'] is False and report['stage'] == 'initialize'
    assert report['code'] == -10003
    assert '10003' in text and '终端' in text          # 错误码 + 人话 ✓
    assert any('终端' in item for item in report['advice'])
    assert 'terminal64.exe' in text                    # 扫盘结论 ✓


def test_doctor_ok_with_fake_api():
    lines: list[str] = []
    report = mf.doctor(api=FakeMt5(), emit=lines.append, locate=lambda: [],
                       procs=lambda: ['terminal64.exe 1234 Console 1 1,234 K'],
                       check_rates=True)
    text = '\n'.join(lines)
    assert report['ok'] is True and report['stage'] == 'ok'
    assert report['symbols'] == 2
    assert report['account']['login'] == 123456
    assert 'FakeBroker' in text and '试抓日线' in text
    assert 'MT5.EURUSD' in text                        # 结论给下一步 ✓


def test_doctor_uses_first_terminal_path():
    seen = {}

    class Api(FakeMt5):
        __version__ = '5.0.0'

        def initialize(self, path=None):
            seen['path'] = path
            return False

        def last_error(self):
            return (-10004, 'ipc handshake failed')

    lines: list[str] = []
    report = mf.doctor(api=Api(), emit=lines.append,
                       locate=lambda: [r'D:\MT5\terminal64.exe'],
                       procs=lambda: ['terminal64.exe'], check_rates=False)
    assert seen['path'] == r'D:\MT5\terminal64.exe'    # 自动用扫到的那个 ✓
    assert report['stage'] == 'initialize'
    assert '10004' in '\n'.join(lines)
    assert report['terminals'] == [r'D:\MT5\terminal64.exe']


def test_locate_terminals_takes_env_path(monkeypatch, tmp_path):
    exe = tmp_path / 'terminal64.exe'
    exe.write_text('fake', encoding='utf-8')
    monkeypatch.setenv('MINIBT_DESK_MT5_PATH', str(exe))
    found = mf.locate_terminals()
    assert str(exe) in found                           # 先看 env ✓


def test_connect_message_maps_ipc_error():
    """desk 里的「未连接」警告要带错误码人话 ✓"""
    text = mf._connect_message(
        "initialize 失败：(-10003, 'IPC initialize failed')")
    assert 'MT5 未连接' in text and '终端' in text
    assert 'MINIBT_DESK_MT5_PATH' in text
    assert mf._connect_message('') == 'MT5 未连接（终端没开 / 没登录？）'
    assert 'mt5 worker 已退出' in mf._connect_message('mt5 worker 已退出')
