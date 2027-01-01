# coding: utf-8
"""第 83 轮回归：本地图表策略后台任务按页隔离、删除 / 换策略可作废 ✓"""
from __future__ import annotations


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
    return desk


def test_local_job_key_page_or_name():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    assert desk._local_strategy_job_key('pta', 'local:1') == 'local:1'
    assert desk._local_strategy_job_key('pta', 'local:2') == 'local:2'
    # page='' 的旧调用 / 旧测试保持按 CSV 名兼容 ✓
    assert desk._local_strategy_job_key('pta', '') == 'pta'


def test_clear_page_cancels_inflight_job_without_record_and_keeps_other_page(
        tmp_path, monkeypatch):
    from minibt.desk import strategy_overlay as _overlay

    desk = _desk(tmp_path, monkeypatch)
    try:
        desk._local_strategies = {}
        desk._local_cell_names = {0: 'pta'}
        desk._local_strategy_jobs = {
            'local:1': 5, 'local:2': 6, 'pta': 4,
        }
        desk._local_strategy_done = {'pta': {1}}
        removed = desk._clear_local_page_strategies('pta', page='local:1')
        assert removed == []
        assert 'local:1' not in desk._local_strategy_jobs
        assert 'pta' not in desk._local_strategy_jobs
        assert 'local:2' in desk._local_strategy_jobs, '其它本地页任务不能误杀'
        assert 'pta' not in desk._local_strategy_done

        # 被作废的旧任务即使随后才跑，也不会调用策略计算 / 写状态 ✓
        calls = []
        monkeypatch.setattr(_overlay, 'run_overlay',
                            lambda *a, **k: calls.append(a) or {
                                'ok': True, 'items': [], 'groups': {}})
        desk._run_local_strategy_overlay(
            'pta', 0, 'C:/tmp/s.py', type('S', (), {}), [],
            5, 'local:1', [], False)
        assert calls == []
        assert not desk._local_strategies
    finally:
        desk.close()


def test_same_page_newer_job_drops_old_local_result(tmp_path, monkeypatch):
    from minibt.desk import strategy_overlay as _overlay

    desk = _desk(tmp_path, monkeypatch)
    try:
        desk._local_strategies = {}
        desk._local_cell_names = {0: 'pta'}
        desk._local_strategy_jobs = {'local:1': 6}
        calls = []
        monkeypatch.setattr(_overlay, 'run_overlay',
                            lambda *a, **k: calls.append(a) or {
                                'ok': True, 'items': [], 'groups': {}})
        desk._run_local_strategy_overlay(
            'pta', 0, 'C:/tmp/s.py', type('S', (), {}), [],
            5, 'local:1', [], False)
        assert calls == []
        assert not desk._local_strategies
    finally:
        desk.close()


def test_remove_local_strategy_cancels_job_without_record(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        desk._local_strategies = {}
        desk._local_pages = {'local:1': {0: 'pta'}}
        desk._local_strategy_jobs = {
            'local:1': 7, 'local:2': 8, 'pta': 3,
        }
        desk._local_strategy_done = {'pta': {1}}
        # 没记录（策略还没算完）也要能作废对应页 / CSV 的后台任务 ✓
        assert desk._remove_local_strategy('pta') is False
        assert 'local:1' not in desk._local_strategy_jobs
        assert 'pta' not in desk._local_strategy_jobs
        assert 'local:2' in desk._local_strategy_jobs, '其它本地页任务不能误杀'
        assert 'pta' not in desk._local_strategy_done
    finally:
        desk.close()


def test_remove_local_strategy_with_record_cancels_page_job(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        line = {'key': 'editor:old:line:0', 'label': 'old',
                'kind': 'line', 'data': [[1, 1.0]]}
        desk._local_strategies = {
            'local:1': {
                'name': 'old', 'path': 'C:/tmp/old.py', 'page': 'local:1',
                'symbol': 'pta', 'groups': {'pta': [line]},
                'items': [line], 'params': {}, 'paramMeta': {},
            },
        }
        desk._local_strategy_of = {'local:1': 'old'}
        desk._local_cell_names = {0: 'pta'}
        desk._local_pages = {'local:1': {0: 'pta'}}
        desk._local_strategy_jobs = {
            'local:1': 9, 'local:2': 10, 'pta': 2,
        }
        assert desk._remove_local_strategy('local:1') is True
        assert 'local:1' not in desk._local_strategy_jobs
        assert 'pta' not in desk._local_strategy_jobs
        assert 'local:2' in desk._local_strategy_jobs, '其它本地页任务不能误杀'
        assert 'local:1' not in desk._local_strategies
    finally:
        desk.close()
