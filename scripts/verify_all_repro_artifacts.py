#!/usr/bin/env python
"""P3-4: 批量校验 benchmarks/*-repro.json 与对应 *-result.json。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def verify_directory(directory: str | Path) -> dict:
    from minibt.experiment import verify_repro_artifacts
    return verify_repro_artifacts(directory)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', nargs='?', default='benchmarks')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--markdown', action='store_true')
    args = parser.parse_args(argv)
    report = verify_directory(args.directory)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.markdown:
        lines = ['# Repro Verify Report', '',
                 f"- ok: {report.get('ok')}",
                 f"- count: {report.get('count', 0)}", '',
                 '| manifest | result | ok | mismatches |', '|---|---|---|---|']
        for item in report.get('entries', []):
            lines.append(
                f"| `{item.get('manifest')}` | `{item.get('result')}` | "
                f"{item.get('ok')} | {item.get('mismatches') or item.get('error') or ''} |")
        print('\n'.join(lines))
    else:
        print(f"repro artifacts: {report.get('count', 0)} "
              f"({'OK' if report.get('ok') else 'FAILED'})")
        for item in report.get('entries', []):
            if not item.get('ok'):
                print(f"  FAIL {item.get('manifest')}: "
                      f"{item.get('mismatches') or item.get('error')}")
    return 0 if report.get('ok') else 1


if __name__ == '__main__':
    raise SystemExit(main())
