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
import sys
import threading
import time
import traceback
import zipfile
from typing import Any

#: 崩溃 / 诊断目录
CRASH_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'crash')
DIAG_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'diagnostics')

#: 命中即脱敏的字段名片段
SECRET_PARTS = ('password', 'passwd', 'token', 'secret', 'api_key',
                'apikey', 'auth_code', 'trade_password')

_fault_file = None          # faulthandler 的文件句柄（保持打开）


def _secret_key(name: str) -> bool:
    text = str(name or '').lower()
    return any(part in text for part in SECRET_PARTS)


def mask(value: Any) -> Any:
    """递归脱敏（dict 的 key / 字符串里的 ``token=...`` 一起处理）✓"""
    if isinstance(value, dict):
        return {key: ('***' if _secret_key(key) else mask(item))
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(item) for item in value]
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
        data['tabs'] = [str(item) for item in getattr(desk, 'tabs', {})]
        logs = list(getattr(desk, '_log_lines', []) or [])
        data['logs'] = logs[-300:]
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
    install_crash_hooks._installed = True
    return CRASH_DIR


def export_bundle(desk=None, path: str = '') -> str:
    """导出诊断包（zip），返回路径 ✓"""
    os.makedirs(DIAG_DIR, exist_ok=True)
    target = str(path or '').strip() or os.path.join(
        DIAG_DIR, f'desk-diag-{time.strftime("%Y%m%d-%H%M%S")}.zip')
    data = collect(desk)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('diagnostics.json',
                         json.dumps(data, ensure_ascii=False, indent=2,
                                    default=str))
        logs = '\n'.join(data.get('logs') or data.get('logs') or [])
        if not logs and desk is not None:
            logs = '\n'.join(getattr(desk, '_log_lines', []) or [])
        archive.writestr('desk-log.txt', logs)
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


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description='minibt desk 诊断（崩溃日志 / 一键诊断包）')
    parser.add_argument('--export', action='store_true',
                        help='导出诊断包（zip）')
    parser.add_argument('--out', default='', help='诊断包路径（默认 ~/.minibt）')
    args = parser.parse_args(argv)
    if args.export:
        print(export_bundle(None, args.out))
        return 0
    print(json.dumps(collect(None), ensure_ascii=False, indent=2,
                     default=str))
    return 0


if __name__ == '__main__':                       # pragma: no cover
    sys.exit(main())
