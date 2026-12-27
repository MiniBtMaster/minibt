"""XTP-CTPAPI 动态库助手：下载 / 安装 / 还原 / 自检。

openctp 的方案：``openctp-ctp``（CTPAPI-Python）默认加载包目录里的
``thosttraderapi_se.dll`` / ``thostmduserapi_se.dll``；把这两个文件换成
XTP 版本，同一套 CTP 代码就直连 XTP 柜台 ✓

⚠ 版本必须一致：``openctp-ctp`` 的版本要和 XTP 动态库版本相同
（6.7.x 的 XTP 包目前下载 404；推荐 6.6.9 → ``pip install openctp-ctp==6.6.9.9``）。

用法::

    python -m minibt.desk.ctp.xtp status
    python -m minibt.desk.ctp.xtp download --version 6.6.9
    python -m minibt.desk.ctp.xtp install ~/.minibt/ctpapi/xtp_6.6.9.zip
    python -m minibt.desk.ctp.xtp install --download 6.6.9
    python -m minibt.desk.ctp.xtp restore          # 换回原版 CTP 动态库

设计：只动 ``openctp_ctp`` **包目录内**的两个文件，首次安装前备份成
``*.ctp-bak``，并写 ``.xtp.json`` 记录版本 / sha256，随时可还原 ✓
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from .profiles import XTP_DEFAULT_VERSION, XTP_DLL_VERSIONS, XTP_DOWNLOAD

#: 两个动态库（Windows / Linux）
DLL_NAMES = {
    'win32': ('thosttraderapi_se.dll', 'thostmduserapi_se.dll'),
    'linux': ('thosttraderapi_se.so', 'thostmduserapi_se.so'),
}

#: 备份后缀 / 标记文件
BACKUP_SUFFIX = '.ctp-bak'
MARKER = '.xtp.json'


def platform_key() -> str:
    return 'win32' if os.name == 'nt' else 'linux'


def dll_names() -> tuple[str, ...]:
    return DLL_NAMES.get(platform_key(), DLL_NAMES['linux'])


def extra_names() -> tuple[str, ...]:
    """XTP 封装库依赖的中泰原生 DLL / SO（同目录）✓"""
    if platform_key() == 'win32':
        return ('xtptraderapi.dll', 'xtpquoteapi.dll')
    return ('libxtptraderapi.so', 'libxtpquoteapi.so')


def _lib_dir(folder: Path) -> Path:
    sibling = folder.parent / (folder.name + '.libs')
    return sibling if sibling.is_dir() else folder


def _targets(folder: Path, name: str) -> list[Path]:
    """openctp wheel 用带 hash 的 DLL 名（`thost...-abc.dll`）✓"""
    if name in extra_names():
        return [_lib_dir(folder) / name]
    stem, suffix = Path(name).stem, Path(name).suffix
    found: list[Path] = []
    for folder_item in (folder, _lib_dir(folder)):
        found.extend(folder_item.glob(f'{stem}-*{suffix}'))
    return found or [folder / name]


def package_dir() -> Path | None:
    """``openctp_ctp`` 包目录（没装 → None ✓）"""
    try:
        import openctp_ctp
    except Exception:                                        # noqa: BLE001
        return None
    return Path(openctp_ctp.__file__).resolve().parent


def installed_version() -> str:
    """当前 ``openctp-ctp`` 版本（拿不到 → 空串 ✓）"""
    try:
        from importlib import metadata
        return str(metadata.version('openctp-ctp'))
    except Exception:                                        # noqa: BLE001
        return ''


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()[:16]


def status() -> dict[str, Any]:
    """自检：包目录 / 版本 / 是否已装 XTP 库 / 备份是否在 ✓"""
    folder = package_dir()
    result: dict[str, Any] = {
        'package': str(folder) if folder else '',
        'version': installed_version(),
        'platform': platform_key(),
        'installed': False,
        'marker': {},
        'files': [],
        'backups': [],
        'error': '',
    }
    if folder is None:
        result['error'] = '未安装 openctp-ctp（pip install "minibt[ctp]"）'
        return result
    marker_path = folder / MARKER
    if marker_path.is_file():
        try:
            result['marker'] = json.loads(
                marker_path.read_text(encoding='utf-8'))
            result['installed'] = True
        except ValueError:
            ...
    for name in dll_names():
        path = folder / name
        if path.is_file():
            result['files'].append({'name': name,
                                    'size': path.stat().st_size,
                                    'sha256': _sha256(path)[:12],
                                    'mtime': int(path.stat().st_mtime)})
        if (folder / (name + BACKUP_SUFFIX)).is_file():
            result['backups'].append(name)
    wanted = str(result['marker'].get('version') or '')
    if wanted and result['version'] and not result['version'].startswith(
            wanted):
        result['warning'] = (f"openctp-ctp 版本 {result['version']} 与 XTP "
                             f"动态库 {wanted} 不一致（必须相同）")
    return result


def download(version: str = XTP_DEFAULT_VERSION, *,
             dest_dir: str = '') -> Path:
    """从 openctp.cn 下载 XTP 动态库 zip（缓存到 ``~/.minibt/ctpapi/``）✓"""
    version = str(version or XTP_DEFAULT_VERSION)
    if version not in XTP_DLL_VERSIONS:
        raise ValueError(f'未知 XTP 版本 {version!r}；可选：'
                         + ', '.join(XTP_DLL_VERSIONS))
    folder = Path(dest_dir or (Path.home() / '.minibt' / 'ctpapi'))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'xtp_{version}.zip'
    if target.is_file() and target.stat().st_size > 0:
        return target
    url = XTP_DOWNLOAD.format(version=version)
    request = urllib.request.Request(
        url, headers={'User-Agent': 'Mozilla/5.0 (minibt-desk)',
                      'Referer': 'http://www.openctp.cn/XTP-CTPAPI.html'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = response.read()
    except Exception as error:
        raise RuntimeError(
            f'自动下载失败（{error}）。openctp 站点可能限流 / 改版：'
            '请手动打开 http://www.openctp.cn/XTP-CTPAPI.html ，'
            f'下载 xtp_{version}.zip，然后运行 '
            f'`python -m minibt.desk.ctp.xtp install <zip 路径>`') from error
    if len(data) < 1024:
        raise RuntimeError(f'下载内容异常（{len(data)} 字节）：{url}')
    target.write_bytes(data)
    return target


def _pick_dlls(zip_path: Path) -> dict[str, bytes]:
    """从 zip 里挑出当前平台 / 位数的动态库（含 XTP 原生依赖 ✓）

    注意：Windows 的 zip 同时有 ``win32/`` 和 ``win64/``；以前只看
    ``'win'`` 会挑到 32 位 DLL → `%1 不是有效的 Win32 应用程序` ✗
    """
    want = {name.lower() for name in (*dll_names(), *extra_names())}
    if platform_key() == 'win32':
        arch = 'win64' if sys.maxsize > 2 ** 32 else 'win32'
    else:
        arch = 'lin32' if sys.maxsize <= 2 ** 32 else 'lin64'
    found: dict[str, tuple[int, bytes]] = {}
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            base = Path(info.filename).name.lower()
            if base not in want:
                continue
            path = '/' + info.filename.replace('\\', '/').lower() + '/'
            score = 1 + (4 if f'/{arch}/' in path else 0)
            data = archive.read(info)
            current = found.get(base)
            if current is None or score > current[0]:
                found[base] = (score, data)
    missing_thost = {name.lower() for name in dll_names()} - set(found)
    if missing_thost:
        raise RuntimeError(
            f'压缩包里缺少 {sorted(missing_thost)}（当前平台 {arch}）；'
            '请确认下载的是对应平台的 XTP-CTPAPI 包')
    return {name: data for name, (_score, data) in found.items()}

def install(source: str, *, version: str = '', dry_run: bool = False) -> dict:
    """把 XTP 动态库装进 ``openctp_ctp``（**自动备份**，可 restore ✓）"""
    folder = package_dir()
    if folder is None:
        raise RuntimeError('未安装 openctp-ctp：先 pip install "minibt[ctp]"')
    zip_path = Path(source)
    if zip_path.is_dir():
        # 允许直接给解压目录（里面要有两个动态库）
        tmp = Path(tempfile.mkdtemp(prefix='minibt-xtp-'))
        zip_path = tmp / 'xtp.zip'
        with zipfile.ZipFile(zip_path, 'w') as archive:
            for item in Path(source).rglob('*'):
                if item.is_file() and item.name.lower() in {
                        name.lower() for name in dll_names()}:
                    archive.write(item, item.name)
    if not zip_path.is_file():
        raise FileNotFoundError(f'找不到文件：{zip_path}')
    payload = _pick_dlls(zip_path)
    guessed = version or ''
    if not guessed:
        stem = zip_path.stem.lower()
        for item in XTP_DLL_VERSIONS:
            if item.lower() in stem:
                guessed = item
                break
    result: dict[str, Any] = {
        'package': str(folder), 'version': guessed,
        'files': [], 'backups': [], 'dry_run': bool(dry_run),
    }
    # 版本一致性（openctp-ctp 与 XTP 动态库）
    current = installed_version()
    if guessed and current and not current.startswith(guessed):
        result['warning'] = (f'openctp-ctp {current} 与 XTP 动态库 {guessed} '
                             f'版本不一致 → 建议 pip install '
                             f'"openctp-ctp=={guessed}.*"')
    targets: dict[str, list[str]] = {}
    for name, data in payload.items():
        result['files'].append({'name': name, 'bytes': len(data)})
        if dry_run:
            continue
        for target in _targets(folder, name):
            backup = target.parent / (target.name + BACKUP_SUFFIX)
            targets.setdefault(name, []).append(str(target))
            if target.is_file() and not backup.is_file():
                shutil.copy2(target, backup)
                result['backups'].append(str(backup))
            try:
                target.write_bytes(data)
            except PermissionError:
                # Windows 上目标 DLL 已被正在运行的 desk 加载 → 不能直接写。
                # 改名后写新文件：老进程继续用旧句柄，新进程拿到 XTP ✓
                stale = target.with_name(target.name + '.loaded-old')
                try:
                    if stale.exists():
                        stale.unlink()
                except OSError:
                    ...
                try:
                    os.replace(target, stale)
                except PermissionError as rename_error:
                    raise RuntimeError(
                        'XTP 动态库正被运行中的 desk 占用：请先关闭所有 '
                        'desk 窗口（`python -m minibt desk`），再执行 '
                        '`python -m minibt.desk.ctp.xtp install ...`')                         from rename_error
                target.write_bytes(data)
                result.setdefault('loaded_old', []).append(str(stale))
    if not dry_run:
        marker = {'name': 'xtp', 'version': guessed,
                  'source': zip_path.name, 'targets': targets,
                  'files': {name: hashlib.sha256(data).hexdigest()[:16]
                            for name, data in payload.items()}}
        (folder / MARKER).write_text(
            json.dumps(marker, ensure_ascii=False, indent=2),
            encoding='utf-8')
        result['marker'] = marker
    return result


def restore() -> dict[str, Any]:
    """还原成安装前的 CTP 动态库（删除标记 ✓）"""
    folder = package_dir()
    if folder is None:
        raise RuntimeError('未安装 openctp-ctp')
    restored = []
    marker = folder / MARKER
    data: dict[str, Any] = {}
    if marker.is_file():
        try:
            data = json.loads(marker.read_text(encoding='utf-8'))
        except ValueError:
            data = {}
    # 新标记：按安装时实际写入的（可能是 hashed）路径还原 ✓
    for name, paths in (data.get('targets') or {}).items():
        for raw in paths:
            target = Path(str(raw))
            backup = target.parent / (target.name + BACKUP_SUFFIX)
            if backup.is_file():
                try:
                    shutil.copy2(backup, target)
                except PermissionError:
                    stale = target.with_name(target.name + '.loaded-old')
                    try:
                        if stale.exists():
                            stale.unlink()
                    except OSError:
                        ...
                    os.replace(target, stale)
                    shutil.copy2(backup, target)
                restored.append(name)
                break
    if not restored:
        for name in dll_names():
            target = folder / name
            backup = folder / (name + BACKUP_SUFFIX)
            if backup.is_file():
                shutil.copy2(backup, target)
                restored.append(name)
    if marker.is_file():
        marker.unlink()
    return {'package': str(folder), 'restored': restored}


def format_status(info: dict[str, Any]) -> str:
    marker = info.get('marker') or {}
    installed = '未安装（当前是标准 CTP 库）'
    if info.get('installed'):
        installed = '已安装 ' + str(marker.get('version') or '')
    lines = [
        f"openctp-ctp : {info.get('version') or '（未安装）'}",
        f"包目录      : {info.get('package') or '-'}",
        f"平台        : {info.get('platform')}",
        f"XTP 动态库  : {installed}",
    ]
    for item in info.get('files') or []:
        lines.append(f"  {item['name']}  {item['size']} bytes  "
                     f"sha256:{item['sha256']}")
    if info.get('backups'):
        lines.append('可还原备份  : ' + ', '.join(info['backups']))
    if info.get('warning'):
        lines.append('⚠ ' + str(info['warning']))
    if info.get('error'):
        lines.append('✗ ' + str(info['error']))
    return '\n'.join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description='XTP-CTPAPI 动态库助手（openctp 方案：换 DLL 直连 XTP）')
    sub = parser.add_subparsers(dest='cmd')
    sub.add_parser('status', help='自检：包目录 / 版本 / 是否已装 XTP 库')
    p_download = sub.add_parser('download', help='从 openctp.cn 下载 XTP 动态库')
    p_download.add_argument('--version', default=XTP_DEFAULT_VERSION,
                            choices=XTP_DLL_VERSIONS)
    p_install = sub.add_parser('install', help='安装 XTP 动态库（自动备份）')
    p_install.add_argument('source', nargs='?', default='',
                           help='zip 路径（不给则配合 --download）')
    p_install.add_argument('--download', default='',
                           help='先下载指定版本再装（如 6.7.2）')
    p_install.add_argument('--dry-run', action='store_true')
    sub.add_parser('restore', help='还原安装前的 CTP 动态库')
    args = parser.parse_args(argv)
    cmd = args.cmd or 'status'
    try:
        if cmd == 'status':
            print(format_status(status()))
        elif cmd == 'download':
            path = download(args.version)
            print(f'已下载：{path}')
        elif cmd == 'install':
            source = args.source
            if args.download:
                source = str(download(args.download))
            if not source:
                print('需要 zip 路径，或用 --download <版本>')
                return 2
            result = install(source, version=args.download or '',
                             dry_run=args.dry_run)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif cmd == 'restore':
            print(json.dumps(restore(), ensure_ascii=False, indent=2))
    except Exception as error:                               # noqa: BLE001
        print(f'失败：{error}')
        return 1
    return 0


if __name__ == '__main__':                       # pragma: no cover
    sys.exit(main())
