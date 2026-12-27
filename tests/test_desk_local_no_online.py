"""本地 CSV / 本地收藏不进入在线行情订阅与迷你图请求 ✓"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = Desk(offline=True, allow_trading=False)
    desk.sent = []
    desk.push = desk.sent.append
    desk.push_log = lambda *args, **kwargs: None
    return desk


def test_home_symbols_skips_local_csv_names(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    captured = []
    desk.home_payload = lambda *, symbols=None, **kw: (
        captured.append(list(symbols or [])) or
        {'type': 'home_symbols', 'rows': []})

    desk._on_home_symbols({'symbols': [
        'l2609_60', 'PP2701', 'DCE.pp2701', 'SHFE.rb2601', 'KQ.m@SHFE.rb',
    ]})

    expected = ['DCE.pp2701', 'SHFE.rb2601', 'KQ.m@SHFE.rb']
    assert desk._home_extra == expected
    assert captured == [expected]


def test_on_watch_set_filters_local_names_from_home_extra(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk._on_watch_set({
        'favorites': ['SHFE.rb2610', 'l2609_60'],
        'localFavorites': ['pp2609_60', 'DCE.m'],
        'pins': {'all': ['PP2701', 'CZCE.c']},
        'groups': [{'id': 'g1', 'label': 'G',
                    'symbols': ['l2609_60', 'DCE.a']}],
    })
    assert desk._home_extra == [
        'SHFE.rb2610', 'DCE.m', 'CZCE.c', 'DCE.a',
    ]


def test_watch_symbols_helper_skips_local_names():
    from minibt.desk.app import _watch_symbols

    watch = {
        'favorites': ['SHFE.rb2610', 'l2609_60'],
        'localFavorites': ['SHFE.local1', 'pp2609_60'],
        'pins': {'all': ['DCE.a', 'PP2701']},
        'groups': [{'id': 'g1', 'label': 'G',
                    'symbols': ['DCE.b', 'test']}],
    }
    symbols = _watch_symbols(watch)
    assert symbols == ['SHFE.rb2610', 'SHFE.local1', 'DCE.a', 'DCE.b']


def test_online_symbols_checks_local_store_names():
    from minibt.desk.app import Desk

    class Store:
        def items(self):
            return [{'name': 'DCE.pp2609'}]

        def virtual_names(self):
            return ['local_alias']

    desk = Desk(offline=True, allow_trading=False)
    desk._local_store = Store()
    assert desk._online_symbols(
        ['DCE.pp2609', 'DCE.pp2701', 'local_alias', 'l2609_60'],
        check_local=True) == ['DCE.pp2701']
    # 高频刷新路径不扫描本地库，只做代码格式过滤 ✓
    assert desk._online_symbols(['DCE.pp2609', 'DCE.pp2701']) == [
        'DCE.pp2609', 'DCE.pp2701',
    ]


def test_home_preview_uses_local_static_bars(tmp_path, monkeypatch):
    import numpy as np
    import pandas as pd

    desk = _desk(tmp_path, monkeypatch)

    class Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.calls = []

        def available(self):
            return True

        def klines(self, symbol, cycle, length=500):
            self.calls.append(symbol)
            raise AssertionError('local data must not request online klines')

    class Store:
        def __init__(self):
            self.preview_calls = []

        def resolve_name(self, name):
            return 'l2609_60' if name == 'l2609_60' else ''

        def info(self, name):
            assert name == 'l2609_60'
            return {'name': 'l2609_60', 'duration': 60, 'rows': 20}

        def preview_bars(self, name, limit=200):
            assert name == 'l2609_60'
            self.preview_calls.append(limit)
            close = np.arange(20, dtype=float) + 100
            stamps = [1_700_000_000 + i * 60 for i in range(20)]
            return [{'time': stamp, 'open': float(value), 'high': float(value + 1),
                     'low': float(value - 1), 'close': float(value),
                     'volume': 1.0}
                    for stamp, value in zip(stamps, close)]

    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    store = Store()
    desk._local_store = store
    desk._on_home_preview({'symbol': 'l2609_60', 'cycle': 300})
    assert feed.calls == []
    assert store.preview_calls == [200]
    previews = [item for item in desk.sent
                if isinstance(item, dict)
                and item.get('type') == 'home_preview']
    assert len(previews) == 1
    preview = previews[0]
    assert preview['local'] is True
    assert preview['pending'] is False
    assert preview['duration'] == 60
    assert preview['rows'] == 20
    assert len(preview['bars']) == 20
    assert preview['bars'][-1]['close'] == 119.0


def test_local_store_preview_bars_tail_cache(tmp_path, monkeypatch):
    import pandas as pd
    from minibt.desk import local_data

    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE', str(tmp_path / 'folders.json'))
    csv = tmp_path / 'big.csv'
    rows = 500
    pd.DataFrame({
        'datetime': pd.date_range('2024-01-01', periods=rows, freq='min'),
        'open': range(rows), 'high': range(rows), 'low': range(rows),
        'close': range(rows), 'volume': range(rows),
    }).to_csv(csv, index=False)

    store = local_data.LocalStore()
    monkeypatch.setattr(store, 'path_of', lambda name: str(csv))
    first = store.preview_bars('big', 200)
    assert len(first) == 200
    assert first[0]['close'] == 300.0
    assert first[-1]['close'] == 499.0
    assert any(key[1] == 200 for key in store._preview_cache)
    second = store.preview_bars('big', 200)
    assert second == first
    assert second is not first          # 返回副本，调用方修改不污染缓存 ✓


def test_user_prefs_repair_watch_and_backup(tmp_path, monkeypatch):
    import json
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    up.set_watch({
        'favorites': ['SHFE.rb2610', 'l2609_60'],
        'groups': [{'id': 'g1', 'label': 'G',
                    'symbols': ['DCE.a', 'pp2609_60']}],
        'pins': {'all': ['CZCE.c', 'test']},
        'localFavorites': ['existing_local'],
    })
    scan = up.scan_watch_local_names()
    assert scan['total'] == 3
    assert scan['names'] == ['l2609_60', 'test', 'pp2609_60']
    result = up.repair_watch()
    assert result['moved'] == 3
    repaired = result['watch']
    assert repaired['favorites'] == ['SHFE.rb2610']
    assert repaired['pins'] == {'all': ['CZCE.c']}
    assert repaired['groups'][0]['symbols'] == ['DCE.a']
    assert repaired['localFavorites'] == [
        'l2609_60', 'test', 'pp2609_60', 'existing_local',
    ]
    backup = json.loads((tmp_path / 'desk_watch_backup.json').read_text(
        encoding='utf-8'))
    assert backup['watch']['favorites'] == ['SHFE.rb2610', 'l2609_60']
    saved = up.watch()
    assert saved['favorites'] == ['SHFE.rb2610']
    assert up.scan_watch_local_names()['total'] == 0


def test_repair_watch_uses_backend_local_dataset_names(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    up.set_watch({
        'favorites': ['DCE.pp2609', 'SHFE.rb2610'],
        'groups': [], 'pins': {}, 'localFavorites': [],
    })
    scan = up.scan_watch_local_names(local_names={'DCE.pp2609'})
    assert scan['total'] == 1
    assert scan['names'] == ['DCE.pp2609']
    repaired = up.repair_watch(local_names={'DCE.pp2609'})
    assert repaired['watch']['favorites'] == ['SHFE.rb2610']
    assert repaired['watch']['localFavorites'] == ['DCE.pp2609']


def test_watch_get_auto_repairs_legacy_watch(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    up.set_watch({
        'favorites': ['SHFE.rb2610', 'l2609_60', 'DCE.pp2609'],
        'groups': [], 'pins': {},
        'localFavorites': [],
    })
    desk = _desk(tmp_path, monkeypatch)

    class Store:
        def items(self):
            return [{'name': 'DCE.pp2609'}]

        def virtual_names(self):
            return []

    desk._local_store = Store()
    desk._on_watch_get({})
    watches = [item for item in desk.sent
               if isinstance(item, dict) and item.get('type') == 'watch']
    assert watches
    payload = watches[-1]
    assert payload['favorites'] == ['SHFE.rb2610']
    assert payload['localFavorites'] == ['l2609_60', 'DCE.pp2609']
    assert (tmp_path / 'desk_watch_backup.json').exists()


def test_local_name_cache_avoids_rescan(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)

    class Store:
        def __init__(self):
            self.item_calls = 0

        def items(self):
            self.item_calls += 1
            return [{'name': 'DCE.pp2609'}]

        def virtual_names(self):
            return []

    store = Store()
    desk._local_store = store
    assert desk._online_symbols(
        ['DCE.pp2609', 'DCE.pp2701'], check_local=True) == ['DCE.pp2701']
    assert desk._online_symbols(
        ['DCE.pp2609', 'DCE.pp2701'], check_local=True) == ['DCE.pp2701']
    assert store.item_calls == 1
    desk._invalidate_local_names_cache()
    desk._online_symbols(['DCE.pp2609'], check_local=True)
    assert store.item_calls == 2


def test_local_online_flow_end_to_end(tmp_path, monkeypatch):
    """完整链路：脏 watch 修复 → 在线订阅过滤 → 本地静态预览 ✓"""
    from minibt.desk import user_prefs as up

    class Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.quote_calls = []
            self.kline_calls = []

        def available(self):
            return True

        def quotes(self, keys):
            self.quote_calls.extend(list(keys))
            return [{'symbol': key, 'last': 100.0, 'name': key}
                    for key in keys]

        def klines(self, symbol, cycle, length=500):
            self.kline_calls.append(symbol)
            import pandas as pd
            return pd.DataFrame({
                'datetime': [1_700_000_000 + i * 60 for i in range(20)],
                'open': [1.0] * 20, 'high': [2.0] * 20,
                'low': [0.5] * 20, 'close': [1.5] * 20,
                'volume': [1.0] * 20,
            })

        def name_of(self, symbol):
            return symbol

        def spec(self, symbol):
            return None

    class Store:
        def resolve_name(self, name):
            return name if name == 'l2609_60' else ''

        def info(self, name):
            return {'name': 'l2609_60', 'duration': 60, 'rows': 20}

        def preview_bars(self, name, limit=200):
            return [{'time': 1_700_000_000 + i * 60, 'open': 1.0,
                     'high': 2.0, 'low': 0.5, 'close': 1.5, 'volume': 1.0}
                    for i in range(20)]

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    up.set_watch({
        'favorites': ['SHFE.rb2610', 'l2609_60'],
        'groups': [], 'pins': {}, 'localFavorites': [],
    })
    desk = _desk(tmp_path, monkeypatch)
    desk._local_store = Store()
    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    desk._on_watch_get({})
    watch = [item for item in desk.sent
             if isinstance(item, dict) and item.get('type') == 'watch'][-1]
    assert watch['favorites'] == ['SHFE.rb2610']
    assert watch['localFavorites'] == ['l2609_60']
    desk.sent.clear()
    desk._on_home_symbols({'symbols': ['l2609_60', 'SHFE.rb2610']})
    assert 'l2609_60' not in feed.quote_calls
    assert 'SHFE.rb2610' in feed.quote_calls
    desk.sent.clear()
    desk._on_home_preview({'symbol': 'l2609_60', 'cycle': 60})
    assert feed.kline_calls == []
    local = [item for item in desk.sent
             if isinstance(item, dict)
             and item.get('type') == 'home_preview'][-1]
    assert local['local'] is True and local['bars']
    desk.sent.clear()
    desk._on_home_preview({'symbol': 'SHFE.rb2610', 'cycle': 60})
    assert feed.kline_calls == ['SHFE.rb2610']
    online = [item for item in desk.sent
              if isinstance(item, dict)
              and item.get('type') == 'home_preview'][-1]
    assert not online.get('local')
