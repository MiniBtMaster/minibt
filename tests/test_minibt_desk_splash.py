"""desk 启动动画（Logo 描边 → 跳动小点 → 圆形揭示，深/浅两套）✓

用户 2026-12-08 / 12-09 的几轮要求：

1. 启动要等一会儿 → 先放启动动画，好了再进界面；
2. **Logo 描边绘制 2 秒**（`stroke-dasharray` + `stroke-dashoffset` 归零）；
   ★ 用户 12-09「还是没有 logo 的描边动画」→ 根因是 CSS animation 会被
   `prefers-reduced-motion: reduce`（QtWebEngine 在部分 Windows 上默认报）
   压成瞬间完成 ✗ → 现在用 **JS / Web Animations API** 驱动（不受该媒体查询
   影响），并且**删掉**了那段关闭动画的媒体查询；
3. 进度条**删除**，改成「正在启动」后面 **6 个循环跳动的小点**（直到启动完成）；
4. 加载完成用**圆形扩散**（`clip-path: circle()` 0% → 130%，0.7s）揭示主界面；
5. 动画两套：跟程序启动时的深色 / 浅色主题走（主题来自关闭时保存的
   `~/.minibt/desk_user_prefs.json` → `settings.app_theme`）。
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_HTML = ROOT / 'jslib' / 'src' / 'desk' / 'desk.html'
BUILT_HTML = ROOT / 'pylightcharts' / 'js' / 'desk.html'
APP_TS = ROOT / 'jslib' / 'src' / 'desk' / 'app.ts'
sys.path.insert(0, str(ROOT))
os.environ.setdefault('MINIBT_NO_GUI', '1')


def _src() -> str:
    return SRC_HTML.open(encoding='utf-8').read()


# ------------------------------------------------------------------ 结构
def test_splash_markup_and_order():
    for path in (SRC_HTML, BUILT_HTML):
        html = path.open(encoding='utf-8').read()
        assert 'id="desk-splash"' in html, path
        assert 'id="desk-splash-bg"' in html, path
        assert 'class="splash-icon"' in html
        assert 'splash-word' in html
        assert 'splash-dots' in html
        # 遮罩在 `desk.js` **之前**（解析 bundle 期间也有画面 ✓）
        assert html.index('id="desk-splash"') < html.index('src="./desk.js')


# ------------------------------------------------------------- ① 描边 2s
def test_logo_is_static():
    """Logo / 字标**静态**显示（用户 2026-12-09：启动快，描边看不到 → 不要了）✓"""
    html = _src()
    # 一启动就是完整的（没有 stroke-dash 隐藏态 / 没有描边动画脚本）
    assert '#desk-splash .splash-icon .draw { fill-opacity: 1; }' in html
    assert 'stroke-dashoffset: 100;' not in html      # 只允许出现在注释里
    assert 'drawLogo()' not in html.replace('不再有 `drawLogo()`', '')
    assert 'strokeDashoffset' not in html
    assert '@keyframes splash-draw' not in html
    # 字标也不再"写字"
    assert '@keyframes splash-write' not in html
    assert 'splash-write' not in html
    # 也确认没有任何 `prefers-reduced-motion` 关闭分支
    assert '@media (prefers-reduced-motion' not in html
    # 图标仍然够大
    assert 'width: 52px; height: 46px' in html


def test_progress_bar_replaced_by_six_bouncing_dots():
    html = _src()
    # 液面进度条整个删掉 ✓
    assert 'splash-bar' not in html
    assert 'splash-liquid' not in html
    assert '@keyframes splash-spin' not in html
    assert '@keyframes splash-rise' not in html
    # 6 个点，每个错开 0.12s 循环跳 ✓
    dots = html.split('class="splash-dots"', 1)[1].split('</span>', 1)[0]
    assert dots.count('<i></i>') == 6
    assert '@keyframes splash-bounce' in html
    assert '1.05s ease-in-out infinite' in html
    for index, delay in ((2, '.12'), (3, '.24'), (4, '.36'), (5, '.48'),
                         (6, '.6')):
        assert f'nth-child({index}) {{ animation-delay: {delay}s; }}' in html
    # 文字和点分开：显示「启动较慢…」时点还在跳 ✓
    assert 'class="splash-text"' in html
    assert '正在启动' in html


# --------------------------------------------------------- ③ 圆形扩散揭示
def test_stage3_circle_reveal_is_visible():
    html = _src()
    assert "circle(0% at 50% 50%)" in html
    # 用户 2026-12-09：揭示时长改成 **1.2s**（目标 150% + ease-in-out，
    # 半径才均匀走满；130% 会前 0.6s 就到位 ✗）
    assert 'REVEAL_MS = 1200' in html
    assert "circle(150% at 50% 50%)" in html
    assert 'cubic-bezier(.42, 0, .58, 1)' in html
    # 起始值要生效 → 强制重排（否则过渡不触发，直接跳 ✗）
    assert 'void app.offsetWidth;' in html
    # ★ 底色层和应用底色**故意不同**，否则圆看不出来（用户 2026-12-09 ✗）
    assert 'background: #232b3b;' in html
    assert 'body[data-splash-theme="light"] #desk-splash-bg' in html
    # ★ 应用一开场就裁没（否则 z-index 2 > 底色 1 → 顶栏露出来 ✗）
    assert 'clip-path: circle(0% at 50% 50%);' in html
    # 收尾用 `none`（置空会回落到 CSS 的 circle(0%) → 又看不见 ✗）
    assert "app.style.clipPath = 'none';" in html


# ------------------------------------------------------------- 深/浅两套
def test_two_themes_and_switch():
    html = _src()
    assert 'body[data-splash-theme="light"] #desk-splash {' in html
    # 深色：鲜艳（用户 2026-12-09 要求提亮）；浅色：加深一档 ✓
    assert '--splash-accent: #22d3ee;' in html
    assert '--splash-accent: #0b7bd4;' in html
    # ★ 2026-12-26：多了第二个参数（自定义底色）→ 闪屏底也跟它走 ✓
    assert 'window.__deskSplashTheme = function (theme, background)' in html
    assert "bg.style.background = String(background)" in html
    app = APP_TS.open(encoding='utf-8').read()
    assert "__deskSplashTheme?.(theme, String(vars['--desk-bg'] || ''))" in app


def test_splash_theme_comes_from_persisted_config():
    """启动动画的主题必须跟**程序初始主题**（= 关闭时保存的配置）✓"""
    import tempfile

    from minibt.desk import user_prefs
    from minibt.desk.app import Desk
    from minibt.desk.app_window import boot_html_with_config

    old = os.environ.get('MINIBT_DESK_PREFS')
    os.environ['MINIBT_DESK_PREFS'] = os.path.join(
        tempfile.mkdtemp(), 'prefs.json')
    try:
        for theme in ('light', 'dark'):
            user_prefs.set_setting('app_theme', theme)
            desk = Desk(offline=True)          # ← 启动：load_saved_theme()
            try:
                assert desk.theme == theme
                boot = boot_html_with_config(str(BUILT_HTML), {
                    'transport': 'qt', 'theme': desk.theme,
                    'title': desk.title})
                html = Path(boot).open(encoding='utf-8').read()
                assert f'"theme": "{theme}"' in html
                # config 必须在**样式 / 脚本之前**（动画的主题脚本要读它 ✓）
                assert html.index('window.__deskConfig =') \
                    < html.index('./styles.css')
                assert './desk.js' in html and './desk.css' in html
                Path(boot).unlink()
            finally:
                desk.close()                   # ← 关闭：save_theme()
    finally:
        if old is None:
            os.environ.pop('MINIBT_DESK_PREFS', None)
        else:
            os.environ['MINIBT_DESK_PREFS'] = old


def test_frontend_prefers_splash_theme_over_default_dark():
    app = APP_TS.open(encoding='utf-8').read()
    assert 'this.applyTheme(saved || splashTheme || this.theme);' in app
    assert "private _splashTheme(): 'light' | 'dark' | null {" in app


def test_browser_shell_injects_config_before_scripts():
    web = (ROOT / 'minibt' / 'desk' / 'web.py').open(encoding='utf-8').read()
    assert "anchor = '<link rel=\"stylesheet\" href=\"./styles.css\">'" in web
    assert 'html = html.replace(anchor, script + anchor, 1)' in web


# --------------------------------------------------------------- 收场兜底
def test_splash_fallbacks_and_dismiss_hook():
    html = _src()
    assert 'window.__deskSplashDone = finish;' in html
    # Logo 静态 → 启动动画**别拖**（450ms 就给揭示）✓
    assert 'MIN_MS = 450' in html
    assert '8000' in html and '30000' in html
    assert '启动较慢' in html
    assert "addEventListener('error'" in html
    app = APP_TS.open(encoding='utf-8').read()
    assert 'private _dismissSplash(): void {' in app
    boot = app.split("case 'boot':", 1)[1].split("case 'session'", 1)[0]
    assert 'this._dismissSplash();' in boot


def test_built_page_matches_source():
    build = (ROOT / 'jslib' / 'scripts' / 'postbuild.mjs').open(encoding='utf-8').read()
    assert "['desk.html'" in build
    built = BUILT_HTML.open(encoding='utf-8').read()
    assert 'id="desk-splash-bg"' in built
    assert 'splash-dots' in built
    assert 'fill-opacity: 1' in built          # logo 静态 ✓
