# -*- coding: utf-8 -*-
"""解除 desk 的「写死内存 / 并发」限制：策略实验室任务队列按机器规格自适应。

* `lab_jobs.JobManager` 以前写死 `max_concurrent=2`、`memory_budget_mb=2048`
  —— 32G 内存 / 16 核的机器也只允许 2 个任务、2G 预算 ✗
* 老版本还会把这两个写死值一起存进 `jobs.json` 的 `config` → 现在读到它们
  当作「没自定义过」（用户没改过），改成按机器自动算 ✓
"""
import io
import sys

SRC = r'C:\Users\86137\Desktop\pylightcharts\minibt\desk'


def rd(p):
    with io.open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(t)


def rep(text, name, old, new, count=1):
    got = text.count(old)
    if got != count:
        sys.exit('[%s] MISS: 期望 %d，实际 %d:\n%r' % (name, count, got, old[:200]))
    return text.replace(old, new, count)


# ------------------------------------------------------- 1) diagnostics：加总内存
p = SRC + r'\diagnostics.py'
t = rd(p)
if 'def total_memory_mb' not in t:
    old = '''def free_memory_mb() -> int | None:
    """当前可用物理内存（MB）；拿不到 → None ✓（Windows / Linux 都支持）"""
    try:
        if os.name == 'nt':
            import ctypes

            class _Mem(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong),
                            ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong),
                            ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong),
                            ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong),
                            ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]

            stat = _Mem()
            stat.dwLength = ctypes.sizeof(_Mem)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(
                    ctypes.byref(stat)):
                return None
            return int(stat.ullAvailPhys // (1024 * 1024))
        with open('/proc/meminfo', encoding='utf-8') as handle:
            for line in handle:
                if line.startswith('MemAvailable:'):
                    return int(int(line.split()[1]) // 1024)
    except Exception:                                            # noqa: BLE001
        return None
    return None
'''
    new = '''def _memory_status_mb() -> tuple[int | None, int | None]:
    """(物理内存总量 MB, 当前可用 MB)；拿不到 → (None, None) ✓"""
    try:
        if os.name == 'nt':
            import ctypes

            class _Mem(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong),
                            ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong),
                            ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong),
                            ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong),
                            ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]

            stat = _Mem()
            stat.dwLength = ctypes.sizeof(_Mem)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(
                    ctypes.byref(stat)):
                return None, None
            return (int(stat.ullTotalPhys // (1024 * 1024)),
                    int(stat.ullAvailPhys // (1024 * 1024)))
        total = None
        avail = None
        with open('/proc/meminfo', encoding='utf-8') as handle:
            for line in handle:
                if line.startswith('MemTotal:'):
                    total = int(int(line.split()[1]) // 1024)
                elif line.startswith('MemAvailable:'):
                    avail = int(int(line.split()[1]) // 1024)
        return total, avail
    except Exception:                                            # noqa: BLE001
        return None, None


def free_memory_mb() -> int | None:
    """当前可用物理内存（MB）；拿不到 → None ✓（Windows / Linux 都支持）"""
    return _memory_status_mb()[1]


def total_memory_mb() -> int | None:
    """本机物理内存总量（MB）；拿不到 → None ✓（自适应并发 / 内存预算用）"""
    return _memory_status_mb()[0]
'''
    t = rep(t, 'diagnostics', old, new)
    wr(p, t)
    print('diagnostics.py: +total_memory_mb()')
else:
    print('diagnostics.py 已有 total_memory_mb，跳过')

# ------------------------------------------------------- 2) lab_jobs：自适应默认
p = SRC + r'\lab_jobs.py'
t = rd(p)

if 'def auto_memory_budget_mb' not in t:
    t = rep(t, 'lab-defaults',
            "DEFAULT_MAX_CONCURRENT = 2\n"
            "DEFAULT_MEMORY_MB = 2048.0\n",
            "#: 兜底值（拿不到 CPU 核数 / 物理内存时才用）\n"
            "DEFAULT_MAX_CONCURRENT = 2\n"
            "DEFAULT_MEMORY_MB = 2048.0\n"
            "#: ★ 老版本**写死**的默认值（2 并发 / 2GB 预算）：持久化里如果还是这两个\n"
            "#:   数 → 说明用户没自定义过，按机器规格自动算（内存很足时别再白限制 ✗）\n"
            "LEGACY_DEFAULT_MAX_CONCURRENT = 2\n"
            "LEGACY_DEFAULT_MEMORY_MB = 2048.0\n"
            "\n"
            "\n"
            "def auto_max_concurrent() -> int:\n"
            "    \"\"\"默认并发：按 CPU 核数自动定（老版写死 2 → 16 核机器也只跑 2 个 ✗）\"\"\"\n"
            "    try:\n"
            "        cpus = int(os.cpu_count() or 0)\n"
            "    except Exception:                                    # noqa: BLE001\n"
            "        cpus = 0\n"
            "    if cpus <= 0:\n"
            "        return DEFAULT_MAX_CONCURRENT\n"
            "    return int(max(2, min(8, cpus // 2)))\n"
            "\n"
            "\n"
            "def auto_memory_budget_mb() -> float:\n"
            "    \"\"\"默认内存预算：按**物理内存**自动定（总内存一半、最少 2GB、上限 64GB）✓\"\"\"\n"
            "    total = 0\n"
            "    try:\n"
            "        from . import diagnostics as _diag\n"
            "        total = int(_diag.total_memory_mb() or 0)\n"
            "    except Exception:                                    # noqa: BLE001\n"
            "        total = 0\n"
            "    if total <= 0:\n"
            "        return DEFAULT_MEMORY_MB\n"
            "    return float(max(DEFAULT_MEMORY_MB, min(total * 0.5, 65536.0)))\n"
            "\n"
            "\n"
            "def _legacy_default(value, legacy) -> bool:\n"
            "    \"\"\"持久化里的值是不是「老版本写死的默认」→ 当没自定义过 ✓\"\"\"\n"
            "    if value is None:\n"
            "        return False\n"
            "    try:\n"
            "        return abs(float(value) - float(legacy)) < 1e-6\n"
            "    except (TypeError, ValueError):\n"
            "        return False\n", 1)

    t = rep(t, 'lab-init',
            "        self.max_concurrent = int(\n"
            "            max_concurrent if max_concurrent is not None\n"
            "            else persisted_config.get(\n"
            "                'max_concurrent',\n"
            "                _env_int('MINIBT_LAB_MAX_CONCURRENT', DEFAULT_MAX_CONCURRENT)))\n"
            "        self.memory_budget_mb = float(\n"
            "            memory_budget_mb if memory_budget_mb is not None\n"
            "            else persisted_config.get(\n"
            "                'memory_budget_mb',\n"
            "                _env_float('MINIBT_LAB_MEMORY_MB', DEFAULT_MEMORY_MB)))\n",
            "        # ★ 顺序：显式参数 > 环境变量 > 持久化（老版写死的 2 / 2048 不算）> 自动 ✓\n"
            "        stored_concurrent = persisted_config.get('max_concurrent')\n"
            "        if _legacy_default(stored_concurrent,\n"
            "                           LEGACY_DEFAULT_MAX_CONCURRENT):\n"
            "            stored_concurrent = None\n"
            "        stored_memory = persisted_config.get('memory_budget_mb')\n"
            "        if _legacy_default(stored_memory, LEGACY_DEFAULT_MEMORY_MB):\n"
            "            stored_memory = None\n"
            "        self.max_concurrent = int(\n"
            "            max_concurrent if max_concurrent is not None\n"
            "            else _env_int(\n"
            "                'MINIBT_LAB_MAX_CONCURRENT',\n"
            "                stored_concurrent if stored_concurrent is not None\n"
            "                else auto_max_concurrent()))\n"
            "        self.memory_budget_mb = float(\n"
            "            memory_budget_mb if memory_budget_mb is not None\n"
            "            else _env_float(\n"
            "                'MINIBT_LAB_MEMORY_MB',\n"
            "                stored_memory if stored_memory is not None\n"
            "                else auto_memory_budget_mb()))\n", 1)

    t = rep(t, 'lab-all',
            "    'default_jobs_file', 'DEFAULT_MAX_CONCURRENT', 'DEFAULT_MEMORY_MB',\n",
            "    'default_jobs_file', 'DEFAULT_MAX_CONCURRENT', 'DEFAULT_MEMORY_MB',\n"
            "    'auto_max_concurrent', 'auto_memory_budget_mb',\n", 1)
    wr(p, t)
    print('lab_jobs.py: 默认并发 / 内存预算改为自适应')
else:
    print('lab_jobs.py 已自适应，跳过')

print('OK')
