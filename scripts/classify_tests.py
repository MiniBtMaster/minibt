#!/usr/bin/env python
"""全量测试失败分类 / 基线刷新（可选，非 fast CI 门禁）。

用法::

    python scripts/classify_tests.py --collect
    python scripts/classify_tests.py --run --out benchmarks/test_baseline.json
    python scripts/classify_tests.py --run --accept-new   # 把新失败也记入基线

输出 `benchmarks/test_baseline.json` 会保留已知失败列表（兼容旧字段
``known_failures``），同时记录结构化 ``known_failure_details``（类别 + 原因）、
本次新增 / 已修复失败列表与分类统计，便于 CI 失败分类治理。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'benchmarks' / 'test_baseline.json'

#: 失败类别（按优先级匹配）
CATEGORY_PATTERNS = (
    ('optional-dependency', re.compile(
        r'modulenotfounderror|no module named|not installed|requires .*extra|'
        r'optional dependency|importorskip', re.I)),
    ('network', re.compile(
        r'connectionerror|connection refused|connection reset|timed out|'
        r'timeout|dns|getaddrinfo|network is unreachable|failed to establish|'
        r'proxyerror|urlerror|http error 403|403 forbidden|ssl', re.I)),
    ('desktop-qt', re.compile(
        r'qtwebengine|qapplication|qt platform|could not load the qt|'
        r'pyqt6|pyside6|no display|display .* not set|wayland|xcb', re.I)),
    ('environment', re.compile(
        r'permissionerror|access is denied|winerror|no such file or directory|'
        r'file not found|not recognized as an internal|docker|playwright|'
        r'chromium|msedge|browser.*not found', re.I)),
    ('timing', re.compile(
        r'\bcost\b|assert\s+[\d.]+\s*<|timed out|deadline|'
        r'took too long|\belapsed\b|performance|slow', re.I)),
    ('legacy-source-assertion', re.compile(
        r'assert .*\.ts|source.?reading|indexerror.*split|'
        r'split\(.*\).*index', re.I)),
    ('behavior-contract', re.compile(
        r'assertionerror|\bassert\b', re.I)),
)
DEFAULT_CATEGORY = 'unknown'


def classify_failure(text: str) -> tuple[str, str]:
    """根据失败摘要/堆栈判断类别（返回 category, 截断 reason）✓"""
    raw = re.sub(r'\s+', ' ', str(text or '')).strip()
    reason = raw[:280] + ('…' if len(raw) > 280 else '')
    for category, pattern in CATEGORY_PATTERNS:
        if pattern.search(raw):
            return category, reason
    return DEFAULT_CATEGORY, reason


def _extract_block_reason(output: str, test_id: str) -> str:
    """pytest 摘要没给原因时，从失败块里的 `E ...` 行补一个原因 ✓"""
    name = str(test_id or '').split('::')[-1].split('[', 1)[0]
    if not name:
        return ''
    lines = str(output or '').splitlines()
    for index, line in enumerate(lines):
        if name not in line or '___' not in line:
            continue
        for nxt in lines[index + 1:index + 90]:
            if nxt.startswith('E '):
                return nxt[2:].strip()
            if '___' in nxt and name not in nxt:
                break
    return ''


def parse_failures(output: str) -> list[dict]:
    """解析 pytest `FAILED/ERROR path::test - reason` 行 ✓"""
    rows: dict[str, dict] = {}
    pattern = re.compile(r'^(FAILED|ERROR)\s+(\S+)(?:\s+-\s+(.*))?$')
    for line in str(output or '').splitlines():
        match = pattern.match(line.strip())
        if not match:
            continue
        status, test_id, reason = match.groups()
        reason = reason or _extract_block_reason(output, test_id) or status
        category, detail = classify_failure(reason)
        rows[test_id] = {
            'id': test_id,
            'status': 'failed' if status == 'FAILED' else 'error',
            'category': category,
            'reason': detail or status,
        }
    return [rows[key] for key in sorted(rows)]


def build_payload(before: dict | None, failures: list[dict], *,
                  returncode: int, duration_seconds: float = 0.0,
                  command: str = '', accept_new: bool = False,
                  now: str = '') -> dict:
    """合并旧基线 + 本次失败结果，生成新的 baseline 字典 ✓"""
    before = dict(before or {})
    failed_ids = [row['id'] for row in failures]
    known = list(before.get('known_failures') or [])
    known_set = set(known)
    new_ids = sorted(item for item in failed_ids if item not in known_set)
    resolved = sorted(item for item in known if item not in set(failed_ids))
    details: dict[str, dict] = {}
    for row in before.get('known_failure_details') or []:
        if isinstance(row, dict) and row.get('id'):
            details[str(row['id'])] = dict(row)
    for row in failures:
        if row['id'] in known_set or accept_new:
            details[row['id']] = row
    if accept_new:
        known_set |= set(failed_ids)
        new_ids = []
    known_sorted = sorted(known_set)
    kept_details = []
    for item in known_sorted:
        row = details.get(item) or {}
        kept_details.append({
            'id': item,
            'status': str(row.get('status') or 'failed'),
            'category': str(row.get('category') or 'recorded'),
            'reason': str(row.get('reason') or 'recorded in known_failures'),
        })
    categories: dict[str, int] = {}
    for row in kept_details:
        cat = str(row.get('category') or DEFAULT_CATEGORY)
        categories[cat] = categories.get(cat, 0) + 1
    stamp = now or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return {
        **before,
        'updated_at': stamp,
        'known_failures': known_sorted,
        'known_failure_details': kept_details,
        'new_failures': new_ids,
        'resolved_failures': resolved,
        'failure_categories': categories,
        'last_run': {
            'at': stamp,
            'returncode': int(returncode),
            'duration_seconds': round(float(duration_seconds), 2),
            'failed': len(failed_ids),
            'command': str(command or ''),
        },
        'note': (
            'full suite includes desktop/network/optional-dependency '
            'scenarios; refresh with scripts/classify_tests.py --run '
            '(add --accept-new after reviewing new failures)'
        ),
    }


def _collect_count(timeout: float) -> int:
    proc = subprocess.run(
        [sys.executable, '-m', 'pytest', '--collect-only', '-q'],
        cwd=str(ROOT), capture_output=True, text=True,
        encoding='utf-8', errors='replace', timeout=timeout)
    match = re.search(r'(\d+)\s+tests collected',
                      proc.stdout + proc.stderr)
    if not match:
        raise RuntimeError((proc.stdout + proc.stderr)[-1000:])
    return int(match.group(1))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--collect', action='store_true')
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--out', default=str(BASELINE))
    parser.add_argument('--accept-new', action='store_true',
                        help='把本次新增失败也写入 known_failures')
    parser.add_argument('--timeout', type=float, default=1800.0,
                        help='full pytest timeout seconds (default 1800)')
    parser.add_argument('--pytest-args', default='-q -rf --disable-warnings',
                        help='extra pytest args')
    args = parser.parse_args(argv)
    out = Path(args.out)
    before = (json.loads(out.read_text(encoding='utf-8'))
              if out.is_file() else {})
    started = time.time()
    if args.collect or not args.run:
        try:
            count = _collect_count(args.timeout)
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            print(str(error))
            return 1
        before['collected_full_suite'] = int(count)
        before['collected_at'] = datetime.now(timezone.utc).strftime(
            '%Y-%m-%dT%H:%M:%SZ')
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(before, ensure_ascii=False, indent=2) + '\n',
                       encoding='utf-8')
        print(f"collected tests: {count}")
        return 0
    cmd = [sys.executable, '-m', 'pytest', *args.pytest_args.split()]
    try:
        proc = subprocess.run(
            cmd, cwd=str(ROOT), capture_output=True, text=True,
            encoding='utf-8', errors='replace', timeout=args.timeout)
        output = (proc.stdout or '') + '\n' + (proc.stderr or '')
        returncode = proc.returncode
    except subprocess.TimeoutExpired as error:
        output = ((error.stdout or b'').decode('utf-8', 'replace')
                  if isinstance(error.stdout, bytes) else str(error.stdout or ''))
        returncode = 124
    failures = parse_failures(output)
    payload = build_payload(
        before, failures, returncode=returncode,
        duration_seconds=time.time() - started,
        command=' '.join(cmd), accept_new=args.accept_new)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n',
                   encoding='utf-8')
    summary = {
        'failed': len(failures),
        'new': len(payload.get('new_failures') or []),
        'resolved': len(payload.get('resolved_failures') or []),
        'categories': payload.get('failure_categories') or {},
        'returncode': returncode,
    }
    print(json.dumps(summary, ensure_ascii=False))
    if returncode != 0 and not failures:
        return 1
    return 0 if not (payload.get('new_failures') or []) else 1


if __name__ == '__main__':
    raise SystemExit(main())
