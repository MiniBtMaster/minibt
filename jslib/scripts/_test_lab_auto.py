# -*- coding: utf-8 -*-
"""验证：老 jobs.json 里写死的 2 / 2048 会被当成「没自定义过」→ 自动按机器算 ✓"""
import json
import os
import tempfile

from minibt.desk import diagnostics, lab_jobs

tmp = tempfile.mkdtemp()
path = os.path.join(tmp, 'jobs.json')
with open(path, 'w', encoding='utf-8') as fh:
    json.dump({'version': 1, 'config': {'max_concurrent': 2,
                                        'memory_budget_mb': 2048},
               'jobs': []}, fh)

manager = lab_jobs.JobManager(path, scheduler=False)
print('本机：总内存 %s MB / 空闲 %s MB / cpu %s'
      % (diagnostics.total_memory_mb(), diagnostics.free_memory_mb(),
         os.cpu_count()))
print('老配置(2/2048) → 并发 %s、预算 %s MB'
      % (manager.max_concurrent, manager.memory_budget_mb))
print('自动值：并发 %s、预算 %s MB'
      % (lab_jobs.auto_max_concurrent(), lab_jobs.auto_memory_budget_mb()))

# 用户显式设过的值必须被尊重
path2 = os.path.join(tmp, 'jobs2.json')
with open(path2, 'w', encoding='utf-8') as fh:
    json.dump({'version': 1, 'config': {'max_concurrent': 5,
                                        'memory_budget_mb': 9999},
               'jobs': []}, fh)
manager2 = lab_jobs.JobManager(path2, scheduler=False)
print('显式配置(5/9999) → 并发 %s、预算 %s MB'
      % (manager2.max_concurrent, manager2.memory_budget_mb))
assert manager2.max_concurrent == 5 and manager2.memory_budget_mb == 9999
print('OK')
