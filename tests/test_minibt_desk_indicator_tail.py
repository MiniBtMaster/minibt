"""内置指标尾部增量：worker tail_rows + 格 2..N mode:'last' 合并缓存 ✓"""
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
    from minibt.desk import app as appmod, local_data, user_prefs
    monkeypatch.setenv('MINIBT_DESK_INPROCESS', '1')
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


def test_builtin_compute_tail_rows_matches_full_tail():
    from minibt.desk import indicators as ind
    frame = _frame()
    for key in ('MA', 'EMA', 'BOLL', 'MACD', 'KDJ', 'RSI'):
        selected = [{'key': key, 'params': {}}]
        full = ind.compute('X', frame, selected, limit=1000)
        tail = ind.compute('X', frame, selected, limit=1000, tail_rows=2)
        assert len(full['items']) == len(tail['items'])
        for whole, part in zip(full['items'], tail['items']):
            assert part['key'] == whole['key']
            assert part['data'] == whole['data'][-2:]


def test_cell_tail_path_uses_tail_rows_and_merges_cache(tmp_path, monkeypatch):
    pd = pytest.importorskip('pandas')
    pytest.importorskip('numpy')
    desk = _desk(tmp_path, monkeypatch)
    frame = _frame()
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    tab = 'SHFE.ag2612'
    indicators = [{'key': 'MA', 'params': {'length': 20}}]
    desk.tabs[tab] = {
        'cycle': 60, 'feed': feed, 'indicators': [],
        'layout': {
            'cols': 3, 'rows': 1,
            'symbols': [tab, tab, tab],
            'cells': [{'symbol': tab, 'indicators': []},
                      {'symbol': tab, 'indicators': list(indicators)},
                      {'symbol': tab, 'indicators': list(indicators)}],
        },
    }
    info = desk.tabs[tab]
    calls: list[int] = []
    original = desk._compute_builtin

    def spy(*args, **kwargs):
        calls.append(int(kwargs.get('tail_rows') or 0))
        return original(*args, **kwargs)

    monkeypatch.setattr(desk, '_compute_builtin', spy)
    ind_at = info.setdefault('_cell_ind_at', {})

    # 第一拍：完整计算一次（同源 2 格共享），推完整补丁
    desk._push_cell_bars(tab, info)
    assert calls == [0]
    first = [patch for patch in _patches(desk)
             if patch.get('type') == 'indicator']
    assert len(first) == 2 and all(not patch.get('mode') for patch in first)
    full_len = len(info['_cell_items'][1][0]['data'])
    assert full_len > 2
    assert info['_cell_ind_key'][1] == info['_cell_ind_key'][2]

    # 同一根 K 线 close 变化 → 只算尾部 1 根，且同源 2 格共享一次 worker 调用
    frame2 = frame.copy()
    frame2.loc[frame2.index[-1], 'close'] = (
        float(frame2['close'].iloc[-1]) + 0.5)
    feed.frame = frame2
    ind_at.clear()
    calls.clear()
    desk.sent.clear()
    desk._push_cell_bars(tab, info)
    assert calls == [1]
    second = [patch for patch in _patches(desk)
              if patch.get('type') == 'indicator']
    assert len(second) == 2
    assert all(patch.get('mode') == 'last' for patch in second)
    assert all(len(item.get('data') or []) == 1
               for patch in second for item in patch.get('items') or [])
    assert [patch.get('cell') for patch in second] == [1, 2]
    assert len(info['_cell_items'][1][0]['data']) == full_len
    assert (info['_cell_items'][1][0]['data'][-1][0]
            == second[0]['items'][0]['data'][-1][0])

    # 追加一根新 K 线 → 尾部 2 根，缓存追加新点
    last = feed.frame.iloc[-1].copy()
    last['datetime'] = int(last['datetime']) + 60 * 10 ** 9
    last['close'] = float(last['close']) + 1
    feed.frame = pd.concat([feed.frame, last.to_frame().T],
                           ignore_index=True)
    ind_at.clear()
    calls.clear()
    desk.sent.clear()
    desk._push_cell_bars(tab, info)
    assert calls == [2]
    third = [patch for patch in _patches(desk)
             if patch.get('type') == 'indicator']
    assert third and all(patch.get('mode') == 'last' for patch in third)
    assert all(len(item.get('data') or []) == 2
               for patch in third for item in patch.get('items') or [])
    assert len(info['_cell_items'][1][0]['data']) == full_len + 1
    assert (info['_cell_items'][1][0]['data'][-1][0]
            == int(last['datetime']) // 1_000_000_000)


def test_cell_bars_push_klines_before_indicator_batch(tmp_path, monkeypatch):
    symbols = ['SHFE.ag2612', 'SHFE.au2612', 'SHFE.cu2612']
    desk, tab, _calls = _batch_desk(tmp_path, monkeypatch, symbols)
    events = []
    original_push = desk.push

    def push(patch):
        events.append(('push', str((patch or {}).get('type') or '')))
        return original_push(patch)

    desk.push = push
    original_client = desk._compute_worker_client

    def client():
        worker = original_client()
        original_call = worker.call_readonly

        def call(op, args, **kwargs):
            events.append(('worker', str(op)))
            return original_call(op, args, **kwargs)

        worker.call_readonly = call
        return worker

    monkeypatch.setattr(desk, '_compute_worker_client', client)
    desk._push_cell_bars(tab, desk.tabs[tab])
    assert events.count(('worker', 'indicator_compute_batch')) == 1
    batch_at = events.index(('worker', 'indicator_compute_batch'))
    kline_at = [index for index, event in enumerate(events)
                if event == ('push', 'kline')]
    indicator_at = [index for index, event in enumerate(events)
                    if event == ('push', 'indicator')]
    assert len(kline_at) == 2
    assert len(indicator_at) == 2
    assert max(kline_at) < batch_at < min(indicator_at)


def test_prefetch_cell_builtins_uses_one_batch_for_first_full_tick(
        tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs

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
    frame = _frame()
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    tab = 'SHFE.ag2612'
    symbols = [tab, 'SHFE.au2612', 'SHFE.cu2612']
    indicators = [{'key': 'MA', 'params': {'length': 20}}]
    desk.tabs[tab] = {
        'cycle': 60, 'feed': feed, 'indicators': [],
        'layout': {
            'cols': 3, 'rows': 1, 'symbols': symbols,
            'cells': [{'symbol': tab, 'indicators': []},
                      {'symbol': symbols[1], 'indicators': list(indicators)},
                      {'symbol': symbols[2], 'indicators': list(indicators)}],
        },
    }
    calls = []

    class _BatchWorker:
        def call_readonly(self, op, args, timeout=60.0, on_event=None):
            calls.append((op, args))
            if op != 'indicator_compute_batch':
                raise AssertionError(f'unexpected op {op}')
            results = []
            for task in args.get('tasks') or []:
                results.append({
                    'ok': True,
                    'payload': {
                        'type': 'indicator', 'symbol': task.get('symbol'),
                        'items': [{'key': 'MA20', 'label': 'MA20',
                                   'kind': 'line', 'overlay': True,
                                   'data': [[1_700_000_000, 100.0]]}],
                    },
                    'errors': {},
                })
            return {'ok': True, 'results': results}

    monkeypatch.setattr(desk, '_compute_worker_client',
                        lambda: _BatchWorker())
    # first full tick enters _prefetch_cell_builtins only if env var
    desk._push_cell_bars(tab, desk.tabs[tab])
    batch = [call for call in calls
             if call[0] == 'indicator_compute_batch']
    assert len(batch) == 1
    assert len(batch[0][1]['tasks']) == 2
    patches = [patch for patch in _patches(desk)
               if patch.get('type') == 'indicator']
    assert len(patches) == 2
    assert all(patch.get('symbol') == tab for patch in patches)
    assert all(patch['items'][0]['key'] == 'MA20' for patch in patches)


def _batch_desk(tmp_path, monkeypatch, symbols):
    from minibt.desk import app as appmod, local_data, user_prefs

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
    frame = _frame()
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    tab = symbols[0]
    indicators = [{'key': 'MA', 'params': {'length': 20}}]
    desk.tabs[tab] = {
        'cycle': 60, 'feed': feed, 'indicators': [],
        'layout': {
            'cols': len(symbols), 'rows': 1, 'symbols': list(symbols),
            'cells': [
                {'symbol': symbols[0], 'indicators': []},
                {'symbol': symbols[1], 'indicators': list(indicators)},
                {'symbol': symbols[2], 'indicators': list(indicators)},
            ],
        },
    }
    calls = []

    class _Worker:
        def call_readonly(self, op, args, timeout=60.0, on_event=None):
            calls.append((op, args))
            if op != 'indicator_compute_batch':
                raise AssertionError(f'unexpected op {op}')
            results = []
            for task in args.get('tasks') or []:
                results.append({
                    'ok': True,
                    'payload': {
                        'type': 'indicator', 'symbol': task.get('symbol'),
                        'items': [{'key': 'MA20', 'label': 'MA20',
                                   'kind': 'line', 'overlay': True,
                                   'data': [[1_700_000_000, 100.0]]}],
                    },
                    'errors': {},
                })
            return {'ok': True, 'results': results}

    monkeypatch.setattr(desk, '_compute_worker_client', lambda: _Worker())
    return desk, tab, calls


def test_resolve_frame_reuses_cache_for_same_key_and_sig(monkeypatch):
    from minibt.desk import worker

    frame = _frame(40)
    encoded = worker.encode_frame(frame)
    worker._FRAME_CACHE.clear()
    original = worker.decode_frame
    calls = []

    def spy(payload):
        calls.append(1)
        return original(payload)

    monkeypatch.setattr(worker, 'decode_frame', spy)
    args = {'frame': encoded, 'frame_key': 'cache-same-sig',
            'frame_sig': 'sig-1'}
    first = worker.resolve_frame(args)
    second = worker.resolve_frame(args)
    assert len(calls) == 1
    assert second is first
    # sig 变了 → 必须重新解码
    changed = dict(args, frame_sig='sig-2')
    third = worker.resolve_frame(changed)
    assert len(calls) == 2
    assert third is not first


def test_prefetch_trims_frame_columns_by_indicator(tmp_path, monkeypatch):
    symbols = ['SHFE.ag2612', 'SHFE.au2612', 'SHFE.cu2612']
    desk, tab, calls = _batch_desk(tmp_path, monkeypatch, symbols)
    info = desk.tabs[tab]
    desk._push_cell_bars(tab, info)
    batch = [call for call in calls
             if call[0] == 'indicator_compute_batch']
    assert len(batch) == 1
    frames = [task.get('frame') or {} for task in batch[0][1]['tasks']]
    assert len(frames) == 2
    assert all(frame.get('columns') == ['datetime', 'close']
               for frame in frames)

    # KDJ 需要 high/low/close；不应传 open / volume
    desk2, tab2, calls2 = _batch_desk(tmp_path, monkeypatch, symbols)
    info2 = desk2.tabs[tab2]
    for cell in info2['layout']['cells'][1:]:
        cell['indicators'] = [{'key': 'KDJ', 'params': {}}]
    desk2._push_cell_bars(tab2, info2)
    batch2 = [call for call in calls2
              if call[0] == 'indicator_compute_batch']
    assert len(batch2) == 1
    frames2 = [task.get('frame') or {}
               for task in batch2[0][1]['tasks']]
    assert len(frames2) == 2
    assert all(frame.get('columns') == [
        'datetime', 'high', 'low', 'close'] for frame in frames2)


def test_push_cell_indicators_first_full_uses_one_batch(
        tmp_path, monkeypatch):
    symbols = ['SHFE.ag2612', 'SHFE.au2612', 'SHFE.cu2612']
    desk, tab, calls = _batch_desk(tmp_path, monkeypatch, symbols)
    info = desk.tabs[tab]
    desk._push_cell_indicators(tab, info)
    batch = [call for call in calls
             if call[0] == 'indicator_compute_batch']
    assert len(batch) == 1
    assert len(batch[0][1]['tasks']) == 2
    patches = [patch for patch in _patches(desk)
               if patch.get('type') == 'indicator']
    assert [patch.get('cell') for patch in patches] == [1, 2]
    assert all(patch['items'][0]['key'] == 'MA20' for patch in patches)


def test_push_cell_indicators_reuses_bars_prefetch(tmp_path, monkeypatch):
    symbols = ['SHFE.ag2612', 'SHFE.au2612', 'SHFE.cu2612']
    desk, tab, calls = _batch_desk(tmp_path, monkeypatch, symbols)
    info = desk.tabs[tab]
    desk._push_cell_bars(tab, info)
    assert len(calls) == 1
    assert len([patch for patch in _patches(desk)
                if patch.get('type') == 'indicator']) == 2
    calls.clear()
    desk.sent.clear()
    # 布局应用 / 退出回放：紧跟 bars 的同页指标推送完全复用且不重推
    desk._push_cell_indicators(tab, info)
    assert calls == []
    assert _patches(desk) == []
    # 另一页仍要收到补丁，但不重复请求 worker
    desk2, tab2, calls2 = _batch_desk(tmp_path, monkeypatch, symbols)
    info2 = desk2.tabs[tab2]
    desk2._push_cell_bars(tab2, info2)
    calls2.clear()
    desk2.sent.clear()
    desk2._push_cell_indicators(tab2, info2, page=f'chart:{tab2}~2')
    assert calls2 == []
    patches = [patch for patch in _patches(desk2)
               if patch.get('type') == 'indicator']
    assert len(patches) == 2
    assert all(patch.get('page') == f'chart:{tab2}~2' for patch in patches)
    desk2.close()


def test_worker_batch_op_computes_multiple_tasks():
    from minibt.desk import worker
    frame = _frame(40)
    encoded = worker.encode_frame(frame)
    tasks = []
    for index in range(2):
        tasks.append({
            'frame': encoded, 'frame_key': f'test-batch-{index}',
            'frame_sig': f'sig-{index}', 'symbol': f'X{index}',
            'selected': [{'key': 'MA', 'params': {'length': 5}}],
            'limit': 40, 'tail_rows': 1,
        })
    out = worker._Server._op_indicator_compute_batch({'tasks': tasks})
    assert out['ok'] and len(out['results']) == 2
    assert all(item['ok'] for item in out['results'])
    assert all(len(item['payload']['items'][0]['data']) == 1
               for item in out['results'])


def test_compute_builtin_passes_tail_rows_to_worker(monkeypatch):
    from minibt.desk.app import Desk
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    seen = {}

    class _Worker:
        def call_readonly(self, op, args, timeout=60.0, on_event=None):
            seen.update(args)
            return {'ok': True, 'payload': {'type': 'indicator',
                                            'symbol': 'X', 'items': []},
                    'errors': {}}

    monkeypatch.setattr(desk, '_compute_worker_client', lambda: _Worker())
    frame = _frame(30)
    desk._compute_builtin('X', frame, [{'key': 'MA', 'params': {}}],
                          limit=30, frame_key='tail-key', tail_rows=2)
    assert seen.get('tail_rows') == 2
    assert seen.get('frame_key') == 'tail-key'
