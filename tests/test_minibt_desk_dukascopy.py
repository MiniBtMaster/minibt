# -*- coding: utf-8 -*-
"""Dukascopy 历史（`.bi5` 解码 + 逐笔聚合）测试 —— **全离线** ✓

本机实测 HTTPS 503/403/TLS 超时 → 真网络路径只能报错（这里也测了 friendly 文案）。
"""
from __future__ import annotations

import datetime as dt
import lzma
import struct

import pytest

from minibt.desk import dukascopy as dk


def _make_bi5(records, compress=True) -> bytes:
    """合成 `.bi5`：20 字节/条 `>3i2f` (ms, ask, bid, askvol, bidvol) ✓"""
    payload = b''.join(
        struct.pack(dk.TICK_FMT, int(ms), int(ask), int(bid),
                    float(ask_vol), float(bid_vol))
        for ms, ask, bid, ask_vol, bid_vol in records)
    return lzma.compress(payload) if compress else payload


def test_hour_url_uses_zero_based_month():
    moment = dt.datetime(2024, 1, 2, 3, 0)
    url = dk.hour_url('eurusd', moment)
    assert '/datafeed/EURUSD/2024/00/02/03h_ticks.bi5' in url
    # 12 月 → 11
    assert '/2024/11/31/23h_ticks.bi5' in dk.hour_url('XAUUSD',
                                                      dt.datetime(2024, 12, 31, 23))


def test_decode_ticks_prices_scaled():
    raw = _make_bi5([
        (0, 1_07094, 1_07084, 1.5, 2.5),        # ms=0，点=5 位
        (1500, 1_07100, 1_07090, 0.5, 1.5),      # ms=1500
    ])
    ticks = dk.decode_ticks(raw, digits=5, hour_start=1_700_000_000.0)
    assert len(ticks) == 2
    ts, ask, bid, ask_vol, bid_vol = ticks[0]
    assert ts == pytest.approx(1_700_000_000.0)
    assert ask == pytest.approx(1.07094)
    assert bid == pytest.approx(1.07084)
    assert ask_vol == pytest.approx(1.5) and bid_vol == pytest.approx(2.5)
    assert ticks[1][0] == pytest.approx(1_700_000_001.5)


def test_decode_ticks_uncompressed_and_empty():
    assert dk.decode_ticks(b'') == []
    assert dk.decode_ticks(None) == []
    plain = _make_bi5([(0, 1_10000, 1_09900, 1, 1)], compress=False)
    ticks = dk.decode_ticks(plain, digits=5)
    assert len(ticks) == 1 and ticks[0][1] == pytest.approx(1.1)


def test_decode_ticks_digits_3_for_jpy():
    raw = _make_bi5([(0, 161866, 161864, 1, 1)])
    ticks = dk.decode_ticks(raw, digits=dk.digits_of('USDJPY'))
    assert ticks[0][1] == pytest.approx(161.866)


def test_bars_from_ticks_aggregates_mid_price():
    ticks = [
        (60.0, 1.2, 1.0, 1.0, 1.0),
        (90.0, 1.4, 1.2, 2.0, 2.0),
        (130.0, 1.1, 0.9, 0.5, 0.5),
    ]
    bars = dk.bars_from_ticks(ticks, 60, symbol='EURUSD')
    assert len(bars) == 2
    first = bars[0]
    assert first[0] == 60.0
    assert first[1] == pytest.approx(1.1)      # open = 首笔中间价
    assert first[2] == pytest.approx(1.3)      # high
    assert first[3] == pytest.approx(1.1)      # low
    assert first[4] == pytest.approx(1.3)      # close
    assert first[5] == pytest.approx(6.0)      # 量 = askvol+bidvol 累加


def test_enabled_is_off_by_default(monkeypatch):
    monkeypatch.delenv('MINIBT_DESK_DUKA', raising=False)
    assert dk.enabled() is False
    monkeypatch.setenv('MINIBT_DESK_DUKA', '1')
    assert dk.enabled() is True


def test_status_and_digits():
    info = dk.status()
    assert info['source'] == 'dukascopy'
    assert 'EURUSD' in info['instruments'] and 'XAUUSD' in info['instruments']
    assert dk.digits_of('EURUSD') == 5 and dk.digits_of('USDJPY') == 3
    assert dk.digits_of('NOPE') == 5          # 默认 5 位 ✓


def test_fetch_hour_503_gives_human_error(monkeypatch):
    """503 → 人话异常（提示配代理），不是裸 URLError ✓"""

    class FakeOpener:
        def open(self, *args, **kwargs):
            import urllib.error

            raise urllib.error.HTTPError('u', 503, 'Service Unavailable',
                                         None, None)

    def fake_build(*args, **kwargs):
        return FakeOpener()

    import urllib.request as _u

    monkeypatch.setattr(_u, 'build_opener', fake_build)
    with pytest.raises(RuntimeError) as caught:
        dk.fetch_hour('EURUSD', dt.datetime(2024, 1, 2, 3))
    assert '503' in str(caught.value) and '代理' in str(caught.value)


def test_klines_raises_when_all_hours_fail(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError('Dukascopy 503（CDN 无后端 / 地区限制）')

    monkeypatch.setattr(dk, 'fetch_hour', boom)
    with pytest.raises(RuntimeError):
        dk.klines('EURUSD', 60, hours=2)


def test_klines_aggregates_fake_hours(monkeypatch):
    calls = []

    def fake_hour(instrument, moment, **kwargs):
        calls.append((instrument, moment.hour))
        base = moment.replace(tzinfo=None).timestamp()
        return [(base, 1.2, 1.0, 1.0, 1.0), (base + 30, 1.4, 1.2, 1.0, 1.0)]

    monkeypatch.setattr(dk, 'fetch_hour', fake_hour)
    bars = dk.klines('EURUSD', 60, hours=2, end=dt.datetime(2024, 1, 2, 3))
    assert len(calls) == 2                   # 逐小时抓 ✓
    assert len(bars) == 2                    # 每小时 1 根 1m bar
    assert bars[0][0] < bars[1][0]           # 时间升序 ✓


def test_fx_feed_dukascopy_hook(monkeypatch):
    """`FxFeed`：Dukascopy 开着 → 先用它；没开 → 退回 Yahoo（history）✓"""
    from minibt.desk import fx_feed as fx

    feed = fx.FxFeed(offline=True)
    monkeypatch.setenv('MINIBT_DESK_DUKA', '1')
    monkeypatch.setattr(fx.FxFeed, '_history_symbol', lambda self, s: '')

    def fake_klines(instrument, cycle, hours=24, **kwargs):
        return [[1704153600, 1.0, 1.1, 0.9, 1.05, 10.0]]

    monkeypatch.setattr(dk, 'klines', fake_klines)
    frame = feed.klines('FX.EURUSD', 86400, 10)
    assert frame is not None and len(frame) == 1
    assert int(frame['datetime'].iloc[0]) == 1704153600 * 10 ** 9

    # 关掉 → 走 history（这里是 None）
    monkeypatch.delenv('MINIBT_DESK_DUKA', raising=False)
    assert feed.klines('FX.EURUSD', 86400, 10) is None
    feed.close()


def test_selfcheck_dukascopy_summary():
    from minibt.desk import selfcheck as sc
    info = sc.dukascopy_summary()
    assert info['ok'] is True and info['source'] == 'dukascopy'
    assert 'enabled' in info


def test_cli_main_ok(monkeypatch, capsys):
    """`python -m minibt.desk.dukascopy` 探活 CLI ✓"""
    from minibt.desk import dukascopy as dk

    monkeypatch.setattr(dk, 'fetch_hour',
                        lambda instrument, moment, timeout=15.0: [
                            (1.0, 1.1, 1.0, 1.0, 1.0)])
    assert dk._main([]) == 0
    out = capsys.readouterr().out
    assert 'dukascopy' in out and 'OK tick=1' in out


def test_cli_main_reports_failure(monkeypatch, capsys):
    from minibt.desk import dukascopy as dk

    def boom(*args, **kwargs):
        raise RuntimeError('Dukascopy 503（CDN 无后端 / 地区限制）')

    monkeypatch.setattr(dk, 'fetch_hour', boom)
    assert dk._main([]) == 2
    out = capsys.readouterr().out
    assert '503' in out and 'MINIBT_DESK_GLOBAL_PROXY' in out
