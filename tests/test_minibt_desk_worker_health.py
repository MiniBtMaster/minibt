"""A6：指标进程池状态 / 重启 / 指标错误随补丁下发 ✓"""
from __future__ import annotations

import pytest

from minibt.desk import user_prefs
from minibt.desk import worker as worker_mod
from minibt.desk.app import Desk, _attach_indicator_errors


def test_classify_worker_status_variants():
    row = worker_mod.classify_worker_status(None, warm_started=True)
    assert row['status'] == 'starting'
    assert '预热' in row['reason']

    row = worker_mod.classify_worker_status({
        'name': 'compute', 'alive': True, 'pid': 12,
        'pending': 1, 'restarts': 0,
    })
    assert row['status'] == 'ok'
    assert row['reason'] == ''

    row = worker_mod.classify_worker_status({
        'name': 'compute', 'alive': False, 'closed': True,
        'restarts': 2, 'status': 'down', 'reason': 'worker 已退出',
    })
    assert row['status'] == 'down'
    assert '退出' in row['reason']


def test_worker_pool_status_overall(monkeypatch):
    monkeypatch.setattr(worker_mod, 'worker_health', lambda: {
        'compute': {'name': 'compute', 'alive': False,
                    'status': 'down', 'reason': 'boom'},
    })
    status = worker_mod.worker_pool_status()
    assert status['overall'] == 'down'
    assert status['workers']['compute']['reason'] == 'boom'

    monkeypatch.setattr(worker_mod, 'worker_health', lambda: {
        'compute': {'name': 'compute', 'alive': True, 'status': 'ok'},
    })
    status = worker_mod.worker_pool_status()
    assert status['overall'] == 'ok'


def test_restart_shared_worker_closes_old_and_starts_new(monkeypatch):
    old = type('Old', (), {
        'closed': False,
        'alive': lambda self: True,
        'close': lambda self: setattr(self, 'closed', True),
    })()
    new = type('New', (), {'alive': lambda self: True})()
    saved = (dict(worker_mod._SHARED_WORKERS),
             dict(worker_mod._SHARED_RESTARTS),
             dict(worker_mod._SHARED_KWARGS))
    try:
        worker_mod._SHARED_WORKERS.clear()
        worker_mod._SHARED_RESTARTS.clear()
        worker_mod._SHARED_KWARGS.clear()
        worker_mod._SHARED_WORKERS['compute'] = old
        worker_mod._SHARED_KWARGS['compute'] = {'startup_timeout': 1.0}
        monkeypatch.setattr(worker_mod, 'shared_worker',
                            lambda name, **kwargs: new)
        result = worker_mod.restart_shared_worker('compute')
        assert result is new
        assert old.closed is True
        assert worker_mod._SHARED_RESTARTS['compute'] == 1
        assert worker_mod._SHARED_WORKERS.get('compute') is None
    finally:
        worker_mod._SHARED_WORKERS.clear()
        worker_mod._SHARED_WORKERS.update(saved[0])
        worker_mod._SHARED_RESTARTS.clear()
        worker_mod._SHARED_RESTARTS.update(saved[1])
        worker_mod._SHARED_KWARGS.clear()
        worker_mod._SHARED_KWARGS.update(saved[2])


def test_attach_indicator_errors_payload():
    payload = {'items': []}
    _attach_indicator_errors(
        payload,
        {'tv:MACD': 'ValueError: boom'},
        [{'key': 'tv:MACD', 'params': {'fast': 12}}],
    )
    assert payload['errors'] == {'tv:MACD': 'ValueError: boom'}
    assert payload['errorParams']['tv:MACD'] == {'fast': 12}
    _attach_indicator_errors(payload, {}, [])
    assert 'errors' not in payload
    assert 'errorParams' not in payload


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    instance = Desk(offline=True)
    instance._booted = True
    instance.patches = []
    instance.logs = []
    instance.push = instance.patches.append
    instance.push_log = lambda text, level='info': instance.logs.append(
        (level, text))
    return instance


def test_desk_worker_status_and_restart_commands(desk, monkeypatch):
    monkeypatch.setattr('minibt.desk.worker.worker_pool_status', lambda **k: {
        'overall': 'ok', 'workers': {
            'compute': {'name': 'compute', 'status': 'ok', 'alive': True,
                        'pid': 123, 'pending': 0, 'restarts': 0,
                        'reason': ''},
        }, 'patrol': {},
    })
    status = desk._on_worker_status({})
    assert status['overall'] == 'ok'
    assert status['mode'] in ('process', 'thread')
    patch = next(row for row in desk.patches
                 if row.get('type') == 'worker_status')
    assert patch['workers']['compute']['pid'] == 123

    restarted = []
    monkeypatch.setattr('minibt.desk.worker.restart_shared_worker',
                        lambda name, **kwargs: restarted.append(name))
    desk._on_worker_restart({'name': 'compute'})
    assert restarted == ['compute']
    assert any(row.get('type') == 'toast' and '重启' in str(row.get('text'))
               for row in desk.patches)
    assert any('已重启指标进程' in text for _level, text in desk.logs)
