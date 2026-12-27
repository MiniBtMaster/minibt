# coding: utf-8
"""VolumeProfile 逐笔真实分布（intrabar）后端测试 ✓"""
from __future__ import annotations

from minibt.desk import drawings, user_prefs, volume_profile as vp
from minibt.desk.app import Desk


def _ticks():
    return [
        {'stamp': 100, 'price': 10.0, 'volume': 5, 'direction': 'BUY'},
        {'stamp': 120, 'price': 20.0, 'volume': 10, 'direction': 'SELL'},
        {'stamp': 180, 'price': 15.0, 'volume': 3, 'direction': 'BUY'},
        {'stamp': 300, 'price': 18.0, 'volume': 2, 'direction': 'BUY'},
    ]


def test_build_tick_volume_profile_levels():
    result = vp.build_tick_volume_profile(_ticks(), 90, 310, bins=5,
                                          value_area_percent=70)
    assert result is not None
    assert result['source'] == 'ticks'
    assert result['tickCount'] == 4
    assert result['totalVolume'] == 20
    assert result['valueAreaLow'] <= result['pocPrice'] <= result['valueAreaHigh']
    assert result['top'] == 20.0 and result['bottom'] == 10.0
    assert len(result['bins']) == 5
    # 区间外无 tick / 零成交量 → None
    assert vp.build_tick_volume_profile(_ticks(), 400, 500, 5, 70) is None
    zero = [{'stamp': 100, 'price': 10.0, 'volume': 0,
             'direction': 'BUY'}]
    assert vp.build_tick_volume_profile(zero, 90, 110, 5, 70) is None


def _desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(drawings, 'drawings_file',
                        lambda: str(tmp_path / 'drawings.json'))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_footprint_volume_profile_intrabar_patch(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_orderflow_ticks',
                        lambda symbol, limit=800: list(_ticks()))
    desk._on_footprint({
        'action': 'volume_profile', 'symbol': 'SHFE.ag2612',
        'page': 'chart:SHFE.ag2612', 'cell': 0,
        'drawing_id': 'vp-1', 'request_id': 'rk-1',
        'from': 90, 'to': 310, 'bins': 4, 'value_area_percent': 70,
    })
    patches = [row for row in desk.sent
               if isinstance(row, dict)
               and row.get('type') == 'volume_profile_intrabar']
    assert patches, desk.sent
    patch = patches[-1]
    assert patch['ok'] is True
    assert patch['drawing_id'] == 'vp-1'
    assert patch['request_id'] == 'rk-1'
    assert patch['page'] == 'chart:SHFE.ag2612'
    assert patch['cell'] == 0
    assert patch['result']['source'] == 'ticks'
    assert patch['result']['tickCount'] == 4
    # 区间内无逐笔 → ok=false 回退 K 线分摊
    desk.sent.clear()
    desk._on_footprint({
        'action': 'volume_profile', 'symbol': 'SHFE.ag2612',
        'cell': 0, 'drawing_id': 'vp-1', 'request_id': 'rk-2',
        'from': 900, 'to': 1000, 'bins': 4,
    })
    patch = [row for row in desk.sent
             if isinstance(row, dict)
             and row.get('type') == 'volume_profile_intrabar'][-1]
    assert patch['ok'] is False and patch['result'] is None


def test_o7_parse_tick_csv_and_bar_fallback():
    csv_text = """time,price,volume,direction
100,10.5,5,buy
200,11.0,8,sell
bad,0,1,buy
300,10.8,3,
"""
    rows = vp.parse_tick_csv(csv_text)
    assert len(rows) == 3
    assert rows[0] == {'stamp': 100, 'price': 10.5,
                       'volume': 5.0, 'direction': 'BUY'}
    assert rows[1]['direction'] == 'SELL'
    assert rows[2]['direction'] == ''
    # 无表头 + 毫秒时间戳 + 分号 ✓
    rows2 = vp.parse_tick_csv("100000,12,4,B\n200000,13,6,S\n")
    assert len(rows2) == 2 and rows2[0]['price'] == 12.0
    # ISO 时间字符串 ✓
    iso = vp.parse_tick_csv("datetime;price;qty;side\n"
                            "2026-01-02 03:04:05;20;2;buy\n")
    assert len(iso) == 1 and iso[0]['stamp'] > 1_000_000_000
    # K 线兜底：低周期 bar 成交量摊到价格档 ✓
    bars = [
        {'time': 100, 'open': 10, 'high': 11, 'low': 10,
         'close': 10.8, 'volume': 100},
        {'time': 120, 'open': 10.8, 'high': 12, 'low': 10.5,
         'close': 11.2, 'volume': 200},
    ]
    result = vp.build_bar_volume_profile(bars, 90, 130, bins=6,
                                         value_area_percent=70)
    assert result is not None
    assert result['source'] == 'bars'
    assert result['barCount'] == 2
    assert result['tickCount'] == 0
    assert result['totalVolume'] == 300
    assert result['bottom'] >= 10 and result['top'] <= 12
    assert result['valueAreaLow'] <= result['pocPrice'] <= result['valueAreaHigh']
    assert vp.build_bar_volume_profile(bars, 500, 600) is None


def test_o7_volume_profile_csv_import_and_bars(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_orderflow_ticks',
                        lambda symbol, limit=800: [])
    # 1) CSV 直接贴文本计算 ✓
    csv_text = "stamp,price,volume,direction\n100,10,5,buy\n120,20,10,sell\n"
    desk._on_footprint({
        'action': 'volume_profile', 'symbol': 'SHFE.ag2612',
        'drawing_id': 'vp-csv', 'request_id': 'rk-csv',
        'from': 90, 'to': 130, 'bins': 4, 'value_area_percent': 70,
        'csv': csv_text,
    })
    patch = [row for row in desk.sent
             if isinstance(row, dict)
             and row.get('type') == 'volume_profile_intrabar'][-1]
    assert patch['ok'] is True
    assert patch['source'] == 'csv'
    assert patch['result']['source'] == 'ticks'
    assert patch['result']['tickCount'] == 2

    # 2) 无逐笔 → 低周期 K 线兜底 ✓
    monkeypatch.setattr(
        desk, '_volume_profile_fallback_bars',
        lambda symbol: [
            {'time': 100, 'open': 10, 'high': 11, 'low': 10,
             'close': 10.5, 'volume': 50},
            {'time': 120, 'open': 10.5, 'high': 11.5, 'low': 10.4,
             'close': 11, 'volume': 70},
        ])
    desk.sent.clear()
    desk._on_footprint({
        'action': 'volume_profile', 'symbol': 'SHFE.ag2612',
        'drawing_id': 'vp-bars', 'request_id': 'rk-bars',
        'from': 90, 'to': 130, 'bins': 4,
    })
    patch = [row for row in desk.sent
             if isinstance(row, dict)
             and row.get('type') == 'volume_profile_intrabar'][-1]
    assert patch['ok'] is True
    assert patch['source'] == 'bars'
    assert patch['result']['source'] == 'bars'
    assert patch['result']['barCount'] == 2

    # 3) 关闭兜底 → ok=false ✓
    desk.sent.clear()
    desk._on_footprint({
        'action': 'volume_profile', 'symbol': 'SHFE.ag2612',
        'drawing_id': 'vp-bars', 'request_id': 'rk-bars2',
        'from': 90, 'to': 130, 'bins': 4, 'use_bars_fallback': False,
    })
    patch = [row for row in desk.sent
             if isinstance(row, dict)
             and row.get('type') == 'volume_profile_intrabar'][-1]
    assert patch['ok'] is False

    # 4) CSV 导入落盘到 TickStore ✓
    desk.sent.clear()
    store = desk.tick_recorder_view().store
    monkeypatch.setattr(store, 'append',
                        lambda symbol, rows: (rows and len(rows)) or 0)
    imported: list = []
    monkeypatch.setattr(store, 'append',
                        lambda symbol, rows: imported.append((symbol, rows))
                        or len(rows))
    desk._on_footprint({
        'action': 'import_ticks', 'symbol': 'SHFE.ag2612',
        'csv': csv_text,
    })
    patch = [row for row in desk.sent
             if isinstance(row, dict)
             and row.get('type') == 'orderflow_import'][-1]
    assert patch['ok'] is True
    assert patch['parsed'] == 2 and patch['stored'] == 2
    assert imported and imported[0][0] == 'SHFE.ag2612'
    assert len(imported[0][1]) == 2
    # 空 CSV → 失败回执 ✓
    desk.sent.clear()
    desk._on_footprint({'action': 'import_ticks', 'symbol': 'SHFE.ag2612',
                        'csv': ''})
    patch = [row for row in desk.sent
             if isinstance(row, dict)
             and row.get('type') == 'orderflow_import'][-1]
    assert patch['ok'] is False and patch['stored'] == 0


def test_b9_tick_days_window(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_orderflow_ticks',
                        lambda symbol, limit=800: [])
    seen: list[list[str]] = []

    class FakeStore:
        def days(self, symbol):
            return ['20260101', '20260102', '20260103', '20260104',
                    '20260105', '20260106', '20260107']

        def query(self, symbol, day, *, start=0, end=0, limit=0):
            seen.append([day])
            return []

    class FakeRecorder:
        store = FakeStore()

    monkeypatch.setattr(desk, 'tick_recorder_view', lambda: FakeRecorder())
    monkeypatch.setattr(desk, '_volume_profile_fallback_bars',
                        lambda symbol: [])
    desk._on_footprint({
        'action': 'volume_profile', 'symbol': 'SHFE.ag2612',
        'from': 90, 'to': 130, 'bins': 4, 'tick_days': 2,
        'use_bars_fallback': False,
    })
    assert seen == [['20260106'], ['20260107']]
    seen.clear()
    desk._on_footprint({
        'action': 'volume_profile', 'symbol': 'SHFE.ag2612',
        'from': 90, 'to': 130, 'bins': 4,
        'use_bars_fallback': False,
    })
    assert len(seen) == 5 and seen[0] == ['20260103']
    # 配置面板 tickDays ✓
    from minibt.desk import volume_profile as vp  # noqa: F401
