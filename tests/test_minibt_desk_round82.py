# coding: utf-8
"""第 82 轮回归：异步策略队列 / 看门狗 / 延迟重试的代际隔离 ✓"""
from __future__ import annotations

import threading
import time
import types


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk.pushes = []
    desk.push = desk.pushes.append
    desk.push_log = lambda *args, **kwargs: None
    desk.push_alert = lambda *args, **kwargs: None
    desk.push_log_once = lambda *args, **kwargs: None
    return desk


def _line(key, data):
    return {
        'key': key, 'label': key, 'kind': 'line', 'overlay': True,
        'source': 'editor:strat', 'color': '#2196f3', 'data': list(data),
    }


def _indicator_keys(desk):
    return [str(item.get('key') or '')
            for p in desk.pushes
            if isinstance(p, dict) and p.get('type') == 'indicator'
            for item in (p.get('items') or []) if isinstance(item, dict)]


def _live_item(symbol, page, info, runner, gen, seq, line):
    return {
        'symbol': symbol, 'info': info, 'runner': runner,
        'gen': gen, 'page': page, 'focus': symbol, 'frame': None,
        'outcome': {'ok': True, 'seq': seq,
                    'result': {'items': [line],
                               'groups': {symbol: [line]}}},
    }


def test_live_queue_skips_stale_runner_gen_seq_and_replaced_page(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        page = f'chart:{tab}'
        old_runner = object()
        new_runner = object()
        old_line = _line('editor:old:line:0', [[1, 1.0]])
        new_line = _line('editor:new:line:0', [[1, 9.0]])
        info = desk.tabs[tab] = {
            'symbol': tab, 'cycle': 60, 'indicators': [],
            'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                       'cells': [{'symbol': tab, 'indicators': []}]},
            'strategy': {'name': 'new'},
            'strategy_groups': {tab: [new_line]},
            'strategy_runner': new_runner,
            '_strat_live_gen': 4, '_strat_live_seq': 10,
        }
        desk._strategy_live_results = []
        desk._strategy_live_lock = threading.RLock()

        # 旧 runner / 旧 gen 的结果：丢弃 ✓
        desk._strategy_live_results.append(_live_item(
            tab, page, info, old_runner, 3, 9, old_line))
        desk.pushes.clear()
        desk._drain_strategy_results()
        assert 'editor:old:line:0' not in _indicator_keys(desk)
        assert info.get('strategy', {}).get('name') == 'new'

        # 同 runner / 同 gen 但旧 seq 的结果：丢弃 ✓
        desk._strategy_live_results.append(_live_item(
            tab, page, info, new_runner, 4, 9, old_line))
        desk.pushes.clear()
        desk._drain_strategy_results()
        assert 'editor:old:line:0' not in _indicator_keys(desk)

        # 当前 runner + 当前 gen + 当前 seq 的结果：正常应用 ✓
        desk._strategy_live_results.append(_live_item(
            tab, page, info, new_runner, 4, 10, new_line))
        desk.pushes.clear()
        desk._drain_strategy_results()
        assert 'editor:new:line:0' in _indicator_keys(desk)

        # 页面关闭后重建为新的 info：旧 info 的迟到结果不能推到新页 ✓
        old_info = info
        new_info = desk.tabs[tab] = {
            'symbol': tab, 'cycle': 60, 'indicators': [],
            'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                       'cells': [{'symbol': tab, 'indicators': []}]},
        }
        desk._strategy_live_results.append(_live_item(
            tab, page, old_info, new_runner, 4, 10, old_line))
        desk.pushes.clear()
        desk._drain_strategy_results()
        assert 'editor:old:line:0' not in _indicator_keys(desk)
        assert not new_info.get('strategy_groups')
    finally:
        desk.close()


def test_live_queue_after_remove_strategy_drops_old_tick(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        page = f'chart:{tab}'
        runner = object()
        old_line = _line('editor:old:line:0', [[1, 1.0]])
        info = desk.tabs[tab] = {
            'symbol': tab, 'cycle': 60, 'indicators': [],
            'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                       'cells': [{'symbol': tab, 'indicators': []}]},
            'strategy': {'name': 'old'},
            'strategy_items': [old_line],
            'strategy_groups': {tab: [old_line]},
            'strategy_runner': runner, '_strat_live_gen': 1,
            '_strat_live_seq': 1,
        }
        desk._strategy_live_results = []
        desk._strategy_live_lock = threading.RLock()
        assert desk._remove_strategy_of(tab) is True
        assert info['_strat_live_gen'] == 2
        desk._strategy_live_results.append(_live_item(
            tab, page, info, runner, 1, 1, old_line))
        desk.pushes.clear()
        desk._drain_strategy_results()
        assert 'strategy' not in info and 'strategy_groups' not in info
        assert 'editor:old:line:0' not in _indicator_keys(desk)
    finally:
        desk.close()


def test_watchdog_releases_heavy_jobs_once_and_late_job_does_not_double_dec(
        tmp_path, monkeypatch):
    from minibt.desk import strategy_overlay as _overlay

    desk = _desk(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(desk, 'strategy_timeout_seconds', lambda: 10.0)
        monkeypatch.setattr(_overlay, 'run_overlay',
                            lambda *a, **k: {'ok': True, 'items': [],
                                             'groups': {}})
        desk._heavy_jobs = 1
        desk._strat_jobs = {
            1: {'started': time.monotonic() - 20.0,
                'path': 'C:/tmp/slow.py', 'cls': 'Slow'},
        }
        desk._strat_blocked = {}
        desk._strategy_results = []
        desk._watch_strategy_jobs()
        assert desk._heavy_jobs == 0, '看门狗超时必须释放 heavy_jobs'
        assert not desk._strat_jobs
        assert 'C:/tmp/slow.py' in desk._strat_blocked

        # 超时后后台线程才结束：结果丢弃，且不能再次递减 heavy_jobs ✓
        desk._run_realtime_strategy_job(
            1, 'DCE.pp2701', 'C:/tmp/slow.py', type('Slow', (), {}),
            {'frame': None, 'symbol': 'DCE.pp2701'}, [], False,
            None, None, None, 60, {})
        assert desk._heavy_jobs == 0
        assert not desk._strategy_results

        # 正常完成的任务只递减一次，结果正常入队 ✓
        desk._heavy_jobs = 1
        desk._strat_jobs = {
            2: {'started': time.monotonic(),
                'path': 'C:/tmp/ok.py', 'cls': 'Ok'},
        }
        desk._run_realtime_strategy_job(
            2, 'DCE.pp2701', 'C:/tmp/ok.py', type('Ok', (), {}),
            {'frame': None, 'symbol': 'DCE.pp2701'}, [], False,
            None, None, None, 60, {})
        assert desk._heavy_jobs == 0
        assert len(desk._strategy_results) == 1
        assert desk._strategy_results[0]['job'] == 2
    finally:
        desk.close()


def _schedule_prepare_retry(desk, tmp_path, monkeypatch):
    from minibt.desk import personal as _pi
    from minibt.desk import strategy_overlay as _overlay

    class Strat:
        pass

    strategy_file = tmp_path / 'retry_strat.py'
    strategy_file.write_text('# fake\n', encoding='utf-8')
    monkeypatch.setattr(_pi, '_import_file',
                        lambda path: types.SimpleNamespace())
    monkeypatch.setattr(_overlay, 'classes_of',
                        lambda module: {'strategy': [Strat]})
    monkeypatch.setattr(desk, '_strategy_live_context',
                        lambda cls, sym='': (False, None, None))
    monkeypatch.setattr(desk, '_prepare_realtime_strategy',
                        lambda *a, **k: {'ok': False, 'retry': True,
                                         'error': 'K 线还没到齐'})
    tab = 'DCE.pp2701'
    page = f'chart:{tab}'
    info = desk.tabs[tab] = {'symbol': tab, 'cycle': 60,
                             'indicators': []}
    desk.pushes.clear()
    desk._on_editor_add_indicator({
        'path': str(strategy_file), '_preflight_done': True,
        'page': page, 'symbol': tab,
    })
    return tab, page, info, strategy_file


def test_prepare_retry_dropped_after_strategy_job_changes(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, page, info, strategy_file = _schedule_prepare_retry(
            desk, tmp_path, monkeypatch)
        assert len(desk._strategy_retries) == 1
        retry = desk._strategy_retries[0]
        job = int(info.get('_strat_job') or 0)
        assert retry['guard_job'] == job
        assert retry['payload'].get('_retry_job') == job

        # 模拟期间替换 / 删除策略：job 推进 → 旧重试被丢弃 ✓
        info['_strat_job'] = job + 1
        called = []
        orig_add = desk._on_editor_add_indicator
        monkeypatch.setattr(desk, '_on_editor_add_indicator',
                            lambda payload: called.append(dict(payload)))
        retry['at'] = 0.0
        desk._run_strategy_retries()
        assert called == []
        assert not desk._strategy_retries

        # internal 目标页校验：直接带着旧 `_retry_job` 调入口也会被丢弃 ✓
        orig_add({
            'path': str(strategy_file), '_preflight_done': True,
            'page': page, 'symbol': tab, '_retry_job': job,
        })
        assert info['_strat_job'] == job + 1
        assert called == []
    finally:
        desk.close()


def test_prepare_retry_still_runs_when_job_unchanged(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        _tab, _page, info, _file = _schedule_prepare_retry(
            desk, tmp_path, monkeypatch)
        assert len(desk._strategy_retries) == 1
        called = []
        monkeypatch.setattr(desk, '_on_editor_add_indicator',
                            lambda payload: called.append(dict(payload)))
        desk._strategy_retries[0]['at'] = 0.0
        desk._run_strategy_retries()
        assert len(called) == 1
        assert called[0].get('_retry') == 1
        assert called[0].get('_retry_job') == int(
            info.get('_strat_job') or 0)
        assert not desk._strategy_retries
    finally:
        desk.close()


def test_result_retry_dropped_after_delete(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        page = f'chart:{tab}'
        info = desk.tabs[tab] = {
            'symbol': tab, 'cycle': 60, 'indicators': [],
            'strategy': {'name': 'old'},
            'strategy_items': [],
            'strategy_groups': {},
            'strategy_runner': object(),
            '_strat_job': 3,
            '_strat_live_gen': 3,
        }
        old_line = _line('editor:old:line:0', [[1, 1.0]])
        item = {
            'job': 3, 'symbol': tab, 'path': 'C:/tmp/old.py',
            'cls': type('Old', (), {}),
            'prepared': {'symbol': tab, 'frames': [(tab, [])]},
            'result': {'ok': False,
                       'error': '策略缺少K线数据: NoneType'},
            'payload': {'page': page}, 'live': False,
        }
        desk._strategy_retries = []
        desk._apply_realtime_strategy_result(item)
        assert len(desk._strategy_retries) == 1
        retry = desk._strategy_retries[0]
        assert retry['guard_job'] == 3
        assert retry['payload'].get('_retry_job') == 3
        assert retry['payload'].get('_retry') == 1

        # 删除策略后（job 推进）旧重试不再执行 ✓
        assert desk._remove_strategy_of(tab, page=page) is True
        assert info['_strat_job'] == 4
        called = []
        monkeypatch.setattr(desk, '_on_editor_add_indicator',
                            lambda payload: called.append(payload))
        retry['at'] = 0.0
        desk._run_strategy_retries()
        assert called == []
        assert 'editor:old:line:0' not in _indicator_keys(desk)
    finally:
        desk.close()
