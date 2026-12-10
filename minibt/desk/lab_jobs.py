"""策略实验室后台任务（可强制终止）

长任务放到独立进程执行。相比线程：
- 进程可以被 ``terminate()`` 真正停止；
- 任务崩溃不会拖死 desk 主进程；
- 通过 ``multiprocessing.Queue`` 回传 stage / result / error。

代价是进程启动比线程慢一点，适合策略回测 / 优化 / WF 这类秒级以上任务。
"""
from __future__ import annotations

import multiprocessing as mp
import time
import uuid
from queue import Empty

__all__ = ['JobManager', 'get_manager', 'set_progress_queue',
           'emit_progress', 'progress_callback']

# 子进程里的进度队列（set_progress_queue 注入）
_progress_queue = None


def set_progress_queue(queue):
    global _progress_queue
    _progress_queue = queue


def emit_progress(percent: float, stage: str = '') -> None:
    if _progress_queue is None:
        return
    try:
        _progress_queue.put({'progress': float(percent),
                             'stage': str(stage or '')})
    except Exception:                                        # noqa: BLE001
        pass


def progress_callback(n_trials: int = 100):
    """Optuna callback → job 进度；不在 job 里时返回 None。"""
    if _progress_queue is None:
        return None
    total = max(1, int(n_trials or 100))

    def callback(study, trial):
        number = int(getattr(trial, 'number', 0)) + 1
        emit_progress(min(99.0, number / total * 100.0),
                      f'trial {number}/{total}')

    return callback


def _worker(name: str, payload: dict, queue) -> None:
    """子进程入口：执行 lab 命令，把 stage / result 写回队列。"""
    from . import lab_api

    set_progress_queue(queue)
    try:
        if name == 'lab_downstream':
            parts = payload.get('parts') or {}
            result = {}
            for key in ('overfit', 'scan', 'walkforward'):
                queue.put({'stage': key})
                result[key] = lab_api.dispatch(
                    'lab_' + key, parts.get(key) or {})
        else:
            queue.put({'stage': name})
            result = lab_api.dispatch(name, payload)
        queue.put({'ok': True, 'result': result})
    except Exception as error:                                   # noqa: BLE001
        import traceback
        queue.put({'ok': False,
                   'error': f'{type(error).__name__}: {error}',
                   'traceback': traceback.format_exc()})


class Job:
    def __init__(self, name: str, payload: dict):
        self.id = uuid.uuid4().hex[:12]
        self.name = name
        self.payload = payload
        self.stage = ''
        self.progress = 0.0
        self.started = time.time()
        self.finished = 0.0
        self.status = 'queued'
        self.result = None
        self.error = ''
        self.cancel = False
        self.stages: list[dict] = []
        self.queue = None
        self.process = None


class JobManager:
    def __init__(self):
        self._jobs: dict[str, Job] = {}

    def start(self, name: str, payload: dict | None = None) -> Job:
        job = Job(name, dict(payload or {}))
        self._jobs[job.id] = job
        # spawn 在 Windows / pywebview 下最稳；避免 fork 复制 UI 状态
        context = mp.get_context('spawn')
        queue = context.Queue()
        process = context.Process(
            target=_worker, args=(name, job.payload, queue), daemon=True,
            name=f'minibt-lab-{job.id}')
        job.queue = queue
        job.process = process
        process.start()
        job.status = 'running'
        return job

    def _drain(self, job: Job) -> None:
        """读取队列里的 stage / result（不阻塞）。"""
        if job.queue is None:
            return
        while True:
            try:
                message = job.queue.get_nowait()
            except Empty:
                break
            except (EOFError, OSError):
                break
            if not isinstance(message, dict):
                continue
            if 'progress' in message:
                job.progress = float(message.get('progress') or 0)
            if 'stage' in message:
                job.stage = str(message.get('stage') or '')
                job.stages.append({'stage': job.stage,
                                   'progress': float(
                                       message.get('progress')
                                       or job.progress or 0)})
                job.stages = job.stages[-30:]
            if message.get('ok') is True:
                job.result = message.get('result')
                job.status = 'done'
                job.finished = time.time()
            elif message.get('ok') is False:
                job.error = str(message.get('error') or '后台任务失败')
                job.status = 'failed'
                job.finished = time.time()

    def status(self, job_id: str) -> dict:
        job = self._jobs.get(str(job_id))
        if job is None:
            raise ValueError(f'找不到任务 {job_id}')
        self._drain(job)
        if job.status in ('queued', 'running') and job.process is not None:
            if job.cancel:
                job.status = 'cancelling'
            elif not job.process.is_alive():
                # 进程结束但队列消息还没读到：再等一小会儿
                self._drain(job)
                if job.status == 'running':
                    job.status = 'failed'
                    job.error = f'后台进程异常退出（exitcode={job.process.exitcode}）'
                    job.finished = time.time()
        elapsed = round(max(0.0, (job.finished or time.time())
                            - job.started), 2)
        progress = int(job.progress or 0)
        if job.name == 'lab_downstream':
            progress = {'overfit': 0, 'scan': 34,
                        'walkforward': 67}.get(job.stage, 0)
        if job.status == 'done':
            progress = 100
        payload = {
            'id': job.id, 'name': job.name, 'status': job.status,
            'stage': job.stage, 'elapsed': elapsed, 'error': job.error,
            'progress': progress, 'stages': job.stages[-20:],
        }
        if job.status == 'done':
            payload['result'] = job.result
        return payload

    def cancel(self, job_id: str) -> dict:
        job = self._jobs.get(str(job_id))
        if job is None:
            raise ValueError(f'找不到任务 {job_id}')
        job.cancel = True
        if job.process is not None and job.process.is_alive():
            job.process.terminate()
            job.process.join(timeout=2)
        job.status = 'cancelled'
        job.finished = time.time()
        return {'id': job.id, 'status': job.status}


_manager: JobManager | None = None


def get_manager() -> JobManager:
    global _manager
    if _manager is None:
        _manager = JobManager()
    return _manager
