# -*- coding: utf-8 -*-
"""AI 助手 / 审计 / 会话命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any

from . import protocol as _protocol

__all__ = ['AICommands']


class AICommands:
    COMMANDS = {
        'ai_desk_settings': '_on_ai_desk_settings',
        'ai_desk_save': '_on_ai_desk_save',
        'ai_audit': '_on_ai_audit',
        'ai_audit_clear': '_on_ai_audit_clear',
        'ai_summary': '_on_ai_summary',
        'ai_sessions': '_on_ai_sessions',
        'ai_new_session': '_on_ai_new_session',
        'ai_history': '_on_ai_history',
        'ai_rename': '_on_ai_rename',
        'ai_delete': '_on_ai_delete',
        'ai_insert_code': '_on_ai_insert_code',
        'ai_branch': '_on_ai_branch',
        'ai_export': '_on_ai_export',
        'ai_files': '_on_ai_files',
        'ai_regenerate': '_on_ai_regenerate',
        'ai_ping': '_on_ai_ping',
        'ai_status': '_on_ai_status',
        'ai_send': '_on_ai_send',
        'ai_stop': '_on_ai_stop',
        'ai_context': '_on_ai_context',
    }

    def _on_ai_desk_settings(self, payload=None) -> None:
        """设置页「PI 操控 desk」→ 当前两个开关 ✓"""
        from . import tools as _tools
        flags = _tools.flags()
        self.push({'type': 'ai_desk_settings', 'allow': flags['allow'],
                   'order': flags['order'],
                   'auditFile': _tools.AUDIT_FILE,
                   'tools': len(_tools.NAMES)})


    def _on_ai_desk_save(self, payload=None) -> None:
        """保存开关：`ai_desk_allow` / `ai_desk_order` ✓"""
        from . import tools as _tools
        from . import user_prefs as _prefs
        payload = payload or {}
        if 'allow' in payload:
            _prefs.set_setting(_tools.SETTING_ALLOW,
                               bool(payload.get('allow')))
        if 'order' in payload:
            _prefs.set_setting(_tools.SETTING_ORDER,
                               bool(payload.get('order')))
        flags = _tools.flags()
        self.push_log(f"[PI] 操控 desk：允许={flags['allow']} "
                      f"下单={flags['order']}", 'info')
        self._on_ai_desk_settings()


    def _on_ai_audit(self, payload=None) -> None:
        """最近 N 条 `desk_*` 调用审计（新的在前 ✓）"""
        from . import tools as _tools
        limit = int((payload or {}).get('limit') or 200)
        rows = _tools.recent_audit(limit)
        self.push({'type': 'ai_audit', 'items': rows, 'count': len(rows),
                   'file': _tools.AUDIT_FILE})


    def _on_ai_audit_clear(self, payload=None) -> None:
        from . import tools as _tools
        removed = _tools.clear_audit()
        self.push_log(f'[PI] 已清空审计（{removed} 条）', 'info')
        self._on_ai_audit()


    def _on_ai_summary(self, payload=None) -> None:
        """「AI 摘要」：**同一天复用上次会话**（不重复烧 token ✓）

        缓存 = `~/.minibt/ai/summary.json` 里 `{day: {session_id, at}}`；
        会话里已经有 assistant 回复 → 直接回 `cached: true`（前端打开该会话
        就能看到上次的摘要）；`regenerate=true` 才重新跑一轮。
        """
        from . import agent as _agent
        from . import info as _info
        payload = payload or {}
        day = self._summary_day()
        regenerate = bool(payload.get('regenerate'))
        cache = {}
        try:
            with open(self._summary_file(), encoding='utf-8') as handle:
                cache = json.load(handle) or {}
        except Exception:                                        # noqa: BLE001
            cache = {}
        entry = dict(cache.get(day) or {})
        session_id = str(entry.get('session_id') or '')
        if session_id and not regenerate:
            session = _agent.load_session(session_id)
            reply = ''
            for message in reversed((session or {}).get('messages') or []):
                if str(message.get('role')) == 'assistant':
                    reply = str(message.get('content') or '')
                    break
            if reply:
                self.push({'type': 'ai_summary', 'ok': True, 'cached': True,
                           'day': day, 'session_id': session_id,
                           'text': reply[:4000],
                           'at': entry.get('at') or 0})
                self.push_log('[资讯] 已用今天的摘要缓存（不重复消耗）', 'info')
                return
        # 组装 prompt：快讯 + 要闻（各取一部分，去重后 20 条 ✓）
        items: list[dict] = []
        try:
            for kind in ('flash', 'market'):
                data = _info.news(kind, limit=40)
                items.extend(data.get('items') or [])
        except Exception:                                        # noqa: BLE001
            items = []
        seen = set()
        lines: list[str] = []
        for item in items:
            title = str(item.get('title') or '').strip()
            key = title[:24]
            if not title or key in seen:
                continue
            seen.add(key)
            lines.append(f"[{item.get('source') or ''} "
                         f"{str(item.get('published') or '')[:16]}] {title}")
            if len(lines) >= 20:
                break
        if not lines:
            self.push({'type': 'ai_summary', 'ok': False,
                       'error': '还没有资讯：先刷新资讯中心'})
            return
        text = ('请按重要性总结下面这批资讯，指出对 A 股 / 期货的影响方向，'
                '并给出 3 条值得关注的线索：\n' + '\n'.join(lines))
        session = _agent.create_session(
            str(self.explorer_root() or ''), title=f'资讯摘要 {day}')
        options = dict(session.get('options') or {})
        options.setdefault('permission', 'full')
        options['skillsPrompt'] = ''
        session['options'] = options
        _agent.save_session(session)
        from . import pi as _pi
        config = _pi.model_config(_pi.load_models(),
                                  str(options.get('provider') or ''),
                                  str(options.get('model') or ''))
        if not config.get('base'):
            self.push({'type': 'ai_summary', 'ok': False,
                       'error': '还没配置模型：点「模型」选供应商并填 API Key'})
            return
        _agent.start_run(self, session, config, text,
                         event_type='pi_event')
        entry = {'session_id': session['id'], 'at': time.time(),
                 'count': len(lines)}
        cache[day] = entry
        try:
            os.makedirs(os.path.dirname(self._summary_file()), exist_ok=True)
            with open(self._summary_file(), 'w', encoding='utf-8') as handle:
                json.dump(cache, handle, ensure_ascii=False)
        except Exception:                                        # noqa: BLE001
            ...
        self.push({'type': 'ai_summary', 'ok': True, 'cached': False,
                   'day': day, 'session_id': session['id'],
                   'count': len(lines), 'running': True})
        self.push_log(f'[资讯] 已开始生成今天的摘要（{len(lines)} 条）', 'info')


    def _ai_config(self, payload=None) -> dict[str, Any]:
        """AI 配置 = 设置项 + 本次请求里的 `config`（前端本地值兜底）✓

        用户 2026-11-08：AI 设置「填了不生效 / 离开页面就丢」。除了落盘，
        前端还会把当前值随请求带上 → 后端没存成功也能立刻用 ✓
        """
        from . import agent as _agent
        from . import user_prefs as _prefs
        values = dict(_prefs.settings() or {})
        override = payload.get('config') if isinstance(payload, dict) else None
        if isinstance(override, dict):
            mapping = {
                'base': 'ai_base_url', 'model': 'ai_model', 'key': 'ai_api_key',
                'tools': 'ai_tools', 'turns': 'ai_max_turns',
                'priceIn': 'ai_price_in', 'priceOut': 'ai_price_out',
                'window': 'ai_context_window',
                'trim': 'ai_context_trim',
            }
            for source, target in mapping.items():
                value = override.get(source)
                if value is None or value == '':
                    continue
                values[target] = value
        return _agent.settings_of(values)


    def _ai_session_payload(self, session: dict[str, Any]) -> dict[str, Any]:
        messages = session.get('messages') or []
        # ★ 界面只渲染最近 `pi_max_ui_messages` 条（设置 → PI 助手，默认 600）→
        #   更早的消息界面根本不显示（等于已经不在会话里）→ **不用把它们的图片
        #   数据带过去**（几百 KB 的 base64 白传，还会让前端缓存里留一堆永远
        #   看不到的图 ✗ 用户 2026-12-18 要求）✓
        visible_from = 0
        try:
            from . import user_prefs as _prefs
            raw_limit = (_prefs.settings() or {}).get('pi_max_ui_messages')
            ui_limit = int(raw_limit or 600)
        except Exception:                                        # noqa: BLE001
            ui_limit = 600
        ui_limit = max(50, min(5000, ui_limit))
        shown = [pos for pos, item in enumerate(messages)
                 if str((item or {}).get('role') or '') != 'system']
        if len(shown) > ui_limit:
            visible_from = shown[len(shown) - ui_limit]
        rows = []
        for index, message in enumerate(messages):
            role = str(message.get('role') or '')
            # ★ 工具消息**不能丢**（以前 `continue` 掉了 → 重开会话工具卡全没 ✗）
            if role == 'tool':
                rows.append({
                    'role': 'tool', 'index': index,
                    'name': str(message.get('name') or ''),
                    'content': str(message.get('content') or ''),
                    'args': str(message.get('args') or ''),
                    'elapsed': float(message.get('elapsed') or 0),
                    'spilled': str(message.get('spilled') or ''),
                    'checkpoint': str(message.get('checkpoint') or ''),
                })
                continue
            row = {'role': role, 'content': str(message.get('content') or ''),
                   # ★ 下标 = 原始消息位置（「从这里分支」要用 ✓）
                   'index': index}
            # ★ 思考过程 / 每轮用量 / 模型 / 耗时（重开会话也能看见 ✓）
            if message.get('thinking'):
                row['thinking'] = str(message.get('thinking') or '')
            if isinstance(message.get('usage'), dict) and message.get('usage'):
                row['usage'] = dict(message.get('usage') or {})
            if message.get('model'):
                row['model'] = str(message.get('model') or '')
            if message.get('seconds'):
                row['seconds'] = float(message.get('seconds') or 0)
            # ★ 附件（图片缩略图 / 文本文件名）→ 重开会话也能看到 ✓
            #   ⚠ 只有**界面会显示**的消息才带图片数据（`visible_from` 之前的
            #   消息界面不渲染 → 带了也是白占内存 ✓）
            attachments = message.get('attachments') or []
            if attachments:
                in_view = index >= visible_from
                row['attachments'] = [
                    {**{key: item.get(key) for key in
                        ('name', 'mime', 'kind', 'size', 'data', 'text')},
                     **({} if in_view else {'data': '', 'text': ''})}
                    for item in attachments if isinstance(item, dict)]
            files = message.get('file_changes') or []
            if files:
                row['files'] = [
                    {key: item.get(key) for key in
                     ('path', 'name', 'relative', 'added', 'removed',
                      'line', 'checkpoint')}
                    for item in files if isinstance(item, dict)]
            calls = message.get('tool_calls') or []
            if calls:
                row['tools'] = [{
                    'name': str(((call.get('function') or {}).get('name')) or ''),
                    'args': (call.get('function') or {}).get('arguments') or '',
                    'id': str(call.get('id') or ''),
                } for call in calls]
            rows.append(row)
        config = self._ai_config()
        usage = dict(session.get('usage') or {})
        usage.setdefault('cached', 0)
        # ★ 上下文用量：window 用**这个会话自己的模型**，percent 夹在 0..100
        #   （以前 168k/128k → 界面显示 167%，用户 2026-11 截图 ✗）
        model = str(session.get('model') or '')
        options = session.get('options') or {}
        if not model and isinstance(options, dict):
            model = str(options.get('model') or '')
        report_config = dict(config)
        hint = self._pi_limits_hint()
        # ★ 窗口：优先「模型对话框 → 高级 → 上下文窗口」，其次供应商/模型表
        if hint.get('window'):
            report_config['window'] = int(hint['window'])
        elif hint.get('modelWindow'):
            report_config['window'] = int(hint['modelWindow'])
        if not model:
            model = str(hint.get('model') or '')
        try:
            from . import agent as _agent
            # ★ 固定开销（tools 定义 + system 提示）也要算进去 —— 用户 2026-11：
            #   只算 messages 会系统性低估（80+ 个工具 ≈ 1.4 万 token）✗
            #   优先复用保存时记录的同一份开销（含 system）→ 重开会话与运行中
            #   显示同一个百分比（以前 system 一会儿算两次一会儿不算 ✗）
            try:
                saved_overhead = int(usage.get('context_overhead') or 0)
            except (TypeError, ValueError):
                saved_overhead = 0
            overhead = saved_overhead or _agent.context_overhead(
                str(options.get('permission') or 'default'))
            # ★ usage 一起传 → 能用**模型报回来的真值**就用真值 ✓
            report = _agent.context_report(messages, report_config, model,
                                           usage, overhead)
        except Exception:                                        # noqa: BLE001
            report = {'context': 0, 'window': int(config.get('window') or 0),
                      'percent': 0.0, 'source': 'estimate'}
        # ★ 用户 2026-12-25：窗口还是**内置表猜的**（没探测过）→ 后台问一次
        #   供应商 `/models`（限流），问到就把右上角的进度刷成真值 ✓
        #   已经顶到 100%（真值 ≥ 窗口）说明窗口肯定写小了 → 这次强制再问 ✓
        probe = getattr(self, '_pi_auto_probe_window', None)
        if callable(probe):
            try:
                probe(model, str(session.get('id') or ''),
                      force=bool(report.get('source') == 'model'
                                 and float(report.get('percent') or 0) >= 100))
            except Exception:                                    # noqa: BLE001
                ...
        return {'id': session.get('id'), 'title': session.get('title') or '',
                'cwd': session.get('cwd') or '',
                'messages': rows,
                'updated': session.get('updated'),
                'usage': usage,
                'priceIn': config.get('price_in') or 0,
                'priceOut': config.get('price_out') or 0,
                'model': model,
                'context': report['context'],
                'window': report['window'],
                'percent': report['percent'],
                # `model` = 模型报回来的真值；`estimate` = 本地按字数估 ✓
                'contextSource': report.get('source') or 'estimate'}


    def _on_ai_sessions(self, payload=None) -> None:
        from . import agent as _agent
        self.push({'type': 'ai_sessions', 'items': _agent.list_sessions()})


    def _on_ai_new_session(self, payload=None) -> None:
        from . import agent as _agent
        payload = payload or {}
        session = _agent.create_session(
            str(payload.get('cwd') or self.explorer_root() or ''))
        self.push({'type': 'ai_session', 'session':
                   self._ai_session_payload(session)})
        self.push({'type': 'ai_sessions', 'items': _agent.list_sessions()})


    def _on_ai_history(self, payload=None) -> None:
        from . import agent as _agent
        session = _agent.load_session(
            str((payload or {}).get('id') or ''))
        if session is None:
            self.push(_protocol.patch_toast('会话不存在（可能已删除）', 'warning'))
            return
        self.push({'type': 'ai_history',
                   'session': self._ai_session_payload(session)})


    def _on_ai_rename(self, payload=None) -> None:
        from . import agent as _agent
        payload = payload or {}
        session = _agent.rename_session(str(payload.get('id') or ''),
                                        str(payload.get('title') or ''))
        if session is not None:
            self.push({'type': 'ai_sessions', 'items': _agent.list_sessions()})
            self.push({'type': 'ai_session',
                       'session': self._ai_session_payload(session)})


    def _on_ai_delete(self, payload=None) -> None:
        from . import agent as _agent
        session_id = str((payload or {}).get('id') or '')
        _agent.unregister(session_id)
        self._clear_pi_events(session_id)
        ok = _agent.delete_session(session_id)
        self.push({'type': 'ai_deleted', 'id': session_id, 'ok': ok})
        self.push({'type': 'ai_sessions', 'items': _agent.list_sessions()})


    def _on_ai_insert_code(self, payload=None) -> None:
        """AI 回答里的代码块 → 插到编辑器光标处（前端接手 ✓）"""
        self.push({'type': 'ai_insert_code',
                   'code': str((payload or {}).get('code') or '')[:20000]})


    def _on_ai_branch(self, payload=None) -> None:
        """从某条消息分叉出新会话（原会话不动 ✓）"""
        from . import agent as _agent
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        branch = _agent.branch_session(session_id,
                                       int(payload.get('index') or 0),
                                       str(payload.get('title') or ''))
        if branch is None:
            self.push(_protocol.patch_toast('分支失败：会话不存在', 'warning'))
            return
        self.push({'type': 'ai_session',
                   'session': self._ai_session_payload(branch)})
        self.push({'type': 'ai_sessions', 'items': _agent.list_sessions()})
        self.push_log(f"[AI] 已分支：{branch.get('title')}", 'info')


    def _on_ai_export(self, payload=None) -> None:
        """导出 Markdown 到 `~/.minibt/ai/exports/`（同时回全文给剪贴板 ✓）"""
        from . import agent as _agent
        payload = payload or {}
        session = _agent.load_session(str(payload.get('id') or ''))
        if session is None:
            self.push(_protocol.patch_toast('会话不存在', 'warning'))
            return
        result = _agent.export_markdown(session)
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                f"导出失败：{result.get('error')}", 'warning'))
            return
        self.push_log(f"[AI] 已导出：{result['path']}", 'success')
        self.push({'type': 'ai_exported', 'id': session.get('id'),
                   'path': result['path'], 'bytes': result.get('bytes'),
                   'text': result.get('text') or ''})


    def _on_ai_files(self, payload=None) -> None:
        """`@文件` 补全：在工作区里按名字搜文件 ✓"""
        from . import agent as _agent
        payload = payload or {}
        root = self.explorer_root()
        rows = _agent.list_project_files(
            root, str(payload.get('query') or ''),
            int(payload.get('limit') or 60))
        self.push({'type': 'ai_files', 'items': rows, 'root': root})


    def _on_ai_regenerate(self, payload=None) -> None:
        """重新生成上一条回答（截到最后的 user 消息再跑 ✓）"""
        from . import agent as _agent
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        config = self._ai_config(payload)
        session = _agent.load_session(session_id)
        if session is None:
            self.push(_protocol.patch_toast('会话不存在', 'warning'))
            return
        session = _agent.truncate_for_regenerate(session)
        _agent.save_session(session)
        self.push({'type': 'ai_history',
                   'session': self._ai_session_payload(session)})
        run = _agent.start_run(self, session, config, '',
                               reuse_last_user=True)
        _agent.register(run)
        self.push({'type': 'ai_event', 'id': session_id, 'event': 'start'})


    def _on_ai_ping(self, payload=None) -> None:
        """「测试连接」：后台线程发一次 1-token 请求（不卡 UI ✓）"""
        from . import agent as _agent
        config = self._ai_config(payload)

        def worker() -> None:
            result = _agent.ping(config)
            self.push({'type': 'ai_ping', **result,
                       'base': result.get('base') or config.get('base'),
                       'model': result.get('model') or config.get('model')})

        threading.Thread(target=worker, daemon=True).start()


    def _on_ai_status(self, payload=None) -> None:
        config = self._ai_config()
        from . import agent as _agent
        self.push({'type': 'ai_status',
                   'base': config.get('base') or '',
                   'model': config.get('model') or '',
                   'keySet': bool(config.get('key')),
                   'tools': bool(config.get('tools')),
                   'sessionsDir': _agent.SESSIONS_DIR})


    def _on_ai_send(self, payload=None) -> None:
        """发一条消息（后台线程 + 流式补丁；支持 `@文件` 引用 ✓）"""
        from . import agent as _agent
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        text = str(payload.get('text') or '').strip()
        if not text:
            return
        refs = [str(item) for item in (payload.get('refs') or [])
                if str(item or '').strip()]
        config = self._ai_config(payload)
        if not config.get('key') and not re.search(
                r'(127\.0\.0\.1|localhost)', str(config.get('base') or '')):
            self.push({'type': 'ai_event', 'id': session_id, 'event': 'error',
                       'error': '还没配置 API Key：设置 → AI 助手 → API Key'})
            return
        session = _agent.load_session(session_id)
        if session is None:
            session = _agent.create_session(
                str(payload.get('cwd') or self.explorer_root() or ''))
            session_id = session['id']
        run = _agent.start_run(self, session, config, text, refs=refs)
        _agent.register(run)
        self.push({'type': 'ai_event', 'id': session_id, 'event': 'start'})


    def _on_ai_stop(self, payload=None) -> None:
        from . import agent as _agent
        session_id = str((payload or {}).get('id') or '')
        ok = _agent.cancel(session_id)
        self.push({'type': 'ai_event', 'id': session_id, 'event': 'stopped',
                   'ok': ok})


    def _on_ai_context(self, payload=None) -> None:
        """「发给 AI」= 把编辑器上下文拼成一条消息发给当前会话 ✓"""
        payload = payload or {}
        kind = str(payload.get('kind') or 'selection')
        code = str(payload.get('code') or '')[:6000]
        path = str(payload.get('path') or '')
        question = str(payload.get('question') or '')
        head = {
            'selection': '下面是我在 minibt desk 编辑器里选中的代码：',
            'file': '下面这个文件是我正在写的 minibt 策略 / 指标：',
            'error': '这是我刚才运行时的报错，请定位根因并给最小修改：',
            'chart': '这是我的策略回测 / 优化结果，请给调参建议：',
        }.get(kind, '帮我看看下面这段：')
        lines = [head]
        if path:
            lines.append(f'文件：{os.path.basename(path)}')
        if code:
            lines.append('```python')
            lines.append(code)
            lines.append('```')
        if question:
            lines.append(question)
        # 复用 `ai_send`：没会话就新建一个（前端也会收到 ai_session ✓）
        from . import agent as _agent
        session_id = str(payload.get('session') or '')
        if not session_id:
            session = _agent.create_session(self.explorer_root())
            session_id = session['id']
            self.push({'type': 'ai_session', 'session':
                       self._ai_session_payload(session)})
            self.push({'type': 'ai_sessions', 'items': _agent.list_sessions()})
        self._on_ai_send({'id': session_id,
                          'text': chr(10).join(lines),
                          'cwd': self.explorer_root()})

