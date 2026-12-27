"""测试风格审计：统计「直接读源码字符串」的 desk 测试文件。

问题：这类测试 `assert "..." in app.py` 看似防回归，实际只是锁死实现文本 ——
改个变量名就红，真正的行为回归却抓不到（本次 CTP/XTP 改造就频繁踩到）。

策略：**只减不增**（ratchet）——
* 已有文件列在 `tests/source_reading_baseline.txt`；
* 新增测试如果也读源码 → 失败，要求写行为测试（假 feed / 假客户端）；
* 把旧测试改成行为测试后，运行 `python scripts/test_style_audit.py --write`
  刷新基线（数量只会变小 ✓）。

用法::

    python scripts/test_style_audit.py            # 报告
    python scripts/test_style_audit.py --check    # 只检查是否有新增（退出码 1）
    python scripts/test_style_audit.py --write    # 刷新基线（转换后）
"""
from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TESTS = ROOT / 'tests'
BASELINE = TESTS / 'source_reading_baseline.txt'
PATTERNS = ('read_text(', '_read(')


def offenders() -> list[str]:
    out = []
    for path in sorted(TESTS.glob('test_minibt_desk*.py')):
        try:
            text = path.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        if any(item in text for item in PATTERNS):
            out.append(path.name)
    return out


def baseline() -> list[str]:
    try:
        return [line.strip() for line in
                BASELINE.read_text(encoding='utf-8').splitlines()
                if line.strip() and not line.startswith('#')]
    except OSError:
        return []


def new_offenders() -> list[str]:
    known = set(baseline())
    return [name for name in offenders() if name not in known]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description='desk 测试风格审计（源码字符串断言只减不增）')
    parser.add_argument('--check', action='store_true',
                        help='有新增源码断言测试 → 退出码 1')
    parser.add_argument('--write', action='store_true',
                        help='用当前结果刷新基线（转换掉旧测试后用）')
    args = parser.parse_args(argv)
    current = offenders()
    if args.write:
        header = ('# desk 测试中「直接读源码」的文件（只减不增）\n'
                  '# 转换后运行 python scripts/test_style_audit.py --write\n')
        BASELINE.write_text(header + '\n'.join(current) + '\n',
                            encoding='utf-8')
        print(f'已写入基线：{len(current)} 个文件 → {BASELINE}')
        return 0
    added = [item for item in current if item not in set(baseline())]
    print(f'desk 测试文件（读源码）：{len(current)} 个')
    if added:
        print('新增的源码断言测试（请改成行为测试）：')
        for name in added:
            print(f'  - tests/{name}')
    if args.check and added:
        return 1
    return 0


if __name__ == '__main__':                       # pragma: no cover
    sys.exit(main())
