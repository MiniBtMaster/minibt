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
        tmp = target + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as handle:
            handle.write(source)
        import os as _os2
        _os2.replace(tmp, target)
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
    # ★ P0-2：每个窗口的 WebSocket token 不同 → 用配置哈希区分启动页，
    #   避免多开窗口互相覆盖 desk_boot.html ✗
    import hashlib as _hashlib
    digest = _hashlib.sha1(script.encode('utf-8')).hexdigest()[:10]
    target = _os.path.join(_os.path.dirname(html), f'desk_boot_{digest}.html')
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

    # ★ **保留 QtWebEngine 的磁盘缓存**：desk.html 里的 desk.js / desk.css
    #   与懒加载 chunk 都带内容哈希 `?v=`，内容变化会自动换 URL（不会跑旧代码）；
    #   缓存保留 V8 编译缓存 / 静态资源，重复启动更快 ✓
    #   · 需要强制清缓存：PYLIGHTCHARTS_CLEAR_WEBENGINE_CACHE=1
    #   · 无头 / 测试环境不碰 profile（避免 QtWebEngine exit 127）
    offscreen = str(os.environ.get('QT_QPA_PLATFORM')
                    or '').lower() == 'offscreen'
    skip_cache = (offscreen or
                  bool(os.environ.get('PYLIGHTCHARTS_NO_WEBENGINE_CACHE')))
    if not skip_cache:
        try:
            from PyQt6.QtWebEngineCore import QWebEngineProfile
            profile = QWebEngineProfile.defaultProfile()
            profile.setHttpCacheType(
                QWebEngineProfile.HttpCacheType.DiskHttpCache)
            if str(os.environ.get('PYLIGHTCHARTS_CLEAR_WEBENGINE_CACHE')
                   or '').lower() in ('1', 'true', 'yes', 'on'):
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
        import os as _os2
        original = _os2.path.join(_os2.path.dirname(str(html or '')),
                                  'desk.html')
        if _os2.path.isfile(original):
            ensure_webchannel_asset(original)
    except Exception:                                        # noqa: BLE001
        ...
    try:
        panel = QtPanel(parent, url=html)
    except TypeError:
        panel = QtPanel(parent)
        try:
            from PyQt6.QtCore import QUrl
            panel.webview.load(QUrl.fromLocalFile(html))
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 加载 desk.html 失败: {error!r}')
        return panel
    # ★ 启动页加载失败（间歇性文件锁 / 临时文件缺失 / 渲染进程错误页）时：
    #   不要停在 chrome-error://chromewebdata/（否则桥脚本相对路径会报
    #   "Not allowed to load local resource: chrome-error://.../qwebchannel.js"），
    #   原子重试一次原始 desk.html ✓
    try:
        import os as _os2
        from PyQt6.QtCore import QUrl

        state = {'retried': False}
        original = str(html or '')
        if original != str(_os2.path.join(
                _os2.path.dirname(original), 'desk.html')):
            # 启动页与 desk.html 同目录：如果启动页失败，回退同目录 desk.html
            fallback = _os2.path.join(_os2.path.dirname(original),
                                      'desk.html')
        else:
            fallback = original

        def _retry_on_failed(ok):
            if ok or state['retried']:
                return
            state['retried'] = True
            print('[desk] 启动页加载失败 → 回退 desk.html 重新加载',
                  flush=True)
            try:
                panel.webview.load(QUrl.fromLocalFile(fallback))
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 回退 desk.html 失败: {error!r}', flush=True)

        panel.webview.loadFinished.connect(_retry_on_failed)
    except Exception:                                        # noqa: BLE001
        ...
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
        import os as _os

        from pylightcharts.widgets import QtPanel

        self.desk = desk
        #: P0-2：桌面 WS 通道（默认开；`MINIBT_DESK_TRANSPORT=qt` 可强制旧通道）
        self._ws_hub = None
        transport_config: dict = {
            'transport': 'qt',
            'theme': getattr(desk, 'theme', 'dark'),
            'title': getattr(desk, 'title', ''),
            # ★ 原生标题栏已隐藏（frameless）→ 顶栏显示最小化/最大化/关闭 ✓
            'windowControls': True,
        }
        mode = str(_os.environ.get('MINIBT_DESK_TRANSPORT') or 'ws').lower()
        if mode not in ('qt', 'qwebchannel', 'off'):
            try:
                from .ws import start_desktop_socket
                hub = start_desktop_socket(desk)
                self._ws_hub = hub
                transport_config.update({
                    'transport': 'ws',
                    'wsUrl': hub.url,
                    'token': hub.token,
                })
                print(f'[desk] WS 通道：{hub.url}（token 已带，失败自动回退 Qt）',
                      flush=True)
            except Exception as error:                       # noqa: BLE001
                print(f'[desk] WS 通道启动失败，使用 Qt 通道：{error!r}',
                      flush=True)
        self._transport_config = dict(transport_config)
        #: 复用 QtPanel：桥接 / qwebchannel / 脚本队列全都现成 ✓
        #: （pylightcharts >= 0.1.6 支持 ``url=``；老版本自动降级 ✓）
        # ★ 把 `window.__deskConfig`（含 **主题**）写进启动页再加载：
        #   启动动画（`desk.html` 里的内联脚本）首帧就能用对深 / 浅两套 ✓
        #   （用户 2026-12-09：动画主题没跟初始界面一致 ✗）
        boot_html = boot_html_with_config(DESK_HTML, transport_config)
        self.panel = make_panel(QtPanel, parent, boot_html)
        try:
            desk.mark_boot('qt_panel_ms')
        except Exception:                                        # noqa: BLE001
            ...
        self.webview = self.panel.webview
        self.win = self.panel.win
        # ★ 隐藏系统原生标题栏（左边「minibt桌面端」+ 右边最小化/最大化/关闭）：
        #   改由前端顶栏右侧的三个自绘按钮控制窗口 ✓
        self._apply_frameless(parent)
        # ★ 顶栏「微信」二维码是远程 https 图片；QtWebEngine 的 file:// 页面
        #   默认不允许访问远程资源（`LocalContentCanAccessRemoteUrls=false`）→
        #   这里打开，否则二维码图片永远加载不出来 ✗
        self._allow_remote_content()
        #: 关窗 / 页面被 discard 之后不再 runJavaScript（见 `_guard_script` ✓）
        self._js_alive = True
        self._install_js_guard()
        # ★ v1.3.11：窗口激活（用户回到 desk）→ 清掉任务栏高亮 + 收掉桌面提醒 ✓
        try:
            from . import notify as _notify
            _notify.watch_activation(self.webview)
        except Exception as error:                           # noqa: BLE001
            print(f'[desk] 任务栏高亮监听不可用: {error!r}')

        # 网页 tab 的 `deskweb://` 代理（剥掉 X-Frame-Options / frame-ancestors ✓）
        try:
            if _web_proxy is not None:
                _web_proxy.install(self.webview.page().profile())
        except Exception as error:                           # noqa: BLE001
            print(f'[desk] 网页代理不可用: {error!r}')

        self.win.handlers[_protocol.CALLBACK] = self._on_command
        desk.sender = self._send
        if self._ws_hub is not None:
            def _send_patch(patch):
                hub = self._ws_hub
                if hub is not None and hub.count() > 0:
                    hub.publish(patch)
                    return
                # WS 页面还没连上 / 已断开 → 走旧 Qt 通道（自动回退 ✓）
                if not desk._patch_unchanged(patch):
                    self._send(_protocol.encode_patch(patch))
            desk.patch_sender = _send_patch
            # 主线程只入队：高频补丁去重 + 编码交给 WS 后台 flusher ✓
            desk._hub_dedupes_patches = True
        desk.pick_directory = self._pick_directory
        desk.pick_file = self._pick_file
        desk.pick_save_file = self._pick_save_file
        # ★ 连接 tqsdk 会阻塞主线程 → 给它一个"抽空处理界面消息"的入口
        #   （`_run_connect()` 在阻塞调用前会调它，至少能重绘 / 响应关闭 ✓）
        try:
            from PyQt6.QtWidgets import QApplication
            desk.pump_events = QApplication.processEvents
        except Exception:                                    # noqa: BLE001
            ...
        self._start_outbox_timer()
        #: 关闭只保存一次（Close 过滤器 / close() / aboutToQuit 不重复写盘 ✓）
        self._workspace_saved = False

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
        # ★ 再兜一层：任何退出路径（菜单退出 / Qt 自己 quit）都保存工作区 ✓
        try:
            from PyQt6.QtWidgets import QApplication
            application = QApplication.instance()
            if application is not None:
                application.aboutToQuit.connect(self._save_workspace)
        except Exception:                                    # noqa: BLE001
            ...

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

    # ------------------------------------------------------ 工作区保存
    def _save_workspace(self) -> None:
        """关窗前取回完整工作区，写进 ``desk_workspace.json``（最多等 350ms）✓

        * 同时让前端写一次 localStorage（浏览器壳可用）；
        * Python 落盘不依赖 QtWebEngine 的 file:// 存储，重启后由
          :meth:`_on_loaded` 注入 ``window.__deskWorkspace`` ✓
        """
        if getattr(self, '_workspace_saved', False):
            return
        if not getattr(self, '_js_alive', True):
            return
        try:
            page = self.webview.page()
        except Exception:                                    # noqa: BLE001
            return
        # ★ 已经 discard 的页面再调 runJavaScript 会刷
        #   `runJavaScript: disabled in Discarded state` → 直接跳过 ✓
        if not _js_alive(page):
            self._js_alive = False
            return
        script = (
            '(() => {'
            '  try { window.__desk.saveWorkspace(); } catch (error) {}'
            '  try { return JSON.stringify(window.__desk.workspacePayload()); }'
            '  catch (error) { return ""; }'
            '})()')

        state = {'done': False}

        def _done(value=None, loop=None) -> None:
            state['done'] = True
            try:
                if isinstance(value, str) and value:
                    data = json.loads(value)
                    if isinstance(data, dict):
                        from . import user_prefs as _prefs
                        # ★ 打开的是已保存布局 → 关闭前先用当前布局覆盖回原布局 ✓
                        desk = getattr(self, 'desk', None)
                        for tab in data.get('tabs') or []:
                            if not isinstance(tab, dict):
                                continue
                            save = tab.pop('layoutSave', None)
                            if not isinstance(save, dict) or not save.get('key'):
                                continue
                            if desk is None or not hasattr(desk, '_on_layout_save'):
                                continue
                            try:
                                desk._on_layout_save({
                                    **save, '_silent': True,
                                })
                            except Exception:                # noqa: BLE001
                                ...
                        if _prefs.save_workspace(data):
                            self._workspace_saved = True
                            try:
                                print('[desk] 工作区已保存：%d 个页签'
                                      % len(data.get('tabs') or []), flush=True)
                            except Exception:                    # noqa: BLE001
                                ...
            except Exception:                                # noqa: BLE001
                ...
            if loop is not None:
                try:
                    loop.quit()
                except Exception:                            # noqa: BLE001
                    ...

        try:
            from PyQt6.QtCore import QEventLoop, QTimer
            loop = QEventLoop()
            page.runJavaScript(script,
                               lambda value=None: _done(value, loop))
            # ★ runJavaScript 正常是异步的；但如果回调已同步返回，
            #   先 quit 再 exec 会永久卡住 → 这里判断一下 ✓
            if not state['done']:
                QTimer.singleShot(350, loop.quit)
                loop.exec()
        except Exception:                                    # noqa: BLE001
            page.runJavaScript(script, _done)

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
                        # ★ 用户点窗口 X / Alt+F4 走的是 Qt 事件，不会调用
                        #   DeskWindow.close → 这里先主动保存工作区 ✓
                        window._save_workspace()
                        files = []
                        getter = getattr(window.desk, 'dirty_files', None)
                        if callable(getter):
                            files = list(getter() or [])
                        if files and not getattr(window, '_close_asked', False):
                            window._close_asked = True
                            names = '、'.join(files[:5])
                            more = '…' if len(files) > 5 else ''
                            box = QMessageBox(window.webview)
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
                                # 取消关闭 → 允许下次关窗重新保存 ✓
                                window._workspace_saved = False
                                return True
                except Exception:                                # noqa: BLE001
                    ...
                return False

        # ⚠ `self.win` 是 pylightcharts 的 abstract.Window，不是 QWidget；
        #   以前在它上面 installEventFilter 会 AttributeError 被吞掉 →
        #   点窗口 X 根本不会保存（用户 2026-12-12 实测 ✗）。
        #   真正的顶层窗口是 `self.webview`（QWebEngineView）✓
        try:
            self._close_filter = _Filter(self.webview)
            self.webview.installEventFilter(self._close_filter)
            print('[desk] 关窗保存已启用', flush=True)
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 关窗保存不可用: {error!r}', flush=True)

    # ------------------------------------------------------------ 启动
    def _send_config(self) -> None:
        """启动前先把配置塞进去（WS / Qt 自动识别 ✓）"""
        config = dict(getattr(self, '_transport_config', None) or {
            'transport': 'qt',
            'theme': self.desk.theme,
            'title': self.desk.title,
        })
        self.win.run_script('window.__deskConfig = %s;'                                  # noqa: UP031
                            % json.dumps(config, ensure_ascii=False))

    def _on_loaded(self, ok: bool = True) -> None:
        if ok:
            try:
                self.desk.mark_boot('qt_loaded_ms')
            except Exception:                                    # noqa: BLE001
                ...
            fallback = dict(getattr(self, '_transport_config', None) or {})
            fallback.setdefault('transport', 'qt')
            self.win.run_script('window.__deskConfig = window.__deskConfig || '          # noqa: UP031
                                '%s;' % json.dumps(fallback,
                                                   ensure_ascii=False))
            # ★ 工作区快照由 Python 落盘（localStorage 在 QtWebEngine 的
            #   file:// 页面里不可靠）→ 页面加载完成就注入，重启可恢复 ✓
            try:
                import os as _os
                from . import user_prefs as _prefs
                data = _prefs.workspace()
                # ★ 没有工作区文件时不要注入空对象：让浏览器 / 老版本继续
                #   回退 localStorage（首次升级不丢上次的本地图表 ✓）
                if _os.path.exists(_prefs.WORKSPACE_FILE):
                    self.win.run_script(
                        'window.__deskWorkspace = %s;'
                        % json.dumps(data, ensure_ascii=False))
                try:
                    print('[desk] 工作区快照：%d 个页签'
                          % len(data.get('tabs') or []), flush=True)
                except Exception:                            # noqa: BLE001
                    ...
            except Exception:                                # noqa: BLE001
                ...

    def _pick_directory(self, title: str = '选择目录') -> str:
        """Qt 系统目录选择框（个人指标/策略导入 ✓）"""
        from PyQt6.QtWidgets import QFileDialog
        path = QFileDialog.getExistingDirectory(self.webview, title, '')
        return str(path or '')

    def _pick_file(self, title: str = '选择文件',
                   start: str = '') -> str:
        """Qt 系统**文件**选择框（导入单个 PI 会话 ✓）"""
        from PyQt6.QtWidgets import QFileDialog
        path, _filter = QFileDialog.getOpenFileName(
            self.webview, title, start or '', 'PI 会话 (*.json *.jsonl);;'
            '所有文件 (*)')
        return str(path or '')

    def _pick_save_file(self, title: str = '保存文件',
                        default_name: str = '') -> str:
        """Qt 系统**另存为**框（导出单个 PI 会话 ✓）"""
        from PyQt6.QtWidgets import QFileDialog
        path, _filter = QFileDialog.getSaveFileName(
            self.webview, title, default_name or '', 'PI 会话 (*.json);;'
            '所有文件 (*)')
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

    @staticmethod
    def _nested_loop() -> bool:
        """当前是否在**嵌套**事件循环里（对话框 / 剪贴板 / 右键菜单…）✓

        `QThread.loopLevel()`：0 = 没跑循环，1 = 主循环，>1 = 嵌套 ✓
        """
        try:
            from PyQt6.QtCore import QThread
            return int(QThread.currentThread().loopLevel()) > 1
        except Exception:                                        # noqa: BLE001
            return False

    def _flush_deferred_scripts(self) -> None:
        """把嵌套循环期间攒下的脚本补发（只在顶层事件循环里做 ✓）"""
        deferred = getattr(self, '_deferred_scripts', None)
        if not deferred:
            return
        if self._nested_loop():
            return
        pending = list(deferred)
        deferred.clear()
        for script in pending:
            try:
                self._guard_script(script)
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
        # ★ 用户 2026-12-25：**嵌套事件循环里不 runJavaScript** ——
        #   Ctrl+C 复制时 Qt 剪贴板会跑嵌套消息循环；60ms 发件箱定时器照常回调
        #   Python → runJavaScript 塞给「正在 copy 的 WebEngine」→ 直接崩
        #   （事件日志：python312.dll 0xc000041d / 0xc0000005）✗
        #   → 先攒着，回顶层事件循环再补发（`_flush_deferred_scripts`）✓
        if self._nested_loop():
            deferred = getattr(self, '_deferred_scripts', None)
            if deferred is None:
                deferred = self._deferred_scripts = []
            deferred.append(str(script))
            limit = 400
            if len(deferred) > limit:
                del deferred[:len(deferred) - limit]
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
        # ★ 嵌套循环期间攒下的脚本 → 回到顶层事件循环再补发 ✓（用户 2026-12-25）
        try:
            self._flush_deferred_scripts()
        except Exception:                                        # noqa: BLE001
            ...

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
        # ★ 走正常 close 路径 → 会先保存工作区，再关行情源 / 策略实盘 ✓
        try:
            self.close()
        except Exception:                                        # noqa: BLE001
            ...
        try:
            for timer in (getattr(self, '_outbox_timer', None),
                          getattr(self, '_signal_timer', None)):
                try:
                    if timer is not None:
                        timer.stop()
                except Exception:                                # noqa: BLE001
                    ...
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
        self._connect_window_state()
        # 启动后补发一次窗口状态：若窗口以最大化启动 / Windows 记住最大化状态，
        # 让前端立刻去掉圆角外留白（desk-window-maximized）✓
        try:
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(1200, lambda: self._emit_window_state(force=True))
        except Exception:                                    # noqa: BLE001
            ...

    def _apply_frameless(self, parent=None) -> None:
        """隐藏系统原生标题栏；任务栏 / Alt+Tab 仍保留窗口标题 ✓

        同时开启顶层窗口透明背景：网页四周留 10px 透明区绘制圆角卡片的外阴影
        （仿微信窗口边框；界面样式在 desk.css 的 .desk-frameless 规则里）✓
        """
        if parent is not None:
            return
        if not hasattr(self.webview, 'windowFlags'):
            return
        try:
            from PyQt6.QtCore import Qt
            flags = self.webview.windowFlags()
            self.webview.setWindowFlags(
                flags | Qt.WindowType.FramelessWindowHint)
            self._frameless = True
            # 透明顶层窗口 + 透明页面背景：否则 CSS 外留白区会渲染成不透明底色，
            # 圆角外阴影显示不出来 ✗
            try:
                self.webview.setAttribute(
                    Qt.WidgetAttribute.WA_TranslucentBackground, True)
                self.webview.setAutoFillBackground(False)
                page = self.webview.page()
                if page is not None:
                    from PyQt6.QtGui import QColor
                    page.setBackgroundColor(QColor(0, 0, 0, 0))
            except Exception:                                # noqa: BLE001
                ...
            # ★ 顶层原生窗口也裁成同样的 12px 圆角：只靠 CSS 圆角时，
            #   窗口四角透明区域会露出底层直角背景 ✓
            self._apply_window_mask()
            self._install_window_mask_watcher()
        except Exception as error:                           # noqa: BLE001
            self._frameless = False
            print(f'[desk] 隐藏原生标题栏失败: {error!r}', flush=True)

    def _apply_window_mask(self) -> None:
        """按 CSS 窗口圆角（12px）裁剪原生窗口；最大化 / 全屏时清掉 ✓"""
        try:
            from PyQt6.QtCore import QRectF
            from PyQt6.QtGui import QPainterPath, QRegion
            web = self.webview
            if not getattr(self, '_frameless', False):
                return
            try:
                if ((hasattr(web, 'isMaximized') and web.isMaximized())
                        or (hasattr(web, 'isFullScreen')
                            and web.isFullScreen())):
                    if hasattr(web, 'clearMask'):
                        web.clearMask()
                    return
            except Exception:                                # noqa: BLE001
                ...
            if not hasattr(web, 'rect') or not hasattr(web, 'setMask'):
                return
            rect = web.rect()
            width = float(getattr(rect, 'width', lambda: 0)())
            height = float(getattr(rect, 'height', lambda: 0)())
            if width <= 0 or height <= 0:
                return
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, width, height), 12.0, 12.0)
            web.setMask(QRegion(path.toFillPolygon().toPolygon()))
        except Exception:                                    # noqa: BLE001
            ...

    def _install_window_mask_watcher(self) -> None:
        """窗口尺寸 / 状态变化时重算原生圆角裁剪（只装一次）✓"""
        if getattr(self, '_mask_watcher', None) is not None:
            return
        try:
            from PyQt6.QtCore import QEvent, QObject
            web = self.webview
            if not hasattr(web, 'installEventFilter'):
                return
            owner = self

            class _WindowMaskWatcher(QObject):
                def eventFilter(self, _obj, event):          # noqa: N802
                    try:
                        if event.type() in (
                                QEvent.Type.Resize,
                                QEvent.Type.Show,
                                QEvent.Type.WindowStateChange):
                            owner._apply_window_mask()
                    except Exception:                        # noqa: BLE001
                        ...
                    return False

            watcher = _WindowMaskWatcher()
            web.installEventFilter(watcher)
            self._mask_watcher = watcher
        except Exception:                                    # noqa: BLE001
            ...

    def _connect_window_state(self) -> None:
        if getattr(self, '_window_state_connected', False):
            return
        try:
            handle = self.webview.windowHandle()
            signal = getattr(handle, 'windowStateChanged', None)
            if signal is not None and hasattr(signal, 'connect'):
                signal.connect(self._on_window_state_changed)
                self._window_state_connected = True
        except Exception:                                    # noqa: BLE001
            ...

    def _on_window_state_changed(self, *_args) -> None:
        self._apply_window_mask()
        self._emit_window_state()

    def _emit_window_state(self, *, force: bool = False) -> None:
        """把最大化 / 还原状态推给前端（按钮图标 / 提示切换）✓"""
        try:
            maximized = bool(self.webview.isMaximized())
        except Exception:                                    # noqa: BLE001
            return
        if not force and maximized == getattr(self, '_last_window_state', None):
            return
        self._last_window_state = maximized
        patch = {'type': 'window_state', 'maximized': maximized}
        try:
            push = getattr(self.desk, 'push', None)
            if callable(push):
                push(patch)
                return
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self._send(_protocol.encode_patch(patch))
        except Exception:                                    # noqa: BLE001
            ...

    def minimize(self) -> bool:
        """顶栏「最小化」按钮 ✓"""
        try:
            self.webview.showMinimized()
            return True
        except Exception:                                    # noqa: BLE001
            return False

    def toggle_maximize(self) -> bool:
        """顶栏「最大化 / 还原」按钮 ✓"""
        try:
            if self.webview.isMaximized():
                self.webview.showNormal()
            else:
                self.webview.showMaximized()
            self._emit_window_state(force=True)
            return True
        except Exception:                                    # noqa: BLE001
            return False

    def request_close(self) -> bool:
        """顶栏「关闭」按钮：走 webview.close()（保留未保存文件确认）✓"""
        try:
            self.webview.close()
            return True
        except Exception:                                    # noqa: BLE001
            try:
                self.close()
                return True
            except Exception:                                # noqa: BLE001
                return False

    def begin_system_move(self) -> bool:
        """无边框窗口拖动：交给系统窗口管理器（鼠标按住顶栏空白处）✓"""
        try:
            handle = self.webview.windowHandle()
            if handle is not None and hasattr(handle, 'startSystemMove'):
                return bool(handle.startSystemMove())
        except Exception:                                    # noqa: BLE001
            ...
        return False

    def begin_system_resize(self, edge: str = '') -> bool:
        """无边框窗口缩放：按边缘方向交给系统 resize（left/right/top/bottom 组合）✓"""
        try:
            from PyQt6.QtCore import Qt
            tokens = [part for part in
                      str(edge or '').strip().lower()
                      .replace('_', '-').split('-') if part]
            flags = []
            if 'left' in tokens:
                flags.append(Qt.Edge.LeftEdge)
            if 'right' in tokens:
                flags.append(Qt.Edge.RightEdge)
            if 'top' in tokens:
                flags.append(Qt.Edge.TopEdge)
            if 'bottom' in tokens:
                flags.append(Qt.Edge.BottomEdge)
            if not flags:
                return False
            edges = flags[0]
            for flag in flags[1:]:
                edges |= flag
            handle = self.webview.windowHandle()
            if handle is not None and hasattr(handle, 'startSystemResize'):
                return bool(handle.startSystemResize(edges))
        except Exception:                                    # noqa: BLE001
            ...
        return False

    def setWindowTitle(self, title: str) -> None:
        self.webview.setWindowTitle(title)

    def get_webview(self):
        return self.webview

    #: `QApplication.exec()` 之后关窗即退出 ✓
    def close(self) -> None:
        # ★ 关闭前让前端保存工作区（本地 / 实时图表布局 / 指标 / 策略）✓
        self._save_workspace()
        # ★ P0-2：停本地 WS 服务（也让页面自然断开）
        hub = getattr(self, '_ws_hub', None)
        if hub is not None:
            self._ws_hub = None
            try:
                self.desk.patch_sender = None
            except Exception:                                # noqa: BLE001
                ...
            try:
                hub.stop()
            except Exception:                                # noqa: BLE001
                ...
        # ★ 先关「发件箱定时器」并标记 JS 出口不可用：否则关窗后节拍器 / 后台
        #   线程再推补丁 → `runJavaScript: disabled in Discarded state` ✗
        self._js_alive = False
        try:
            timer = getattr(self, '_outbox_timer', None)
            if timer is not None:
                timer.stop()
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 先记下实盘实例：`Desk.close()` 内部会 stop 策略实盘（silent+wait）；
        #   若子进程卡住没退出，下面还要用 live.running 做最后兜底 ✓
        live = None
        try:
            live = getattr(self.desk, '_strategy_live', None)
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self.desk.close()
        except Exception:                                    # noqa: BLE001
            ...
        try:
            if (getattr(self.desk, '_strategy_lives', None)
                    or getattr(self.desk, '_strategy_live', None) is not None):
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
