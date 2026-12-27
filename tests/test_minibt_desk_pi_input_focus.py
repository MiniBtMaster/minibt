"""PI 输入框焦点边框：深色主题下不再显示刺眼的白色默认焦点环 ✓"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_pi_input_has_subtle_theme_focus_border():
    css = (_read('jslib/src/desk/desk.css') + _read('jslib/src/desk/desk-pages.css'))
    block = css.split('.desk-pi-input {', 1)[1].split('}', 1)[0]
    assert 'outline: none;' in block
    assert 'border: 1px solid var(--desk-border);' in block
    focus = css.split('.desk-pi-input:focus,', 1)[1].split('}', 1)[0]
    assert 'outline: none;' in focus
    # 焦点边框 = 主题强调色混入主题边框（暗色下保持低对比，不用白色默认 outline）
    assert 'color-mix(in srgb, var(--desk-accent) 30%, var(--desk-border))' \
        in focus
    assert '#fff' not in focus.lower()
    # 浅色主题稍微清楚一点
    light = css.split('body.theme-light .desk-pi-input:focus,', 1)[1] \
        .split('}', 1)[0]
    assert 'color-mix(in srgb, var(--desk-accent) 46%, var(--desk-border))' \
        in light
    # 悬浮窗 / 设置里的小输入框 / 欢迎页输入框同样处理
    assert '.desk-pi-input-small:focus' in css
    assert '.desk-pi-float-input:focus' in css
    assert '.desk-pi-welcome-composer:focus-within' in css
    small = css.split('.desk-pi-input-small {', 1)[1].split('}', 1)[0]
    assert 'outline: none;' in small
    float_input = css.split('.desk-pi-float-input {', 1)[1].split('}', 1)[0]
    assert 'outline: none;' in float_input


def test_built_desk_css_has_focus_fix():
    # PI 页面样式在构建期拆到 desk-pages.css（懒加载页面按需下载）
    css = (_read('pylightcharts/js/desk.css')
           + _read('pylightcharts/js/desk-pages.css'))
    assert '.desk-pi-input:focus' in css
    assert 'color-mix(in srgb, var(--desk-accent) 30%, var(--desk-border))' \
        in css
