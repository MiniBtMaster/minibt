# coding: utf-8
"""发布产物 SHA256 生成 / 校验（G10 本地信任材料）。

用法::

    # 对一个目录（或若干文件）生成 SHA256SUMS.txt
    python scripts/hash_release.py dist-1.4.0 --out dist-1.4.0/SHA256SUMS.txt

    # 校验（默认找同目录的 SHA256SUMS.txt；也可显式传路径）
    python scripts/hash_release.py --verify dist-1.4.0/SHA256SUMS.txt

只使用标准库；输出格式与 `sha256sum -c` 兼容（`<hex>  <filename>`）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from typing import Iterable

SKIP_NAMES = {'SHA256SUMS.txt', 'SHA256SUMS'}


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def collect_files(targets: Iterable[str]) -> list[str]:
    out: list[str] = []
    for raw in targets:
        path = os.path.abspath(str(raw))
        if os.path.isdir(path):
            for name in sorted(os.listdir(path)):
                if name in SKIP_NAMES:
                    continue
                full = os.path.join(path, name)
                if os.path.isfile(full):
                    out.append(full)
        elif os.path.isfile(path):
            out.append(path)
        else:
            raise FileNotFoundError(path)
    # 去重保序
    seen: set[str] = set()
    unique = []
    for path in out:
        if path not in seen:
            seen.add(path)
            unique.append(path)
    return unique


def build_checksums(files: Iterable[str],
                    base_dir: str = '') -> list[dict]:
    base = os.path.abspath(base_dir) if base_dir else ''
    rows: list[dict] = []
    for path in files:
        full = os.path.abspath(path)
        name = full
        if base:
            try:
                name = os.path.relpath(full, base).replace(os.sep, '/')
            except ValueError:
                name = os.path.basename(full)
        rows.append({
            'path': full,
            'name': name,
            'sha256': sha256_file(full),
            'bytes': os.path.getsize(full),
        })
    rows.sort(key=lambda row: row['name'])
    return rows


def write_sums(targets: Iterable[str], out: str = '',
               base_dir: str = '') -> str:
    files = collect_files(targets)
    if not files:
        raise FileNotFoundError('没有可哈希的文件')
    base = os.path.abspath(base_dir) if base_dir else os.path.dirname(
        files[0]) if len(files) == 1 else ''
    # 若目标是单个目录 → 相对该目录；多目标 → 相对公共父目录
    targets_list = [os.path.abspath(str(item)) for item in targets]
    if len(targets_list) == 1 and os.path.isdir(targets_list[0]):
        base = targets_list[0]
    elif base_dir:
        base = os.path.abspath(base_dir)
    else:
        try:
            base = os.path.commonpath(
                [os.path.dirname(path) for path in files])
        except ValueError:
            base = ''
    rows = build_checksums(files, base)
    target = os.path.abspath(out) if out else os.path.join(
        base or os.path.dirname(files[0]), 'SHA256SUMS.txt')
    os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
    with open(target, 'w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(f"{row['sha256']}  {row['name']}\n")
    return target


def parse_sums(path: str) -> list[dict]:
    rows: list[dict] = []
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            text = line.strip()
            if not text or text.startswith('#'):
                continue
            parts = text.split(None, 1)
            if len(parts) != 2:
                continue
            rows.append({'sha256': parts[0].lower(),
                         'name': parts[1].strip().lstrip('*')})
    return rows


def verify_sums(path: str, base_dir: str = '') -> dict:
    target = os.path.abspath(path)
    base = os.path.abspath(base_dir) if base_dir else os.path.dirname(target)
    rows = parse_sums(target)
    results = []
    ok = bool(rows)
    for row in rows:
        full = os.path.join(base, row['name'])
        exists = os.path.isfile(full)
        actual = sha256_file(full) if exists else ''
        matches = exists and actual == row['sha256']
        if not matches:
            ok = False
        results.append({
            'name': row['name'],
            'expected': row['sha256'],
            'actual': actual,
            'exists': exists,
            'ok': matches,
        })
    return {'ok': ok, 'path': target, 'base_dir': base,
            'checked': len(rows), 'results': results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Generate / verify SHA256SUMS for release artifacts')
    parser.add_argument('targets', nargs='*')
    parser.add_argument('--out', default='')
    parser.add_argument('--base-dir', default='')
    parser.add_argument('--verify', nargs='?', const='', default=None,
                        help='verify SHA256SUMS (path optional; default auto)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.verify is not None:
        path = args.verify
        if not path:
            if not args.targets:
                print('verify 需要 SHA256SUMS 路径或目标目录', file=sys.stderr)
                return 2
            first = os.path.abspath(args.targets[0])
            path = first if os.path.isfile(first) else os.path.join(
                first, 'SHA256SUMS.txt')
        result = verify_sums(path, args.base_dir)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            for row in result['results']:
                print(('OK   ' if row['ok'] else 'FAIL ') + row['name'])
            print(f"{'OK' if result['ok'] else 'FAILED'}: "
                  f"{result['checked']} files")
        return 0 if result['ok'] else 1
    if not args.targets:
        parser.error('需要目标文件或目录（或 --verify）')
    path = write_sums(args.targets, args.out, args.base_dir)
    print(f'wrote {path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
