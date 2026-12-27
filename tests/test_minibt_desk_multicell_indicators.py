"""9.5.2 多格指标批量评估：同合约不同指标选择走一次 worker IPC（帧只传一次）。"""
from __future__ import annotations

import json

import pytest


def _frame(rows=120, close_tail=100.0):
    pd = pytest.importorskip('pandas')
    np = pytest.importorskip('numpy')
    import time as _time
    start = int(_time.time()) - rows * 60
    close = 100 + np.sin(np.arange(rows) / 9) * 3
    close[-1] = close_tail
    return pd.DataFrame({
        'datetime': [(start + i * 60) * 10 ** 9 for i in range(rows)],
        'open': close, 'high': close + 1, 'low': close - 1, 'close': close,
        'volume': np.ones(rows), 'symbol': 'X', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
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
    from minibt.desk import app as appmod
    from minibt.desk import local_data, user_prefs
    monkeypatch.delenv('MINIBT_DESK_INPROCESS', raising=False)
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _patches(desk):
    out = []
    for script in desk.sent:
        text = str(script)
        if text.startswith('window.__desk.applyPatch('):
            out.append(json.loads(text[len('window.__desk.applyPatch('):-2]))
    return out


def test_same_symbol_cells_different_indicators_use_one_batch(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    frame = _frame()
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    symbol = 'SHFE.ag2612'
    selections = [
        [{'key': 'MA', 'params': {'length': 20}}],
        [{'key': 'MACD', 'params': {}}],
        [{'key': 'RSI', 'params': {'length': 14}}],
        [{'key': 'BOLL', 'params': {'length': 20}}],
        [{'key': 'KDJ', 'params': {}}],
        [{'key': 'EMA', 'params': {'length': 12}}],
        [{'key': 'MA', 'params': {'length': 30}},
         {'key': 'RSI', 'params': {'length': 7}}],
        [{'key': 'MACD', 'params': {'fast': 6, 'slow': 13, 'signal': 5}},
         {'key': 'EMA', 'params': {'length': 21}}],
    ]
    cells = [{'symbol': symbol, 'indicators': []}]
    cells += [{'symbol': symbol, 'indicators': list(item)}
              for item in selections]
    desk.tabs[symbol] = {
        'cycle': 60, 'feed': feed, 'indicators': [],
        'layout': {
            'cols': 3, 'rows': 3, 'symbols': [symbol] * 9,
            'cells': cells, 'cycles': [60] * 9,
        },
    }
    calls = []

    class _BatchWorker:
        def call_readonly(self, op, args, timeout=60.0, on_event=None):
            calls.append((op, dict(args)))
            if op != 'indicator_compute_batch':
                raise AssertionError(f'unexpected op {op}')
            results = []
            for task in args.get('tasks') or []:
                selected = task.get('selected') or [{}]
                key = str((selected[0] or {}).get('key') or 'MA')
                results.append({
                    'ok': True,
                    'payload': {
                        'type': 'indicator',
                        'symbol': task.get('symbol'),
                        'items': [{'key': key.upper() + '1',
                                   'label': key.upper(), 'kind': 'line',
                                   'overlay': True,
                                   'data': [[1_700_000_000, 100.0]]}],
                    },
                    'errors': {},
                })
            return {'ok': True, 'results': results}

    monkeypatch.setattr(desk, '_compute_worker_client',
                        lambda: _BatchWorker())
    desk._push_cell_bars(symbol, desk.tabs[symbol])
    batch = [call for call in calls
             if call[0] == 'indicator_compute_batch']
    assert len(batch) == 1
    tasks = batch[0][1].get('tasks') or []
    assert len(tasks) == 8
    assert tasks[0].get('frame') is not None
    assert not tasks[0].get('frame_unchanged')
    for task in tasks[1:]:
        assert task.get('frame_unchanged') is True
        assert task.get('frame') is None
        assert 'frame_tail' not in task
        assert task.get('frame_key') == tasks[0].get('frame_key')
        assert task.get('frame_base') == tasks[0].get('frame_sig')
    patches = [patch for patch in _patches(desk)
               if patch.get('type') == 'indicator']
    assert sorted(patch.get('cell') for patch in patches) == list(range(1, 9))
    assert all(patch.get('symbol') == symbol for patch in patches)
