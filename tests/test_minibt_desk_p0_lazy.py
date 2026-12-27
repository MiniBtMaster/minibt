"""第 7 项：启动优化（minibt.lab / factor 惰性导入 + 指标目录反射缓存）。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_import_minibt_does_not_load_lab_factor_eagerly():
    code = (
        "import sys, minibt;"
        "assert 'lab' not in minibt.__dict__, 'lab eagerly imported';"
        "assert 'factor' not in minibt.__dict__, 'factor eagerly imported';"
        "assert 'minibt.lab' not in sys.modules;"
        "assert 'minibt.factor' not in sys.modules;"
        "lab = minibt.lab;"
        "assert 'minibt.lab' in sys.modules and lab.__name__ == 'minibt.lab';"
        "factor = minibt.factor;"
        "assert 'minibt.factor' in sys.modules and factor.__name__ == 'minibt.factor';"
        "print('LAZY_OK')"
    )
    proc = subprocess.run(
        [sys.executable, '-c', code], cwd=str(ROOT),
        capture_output=True, text=True, timeout=120, encoding='utf-8',
        errors='replace',
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert 'LAZY_OK' in proc.stdout


def test_from_minibt_import_lab_still_works():
    code = "from minibt import lab, factor; print(lab.__name__, factor.__name__)"
    proc = subprocess.run(
        [sys.executable, '-c', code], cwd=str(ROOT),
        capture_output=True, text=True, timeout=120, encoding='utf-8',
        errors='replace',
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert 'minibt.lab minibt.factor' in proc.stdout


def test_import_minibt_defers_pandas_and_indicators():
    """P2-8：`import minibt` / `import Desk` 不再急切加载 pandas / indicators ✓"""
    code = (
        "import sys, minibt;"
        "assert 'pandas' not in sys.modules, 'pandas eagerly imported';"
        "assert 'minibt.indicators' not in sys.modules, 'indicators eager';"
        "assert 'minibt.utils' not in sys.modules, 'utils eager';"
        "from minibt.desk.app import Desk;"
        "assert Desk is not None;"
        "assert 'pandas' not in sys.modules, 'desk import pulled pandas';"
        "assert 'minibt.indicators' not in sys.modules, 'desk pulled indicators';"
        "from minibt import Bt, Strategy, pd, np;"
        "assert 'pandas' in sys.modules and pd is not None and np is not None;"
        "assert Bt is not None and Strategy is not None;"
        "print('LAZY_HEAVY_OK')"
    )
    proc = subprocess.run(
        [sys.executable, '-c', code], cwd=str(ROOT),
        capture_output=True, text=True, timeout=120, encoding='utf-8',
        errors='replace',
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert 'LAZY_HEAVY_OK' in proc.stdout


def test_indicator_catalog_non_kline_names_are_cached():
    from minibt.desk import indicator_catalog as cat

    cat._non_kline_names.cache_clear()                       # noqa: SLF001
    first = cat._non_kline_names('pta')                      # noqa: SLF001
    after_first = cat._non_kline_names.cache_info()          # noqa: SLF001
    second = cat._non_kline_names('pta')                     # noqa: SLF001
    after_second = cat._non_kline_names.cache_info()         # noqa: SLF001
    assert first == second
    assert isinstance(first, frozenset)
    assert after_second.hits == after_first.hits + 1
