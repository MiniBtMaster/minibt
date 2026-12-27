"""Solarized 暖色：首页卡片 / 按钮 / 控件背景跟随暖色，不再纯白 ✓"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_home_light_backgrounds_use_theme_variables():
    css = (_read('jslib/src/desk/desk.css') + _read('jslib/src/desk/desk-pages.css'))
    for selector in (
        'body.theme-light .desk-home-source',
        'body.theme-light .desk-btn:not(.desk-btn-primary)',
        'body.theme-light .desk-home-index',
        'body.theme-light .desk-home-card',
        'body.theme-light .desk-home-quick-item',
        'body.theme-light .desk-symbol-block',
    ):
        block = css.split(selector + ' {', 1)[1].split('}', 1)[0]
        assert 'var(--desk-panel)' in block, selector
        assert '#fff' not in block and '#ffffff' not in block, selector
    side = css.split('body.theme-light .desk-home-side {', 1)[1].split('}', 1)[0]
    assert 'var(--desk-panel)' in side and 'rgba(255, 255, 255' not in side
    right = css.split('body.theme-light .desk-home-right {', 1)[1].split('}', 1)[0]
    assert 'var(--desk-panel)' in right and 'rgba(255, 255, 255' not in right
    # 边框线 / 激活项也用主题 token，而不是冷灰硬编码
    row = css.split('body.theme-light .desk-home-tr {', 1)[1].split('}', 1)[0]
    assert 'var(--desk-border)' in row and '#eef1f6' not in row
    nav = css.split('body.theme-light .desk-home-nav-item.on {', 1)[1].split('}', 1)[0]
    assert 'var(--desk-accent)' in nav


def test_solarized_palettes_for_dialogs_and_info_page():
    for name in ('indicator-settings.ts', 'param-popover.ts',
                 'indicator-group-settings.ts', 'symbol-info.ts'):
        source = _read(f'jslib/src/desk/{name}')
        assert "tokens.id === 'solarized-light'" in source, name
        assert 'tokens.panel' in source and 'tokens.text' in source, name


def test_built_css_home_uses_variables():
    css = _read('pylightcharts/js/desk.css')
    card = css.split('body.theme-light .desk-home-card {', 1)[1].split('}', 1)[0]
    assert 'var(--desk-panel)' in card
    btn = css.split('body.theme-light .desk-btn:not(.desk-btn-primary) {', 1)[1] \
        .split('}', 1)[0]
    assert 'var(--desk-panel)' in btn
