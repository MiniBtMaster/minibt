"""PI 日志滚动容器内存泄漏修复（QtWebEngine renderer 3.6GB）✓

根因：`.desk-pi-log` 用 `overflow: auto` 做原生滚动容器；QtWebEngine 在
**可滚动（scrollHeight > clientHeight）** 容器里每次 DOM / 文字更新都会泄漏
大量原生内存 → 长任务越跑越涨。
修复：日志区改 `overflow: hidden`（仍可程序 scrollTop）+ JS 接管滚轮 /
自定义滚动条；浮窗日志同样处理。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def _block(css: str, selector: str) -> str:
    return css.split(selector + ' {', 1)[1].split('}', 1)[0]


def test_pi_logs_are_not_native_scroll_containers():
    css = (_read('jslib/src/desk/desk.css') + _read('jslib/src/desk/desk-pages.css'))
    log = _block(css, '.desk-pi-log')
    assert 'overflow: hidden;' in log
    assert 'overflow: auto' not in log
    assert 'overflow-wrap: anywhere' in log
    float_log = _block(css, '.desk-pi-float-log')
    assert 'overflow: hidden;' in float_log
    assert 'overflow: auto' not in float_log
    assert '.desk-pi-sbar {' in css
    assert '.desk-pi-sbar.on {' in css


def test_pi_chat_takes_over_wheel_and_scrollbar():
    chat = _read('jslib/src/desk/pi-chat.ts')
    assert "this.log.addEventListener('wheel'" in chat
    assert '{ passive: false }' in chat
    assert 'private _updateScrollbar(): void {' in chat
    assert 'private _onScrollbarDown(event: PointerEvent): void {' in chat
    assert "className = 'desk-pi-sbar'" in chat
    # column-reverse：底部（scrollTop=0）滑块在最下面，上翻往上走
    assert '(1 - offset / max) * span' in chat
    float_ts = _read('jslib/src/desk/pi-float.ts')
    assert "this.log.addEventListener('wheel'" in float_ts
    assert 'this.log.scrollHeight - this.log.clientHeight' in float_ts


def test_built_desk_css_uses_hidden_log():
    css = ((ROOT / 'pylightcharts' / 'js' / 'desk.css').read_text(encoding='utf-8')
           + (ROOT / 'pylightcharts' / 'js' / 'desk-pages.css').read_text(
               encoding='utf-8'))
    log = _block(css, '.desk-pi-log')
    assert 'overflow: hidden;' in log
    assert 'overflow: auto' not in log
    assert '.desk-pi-sbar' in css
