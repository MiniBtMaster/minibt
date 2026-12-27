"""P1-6：worker 交互优先队列 + 固定线程池 / Windows 低优先级。"""
from __future__ import annotations

import io
import threading
import time
from pathlib import Path


def test_worker_priority_queue_runs_interactive_before_batch(monkeypatch):
    from minibt.desk import worker as _worker

    monkeypatch.setenv('MINIBT_DESK_WORKER_THREADS', '1')
    server = _worker._Server(io.StringIO())
    started = threading.Event()
    release = threading.Event()
    order: list[str] = []
    finished = threading.Event()

    def fake_run(req_id, op, args):
        order.append(op)
        if op == 'catalog_compute' and not started.is_set():
            started.set()
            release.wait(3.0)
        if len(order) >= 3:
            finished.set()

    server._run_request = fake_run
    try:
        server.handle_line('{"id":"b","op":"catalog_compute","args":{}}')
        assert started.wait(2.0)
        # 低优先级先入队，高优先级后入队；等第一个任务释放后
        # 线程池应优先取高优先级 ✓
        server.handle_line('{"id":"l2","op":"catalog_compute","args":{}}')
        server.handle_line('{"id":"h","op":"indicator_compute","args":{}}')
        release.set()
        assert finished.wait(3.0)
        assert order == ['catalog_compute', 'indicator_compute',
                         'catalog_compute']
    finally:
        release.set()
        server.emit({'type': 'noop'})


def test_worker_thread_pool_lets_interactive_run_while_batch_busy(monkeypatch):
    from minibt.desk import worker as _worker

    monkeypatch.setenv('MINIBT_DESK_WORKER_THREADS', '2')
    server = _worker._Server(io.StringIO())
    low_started = threading.Event()
    low_release = threading.Event()
    high_done = threading.Event()
    low_done = threading.Event()
    seen: list[str] = []
    lock = threading.Lock()

    def fake_run(req_id, op, args):
        with lock:
            seen.append(op)
        if op == 'catalog_compute' and not low_started.is_set():
            low_started.set()
            low_release.wait(3.0)
            low_done.set()
        elif op == 'indicator_compute':
            high_done.set()

    server._run_request = fake_run
    try:
        server.handle_line('{"id":"low1","op":"catalog_compute","args":{}}')
        assert low_started.wait(2.0)
        server.handle_line('{"id":"high","op":"indicator_compute","args":{}}')
        assert high_done.wait(2.0), '交互计算不应被批量计算阻塞'
        assert not low_done.is_set()
        low_release.set()
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not low_done.is_set():
            time.sleep(0.01)
        assert low_done.is_set()
        assert 'indicator_compute' in seen
        assert len(server._pool) == 2
    finally:
        low_release.set()


def test_worker_uses_below_normal_priority_on_windows():
    source = (Path(__file__).resolve().parents[1] / 'minibt' / 'desk' /
              'worker.py').read_text(encoding='utf-8')
    assert 'BELOW_NORMAL_PRIORITY_CLASS' in source
    assert 'MINIBT_DESK_WORKER_NORMAL_PRIORITY' in source
    assert 'OP_PRIORITY' in source
    assert 'PriorityQueue' in source
