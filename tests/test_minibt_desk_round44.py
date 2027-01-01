"""第 44 轮：删除单个叠加只失效对应后台任务 ✓"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_remove_one_local_overlay_keeps_other_job_valid(
        tmp_path, monkeypatch):
    import os

    desk = _desk(tmp_path, monkeypatch)
    page = 'local:1'
    path_a = os.path.abspath('/tmp/a.py')
    path_b = os.path.abspath('/tmp/b.py')
    desk._local_overlays = {page: [
        {'key': 'ka', 'name': 'A', 'class': 'A', 'path': '/tmp/a.py',
         'items': [], 'groups': {}, 'symbol': 'x', 'page': page},
        {'key': 'kb', 'name': 'B', 'class': 'B', 'path': '/tmp/b.py',
         'items': [], 'groups': {}, 'symbol': 'x', 'page': page},
    ]}
    job_a = f'local:{page}:{path_a}|A'
    job_b = f'local:{page}:{path_b}|B'
    desk._overlay_jobs = {job_a: 1, job_b: 1}
    assert desk._remove_local_overlay('ka', page) is True
    assert desk._overlay_jobs[job_a] == 2       # 被删叠加的旧任务失效 ✓
    assert desk._overlay_jobs[job_b] == 1       # 另一个叠加的加载不受影响 ✓
    assert [item['key'] for item in desk._local_overlays[page]] == ['kb']
    desk.close()
