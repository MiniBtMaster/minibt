"""第 40 轮 P2：非规范页叠加 / spark 缓存 / 重采样叠加 / VP 价格缓存 ✓"""
from __future__ import annotations

import time

import pytest

pd = pytest.importorskip('pandas')


def _frame(rows=60, last_close=None, symbol='DCE.pp2701'):
    close = [100.0 + index * 0.2 for index in range(rows)]
    if last_close is not None:
        close[-1] = float(last_close)
    now_ns = int(time.time() * 1_000_000_000)
    start = now_ns - rows * 60 * 1_000_000_000
    return pd.DataFrame({
        'datetime': [start + index * 60 * 1_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': symbol, 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 10.0,
    })


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, personal, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'cfg.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _strategy_file(tmp_path):
    path = tmp_path / 'ov40.py'
    path.write_text('\n'.join([
        'from minibt import Strategy',
        '',
        'class ov40(Strategy):',
        '    params = {}',
        '    next_calls = 0',
        '    def __init__(self):',
        "        self.ma = self.kline.close.rolling(3).mean(lines=['ma'])",
        '    def next(self):',
        '        ov40.next_calls += 1',
        "        raise RuntimeError('overlay must not run next')",
    ]), encoding='utf-8')
    try:
        from minibt.desk import personal as _pi
        _pi.reload_path(str(path))
    except Exception:                                            # noqa: BLE001
        ...
    return str(path)


class _Feed:
    kind = 'futures'
    channel = 'futures'
    api = None

    def __init__(self, frame=None):
        self.frame = frame
        self.klines_calls = 0

    def available(self):
        return True

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def klines(self, symbol, cycle, length=500):
        self.klines_calls += 1
        if self.frame is None:
            raise AssertionError('不该在缓存命中时调用 klines')
        return self.frame


def test_realtime_overlay_refreshes_on_non_canonical_page(
        tmp_path, monkeypatch):
    from minibt.desk import personal

    desk = _desk(tmp_path, monkeypatch)
    path = _strategy_file(tmp_path)
    personal.add_directory(str(tmp_path), kind='strategy')
    frame = _frame()
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    tab = 'DCE.pp2701'
    desk.tabs[tab] = {'cycle': 60, 'indicators': [], 'feed': feed}
    page = f'chart:{tab}~2'
    desk._on_realtime_add_overlay({
        'path': path, 'symbol': tab, 'page': page, 'local': False,
    })
    records = desk._realtime_overlays.get(page) or []
    assert len(records) == 1
    initial = records[0]['groups'][tab][0]['data'][-1][1]

    newer = _frame(last_close=130.0)
    info = desk._page_info(page, tab)
    desk._update_realtime_overlays(tab, info, newer, main_symbol=tab)
    deadline = time.monotonic() + 5.0
    changed = False
    while time.monotonic() < deadline:
        desk._drain_overlay_results()
        records = desk._realtime_overlays.get(page) or []
        data = (records[0]['groups'][tab][0].get('data') or []) if records else []
        if data and float(data[-1][1]) != float(initial):
            changed = True
            break
        time.sleep(0.02)
    assert changed
    payload = desk.indicator_payload(tab, frame=newer, page=page)
    assert [item['name'] for item in payload['overlays']] == ['ov40']
    cell_payload = desk._cell_indicator_payload(
        tab, desk._page_info(page, tab), 1, tab, [], frame=newer, page=page)
    assert [item['name'] for item in cell_payload['overlays']] == ['ov40']
    desk.close()


def test_spark_periodic_stock_skips_network_and_futures_uses_cache(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    calls = []

    class StockApi:
        _frames = {}

        def history_bars(self, *args, **kwargs):
            calls.append(args)
            raise AssertionError('周期 spark 不应拉股票历史日线')

    class StockFeed(_Feed):
        kind = 'stocks'
        channel = 'stocks'

        def __init__(self):
            super().__init__(None)
            self.api = StockApi()

        def name_of(self, symbol):
            return symbol

    stock = StockFeed()
    desk.stocks = stock
    desk.feeds = [stock]
    desk.offline = False
    desk.visible = ['US.AAPL']
    desk._spark_at = 0.0
    desk._name_queue = []
    monkeypatch.setattr(desk, 'current_feed', lambda: stock)
    desk._refresh_sparks()
    assert calls == []

    # 已打开图表缓存的期货 spark 直接复用缓存帧，不再碰 feed.klines ✓
    frame = _frame(symbol='SHFE.ag2612')
    fut = _Feed(None)
    desk.feeds = [fut]
    desk.tabs['SHFE.ag2612'] = {
        'cycle': 60, '_last_frame': ('SHFE.ag2612', 60, frame),
    }
    desk._spark.pop('SHFE.ag2612', None)
    desk._spark_ts.pop('SHFE.ag2612', None)
    values = desk.spark_values('SHFE.ag2612', 40)
    assert values and fut.klines_calls == 0
    desk.close()


def test_local_overlay_uses_resampled_frame_on_add(
        tmp_path, monkeypatch):
    from minibt.desk import personal

    desk = _desk(tmp_path, monkeypatch)
    path = _strategy_file(tmp_path)
    personal.add_directory(str(tmp_path), kind='strategy')
    base = _frame(rows=8, last_close=107.0, symbol='l2609_60')
    resampled = _frame(rows=8, last_close=200.0, symbol='l2609_60')

    class Store:
        def frame(self, name, **kwargs):
            return base

    monkeypatch.setattr(desk, 'local_store', lambda: Store())
    desk._on_local_cells({'page': 'local:1', 'cells': ['l2609_60']})
    desk._local_resampled_frames[('local:1', 0)] = {
        'name': 'l2609_60', 'base_cycle': 60, 'cycle': 300,
        'frame': resampled,
    }
    desk._on_local_add_overlay({
        'path': path, 'symbol': 'l2609_60', 'cell': 0,
        'local': True, 'page': 'local:1',
    })
    records = desk._local_overlays.get('local:1') or []
    assert records
    last = records[0]['groups']['l2609_60'][0]['data'][-1][1]
    assert last > 120.0             # 用的是重采样 frame（末值 200），不是原始 107
    desk.close()


def test_volume_profile_price_cached(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    from minibt.desk import drawing_alerts, drawings
    calls = []

    def fake_level(row, bars, level):
        calls.append(level)
        return 123.45

    monkeypatch.setattr(drawing_alerts, 'volume_profile_level', fake_level)
    monkeypatch.setattr(drawings, 'get',
                        lambda key: [{'id': 'd1', 'type': 'VolumeProfile'}])
    monkeypatch.setattr(desk, '_alert_drawing_bars',
                        lambda alert: [{'time': 1, 'close': 100.0}])
    alert = {'drawing_key': 'k', 'drawing_id': 'd1',
             'drawing_level': 'poc'}
    assert desk._alert_drawing_price(alert) == 123.45
    assert desk._alert_drawing_price(alert) == 123.45
    assert len(calls) == 1
    desk.close()
