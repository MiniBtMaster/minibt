"""策略实验室统一后台任务队列（可取消 / 资源预留 / 重启恢复）

长任务放到独立进程执行（spawn，Windows / pywebview 最稳）：

* 进程可以被 ``terminate()`` 真正停止；
* 任务崩溃不会拖死 desk 主进程；
* 通过 ``multiprocessing.Queue`` 回传 stage / result / error；
* 统一队列按 ``max_concurrent`` 与 ``memory_budget_mb`` 调度；
  启动前根据 payload 里的数据文件 / 行数估算并预留内存；
* 任务状态持久化到 JSON，应用重启后未完成任务标为 ``interrupted``，
  可经 ``resume(job_id)`` 重新入队。
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import threading
import time
import uuid
from pathlib import Path
from queue import Empty

__all__ = [
    'JobManager', 'Job', 'get_manager', 'set_manager', 'set_progress_queue',
    'emit_progress', 'progress_callback', 'estimate_memory_mb',
    'default_jobs_file', 'DEFAULT_MAX_CONCURRENT', 'DEFAULT_MEMORY_MB',
    'auto_max_concurrent', 'auto_memory_budget_mb',
]

#: 兜底值（拿不到 CPU 核数 / 物理内存时才用）
DEFAULT_MAX_CONCURRENT = 2
DEFAULT_MEMORY_MB = 2048.0
#: ★ 老版本**写死**的默认值（2 并发 / 2GB 预算）：持久化里如果还是这两个
#:   数 → 说明用户没自定义过，按机器规格自动算（内存很足时别再白限制 ✗）
LEGACY_DEFAULT_MAX_CONCURRENT = 2
LEGACY_DEFAULT_MEMORY_MB = 2048.0


def auto_max_concurrent() -> int:
    """默认并发：按 CPU 核数自动定（老版写死 2 → 16 核机器也只跑 2 个 ✗）"""
    try:
        cpus = int(os.cpu_count() or 0)
    except Exception:                                    # noqa: BLE001
        cpus = 0
    if cpus <= 0:
        return DEFAULT_MAX_CONCURRENT
    return int(max(2, min(8, cpus // 2)))


def auto_memory_budget_mb() -> float:
    """默认内存预算：按**物理内存**自动定（总内存一半、最少 2GB、上限 64GB）✓"""
    total = 0
    try:
        from . import diagnostics as _diag
        total = int(_diag.total_memory_mb() or 0)
    except Exception:                                    # noqa: BLE001
        total = 0
    if total <= 0:
        return DEFAULT_MEMORY_MB
    return float(max(DEFAULT_MEMORY_MB, min(total * 0.5, 65536.0)))


def _legacy_default(value, legacy) -> bool:
    """持久化里的值是不是「老版本写死的默认」→ 当没自定义过 ✓"""
    if value is None:
        return False
    try:
        return abs(float(value) - float(legacy)) < 1e-6
    except (TypeError, ValueError):
        return False
DEFAULT_BASE_MEMORY_MB = 32.0
TERMINAL_STATUSES = ('done', 'failed', 'cancelled')
RESUMABLE_STATUSES = ('interrupted', 'failed', 'cancelled')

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


def default_jobs_file() -> str:
    override = os.environ.get('MINIBT_LAB_JOBS_FILE')
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(os.path.expanduser('~'), '.minibt', 'desk',
                        'lab_jobs.json')


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except (TypeError, ValueError):
        return int(default)


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name) or default)
    except (TypeError, ValueError):
        return float(default)


def _iter_paths(value, depth: int = 0):
    """尽力从 payload 里找出现有文件（估算数据规模用）✓"""
    if depth > 8:
        return
    if isinstance(value, str):
        text = value.strip()
        if (text and len(text) < 500 and '\n' not in text
                and '\r' not in text and os.path.isfile(text)):
            yield text
        return
    if isinstance(value, dict):
        for item in value.values():
            yield from _iter_paths(item, depth + 1)
        return
    if isinstance(value, (list, tuple)):
        for item in list(value)[:200]:
            yield from _iter_paths(item, depth + 1)


def _payload_rows(value, depth: int = 0) -> int:
    if depth > 8:
        return 0
    if isinstance(value, dict):
        total = 0
        for key, item in value.items():
            if key in ('rows', 'records') and isinstance(item, list):
                total += len(item)
            elif isinstance(item, (dict, list, tuple)):
                total += _payload_rows(item, depth + 1)
        return total
    if isinstance(value, (list, tuple)):
        return sum(_payload_rows(item, depth + 1)
                   for item in list(value)[:200])
    return 0


def estimate_memory_mb(payload) -> float:
    """按显式 memory_mb 或数据文件大小 / 行数估算任务所需内存（MB）✓"""
    explicit = None
    if isinstance(payload, dict):
        for key in ('memory_mb', 'memory_limit_mb', 'estimated_memory_mb'):
            value = payload.get(key)
            if value is None:
                continue
            try:
                explicit = float(value)
                break
            except (TypeError, ValueError):
                continue
    if explicit is not None and explicit > 0:
        return round(max(1.0, explicit), 2)
    total_bytes = 0
    for path in _iter_paths(payload):
        try:
            total_bytes += os.path.getsize(path)
        except OSError:
            continue
    rows = _payload_rows(payload)
    estimated = (total_bytes / (1024.0 * 1024.0)) * 6.0 + rows * 0.002
    return round(max(DEFAULT_BASE_MEMORY_MB, estimated), 2)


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
    def __init__(self, name: str, payload: dict, *,
                 memory_mb: float | None = None):
        self.id = uuid.uuid4().hex[:12]
        self.name = name
        self.payload = dict(payload or {})
        self.stage = ''
        self.progress = 0.0
        self.created = time.time()
        self.started = self.created
        self.launched = 0.0
        self.finished = 0.0
        self.status = 'queued'
        self.result = None
        self.error = ''
        self.cancel = False
        self.stages: list[dict] = []
        self.queue = None
        self.process = None
        self.memory_mb = float(
            memory_mb if memory_mb is not None
            else estimate_memory_mb(self.payload))
        self.interrupted = False
        self.resumed_from = ''
        self.resumed_by = ''

    def to_record(self) -> dict:
        record = {
            'id': self.id, 'name': self.name, 'payload': self.payload,
            'stage': self.stage, 'progress': float(self.progress or 0.0),
            'created': self.created, 'started': self.started,
            'launched': self.launched, 'finished': self.finished,
            'status': self.status, 'error': self.error,
            'memory_mb': float(self.memory_mb or 0.0),
            'stages': self.stages[-20:], 'interrupted': self.interrupted,
            'resumed_from': self.resumed_from,
            'resumed_by': self.resumed_by,
        }
        if self.result is not None and self.status == 'done':
            try:
                encoded = json.dumps(self.result, ensure_ascii=False,
                                     default=str)
                if len(encoded) <= 200_000:
                    record['result'] = self.result
            except Exception:                                    # noqa: BLE001
                pass
        return record

    @classmethod
    def from_record(cls, record: dict) -> 'Job':
        job = cls(
            str(record.get('name') or ''),
            record.get('payload') if isinstance(record.get('payload'), dict)
            else {}, memory_mb=float(record.get('memory_mb') or 0.0) or None)
        job.id = str(record.get('id') or job.id)
        job.stage = str(record.get('stage') or '')
        job.progress = float(record.get('progress') or 0.0)
        job.created = float(record.get('created') or job.created)
        job.started = float(record.get('started') or job.created)
        job.launched = float(record.get('launched') or 0.0)
        job.finished = float(record.get('finished') or 0.0)
        job.status = str(record.get('status') or 'queued')
        job.error = str(record.get('error') or '')
        job.stages = list(record.get('stages') or [])[-20:]
        job.interrupted = bool(record.get('interrupted'))
        job.resumed_from = str(record.get('resumed_from') or '')
        job.resumed_by = str(record.get('resumed_by') or '')
        if job.status in ('queued', 'running', 'cancelling'):
            job.status = 'interrupted'
            job.interrupted = True
            job.error = '应用重启，任务中断（可重试恢复）'
            job.finished = job.finished or time.time()
        if 'result' in record:
            job.result = record.get('result')
        return job


class JobManager:
    def __init__(self, jobs_file: str | Path | None = None, *,
                 max_concurrent: int | None = None,
                 memory_budget_mb: float | None = None,
                 scheduler: bool = True):
        self.jobs_file = Path(jobs_file or default_jobs_file())
        persisted_config, records = self._read_file()
        # ★ 顺序：显式参数 > 环境变量 > 持久化（老版写死的 2 / 2048 不算）> 自动 ✓
        stored_concurrent = persisted_config.get('max_concurrent')
        if _legacy_default(stored_concurrent,
                           LEGACY_DEFAULT_MAX_CONCURRENT):
            stored_concurrent = None
        stored_memory = persisted_config.get('memory_budget_mb')
        if _legacy_default(stored_memory, LEGACY_DEFAULT_MEMORY_MB):
            stored_memory = None
        self.max_concurrent = int(
            max_concurrent if max_concurrent is not None
            else _env_int(
                'MINIBT_LAB_MAX_CONCURRENT',
                stored_concurrent if stored_concurrent is not None
                else auto_max_concurrent()))
        self.memory_budget_mb = float(
            memory_budget_mb if memory_budget_mb is not None
            else _env_float(
                'MINIBT_LAB_MEMORY_MB',
                stored_memory if stored_memory is not None
                else auto_memory_budget_mb()))
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        for record in records:
            if not isinstance(record, dict):
                continue
            try:
                job = Job.from_record(record)
            except Exception:                                    # noqa: BLE001
                continue
            if job.id:
                self._jobs[job.id] = job
        self._thread: threading.Thread | None = None
        if scheduler:
            self._thread = threading.Thread(
                target=self._scheduler, name='minibt-lab-jobs', daemon=True)
            self._thread.start()

    # ------------------------------------------------------------ 持久化
    def _read_file(self) -> tuple[dict, list]:
        try:
            if not self.jobs_file.is_file():
                return {}, []
            data = json.loads(self.jobs_file.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError, ValueError):
            return {}, []
        if isinstance(data, list):
            return {}, data
        if not isinstance(data, dict):
            return {}, []
        records = data.get('jobs') if isinstance(data.get('jobs'), list) else []
        config = data.get('config') if isinstance(data.get('config'), dict) else {}
        return config, records

    def _persist(self) -> None:
        """持久化任务状态（原子写；失败不影响主流程）✓"""
        try:
            self.jobs_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                'version': 1,
                'saved_at': time.time(),
                'config': {
                    'max_concurrent': int(self.max_concurrent),
                    'memory_budget_mb': float(self.memory_budget_mb),
                },
                'jobs': [job.to_record() for job in self._jobs.values()],
            }
            temp = self.jobs_file.with_name(self.jobs_file.name + '.tmp')
            temp.write_text(json.dumps(
                payload, ensure_ascii=False, default=str), encoding='utf-8')
            os.replace(temp, self.jobs_file)
        except Exception:                                        # noqa: BLE001
            pass

    # ------------------------------------------------------------ 调度
    def _scheduler(self) -> None:
        while not self._stop.wait(0.2):
            try:
                with self._lock:
                    self._pump_locked()
            except Exception:                                    # noqa: BLE001
                continue

    def _launch_locked(self, job: Job) -> None:
        try:
            # spawn 在 Windows / pywebview 下最稳；避免 fork 复制 UI 状态
            context = mp.get_context('spawn')
            queue = context.Queue()
            process = context.Process(
                target=_worker, args=(job.name, job.payload, queue),
                daemon=True, name=f'minibt-lab-{job.id}')
            job.queue = queue
            job.process = process
            process.start()
        except Exception as error:                               # noqa: BLE001
            job.status = 'failed'
            job.error = f'{type(error).__name__}: {error}'
            job.finished = time.time()
            return
        job.launched = time.time()
        job.status = 'running'
        job.progress = 0.0
        job.stage = 'queued'

    def _pump_locked(self) -> bool:
        changed = False
        for job in list(self._jobs.values()):
            if job.status in ('running', 'cancelling') and job.process is not None:
                if self._drain_locked(job):
                    changed = True
                if self._check_process_locked(job):
                    changed = True
        running = [job for job in self._jobs.values()
                   if job.status in ('running', 'cancelling')]
        queued = sorted(
            (job for job in self._jobs.values() if job.status == 'queued'),
            key=lambda item: (item.created, item.id))
        for job in queued:
            if len(running) >= self.max_concurrent:
                break
            used = sum(item.memory_mb for item in running)
            if running and used + job.memory_mb > self.memory_budget_mb + 1e-9:
                continue
            self._launch_locked(job)
            changed = True
            if job.status in ('running', 'cancelling'):
                running.append(job)
        if changed:
            self._persist()
        return changed

    def pump(self) -> dict:
        """立即调度一次（测试 / 手动刷新可用 ✓）"""
        with self._lock:
            self._pump_locked()
            return self._queue_payload()

    # ------------------------------------------------------------ 生命周期
    def start(self, name: str, payload: dict | None = None,
              *, memory_mb: float | None = None) -> Job:
        with self._lock:
            job = Job(name, dict(payload or {}), memory_mb=memory_mb)
            self._jobs[job.id] = job
            self._persist()
            self._pump_locked()
            return job

    def _drain_locked(self, job: Job) -> bool:
        """读取队列里的 stage / result（不阻塞）；返回状态是否变化 ✓"""
        if job.queue is None:
            return False
        changed = False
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
                changed = True
            if 'stage' in message:
                job.stage = str(message.get('stage') or '')
                job.stages.append({'stage': job.stage,
                                   'progress': float(
                                       message.get('progress')
                                       or job.progress or 0)})
                job.stages = job.stages[-30:]
                changed = True
            if message.get('ok') is True:
                job.result = message.get('result')
                job.status = 'done'
                job.finished = time.time()
                job.progress = 100.0
                changed = True
            elif message.get('ok') is False:
                job.error = str(message.get('error') or '后台任务失败')
                job.status = 'failed'
                job.finished = time.time()
                changed = True
        return changed

    def _check_process_locked(self, job: Job) -> bool:
        """进程退出 / 取消标记检查（不递归调用自身）✓"""
        changed = False
        if job.status in ('running', 'cancelling') and job.process is not None:
            if job.cancel:
                if job.status != 'cancelling':
                    job.status = 'cancelling'
                    changed = True
            elif not job.process.is_alive():
                # 进程结束但队列消息还没读到：再读一次
                if self._drain_locked(job):
                    changed = True
                if job.status == 'running':
                    job.status = 'failed'
                    job.error = f'后台进程异常退出（exitcode={job.process.exitcode}）'
                    job.finished = time.time()
                    changed = True
        return changed

    def status(self, job_id: str) -> dict:
        with self._lock:
            self._pump_locked()
            job = self._jobs.get(str(job_id))
            if job is None:
                raise ValueError(f'找不到任务 {job_id}')
            return self._job_payload(job)

    def cancel(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(str(job_id))
            if job is None:
                raise ValueError(f'找不到任务 {job_id}')
            job.cancel = True
            if job.status == 'queued':
                job.status = 'cancelled'
                job.finished = time.time()
            elif job.status not in TERMINAL_STATUSES:
                if job.process is not None and job.process.is_alive():
                    job.status = 'cancelling'
                    job.process.terminate()
                    job.process.join(timeout=2)
                job.status = 'cancelled'
                job.finished = time.time()
            self._persist()
            self._pump_locked()
            return {'id': job.id, 'status': job.status}

    def resume(self, job_id: str) -> Job:
        with self._lock:
            old = self._jobs.get(str(job_id))
            if old is None:
                raise ValueError(f'找不到任务 {job_id}')
            if old.status in ('queued', 'running', 'cancelling'):
                raise ValueError('任务仍在运行 / 排队，不能恢复')
            if old.status == 'done':
                raise ValueError('任务已完成，无需恢复')
            new_job = Job(old.name, old.payload, memory_mb=old.memory_mb)
            new_job.resumed_from = old.id
            old.resumed_by = new_job.id
            self._jobs[new_job.id] = new_job
            self._persist()
            self._pump_locked()
            return new_job

    def configure(self, *, max_concurrent: int | None = None,
                  memory_budget_mb: float | None = None) -> dict:
        with self._lock:
            if max_concurrent is not None:
                value = int(max_concurrent)
                if value < 1:
                    raise ValueError('max_concurrent 必须 >= 1')
                self.max_concurrent = value
            if memory_budget_mb is not None:
                value = float(memory_budget_mb)
                if value <= 0:
                    raise ValueError('memory_budget_mb 必须 > 0')
                self.memory_budget_mb = value
            self._persist()
            self._pump_locked()
            return self._queue_payload()

    def clear_finished(self) -> dict:
        with self._lock:
            removed = 0
            for job_id, job in list(self._jobs.items()):
                if job.status in TERMINAL_STATUSES:
                    self._jobs.pop(job_id, None)
                    removed += 1
            self._persist()
            return {'removed': removed, **self._queue_payload()}

    # ------------------------------------------------------------ 输出
    def _queue_position(self, job: Job) -> int | None:
        if job.status != 'queued':
            return None
        queued = sorted(
            (item for item in self._jobs.values() if item.status == 'queued'),
            key=lambda item: (item.created, item.id))
        ids = [item.id for item in queued]
        return ids.index(job.id) + 1 if job.id in ids else None

    def _job_payload(self, job: Job, *, include_result: bool = True) -> dict:
        elapsed = round(max(0.0, (job.finished or time.time())
                            - (job.started or job.created)), 2)
        progress = int(job.progress or 0)
        if job.name == 'lab_downstream':
            progress = {'overfit': 0, 'scan': 34,
                        'walkforward': 67}.get(job.stage, progress)
        if job.status == 'done':
            progress = 100
        payload = {
            'id': job.id, 'name': job.name, 'status': job.status,
            'stage': job.stage, 'elapsed': elapsed, 'error': job.error,
            'progress': progress, 'stages': job.stages[-20:],
            'memory_mb': round(float(job.memory_mb or 0.0), 2),
            'reserved_mb': (round(float(job.memory_mb or 0.0), 2)
                            if job.status in ('queued', 'running',
                                              'cancelling') else 0.0),
            'created': job.created, 'launched': job.launched,
            'finished': job.finished,
            'interrupted': bool(job.interrupted),
            'resumable': job.status in RESUMABLE_STATUSES,
            'queue_position': self._queue_position(job),
            'max_concurrent': int(self.max_concurrent),
            'memory_budget_mb': float(self.memory_budget_mb),
        }
        if job.resumed_from:
            payload['resumed_from'] = job.resumed_from
        if job.resumed_by:
            payload['resumed_by'] = job.resumed_by
        if include_result and job.status == 'done':
            payload['result'] = job.result
        return payload

    def _queue_payload(self) -> dict:
        jobs = [self._job_payload(job, include_result=False)
                for job in self._jobs.values()]
        running = [job for job in self._jobs.values()
                   if job.status in ('running', 'cancelling')]
        queued = [job for job in self._jobs.values()
                  if job.status == 'queued']
        interrupted = [job for job in self._jobs.values()
                       if job.status == 'interrupted']
        return {
            'jobs': jobs,
            'config': {
                'max_concurrent': int(self.max_concurrent),
                'memory_budget_mb': float(self.memory_budget_mb),
                'running': len(running),
                'queued': len(queued),
                'interrupted': len(interrupted),
                'running_memory_mb': round(
                    sum(job.memory_mb for job in running), 2),
                'reserved_memory_mb': round(
                    sum(job.memory_mb for job in running + queued), 2),
            },
        }

    def list_jobs(self) -> dict:
        with self._lock:
            self._pump_locked()
            return self._queue_payload()


_manager: JobManager | None = None


def get_manager() -> JobManager:
    global _manager
    if _manager is None:
        _manager = JobManager()
    return _manager


def set_manager(manager: JobManager | None) -> None:
    """替换 / 重置全局管理器（测试 / 切换任务文件用 ✓）"""
    global _manager
    if _manager is not None and _manager is not manager:
        try:
            _manager._stop.set()                             # noqa: SLF001
        except Exception:                                    # noqa: BLE001
            pass
    _manager = manager
