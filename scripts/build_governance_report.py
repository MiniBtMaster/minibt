#!/usr/bin/env python
"""P3: 汇总复现 / 许可证 / 安装 profile / 插件索引治理报告（Markdown）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def build_report(*, benchmarks: str | Path = 'benchmarks',
                 lookahead_file: str | Path | None = None,
                 order_events_file: str | Path | None = None) -> dict:
    from minibt.experiment import (format_repro_report,
                                   lookahead_report_markdown,
                                   verify_repro_artifacts)
    from minibt.execution import order_events_markdown
    from minibt.plugins import validate_plugin_index
    base = Path(benchmarks)
    repro = verify_repro_artifacts(base)
    license_doc = (ROOT / 'minibt_docs/docs/architecture/license-matrix.md')
    install_doc = (ROOT / 'minibt_docs/docs/minibt_basic/1.32minibt_install_profiles.md')
    plugin_index = base / 'plugin_index.json'
    plugins = {}
    plugin_valid = not plugin_index.is_file()
    if plugin_index.is_file():
        try:
            data = json.loads(plugin_index.read_text(encoding='utf-8'))
            validation = validate_plugin_index(data)
            plugins = {key: data.get(key) for key in
                       ('schema', 'count', 'enabled', 'disabled',
                        'certified', 'high_risk')}
            plugins['valid'] = validation['ok']
            plugins['errors'] = validation['errors']
            plugin_valid = bool(validation['ok'])
        except Exception:                                        # noqa: BLE001
            plugins = {'error': 'invalid plugin index', 'valid': False}
    lookahead = {}
    lpath = Path(lookahead_file) if lookahead_file else None
    if lpath is None:
        candidates = sorted(base.glob('*lookahead*.json'))
        lpath = candidates[0] if candidates else None
    if lpath is not None and lpath.is_file():
        try:
            lookahead = json.loads(lpath.read_text(encoding='utf-8'))
        except Exception:                                        # noqa: BLE001
            lookahead = {'status': 'invalid'}
    order_events = {}
    opath = Path(order_events_file) if order_events_file else None
    if opath is None:
        candidates = sorted(base.glob('*order-events*.json'))
        opath = candidates[0] if candidates else None
    if opath is not None and opath.is_file():
        try:
            order_events = json.loads(opath.read_text(encoding='utf-8'))
        except Exception:                                        # noqa: BLE001
            order_events = {}
    lines = ['# P3 Governance Report', '',
             '## Repro Artifacts', '',
             format_repro_report(repro, markdown=True).rstrip(), '']
    if lookahead:
        lines += ['## Lookahead', '',
                  lookahead_report_markdown(lookahead).rstrip(), '']
    if isinstance(order_events, dict) and (
            order_events.get('orders') or order_events.get('events')
            or order_events.get('cancels')):
        orders = (order_events.get('orders') or order_events.get('events')
                  or [])
        cancels = order_events.get('cancels') or []
        lines += ['## Order Events', '',
                  order_events_markdown(orders,
                                        cancel_events=cancels).rstrip(), '']
    lines += ['## Metadata', '',
              f"- license_matrix: {'OK' if license_doc.is_file() else 'MISSING'}",
              f"- install_profiles: {'OK' if install_doc.is_file() else 'MISSING'}",
              f"- plugin_index_valid: {'OK' if plugin_valid else 'INVALID'}",
              f"- plugins: {json.dumps(plugins, ensure_ascii=False)}", '']
    return {'ok': bool(repro.get('ok') and license_doc.is_file()
                       and install_doc.is_file() and plugin_valid),
            'repro': repro, 'plugins': plugins, 'lookahead': lookahead,
            'order_events': order_events,
            'markdown': '\n'.join(lines).rstrip() + '\n'}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--benchmarks', default='benchmarks')
    parser.add_argument('--out', default=None)
    parser.add_argument('--lookahead', default=None)
    parser.add_argument('--order-events', default=None)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    report = build_report(benchmarks=args.benchmarks,
                          lookahead_file=args.lookahead,
                          order_events_file=args.order_events)
    if args.json:
        print(json.dumps({k: v for k, v in report.items()
                          if k != 'markdown'}, ensure_ascii=False, indent=2))
    else:
        print(report['markdown'], end='')
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(report['markdown'], encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
