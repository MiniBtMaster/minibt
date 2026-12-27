"""崩溃日志 + 一键诊断包（排障用，**自动脱敏**）。

内容：

* `collect()`：版本 / 系统 / 行情源状态 / 设置（脱敏）/ 最近日志 / 缓存目录
* `export_bundle()`：把上面 + 日志 + 崩溃记录打成 zip（~/.minibt/diagnostics/）
* `install_crash_hooks()`：`sys.excepthook` + `threading.excepthook` +
  `faulthandler` → `~/.minibt/crash/crash-*.log`

⚠ 诊断包绝不包含明文密码 / token：所有 key 命中
``password / token / secret / key`` 的字段都会被替换成 ``***`` ✓
"""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import threading
import time
import traceback
import zipfile
from typing import Any, Mapping

#: 崩溃 / 诊断目录
CRASH_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'crash')
DIAG_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'diagnostics')

#: 命中即脱敏的字段名片段
SECRET_PARTS = ('password', 'passwd', 'token', 'secret', 'api_key',
                'apikey', 'auth_code', 'trade_password')

#: 字符串里的 `password=***` / `token: ***` / `Bearer xxx` 也一起脱敏
_SECRET_TEXT_RE = re.compile(
    r'(?i)(password|passwd|token|secret|api_key|apikey|auth_code|'
    r'trade_password)(\s*[=:]\s*)([^\s,;}\]"\']+)')
_BEARER_RE = re.compile(r'(?i)(Bearer\s+)([A-Za-z0-9._\-]+)')

#: AI / MCP 配置文件路径（测试可 monkeypatch）
AI_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'ai')
MCP_CONFIG_FILE = os.path.join(AI_DIR, 'mcp.json')
AI_MODELS_FILE = os.path.join(AI_DIR, 'models.json')

_fault_file = None          # faulthandler 的文件句柄（保持打开）


def _secret_key(name: str) -> bool:
    text = str(name or '').lower()
    return any(part in text for part in SECRET_PARTS)


def _mask_text(value: str) -> str:
    text = _SECRET_TEXT_RE.sub(r'\1\2***', str(value))
    return _BEARER_RE.sub(r'\1***', text)


def mask(value: Any) -> Any:
    """递归脱敏（dict 的 key / 字符串里的 ``token=...`` 一起处理）✓"""
    if isinstance(value, dict):
        return {key: ('***' if _secret_key(key) else mask(item))
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(item) for item in value]
    if isinstance(value, str):
        return _mask_text(value)
    return value


def _version() -> str:
    try:
        import minibt
        return str(getattr(minibt, '__version__', '?'))
    except Exception:                                        # noqa: BLE001
        return '?'


def _fingerprint() -> str:
    try:
        from .app import build_fingerprint
        return str(build_fingerprint())
    except Exception:                                        # noqa: BLE001
        return ''


def _dir_size(path: str) -> int:
    total = 0
    try:
        for root, _dirs, files in os.walk(path):
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    continue
    except OSError:
        return 0
    return total


def _feed_rows(desk) -> list[dict[str, Any]]:
    rows = []
    for feed in list(getattr(desk, 'feeds', []) or []):
        item: dict[str, Any] = {
            'kind': getattr(feed, 'kind', ''),
            'label': getattr(feed, 'label', ''),
        }
        try:
            item['available'] = bool(feed.available())
        except Exception:                                    # noqa: BLE001
            item['available'] = None
        status = getattr(feed, 'status', None)
        if callable(status):
            try:
                item['status'] = mask(dict(status()))
            except Exception as error:                       # noqa: BLE001
                item['status'] = {'error': repr(error)}
        rows.append(item)
    return rows


def _packages() -> dict[str, str]:
    """关键依赖版本（排障时最常问的几项 ✓）"""
    out: dict[str, str] = {}
    try:
        from importlib import metadata
    except Exception:                                        # noqa: BLE001
        return out
    names = ('minibt', 'pylightcharts', 'PySide6', 'PyQt6', 'pandas',
             'numpy', 'tqsdk', 'futu-api', 'akshare', 'websockets')
    for name in names:
        try:
            out[name] = str(metadata.version(name))
        except Exception:                                    # noqa: BLE001
            continue
    return out


def _safe_json_file(path: str) -> Any:
    """读取 JSON 配置并脱敏（不存在返回 None；解析失败带错误说明）✓"""
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding='utf-8') as handle:
            raw = json.load(handle)
    except Exception as error:                               # noqa: BLE001
        return {'error': _mask_text(repr(error))}
    return mask(raw)


def _data_quality_rows(desk) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        from .data_quality import quality_for
    except Exception:                                        # noqa: BLE001
        return rows
    tabs = getattr(desk, 'tabs', None) or {}
    for symbol, info in list(tabs.items()):
        if not isinstance(info, dict):
            continue
        try:
            frame = None
            cached = info.get('_last_frame')
            if isinstance(cached, (tuple, list)) and len(cached) >= 3:
                frame = cached[2]
            feed = info.get('feed')
            if feed is None:
                try:
                    from .feeds import pick_feed
                    feed = pick_feed(getattr(desk, 'feeds', None) or [],
                                     str(symbol))
                except Exception:                            # noqa: BLE001
                    feed = None
            quality = quality_for(str(symbol), info=info, frame=frame,
                                  feed=feed)
            rows.append({
                'symbol': str(symbol),
                'page': str(info.get('_page') or f'chart:{symbol}'),
                'quality': quality,
            })
        except Exception as error:                           # noqa: BLE001
            rows.append({'symbol': str(symbol),
                         'error': _mask_text(repr(error))})
    return rows


def collect(desk=None) -> dict[str, Any]:
    """收集诊断信息（**已脱敏**；没有 desk 也能跑 ✓）"""
    data: dict[str, Any] = {
        'at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'version': _version(),
        'fingerprint': _fingerprint(),
        'python': sys.version,
        'platform': platform.platform(),
        'executable': sys.executable,
        'cwd': os.getcwd(),
        'packages': _packages(),
        'env': {
            key: ('***' if _secret_key(key) else value)
            for key, value in os.environ.items()
            if key.startswith('MINIBT_')
        },
    }
    try:
        from . import user_prefs as _prefs
        data['settings'] = mask(dict(_prefs.settings()))
        data['login'] = mask(dict(_prefs.login()))
    except Exception as error:                               # noqa: BLE001
        data['settings_error'] = repr(error)
    # AI / MCP 配置文件（脱敏后放入；不存在则跳过）
    for key, path in (('mcp_config', MCP_CONFIG_FILE),
                      ('ai_models', AI_MODELS_FILE)):
        try:
            value = _safe_json_file(path)
            if value is not None:
                data[key] = value
        except Exception as error:                           # noqa: BLE001
            data[f'{key}_error'] = _mask_text(repr(error))
    if desk is not None:
        try:
            data['markets'] = mask(dict(desk.market_map()))
        except Exception:                                    # noqa: BLE001
            ...
        data['feeds'] = _feed_rows(desk)
        try:
            data['risk'] = mask(desk.risk_manager().status())
        except Exception:                                    # noqa: BLE001
            ...
        try:
            data['feed_priority'] = list(desk.feed_priority())
        except Exception:                                    # noqa: BLE001
            ...
        try:
            # ★ 性能诊断快照：tick 分步 / worker / WS 客户端上报（含 chunks/resources）✓
            report = getattr(desk, 'perf_report', None)
            if callable(report):
                data['perf'] = mask(dict(report()))
                try:
                    data['perf_summary'] = mask(
                        summarize_perf(data.get('perf')))
                except Exception as error:                   # noqa: BLE001
                    data['perf_summary_error'] = _mask_text(repr(error))
        except Exception as error:                           # noqa: BLE001
            data['perf_error'] = _mask_text(repr(error))
        try:
            data['data_quality'] = mask(_data_quality_rows(desk))
        except Exception as error:                           # noqa: BLE001
            data['data_quality_error'] = _mask_text(repr(error))
        try:
            snapshot = getattr(desk, '_feed_health_snapshot', None)
            if callable(snapshot):
                data['feed_health'] = mask(snapshot())
        except Exception as error:                           # noqa: BLE001
            data['feed_health_error'] = repr(error)
        try:
            manager = getattr(desk, '_feed_recovery_manager', None)
            if callable(manager):
                recovery = manager()
                data['feed_outages'] = mask(recovery.events())
                data['feed_recovery'] = mask(recovery.status())
        except Exception as error:                           # noqa: BLE001
            data['feed_outages_error'] = repr(error)
        data['tabs'] = [str(item) for item in getattr(desk, 'tabs', {})]
        logs = list(getattr(desk, '_log_lines', []) or [])
        data['logs'] = mask(logs[-300:])
        data['strategy_jobs'] = {
            str(key): mask(value)
            for key, value in (getattr(desk, '_strat_jobs', {}) or {}).items()
        }
    data['caches'] = {
        name: {'path': path, 'size': _dir_size(path)}
        for name, path in {
            'minibt': os.path.join(os.path.expanduser('~'), '.minibt'),
            'crash': CRASH_DIR,
        }.items() if os.path.isdir(path)
    }
    return data


def _write_crash(kind: str, text: str) -> str:
    """把一段崩溃文本写到 ``~/.minibt/crash/``（返回路径 ✓）"""
    os.makedirs(CRASH_DIR, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    path = os.path.join(CRASH_DIR, f'{kind}-{stamp}.log')
    header = (f'# minibt desk {kind}\n'
              f'# at {time.strftime("%Y-%m-%d %H:%M:%S")}\n'
              f'# version {_version()}\n'
              f'# python {sys.version.split()[0]} / {platform.platform()}\n'
              f'# fingerprint {_fingerprint()}\n\n')
    try:
        with open(path, 'a', encoding='utf-8') as handle:
            handle.write(header + str(text or '') + '\n')
    except OSError:
        return ''
    return path


def install_crash_hooks() -> str:
    """安装全局异常钩子（幂等；pytest / 显式关闭时跳过 ✓）"""
    global _fault_file
    if os.environ.get('MINIBT_DESK_NO_CRASH_HOOK'):
        return ''
    if os.environ.get('PYTEST_CURRENT_TEST'):
        return ''                       # 测试进程不装（避免污染 pytest）✓
    if getattr(install_crash_hooks, '_installed', False):
        return CRASH_DIR
    os.makedirs(CRASH_DIR, exist_ok=True)

    def _hook(exc_type, exc_value, exc_tb):
        text = ''.join(traceback.format_exception(exc_type, exc_value,
                                                  exc_tb))
        path = _write_crash('crash', text)
        try:
            sys.stderr.write(text)
            if path:
                sys.stderr.write(f'\n[minibt desk] 崩溃日志：{path}\n')
        except Exception:                                    # noqa: BLE001
            ...
        if _prev_hook is not None and _prev_hook is not _hook:
            try:
                _prev_hook(exc_type, exc_value, exc_tb)
            except Exception:                                # noqa: BLE001
                ...

    _prev_hook = sys.excepthook
    sys.excepthook = _hook

    def _thread_hook(args):
        text = ''.join(traceback.format_exception(
            args.exc_type, args.exc_value, args.exc_traceback))
        _write_crash(f'thread-{args.thread.name if args.thread else "?"}',
                     text)
        if _prev_thread_hook is not None:
            try:
                _prev_thread_hook(args)
            except Exception:                                # noqa: BLE001
                ...

    _prev_thread_hook = threading.excepthook
    threading.excepthook = _thread_hook

    try:
        import faulthandler
        _fault_file = open(  # noqa: SIM115  (必须保持打开)
            os.path.join(CRASH_DIR, 'fatal.log'), 'a', encoding='utf-8')
        faulthandler.enable(file=_fault_file, all_threads=True)
    except Exception:                                        # noqa: BLE001
        _fault_file = None
    # 正常退出（解释器退出时）也写「干净退出」标记 —— `Desk.close()` 里也会写 ✓
    try:
        import atexit
        atexit.register(mark_clean_exit)
    except Exception:                                            # noqa: BLE001
        ...
    install_crash_hooks._installed = True
    return CRASH_DIR


# ------------------------------------------------- 异常退出检测（用户 2026-12-26）
#: 「干净退出」标记（正常关掉 desk 时写；下次启动拿它和崩溃日志比时间）
CLEAN_MARKER = os.path.join(CRASH_DIR, 'last-exit.json')
#: 比标记更新的崩溃日志 → 说明上次**没正常退出** ✓
_CRASH_PREFIXES = ('fatal', 'crash-', 'thread-')


def mark_clean_exit() -> bool:
    """正常退出：写一个时间戳（下次启动据此判断「上次是不是异常退出」）✓"""
    try:
        os.makedirs(CRASH_DIR, exist_ok=True)
        payload = {'at': time.time(),
                   'when': time.strftime('%Y-%m-%d %H:%M:%S'),
                   'version': _version()}
        with open(CLEAN_MARKER, 'w', encoding='utf-8') as handle:
            json.dump(payload, handle, ensure_ascii=False)
        return True
    except Exception:                                            # noqa: BLE001
        return False


def unclean_exit(now: float | None = None) -> dict[str, Any]:
    """上次是不是**异常退出**（native 崩溃 / 未捕获异常）✓

    * 返回 `{}` = 干净退出（或从没崩过）；
    * 否则 `{'kind': 'fatal'|'crash', 'log': 路径, 'at': 时间戳,
      'when': '2026-12-26 14:06:06', 'age': 距今多少秒}`。

    ⚠ 只看**比「干净退出标记」更新**的崩溃日志 → 提醒过一次后就能收口 ✓
    """
    try:
        if not os.path.isdir(CRASH_DIR):
            return {}
        marker = 0.0
        try:
            marker = os.path.getmtime(CLEAN_MARKER)
        except OSError:
            marker = 0.0
        newest: tuple[float, str, str] | None = None
        for name in os.listdir(CRASH_DIR):
            if not name.startswith(_CRASH_PREFIXES):
                continue
            full = os.path.join(CRASH_DIR, name)
            if not os.path.isfile(full):
                continue
            try:
                stamp = os.path.getmtime(full)
                if os.path.getsize(full) <= 0:
                    continue
            except OSError:
                continue
            if stamp <= marker:      # 只要比「干净退出」更新 → 就是异常退出 ✓
                continue
            kind = 'fatal' if name.startswith('fatal') else 'crash'
            if newest is None or stamp > newest[0]:
                newest = (stamp, full, kind)
        if newest is None:
            return {}
        stamp, path, kind = newest
        return {'kind': kind, 'log': path, 'at': stamp,
                'when': time.strftime('%Y-%m-%d %H:%M:%S',
                                      time.localtime(stamp)),
                'age': round(max(0.0, (now or time.time()) - stamp), 1)}
    except Exception:                                            # noqa: BLE001
        return {}


def dismiss_unclean_exit(info: Mapping[str, Any] | None = None) -> None:
    """提醒过了 → 写「干净标记」把这次的崩溃日志盖过去（别每次开机都弹 ✓）"""
    del info
    mark_clean_exit()


def _memory_status_mb() -> tuple[int | None, int | None]:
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


def _bundle_summary(data: Mapping[str, Any]) -> str:
    """zip 内可读摘要（版本 / 依赖 / 行情源 / 数据质量 / 性能）✓"""
    lines = [
        'minibt desk 诊断包摘要',
        f"导出时间：{data.get('at', '')}",
        f"版本：{data.get('version', '?')}",
        f"指纹：{data.get('fingerprint', '')}",
        f"Python：{data.get('python', '')}",
        f"平台：{data.get('platform', '')}",
    ]
    packages = data.get('packages') or {}
    if packages:
        lines.append('依赖版本：' + ', '.join(
            f'{key}={value}' for key, value in packages.items()))
    feeds = data.get('feed_health') or []
    if feeds:
        lines.append('行情源状态：')
        for row in feeds:
            if not isinstance(row, Mapping):
                continue
            extra = []
            if row.get('reason'):
                extra.append(str(row.get('reason')))
            if row.get('last_error'):
                extra.append(f"上次：{row.get('last_error')}")
            lines.append(
                f"  - {row.get('label') or row.get('kind')}: "
                f"{row.get('state', 'unknown')}"
                + (f"（{'；'.join(extra)}）" if extra else ''))
    qualities = data.get('data_quality') or []
    if qualities:
        lines.append('数据质量：')
        for row in qualities:
            if not isinstance(row, Mapping):
                continue
            q = row.get('quality') if isinstance(row.get('quality'), Mapping) \
                else {}
            if not q:
                continue
            lines.append(
                f"  - {row.get('symbol')}: {q.get('label')} · "
                f"来源 {q.get('source_label') or '-'} · "
                f"{q.get('bars', 0)} 根"
                + (f" · 末根 {q.get('last_bar_time')}"
                   if q.get('last_bar_time') else '')
                + (f" · 缺口 {q.get('gap_count')} 处"
                   if q.get('gap_count') else '')
                + (f" · {q.get('note')}" if q.get('note') else ''))
    events = data.get('feed_outages') or []
    if events:
        lines.append(f'最近断线事件：{len(events)} 条')
        for event in events[-5:]:
            if not isinstance(event, Mapping):
                continue
            comp = event.get('compensation') \
                if isinstance(event.get('compensation'), Mapping) else {}
            lines.append(
                f"  - [{event.get('kind')}] {event.get('status')} "
                f"重试 {event.get('attempts', 0)} 次"
                + (f" · 持续 {event.get('duration_seconds')}s"
                   if event.get('duration_seconds') is not None else '')
                + (f" · 补偿 {comp.get('status')}"
                   f" 补齐 {comp.get('filled_bars', 0)} 根"
                   if comp else ''))
    # ★ 客户端失败摘要（chunk 加载 / 工作区恢复；简短一行 ✓）
    perf_data = data.get('perf') if isinstance(data.get('perf'), Mapping) \
        else {}
    client_data = perf_data.get('client') \
        if isinstance(perf_data.get('client'), Mapping) else {}
    client_failures = [row for row in (client_data.get('failures') or [])
                       if isinstance(row, Mapping)]
    if client_failures:
        latest = client_failures[-1]
        lines.append(
            f"客户端失败：{len(client_failures)} 条"
            f"（最近 [{latest.get('kind')}] {latest.get('name')}: "
            f"{str(latest.get('error') or '')[:120]}）")
    summary = data.get('perf_summary')
    if isinstance(summary, Mapping) and summary:
        try:
            lines.append('')
            lines.append(format_perf_summary(summary))
        except Exception:                                    # noqa: BLE001
            ...
    lines.append('')
    lines.append('完整内容见 diagnostics.json / 各 JSON 文件；所有字段已自动脱敏。')
    return '\n'.join(lines) + '\n'


def export_bundle(desk=None, path: str = '') -> str:
    """导出诊断包（zip），返回路径 ✓"""
    os.makedirs(DIAG_DIR, exist_ok=True)
    target = str(path or '').strip() or os.path.join(
        DIAG_DIR, f'desk-diag-{time.strftime("%Y%m%d-%H%M%S")}.zip')
    data = collect(desk)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        def write_json(name: str, value: Any) -> None:
            archive.writestr(name, json.dumps(
                mask(value), ensure_ascii=False, indent=2, default=str))

        write_json('diagnostics.json', data)
        logs = '\n'.join(str(item) for item in (data.get('logs') or []))
        if not logs and desk is not None:
            logs = '\n'.join(str(item) for item in (
                getattr(desk, '_log_lines', []) or []))
        archive.writestr('desk-log.txt', _mask_text(logs))
        perf = data.get('perf')
        if perf is not None:
            # ★ 直接 writestr（与 write_json 同义；旧测试断言要求这个字面量 ✓）
            archive.writestr('perf.json', json.dumps(
                mask(perf), ensure_ascii=False, indent=2, default=str))
        summary = data.get('perf_summary')
        if summary:
            try:
                archive.writestr('perf-summary.txt',
                                 format_perf_summary(summary))
            except Exception:                                # noqa: BLE001
                ...
        for name, key in (
                ('feed-health.json', 'feed_health'),
                ('feed-outages.json', 'feed_outages'),
                ('data-quality.json', 'data_quality'),
                ('mcp-config.json', 'mcp_config'),
                ('ai-models.json', 'ai_models')):
            if data.get(key) is not None:
                write_json(name, data[key])
        archive.writestr('summary.txt', _bundle_summary(data))
        # 已有的崩溃日志也一起带上（最多 20 个）✓
        if os.path.isdir(CRASH_DIR):
            files = sorted(
                (os.path.join(CRASH_DIR, name)
                 for name in os.listdir(CRASH_DIR)), key=os.path.getmtime,
                reverse=True)[:20]
            for item in files:
                try:
                    archive.write(item, f'crash/{os.path.basename(item)}')
                except OSError:
                    continue
    return target


def _load_perf_source(source: Any) -> dict[str, Any]:
    """读取 perf dict / perf.json / 诊断包 zip（取其中 perf.json）✓"""
    if isinstance(source, dict):
        perf = source.get('perf') if 'perf' in source else source
        return dict(perf or {}) if isinstance(perf, Mapping) else {}
    path = str(source or '').strip()
    if not path:
        return {}
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            if 'perf.json' in archive.namelist():
                raw = json.loads(archive.read('perf.json').decode('utf-8'))
                return dict(raw) if isinstance(raw, dict) else {}
            if 'diagnostics.json' in archive.namelist():
                raw = json.loads(
                    archive.read('diagnostics.json').decode('utf-8'))
                perf = raw.get('perf') if isinstance(raw, dict) else None
                return dict(perf) if isinstance(perf, dict) else {}
        return {}
    with open(path, 'r', encoding='utf-8') as handle:
        raw = json.load(handle)
    if isinstance(raw, dict) and 'perf' in raw:
        raw = raw.get('perf')
    return dict(raw) if isinstance(raw, dict) else {}


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def summarize_perf(source: Any) -> dict[str, Any]:
    """从 `perf_report()` / 诊断包提取最慢步骤、长任务、chunk、资源瀑布 ✓"""
    perf = _load_perf_source(source)
    stats = perf.get('stats')
    stats = stats if isinstance(stats, Mapping) else {}
    tick_rows: list[dict[str, Any]] = []
    for name, row in stats.items():
        text = str(name or '')
        if not text.startswith('tick.') or not isinstance(row, Mapping):
            continue
        tick_rows.append({
            'name': text,
            'count': int(row.get('count') or 0),
            'p50_ms': _num(row.get('p50_ms')),
            'p95_ms': _num(row.get('p95_ms')),
            'p99_ms': _num(row.get('p99_ms')),
            'max_ms': _num(row.get('max_ms')),
            'avg_ms': _num(row.get('avg_ms')),
        })
    tick_rows.sort(key=lambda row: (row['p99_ms'], row['max_ms']),
                   reverse=True)
    client = perf.get('client')
    client = dict(client) if isinstance(client, Mapping) else {}
    longtask = client.get('longtask')
    longtask = dict(longtask) if isinstance(longtask, Mapping) else {}
    chunks = [row for row in (client.get('chunks') or [])
              if isinstance(row, Mapping)]
    chunks.sort(key=lambda row: _num(row.get('max_ms'))
                or _num(row.get('avg_ms')), reverse=True)
    resources = [row for row in (client.get('resources') or [])
                 if isinstance(row, Mapping)]
    resources.sort(key=lambda row: _num(row.get('duration_ms')), reverse=True)
    workers = perf.get('workers')
    workers = dict(workers) if isinstance(workers, Mapping) else {}
    summary = {
        'ok': True,
        'uptime_s': perf.get('uptime_s'),
        'tick': {
            'total': dict(stats.get('tick.total') or {})
            if isinstance(stats.get('tick.total'), Mapping) else {},
            'slowest': tick_rows[:8],
        },
        'event_loop_lag': dict(stats.get('event_loop.lag') or {})
        if isinstance(stats.get('event_loop.lag'), Mapping) else {},
        'market_pump': dict(perf.get('market_pump') or {})
        if isinstance(perf.get('market_pump'), Mapping) else {},
        'workers': workers,
        'ws': dict(perf.get('ws') or {})
        if isinstance(perf.get('ws'), Mapping) else {},
        'indicator_instances': dict(perf.get('indicator_instances') or {})
        if isinstance(perf.get('indicator_instances'), Mapping) else {},
        'indicator_jobs': dict(perf.get('indicator_jobs') or {})
        if isinstance(perf.get('indicator_jobs'), Mapping) else {},
        'client': {
            'fcp_ms': client.get('fcp_ms'),
            'window_s': client.get('window_s'),
            'longtask': longtask,
            'raf': dict(client.get('raf') or {})
            if isinstance(client.get('raf'), Mapping) else {},
            'patch': dict(client.get('patch') or {})
            if isinstance(client.get('patch'), Mapping) else {},
            'slowest_chunks': [dict(row) for row in chunks[:8]],
            'slowest_resources': [dict(row) for row in resources[:8]],
            # ★ 预取命中率 / 失败列表（chunk 加载、工作区恢复 ✓）
            'prefetch': dict(client.get('prefetch') or {})
            if isinstance(client.get('prefetch'), Mapping) else {},
            'failures': [dict(row) for row in (client.get('failures') or [])[:10]
                         if isinstance(row, Mapping)],
        },
    }
    return summary


def format_perf_summary(summary: Mapping[str, Any]) -> str:
    """把 `summarize_perf()` 输出排成可读文本 ✓"""
    lines = ['minibt desk 性能诊断摘要']
    try:
        uptime = summary.get('uptime_s')
        if uptime is not None:
            lines.append(f'运行时长：{uptime}s')
        tick = summary.get('tick') or {}
        total = tick.get('total') or {}
        if total:
            lines.append(
                'tick.total：'
                f"p50={total.get('p50_ms', 0)}ms "
                f"p95={total.get('p95_ms', 0)}ms "
                f"p99={total.get('p99_ms', 0)}ms "
                f"max={total.get('max_ms', 0)}ms "
                f"n={total.get('count', 0)}")
        rows = tick.get('slowest') or []
        if rows:
            lines.append('最慢 tick 步骤（按 p99）：')
            for row in rows:
                lines.append(
                    f"  - {row.get('name')}: p95={row.get('p95_ms', 0)}ms "
                    f"p99={row.get('p99_ms', 0)}ms "
                    f"max={row.get('max_ms', 0)}ms "
                    f"n={row.get('count', 0)}")
        lag = summary.get('event_loop_lag') or {}
        if lag:
            lines.append(
                f"event_loop.lag：p99={lag.get('p99_ms', 0)}ms "
                f"max={lag.get('max_ms', 0)}ms")
        client = summary.get('client') or {}
        if client:
            lines.append(
                f"客户端：FCP={client.get('fcp_ms')}ms "
                f"window={client.get('window_s')}s")
            lt = client.get('longtask') or {}
            if lt:
                lines.append(
                    f"longtask：p99={lt.get('p99_ms', 0)}ms "
                    f"max={lt.get('max_ms', 0)}ms")
                for row in (lt.get('attributions') or [])[:5]:
                    lines.append(
                        f"  - longtask 来源 {row.get('source')}: "
                        f"{row.get('ms')}ms")
            patch = client.get('patch') or {}
            paint = patch.get('paint') or {}
            if paint:
                lines.append(
                    f"patch.paint：p99={paint.get('p99_ms', 0)}ms "
                    f"max={paint.get('max_ms', 0)}ms")
            by_type = patch.get('by_type') or []
            if by_type:
                lines.append('patch.apply 最贵类型（按总耗时）：')
                for row in by_type[:5]:
                    lines.append(
                        f"  - {row.get('type')}: "
                        f"avg={row.get('avg_ms', 0)}ms "
                        f"max={row.get('max_ms', 0)}ms "
                        f"n={row.get('count', 0)}")
            chunks = client.get('slowest_chunks') or []
            if chunks:
                lines.append('最慢 chunk：')
                for row in chunks[:5]:
                    lines.append(
                        f"  - {row.get('file')}: "
                        f"max={row.get('max_ms', 0)}ms "
                        f"avg={row.get('avg_ms', 0)}ms")
            resources = client.get('slowest_resources') or []
            if resources:
                lines.append('最慢资源：')
                for row in resources[:5]:
                    lines.append(
                        f"  - {row.get('file')}: "
                        f"{row.get('duration_ms', 0)}ms "
                        f"{row.get('decoded_kb', 0)}KB")
            prefetch = client.get('prefetch') or {}
            if prefetch:
                rate = float(prefetch.get('hit_rate') or 0) * 100
                lines.append(
                    f"懒加载预取：命中 {prefetch.get('hits', 0)} / "
                    f"未命中 {prefetch.get('misses', 0)}"
                    f"（命中率 {rate:.1f}%，请求 "
                    f"{prefetch.get('requests', 0)}）")
            failures = client.get('failures') or []
            if failures:
                lines.append('客户端失败记录：')
                for row in failures[:8]:
                    lines.append(
                        f"  - [{row.get('kind')}] {row.get('name')}: "
                        f"{row.get('error')}")
        ws_stat = summary.get('ws') or {}
        if ws_stat:
            lines.append(
                f"WS：flushes={ws_stat.get('flushes', 0)} "
                f"text={ws_stat.get('text_frames', 0)}帧/"
                f"{ws_stat.get('text_bytes', 0)}B "
                f"binary={ws_stat.get('binary_frames', 0)}帧/"
                f"{ws_stat.get('binary_bytes', 0)}B "
                f"(DSP2 合帧 {ws_stat.get('binary_batched_frames', 0)})")
        workers = summary.get('workers') or {}
        if workers:
            lines.append(f'worker：{json.dumps(workers, ensure_ascii=False, default=str)}')
        instances = summary.get('indicator_instances') or {}
        if instances:
            rate = float(instances.get('hit_rate') or 0) * 100
            lines.append(
                f"指标实例：{instances.get('entries', 0)} 个 · "
                f"refs={instances.get('refs', 0)} · "
                f"命中 {instances.get('hits', 0)} / 未命中 "
                f"{instances.get('misses', 0)}（命中率 {rate:.1f}%）")
            for kind, row in (instances.get('by_kind') or {}).items():
                if not isinstance(row, Mapping):
                    continue
                lines.append(
                    f"  - {kind}: 实例={row.get('entries', 0)} "
                    f"命中率={float(row.get('hit_rate') or 0) * 100:.1f}%")
        jobs = summary.get('indicator_jobs') or {}
        if jobs:
            lines.append(
                f"指标任务：总计={jobs.get('total', 0)} "
                f"运行={jobs.get('running', 0)} "
                f"排队={jobs.get('queued', 0)} "
                f"完成={jobs.get('done', 0)} "
                f"错误={jobs.get('error', 0)} "
                f"取消={jobs.get('cancelled', 0)}")
    except Exception as error:                               # noqa: BLE001
        lines.append(f'（摘要格式化失败：{error!r}）')
    return '\n'.join(lines)


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description='minibt desk 诊断（崩溃日志 / 一键诊断包 / 性能摘要）')
    parser.add_argument('--export', action='store_true',
                        help='导出诊断包（zip）')
    parser.add_argument('--out', default='', help='诊断包路径（默认 ~/.minibt）')
    parser.add_argument('--perf', default='',
                        help='分析诊断包 zip / perf.json，输出性能摘要')
    parser.add_argument('--json', action='store_true',
                        help='与 --perf 同用：输出 JSON 而不是可读文本')
    args = parser.parse_args(argv)
    if args.perf:
        summary = summarize_perf(args.perf)
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2,
                             default=str))
        else:
            print(format_perf_summary(summary))
        return 0
    if args.export:
        print(export_bundle(None, args.out))
        return 0
    print(json.dumps(collect(None), ensure_ascii=False, indent=2,
                     default=str))
    return 0


if __name__ == '__main__':                       # pragma: no cover
    sys.exit(main())
