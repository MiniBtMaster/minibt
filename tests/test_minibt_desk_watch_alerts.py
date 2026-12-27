"""A10：自选 sparkline / 大列表管理 / 自选告警按周期监控 / 持久化 ✓"""
from __future__ import annotations

import json
import pathlib

import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK_TS = ROOT / 'jslib' / 'src' / 'desk'


def _read(name: str) -> str:
    return (DESK_TS / name).read_text(encoding='utf-8')


def test_watch_symbols_include_local_favorites_and_cap_200():
    from minibt.desk.app import _watch_symbols

    watch = {
        'favorites': [f'SHFE.f{i}' for i in range(120)],
        'groups': [{'id': 'g1', 'label': 'G', 'symbols': ['DCE.a', 'DCE.b']}],
        'pins': {'all': ['CZCE.c']},
        'localFavorites': ['SHFE.local1', 'SHFE.local2'],
    }
    symbols = _watch_symbols(watch)
    assert 'SHFE.local1' in symbols and 'SHFE.local2' in symbols
    assert 'DCE.a' in symbols and 'CZCE.c' in symbols
    # 去重保序
    assert len(symbols) == len(set(symbols))


def test_home_symbols_caps_at_200_and_updates_extra(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = Desk(offline=True, allow_trading=False)
    desk.sent = []
    desk.push = desk.sent.append
    captured = []
    desk.home_payload = lambda *, symbols=None, **kw: (
        captured.append(list(symbols or [])) or
        {'type': 'home_symbols', 'rows': []})

    desk._on_home_symbols(
        {'symbols': [f'SHFE.s{index:03d}' for index in range(250)]})
    assert len(desk._home_extra) == 200
    assert captured and len(captured[0]) == 200
    assert desk._home_extra[0] == 'SHFE.s000'


def test_refresh_sparks_covers_watch_extra_symbols(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'p.json'))

    class Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.calls = []

        def available(self):
            return True

        def klines(self, symbol, cycle, length=500):
            self.calls.append(symbol)
            return pd.DataFrame({'close': [1.0 + index * 0.1
                                           for index in range(40)]})

        def quotes(self, keys):
            return []

        def name_of(self, symbol):
            return symbol

        def spec(self, symbol):
            return None

    desk = Desk(offline=True, allow_trading=False)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.push_log = lambda *a, **k: None
    desk._booted = True
    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    desk.offline = False
    desk.visible = []
    desk._home_extra = ['SHFE.local1']
    desk._name_queue = []
    desk._spark_at = 0.0

    desk._refresh_sparks()
    symbols = []
    for script in desk.sent:
        if not script.startswith('window.__desk.applyPatch('):
            continue
        patch = json.loads(script[len('window.__desk.applyPatch('):-2])
        if patch.get('type') == 'rows_update':
            symbols.extend(row['symbol'] for row in (patch.get('rows') or [])
                           if row.get('spark'))
    assert 'SHFE.local1' in symbols
    assert 'SHFE.local1' in feed.calls


def test_batch_alert_cycle_and_triggered_bar_persist(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'alerts.json'))
    monkeypatch.setattr(up, 'ALERTS_FILE', str(tmp_path / 'alerts_data.json'))
    desk = Desk(offline=True, allow_trading=False)
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk.sent = []
    desk.push = desk.sent.append
    desk.push_log = lambda *a, **k: None

    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 3600.0, 'cross': '上穿',
        'action': 'none', 'qty': 1, 'cycle': 300, 'page': '',
        'message': '批量预警 上穿 1%',
    })
    assert len(desk.alerts) == 1
    alert = desk.alerts[0]
    assert alert['cycle'] == 300
    view = desk._alert_view(alert)
    assert view['cycle'] == 300

    # 触发状态 / 同 bar 去重标记随告警落盘，重启后不重复通知 ✓
    alert['triggered_bar'] = 'SHFE.rb2610||0|1767258000|300'
    alert['fired'] = True
    desk._save_alerts()

    desk._load_saved_alerts()
    loaded = by_id = {item['id']: item for item in desk.alerts}
    assert by_id[alert['id']]['cycle'] == 300
    assert by_id[alert['id']]['triggered_bar'] == \
        'SHFE.rb2610||0|1767258000|300'
    assert by_id[alert['id']]['fired'] is True
    assert len(loaded) == 1


def test_watch_state_roundtrip_local_favorites(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'watch.json'))
    saved = up.set_watch({
        'favorites': ['SHFE.rb2610'],
        'groups': [{'id': 'g1', 'label': '我的分组1', 'symbols': ['DCE.a']}],
        'pins': {},
        'localFavorites': ['SHFE.rb2610', 'DCE.m'],
        'localFav': {'cycle': 180, 'length': 12000},
    })
    assert saved['localFavorites'] == ['SHFE.rb2610', 'DCE.m']
    assert saved['localFav'] == {'cycle': 180, 'length': 12000}
    loaded = up.watch()
    assert loaded['localFavorites'] == ['SHFE.rb2610', 'DCE.m']
    assert loaded['localFav']['length'] == 12000


def test_frontend_watch_sparkline_and_large_list_wiring():
    rail = _read('chart-side-rail.ts')
    assert 'function sparkSvg(' in rail
    assert "class 'desk-watch-spark'" in rail or "className = 'desk-watch-spark'" in rail
    assert 'quote.spark' in rail
    assert 'localFavorites()' in rail
    # ★ 2026-12-26：`collectWatchSymbols()`（含 `out.slice(0, 200)` 上限）已拆到
    #   `chart-watch-symbols.ts`（避免 chart-core 依赖整个侧栏）→ 分文件断言 ✓
    watch = _read('chart-watch-symbols.ts')
    assert 'out.slice(0, 200)' in watch
    assert "import { collectWatchSymbols } from './chart-watch-symbols';" \
        in rail
    assert 'expandedSections' in rail and 'display: 80' not in rail
    assert '显示全部（' in rail
    assert "desk-batch-alert-cycle" in rail
    assert "makeRow('监控周期', cycle)" in rail
    assert "cycle: Math.max(1, Math.round(Number(cycle.value) || 60))" in rail
    assert '自选预警' in rail
    shared = _read('chart-page-shared.ts')
    batch = shared.split('_chromeBatchAlert(this: any', 1)[1]
    batch = batch.split('_watchOpenAccount', 1)[0]
    assert 'const cycle = Math.max(1, Math.round(Number(rule.cycle) || 60));' in batch
    assert 'cycle,' in batch
    assert "this.options.onCommand?.('add_alert'" in batch
    add_block = batch.split("'add_alert'", 1)[1]
    assert 'cycle' in add_block
    app = _read('app.ts')
    assert 'localFavorites as watchLocalFavorites' in app
    rows_update = app.split("case 'rows_update':", 1)[1].split('break;', 1)[0]
    assert '_pushWatchRows(patch.rows)' in rows_update
    css = _read('desk.css')
    assert '.desk-watch-spark {' in css
    assert 'grid-template-columns: minmax(0, 1.2fr) minmax(54px, .8fr) ' \
           'minmax(44px, .7fr) 46px;' in css
