"""Editor end-to-end interaction check (Playwright or local Chromium/Edge CLI).

Covers built assets:
  mount -> type -> signature tooltip -> save -> problems -> quick fix ->
  cross-file rename preview/apply -> Vim lazy chunk -> English labels.
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys
from typing import Optional

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from pylightcharts.headless import find_browser

HERE = pathlib.Path(__file__).resolve().parent
PAGE = HERE / 'editor.html'
FAIL_MARKERS = ('RESULT_ERROR', 'UNCAUGHT:', 'REJECT:')
REQUIRED = (
    'RESULT_OK',
    'mount:true', 'zh.save:true', 'sig.tip:true', 'sig.paramActive:true',
    'save.cmd:true', 'problems.menu:true', 'problems.hasFix:true',
    'quickfix.menu:true', 'quickfix.applied:true', 'rename.preview:true',
    'rename.currentApplied:true', 'rename.otherCommand:true',
    'vim.loaded:true', 'en.save:true', 'en.problems:true', 'en.vscode:true',
)


def run_with_playwright() -> Optional[str]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={'width': 1200, 'height': 900})
        page.goto(PAGE.as_uri())
        page.wait_for_timeout(4500)
        text = page.inner_text('#result')
        browser.close()
    return text


def run_with_cli() -> str:
    browser = find_browser()
    if not browser:
        raise SystemExit('No browser found (install playwright or set PYLIGHTCHARTS_CHROME)')
    result = subprocess.run(
        [browser, '--headless=new', '--disable-gpu', '--no-sandbox',
         '--allow-file-access-from-files', '--virtual-time-budget=15000',
         '--window-size=1200,900', '--dump-dom', PAGE.as_uri()],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
    )
    match = re.search(r'<pre id="result">([^<]*)', result.stdout)
    if not match:
        raise SystemExit('could not find the result element in the dumped DOM')
    return match.group(1)


def main() -> int:
    text = run_with_playwright()
    backend = 'playwright'
    if text is None:
        text = run_with_cli()
        backend = 'cli'
    print(f'backend: {backend}')
    for line in str(text).split('|'):
        print('  ' + line.strip())
    failed = any(marker in text for marker in FAIL_MARKERS)
    missing = [item for item in REQUIRED if item not in text]
    if failed or missing:
        if missing:
            print('MISSING: ' + ', '.join(missing), file=sys.stderr)
        print('EDITOR E2E FAILED', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
