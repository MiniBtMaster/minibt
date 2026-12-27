#!/usr/bin/env python
"""一键发版前准备：打包 → 校验和 → 发布附注 → 产物校验 → 基线检查。

用法::

    python scripts/prepare_release.py
    python scripts/prepare_release.py --skip-build   # 只校验现有 dist
    python scripts/prepare_release.py --isolated     # 使用 build 隔离环境

步骤（可用 ``--skip-*`` 跳过）：
1. ``python -m build --sdist --no-isolation --outdir dist``
2. ``python -m build --wheel --no-isolation --outdir dist``
3. 清理 ``build/``，写入 ``dist/SHA256SUMS.txt``
4. ``scripts/check_sdist.py``（sdist + wheel 内容校验）
5. ``scripts/release_notes.py``（校验和 + 生成 ``dist/RELEASE_NOTES.md``）
6. ``scripts/check_perf_baseline.py --quiet``（固定性能基线红线）
7. ``scripts/check_dist_fresh.py dist/<最新 sdist>``（sdist 与工作区逐字节一致）
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_checksums(dist_dir: Path, root: Path | None = None) -> list[Path]:
    root = Path(root or ROOT).resolve()
    dist_dir = Path(dist_dir)
    artifacts = sorted(dist_dir.glob('*.whl')) + sorted(
        dist_dir.glob('*.tar.gz'))
    lines: list[str] = []
    prefix = ''
    try:
        if dist_dir.resolve().parent == root:
            prefix = f'{dist_dir.name}/'
    except OSError:
        prefix = ''
    for path in artifacts:
        lines.append(f'{sha256_file(path)} *{prefix}{path.name}')
    (dist_dir / 'SHA256SUMS.txt').write_text(
        '\n'.join(lines) + ('\n' if lines else ''), encoding='utf-8')
    return artifacts


def project_version(root: Path = ROOT) -> str:
    path = Path(root) / 'pyproject.toml'
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''
    match = re.search(r'^version\s*=\s*["\']([^"\']+)["\']',
                      text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ''


def changelog_version(root: Path = ROOT) -> str:
    path = Path(root) / 'docs' / 'changelog.md'
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''
    match = re.search(r'^##\s+\[?v?([0-9][A-Za-z0-9._-]*)',
                      text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ''


def artifact_versions(dist_dir: Path) -> list[str]:
    versions: list[str] = []
    pattern = re.compile(
        r'^pylightcharts-(.+?)(?:-py3-none-any)?\.(?:whl|tar\.gz)$')
    for path in (sorted(Path(dist_dir).glob('*.whl'))
                 + sorted(Path(dist_dir).glob('*.tar.gz'))):
        match = pattern.match(path.name)
        if match:
            versions.append(match.group(1))
    return versions


def check_version_consistency(root: Path = ROOT,
                              dist_dir: Path | None = None) -> dict[str, Any]:
    root = Path(root)
    dist_dir = Path(dist_dir or (root / 'dist'))
    py_version = project_version(root)
    log_version = changelog_version(root)
    artifacts = artifact_versions(dist_dir)
    problems: list[str] = []
    if not py_version:
        problems.append('无法从 pyproject.toml 读取版本号')
    if not log_version:
        problems.append('无法从 docs/changelog.md 读取最新版本号')
    if py_version and log_version and py_version != log_version:
        problems.append(
            f'版本不一致：pyproject.toml={py_version} '
            f'changelog.md={log_version}')
    if not artifacts:
        problems.append('dist 中没有找到发布产物（.whl / .tar.gz）')
    for version in artifacts:
        if py_version and version != py_version:
            problems.append(
                f'产物版本不一致：{version}（期望 {py_version}）')
    return {
        'ok': not problems,
        'pyproject': py_version,
        'changelog': log_version,
        'artifacts': artifacts,
        'problems': problems,
    }


def build_commands(dist_dir: Path, *, isolated: bool = False) -> list[list[str]]:
    common = [] if isolated else ['--no-isolation']
    return [
        [sys.executable, '-m', 'build', '--sdist', *common,
         '--outdir', str(dist_dir)],
        [sys.executable, '-m', 'build', '--wheel', *common,
         '--outdir', str(dist_dir)],
    ]


def plan_steps(args: argparse.Namespace, dist_dir: Path,
               root: Path = ROOT) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    if not args.skip_build:
        for label, command in zip(
                ('build sdist', 'build wheel'),
                build_commands(dist_dir, isolated=args.isolated)):
            steps.append({'label': label, 'command': command})
    steps.append({'label': 'write checksums', 'action': 'checksums'})
    if not args.skip_checks:
        steps.append({
            'label': 'check version consistency',
            'action': 'version',
        })
        if getattr(args, 'twine_check', False):
            steps.append({'label': 'twine check', 'action': 'twine'})
        steps.append({
            'label': 'check sdist + wheel',
            'command': [sys.executable, str(root / 'scripts' / 'check_sdist.py')],
        })
        steps.append({
            'label': 'release notes + checksum verify',
            'command': [
                sys.executable, str(root / 'scripts' / 'release_notes.py'),
                '--dist', str(dist_dir),
                '--out', str(dist_dir / 'RELEASE_NOTES.md'),
                '--quiet',
            ],
        })
    if getattr(args, 'sign', False):
        steps.append({
            'label': 'sign checksums',
            'action': 'sign',
            'key': str(getattr(args, 'gpg_key', '') or ''),
        })
    if getattr(args, 'verify_sign', False):
        steps.append({
            'label': 'verify checksum signature',
            'action': 'verify_sign',
        })
    if not args.skip_perf:
        steps.append({
            'label': 'perf baseline check',
            'command': [
                sys.executable, str(root / 'scripts' / 'check_perf_baseline.py'),
                '--quiet',
            ],
        })
    if not args.skip_fresh:
        sdists = sorted(dist_dir.glob('*.tar.gz'))
        if sdists:
            steps.append({
                'label': 'check dist fresh',
                'command': [
                    sys.executable,
                    str(root / 'scripts' / 'check_dist_fresh.py'),
                    str(sdists[-1]),
                ],
            })
    return steps


def run_steps(steps: list[dict[str, Any]], *, dist_dir: Path,
              root: Path = ROOT, quiet: bool = False) -> int:
    for step in steps:
        label = str(step.get('label') or '')
        if not quiet:
            print(f'==> {label}', flush=True)
        action = str(step.get('action') or '')
        if action == 'checksums':
            write_checksums(dist_dir, root=root)
            build_dir = root / 'build'
            if build_dir.is_dir():
                shutil.rmtree(build_dir, ignore_errors=True)
            continue
        if action == 'version':
            checked = check_version_consistency(root, dist_dir)
            if not checked['ok']:
                for problem in checked['problems']:
                    print(f'[prepare-release] {problem}', file=sys.stderr)
                return 1
            if not quiet:
                print(f"  版本一致：{checked['pyproject']} "
                      f"（产物 {len(checked['artifacts'])} 个）")
            continue
        if action == 'twine':
            artifacts = (sorted(dist_dir.glob('*.whl'))
                         + sorted(dist_dir.glob('*.tar.gz')))
            command = [sys.executable, '-m', 'twine', 'check',
                       *[str(path) for path in artifacts]]
        elif action == 'sign':
            command = ['gpg', '--batch', '--yes', '--detach-sign',
                       '--armor']
            key = str(step.get('key') or '')
            if key:
                command.extend(['-u', key])
            command.append(str(dist_dir / 'SHA256SUMS.txt'))
        elif action == 'verify_sign':
            command = ['gpg', '--verify',
                       str(dist_dir / 'SHA256SUMS.txt.asc'),
                       str(dist_dir / 'SHA256SUMS.txt')]
        else:
            command = [str(item) for item in step.get('command') or []]
        if not command:
            continue
        completed = subprocess.run(command, cwd=str(root))
        if completed.returncode != 0:
            print(f'[prepare-release] 失败：{label} (rc='
                  f'{completed.returncode})', file=sys.stderr)
            return int(completed.returncode or 1)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='一键发版前准备（打包 + 校验 + 发布附注）')
    parser.add_argument('--dist', default=str(ROOT / 'dist'))
    parser.add_argument('--skip-build', action='store_true')
    parser.add_argument('--skip-checks', action='store_true')
    parser.add_argument('--skip-perf', action='store_true')
    parser.add_argument('--skip-fresh', action='store_true')
    parser.add_argument('--isolated', action='store_true',
                        help='使用 build 隔离环境（默认 --no-isolation）')
    parser.add_argument('--twine-check', action='store_true',
                        help='打包后运行 python -m twine check')
    parser.add_argument('--sign', action='store_true',
                        help='用 gpg 对 dist/SHA256SUMS.txt 生成 .asc 签名')
    parser.add_argument('--gpg-key', default='',
                        help='--sign 使用的 gpg key id / 邮箱')
    parser.add_argument('--verify-sign', action='store_true',
                        help='用 gpg --verify 校验 SHA256SUMS.txt.asc 签名')
    parser.add_argument('--check-version', action='store_true',
                        help='只检查版本一致性并退出')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args(argv)
    if args.check_version:
        checked = check_version_consistency(ROOT, Path(args.dist))
        if not checked['ok']:
            for problem in checked['problems']:
                print(f'[prepare-release] {problem}', file=sys.stderr)
            return 1
        if not args.quiet:
            print(f"  版本一致：{checked['pyproject']} "
                  f"（产物 {len(checked['artifacts'])} 个）")
        return 0
    dist_dir = Path(args.dist)
    dist_dir.mkdir(parents=True, exist_ok=True)
    steps = plan_steps(args, dist_dir)
    return run_steps(steps, dist_dir=dist_dir, quiet=args.quiet)


if __name__ == '__main__':
    raise SystemExit(main())
