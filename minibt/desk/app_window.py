"""Qt 壳：``DeskWindow``（复用 ``pylightcharts.QtPanel`` 的桥接 + 脚本队列）。

之所以继承 ``QtPanel`` 而不是 `QtChart`：desk 是**纯 DOM 应用**，
不需要 pylightcharts 的 `#container` 图表布局；桥接（QWebChannel +
``window.callbackFunction`` + 脚本队列）完全一样 ✓。
"""
from __future__ import annotations

import json

# ★ 选定 Qt 绑定 / 装 PySide6 兼容层（见 minibt/qt.py ✓）
from ..qt import ensure as _ensure_qt  # noqa: E402

_ensure_qt()

from . import protocol as _protocol

#: 宿主页（构建产物；`jslib` 的 postbuild 会拷进 pylightcharts/js/ ✓）
from .app import DESK_HTML


def ensure_webchannel_asset(html: str) -> bool:
    """在 ``html`` 所在目录准备 ``qwebchannel.js``（同源加载才有效 ✓）

    Returns:
        True → 同源文件可用；False → 需要退回「文本注入」（调用方设环境变量）
    """
    import os

    folder = os.path.dirname(str(html or ''))
    if not folder:
        return False
    target = os.path.join(folder, 'qwebchannel.js')
    try:
        if os.path.isfile(target) and os.path.getsize(target) > 1000:
            return True
    except OSError:
        ...

    source = ''
    # ① 先看已安装的 pylightcharts 有没有现成的
    try:
        import importlib.util as _util
        spec = _util.find_spec('pylightcharts')
        if spec is not None and spec.origin:
            candidate = os.path.join(os.path.dirname(spec.origin), 'js',
                                     'qwebchannel.js')
            if os.path.isfile(candidate):
                with open(candidate, encoding='utf-8') as handle:
                    source = handle.read()
    except Exception:                                            # noqa: BLE001
        source = ''
    # ② 没有就从 pylightcharts 里生成（需要先注册 QtWebChannel 资源 ✓）
    if not source:
        try:
            from pylightcharts import widgets as _widgets
            _widgets._resolve('QWebChannel')
            source = _widgets._qwebchannel_source()
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 读取 qwebchannel.js 失败: {error!r}')
            return False
    if not source:
        return False
    try:
        with open(target, 'w', encoding='utf-8') as handle:
            handle.write(source)
        return True
    except OSError as error:
        print(f'[desk] 写 qwebchannel.js 失败（{error}）→ 改用文本注入')
        return False


def boot_html_with_config(html: str, config: dict) -> str:
    """生成**带 `window.__deskConfig`** 的启动页（就写在 `desk.html` 同目录）

    为什么需要它（用户 2026-12-09：启动动画的主题不是初始界面的主题 ✗）：
    Qt 壳现在是在**页面加载之后**才 `run_script('window.__deskConfig = …')`
    的 → `desk.html` 里启动动画的内联脚本拿不到主题，只能先按深色画，
    等 `applyTheme()` 才切过去（那时动画都播一半了）。

    这里把 config（含 `theme`，来自 `~/.minibt/desk_user_prefs.json` 的
    `settings.app_theme`，`Desk.load_saved_theme()` 读的同一份 ✓）直接写进
    HTML 的 `<head>`，**首帧就是对的**。

    文件落在 `desk.html` 同目录 → `./desk.js` / `./desk.css` / `desk-lab.js`
    这些相对路径全都不用改 ✓；目录不可写（只读安装）就返回原路径，
    退化成老行为（动画先深色），不影响启动 ✓
    """
    import json as _json
    import os as _os

    html = str(html or '')
    if not html or not _os.path.isfile(html):
        return html
    try:
        with open(html, encoding='utf-8') as handle:
            text = handle.read()
    except OSError:
        return html
    if not config:
        return html
    script = ('<script>window.__deskConfig = %s;</script>'
              % _json.dumps(config, ensure_ascii=False))
    # ⚠ 只认**赋值**（`window.__deskConfig = …`）：`desk.html` 的内联脚本里
    #   本来就会 `window.__deskConfig || {}` 读一次 → 只判名字会误以为已注入 ✗
    if 'window.__deskConfig =' in text.split('</head>', 1)[0]:
        return html                       # 页面里已经写死了（老版本）→ 别重复
    # ★ 必须插在**样式 / 脚本之前**：`desk.html` 的启动动画主题脚本在 head 里
    #   （`var config = window.__deskConfig || {}`）→ 插在 `</head>` 前面的话
    #   它已经跑完了，读不到主题 ✗（用户 2026-12-09）
    anchor = '<link rel="stylesheet" href="./styles.css">'
    if anchor in text:
        text = text.replace(anchor, script + anchor, 1)
    elif '</head>' in text:
        text = text.replace('</head>', script + '</head>', 1)
    else:
        text = script + text
    target = _os.path.join(_os.path.dirname(html), 'desk_boot.html')
    try:
        with open(target, 'w', encoding='utf-8') as handle:
            handle.write(text)
        return target
    except OSError:
        return html


def make_panel(QtPanel, parent, html: str):
    """建 ``QtPanel``：新版本直接传 ``url``，老版本(0.1.5)建完再 ``load`` ✓

    ⚠ 老版本 ``QtPanel.__init__`` 只接受 ``(widget=None)``，传 ``url=`` 会
    ``TypeError``（用户实测过的坑）。降级路径同样安全：``qwebchannel`` 是在
    ``loadFinished`` 上注入的，手动 ``load`` 后仍然会注入 ✓。
    """
    import os

    # ★ **关掉 QtWebEngine 的 HTTP/磁盘缓存**：`file://` 的 desk.js 会被缓存住，
    #   前端 rebuild 后仍然跑旧代码（用户实测"改了永远不生效"✗）。
    #   顺便打印 desk.html 里的 `?v=` 版本号，一眼看出当前跑的是哪次构建 ✓
    # ★ 测试 / 无头环境（QT_QPA_PLATFORM=offscreen）不要碰
    #   `QWebEngineProfile.defaultProfile()`：本机 QtWebEngine 会直接
    #   exit 127，把整个 pytest 进程带走（审计 2026-10-25）。
    #   真实桌面仍清缓存；无头可用 PYLIGHTCHARTS_NO_WEBENGINE_CACHE=1 关闭。
    offscreen = str(os.environ.get('QT_QPA_PLATFORM')
                    or '').lower() == 'offscreen'
    skip_cache = (offscreen or
                  bool(os.environ.get('PYLIGHTCHARTS_NO_WEBENGINE_CACHE')))
    if not skip_cache:
        try:
            from PyQt6.QtWebEngineCore import QWebEngineProfile
            profile = QWebEngineProfile.defaultProfile()
            profile.setHttpCacheType(
                QWebEngineProfile.HttpCacheType.MemoryHttpCache)
            profile.clearHttpCache()
        except Exception:                                        # noqa: BLE001
            ...
    try:
        with open(html, encoding='utf-8') as handle:
            text = handle.read()
        import re as _re
        found = _re.search(r'desk\.js\?v=([a-z0-9]+)', text)
        print('[desk] desk.js v=%s (build token; changes when frontend rebuilds)'
              % (found.group(1) if found else 'none'))
    except OSError:
        ...

    # ★ 同源 qwebchannel.js 必须先就位，否则 bridge 永远 ready 不了 ✗
    if not ensure_webchannel_asset(html):
        os.environ.setdefault('PYLIGHTCHARTS_QWC_FALLBACK', '1')
    try:
        return QtPanel(parent, url=html)
    except TypeError:
        panel = QtPanel(parent)
        try:
            from PyQt6.QtCore import QUrl
            panel.webview.load(QUrl.fromLocalFile(html))
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 加载 desk.html 失败: {error!r}')
        return panel


def qt_timer(interval_ms: int, callback):
    """``QTimer.singleShot`` 的循环封装（避免持有 timer 引用）"""
    from PyQt6.QtCore import QTimer
    QTimer.singleShot(int(interval_ms), callback)
    return callback


# ★ `deskweb://` 必须在 QApplication 之前注册（网页 tab 用它绕开 X-Frame-Options ✓）
try:
    from . import web_proxy as _web_proxy

    _web_proxy.register_scheme()
except Exception:                                            # noqa: BLE001
    _web_proxy = None


def _js_alive(page) -> bool:
    """这个 QWebEnginePage 还能不能跑 JS ✓

    Qt 6.11 里页面会被 **discard**（关窗 / 内存策略）—— 之后再调
    ``runJavaScript`` 终端就会刷一行
    ``runJavaScript: disabled in Discarded state``（用户实测：关 desk 时连刷 5 行 ✗）。
    这里提前判一下，discard / 已析构就直接跳过（不发、不报错）。
    """
    if page is None:
        return False
    try:
        state = getattr(page, 'lifecycleState', None)
        if callable(state):
            from PyQt6.QtWebEngineCore import QWebEnginePage
            if state() == QWebEnginePage.LifecycleState.Discarded:
                return False
    except Exception:                                        # noqa: BLE001
        ...
    try:
        view = getattr(page, 'view', None)
        if callable(view) and view() is None:
            return False
    except Exception:                                        # noqa: BLE001
        ...
    return True


class DeskWindow:
    """Qt 窗口：加载 ``desk.html`` 并把命令接回 :class:`~minibt.desk.app.Desk`"""

    def __init__(self, desk, parent=None):
        from pylightcharts.widgets import QtPanel

        self.desk = desk
        #: 复用 QtPanel：桥接 / qwebchannel / 脚本队列全都现成 ✓
        #: （pylightcharts >= 0.1.6 支持 ``url=``；老版本自动降级 ✓）
        # ★ 把 `window.__deskConfig`（含 **主题**）写进启动页再加载：
        #   启动动画（`desk.html` 里的内联脚本）首帧就能用对深 / 浅两套 ✓
        #   （用户 2026-12-09：动画主题没跟初始界面一致 ✗）
        boot_html = boot_html_with_config(DESK_HTML, {
            'transport': 'qt',
            'theme': getattr(desk, 'theme', 'dark'),
            'title': getattr(desk, 'title', ''),
        })
        self.panel = make_panel(QtPanel, parent, boot_html)
        self.webview = self.panel.webview
        self.win = self.panel.win
        # ★ 顶栏「微信」二维码是远程 https 图片；QtWebEngine 的 file:// 页面
        #   默认不允许访问远程资源（`LocalContentCanAccessRemoteUrls=false`）→
        #   这里打开，否则二维码图片永远加载不出来 ✗
        self._allow_remote_content()
        #: 关窗 / 页面被 discard 之后不再 runJavaScript（见 `_guard_script` ✓）
        self._js_alive = True
        self._install_js_guard()

        # 网页 tab 的 `deskweb://` 代理（剥掉 X-Frame-Options / frame-ancestors ✓）
        try:
            if _web_proxy is not None:
                _web_proxy.install(self.webview.page().profile())
        except Exception as error:                           # noqa: BLE001
            print(f'[desk] 网页代理不可用: {error!r}')

        self.win.handlers[_protocol.CALLBACK] = self._on_command
        desk.sender = self._send
        desk.pick_directory = self._pick_directory
        # ★ 连接 tqsdk 会阻塞主线程 → 给它一个"抽空处理界面消息"的入口
        #   （`_run_connect()` 在阻塞调用前会调它，至少能重绘 / 响应关闭 ✓）
        try:
            from PyQt6.QtWidgets import QApplication
            desk.pump_events = QApplication.processEvents
        except Exception:                                    # noqa: BLE001
            ...
        self._start_outbox_timer()

        self._send_config()
        self._on_load = None
        # ⚠ 不用 `deskweb://`：QtWebEngine 在 `file://` 页面里加载**自定义 scheme
        #   的 iframe** 会被安全策略拦掉（实测 handler 的 requestStarted 根本不
        #   触发 ✗）→ 统一走「后端抓取 + 内联资源」那条路（见 `web.py`）✓
        try:
            self.win.run_script('window.__deskWebProxy = false;')
        except Exception:                                    # noqa: BLE001
            ...
        self.webview.loadFinished.connect(self._on_loaded)
        # ★ 关窗前的「未保存」确认（v1.3.7 用户要求：**只在关标签 / 关 desk 时**
        #   提醒，切页面 / 切标签不提醒 ✓）
        self._install_close_guard()

    def _allow_remote_content(self) -> None:
        """允许 file:// 页面加载远程 https 资源（顶栏微信二维码）✓

        QtWebEngine 6.x 里 `LocalContentCanAccessRemoteUrls` 默认 false，
        导致 file:// 页面里的 `https://...png` 图片被安全策略拦掉 ✗
        """
        try:
            settings = self.webview.settings()
        except Exception:                                        # noqa: BLE001
            return
        for module_name in ('PyQt6.QtWebEngineCore',
                            'PySide6.QtWebEngineCore'):
            try:
                module = __import__(module_name,
                                    fromlist=['QWebEngineSettings'])
                settings_cls = module.QWebEngineSettings
                attribute = getattr(settings_cls.WebAttribute,
                                    'LocalContentCanAccessRemoteUrls')
                settings.setAttribute(attribute, True)
                return
            except Exception:                                    # noqa: BLE001
                continue

    # ------------------------------------------------------ 关窗确认
    def _install_close_guard(self) -> None:
        """给 Qt 窗口装一个 `Close` 事件过滤器：有未保存文件就问一句 ✓

        `beforeunload` 在 QtWebEngine 里**不会**弹原生对话框，所以桌面端
        必须自己拦一次；浏览器壳仍由 `beforeunload` 负责 ✓
        """
        try:
            from PyQt6.QtCore import QEvent, QObject
            from PyQt6.QtWidgets import QMessageBox
        except Exception:                                        # noqa: BLE001
            return

        window = self

        class _Filter(QObject):                                  # noqa: D401
            def eventFilter(self, obj, event):                   # noqa: N802,ANN001
                try:
                    if event.type() == QEvent.Type.Close:
                        files = []
                        getter = getattr(window.desk, 'dirty_files', None)
                        if callable(getter):
                            files = list(getter() or [])
                        if files and not getattr(window, '_close_asked', False):
                            window._close_asked = True
                            names = '、'.join(files[:5])
                            more = '…' if len(files) > 5 else ''
                            box = QMessageBox(window.win)
                            box.setWindowTitle('还有文件没保存')
                            box.setIcon(QMessageBox.Icon.Warning)
                            box.setText(f'还有 {len(files)} 个文件没保存：'
                                        f'{names}{more}')
                            box.setInformativeText('确定关闭 desk？'
                                                   '（未保存的改动会丢失）')
                            box.setStandardButtons(
                                QMessageBox.StandardButton.Cancel
                                | QMessageBox.StandardButton.Discard)
                            box.setDefaultButton(
                                QMessageBox.StandardButton.Cancel)
                            if box.exec() != QMessageBox.StandardButton.Discard:
                                event.ignore()
                                window._close_asked = False
                                return True
                except Exception:                                # noqa: BLE001
                    ...
                return False

        try:
            self._close_filter = _Filter(self.win)
            self.win.installEventFilter(self._close_filter)
        except Exception:                                        # noqa: BLE001
            ...

    # ------------------------------------------------------------ 启动
    def _send_config(self) -> None:
        """启动前先把配置塞进去（页面里 transport 自动识别为 qt ✓）"""
        config = {
            'transport': 'qt',
            'theme': self.desk.theme,
            'title': self.desk.title,
        }
        self.win.run_script('window.__deskConfig = %s;'                                  # noqa: UP031
                            % json.dumps(config, ensure_ascii=False))

    def _on_loaded(self, ok: bool = True) -> None:
        if ok:
            self.win.run_script('window.__deskConfig = window.__deskConfig || '          # noqa: UP031
                                '%s;' % json.dumps({'transport': 'qt'}))

    def _pick_directory(self, title: str = '选择目录') -> str:
        """Qt 系统目录选择框（个人指标/策略导入 ✓）"""
        from PyQt6.QtWidgets import QFileDialog
        path = QFileDialog.getExistingDirectory(self.webview, title, '')
        return str(path or '')

    # ------------------------------------------------------------ 桥
    def _install_js_guard(self) -> None:
        """把 `Window.script_func` / `bulk_run.script_func` 换成带守卫的版本 ✓

        关窗后 desk 的节拍器 / 发件箱 / 后台线程还可能再推几条补丁 ——
        以前直接 `runJavaScript` 到已 discard 的页面，终端刷
        ``runJavaScript: disabled in Discarded state``（用户实测 ✗）。
        """
        try:
            self.win.script_func = self._guard_script
        except Exception:                                    # noqa: BLE001
            ...
        bulk = getattr(self.win, 'bulk_run', None)
        if bulk is not None:
            try:
                bulk.script_func = self._guard_script
            except Exception:                                # noqa: BLE001
                ...
        # `run_script` 被 `abstract.Window.__init__` 绑成实例属性时也要覆盖
        try:
            if getattr(self.win, 'run_script', None) is not None \
                    and getattr(self.win.run_script, '__self__', None) is self.win:
                self.win.run_script = self._guard_script
        except Exception:                                    # noqa: BLE001
            ...

    def _guard_script(self, script: str) -> None:
        """真正把脚本发给页面（页面已关 / 已 discard 就静默丢掉 ✓）"""
        if not self._js_alive:
            return
        try:
            page = self.webview.page()
        except RuntimeError:                                 # C++ 对象已析构
            self._js_alive = False
            return
        except Exception:                                    # noqa: BLE001
            return
        if not _js_alive(page):
            # 页面被 discard（关窗）→ 之后一直跳过，别反复刷日志 ✓
            self._js_alive = False
            return
        try:
            page.runJavaScript(str(script))
        except RuntimeError:                                 # 已析构
            self._js_alive = False
        except Exception:                                    # noqa: BLE001
            ...

    def _send(self, script: str) -> None:
        if not self._js_alive:
            return
        try:
            self.win.run_script(script)
        except RuntimeError:
            self._js_alive = False
        except Exception:                                    # noqa: BLE001
            ...

    def _start_outbox_timer(self) -> None:
        """后台线程的补丁（指标计算 / 索引构建）由这个小定时器在主线程发出 ✓

        以前在后台线程直接 `runJavaScript` → **硬崩无 traceback**
        （用户实测：点指标闪退）；`QTimer.singleShot` 在非 Qt 线程里也不会触发，
        所以改成「发件箱 + 主线程定时器」✓
        """
        from PyQt6.QtCore import QTimer
        # DeskWindow 不是 QObject（`QtPanel` 包装层）→ 定时器不给 parent ✓
        self._outbox_timer = QTimer()
        self._outbox_timer.setInterval(60)
        self._outbox_timer.timeout.connect(self._flush_outbox_safe)
        self._outbox_timer.start()
        self._install_sigint_handler()

    def _flush_outbox_safe(self) -> None:
        """定时器里发补丁：截住 Ctrl+C（`KeyboardInterrupt`）→ 优雅退出 ✓

        用户 2026-11-26：终端里按 Ctrl+C 关 desk 时，`flush_outbox` 里冒出
        `KeyboardInterrupt` 并打一整段 traceback。Qt 事件循环不处理 Python 信号，
        信号只会在**下一次进 Python 回调**时才抛 → 正好落在定时器槽里。
        这里兜住并改成正常关窗；再加一个"信号泵"定时器让 Python 有机会处理 ✓
        """
        try:
            self.desk.flush_outbox()
        except KeyboardInterrupt:                                # pragma: no cover
            self._on_interrupt()

    def _install_sigint_handler(self) -> None:
        """Ctrl+C → 关窗（不打印 traceback）+ 定时"泵"让信号能被处理 ✓"""
        import signal
        from PyQt6.QtCore import QTimer

        def _handler(*_args) -> None:                            # pragma: no cover
            self._on_interrupt()

        try:
            signal.signal(signal.SIGINT, _handler)
        except Exception:                                        # noqa: BLE001
            return                      # 非主线程 / 环境不支持：忽略 ✓
        # Qt 里 Python 信号需要"定期回到解释器"才会被处理：
        # 一个空转定时器就够（30ms，几乎零开销 ✓）
        self._signal_timer = QTimer()
        self._signal_timer.setInterval(30)
        self._signal_timer.timeout.connect(lambda: None)
        self._signal_timer.start()

    def _on_interrupt(self) -> None:                             # pragma: no cover
        """Ctrl+C：安静地关闭（不打 traceback ✓）"""
        try:
            print('[desk] 收到 Ctrl+C → 正在退出…', flush=True)
        except Exception:                                        # noqa: BLE001
            ...
        for timer in (getattr(self, '_outbox_timer', None),
                      getattr(self, '_signal_timer', None)):
            try:
                if timer is not None:
                    timer.stop()
            except Exception:                                    # noqa: BLE001
                ...
        try:
            self.webview.close()
        except Exception:                                        # noqa: BLE001
            ...
        try:
            from PyQt6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                app.quit()
        except Exception:                                        # noqa: BLE001
            ...

    def _on_command(self, *args) -> None:
        """``desk_~_<json>`` → ``Desk.handle``（sync handler ✓）"""
        message = args[0] if args else ''
        try:
            self.desk.handle(str(message))
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 命令失败: {error!r}')

    # ------------------------------------------------------------ Qt API
    def resize(self, width: int, height: int) -> None:
        self.webview.resize(int(width), int(height))

    def show(self) -> None:
        self.webview.setWindowTitle(self.desk.title)
        self.webview.show()

    def setWindowTitle(self, title: str) -> None:
        self.webview.setWindowTitle(title)

    def get_webview(self):
        return self.webview

    #: `QApplication.exec()` 之后关窗即退出 ✓
    def close(self) -> None:
        # ★ 先关「发件箱定时器」并标记 JS 出口不可用：否则关窗后节拍器 / 后台
        #   线程再推补丁 → `runJavaScript: disabled in Discarded state` ✗
        self._js_alive = False
        try:
            timer = getattr(self, '_outbox_timer', None)
            if timer is not None:
                timer.stop()
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self.desk.close()
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 关窗口前**停掉策略实盘**：否则 desk 进程还在后台跑 →
        #   关掉界面后仍在下单（用户实测 ✗）
        live = None
        try:
            live = getattr(self.desk, '_strategy_live', None)
            self.desk.stop_strategy_live()
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 停止后如果实盘线程还没退（tqsdk 的 `close()` 可能卡住）→ 直接
        #   结束进程，保证"关了界面不再下单"（用户实测过后台继续下单 ✗）
        try:
            if live is not None and live.running:
                import os as _os
                print('[desk] 策略实盘线程未退出 → 结束进程（防继续下单）')
                self.webview.close()
                _os._exit(0)
        except Exception:                                    # noqa: BLE001
            ...
        self.webview.close()
