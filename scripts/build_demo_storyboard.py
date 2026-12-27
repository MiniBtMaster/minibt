# coding: utf-8
"""Build local demo preparation artifacts (G10/#10) from the shot list.

Reads `docs/demo/60s-shotlist.json` and writes deterministic drafts:
* `docs/assets/desk-demo-60s.en.srt` (English captions, ~75s);
* `docs/demo/60s-shotlist.md` (local recording cue sheet).

No network / no video capture is performed here; upload and voiceover remain
manual steps. Run from the package/repository root::

    python scripts/build_demo_storyboard.py
    python scripts/build_demo_storyboard.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
SOURCE = os.path.join(PKG, 'docs', 'demo', '60s-shotlist.json')
SRT_OUT = os.path.join(PKG, 'docs', 'assets', 'desk-demo-60s.en.srt')
MD_OUT = os.path.join(PKG, 'docs', 'demo', '60s-shotlist.md')


def _load(path: str) -> dict[str, Any]:
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError('shot list must be a JSON object')
    return data


def _srt_time(seconds: float) -> str:
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f'{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}'


def validate_storyboard(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    shots = data.get('shots')
    if not isinstance(shots, list) or not shots:
        return ['missing shots']
    duration = float(data.get('duration_sec') or 0)
    previous_end = 0.0
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            errors.append(f'shot {index}: not an object')
            continue
        start = float(shot.get('start') or 0)
        end = float(shot.get('end') or 0)
        if end <= start:
            errors.append(f'shot {index}: end must be > start')
        if start < previous_end - 1e-6:
            errors.append(f'shot {index}: overlaps previous shot')
        if not str(shot.get('caption') or '').strip():
            errors.append(f'shot {index}: missing caption')
        if not str(shot.get('action') or '').strip():
            errors.append(f'shot {index}: missing action')
        previous_end = max(previous_end, end)
    if duration and abs(previous_end - duration) > 1e-6:
        errors.append(
            f'shots end at {previous_end:g}s but duration_sec={duration:g}')
    return errors


def build_srt(data: dict[str, Any]) -> str:
    blocks: list[str] = []
    for index, shot in enumerate(data.get('shots') or [], 1):
        caption = str(shot.get('caption') or '').strip()
        blocks.append(
            f"{index}\n{_srt_time(shot.get('start'))} --> "
            f"{_srt_time(shot.get('end'))}\n{caption}\n")
    return '\n'.join(blocks)


def build_markdown(data: dict[str, Any]) -> str:
    lines = [
        f"# {data.get('title') or 'Demo shot list'}",
        '',
        f"- Target duration: **{data.get('duration_sec')}s**",
        f"- Resolution: `{data.get('resolution') or '1280x720'}`",
        f"- Notes: {data.get('notes') or ''}",
        '',
        '| # | Time | Shot | Screen | Action | Caption |',
        '|---:|---|---|---|---|---|',
    ]
    for index, shot in enumerate(data.get('shots') or [], 1):
        start = float(shot.get('start') or 0)
        end = float(shot.get('end') or 0)
        caption = str(shot.get('caption') or '').replace('\n', ' / ')
        lines.append(
            f"| {index} | {start:g}s–{end:g}s | "
            f"{shot.get('title') or shot.get('id') or ''} | "
            f"{shot.get('screen') or ''} | "
            f"{str(shot.get('action') or '').replace('|', '/')} | {caption} |")
    lines += [
        '',
        '## Recording / publishing steps (manual)',
        '',
        '1. Run the offline desk in a clean profile and record at 1280×720:',
        '   `minibt desk --offline` (or `python -m minibt.desk.headless '
        '--port 8765 --offline --no-trading --token-name demo`).',
        '2. Existing local capture helpers:',
        '   `python scripts/make_demo_video.py --duration 12` / '
        '`python scripts/make_demo_gif.py` (short fixture clips; replace with '
        'the full cue sheet for the final 60–90s recording).',
        '3. Record voiceover/captions using '
        '`docs/assets/desk-demo-60s.en.srt`; upload and voiceover are manual.',
        '4. Verify no credentials, private paths, real account numbers or '
        'proprietary market data appear in frames.',
        '',
    ]
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true',
                        help='validate and check generated files are up to date')
    parser.add_argument('--source', default=SOURCE)
    parser.add_argument('--srt-out', default=SRT_OUT)
    parser.add_argument('--md-out', default=MD_OUT)
    args = parser.parse_args(argv)
    try:
        data = _load(args.source)
    except (OSError, ValueError) as error:
        print(f'failed to load shot list: {error}', file=sys.stderr)
        return 1
    errors = validate_storyboard(data)
    if errors:
        for error in errors:
            print(f'ERROR: {error}', file=sys.stderr)
        return 1
    srt = build_srt(data)
    md = build_markdown(data)
    if args.check:
        stale = []
        for path, expected in ((args.srt_out, srt), (args.md_out, md)):
            try:
                current = open(path, encoding='utf-8').read()
            except OSError:
                current = ''
            if current != expected:
                stale.append(path)
        if stale:
            for path in stale:
                print(f'STALE: {path}', file=sys.stderr)
            return 1
        print(f'OK: {len(data.get("shots") or [])} shots, '
              f'{data.get("duration_sec")}s')
        return 0
    for path, text in ((args.srt_out, srt), (args.md_out, md)):
        os.makedirs(os.path.dirname(os.path.abspath(path)) or '.',
                    exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
        print(f'wrote {path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
