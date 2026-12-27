# -*- coding: utf-8 -*-
"""``minibt doctor``：轻量环境体检（**不导入 torch / Qt / pandas 等重依赖**）。

用法::

    minibt doctor
    minibt doctor --json     # 纯 JSON（脚本 / CI 直接解析）
"""
from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import shutil
import sys
from pathlib import Path

from ._parts.paths import user_dir

__all__ = ['PACKAGE_GROUPS', 'collect_report', 'format_text', 'run']

#: 功能组 → pip 分发包名（与 minibt/pyproject.toml 保持一致）
PACKAGE_GROUPS: dict[str, tuple[str, ...]] = {
    'core': ('numpy', 'pandas'),
    'indicators': ('pandas-ta', 'TA-Lib', 'finta', 'tulipy', 'kand',
                   'wickra', 'ferro-ta', 'tulip-rs', 'vector-ta'),
    'desk': ('PyQt6', 'PyQt6-WebEngine', 'PyQt6-Fluent-Widgets',
             'pylightcharts'),
    'plot': ('bokeh', 'plotly', 'matplotlib', 'holoviews', 'quantstats'),
    'live': ('tqsdk', 'futu-api'),
    'research': ('scipy', 'statsmodels', 'scikit-learn', 'optuna'),
    'rl': ('torch', 'gymnasium'),
}

#: 文本输出时缺失包建议的 extras 名（core 不提示 extra）
GROUP_EXTRAS = {
    'desk': 'desk', 'plot': 'plot', 'live': 'live',
    'research': 'research', 'rl': 'rl',
}


def _dist_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None
    except Exception:                                        # noqa: BLE001
        return None


def _package_report() -> dict:
    out: dict[str, dict] = {}
    for group, names in PACKAGE_GROUPS.items():
        rows = {}
        missing = []
        for name in names:
            version = _dist_version(name)
            rows[name] = version
            if version is None:
                missing.append(name)
        out[group] = {
            'ok': not missing,
            'packages': rows,
            'missing': missing,
        }
    return out


def _data_dirs_report() -> dict:
    root = Path(user_dir())
    datas = root / 'datas'
    package_data = Path(__file__).resolve().parent / 'data' / 'test'
    user_csv = sorted(p.name for p in datas.glob('*.csv')) if datas.is_dir() else []
    package_csv = (sorted(p.name for p in package_data.glob('*.csv'))
                   if package_data.is_dir() else [])
    try:
        writable = os.access(datas if datas.exists() else root,
                             os.W_OK) if (datas.exists() or root.exists()) else False
    except OSError:
        writable = False
    settings = root / 'setting.json'
    settings_ok = True
    if settings.is_file():
        try:
            json.loads(settings.read_text(encoding='utf-8'))
        except Exception:                                    # noqa: BLE001
            settings_ok = False
    return {
        'user_dir': str(root),
        'user_datas_dir': str(datas),
        'user_dir_exists': root.is_dir(),
        'user_writable': bool(writable),
        'user_csv_count': len(user_csv),
        'user_csv_sample': user_csv[:5],
        'package_datas_dir': str(package_data),
        'package_csv_count': len(package_csv),
        'setting_json_exists': settings.is_file(),
        'setting_json_ok': settings_ok,
    }


def collect_report() -> dict:
    """收集环境体检报告（纯 JSON 可序列化；不导入重依赖）✓"""
    import minibt

    py_version = sys.version_info
    python_supported = (3, 10) <= (py_version.major, py_version.minor) < (3, 15)
    try:
        repo_root = Path(minibt.__file__).resolve().parent.parent
        editable_hint = (repo_root / 'minibt' / 'pyproject.toml').is_file()
    except Exception:                                        # noqa: BLE001
        editable_hint = False
    packages = _package_report()
    data = _data_dirs_report()
    config_ok = bool(data.get('setting_json_ok', True))
    core_ok = bool(packages['core']['ok'])
    import importlib.util
    contracts = {
        'py_typed': (Path(__file__).with_name('py.typed')).is_file(),
        'backtest_result': (importlib.util.find_spec(
            'minibt.contracts.backtest') is not None),
        'data_catalog': (importlib.util.find_spec(
            'minibt.data.catalog') is not None),
        'chart_model': (importlib.util.find_spec(
            'minibt.contracts.chart') is not None),
        'plugins': (importlib.util.find_spec('minibt.plugins') is not None),
        'logging': (importlib.util.find_spec(
            'minibt.logging_utils') is not None),
    }
    suggestions = []
    for group, info in packages.items():
        if info.get('ok'):
            continue
        extra = GROUP_EXTRAS.get(group)
        if extra:
            suggestions.append({
                'group': group,
                'missing': list(info.get('missing') or []),
                'command': f'pip install "minibt[{extra}]"',
            })
        elif group == 'indicators':
            suggestions.append({
                'group': group,
                'missing': list(info.get('missing') or []),
                'command': 'pip install ' + ' '.join(info.get('missing') or []),
            })
    return {
        'ok': bool(core_ok and python_supported and config_ok),
        'minibt': {
            'version': getattr(minibt, '__version__', '?'),
            'path': getattr(minibt, '__file__', '?'),
            'editable_hint': editable_hint,
        },
        'python': {
            'version': platform.python_version(),
            'implementation': platform.python_implementation(),
            'executable': sys.executable,
            'supported': bool(python_supported),
        },
        'platform': {
            'system': platform.system(),
            'release': platform.release(),
            'machine': platform.machine(),
            'cpu_count': os.cpu_count(),
        },
        'gpu': {
            'nvidia_smi': bool(shutil.which('nvidia-smi')),
        },
        'packages': packages,
        'data': data,
        'contracts': contracts,
        'install_suggestions': suggestions,
    }


def format_text(report: dict) -> str:
    lines: list[str] = []
    m = report.get('minibt', {})
    lines.append(f"[minibt] v{m.get('version', '?')}  {m.get('path', '?')}")
    py = report.get('python', {})
    status = 'OK' if py.get('supported') else '不支持'
    lines.append(f"[Python] {py.get('version')} ({py.get('implementation')}) "
                 f"{status}")
    pl = report.get('platform', {})
    lines.append(f"[平台] {pl.get('system')} {pl.get('release')} "
                 f"{pl.get('machine')}  CPU={pl.get('cpu_count')}")
    gpu = report.get('gpu', {})
    lines.append(f"[GPU] nvidia-smi={'有' if gpu.get('nvidia_smi') else '未发现'}")
    lines.append('')
    lines.append('[依赖组]')
    for group, info in report.get('packages', {}).items():
        ok = 'OK' if info.get('ok') else '缺少'
        missing = info.get('missing') or []
        tail = '' if not missing else ('  missing: ' + ', '.join(missing))
        extra = GROUP_EXTRAS.get(group)
        hint = ''
        if missing and extra:
            hint = f'  修复：pip install "minibt[{extra}]"'
        elif missing and group == 'indicators':
            hint = '  修复：pip install ' + ' '.join(missing)
        lines.append(f"  {group:10s} {ok:4s}{tail}{hint}")
        for name, version in (info.get('packages') or {}).items():
            lines.append(f"    - {name}: {version or '未安装'}")
    contracts = report.get('contracts', {})
    if contracts:
        lines.append('')
        lines.append('[契约]')
        lines.append('  ' + '  '.join(
            f"{name}={'OK' if ok else '缺失'}"
            for name, ok in contracts.items()))
    data = report.get('data', {})
    lines.append('')
    lines.append('[数据]')
    lines.append(f"  用户目录: {data.get('user_dir')} "
                 f"(csv={data.get('user_csv_count')}, "
                 f"可写={'是' if data.get('user_writable') else '否'})")
    lines.append(f"  包内基础数据: {data.get('package_datas_dir')} "
                 f"(csv={data.get('package_csv_count')})")
    if not data.get('setting_json_ok', True):
        lines.append('  [!] setting.json 不是合法 JSON')
    lines.append('')
    lines.append(f"[结论] {'OK' if report.get('ok') else '存在缺失/不兼容项'}")
    return '\n'.join(lines)


def run(as_json: bool = False) -> int:
    report = collect_report()
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_text(report))
    return 0 if report.get('ok') else 1
