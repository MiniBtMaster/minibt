#!/usr/bin/env python
"""Export local plugin index JSON (P3-6: builtin packs + example plugins)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default='benchmarks/plugin_index.json')
    parser.add_argument('--examples', action='store_true', default=False)
    args = parser.parse_args(argv)
    from minibt.plugins import PluginManifest, PluginRegistry
    reg = PluginRegistry()
    reg.register_packs()
    if args.examples:
        folder = ROOT / 'examples' / 'plugins'
        for path in sorted(folder.glob('*.json')):
            manifest = PluginManifest.from_dict(
                json.loads(path.read_text(encoding='utf-8')))
            reg.register(manifest, entry=manifest.entry)
    target = Path(args.out)
    reg.export_index(target)
    print(f'plugin index written: {target} ({reg.index()["count"]})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
