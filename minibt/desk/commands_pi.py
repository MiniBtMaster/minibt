# -*- coding: utf-8 -*-
"""PI 助手 / 会话 / 附件 / 技能命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
from typing import Any

from . import protocol as _protocol
from .app_helpers import _notify_subtitle

__all__ = ['PiCommands']


def _clamp_compress_at(value: Any) -> float | None:
    """压缩比例夹到 0.5~1.0（`60` / `0.6` 两种写法都认 ✓ 用户 2026-12-25）

    非法值返回 None（调用方把这一项丢掉 → 用默认 60%）✓
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not (number > 0):
        return None
    ratio = number / 100.0 if number > 1.0 else number
    return max(0.5, min(1.0, ratio))


class PiCommands:
    COMMANDS = {
        'pi_paste': '_on_pi_paste',
        'pi_attach_chunk': '_on_pi_attach_chunk',
        'pi_attach_file': '_on_pi_attach_file',
        'pi_cleanup': '_on_pi_cleanup',
        'pi_status': '_on_pi_status',
        'pi_sessions': '_on_pi_sessions',
        'pi_new_session': '_on_pi_new_session',
        'pi_default_session': '_on_pi_default_session',
        'pi_pin': '_on_pi_pin',
        'pi_float_close': '_on_pi_float_close',
        'pi_detach_float': '_on_pi_detach_float',
        'pi_history': '_on_pi_history',
        'pi_merge': '_on_pi_merge',
        'pi_rename': '_on_pi_rename',
        'pi_delete': '_on_pi_delete',
        'pi_branch': '_on_pi_branch',
        'pi_regenerate': '_on_pi_regenerate',
        'pi_rewrite': '_on_pi_rewrite',
        'pi_undo': '_on_pi_undo',
        'pi_import': '_on_pi_import',
        'pi_export_session': '_on_pi_export_session',
        'pi_export_all': '_on_pi_export_all',
        'pi_import_session': '_on_pi_import_session',
        'pi_import_dir': '_on_pi_import_dir',
        'pi_models': '_on_pi_models',
        'pi_models_save': '_on_pi_models_save',
        'pi_skills': '_on_pi_skills',
        'pi_skills_search': '_on_pi_skills_search',
        'pi_skills_install': '_on_pi_skills_install',
        'pi_skills_toggle': '_on_pi_skills_toggle',
        'pi_skills_remove': '_on_pi_skills_remove',
        'pi_queue_op': '_on_pi_queue_op',
        'pi_send': '_on_pi_send',
        'pi_usage': '_on_pi_usage',
        'pi_context': '_on_pi_context',
        'pi_probe_window': '_on_pi_probe_window',
        'pi_option': '_on_pi_option',
        'pi_compress': '_on_pi_compress',
        'pi_stop': '_on_pi_stop',
        'pi_proposal_resolve': '_on_pi_proposal_resolve',
    }

    def _on_pi_paste(self, payload=None) -> None:
        """读系统剪贴板（PI 输入框右键粘贴用 ✓）

        QtWebEngine 里 `navigator.clipboard.readText()` 基本读不到（权限 /
        非安全上下文，用户实测右键没反应 ✗）→ 交回后端读 ✓
        """
        from . import qt_clipboard as _clip
        payload = payload or {}
        session_id = str(payload.get('id') or '')

        def done(text: str, ok: bool) -> None:
            self.push({'type': 'pi_paste', 'id': session_id,
                       'ok': bool(ok), 'text': text})

        # ★ 读剪贴板同样要从 JS 回调栈里挪出去（否则嵌套消息循环 → 闪退 ✗）
        _clip.read_text(done)


    def _on_pi_attach_chunk(self, payload=None) -> None:
        """图片附件**分片上传**（用户 2026-12-23：大的图片发送失败）

        前端 `pi_send` 的 JSON 里塞着 base64 图片（截图 1~4MB → base64 5MB+）→
        走 Qt 桥 `pythonObject.callback(str)` 时**这段大字符串送不到后端**
        （会话文件里历史上最大的附件只有 17.9KB）→ 前端 30 秒后只能看到
        「发送失败：后端没有收到这条消息」✗

        这里收**小块**（每块 ≤ 18 万字符，小包一直都能到 ✓），全部到齐后合成
        附件放进 `_pi_attachments[upload_id]` 并回 `pi_attach_uploaded` →
        `pi_send` 只带 `upload_id`，不带 base64 ✓
        """
        from . import agent as _agent
        payload = payload or {}
        sid = str(payload.get('id') or '')
        token = str(payload.get('token') or '')
        if not token:
            return
        try:
            index = int(payload.get('index') or 0)
            total = max(1, int(payload.get('total') or 1))
        except (TypeError, ValueError):
            return
        store = getattr(self, '_pi_uploads', None)
        if not isinstance(store, dict):
            store = self._pi_uploads = {}
        row = store.get(token)
        if not isinstance(row, dict):
            row = store[token] = {
                'parts': {}, 'total': total, 'at': time.time(),
                'name': str(payload.get('name') or 'attachment'),
                'mime': str(payload.get('mime') or ''),
                'kind': str(payload.get('kind') or '')}
        row['parts'][index] = str(payload.get('data') or '')
        row['total'] = total
        row['at'] = time.time()
        # 放太久的半截上传 → 清掉（别一直占内存 ✓）
        for key in [name for name, value in list(store.items())
                    if name != token
                    and time.time() - float((value or {}).get('at') or 0.0)
                    > 300.0]:
            store.pop(key, None)
        if len(row['parts']) < total:
            return
        store.pop(token, None)
        data = ''.join(row['parts'].get(i, '') for i in range(total))
        items = _agent.sanitize_attachments([{
            'name': row['name'], 'mime': row['mime'],
            'kind': row['kind'], 'data': data}])
        if not items:
            limit_mb = max(1, _agent.MAX_IMAGE_BYTES // (1024 * 1024))
            self.push({'type': 'pi_attach_uploaded', 'id': sid,
                       'token': token, 'ok': False,
                       'error': f'图片超过限制（单张 ≤ {limit_mb}MB）'
                                '/ 类型不支持'})
            return
        attachment = items[0]
        upload_id = 'up%x' % (abs(hash(token)) % (10 ** 12))
        keep = getattr(self, '_pi_attachments', None)
        if not isinstance(keep, dict):
            keep = self._pi_attachments = {}
        keep[upload_id] = {
            'data': str(attachment.get('data') or ''),
            'name': str(attachment.get('name') or ''),
            'mime': str(attachment.get('mime') or ''),
            'kind': str(attachment.get('kind') or ''),
            'size': int(attachment.get('size') or 0),
            'at': time.time()}
        while len(keep) > 24:
            keep.pop(next(iter(keep)), None)
        self.push({
            'type': 'pi_attach_uploaded', 'id': sid, 'token': token,
            'ok': True, 'upload_id': upload_id,
            'attachment': {key: attachment.get(key)
                           for key in ('name', 'mime', 'kind', 'size')}})


    def _on_pi_attach_file(self, payload=None) -> None:
        """资源管理器文件拖到 PI 输入框 → 读取为附件（图片 / 文本）✓"""
        from . import agent as _agent
        payload = payload or {}
        sid = str(payload.get('id') or '')
        path = str(payload.get('path') or '')

        def fail(message: str) -> None:
            self.push({'type': 'pi_attach_result', 'id': sid,
                       'ok': False, 'error': message})

        if not path:
            fail('文件路径为空')
            return
        if os.path.isdir(path):
            fail('文件夹不能作为附件（请拖动具体文件）')
            return
        if not os.path.isfile(path):
            fail('文件不存在')
            return
        name = os.path.basename(path) or 'attachment'
        try:
            size = os.path.getsize(path)
            import base64
            # 图片：按文件内容识别（≤ MAX_IMAGE_BYTES）
            if size <= _agent.MAX_IMAGE_BYTES:
                with open(path, 'rb') as handle:
                    raw = handle.read(_agent.MAX_IMAGE_BYTES + 1)
                if _agent._image_mime(raw, name):
                    items = _agent.sanitize_attachments([{
                        'name': name, 'mime': '',
                        'data': base64.b64encode(raw).decode('ascii'),
                    }])
                    if items:
                        self.push({'type': 'pi_attach_result', 'id': sid,
                                   'ok': True, 'attachment': items[0]})
                        return
            # 文本 / 代码：按扩展名 & 内容读取（最多 2 万字）
            if not name.lower().endswith(_agent.TEXT_EXTS):
                fail('只支持图片 / 文本 / 代码文件')
                return
            with open(path, 'rb') as handle:
                head = handle.read(4096)
            if b'\x00' in head:
                fail('二进制文件不能作为文本附件')
                return
            body = _agent.read_text_smart(path, 200_000)
            items = _agent.sanitize_attachments([{
                'name': name, 'mime': 'text/plain', 'text': body,
            }])
            if not items:
                fail('文件为空或超过附件限制')
                return
            self.push({'type': 'pi_attach_result', 'id': sid,
                       'ok': True, 'attachment': items[0]})
        except Exception as error:                               # noqa: BLE001
            fail(f'读取附件失败：{error}')


    def _on_pi_cleanup(self, payload=None) -> None:
        """清理会话：空的（0 条用户消息）+ 内容重复的（保留最新一条）✓"""
        from . import agent as _agent
        payload = payload or {}
        empty = payload.get('empty') is not False
        duplicates = payload.get('duplicates') is not False
        try:
            result = _agent.cleanup_sessions(empty=empty,
                                             duplicates=duplicates)
        except Exception as error:                            # noqa: BLE001
            result = {'ok': False, 'error': f'{type(error).__name__}: {error}'}
        if result.get('removed'):
            self.push_log(f'PI 会话清理：删掉 {result["removed"]} 个'
                          '（空会话 / 重复内容）', 'info')
        self.push({'type': 'pi_cleanup', **result})
        self._push_pi_sessions()


    def _on_pi_status(self, payload=None) -> None:
        """后端「PI 能力体检」：前端用它区分「没配置」和「后端不支持」✓

        ★ 用户 2026-12-26：`pi.install_status()` 里是 `subprocess.run('pi --version')`
        （**起子进程**，实测 1.1s）→ 以前同步跑在 **Qt 主线程** → 切到 PI 页 /
        编辑器面板挂载时「界面卡顿 1s+」✗ → 现在丢**后台线程**（结果仍缓存 30s）✓
        """
        payload = payload or {}
        force = bool(payload.get('force'))
        from . import pi as _pi

        def work() -> None:
            try:
                import minibt as _minibt
                version = str(getattr(_minibt, '__version__', '?'))
            except Exception:                                # noqa: BLE001
                version = '?'
            try:
                install = _pi.install_status(force=force)
            except Exception as error:                        # noqa: BLE001
                install = {'installed': False, 'command': '', 'version': '',
                           'hint': f'检测失败：{error!r}'}
            self.push({
                'type': 'pi_status', 'ok': True, 'version': version,
                'installed': bool(install.get('installed')),
                'piCommand': str(install.get('command') or ''),
                'piVersion': str(install.get('version') or ''),
                'hint': str(install.get('hint') or ''),
                'commands': ['pi_sessions', 'pi_new_session', 'pi_history',
                             'pi_send', 'pi_models', 'pi_models_save',
                             'pi_skills', 'pi_import'],
                'sessionsDir': _pi._agent.SESSIONS_DIR
                if hasattr(_pi, '_agent') else '',
                'modelsFile': _pi.MODELS_FILE})

        try:
            threading.Thread(target=work, name='desk-pi-status',
                             daemon=True).start()
        except Exception:                                    # noqa: BLE001
            work()

    def _on_pi_sessions(self, payload=None) -> None:
        """会话列表 + **当前目录**

        ★ 目录来源（用户 2026-12-25 反馈：切目录后会话列表没跟着变 ✗）：
          * 前端给了 `dir` → 就用它（编辑器的资源管理器根 = 唯一事实 ✓）；
          * 没给 → PI 独立界面（`pi: true`）用 `pi_root`，
            图表页的资源管理器用 `explorer_root`（**不能**拿 pi_root 顶替：
            以前一律用 `_pi_root()`，PI 页切过一次目录之后，资源管理器这边
            的会话列表就一直按那个旧目录过滤 ✗）
        """
        payload = payload or {}
        directory = str(payload.get('dir') or '').strip()
        if not directory:
            directory = (self._pi_root() if payload.get('pi')
                         else self.explorer_root())
        self._push_pi_sessions(directory)
        if payload.get('notify'):
            rows = []
            try:
                rows = list(self._pi_sessions_payload(directory).get('items')
                            or [])
            except Exception:                                    # noqa: BLE001
                rows = []
            here = 0
            current = os.path.normcase(os.path.abspath(directory or '.'))
            for row in rows:
                cwd = str(row.get('cwd') or '')
                if cwd and os.path.normcase(os.path.abspath(cwd)) == current:
                    here += 1
            text = f'会话列表已刷新：共 {len(rows)} 个，当前目录 {here} 个'
            self.push(_protocol.patch_toast(text, 'success'))
            self.push_log(text, 'info')


    def _on_pi_new_session(self, payload=None) -> None:
        from . import agent as _agent
        payload = payload or {}
        # ★ 首句话直接当标题（初始化页发送时带上）→ 页签立刻有意义 ✓
        title = str(payload.get('title') or payload.get('first_message')
                    or '').strip()
        session = _agent.create_session(
            str(payload.get('cwd') or self.explorer_root() or ''),
            title=title[:40])
        options = dict(payload.get('options') or {})
        # 新会话默认「完全访问（不询问）」✓
        options.setdefault('permission', 'full')
        if options:
            session['options'] = options
            _agent.save_session(session)
        self.push({'type': 'pi_session',
                   'session': self._pi_session_payload(session)})
        self._push_pi_sessions()


    def _on_pi_default_session(self, payload=None) -> None:
        """设置 / 取消 PI **默认会话**（AI 悬浮窗打开时用它 ✓ 用户 2026-12-24）

        `on: true` → 设为默认（**有且只有唯一一个**：只存一个 id，
        设新的 → 旧的自动被替换，右键菜单也就变回「设置为默认会话」✓）
        `on: false` → 取消 → 回到「最早创建的那个会话」✓
        """
        from . import agent as _agent
        from . import user_prefs as _prefs
        payload = payload or {}
        session_id = str(payload.get('id') or '').strip()
        if payload.get('on') is False:
            _prefs.set_setting('pi_default_session', '')
            self.push_log('已取消默认会话（悬浮窗改用最早创建的会话）', 'info')
            self._push_pi_sessions()
            return
        if not session_id:
            return
        rows = []
        try:
            rows = list(_agent.list_sessions() or [])
        except Exception:                                        # noqa: BLE001
            rows = []
        hit = next((row for row in rows
                    if str(row.get('id') or '') == session_id), None)
        if hit is None:
            self.push_log(f'默认会话设置失败：会话不存在（{session_id}）',
                          'warning')
            return
        _prefs.set_setting('pi_default_session', session_id)
        title = str(hit.get('title') or hit.get('name') or session_id)
        self.push_log(
            f'默认会话已设为：{title}（AI 悬浮窗打开时用它）', 'info')
        self._push_pi_sessions()


    def _on_pi_pin(self, payload=None) -> None:
        """PI 会话置顶 / 取消（写 `pi_pins`；列表立刻重排 ✓）"""
        from . import user_prefs as _prefs
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        if not session_id:
            return
        pins = [item for item in self._pi_pins() if item != session_id]
        if payload.get('on') is not False:
            pins.insert(0, session_id)
        _prefs.set_setting('pi_pins', pins[:100])
        self._push_pi_sessions()


    def _on_pi_float_close(self, payload=None) -> None:
        """右键「关闭悬浮窗」= **彻底退出**：把独立小窗也一起关掉 ✓

        前端 `PiFloat.quit()` 会销毁悬浮窗实例，并让后端收掉副窗口
        （`float_window.close_float`），下次再打开是全新的一个 ✓
        """
        try:
            from . import float_window
            float_window.close_float(self)
        except Exception:                                        # noqa: BLE001
            ...
        self.push_log('AI 悬浮窗已关闭（彻底退出悬浮功能）', 'info')


    def _on_pi_detach_float(self, payload=None) -> None:
        """把 AI 悬浮窗**浮到主窗口外**（独立置顶小窗 ✓）

        浏览器壳没有 Qt → 回一句提示；Qt 壳开第二个 QWebEngineView，
        加载 `desk.html?pi=float`（前端只渲染悬浮窗）✓
        """
        # 只有真桌面窗口才开（浏览器壳 / 无头 / 测试里别去碰 Qt ✓）
        if getattr(self, '_window', None) is None:
            text = '独立浮窗只在桌面版可用（当前没有 Qt 窗口）'
            self.push(_protocol.patch_toast(text, 'warning'))
            self.push_log(text, 'warning')
            return
        try:
            from . import float_window
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(f'浮窗不可用：{error}', 'warning'))
            return
        error = float_window.open_float(self)
        if error:
            self.push(_protocol.patch_toast(error, 'warning'))
            self.push_log(error, 'warning')
            return
        self.push(_protocol.patch_toast('已打开独立浮窗（置顶）', 'success'))


    def _on_pi_history(self, payload=None) -> None:
        from . import agent as _agent
        session = _agent.load_session(str((payload or {}).get('id') or ''))
        if session is None:
            self.push(_protocol.patch_toast('会话不存在（可能已删除）', 'warning'))
            return
        self.push({'type': 'pi_history',
                   'session': self._pi_session_payload(session)})
        self._push_pi_queue(str(session.get('id') or ''))


    def _on_pi_merge(self, payload=None) -> None:
        """把另一个会话的**摘要**合并到当前会话（用户要求 ✓）"""
        from . import pi as _pi
        payload = payload or {}
        source = str(payload.get('id') or '')
        target = str(payload.get('into') or '')
        result = _pi.merge_into(source, target)
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                f"合并失败：{result.get('error')}", 'warning'))
            return
        self.push_log(f"[PI] 已把「{result.get('sourceTitle')}」的摘要合并到"
                      f"当前会话（{result.get('chars')} 字）", 'success')
        self.push(_protocol.patch_toast(
            f"已合并摘要（{result.get('chars')} 字）", 'success'))
        self.push({'type': 'pi_history',
                   'session': self._pi_session_payload(result['target'])})
        self._push_pi_sessions()


    def _on_pi_rename(self, payload=None) -> None:
        from . import agent as _agent      # noqa: I001
        payload = payload or {}
        title = str(payload.get('title') or '').strip()
        session = _agent.rename_session(str(payload.get('id') or ''), title)
        if session is None:
            # ★ 以前静默 return：界面上什么都不发生，用户以为改名成功了 ✗
            self.push(_protocol.patch_toast('这个会话不存在（可能已被删除）',
                                            'warning'))
            self._push_pi_sessions()
            return
        # `title` / `name` 已经由 rename_session 落盘（还会同步正在跑的 run ✓）
        self._push_pi_sessions()
        self.push({'type': 'pi_session',
                   'session': self._pi_session_payload(session)})


    def _on_pi_delete(self, payload=None) -> None:
        from . import agent as _agent
        from . import pi_proposal
        session_id = str((payload or {}).get('id') or '')
        _agent.unregister(session_id)
        pi_proposal.cancel_session(session_id, reason='closed')
        self._clear_pi_events(session_id)
        ok = _agent.delete_session(session_id)
        self.push({'type': 'pi_deleted', 'id': session_id, 'ok': ok})
        self._push_pi_sessions()


    def _on_pi_branch(self, payload=None) -> None:
        """从某条消息**分叉**出新会话（原会话不动 ✓）

        对齐老 AI 页的 `ai_branch`，只是补丁类型换成 `pi_*`，
        这样 desk 的 PI 页和 VS Code 面板都会立刻看到新会话。
        """
        from . import agent as _agent
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        branch = _agent.branch_session(session_id,
                                       int(payload.get('index') or 0),
                                       str(payload.get('title') or ''))
        if branch is None:
            self.push(_protocol.patch_toast('分支失败：会话不存在', 'warning'))
            return
        self.push({'type': 'pi_session',
                   'session': self._pi_session_payload(branch)})
        self._push_pi_sessions()
        self.push_log(f"[PI] 已分支：{branch.get('title')}", 'info')


    def _on_pi_regenerate(self, payload=None) -> None:
        """重新生成上一条回答（截到最后的 user 消息再跑 ✓）"""
        from . import agent as _agent
        from . import pi as _pi
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        session = _agent.load_session(session_id)
        if session is None:
            self.push(_protocol.patch_toast('会话不存在', 'warning'))
            return
        session = _agent.truncate_for_regenerate(session)
        _agent.save_session(session)
        self.push({'type': 'pi_history',
                   'session': self._pi_session_payload(session)})
        options = dict(session.get('options') or {})
        options.setdefault('permission', 'full')
        models = _pi.load_models()
        config = _pi.model_config(models, str(options.get('provider') or ''),
                                  str(options.get('model') or ''))
        if not config.get('base'):
            self.push({'type': 'pi_event', 'id': session_id, 'event': 'error',
                       'error': '还没配置模型：点左下「模型」选供应商并填 API Key'})
            return
        budget_reason = self._pi_budget_reason()
        if budget_reason:
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'error', 'budget_blocked': True,
                       'error': f'已超出本月 PI 预算，已拦截付费请求：{budget_reason}'})
            return
        self.push({'type': 'pi_event', 'id': session_id, 'event': 'start',
                   'model': config.get('model') or '', 'options': options})
        run = _agent.start_run(self, session, config, '',
                               reuse_last_user=True, event_type='pi_event')
        _agent.register(run)


    def _on_pi_rewrite(self, payload=None) -> None:
        """改写某条用户消息并重新发送（可选撤销该点之后的文件修改）✓"""
        from . import agent as _agent
        from . import pi as _pi
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        text = str(payload.get('text') or '').strip()
        index = payload.get('index')
        if not text:
            self.push(_protocol.patch_toast('改写内容不能为空', 'warning'))
            return
        session = _agent.load_session(session_id)
        if session is None:
            self.push(_protocol.patch_toast('会话不存在', 'warning'))
            return
        if payload.get('undo'):
            try:
                undone = _agent.undo_turn(session_id, since_index=index)
            except Exception as error:                           # noqa: BLE001
                undone = None
                self.push_log(f'撤销工具变更失败：{error!r}', 'warning')
            if undone:
                self._push_pi_undo(undone, action='undo')
        rewritten = _agent.rewrite_session(session_id, index, text)
        if rewritten is None:
            self.push(_protocol.patch_toast('改写失败：会话不存在', 'warning'))
            return
        self.push({'type': 'pi_history',
                   'session': self._pi_session_payload(rewritten)})
        self._push_pi_sessions()
        options = dict(rewritten.get('options') or {})
        options.setdefault('permission', 'full')
        models = _pi.load_models()
        config = _pi.model_config(models, str(options.get('provider') or ''),
                                  str(options.get('model') or ''))
        if not config.get('base'):
            self.push({'type': 'pi_event', 'id': session_id, 'event': 'error',
                       'error': '还没配置模型：点左下「模型」选供应商并填 API Key'})
            return
        budget_reason = self._pi_budget_reason()
        if budget_reason:
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'error', 'budget_blocked': True,
                       'error': f'已超出本月 PI 预算，已拦截付费请求：{budget_reason}'})
            return
        self.push({'type': 'pi_event', 'id': session_id, 'event': 'start',
                   'model': config.get('model') or '', 'options': options})
        run = _agent.start_run(self, rewritten, config, '',
                               reuse_last_user=True, event_type='pi_event')
        _agent.register(run)


    def _on_pi_undo(self, payload=None) -> None:
        """按轮撤销 / 重做 PI 工具副作用（基于文件检查点）✓"""
        from . import agent as _agent
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        action = str(payload.get('action') or 'undo').strip().lower()
        if action == 'redo':
            ids = [str(item) for item in (payload.get('checkpoints') or [])
                   if str(item or '').strip()]
            result = _agent.redo_turn(
                session_id, ids,
                root=str(payload.get('root') or self.explorer_root() or ''))
            self._push_pi_undo(result, action='redo')
            return
        result = _agent.undo_turn(
            session_id, index=payload.get('index'),
            since_index=payload.get('since_index'))
        if result is None:
            self.push(_protocol.patch_toast('会话不存在', 'warning'))
            return
        self._push_pi_undo(result, action='undo')


    # ---------------------------------------------- 会话导出 / 导入（跨电脑搬）
    def _on_pi_export_session(self, payload=None) -> None:
        """**单个会话 → 单个文件**（payload: `{id, path?}`）"""
        from . import agent as _agent
        payload = payload or {}
        session_id = str(payload.get('id') or '').strip()
        if not session_id:
            self.push(_protocol.patch_toast('先在标签页打开一个会话，再导出',
                                            'warning'))
            return
        session = _agent.load_session(session_id)
        if session is None:
            self.push(_protocol.patch_toast(f'会话不存在：{session_id}',
                                            'warning'))
            return
        target = str(payload.get('path') or '').strip()
        if not target:
            target = self.choose_save_file(
                '导出 PI 会话（单个文件）',
                _agent.export_file_name(session))
            if not target:
                return                      # 用户取消 ✓
        result = _agent.export_session_to_file(session_id, target)
        if not result.get('ok'):
            text = f"导出失败：{result.get('error')}"
            self.push(_protocol.patch_toast(text, 'warning'))
            self.push_log(text, 'warning')
            return
        text = (f"已导出会话「{result.get('title') or session_id}」"
                f"（{result.get('count')} 条消息）→ {result.get('path')}")
        self.push_log(text, 'success')
        self.push(_protocol.patch_toast(
            f"已导出会话 → {result.get('path')}", 'success'))
        self.push({'type': 'pi_exported', **result})

    def _on_pi_export_all(self, payload=None) -> None:
        """**全部会话 → 一个目录**（payload: `{path?, ids?}`）

        `ids` 给了就只导这些 → 前端可以按「当前目录的会话 / 全部会话」两种
        口径调同一个命令 ✓
        """
        from . import agent as _agent
        payload = payload or {}
        ids = payload.get('ids')
        only_dir = str(payload.get('dir') or '').strip()
        if only_dir and ids is None:
            # 「保存资源管理器下（当前目录）的所有会话」= 按 cwd 过滤 ✓
            want = os.path.normcase(os.path.abspath(only_dir))
            ids = []
            for row in _agent.list_sessions():
                cwd = str(row.get('cwd') or '').strip()
                if cwd and os.path.normcase(os.path.abspath(cwd)) == want:
                    ids.append(str(row.get('id') or ''))
        target = str(payload.get('path') or '').strip()
        picked = ''
        if not target:
            picked = self.choose_directory('导出全部会话到哪个文件夹')
            target = picked
        if not target:
            # 没选 / 没有系统框 → 落到默认导出目录（不用手输路径，也不至于失败 ✓）
            import time as _time
            target = os.path.join(
                os.path.expanduser('~'), '.minibt', 'exports',
                'pi_sessions_' + _time.strftime('%Y%m%d_%H%M%S'))
        result = _agent.export_sessions_to_dir(
            target, ids=list(ids) if isinstance(ids, (list, tuple)) else ids)
        if not result.get('ok'):
            text = f"导出失败：{result.get('error')}"
            self.push(_protocol.patch_toast(text, 'warning'))
            self.push_log(text, 'warning')
            return
        count = int(result.get('count') or 0)
        if not count:
            text = f"没有可导出的会话（目录：{result.get('path')}）"
            self.push(_protocol.patch_toast(text, 'warning'))
            self.push_log(text, 'warning')
        else:
            text = f"已导出 {count} 个会话 → {result.get('path')}"
            self.push_log(text, 'success')
            self.push(_protocol.patch_toast(text, 'success'))
        self.push({'type': 'pi_exported', 'all': True,
                   'count': count, 'path': result.get('path'),
                   'errors': result.get('errors') or []})

    def _on_pi_import_session(self, payload=None) -> None:
        """**单个文件 → 会话库**（payload: `{path?, overwrite?}`）"""
        from . import agent as _agent
        payload = payload or {}
        source = str(payload.get('path') or '').strip()
        if not source:
            source = self.choose_file('导入 PI 会话（选择会话文件）')
            if not source:
                return
        result = _agent.import_session_file(
            source, overwrite=payload.get('overwrite'))
        self._pi_import_report(result, one=True)

    def _on_pi_import_dir(self, payload=None) -> None:
        """**一个目录 → 会话库**（payload: `{path?, overwrite?}`）"""
        from . import agent as _agent
        payload = payload or {}
        source = str(payload.get('path') or '').strip()
        if not source:
            source = self.choose_directory('导入 PI 会话（选择放会话文件的文件夹）')
            if not source:
                return
        result = _agent.import_sessions_from_dir(
            source, overwrite=payload.get('overwrite'))
        self._pi_import_report(result, one=False)

    def _pi_import_report(self, result: dict[str, Any],
                          one: bool = False) -> None:
        """导入结果 → 提示 + 日志 + 刷新列表 ✓"""
        result = result if isinstance(result, dict) else {}
        if not result.get('ok'):
            text = f"导入失败：{result.get('error')}"
            self.push(_protocol.patch_toast(text, 'warning'))
            self.push_log(text, 'warning')
            self._push_pi_sessions()
            return
        if one:
            status = str(result.get('status') or '')
            title = str(result.get('title') or result.get('id') or '')
            if status == 'skipped':
                text = f"跳过：本地已有「{title}」（同 id，本地那份更新）"
                self.push(_protocol.patch_toast(text, 'info'))
            elif status == 'overwritten':
                text = f"已覆盖导入：「{title}」"
                self.push(_protocol.patch_toast(text, 'success'))
            else:
                text = f"已导入会话：「{title}」（{result.get('count')} 条消息）"
                self.push(_protocol.patch_toast(text, 'success'))
            self.push_log(text, 'info' if status == 'skipped' else 'success')
        else:
            count = int(result.get('count') or 0)
            skipped = len(result.get('skipped') or [])
            errors = len(result.get('errors') or [])
            text = f"已导入 {count} 个会话"
            if skipped:
                text += f"（跳过 {skipped} 个：本地已有同 id）"
            if errors:
                text += f"（{errors} 个文件读不了）"
            level = 'success' if count else 'info'
            self.push(_protocol.patch_toast(text, level))
            self.push_log(text + f" · 来自 {result.get('path')}", level)
        # ★ 导入完必须刷新列表（否则界面看不出变化 ✓）
        self.push({'type': 'pi_imported_local', **{
            key: result.get(key) for key in
            ('count', 'path', 'status', 'id', 'title') if key in result}})
        self._push_pi_sessions()


    def _on_pi_import(self, payload=None) -> None:
        """导入 `~/.pi/agent/sessions/**.jsonl`（pi 的会话格式 ✓）"""
        from . import pi as _pi
        result = _pi.import_pi_sessions()
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                str(result.get('error') or '导入失败'), 'warning'))
        else:
            count = int(result.get('count') or 0)
            if count:
                self.push_log(f"[PI] 已导入 {count} 个 pi 会话", 'success')
                self.push(_protocol.patch_toast(
                    f"已导入 {count} 个 pi 会话", 'success'))
            else:
                # ★ 0 个也要说话：以前弹「已导入 0 个」，看着像没反应 ✗
                text = ('pi 默认路径里没有新的会话'
                        '（已导入过的会按 piPath 自动跳过）')
                self.push_log(text, 'info')
                self.push(_protocol.patch_toast(text, 'info'))
        self.push({'type': 'pi_imported', **result})
        self._push_pi_sessions()


    def _on_pi_models(self, payload=None) -> None:
        self.push({'type': 'pi_models', **self._pi_models_data()})


    def _on_pi_models_save(self, payload=None) -> None:
        """保存 models.json（供应商 / Key / 模型 / 当前选择 ✓）"""
        from . import pi as _pi
        data = (payload or {}).get('models')
        if not isinstance(data, dict):
            self.push(_protocol.patch_toast('模型配置格式不对', 'warning'))
            return
        ok = _pi.save_models(data)
        if not ok:
            self.push(_protocol.patch_toast('保存失败（检查文件权限）', 'error'))
        else:
            self.push_log('[PI] 模型配置已保存', 'success')
        self.push({'type': 'pi_models', 'ok': ok, **self._pi_models_data()})


    def _on_pi_skills(self, payload=None) -> None:
        from . import pi as _pi
        self.push({'type': 'pi_skills', 'items': _pi.list_skills(),
                   'dir': _pi.SKILLS_DIR})


    def _on_pi_skills_search(self, payload=None) -> None:
        """技能搜索（skills.sh + GitHub 兜底）→ **后台线程** ✓

        ★ 用户 2026-12-08：「搜索技能时界面是卡着的」—— 以前这里在主线程里
        直接跑 `search_skills()`（两次网络请求，几秒到几十秒）→ 整个 desk
        冻住，连转圈都不动 ✗。现在：先回一个 `pi_skills_searching`（前端弹
        **进度条 + 已等待秒数** 的遮罩），算完再推结果补丁、前端关遮罩 ✓
        """
        from . import pi as _pi
        payload = payload or {}
        query = str(payload.get('query') or '')
        started = time.monotonic()
        # ① 立刻告诉前端"开始搜了"（前端据此弹遮罩；也让别的客户端同步 ✓）
        self.push({'type': 'pi_skills_searching', 'query': query})

        def work() -> None:
            try:
                result = _pi.search_skills(query)
            except Exception as error:                           # noqa: BLE001
                result = {'ok': False, 'items': [],
                          'error': f'{type(error).__name__}: {error}'}
            cost = time.monotonic() - started
            self.push({'type': 'pi_skills_search', **result,
                       'query': query,
                       'elapsed': round(cost, 2)})
            count = len(result.get('items') or [])
            if result.get('ok', True):
                self.push_log(
                    f'[PI] 技能搜索「{query}」：{count} 个结果'
                    f'（{cost:.1f}s）', 'info')
            else:
                self.push_log(
                    f'[PI] 技能搜索失败（{cost:.1f}s）：{result.get("error")}',
                    'warning')

        # 测试 / 脚本：同步跑（不用等线程，结果立刻可断言 ✓）
        if getattr(self, '_pi_skills_sync', False):
            work()
            return
        threading.Thread(target=work, name='pi-skills-search',
                         daemon=True).start()


    def _on_pi_skills_install(self, payload=None) -> None:
        from . import pi as _pi
        payload = payload or {}
        path = str(payload.get('path') or '')
        if path:
            result = _pi.install_local_skill(path)
        else:
            result = _pi.install_skill(str(payload.get('package') or ''))
        if result.get('ok'):
            self.push_log(f"[PI] 已安装技能：{result.get('installed')}", 'success')
            self.push(_protocol.patch_toast(
                f"已安装 {len(result.get('installed') or [])} 个技能", 'success'))
        else:
            self.push(_protocol.patch_toast(
                f"安装失败：{result.get('error')}", 'warning'))
        self.push({'type': 'pi_skills', **result,
                   'items': _pi.list_skills(), 'dir': _pi.SKILLS_DIR})


    def _on_pi_skills_toggle(self, payload=None) -> None:
        from . import pi as _pi
        payload = payload or {}
        rows = _pi.set_skill_enabled(str(payload.get('name') or ''),
                                     bool(payload.get('enabled')))
        self.push({'type': 'pi_skills', 'items': rows,
                   'dir': _pi.SKILLS_DIR})


    def _on_pi_skills_remove(self, payload=None) -> None:
        from . import pi as _pi
        payload = payload or {}
        ok = _pi.remove_skill(str(payload.get('folder') or ''))
        self.push({'type': 'pi_skills', 'items': _pi.list_skills(),
                   'dir': _pi.SKILLS_DIR, 'ok': ok})


    def _on_pi_queue_op(self, payload=None) -> None:
        """排队消息操作：编辑 / 删除 / 清空 / 换发送方式 / 立即发送 ✓"""
        from . import agent as _agent
        payload = payload or {}
        sid = str(payload.get('id') or '')
        if not sid:
            return
        action = str(payload.get('action') or '').strip().lower()
        queue = getattr(self, '_pi_queue', None)
        if not isinstance(queue, dict):
            queue = self._pi_queue = {}
        rows = queue.get(sid)
        if not isinstance(rows, list):
            rows = []
        try:
            index = int(payload.get('index'))
        except (TypeError, ValueError):
            index = -1
        changed = False
        now = False
        if action == 'clear':
            if rows:
                queue.pop(sid, None)
                changed = True
        elif action in ('remove', 'edit', 'mode', 'now'):
            if 0 <= index < len(rows):
                if action == 'remove':
                    rows.pop(index)
                    if not rows:
                        queue.pop(sid, None)
                    changed = True
                elif action == 'edit':
                    item = rows[index]
                    if isinstance(item, dict):
                        item['text'] = str(payload.get('text') or '')
                        changed = True
                else:
                    mode = ('now' if action == 'now'
                            else str(payload.get('mode') or 'queue')
                            .strip().lower())
                    if mode not in ('queue', 'now', 'append'):
                        mode = 'queue'
                    item = rows[index]
                    if isinstance(item, dict):
                        item = {**item, 'send_mode': mode}
                    else:
                        item = {'send_mode': mode}
                    if mode == 'now':
                        rows.pop(index)
                        rows.insert(0, item)
                        now = True
                    else:
                        rows[index] = item
                    changed = True
        if changed:
            self._push_pi_queue(sid)
        if now:
            try:
                if _agent.RUNS.get(sid) is not None:
                    _agent.cancel(sid)
            except Exception:                                    # noqa: BLE001
                ...
            if _agent.RUNS.get(sid) is None:
                self.flush_pi_queue(sid)


    def _on_pi_send(self, payload=None) -> None:
        """发消息：模型 / 强度 / 权限 / 压缩 / 技能 全部按会话保存 ✓"""
        from . import agent as _agent
        from . import pi as _pi
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        text = str(payload.get('text') or '').strip()
        # ★ 附件（图片 / 文本）：只有附件、没有文字也要能发 ✓
        # ★ 大图走 `pi_attach_chunk` 分片上传 → 这里只带 `upload_id`，
        #   要把字节从 `_pi_attachments` 取回来（用户 2026-12-23）✓
        raw_attachments = list(payload.get('attachments') or [])
        cache = getattr(self, '_pi_attachments', None)
        if isinstance(cache, dict) and raw_attachments:
            resolved: list[Any] = []
            for item in raw_attachments:
                upload_id = (str(item.get('upload_id') or '')
                             if isinstance(item, dict) else '')
                cached = cache.get(upload_id) if upload_id else None
                if (isinstance(cached, dict) and cached.get('data')
                        and isinstance(item, dict)
                        and not item.get('data')):
                    item = {**item, 'data': cached['data'],
                            'name': cached.get('name')
                            or item.get('name') or 'attachment',
                            'mime': cached.get('mime')
                            or item.get('mime') or '',
                            'kind': cached.get('kind')
                            or item.get('kind') or ''}
                resolved.append(item)
            raw_attachments = resolved
        attachments = _agent.sanitize_attachments(raw_attachments)
        if not attachments:
            attachments = []
        if not text and not attachments:
            return
        if not text:
            text = '（请看附件）'
        refs = [str(item) for item in (payload.get('refs') or [])
                if str(item or '').strip()]
        # ★ 正在压缩上下文 → **先排队**（压缩线程会把旧快照写回会话文件，
        #   这会儿插进去的消息会被覆盖 ✗ 用户 2026-12-19）
        if session_id and self._pi_compress_state().get(session_id) == 'running':
            queue = getattr(self, '_pi_queue', None)
            if queue is None:
                queue = self._pi_queue = {}
            queue.setdefault(session_id, []).append(payload)
            self.push({'type': 'pi_event', 'id': session_id, 'event': 'queued',
                       'text': '正在压缩上下文：已排队，压完就发 ✓'})
            self._push_pi_queue(session_id)
            return
        session = _agent.load_session(session_id)
        if session is None:
            # ★ 用户 2026-11-08：**先把对话建好再问模型** —— 会话标题直接用
            #   首句话（以前默认「新会话」，左边列表看不出是哪个对话 ✗），
            #   并立刻刷新会话列表（以前要等下一轮才出现 ✓）
            session = _agent.create_session(
                str(payload.get('cwd') or self.explorer_root() or ''),
                title=str(payload.get('title') or text)[:40])
            session_id = session['id']
            self.push({'type': 'pi_session',
                       'session': self._pi_session_payload(session)})
            self._push_pi_sessions()
        options = dict(session.get('options') or {})
        # ★ 默认「完全访问（FullAccess）」：和 pi-agent-studio 的
        #   `permission.mode = FullAccess` 一致 —— 所有工具放行、**从不询问** ✓
        options.setdefault('permission', 'full')
        for key in ('model', 'provider', 'effort', 'permission', 'compress',
                    'compress_at'):
            if payload.get(key) is not None:
                options[key] = payload.get(key)
        if 'compress_at' in options:
            _clamped = _clamp_compress_at(options.get('compress_at'))
            if _clamped is None:
                options.pop('compress_at', None)
            else:
                options['compress_at'] = _clamped
        skills_on = payload.get('skills')
        if skills_on is False:
            options['skillsPrompt'] = ''
        elif skills_on is True or 'skillsPrompt' not in options:
            options['skillsPrompt'] = _pi.skill_prompt()
        session['options'] = options
        _agent.save_session(session)

        models = _pi.load_models()
        config = _pi.model_config(models,
                                  str(options.get('provider') or ''),
                                  str(options.get('model') or ''))
        if not config.get('base'):
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'error',
                       'error': '还没配置模型：点左下「模型」→ 选供应商并填 API Key'})
            return
        if not config.get('key') and not re.search(
                r'(127\.0\.0\.1|localhost)', str(config.get('base') or '')):
            self.push({'type': 'pi_event', 'id': session_id, 'event': 'error',
                       'error': '这个供应商还没填 API Key（点左下「模型」配置）'})
            return
        budget_reason = self._pi_budget_reason()
        if budget_reason:
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'error', 'budget_blocked': True,
                       'error': f'已超出本月 PI 预算，已拦截付费请求：{budget_reason}'})
            return
        # ★ 上一次还在跑 → **排队**（以前直接再起一个线程，两条流抢同一个
        #   会话文件 → 中间那条消息看起来「插不进去」，执行完才出现 ✗）
        active = _agent.RUNS.get(session_id)
        send_mode = str(payload.get('send_mode') or '').strip().lower()
        if active is not None:
            append = getattr(active, 'append_user', None)
            queue = getattr(self, '_pi_queue', None)
            if queue is None:
                queue = self._pi_queue = {}
            if send_mode == 'now':
                # ★ 立即发送（用户 2026-12-23）：先取消当前任务，
                #   **插到队首**（不进队尾排队 —— 当前任务一停就发它 ✓）
                _agent.cancel(session_id)
                queue.setdefault(session_id, []).insert(0, payload)
                self.push({'type': 'pi_event', 'id': session_id,
                           'event': 'queued',
                           'text': '正在停止当前任务，随后立即发送…'})
                self._push_pi_queue(session_id)
                return
            if send_mode == 'queue':
                # 排队发送：排**队尾**（上一个问题处理完再到它 ✓）
                queue.setdefault(session_id, []).append(payload)
                self.push({'type': 'pi_event', 'id': session_id,
                           'event': 'queued',
                           'text': '正在执行：已排队，本轮结束后自动发送 ✓'})
                self._push_pi_queue(session_id)
                return
            # 空 / append：优先并入当前任务（带附件只支持排队）
            if (not attachments and callable(append) and append(text)):
                self.push({
                    'type': 'pi_event', 'id': session_id,
                    'event': 'appended',
                    'text': ('已追加：并入了当前任务，本轮回答 / 下一步就会看到 ✓'
                             if send_mode == 'append'
                             else '已追加：本轮的下一步就会看到这句 ✓'),
                })
                return
            # ★ 追加发送没接上（带附件 / 不支持）→ 放**队首**（优先于排队）✓
            queue.setdefault(session_id, []).insert(0, payload)
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'queued',
                       'text': '正在执行：已排队（优先），本轮结束后自动发送 ✓'})
            self._push_pi_queue(session_id)
            return
        # ★ 把 PI 助手设置里的工具事件上限带进后端运行（前端显示 / 传输一致）✓
        try:
            from . import user_prefs as _prefs
            prefs = _prefs.settings()
            config = dict(config)
            if prefs.get('pi_tool_args_max_chars') is not None:
                config['eventArgsLimit'] = int(float(
                    prefs.get('pi_tool_args_max_chars') or 12000))
            if prefs.get('pi_tool_result_max_chars') is not None:
                config['eventTextLimit'] = int(float(
                    prefs.get('pi_tool_result_max_chars') or 200000))
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 先推 start，再启动后台线程：否则线程可能先推 user/delta/done，
        #   start 晚到会把前端重新置成「交互中」→ 输入框卡住 ✗
        self.push({'type': 'pi_event', 'id': session_id, 'event': 'start',
                   'model': config.get('model') or '',
                   'options': options})
        run = _agent.start_run(self, session, config, text, refs=refs,
                               attachments=attachments,
                               event_type='pi_event')
        _agent.register(run)


    def _on_pi_usage(self, payload=None) -> None:
        """PI 用量统计 / 预算设置（D2）✓"""
        from . import pi_usage as _usage
        data = payload if isinstance(payload, dict) else {}
        action = str(data.get('action') or 'summary').strip().lower()
        if action == 'set_budget':
            result = _usage.set_budget(
                cost=data.get('cost'), tokens=data.get('tokens'))
            session_id = str(data.get('id') or data.get('session_id') or '')
            result.setdefault('summary', _usage.summary(
                period=str(data.get('period') or 'month'),
                session_id=session_id))
            self.push({'type': 'pi_usage', 'action': 'set_budget',
                       'id': session_id, **result})
            if result.get('ok'):
                budget = result.get('budget') or {}
                self.push(_protocol.patch_toast(
                    '已保存 PI 月度预算（费用上限 $'
                    f"{float(budget.get('cost_limit') or 0):.2f} / token "
                    f"{int(budget.get('token_limit') or 0)}）", 'success'))
            else:
                self.push(_protocol.patch_toast(
                    str(result.get('error') or '保存预算失败'), 'warning'))
            return
        if action == 'clear':
            result = _usage.clear_usage(all_time=bool(data.get('all_time', True)))
            self.push({'type': 'pi_usage', 'action': 'clear',
                       'id': str(data.get('id') or ''), **result,
                       'summary': _usage.summary(period='month')})
            self.push(_protocol.patch_toast('已清空 PI 用量统计', 'info'))
            return
        session_id = str(data.get('id') or data.get('session_id') or '')
        result = _usage.summary(
            period=str(data.get('period') or 'month'),
            session_id=session_id,
            run_id=str(data.get('run_id') or ''))
        result['recent'] = _usage.recent(10)
        self.push({'type': 'pi_usage', 'action': 'summary',
                   'id': session_id, **result})


    def _on_pi_context(self, payload=None) -> None:
        """PI 上下文治理（D3）：落盘输出 / 压缩检查点 ✓"""
        from . import pi_context as _context
        from . import pi as _pi
        data = payload if isinstance(payload, dict) else {}
        action = str(data.get('action') or '').strip().lower()
        if action == 'output_get':
            result = _context.read_output(
                str(data.get('path') or ''),
                limit=int(data.get('limit') or 200000))
            self.push({'type': 'pi_context', 'action': 'output_get',
                       **result})
            return
        if action == 'output_list':
            self.push({'type': 'pi_context', 'action': 'output_list',
                       'items': _context.list_outputs(
                           str(data.get('id') or data.get('session_id') or ''),
                           int(data.get('limit') or 50))})
            return
        if action == 'compression_list':
            self.push({'type': 'pi_context', 'action': 'compression_list',
                       'session_id': str(data.get('id') or
                                         data.get('session_id') or ''),
                       'items': _context.list_compressions(
                           str(data.get('id') or data.get('session_id') or ''),
                           int(data.get('limit') or 30))})
            return
        if action == 'compression_get':
            record = _context.get_compression(str(data.get('id') or ''))
            self.push({'type': 'pi_context', 'action': 'compression_get',
                       'ok': bool(record), 'item': record or None})
            return
        if action == 'compression_restore':
            from . import agent as _agent
            record = _context.get_compression(str(data.get('id') or ''))
            if not record:
                self.push({'type': 'pi_context',
                           'action': 'compression_restore',
                           'ok': False, 'error': '压缩检查点不存在'})
                self.push(_protocol.patch_toast('压缩检查点不存在', 'warning'))
                return
            sid = str(record.get('session') or '')
            session = _agent.load_session(sid)
            before = record.get('before') or []
            if session is None or not isinstance(before, list) or not before:
                self.push({'type': 'pi_context',
                           'action': 'compression_restore',
                           'ok': False, 'error': '没有可恢复的压缩前快照'})
                self.push(_protocol.patch_toast('没有可恢复的压缩前快照',
                                                'warning'))
                return
            session['messages'] = list(before)
            _agent.save_session(session)
            self.push({'type': 'pi_history',
                       'session': self._pi_session_payload(session)})
            self.push({'type': 'pi_context',
                       'action': 'compression_restore', 'ok': True,
                       'session_id': sid,
                       'compression_id': str(record.get('id') or '')})
            self.push(_protocol.patch_toast('已恢复到压缩前对话', 'success'))
            return
        self.push({'type': 'pi_context', 'action': action,
                   'ok': False, 'error': f'未知 action：{action}'})


    def _on_pi_probe_window(self, payload=None) -> None:
        """问供应商「模型的真实上下文窗口」→ 写进 `modelWindows` ✓

        （用户 2026-11：右上角上下文进度最好是**模型的正确上下文**，
        不要靠字数估。手点一下「探测窗口」就来真的 ✓）
        """
        from . import pi as _pi
        provider = str((payload or {}).get('provider') or '')

        def worker() -> None:
            models = _pi.load_models()
            found = _pi.probe_windows(models, provider)
            active = _pi.active_model(models)
            window = _pi.model_window(models, str(active.get('model') or ''))
            self.push({'type': 'pi_models',
                       'windows': found,
                       'window': window,
                       **self._pi_models_data()})
            if found:
                self.push(_protocol.patch_toast(
                    f'已探测到 {len(found)} 个模型的上下文窗口', 'success'))
            else:
                self.push(_protocol.patch_toast(
                    '这个供应商没有回窗口信息 —— 可在「模型 → 高级」里手填',
                    'warning'))

        threading.Thread(target=worker, name='pi-probe-window',
                         daemon=True).start()


    def _pi_auto_probe_window(self, model: str = '', session_id: str = '',
                              force: bool = False) -> bool:
        """模型的上下文窗口还是**内置表猜的** → 后台问一次供应商 `/models` ✓

        ★ 用户 2026-12-25：deepseek-flash 真值 1M，界面却挂着 128k（94%）——
          以前只能手点「探测模型真实窗口」，不点就永远是表里的旧值 ✗
          现在对齐 pi CLI 的 `(auto)`：自动探一次；问到就推一条 `pi_event`
          把右上角进度改成真值（**不是** `pi_session`，不会打断流式输出 ✓）
        """
        from . import agent as _agent
        from . import pi as _pi

        sid = str(session_id or '')

        def on_update(window: int, found: dict) -> None:
            try:
                self.push({'type': 'pi_models', 'windows': found,
                           'window': window, **self._pi_models_data()})
            except Exception:                                    # noqa: BLE001
                ...
            if not sid:
                return
            try:
                session = _agent.load_session(sid)
                if session is None:
                    return
                payload = self._pi_session_payload(session)
            except Exception:                                    # noqa: BLE001
                return
            self.push({'type': 'pi_event', 'id': sid, 'event': 'usage',
                       'usage': payload.get('usage') or {}, 'round': None,
                       'context': int(payload.get('context') or 0),
                       'window': int(payload.get('window') or 0),
                       'percent': float(payload.get('percent') or 0.0),
                       'source': str(payload.get('contextSource')
                                     or 'estimate')})

        try:
            models = _pi.load_models()
            active = _pi.active_model(models)
            return bool(_pi.ensure_window(
                models, str(model or active.get('model') or ''),
                str(active.get('provider') or ''), on_update, force=force))
        except Exception:                                        # noqa: BLE001
            return False


    def _on_pi_option(self, payload=None) -> None:
        """只存**会话选项**（模型 / 强度 / 权限 / 自动压缩）—— 不用等下一句话 ✓

        以前「压缩：开」这类开关只在前端内存里，得**发了下一句话**才随 payload
        落盘；切个会话 / 重启就丢 ✗。这里立刻写进会话，并推一条轻量补丁
        （**不是** `pi_session`：那会让前端整页 rebind，正在流式输出时会打断 ✗）
        """
        from . import agent as _agent
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        session = _agent.load_session(session_id)
        if session is None:
            return
        options = dict(session.get('options') or {})
        options.setdefault('permission', 'full')
        patch = payload.get('options')
        if isinstance(patch, dict):
            for key in ('model', 'provider', 'effort', 'permission',
                        'compress', 'compress_at'):
                if patch.get(key) is not None:
                    options[key] = patch[key]
            if 'compress_at' in options:
                _clamped = _clamp_compress_at(options.get('compress_at'))
                if _clamped is None:
                    options.pop('compress_at', None)
                else:
                    options['compress_at'] = _clamped
        session['options'] = options
        _agent.save_session(session)
        self.push({'type': 'pi_options', 'id': session_id,
                   'options': options})
        self._push_pi_sessions()


    def _on_pi_compress(self, payload=None) -> None:
        """**主动压缩**当前会话的上下文（输入框 `/compress` 命令 ✓）

        以前只有「压缩：开」这个自动开关（到 60% 才会动），用户想手动压一次
        没有入口。这里复用 `agent.compress_session()`：后台线程跑（要调模型
        写摘要），完了推 `pi_session` + 一条 `compressed` 事件 ✓
        """
        from . import agent as _agent
        from . import pi as _pi
        session_id = str((payload or {}).get('id') or '')
        session = _agent.load_session(session_id)
        if session is None:
            self.push({'type': 'pi_event', 'id': session_id, 'event': 'error',
                       'error': '会话不存在（可能已删除）'})
            return
        state = self._pi_compress_state()
        if state.get(session_id) == 'running':
            # ★ 已经在压了 → 别起第二个线程（同一份会话并发压缩会互相覆盖 ✗）
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'queued',
                       'text': '正在压缩上下文…（马上就好）'})
            return
        options = dict(session.get('options') or {})
        config = _pi.model_config(_pi.load_models(),
                                  str(options.get('provider') or ''),
                                  str(options.get('model') or ''))
        budget_reason = self._pi_budget_reason()
        if budget_reason:
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'error', 'budget_blocked': True,
                       'error': f'已超出本月 PI 预算，已拦截压缩请求：{budget_reason}'})
            return
        if _agent.RUNS.get(session_id) is not None:
            # ★ 这一轮还在跑 → 记下来，本轮结束时 `flush_pi_queue()` 自动补压 ✓
            #   （用户 2026-12-19：以前只提示「跑完再点一次」，那次点击被丢掉 ✗）
            state[session_id] = 'queued'
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'queued',
                       'text': '正在执行：压缩已排队，本轮跑完会自动压缩 ✓'})
            return
        state[session_id] = 'running'
        # `then_flush=True`：万一压缩期间有消息排队，压完自动发出去 ✓
        # `manual=True`：用户自己点的 → 压完给桌面提醒 ✓
        self._pi_compress_run(session_id, session, config,
                              then_flush=True, manual=True)


    def _on_pi_stop(self, payload=None) -> None:
        from . import agent as _agent
        from . import pi_proposal
        session_id = str((payload or {}).get('id') or '')
        ok = _agent.cancel(session_id)
        pi_proposal.cancel_session(session_id, reason='cancelled')
        self.push({'type': 'pi_event', 'id': session_id,
                   'event': 'stopped', 'ok': ok})


    def _on_pi_proposal_resolve(self, payload=None) -> None:
        """Cline 式修改前预览：接受 / 拒绝（接受可带逐块编辑后的最终文本）✓"""
        from . import pi_proposal
        data = payload if isinstance(payload, dict) else {}
        proposal_id = str(data.get('proposal_id') or data.get('proposal') or '')
        accept = data.get('accept') is True
        text = data.get('text')
        ok = pi_proposal.resolve(
            proposal_id, accept, text if accept else None,
            reason='rejected' if not accept else '')
        if not ok:
            self.push(_protocol.patch_toast('修改预览已失效（已处理或会话已停止）',
                                            'warning'))

    def _pi_compress_run(self, session_id: str, session: dict[str, Any],
                         config: dict[str, Any],
                         then_flush: bool = False,
                         manual: bool = False) -> None:
        """真的开压缩（后台线程）；`then_flush` = 压完（含失败）把排队消息发出去 ✓

        `manual` = 用户自己点的「立即压缩」（/ 本轮里排队补压）→ 压完弹桌面提醒 ✓
                   （到 60% 自己压的自动压缩 **不弹**：本轮 `done` 已经提醒过 ✓）
        """
        from . import agent as _agent
        self.push({'type': 'pi_event', 'id': session_id,
                   'event': 'appended', 'text': '正在压缩更早的对话…'})

        def worker() -> None:
            try:
                result = _agent.compress_session(session, config)
            except Exception as error:                           # noqa: BLE001
                result = {'ok': False, 'error': f'压缩失败：{error!r}'}
            if not result.get('ok'):
                self.push({'type': 'pi_event', 'id': session_id,
                           'event': 'error', 'retry': True,
                           'error': str(result.get('error') or '压缩失败')})
                return
            fresh = _agent.load_session(session_id) or result['session']
            payload = self._pi_session_payload(fresh)
            # ★ 压缩**之后**的上下文占比：`compress_session()` 已经把
            #   `usage.context_real` 写 0（旧真值作废）→ payload 里那份 report
            #   就是按剩下的消息重算的 → 右上角进度条立刻回到小数字 ✓
            #   ★ 直接用 payload 里这一份（同一个 overhead / window）→
            #     `pi_session` 和下面的 `usage` 事件**数字完全一致**，
            #     不会再「先 16% 再 2.7%」跳一下 ✗（测试抓到的）
            report = {'context': int(payload.get('context') or 0),
                      'window': int(payload.get('window') or 0),
                      'percent': float(payload.get('percent') or 0.0),
                      'source': str(payload.get('contextSource') or 'estimate')}
            chars = len(str(result['session']['messages'][0]
                            .get('content') or ''))
            before = int(result.get('before') or 0)
            after = int(result.get('after') or 0)
            dropped = int(result.get('dropped') or 0)
            # ★ 一句人能看懂的「压完了」（用户 2026-12-19：点「立即压缩」后对话里
            #   一直挂着「命令 正在压缩更早的对话…」→ 看不出压完没有 ✗）
            #   前端拿 `note` 直接把那条占位行改成结果 ✓；桌面提醒也用它 ✓
            bits: list[str] = []
            if before and after:
                bits.append(f'{before} 条消息 → {after} 条'
                            + (f'（合并 {dropped} 条成摘要 · {chars} 字）'
                               if dropped else f'（摘要 {chars} 字）'))
            elif dropped:
                bits.append(f'合并 {dropped} 条消息成摘要 · {chars} 字')
            if report['context']:
                bits.append(f"上下文 {report['context']:,} tokens"
                            f" · {report['percent']:.1f}%")
            note = '压缩完成：' + (' · '.join(bits) if bits
                                   else '更早的对话已合并成摘要')
            # ★ 反馈行带上数字（用户 2026-12-19：没有百分比就看不出压完有没有生效）
            self.push({'type': 'pi_event', 'id': session_id,
                       'event': 'compressed',
                       'note': note,
                       'manual': bool(manual),
                       'chars': chars,
                       'dropped': dropped,
                       'before': before,
                       'after': after,
                       'compression_id': str(
                           result.get('compression_id') or ''),
                       'checkpoint': result.get('checkpoint') or {},
                       'context': report['context'], 'window': report['window'],
                       'percent': report['percent'],
                       'source': report.get('source') or 'estimate'})
            self.push({'type': 'pi_session', 'session': payload})
            self._push_pi_sessions()
            self.push({'type': 'pi_event', 'id': session_id, 'event': 'usage',
                       'usage': fresh.get('usage') or {}, 'round': None,
                       'context': report['context'], 'window': report['window'],
                       'percent': report['percent'],
                       'source': report.get('source') or 'estimate'})

        def runner() -> None:
            try:
                worker()
            finally:
                # ★ 不管压成没成都得收尾：清状态 + 放行排队的消息 ✓
                #   （失败也要放行，不能让用户卡在「压缩中」✓）
                self._pi_compress_state().pop(session_id, None)
                if then_flush:
                    try:
                        self.flush_pi_queue(session_id)
                    except Exception as error:                   # noqa: BLE001
                        self.push_log(f'排队消息发送失败：{error!r}', 'warning')

        threading.Thread(target=runner, daemon=True).start()

    def _record_pi_event(self, event: dict[str, Any]) -> None:
        """把 `pi_event` 记进 `self._pi_events[id]`（带递增 seq，便于轮询增量 ✓）

        ⚠ 这里只是给 VS Code 本机桥做增量轮询的**内存环形缓冲**；不能无限积压：
          * 每个会话最多 `PI_EVENT_KEEP` 条；
          * 单条文本（工具结果 / 用户消息）最多 `PI_EVENT_TEXT_LIMIT` 字符；
          * 会话数最多 `PI_EVENT_MAX_SESSIONS` 个，超出丢最旧的；
          * 删除会话时一起清掉（`_clear_pi_events`）。
          否则长任务 / 多会话时 Python 进程会持续吃内存（用户 2026-12-18 6GB 实测）。
        """
        from collections import deque

        store = getattr(self, '_pi_events', None)
        if not isinstance(store, dict):
            store = self._pi_events = {}
            self._pi_seq = 0
        session_id = str(event.get('id') or '')
        if not session_id:
            return
        self._pi_seq = int(getattr(self, '_pi_seq', 0)) + 1
        bucket = store.get(session_id)
        if bucket is None:
            keep = int(getattr(self, 'PI_EVENT_KEEP', 4000) or 4000)
            limit_sessions = int(getattr(
                self, 'PI_EVENT_MAX_SESSIONS', 24) or 24)
            if len(store) >= limit_sessions:
                # 丢弃最旧（最后一条 seq 最小）的会话缓冲，避免会话多了累积 ✓
                victim = None
                victim_seq = None
                for key, rows in list(store.items()):
                    last_seq = 0
                    try:
                        if rows:
                            last_seq = int(dict(rows[-1]).get('seq') or 0)
                    except Exception:                            # noqa: BLE001
                        last_seq = 0
                    if victim is None or (victim_seq is not None
                                          and last_seq < victim_seq):
                        victim, victim_seq = key, last_seq
                if victim is not None and victim != session_id:
                    store.pop(victim, None)
            bucket = store[session_id] = deque(maxlen=keep)
        row = dict(event)
        text_limit = int(getattr(self, 'PI_EVENT_TEXT_LIMIT', 20000) or 20000)
        for key in ('text', 'error'):
            value = row.get(key)
            if isinstance(value, str) and len(value) > text_limit:
                row[key] = value[:text_limit] + '…'
        row['seq'] = self._pi_seq
        bucket.append(row)
        # ★ 任务结束（done / stopped / error）→ 排一条桌面提醒 ✓
        #   这里可能在 agent 线程 → 只**排队**，主线程 `flush_outbox` 再弹 ✓
        try:
            self._queue_task_notice(row)
        except Exception:                                     # noqa: BLE001
            ...

    def flush_pi_queue(self, session_id: str = '') -> None:
        """上一轮跑完了 → 把排队的第一条发出去，其余留到下次 ✓"""
        from . import agent as _agent
        from . import pi as _pi
        key = str(session_id or '')
        state = self._pi_compress_state()
        if key and state.get(key) == 'queued':
            # ★ 本轮跑完 + 用户这轮里点过「压缩」→ **先压再发** ✓
            #   （先发的话，那条排队消息还是带着满上下文发出去的 ✗）
            session = _agent.load_session(key)
            if session is not None:
                state[key] = 'running'
                options = dict(session.get('options') or {})
                config = _pi.model_config(
                    _pi.load_models(),
                    str(options.get('provider') or ''),
                    str(options.get('model') or ''))
                # ★ 这个 `queued` 只可能是用户点「立即压缩」时本轮还在跑
                #   （`_on_pi_compress`）→ 也算**手动**，压完要提醒 ✓
                self._pi_compress_run(key, session, config,
                                      then_flush=True, manual=True)
                return
            state.pop(key, None)
        queue = getattr(self, '_pi_queue', None) or {}
        rows = queue.pop(key, []) if key else []
        if not rows:
            return
        first, rest = rows[0], rows[1:]
        if rest:
            queue[key] = rest           # ★ 不能把多条排队消息一次丢掉 ✗
        # ★ 先把新的队列状态推给前端（「排队中」那一条消失 / 剩下的继续显示 ✓）
        self._push_pi_queue(key)
        try:
            self._on_pi_send(first)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'排队消息发送失败：{error!r}', 'warning')


    def _queue_task_notice(self, event: dict[str, Any]) -> None:
        """PI 任务结束 → 排进桌面提醒队列（线程安全：只 append ✓）

        用户 2026-12-18：desk 最小化 / 用户在别的软件里 → **桌面右上角**提醒
        + **任务栏闪烁**（参考 Zed）；desk 在前台时由前端应用内提醒负责 ✓
        """
        from . import notify as _notify
        payload = _notify.task_notice_payload(event)
        if payload is None:
            return
        session_id = str(payload.get('id') or '')
        # 同一会话 4 秒内只提醒一次（`stopped` + `done{cancelled}` 会挨着来 ✓）
        now = time.time()
        last = getattr(self, '_task_notice_at', None)
        if not isinstance(last, dict):
            last = self._task_notice_at = {}
        key = f"{session_id}|{payload.get('level')}"
        if now - float(last.get(key) or 0.0) < 4.0:
            return
        last[key] = now
        # 会话标题 / 工作目录（Zed 那条标题就是会话名 ✓）
        try:
            from . import agent as _agent
            session = _agent.load_session(session_id) or {}
            title = str(session.get('title') or '').strip()
            if title:
                payload['title'] = title
            cwd = str(session.get('cwd') or '').strip()
            payload['subtitle'] = _notify_subtitle(
                _notify, cwd, str(payload.get('status') or ''))
        except Exception:                                     # noqa: BLE001
            ...
        queue = getattr(self, '_task_notices', None)
        if queue is None:
            queue = self._task_notices = []
        queue.append(payload)

    def _pi_sessions_payload(self, directory: str = '') -> dict[str, Any]:
        """PI 会话列表的**唯一数据源**（推给界面 / `desk_pi{sessions}` 共用 ✓）

        ★ 抽出来是为了 VS Code 扩展和 desk 的 PI 页看到**同一份列表**
        （同样的置顶、同样的目录、同样的排序）—— 以前扩展自己读会话文件，
        于是两边个数 / 顺序 / 置顶都不一致（用户 2026-11-12 截图 ✗）。
        """
        from . import agent as _agent
        from . import pi as _pi
        rows = _agent.list_sessions()
        pins = self._pi_pins()
        # ★ 默认会话（用户 2026-12-24）：手动设的 / 最早创建的那个 ✓
        default_id = self._pi_default_session(rows)
        for row in rows:
            row['source'] = str(row.get('source') or 'minibt')
            row['piPath'] = str(row.get('piPath') or '')
            row['pinned'] = str(row.get('id') or '') in pins
            row['default'] = str(row.get('id') or '') == default_id
        # ★ 置顶的排前面（同组内仍按更新时间 ✓）
        rows.sort(key=lambda item: (not item.get('pinned'),
                                    -float(item.get('updated') or 0)))
        from . import personal as _personal
        return {'type': 'pi_sessions', 'items': rows,
                'pins': pins,
                'defaultSession': default_id,
                'dir': str(directory or '') or self.explorer_root(),
                'default': _personal.PERSONAL_ROOT,
                'recent': self._recent_dirs(),
                'piDir': _pi.PI_SESSIONS_DIR}


    def _pi_default_session(self, rows: Any = None) -> str:
        """PI **默认会话** id（AI 悬浮窗打开时用它 ✓ 用户 2026-12-24）

        * 用户手动设过（`pi_default_session`）且那个会话还在 → 就是它 ✓
        * 没设过 / 它已被删 → **最早创建**（`created` 最小）的那个 ✓
          （初始时第一个会话天然就是默认；全删光之后建 / 剩下的最早那个也算 ✓）
        """
        from . import agent as _agent
        from . import user_prefs as _prefs
        try:
            items = list(rows) if rows is not None else list(
                _agent.list_sessions() or [])
        except Exception:                                        # noqa: BLE001
            items = []
        ids = {str(item.get('id') or '') for item in items}
        try:
            want = str(_prefs.settings().get('pi_default_session')
                       or '').strip()
        except Exception:                                        # noqa: BLE001
            want = ''
        if want and want in ids:
            return want
        if not items:
            return ''
        return str(min(
            items, key=lambda item: float(
                item.get('created') or item.get('updated') or 0.0)
        ).get('id') or '')

    def _push_pi_undo(self, result: dict[str, Any],
                      action: str = 'undo') -> None:
        """推送 PI 按轮撤销 / 重做结果（同时刷新已打开的编辑器页签）✓"""
        for item in result.get('restored') or []:
            if isinstance(item, dict):
                self.push({'type': 'checkpoint_restored', **item})
        self.push({'type': 'pi_undo', 'action': action,
                   'session_id': str(result.get('session_id') or ''),
                   'ok': bool(result.get('ok')),
                   'undone': int(result.get('undone') or 0),
                   'restored': result.get('restored') or [],
                   'redo': result.get('redo') or []})
        count = int(result.get('undone') or 0)
        if count:
            self.push_log(
                f"[PI] 已{'撤销' if action == 'undo' else '重做'} {count} 个文件修改",
                'success')
            self.push(_protocol.patch_toast(
                f"已{'撤销' if action == 'undo' else '重做'}{count} 个文件修改",
                'success'))
            try:
                self._refresh_personal()
            except Exception:                                    # noqa: BLE001
                ...
        else:
            self.push(_protocol.patch_toast('没有可撤销的文件修改', 'info'))

    def _pi_queue_view(self, session_id: str) -> list[dict[str, Any]]:
        """这个会话**排队中**的消息摘要（给前端显示 ✓，不带 base64 大图）"""
        queue = getattr(self, '_pi_queue', None) or {}
        rows = queue.get(str(session_id or '')) or []
        view: list[dict[str, Any]] = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            files = [{'name': str(f.get('name') or '附件'),
                      'kind': str(f.get('kind') or '')}
                     for f in (item.get('attachments') or [])
                     if isinstance(f, dict)]
            mode = str(item.get('send_mode') or '').strip().lower()
            view.append({
                'text': str(item.get('text') or '')[:4000],
                'mode': mode if mode in ('now', 'append', 'queue') else 'queue',
                'attachments': files,
                'count': len(files),
            })
        return view

    def _pi_models_data(self) -> dict[str, Any]:
        from . import pi as _pi
        models = _pi.load_models()
        active = _pi.active_model(models)
        # ★ 再算一遍「真正会用的模型」（选了但不在列表里 → 会退回第一个 ✓）
        try:
            resolved = _pi.model_config(models, active.get('provider') or '',
                                        active.get('model') or '')
            active = {'provider': active.get('provider') or '',
                      'model': resolved.get('model') or '',
                      'base': resolved.get('base') or '',
                      'keySet': bool(resolved.get('key'))}
        except Exception:                                        # noqa: BLE001
            ...
        return {'models': models,
                'providers': _pi.provider_catalog(models),
                'active': active,
                'limits': _pi.limits_of(models),
                'file': _pi.MODELS_FILE}


    def _pi_limits_hint(self) -> dict[str, Any]:
        """「模型」对话框里配的限制 + **这个模型的真实窗口** ✓

        `window` = 用户手填的（优先）；`modelWindow` = 探测 / 模型表里的窗口。
        """
        try:
            from . import pi as _pi
            models = _pi.load_models()
            limits = _pi.limits_of(models)
            active = _pi.active_model(models)
            model = str(active.get('model') or '')
            return {'window': int(limits.get('window') or 0),
                    'turns': int(limits.get('turns') or 0),
                    'model': model,
                    'modelWindow': int(_pi.model_window(models, model) or 0)}
        except Exception:                                        # noqa: BLE001
            return {'window': 0, 'turns': 0, 'model': '', 'modelWindow': 0}


    def _refresh_personal(self) -> None:
        """重扫个人目录 → 刷新指标菜单 / 选择器的「个人」分组 ✓"""
        try:
            items = []
            from . import personal as _pi
            for entry in _pi.scan('indicator'):
                items.append({'key': entry['key'], 'label': entry['name'],
                              'group': f'个人·{entry.get("category") or ""}',
                              'overlap': bool(entry.get('overlap')),
                              'params': entry.get('params') or []})
            if items:
                self.push({'type': 'indicator_menu', 'symbol': '',
                           'items': items, 'personal': True})
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'刷新个人指标失败：{error!r}', 'warning')

    def _pi_session_payload(self, session: dict[str, Any]) -> dict[str, Any]:
        from . import agent as _agent
        payload = self._ai_session_payload(session)
        payload['options'] = session.get('options') or {}
        payload['source'] = str(session.get('source') or 'minibt')
        payload['piPath'] = str(session.get('piPath') or '')
        payload['name'] = str(session.get(
            'name') or session.get('title') or '')
        # 正在执行？前端打开 / 切回会话时据此把发送按钮显示成停止 ✓
        payload['running'] = str(session.get('id') or '') in getattr(
            _agent, 'RUNS', {})
        # ★ 排队中的消息（重开 / 切会话也能看到 ✓ 用户 2026-12-23）
        payload['queue'] = self._pi_queue_view(str(session.get('id') or ''))
        return payload

    def _clear_pi_events(self, session_id: str = '') -> None:
        """删除会话时清掉它的 PI 事件缓冲（以及排队消息）✓"""
        key = str(session_id or '')
        if not key:
            return
        store = getattr(self, '_pi_events', None)
        if isinstance(store, dict):
            store.pop(key, None)
        queue = getattr(self, '_pi_queue', None)
        if isinstance(queue, dict):
            queue.pop(key, None)

    def _pi_budget_reason(self) -> str:
        """月度预算检查（D2）；超限返回原因 ✓"""
        try:
            from . import pi_usage as _usage
            state = _usage.check_budget()
            if state.get('blocked'):
                return str(state.get('reason') or '本月预算已用尽')
        except Exception:                                    # noqa: BLE001
            return ''
        return ''


    def _push_pi_queue(self, session_id: str) -> None:
        """推一条 `queue` 事件（前端据此画出「排队中」列表 ✓）"""
        key = str(session_id or '')
        if not key:
            return
        self.push({'type': 'pi_event', 'id': key, 'event': 'queue',
                   'items': self._pi_queue_view(key)})


    def module_sdk_payload(self, root: str = '') -> dict:
        """D6：声明式模块 SDK 当前启用包的面板 / 命令 ✓"""
        try:
            from . import module_sdk as _module_sdk
            return _module_sdk.module_sdk_payload(root=root)
        except Exception as error:                               # noqa: BLE001
            return {'type': 'module_sdk', 'ok': False,
                    'error': f'{type(error).__name__}: {error}',
                    'modules': [], 'panels': [], 'commands': []}

