#!/usr/bin/env python
"""从 dist/SHA256SUMS.txt 生成发布附注（release notes）并校验产物哈希。

用法::

    python scripts/release_notes.py --dist dist --out dist/RELEASE_NOTES.md
    python scripts/release_notes.py --dist dist --write-sums

行为：
* 若 ``SHA256SUMS.txt`` 不存在，默认按磁盘产物计算哈希（``--write-sums``
  会写回 ``SHA256SUMS.txt``）；
* 若存在，则逐项校验磁盘文件哈希，并在发现不匹配 / 缺少产物时返回 1；
* ``--out`` 为空时不写文件，只打印 Markdown。
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import tarfile
import time
import zipfile
from pathlib import Path
from typing import Any

SUM_RE = re.compile(r'^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$')
ARTIFACT_RE = re.compile(
    r'^pylightcharts-(.+?)(?:-py3-none-any)?\.(?:whl|tar\.gz)$')


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def parse_sums(text: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for raw in str(text or '').splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        match = SUM_RE.match(line)
        if not match:
            continue
        digest, name = match.group(1).lower(), match.group(2).replace('\\', '/')
        rows.append((Path(name).name, digest))
    return rows


def _wheel_metadata_version(path: Path) -> str | None:
    """读取 wheel METADATA 里的 Version（读不到返回 None）✓"""
    try:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.startswith('pylightcharts-') \
                        and name.endswith('.dist-info/METADATA'):
                    text = archive.read(name).decode('utf-8', errors='replace')
                    match = re.search(r'^Version:\s*(.+?)\s*$', text,
                                      flags=re.MULTILINE)
                    return match.group(1).strip() if match else ''
    except (OSError, zipfile.BadZipFile):
        return None
    return ''


def _sdist_metadata_version(path: Path) -> str | None:
    """读取 sdist 内 PKG-INFO 的 Version（读不到返回 None）✓"""
    try:
        with tarfile.open(path, 'r:*') as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                name = member.name.replace('\\', '/')
                if not name.endswith('/PKG-INFO') and name != 'PKG-INFO':
                    continue
                handle = archive.extractfile(member)
                if handle is None:
                    continue
                text = handle.read().decode('utf-8', errors='replace')
                match = re.search(r'^Version:\s*(.+?)\s*$', text,
                                  flags=re.MULTILINE)
                return match.group(1).strip() if match else ''
    except (OSError, tarfile.TarError):
        return None
    return ''


def _pyproject_version(dist_dir: Path) -> str:
    path = Path(dist_dir).parent / 'pyproject.toml'
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''
    match = re.search(r'^version\s*=\s*["\']([^"\']+)["\']',
                      text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ''


def _artifact_paths(dist_dir: Path) -> list[Path]:
    paths = sorted(dist_dir.glob('*.whl')) + sorted(dist_dir.glob('*.tar.gz'))
    return [path for path in paths if path.is_file()]


def extract_version(names: list[str]) -> str:
    for name in names:
        match = ARTIFACT_RE.match(name)
        if match:
            return match.group(1)
    return 'unknown'


def collect_artifacts(dist_dir: Path, *,
                      write_sums: bool = False) -> dict[str, Any]:
    dist_dir = Path(dist_dir)
    paths = _artifact_paths(dist_dir)
    problems: list[str] = []
    sums_file = dist_dir / 'SHA256SUMS.txt'
    listed: dict[str, str] = {}
    if sums_file.is_file():
        listed = dict(parse_sums(
            sums_file.read_text(encoding='utf-8', errors='replace')))
    version = extract_version([path.name for path in paths])
    py_version = _pyproject_version(dist_dir)
    if py_version and version and py_version != version:
        problems.append(
            f'产物版本与 pyproject.toml 不一致：{version} != {py_version}')
    artifacts: list[dict[str, Any]] = []
    for path in paths:
        digest = sha256_file(path)
        expected = listed.get(path.name)
        if expected is not None and expected.lower() != digest:
            problems.append(
                f'hash mismatch: {path.name} (listed {expected}, actual {digest})')
        if path.suffix == '.whl':
            meta_version = _wheel_metadata_version(path)
            if meta_version is None:
                problems.append(f'无法读取 wheel 元数据：{path.name}')
            elif not meta_version:
                problems.append(f'wheel METADATA 缺少 Version：{path.name}')
            elif version and meta_version != version:
                problems.append(
                    f'wheel METADATA 版本不一致：{path.name}'
                    f'（{meta_version} != {version}）')
        elif path.name.endswith('.tar.gz'):
            sdist_version = _sdist_metadata_version(path)
            if sdist_version is None:
                problems.append(f'无法读取 sdist 元数据：{path.name}')
            elif not sdist_version:
                problems.append(f'sdist PKG-INFO 缺少 Version：{path.name}')
            elif version and sdist_version != version:
                problems.append(
                    f'sdist PKG-INFO 版本不一致：{path.name}'
                    f'（{sdist_version} != {version}）')
        artifacts.append({
            'name': path.name,
            'size_bytes': path.stat().st_size,
            'sha256': digest,
            'listed': expected,
        })
    for name in sorted(set(listed) - {item['name'] for item in artifacts}):
        problems.append(f'listed but missing from dist: {name}')
    if write_sums:
        lines = [f"{item['sha256']} *{item['name']}" for item in artifacts]
        sums_file.write_text(
            '\n'.join(lines) + ('\n' if lines else ''), encoding='utf-8')
    signature_file = dist_dir / 'SHA256SUMS.txt.asc'
    return {
        'version': version,
        'pyproject_version': py_version,
        'dist_dir': str(dist_dir),
        'artifacts': artifacts,
        'problems': problems,
        'sums_file': str(sums_file) if sums_file.is_file() else '',
        'signature': signature_file.is_file(),
    }


def _human_size(size: int) -> str:
    value = float(size or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if value < 1024.0 or unit == 'GB':
            return f'{value:.1f} {unit}'
        value /= 1024.0
    return f'{value:.1f} GB'


def extract_highlights(path: Any) -> str:
    """从手写发布说明里提取 `## Highlights` 段落（可选）✓"""
    if not path:
        return ''
    candidate = Path(str(path))
    if not candidate.is_file():
        return ''
    try:
        text = candidate.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''
    match = re.search(
        r'^##\s+Highlights\s*$(.*?)(?=^##\s+|\Z)',
        text, flags=re.MULTILINE | re.DOTALL)
    return match.group(1).strip() if match else ''


def extract_changelog_section(path: Any, version: str) -> str:
    """从 docs/changelog.md 提取指定版本的段落（Highlights 回退）✓"""
    if not path or not version:
        return ''
    candidate = Path(str(path))
    if not candidate.is_file():
        return ''
    try:
        text = candidate.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''
    pattern = re.compile(
        r'^##\s+\[?v?' + re.escape(str(version))
        + r'\]?(?:\s|$)[^\n]*\n(.*?)(?=^##\s+|\Z)',
        flags=re.MULTILINE | re.DOTALL)
    match = pattern.search(text)
    return match.group(1).strip() if match else ''


def render_notes(info: dict[str, Any], highlights: str = '') -> str:
    version = str(info.get('version') or 'unknown')
    lines = [
        f'# pylightcharts {version} release artifacts',
        '',
        f'Generated: {time.strftime("%Y-%m-%d %H:%M:%S")}',
        '',
    ]
    if highlights:
        lines.extend(['## Highlights', '', highlights, ''])
    lines.extend([
        '| File | Size | SHA256 |',
        '| --- | ---: | --- |',
    ])
    for item in info.get('artifacts') or []:
        lines.append(
            f"| `{item['name']}` | {_human_size(item['size_bytes'])} "
            f"| `{item['sha256']}` |")
    verify_lines = ['cd dist && sha256sum -c SHA256SUMS.txt']
    if info.get('signature'):
        verify_lines.append(
            'gpg --verify SHA256SUMS.txt.asc SHA256SUMS.txt')
    verify_lines.append('# Windows: certutil -hashfile <file> SHA256')
    lines.extend([
        '',
        '## Verify',
        '',
        '```bash',
        *verify_lines,
        '```',
        '',
        '## Install',
        '',
        '```bash',
        f'python -m pip install pylightcharts=={version}',
        '```',
        '',
        '## Publish',
        '',
        '```bash',
        f'python -m twine upload dist/pylightcharts-{version}*.whl '
        f'dist/pylightcharts-{version}*.tar.gz',
        '```',
        '',
        '## Release attachments',
        '',
        '- `RELEASE_NOTES.md`（本文件）',
        '- `SHA256SUMS.txt`',
        *( ['- `SHA256SUMS.txt.asc`（gpg 签名）']
           if info.get('signature') else [] ),
        '',
    ])
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='校验发布产物哈希并生成 RELEASE_NOTES.md')
    parser.add_argument('--dist', default='dist')
    parser.add_argument('--out', default='',
                        help='输出 Markdown（默认 dist/RELEASE_NOTES.md）')
    parser.add_argument('--write-sums', action='store_true',
                        help='写回 dist/SHA256SUMS.txt')
    parser.add_argument('--highlights', default='',
                        help='手写发布说明 Markdown（默认自动找 dist/RELEASE_<ver>.md）')
    parser.add_argument('--changelog', default='',
                        help='changelog.md 路径（Highlights 回退；默认 docs/changelog.md）')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args(argv)
    dist_dir = Path(args.dist)
    info = collect_artifacts(dist_dir, write_sums=args.write_sums)
    version = str(info.get('version') or '')
    highlights_path = args.highlights
    if not highlights_path and version:
        auto = dist_dir / f'RELEASE_{version}.md'
        highlights_path = str(auto) if auto.is_file() else ''
    highlights = extract_highlights(highlights_path)
    if not highlights:
        changelog_path = Path(args.changelog) if args.changelog else None
        if changelog_path is None:
            for candidate in (dist_dir.parent / 'docs' / 'changelog.md',
                              Path.cwd() / 'docs' / 'changelog.md'):
                if candidate.is_file():
                    changelog_path = candidate
                    break
        highlights = extract_changelog_section(changelog_path, version)
    notes = render_notes(info, highlights=highlights)
    out = Path(args.out) if args.out else dist_dir / 'RELEASE_NOTES.md'
    if args.out != '-':
        out.write_text(notes, encoding='utf-8')
    if not args.quiet:
        print(notes)
        for problem in info['problems']:
            print(f'PROBLEM {problem}', file=sys.stderr)
    return 1 if info['problems'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
