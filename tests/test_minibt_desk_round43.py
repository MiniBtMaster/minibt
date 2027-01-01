"""第 43 轮：画线预警 K 线转换缓存 ✓"""
from __future__ import annotations

import time

import pytest

pd = pytest.importorskip('pandas')


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _frame(rows=20):
    now_ns = int(time.time() * 1_000_000_000)
    start = now_ns - rows * 60 * 1_000_000_000
    close = [100.0 + i for i in range(rows)]
    return pd.DataFrame({
        'datetime': [start + i * 60 * 1_000_000_000 for i in range(rows)],
        'open': close, 'high': [v + 1 for v in close],
        'low': [v - 1 for v in close], 'close': close,
        'volume': [10.0] * rows,
    })


def test_drawing_bars_conversion_cached_per_frame(tmp_path, monkeypatch):
    from minibt.desk import protocol

    desk = _desk(tmp_path, monkeypatch)
    frame1 = _frame()
    tab = 'SHFE.ag2612'
    desk.tabs[tab] = {
        'cycle': 60, '_last_frame': (tab, 60, frame1),
    }
    calls = []
    original = protocol.bars_from_frame

    def counting(frame, *args, **kwargs):
        calls.append(1)
        return original(frame, *args, **kwargs)

    monkeypatch.setattr(protocol, 'bars_from_frame', counting)
    alert = {'symbol': tab, 'page': '', 'cell': 0}
    first = desk._alert_drawing_bars(alert)
    second = desk._alert_drawing_bars(alert)
    assert first == second and len(first) == len(frame1)
    assert len(calls) == 1

    # 新 frame 到达 → 缓存按帧身份失效并重新转换 ✓
    frame2 = _frame(21)
    desk.tabs[tab]['_last_frame'] = (tab, 60, frame2)
    third = desk._alert_drawing_bars(alert)
    assert len(third) == len(frame2)
    assert len(calls) == 2
    desk.close()
