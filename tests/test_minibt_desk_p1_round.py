"""P1 主线程减负（2026-12-29 第 39 轮）：行为测试 ✓

1. 预警每拍预算 + 游标轮转（生产限制单拍耗时，不丢预警）。
2. 画线事件统计按帧签名缓存；公式上下文同一拍复用。
3. 本地只读叠加在数据切换 / 重采样后自动按新 frame 重算（不跑 next）。
"""
from __future__ import annotations

import time

import pytest

pd = pytest.importorskip('pandas')


def _frame(rows=8, last_close=100.0):
    close = [100.0 + index for index in range(rows)]
    if rows:
        close[-1] = float(last_close)
    now_ns = int(time.time() * 1_000_000_000)
    start = now_ns - rows * 60 * 1_000_000_000
    return pd.DataFrame({
        'datetime': [start + index * 60 * 1_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 1 for value in close],
        'low': [value - 1 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': 'l2609_60', 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 5.0,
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
    path = tmp_path / 'ov.py'
    path.write_text('\n'.join([
        'from minibt import Strategy',
        '',
        'class ov(Strategy):',
        '    params = dict(length=3)',
        '    next_calls = 0',
        '    def __init__(self):',
        "        self.ma = self.kline.close.rolling(3).mean(lines=['ma'])",
        '    def next(self):',
        '        ov.next_calls += 1',
        "        raise RuntimeError('只读叠加不应运行 next')",
    ]), encoding='utf-8')
    try:
        from minibt.desk import personal as _pi
        _pi.reload_path(str(path))
    except Exception:                                            # noqa: BLE001
        ...
    return str(path)


def test_check_alerts_budget_rotates_without_dropping(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setenv('MINIBT_DESK_ALERT_BUDGET', '0.001')
    from minibt.desk import alert_liveness
    monkeypatch.setattr(alert_liveness, 'alert_live_gate',
                        lambda *a, **k: {'allow': True, 'bar_key': 'b1'})
    desk.alerts = [
        {'id': index + 1, 'symbol': f'S{index}', 'price': 105.0,
         'cross': '上穿', 'action': 'none', 'fired': False,
         'paused': False, 'repeat': False, 'prev': 100.0,
         'page': '', 'account': '', 'kind': 'price'}
        for index in range(3)
    ]
    desk._alert_symbol_info = lambda alert: {'_kline_time': 1}
    desk._alert_last_price = lambda symbol, alert: (
        time.sleep(0.02), 100.0)[1]
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda *a, **k: None
    desk._alert_pref_bool = lambda *a, **k: False
    desk.is_replaying = lambda symbol: False
    desk.decimals_of = lambda symbol, default=2: 2
    desk._alert_account_label = lambda *a, **k: ''
    desk.ops_view = lambda: None
    monkeypatch.setattr('minibt.desk.notify.notify_price_alert',
                        lambda *a, **k: None)

    desk.check_alerts()
    assert desk._alert_cursor == 1
    desk.check_alerts()
    assert desk._alert_cursor == 2
    desk.check_alerts()
    assert desk._alert_cursor == 0
    desk.close()


def test_drawing_stats_cached_and_formula_context_tick_cache(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    from minibt.desk import drawing_alerts
    calls = []

    def fake_stats(row, bars):
        calls.append(1)
        return {'touchCount': 1, 'breakoutCount': 1, 'summary': 'ok'}

    monkeypatch.setattr(drawing_alerts, 'event_stats', fake_stats)
    alert = {'drawing_key': 'k', 'drawing_id': 'd1'}
    bars = [{'time': 1, 'close': 100.0}, {'time': 2, 'close': 101.0}]
    row = {'id': 'd1', 'type': 'horizontal_line', 'price': 100.0}
    first = desk._alert_drawing_stats_cached(alert, row, bars)
    second = desk._alert_drawing_stats_cached(alert, row, bars)
    assert first == second and len(calls) == 1

    frame = _frame()
    series_calls = []

    def fake_series(symbol, cycle):
        series_calls.append((symbol, cycle))
        return frame

    monkeypatch.setattr(desk, '_alert_series_frame', fake_series)
    desk._alert_formula_tick_cache = {}
    ctx1 = desk._alert_formula_context(
        {'symbol': 'l2609_60', 'cycle': 60, 'page': '', 'account': ''})
    ctx2 = desk._alert_formula_context(
        {'symbol': 'l2609_60', 'cycle': 60, 'page': '', 'account': ''})
    assert ctx1 == ctx2 and len(series_calls) == 1
    desk._alert_formula_tick_cache = None
    desk.close()


def test_local_overlay_recomputes_after_frame_change(
        tmp_path, monkeypatch):
    from minibt.desk import personal

    desk = _desk(tmp_path, monkeypatch)
    path = _strategy_file(tmp_path)
    personal.add_directory(str(tmp_path), kind='strategy')
    frame = _frame(rows=8, last_close=107.0)

    class Store:
        def frame(self, name, **kwargs):
            return frame

    monkeypatch.setattr(desk, 'local_store', lambda: Store())
    desk._on_local_cells({'page': 'local:1', 'cells': ['l2609_60']})
    monkeypatch.setattr(desk, '_local_frames_for_strategy',
                        lambda name, cell=0: [(name, frame)])
    desk._on_local_add_overlay({
        'path': path, 'symbol': 'l2609_60', 'cell': 0,
        'local': True, 'page': 'local:1',
    })
    records = desk._local_overlays.get('local:1') or []
    assert records and records[0]['name'] == 'ov'
    before = records[0]['groups']['l2609_60'][0]['data'][-1][1]

    new_frame = _frame(rows=8, last_close=200.0)
    frame = new_frame
    desk._refresh_local_overlays('local:1')
    records = desk._local_overlays.get('local:1') or []
    after = records[0]['groups']['l2609_60'][0]['data'][-1][1]
    assert after != before
    # 只读叠加仍然绝不运行 next ✓
    import sys
    mod = sys.modules.get('ov')
    cls = getattr(mod, 'ov', None) if mod is not None else None
    if cls is not None:
        assert cls.next_calls == 0
    desk.close()
