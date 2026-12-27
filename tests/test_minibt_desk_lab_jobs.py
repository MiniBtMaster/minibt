"""C3 统一研究任务队列：排队 / 内存预留 / 取消 / 重启恢复 ✓"""
from __future__ import annotations

import time

import pytest

from minibt.desk import lab_api, lab_jobs


def _verdict_payload() -> dict:
    return {
        'backtest': {'trades': 50, 'sharpe': 1.2, 'drawdown': -0.1},
        'overfit': {'dsr': {'dsr': 0.97}, 'pbo': {'pbo': 0.05}},
        'scan': {'plateau': {'verdict': 'plateau', 'ratio': 0.7}},
        'walkforward': {'summary': {
            'sharpe': 0.8, 'n_windows': 6, 'positive_window_ratio': 0.6}},
    }


def _fake_launch(manager: lab_jobs.JobManager):
    launched = []

    def launch(job):
        launched.append(job.id)
        job.status = 'running'
        job.launched = time.time()
        job.process = None
        job.queue = None

    manager._launch_locked = launch
    return launched


def test_estimate_memory_mb_explicit_rows_and_base():
    assert lab_jobs.estimate_memory_mb({'memory_mb': 123}) == 123.0
    assert lab_jobs.estimate_memory_mb({}) >= 32.0
    rows = [{'x': index} for index in range(20000)]
    assert lab_jobs.estimate_memory_mb({'rows': rows}) > 32.0


def test_queue_orders_and_packs_within_memory_budget(tmp_path):
    manager = lab_jobs.JobManager(
        tmp_path / 'jobs.json', max_concurrent=4, memory_budget_mb=64,
        scheduler=False)
    launched = _fake_launch(manager)
    first = manager.start('lab_verdict', {
        **_verdict_payload(), 'memory_mb': 50})
    second = manager.start('lab_verdict', {
        **_verdict_payload(), 'memory_mb': 20})
    third = manager.start('lab_verdict', {
        **_verdict_payload(), 'memory_mb': 10})
    queue = manager.list_jobs()
    statuses = {item['id']: item for item in queue['jobs']}
    assert statuses[first.id]['status'] == 'running'
    assert statuses[second.id]['status'] == 'queued'
    assert statuses[second.id]['queue_position'] == 1
    assert statuses[third.id]['status'] == 'running'
    assert queue['config']['running'] == 2
    assert queue['config']['queued'] == 1
    assert queue['config']['running_memory_mb'] == pytest.approx(60.0)
    assert launched == [first.id, third.id]
    # 第一个完成后释放 50MB → 第二个可以启动
    first.status = 'done'
    first.finished = time.time()
    queue = manager.pump()
    statuses = {item['id']: item for item in queue['jobs']}
    assert statuses[second.id]['status'] == 'running'
    assert statuses[first.id]['status'] == 'done'
    assert queue['config']['queued'] == 0
    assert launched == [first.id, third.id, second.id]


def test_queue_respects_max_concurrent(tmp_path):
    manager = lab_jobs.JobManager(
        tmp_path / 'jobs.json', max_concurrent=1,
        memory_budget_mb=2048, scheduler=False)
    launched = _fake_launch(manager)
    first = manager.start('lab_verdict', {**_verdict_payload(),
                                          'memory_mb': 16})
    second = manager.start('lab_verdict', {**_verdict_payload(),
                                           'memory_mb': 16})
    statuses = {item['id']: item for item in manager.list_jobs()['jobs']}
    assert statuses[first.id]['status'] == 'running'
    assert statuses[second.id]['status'] == 'queued'
    first.status = 'done'
    manager.pump()
    statuses = {item['id']: item for item in manager.list_jobs()['jobs']}
    assert statuses[second.id]['status'] == 'running'
    assert launched == [first.id, second.id]


def test_cancel_queued_and_restart_marks_interrupted(tmp_path):
    jobs_file = tmp_path / 'jobs.json'
    manager = lab_jobs.JobManager(
        jobs_file, max_concurrent=1, memory_budget_mb=2048,
        scheduler=False)
    _fake_launch(manager)
    first = manager.start('lab_verdict', {**_verdict_payload(),
                                          'memory_mb': 16})
    second = manager.start('lab_verdict', {**_verdict_payload(),
                                           'memory_mb': 16})
    cancelled = manager.cancel(second.id)
    assert cancelled['status'] == 'cancelled'
    status = manager.status(second.id)
    assert status['status'] == 'cancelled'
    assert status['resumable'] is True
    # 模拟应用重启：running 的任务变成 interrupted，payload 保留可恢复
    restarted = lab_jobs.JobManager(
        jobs_file, scheduler=False)
    statuses = {item['id']: item for item in restarted.list_jobs()['jobs']}
    assert statuses[first.id]['status'] == 'interrupted'
    assert statuses[first.id]['interrupted'] is True
    assert statuses[first.id]['resumable'] is True
    assert '重启' in statuses[first.id]['error']
    assert statuses[second.id]['status'] == 'cancelled'


def test_lab_job_queue_api_list_resume_configure_and_clear(
        tmp_path, monkeypatch):
    jobs_file = tmp_path / 'jobs.json'
    manager = lab_jobs.JobManager(
        jobs_file, max_concurrent=1, memory_budget_mb=2048,
        scheduler=False)
    _fake_launch(manager)
    interrupted = manager.start('lab_verdict', {
        **_verdict_payload(), 'memory_mb': 16})
    # 关闭 fake launch 前先持久化 completed / interrupted 状态
    interrupted.status = 'running'
    manager._persist()
    restarted = lab_jobs.JobManager(jobs_file, scheduler=False)
    monkeypatch.setattr(lab_jobs, '_manager', restarted)
    listed = lab_api.dispatch('lab_job_queue', {'action': 'list'})
    assert listed['config']['max_concurrent'] == 1
    target = next(item for item in listed['jobs']
                  if item['id'] == interrupted.id)
    assert target['status'] == 'interrupted'
    assert target['memory_mb'] == pytest.approx(16.0)
    resumed = lab_api.dispatch('lab_job_queue', {
        'action': 'resume', 'id': interrupted.id})
    new_id = resumed['job']['id']
    assert new_id != interrupted.id
    assert resumed['job']['resumed_from'] == interrupted.id
    for _ in range(200):
        status = lab_api.dispatch('lab_job_status', {'id': new_id})
        if status['status'] in ('done', 'failed'):
            break
        time.sleep(0.05)
    assert status['status'] == 'done'
    assert status['result']['verdict'] == 'pass'
    listed = lab_api.dispatch('lab_job_queue', {'action': 'list'})
    old = next(item for item in listed['jobs']
               if item['id'] == interrupted.id)
    assert old['resumed_by'] == new_id
    configured = lab_api.dispatch('lab_job_queue', {
        'action': 'configure', 'max_concurrent': 3,
        'memory_budget_mb': 512})
    assert configured['config']['max_concurrent'] == 3
    assert configured['config']['memory_budget_mb'] == 512
    cleared = lab_api.dispatch('lab_job_queue', {'action': 'clear'})
    assert cleared['removed'] >= 1
    assert all(item['status'] != 'done' for item in cleared['jobs'])
    with pytest.raises(ValueError, match='未知 action'):
        lab_api.dispatch('lab_job_queue', {'action': 'nope'})
    with pytest.raises(ValueError, match='找不到任务'):
        lab_api.dispatch('lab_job_queue', {'action': 'resume', 'id': 'missing'})
