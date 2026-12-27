#!/usr/bin/env python
"""冻结 / 校验黄金结果基线（数据 / 指标 / 回测）。

用法::

    python scripts/freeze_golden.py            # 校验当前代码与基线一致
    python scripts/freeze_golden.py --write    # 重新生成基线
    python scripts/freeze_golden.py --write --extended  # 额外包含 CCI/CMO 教程策略
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from minibt.regression import (GOLDEN_PATH, build_golden_results,  # noqa: E402
                               compare_golden)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true', help='写入基线 JSON')
    parser.add_argument('--extended', action='store_true',
                        help='包含教程策略 CCI/CMO（较慢）')
    parser.add_argument('--path', default=str(GOLDEN_PATH))
    args = parser.parse_args(argv)
    path = Path(args.path)
    current = build_golden_results(extended=args.extended or (
        args.write and args.extended))
    if args.write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n',
                        encoding='utf-8')
        print(f'golden written: {path}')
        return 0
    if not path.is_file():
        print(f'golden 文件不存在：{path}（先运行 --write）')
        return 2
    golden = json.loads(path.read_text(encoding='utf-8'))
    # 若基线有 extended 且本次没算 extended，不比较该段
    if 'extended' not in current:
        golden = dict(golden)
        golden.pop('extended', None)
    mismatches = compare_golden(current, golden)
    if mismatches:
        print('黄金结果不一致：')
        for item in mismatches[:40]:
            print(' -', item)
        return 1
    print('golden OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
