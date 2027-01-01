"""只读叠加 = 指标化策略：不跑 next、后台计算、实时图表也能用 ✓"""
from __future__ import annotations

import pathlib
import time

import pytest

pd = pytest.importorskip('pandas')


def _frame(rows=60, close_last=None):
    close = [100.0 + i * 0.2 for i in range(rows)]
    if close_last is not None:
        close[-1] = float(close_last)
    now_ns = int(time.time() * 1_000_000_000)
    start = now_ns - rows * 60 * 1_000_000_000
    return pd.DataFrame({
        'datetime': [start + i * 60 * 1_000_000_000 for i in range(rows)],
        'open': close, 'high': [v + 0.5 for v in close],
        'low': [v - 0.5 for v in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': 'DCE.pp2701', 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 10,
    })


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
        "        raise RuntimeError('只读叠加载入时不应运行 next')",
    ]), encoding='utf-8')
    # 清掉可能残留的旧模块缓存
    try:
        from minibt.desk import personal as _pi
        _pi.reload_path(str(path))
    except Exception:                                            # noqa: BLE001
        ...
    return str(path)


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

    def klines(self, symbol, cycle, length=500):
        return self.frame


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, personal, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE', str(tmp_path / 'folders.json'))
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'cfg.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_overlay_run_overlay_never_executes_next():
    from minibt import Config, Strategy
    from minibt.desk.strategy_overlay import run_overlay

    calls = []

    class OnlyInit(Strategy):
        params = {}
        config = Config(on_close=False)

        def __init__(self):
            self.ma = self.kline.close.rolling(3).mean(lines=['ma'])

        def next(self):
            calls.append(1)
            raise RuntimeError('next must not run for read-only overlay')

    frame = _frame(80)
    result = run_overlay(frame, OnlyInit, 'X', 60, overlay=True)
    assert result['ok'] is True and result['items']
    assert calls == []
    assert result['runner'].overlay is True


def test_local_overlay_does_not_run_next(tmp_path, monkeypatch):
    from minibt.desk import personal

    desk = _desk(tmp_path, monkeypatch)
    path = _strategy_file(tmp_path)
    personal.add_directory(str(tmp_path), kind='strategy')
    frame = _frame(80)
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk._local_cell_names = {0: 'l2609_60'}
    desk._on_local_cells({'page': 'local:1', 'cells': ['l2609_60']})
    monkeypatch.setattr(desk, '_local_frames_for_strategy',
                        lambda name, cell=0: [(name, frame)])

    class LocalStore:
        def frame(self, name, **kwargs):
            return frame

    monkeypatch.setattr(desk, 'local_store', lambda: LocalStore())
    # 避免依赖真实 CSV：直接走 overlay 分支（frame 已 mock）
    desk._on_local_add_overlay({
        'path': path, 'symbol': 'l2609_60', 'cell': 0,
        'local': True, 'page': 'local:1',
    })
    records = desk._local_overlays.get('local:1') or []
    assert records and records[0]['name'] == 'ov'
    # 文件里的 next 会抛错/计数 → 如果运行了 overlay 会失败或计数增加
    import sys
    mod = sys.modules.get('ov')
    cls = getattr(mod, 'ov', None) if mod is not None else None
    if cls is not None:
        assert cls.next_calls == 0


def test_realtime_overlay_adds_background_updates_and_removes(
        tmp_path, monkeypatch):
    from minibt.desk import personal

    desk = _desk(tmp_path, monkeypatch)
    path = _strategy_file(tmp_path)
    personal.add_directory(str(tmp_path), kind='strategy')
    frame = _frame(80)
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    tab = 'DCE.pp2701'
    desk.tabs[tab] = {'cycle': 60, 'indicators': [], 'feed': feed}
    page = f'chart:{tab}'
    desk._on_realtime_add_overlay({
        'path': path, 'symbol': tab, 'page': page, 'local': False,
    })
    records = desk._realtime_overlays.get(page) or []
    assert len(records) == 1
    record = records[0]
    assert record['name'] == 'ov' and record['runner'] is not None
    assert record['runner'].overlay is True
    payload = desk.indicator_payload(tab, frame=frame, page=page)
    assert payload['overlays'][0]['name'] == 'ov'
    keys = [item['key'] for item in payload['items']]
    assert keys == ['editor:ma:line:0']
    initial_last = float(payload['items'][0]['data'][-1][1])

    # 新价格 → 后台更新只读叠加（不调用 next，主线提交立即返回）✓
    newer = _frame(80, close_last=130.0)
    info = desk.tabs[tab]
    t0 = time.monotonic()
    desk._update_realtime_overlays(tab, info, newer, main_symbol=tab)
    assert time.monotonic() - t0 < 0.2
    deadline = time.monotonic() + 5.0
    changed = False
    while time.monotonic() < deadline:
        desk._drain_overlay_results()
        item = (desk._realtime_overlays[page][0]['items'] or [{}])[0]
        data = item.get('data') or []
        if data and float(data[-1][1]) > initial_last + 2.0:
            changed = True
            break
        time.sleep(0.02)
    assert changed
    # 仍没有运行 next（否则 next 会抛错 / 计数）
    import sys
    mod = sys.modules.get('ov')
    cls = getattr(mod, 'ov', None) if mod is not None else None
    if cls is not None:
        assert cls.next_calls == 0

    # 删除只读叠加：清理记录 + 释放 runner ✓
    key = record['key']
    desk._on_strategy_manage_update({
        'action': 'delete', 'local': False, 'overlay': True,
        'key': key, 'page': page, 'symbol': tab,
    })
    assert not (desk._realtime_overlays.get(page) or [])
    payload = desk.indicator_payload(tab, frame=newer, page=page)
    assert payload['overlays'] == []


def test_realtime_overlay_initial_compute_is_background(tmp_path, monkeypatch):
    """`__init__` 慢（0.35s）也不能卡主线程：调用立即返回，结果后台补推 ✓"""
    from minibt.desk import personal

    desk = _desk(tmp_path, monkeypatch)
    path = tmp_path / 'slow_ov.py'
    path.write_text('\n'.join([
        'import time',
        'from minibt import Strategy',
        'class slow_ov(Strategy):',
        '    params = {}',
        '    def __init__(self):',
        '        time.sleep(0.35)',
        '        self.ma = self.kline.close.rolling(3).mean(lines=[\'ma\'])',
        '    def next(self):',
        '        raise RuntimeError(\'no next\')',
    ]), encoding='utf-8')
    personal.add_directory(str(tmp_path), kind='strategy')
    frame = _frame(80)
    feed = _Feed(frame)
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    tab = 'DCE.pp2701'
    desk.tabs[tab] = {'cycle': 60, 'indicators': [], 'feed': feed}
    page = f'chart:{tab}'
    monkeypatch.delenv('PYTEST_CURRENT_TEST', raising=False)
    t0 = time.monotonic()
    desk._on_realtime_add_overlay({
        'path': str(path), 'symbol': tab, 'page': page, 'local': False,
    })
    elapsed = time.monotonic() - t0
    assert elapsed < 0.25, elapsed          # 主线程不等 __init__ ✓
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        desk._drain_overlay_results()
        if desk._realtime_overlays.get(page):
            break
        time.sleep(0.02)
    records = desk._realtime_overlays.get(page) or []
    assert records and records[0]['name'] == 'slow_ov'
    assert records[0]['items']
