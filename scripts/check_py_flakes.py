#!/usr/bin/env python3
"""Python 增量静态检查（F811/F821/F841/F401）✓

背景：``minibt/desk`` 的混入类拆分曾两次出现「漏导入 / 局部变量遮蔽」只在
运行时才暴露；CI 以前只检查 ``minibt/desk`` 一个目录。

本脚本提供两层保护：
1. **增量（默认，阻断）**：只检查本次改动过的 ``.py`` 文件，把全仓
   ``minibt/`` / ``pylightcharts/`` / ``tests/`` / ``scripts/`` 都纳进来，
   防止新代码再带进来漏导入；
2. **全仓（``--all``，仅报告）**：历史存量太多，只做统计 / 告警不阻断。

用法::

    python scripts/check_py_flakes.py --base origin/main
    python scripts/check_py_flakes.py --files minibt/desk/commands_ui.py
    python scripts/check_py_flakes.py --all
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOTS = ('minibt', 'pylightcharts', 'tests', 'scripts')
DEFAULT_SELECT = 'F811,F821,F841'
SKIP_DIRS = {
    '.git', '.venv', 'venv', '__pycache__', 'node_modules', '.mypy_cache',
    '.ruff_cache', 'build', 'dist', '.pytest_cache',
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _ruff() -> str | None:
    return shutil.which('ruff')


def _git_changed(root: Path, base: str) -> list[str] | None:
    """``base`` 到 ``HEAD`` 之间新增 / 修改的 ``.py`` 文件（失败返回 None）✓"""
    if not base or set(base) <= {'0'}:
        return None
    for spec in (f'{base}...HEAD', f'{base}..HEAD'):
        try:
            proc = subprocess.run(
                ['git', 'diff', '--name-only', '--diff-filter=ACMR', spec],
                cwd=str(root), capture_output=True, text=True, timeout=30,
            )
        except Exception:                                        # noqa: BLE001
            return None
        if proc.returncode == 0:
            return [line.strip() for line in proc.stdout.splitlines()
                    if line.strip().endswith('.py')]
    return None


def _walk_py(root: Path) -> list[str]:
    out: list[str] = []
    for name in ROOTS:
        base = root / name
        if not base.is_dir():
            continue
        for path in base.rglob('*.py'):
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            out.append(str(path.relative_to(root)))
    return sorted(out)


def _existing(root: Path, files: list[str]) -> list[str]:
    out: list[str] = []
    for item in files:
        rel = item.replace('\\', '/')
        if (root / rel).is_file():
            out.append(rel)
    return out


def _top_dir(root: Path, filename: str) -> str:
    """把 ruff JSON 里的绝对路径归到顶层目录（minibt / pylightcharts / tests / scripts）✓"""
    text = str(filename or '').replace('\\', '/')
    try:
        path = Path(text)
        if path.is_absolute():
            text = path.resolve().relative_to(root).as_posix()
    except Exception:                                            # noqa: BLE001
        pass
    text = text.replace('\\', '/')
    parts = [part for part in text.split('/') if part and part != '.']
    return parts[0] if parts else '.'


def _summarize_ruff_json(
        root: Path, rows: list[dict],
) -> dict[tuple[str, str], int]:
    """ruff JSON → {(顶层目录, 规则): 条数} ✓"""
    counts: dict[tuple[str, str], int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        filename = str(row.get('filename') or '')
        if not filename:
            continue
        code = str(row.get('code') or 'syntax').upper()
        key = (_top_dir(root, filename), code)
        counts[key] = counts.get(key, 0) + 1
    return counts


def _load_baseline(path: Path) -> dict[tuple[str, str], int]:
    """读取基线快照（每行 `目录 规则 条数`；# 开头为注释）✓"""
    out: dict[tuple[str, str], int] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        parts = line.split()
        if len(parts) != 3:
            continue
        try:
            out[(parts[0], parts[1].upper())] = int(parts[2])
        except ValueError:
            continue
    return out


def _render_baseline(
        counts: dict[tuple[str, str], int], select: str,
) -> str:
    lines = [
        '# Python F 类静态检查基线快照（第二十八期）',
        '# 用法：python scripts/check_py_flakes.py --baseline tests/pyflakes_baseline.txt',
        '# 规则只允许减少（减少后可重新 --write-baseline 收紧）✓',
        f'# select: {select}',
    ]
    for (top, code), count in sorted(counts.items()):
        lines.append(f'{top} {code} {count}')
    return '\n'.join(lines) + '\n'


def _compare_baseline(
        baseline: dict[tuple[str, str], int],
        current: dict[tuple[str, str], int],
) -> tuple[list[str], list[str]]:
    """返回 (增长列表, 减少列表)；增长即失败 ✓"""
    grown: list[str] = []
    shrunk: list[str] = []
    for key in sorted(set(baseline) | set(current)):
        old = baseline.get(key, 0)
        new = current.get(key, 0)
        if new > old:
            grown.append(f'{key[0]} {key[1]}: {old} → {new}（+{new - old}）')
        elif new < old:
            shrunk.append(f'{key[0]} {key[1]}: {old} → {new}（-{old - new}）')
    return grown, shrunk


def _run_ruff_json(root: Path, select: str,
                   dirs: list[str]) -> list[dict]:
    exe = _ruff()
    if not exe:
        raise RuntimeError('找不到 ruff')
    cmd = [exe, 'check', '--select', select,
           '--exclude', ','.join(sorted(SKIP_DIRS)),
           '--output-format', 'json', *dirs]
    proc = subprocess.run(cmd, cwd=str(root), capture_output=True,
                          text=True, encoding='utf-8', errors='replace')
    text = (proc.stdout or '').strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def _run_ruff(root: Path, select: str, files: list[str], stats: bool,
              ) -> int:
    exe = _ruff()
    if not exe:
        print('✗ 找不到 ruff（python -m pip install ruff 后重试）',
              file=sys.stderr)
        return 2
    if not files:
        return 0
    # 目录模式（--all）：避开 Windows 命令行长度上限，靠 --exclude 跳过构建目录
    dirs_only = all((root / item).is_dir() for item in files)
    if dirs_only:
        cmd = [exe, 'check', '--select', select,
               '--exclude', ','.join(sorted(SKIP_DIRS))]
        if stats:
            cmd.append('--statistics')
        cmd.extend(files)
        return int(subprocess.run(cmd, cwd=str(root)).returncode)
    # 文件模式：清单过长时分批调用，避免 WinError 206 ✓
    chunk = 50
    worst = 0
    for start in range(0, len(files), chunk):
        batch = files[start:start + chunk]
        cmd = [exe, 'check', '--select', select]
        if stats:
            cmd.append('--statistics')
        cmd.extend(batch)
        code = int(subprocess.run(cmd, cwd=str(root)).returncode)
        worst = max(worst, code)
    return worst


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK：输出含 ✓ / ✗ 时换 utf-8（失败则保持原样）✓
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')             # type: ignore[attr-defined]
        except Exception:                                        # noqa: BLE001
            ...
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='',
                        help='git 基准（例如 origin/main 或上一个 commit）')
    parser.add_argument('--files', nargs='*', default=None,
                        help='显式指定文件（不调用 git，测试 / 本地用）')
    parser.add_argument('--select', default=DEFAULT_SELECT,
                        help=f'ruff select（默认 {DEFAULT_SELECT}）')
    parser.add_argument('--all', action='store_true',
                        help='全仓扫描（仅报告，不阻断）')
    parser.add_argument('--statistics', action='store_true',
                        help='输出按规则统计（配合 --all）')
    parser.add_argument('--baseline', default='',
                        help='基线快照路径（增长即失败；第二十八期）')
    parser.add_argument('--write-baseline', default='',
                        help='把当前统计写入基线快照文件')
    args = parser.parse_args(argv)

    root = _repo_root()

    if args.baseline or args.write_baseline:
        dirs = [name for name in ROOTS if (root / name).is_dir()]
        try:
            rows = _run_ruff_json(root, args.select, dirs)
        except RuntimeError as error:
            print(f'✗ {error}（python -m pip install ruff 后重试）',
                  file=sys.stderr)
            return 2
        counts = _summarize_ruff_json(root, rows)
        total = sum(counts.values())
        if args.write_baseline:
            target = root / args.write_baseline
            target.write_text(_render_baseline(counts, args.select),
                              encoding='utf-8')
            print(f'[check_py_flakes] 基线已写入 {args.write_baseline}'
                  f'（{len(counts)} 项 / {total} 条）✓')
            return 0
        target = root / args.baseline
        if not target.is_file():
            print(f'✗ 基线快照不存在：{args.baseline}'
                  '（先 --write-baseline 生成）', file=sys.stderr)
            return 2
        # ★ 空基线（只有注释头）是合法的：表示该规则已清零，任何新增都算增长 ✓
        baseline = _load_baseline(target)
        grown, shrunk = _compare_baseline(baseline, counts)
        for row in shrunk:
            print(f'[check_py_flakes] 减少：{row}')
        if grown:
            print('✗ Python F 类问题比基线增长（请修掉新增问题；'
                  '若为规则/版本变化可重新 --write-baseline）：',
                  file=sys.stderr)
            for row in grown:
                print(f'  - {row}', file=sys.stderr)
            return 1
        print(f'[check_py_flakes] 基线通过：{len(counts)} 项 / {total} 条'
              f'（未增长）✓')
        return 0

    if args.all:
        files = _walk_py(root)
        if not files:
            print('没有找到 .py 文件，跳过')
            return 0
        dirs = [name for name in ROOTS if (root / name).is_dir()]
        print(f'[check_py_flakes] 全仓报告：{len(files)} 个 .py，'
              f'select={args.select}（不阻断）')
        _run_ruff(root, args.select, dirs, stats=True)
        return 0

    if args.files is not None:
        changed = list(args.files)
        source = '--files'
    else:
        changed = _git_changed(root, args.base)
        if changed is None:
            print('[check_py_flakes] 无法定位 git 基准（浅克隆 / 首次推送）'
                  f'→ 跳过增量检查（base={args.base!r}）')
            return 0
        source = f'git diff {args.base}..HEAD'

    files = _existing(root, changed)
    skipped = len(changed) - len(files)
    if not files:
        print(f'[check_py_flakes] {source}：没有改动的 .py 文件'
              f'（跳过 {skipped} 个不存在/已删除）✓')
        return 0
    print(f'[check_py_flakes] {source}：检查 {len(files)} 个 .py，'
          f'select={args.select}' + (f'（跳过 {skipped} 个）' if skipped else ''))
    return _run_ruff(root, args.select, files, stats=False)


if __name__ == '__main__':
    raise SystemExit(main())
