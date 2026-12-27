# -*- coding: utf-8 -*-
"""进程级并行工具与参数网格回测（P1-5 起步）。

* 使用 ``joblib``（loky 进程后端）并行，兼容本地定义的 worker / 策略类；
* 结果始终按输入顺序返回（与任务完成顺序 / 进程数无关）；
* 支持固定随机种子（每个任务独立派生 ``seed + index``）；
* ``run_param_grid`` 为每个参数组合跑一次完整回测并返回结果摘要。
"""
from __future__ import annotations

import atexit
import contextlib
import io
import os
import random
import time
from concurrent.futures import CancelledError
from typing import Any, Callable, Iterable

__all__ = ['ParallelExecutor', 'parallel_map', 'run_param_grid',
           'get_default_executor', 'shutdown_default_executors',
           'choose_n_jobs', '_optuna_trial_worker']


def choose_n_jobs(n_jobs: int | str, total: int) -> int:
    """把 ``'auto'`` / 负数 / 超界值解析成实际 worker 数（0 表示串行）✓

    * ``'auto'``：任务数 < ``MINIBT_PARALLEL_AUTO_MIN_TASKS``（默认 2）走串行，
      否则 ``min(cpu_count, total)``；
    * 负数：``min(cpu_count, total)``；
    * 正整数：限制在 ``[1, min(value, total, cpu_count)]``。
    """
    total = max(1, int(total or 1))
    if str(n_jobs).strip().lower() == 'auto':
        try:
            min_tasks = max(1, int(os.environ.get(
                'MINIBT_PARALLEL_AUTO_MIN_TASKS', '2') or 2))
        except (TypeError, ValueError):
            min_tasks = 2
        return (1 if total < min_tasks
                else min(os.cpu_count() or 1, total))
    if n_jobs in (None, 0, 1):
        return 1
    if int(n_jobs) < 0:
        return max(1, min(os.cpu_count() or 1, total))
    return max(1, min(int(n_jobs), total, os.cpu_count() or 1))


def _seed_task(seed: int | None, index: int) -> None:
    if seed is None:
        return
    task_seed = int(seed) + int(index)
    random.seed(task_seed)
    try:
        import numpy as np
        np.random.seed(task_seed % (2 ** 32))
    except Exception:                                            # noqa: BLE001
        ...
    torch = __import__('sys').modules.get('torch')
    if torch is not None:
        try:
            torch.manual_seed(task_seed)
        except Exception:                                        # noqa: BLE001
            ...


def _indexed_call(worker: Callable, index: int, item: Any,
                  seed: int | None):
    _seed_task(seed, index)
    return index, worker(item)


class ParallelExecutor:
    """可复用进程池（joblib/loky）：多次 map 复用已启动 worker，摊销启动开销 ✓

    示例::

        pool = ParallelExecutor(n_jobs=4)
        try:
            rows1 = pool.map(run_param_grid_worker, tasks1)
            rows2 = pool.map(run_param_grid_worker, tasks2)
        finally:
            pool.close()
    """

    def __init__(self, *, n_jobs: int = 1, backend: str = 'loky',
                 timeout: float | None = None):
        self.requested_n_jobs = int(n_jobs or 1)
        self.backend = str(backend or 'loky')
        self.timeout = timeout
        self._parallel = None
        self._workers = 0

    def _ensure(self):
        if self._parallel is None:
            n_jobs = self.requested_n_jobs
            if n_jobs < 0:
                n_jobs = max(1, os.cpu_count() or 1)
            n_jobs = max(1, min(int(n_jobs), os.cpu_count() or 1))
            self._workers = n_jobs
            from joblib import Parallel
            self._parallel = Parallel(
                n_jobs=n_jobs, backend=self.backend,
                timeout=self.timeout, return_as='generator')
        return self._parallel

    @property
    def workers(self) -> int:
        return self._workers or max(1, abs(self.requested_n_jobs))

    def map(self, worker: Callable[[Any], Any], items: Iterable[Any], *,
            seed: int | None = None, progress: Callable[[int, int], None] | None = None,
            cancel_event: Any = None) -> list[Any]:
        items = list(items)
        total = len(items)
        if not items:
            return []
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError('ParallelExecutor 已取消')
        if self.requested_n_jobs in (0, 1):
            return parallel_map(worker, items, n_jobs=1, seed=seed,
                                progress=progress, cancel_event=cancel_event)
        parallel = self._ensure()
        generator = parallel(
            delayed_call(worker, index, item, seed)
            for index, item in enumerate(items)
        )
        results = []
        try:
            for done, (index, result) in enumerate(generator, start=1):
                results.append((index, result))
                if progress is not None:
                    try:
                        progress(done, total)
                    except Exception:                            # noqa: BLE001
                        ...
                if cancel_event is not None and cancel_event.is_set():
                    from concurrent.futures import CancelledError
                    raise CancelledError('ParallelExecutor 已取消')
        finally:
            try:
                generator.close()
            except Exception:                                    # noqa: BLE001
                ...
        results.sort(key=lambda pair: pair[0])
        return [result for _index, result in results]

    def close(self) -> None:
        self._parallel = None
        self._workers = 0

    def __enter__(self):
        self._ensure()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def delayed_call(worker: Callable, index: int, item: Any, seed: int | None):
    """兼容 joblib delayed 的顶层包装（需在模块顶层可引用）✓"""
    from joblib import delayed
    return delayed(_indexed_call)(worker, index, item, seed)


_DEFAULT_EXECUTORS: dict[tuple[int, str], ParallelExecutor] = {}


def get_default_executor(n_jobs: int = 1, *, backend: str = 'loky') -> ParallelExecutor:
    """获取进程内复用的默认并行池（按 n_jobs/backend 缓存）✓"""
    key = (int(n_jobs or 1), str(backend or 'loky'))
    pool = _DEFAULT_EXECUTORS.get(key)
    if pool is None:
        pool = ParallelExecutor(n_jobs=key[0], backend=key[1])
        _DEFAULT_EXECUTORS[key] = pool
        atexit.register(pool.close)
    return pool


def shutdown_default_executors() -> None:
    for pool in list(_DEFAULT_EXECUTORS.values()):
        try:
            pool.close()
        except Exception:                                        # noqa: BLE001
            ...
    _DEFAULT_EXECUTORS.clear()


def parallel_map(worker: Callable[[Any], Any], items: Iterable[Any], *,
                 n_jobs: int | str = 1, seed: int | None = None,
                 timeout: float | None = None,
                 progress: Callable[[int, int], None] | None = None,
                 cancel_event: Any = None) -> list[Any]:
    """有序并行 map（``n_jobs=1`` 当前进程；>1 用 joblib/loky 进程池）✓

    ``n_jobs`` 会被限制在 ``min(n_jobs, len(items), cpu_count)``；
    ``timeout``（秒）超时抛 ``TimeoutError``；``cancel_event`` 设置后抛
    ``concurrent.futures.CancelledError``（尽力取消剩余任务）；``progress(done,
    total)`` 每完成一个任务回调一次 ✓
    """
    items = list(items)
    total = len(items)
    if not items:
        return []

    def _cancel_requested() -> bool:
        return bool(cancel_event is not None and cancel_event.is_set())

    def _report(done: int) -> None:
        if progress is not None:
            try:
                progress(done, total)
            except Exception:                                    # noqa: BLE001
                ...

    n_jobs = choose_n_jobs(n_jobs, total)
    if n_jobs <= 1:
        results = []
        started = time.monotonic()
        for index, item in enumerate(items):
            if _cancel_requested():
                raise CancelledError('parallel_map 已取消')
            if timeout is not None and time.monotonic() - started > timeout:
                raise TimeoutError(f'parallel_map 超时（{timeout}s）')
            _seed_task(seed, index)
            results.append(worker(item))
            _report(index + 1)
            if _cancel_requested():
                raise CancelledError('parallel_map 已取消')
            if timeout is not None and time.monotonic() - started > timeout:
                raise TimeoutError(f'parallel_map 超时（{timeout}s）')
        return results
    if n_jobs == 1:
        return parallel_map(worker, items, n_jobs=1, seed=seed,
                            timeout=timeout, progress=progress,
                            cancel_event=cancel_event)
    from joblib import Parallel, delayed
    generator = Parallel(
        n_jobs=n_jobs, backend='loky', timeout=timeout,
        return_as='generator')(
        delayed(_indexed_call)(worker, index, item, seed)
        for index, item in enumerate(items)
    )
    results: list[Any] = []
    try:
        for done, (index, result) in enumerate(generator, start=1):
            results.append((index, result))
            _report(done)
            if _cancel_requested():
                raise CancelledError('parallel_map 已取消')
    finally:
        try:
            generator.close()
        except Exception:                                        # noqa: BLE001
            ...
    results.sort(key=lambda pair: pair[0])
    return [result for _index, result in results]


def _run_param_worker(payload: dict) -> dict:
    """单个参数组合的回测 worker（顶层函数，可被进程池 pickle）✓"""
    strategy_cls = payload['strategy_cls']
    params = dict(payload.get('params') or {})
    base_params = dict(payload.get('base_params') or {})
    merged = {**dict(getattr(strategy_cls, 'params', None) or {}),
              **base_params, **params}
    wrapped = type(strategy_cls.__name__, (strategy_cls,),
                   {'params': merged}) if merged else strategy_cls
    isplot = bool(payload.get('isplot', False))
    quiet = bool(payload.get('quiet', True))
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()) if quiet else \
            contextlib.nullcontext():
        from .bt import Bt
        from .contracts.backtest import build_backtest_result
        bt = Bt(auto=False).addstrategy(wrapped)
        bt.run(isplot=isplot)
        strategy = bt.strategies[0]
        result = build_backtest_result(strategy, params=params,
                                       include_metrics=True)
    return {
        'params': dict(params),
        'strategy_name': result.strategy_name,
        'final_equity': float(result.final_equity),
        'profit': float(result.profit),
        'trade_count': int(result.trade_count),
        'metrics': dict(result.metrics),
        'timings': dict(result.timings),
        'data_fingerprint': result.data_fingerprint,
    }


def _metric_from_result(result, name: str) -> float:
    metrics = result.metrics
    if name in metrics:
        try:
            return float(metrics[name])
        except (TypeError, ValueError):
            return 0.0
    aliases = {
        'final_equity': lambda: float(result.final_equity),
        'profit': lambda: float(result.profit),
    }
    if name in aliases:
        return aliases[name]()
    try:
        equity = result.equity.astype('float64').dropna()
        first = float(equity.iloc[0]) if len(equity) else 0.0
        last = float(equity.iloc[-1]) if len(equity) else 0.0
        if name in ('profit_rate', 'total_return', 'return'):
            return (last / first - 1.0) if first else 0.0
        from .contracts.metrics import compute_return_metrics
        returns = equity.pct_change().dropna()
        light = compute_return_metrics(returns)
        if name == 'var':
            return float(light['value_at_risk'])
        if name == 'volatility':
            try:
                return float(returns.std() * (252 ** 0.5))
            except Exception:                                    # noqa: BLE001
                return 0.0
        if name == 'sortino':
            downside = returns[returns < 0]
            if len(downside) and downside.std() > 0:
                return float(returns.mean() / downside.std() * (252 ** 0.5))
            return 0.0
        if name == 'cagr':
            comp = float(light['compounded'])
            periods = max(1, len(returns))
            try:
                return float((1.0 + comp) ** (252.0 / periods) - 1.0)
            except Exception:                                    # noqa: BLE001
                return 0.0
        if name == 'calmar':
            cagr = _metric_from_result(result, 'cagr')
            mdd = abs(float(light['max_drawdown']))
            return float(cagr / mdd) if mdd else 0.0
    except Exception:                                            # noqa: BLE001
        return 0.0
    return 0.0


def _optuna_trial_worker(payload: dict) -> tuple:
    """Optuna 进程并行 worker：按参数组跑一次回测并返回目标值 ✓"""
    strategy_cls = payload['strategy_cls']
    if not isinstance(strategy_cls, type):
        strategy_cls = strategy_cls.__class__
    params = dict(payload.get('params') or {})
    target = list(payload.get('target') or [])
    merged = {**dict(getattr(strategy_cls, 'params', None) or {}), **params}
    wrapped = type(strategy_cls.__name__, (strategy_cls,),
                   {'params': merged})
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        from .bt import Bt
        from .contracts.backtest import build_backtest_result
        bt = Bt(auto=False).addstrategy(wrapped)
        bt.run(isplot=False)
        result = build_backtest_result(bt.strategies[0], params=params,
                                       include_metrics=True)
    return tuple(_metric_from_result(result, name) for name in target)


def run_param_grid(strategy_cls, param_grid: Iterable[dict], *,
                   n_jobs: int | str = 1, base_params: dict | None = None,
                   seed: int | None = None, isplot: bool = False,
                   quiet: bool = True,
                   timeout: float | None = None,
                   progress: Callable[[int, int], None] | None = None,
                   cancel_event: Any = None,
                   executor: ParallelExecutor | None = None) -> list[dict]:
    """并行跑参数网格（结果顺序与 ``param_grid`` 一致）✓

    每个任务返回 ``{params, final_equity, profit, trade_count,
    metrics, data_fingerprint}``；固定 ``seed`` 时每个任务派生的随机种子
    只与输入下标有关，因此与进程数 / 完成顺序无关。
    """
    if not isinstance(strategy_cls, type):
        strategy_cls = strategy_cls.__class__
    grids = [dict(item) for item in param_grid]
    if str(n_jobs).strip().lower() == 'auto':
        n_jobs = choose_n_jobs('auto', len(grids))
    payloads = [{
        'strategy_cls': strategy_cls,
        'params': params,
        'base_params': base_params or {},
        'isplot': isplot,
        'quiet': quiet,
    } for params in grids]
    if executor is not None:
        return executor.map(_run_param_worker, payloads, seed=seed,
                            progress=progress, cancel_event=cancel_event)
    reuse = str(os.environ.get('MINIBT_PARALLEL_REUSE', '1')).strip().lower() not in (
        '0', 'false', 'no', 'off')
    if (reuse and timeout is None and isinstance(n_jobs, int)
            and n_jobs > 1 and len(payloads) > 1):
        pool = get_default_executor(n_jobs)
        return pool.map(_run_param_worker, payloads, seed=seed,
                        progress=progress, cancel_event=cancel_event)
    return parallel_map(_run_param_worker, payloads, n_jobs=n_jobs,
                        seed=seed, timeout=timeout, progress=progress,
                        cancel_event=cancel_event)
