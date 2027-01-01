"""第 52 轮：多格尾增量缓存不再共享原地修改 + 统一替换约定 ✓"""
from __future__ import annotations

pd = __import__('pytest').importorskip('pandas')


def _frame(rows=120, last_close=100.0):
    close = [100.0 + index * 0.05 for index in range(rows)]
    close[-1] = float(last_close)
    start_ns = 1_700_400_000_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': 'SHFE.ag2612', 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 15.0,
    })


class _Feed:
    kind = 'futures'
    api = None

    def __init__(self, frame):
        self.frame = frame

    def available(self):
        return True

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def klines(self, symbol, cycle, length=1000):
        return self.frame


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs

    monkeypatch.setenv('MINIBT_DESK_INPROCESS', '1')
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_cell_tail_cache_replaces_items_without_mutating_shared_rows(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    frame = _frame()
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    tab = 'SHFE.ag2612'
    desk.tabs[tab] = {
        'cycle': 60, 'feed': feed, 'indicators': [],
        'layout': {
            'cols': 2, 'rows': 1,
            'symbols': [tab, tab],
            'cells': [{'symbol': tab, 'indicators': []},
                      {'symbol': tab, 'indicators': [
                          {'key': 'MA', 'params': {'length': 5}}]}],
        },
    }
    info = desk.tabs[tab]
    desk._push_cell_bars(tab, info)
    first_items = info['_cell_items'][1]
    first_rows = first_items[0]['data']
    old_last = list(first_rows[-1])
    old_len = len(first_rows)
    # 同一根 K 线 close 变化 → 格 2 尾增量
    frame2 = frame.copy()
    frame2.loc[frame2.index[-1], 'close'] = 120.0
    feed.frame = frame2
    info['_cell_ind_at'].clear()
    desk.sent.clear()
    desk._push_cell_bars(tab, info)
    patches = [p for p in desk.sent
               if isinstance(p, dict) and p.get('type') == 'indicator'
               and p.get('cell') == 1]
    assert patches and patches[-1].get('mode') == 'last'
    new_items = info['_cell_items'][1]
    assert new_items is not first_items
    assert len(first_rows) == old_len, '旧 rows 不能被原地修改'
    assert list(first_rows[-1]) == old_last, '旧缓存值应保留给旧引用'
    assert new_items[0]['data'][-1][0] == first_rows[-1][0]
    assert new_items[0]['data'][-1][1] != old_last[1]
    assert info['_cell_full_items'][1][0]['data'][-1][1] != old_last[1]
    desk.close()
