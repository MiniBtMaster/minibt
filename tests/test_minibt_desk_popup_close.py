"""图表右侧栏画线弹窗统一关闭入口（顶部 × / Esc / 点击外部）✓"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_popup_close_frontend_wiring():
    app = (ROOT / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    helper = (ROOT / 'jslib' / 'src' / 'desk' / 'popup-close.ts').read_text(
        encoding='utf-8')
    assert "from './popup-close'" in app
    assert 'installPopupDismiss();' in app
    for token in (
        '.drawing-style-presets-dialog', '.drawing-structure-scanner',
        '.drawing-replay-verify', '.drawing-snap-settings',
        '.drawing-global-browser', '.drawing-tool-search',
        '.drawing-inspector-panel', '.drawing-trade-plan-dialog',
        '.drawing-strategy-preview', '.drawing-sync-import-dialog',
        '.drawing-sync-scope-dialog', '.drawing-conflict-dialog',
        '.drawing-diff-dialog', '.drawing-history-dialog',
        '.drawing-import-preview', '.drawing-naked-poc-panel',
        '.drawing-point-editor',
    ):
        assert token in helper, token
    assert 'desk-popup-close-x' in helper
    assert "event.key !== 'Escape'" in helper
    assert 'OUTSIDE_DISMISS_SELECTOR' in helper
    assert 'MutationObserver' in helper


def test_popup_close_css_present():
    for name in ('desk.css', 'styles.css'):
        path = (ROOT / 'jslib' / 'src' / ('desk' if name == 'desk.css'
                                          else 'general') / name)
        css = path.read_text(encoding='utf-8')
        assert '.desk-popup-closebar' in css
        assert '.desk-popup-close-x' in css
        assert '.desk-popup-closeable > .desk-popup-closebar + *' in css
