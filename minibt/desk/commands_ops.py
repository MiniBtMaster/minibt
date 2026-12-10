"""运维域命令（从 `app.py` 拆出的第五个域）。

包含：运维门面（token / 版本快照 / 定时任务 / 告警规则 / 告警日志 /
账户净值 / 节假日 / 通知配置）。`_suite_tick()` 仍留在 `app.py`
（它同时驱动 workbench / research / datahub，是跨域编排）。

字段仍在 `Desk.__init__`，命令表仍在 `app.py`。
"""
from __future__ import annotations

import json
from typing import Any, ClassVar

from . import protocol as _protocol


class OpsCommands:
    """运维：token / 定时任务 / 告警规则 / 版本 / 通知 ✓"""

    def ops_view(self):
        """平台化 / 运维门面（惰性；失败 → None ✓）"""
        if self._ops is None:
            try:
                from .ops import OpsService
                self._ops = OpsService(self)
                # ★ 任务在后台线程跑完 → 用它把补丁推回来（线程安全 ✓）
                self._ops.on_result = self._on_ops_task_result
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 运维服务不可用: {error!r}')
                return None
        return self._ops

    def _on_ops(self, payload=None) -> None:
        ops = self.ops_view()
        if ops is not None:
            self.push(ops.snapshot())

    def _on_ops_token_issue(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        item = ops.tokens.issue(
            str((payload or {}).get('name') or 'api').strip() or 'api',
            scopes=(payload or {}).get('scopes') or ['read'],
            ttl=int((payload or {}).get('ttl') or 0),
            note=str((payload or {}).get('note') or ''))
        self.push({'type': 'ops_token', 'token': item})
        self.push(ops.snapshot())
        self.push(_protocol.patch_toast(
            'Token 已生成（只显示一次，请立刻复制）', 'success',
            detail=str(item.get('token') or '')))

    def _on_ops_token_revoke(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        ok = ops.tokens.revoke(str((payload or {}).get('id') or ''))
        self.push(_protocol.patch_toast('Token 已撤销' if ok else '找不到 token',
                                        'info' if ok else 'warning'))
        self.push(ops.snapshot())

    def _on_ops_token_revoke_all(self, payload=None) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        count = ops.tokens.revoke_all()
        self.push(_protocol.patch_toast(f'已撤销 {count} 个 token', 'info'))
        self.push(ops.snapshot())

    def _on_ops_task_result(self, results) -> None:
        """任务执行完（可能在后台线程）→ 推补丁 + 写日志 ✓"""
        rows = [dict(item) for item in (results or [])]
        if not rows:
            return
        ops = self._ops
        tasks = ops.task_snapshot() if ops is not None else {}
        self.push({'type': 'ops_tasks', 'results': rows, 'tasks': tasks})
        for row in rows:
            name = str(row.get('name') or '')
            if row.get('skipped'):
                self.push_log(f'[定时] {name} 跳过：{row["skipped"]}', 'info')
                continue
            if row.get('ok'):
                self.push_log(f'[定时] {name} 完成（{row.get("ms")}ms）',
                              'info')
            else:
                self.push_log(f'[定时] {name} 失败：{row.get("error")}',
                              'warning')
            # AI 任务的全文单独推一条（界面点开看 ✓）
            if str(row.get('kind') or '') == 'ai' and row.get('output'):
                self.push({'type': 'ops_task_output', 'name': name,
                           'at': row.get('at'), 'ok': bool(row.get('ok')),
                           'text': str(row.get('output') or ''),
                           'session': str(row.get('session')
                                          or row.get('summary') or '')})

    def _ops_task_payload(self, payload) -> dict:
        """把界面 / 工具传来的字段整理成 `TaskScheduler.add/update` 的形状 ✓"""
        data = dict(payload or {})
        trigger = data.get('trigger')
        if not isinstance(trigger, dict):
            kind = str(data.get('trigger_kind') or 'interval').lower()
            trigger = {'kind': kind}
            if kind == 'daily':
                trigger['at'] = str(data.get('at') or '09:00')
                trigger['days'] = str(data.get('days') or 'everyday')
            elif kind == 'after':
                after = data.get('after') or data.get('deps') or ''
                if isinstance(after, str):
                    after = [item.strip() for item in after.split(',')
                             if item.strip()]
                trigger['after'] = [str(item) for item in after]
            else:
                trigger['every'] = int(data.get('interval')
                                       or data.get('every') or 300)
        action = data.get('action')
        if isinstance(action, str) or action is None:
            kind = str(data.get('action_kind') or 'builtin').lower()
            action = {'kind': kind}
            if kind == 'sequence':
                steps = data.get('steps')
                if isinstance(steps, str):
                    try:
                        steps = json.loads(steps) if steps.strip() else []
                    except Exception:                        # noqa: BLE001
                        steps = []
                action['steps'] = [dict(item) for item in (steps or [])
                                   if isinstance(item, dict)]
            if kind == 'tool':
                action['tool'] = str(data.get('tool') or '')
                raw = data.get('args')
                if isinstance(raw, str):
                    try:
                        parsed = json.loads(raw) if raw.strip() else {}
                    except Exception:                        # noqa: BLE001
                        parsed = {}
                    # ★ 骨架是整段动作 JSON（`{"tool":…,"args":{…}}`）→ 拆开 ✓
                    if isinstance(parsed, dict) and parsed.get('tool'):
                        action['tool'] = str(parsed.get('tool') or '')
                        parsed = parsed.get('args') or {}
                    raw = parsed
                args = raw
                if isinstance(args, str):
                    try:
                        args = json.loads(args) if args.strip() else {}
                    except Exception:                        # noqa: BLE001
                        args = {}
                action['args'] = dict(args or {})
            elif kind == 'ai':
                action['prompt'] = str(data.get('prompt') or '')
                action['allow_write'] = bool(data.get('allow_write'))
                action['model'] = str(data.get('model') or '')
            else:
                action['name'] = str(data.get('builtin')
                                     or data.get('action_name') or 'heartbeat')
        action = dict(action)
        if action.get('kind') in ('builtin', 'tool') and data.get('allow_dangerous'):
            action['allow_dangerous'] = True
        guard = dict(data.get('guard') or {})
        for key in ('skip_if_running', 'only_trading_hours', 'skip_holidays'):
            if key in data:
                guard[key] = bool(data.get(key))
        if 'max_runs_per_day' in data:
            guard['max_runs_per_day'] = int(data.get('max_runs_per_day') or 0)
        if 'retries' in data:
            guard['retries'] = max(0, min(5, int(data.get('retries') or 0)))
        if 'catch_up' in data:
            guard['catch_up'] = bool(data.get('catch_up'))
        depends = data.get('depends_on') or data.get('depends') or ''
        if isinstance(depends, str):
            depends = [item.strip() for item in depends.split(',')
                       if item.strip()]
        if depends:
            guard['depends_on'] = [str(item) for item in depends]
        if 'depends_window' in data:
            guard['depends_window'] = int(data.get('depends_window') or 86400)
        when = data.get('when')
        if isinstance(when, str):
            try:
                when = json.loads(when) if when.strip() else {}
            except Exception:                                # noqa: BLE001
                when = {}
        return {'name': str(data.get('name') or '').strip(),
                'trigger': trigger, 'action': action, 'guard': guard,
                'when': dict(when or {}),
                'notify': str(data.get('notify') or 'error'),
                'description': str(data.get('description') or ''),
                'enabled': bool(data.get('enabled'))}

    def _on_ops_task_add(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        spec = self._ops_task_payload(payload)
        if not spec['name']:
            self.push(_protocol.patch_toast('任务名不能为空', 'warning'))
            return
        try:
            task = ops.tasks.add(
                spec['name'], int(spec['trigger'].get('every') or 300),
                '', trigger=spec['trigger'], guard=spec['guard'],
                enabled=spec['enabled'], notify=spec['notify'],
                description=spec['description'])
            ops.tasks.update(spec['name'], action=spec['action'],
                             trigger=spec['trigger'], guard=spec['guard'],
                             when=spec['when'], notify=spec['notify'],
                             description=spec['description'])
            task = ops.tasks.get(spec['name']) or task
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'添加任务失败：{error}',
                                            'warning'))
            return
        self.push({'type': 'ops_tasks', 'results': [],
                   'tasks': ops.task_snapshot()})
        self.push(_protocol.patch_toast(
            f"任务「{spec['name']}」已保存（"
            + ('已启用' if spec['enabled'] else '默认停用，点启用后才会跑')
            + '）', 'success'))
        self.push(ops.snapshot())

    def _on_ops_task_update(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        spec = self._ops_task_payload(payload)
        if not spec['name']:
            return
        try:
            ops.tasks.update(spec['name'], action=spec['action'],
                             trigger=spec['trigger'], guard=spec['guard'],
                             when=spec['when'], notify=spec['notify'],
                             description=spec['description'],
                             enabled=spec['enabled'])
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'修改任务失败：{error}',
                                            'warning'))
            return
        self.push({'type': 'ops_tasks', 'results': [],
                   'tasks': ops.task_snapshot()})
        self.push(_protocol.patch_toast(f"任务「{spec['name']}」已更新",
                                        'success'))

    def _on_ops_task_remove(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        ok = ops.tasks.remove(str((payload or {}).get('name') or ''))
        self.push(_protocol.patch_toast('任务已删除' if ok else '任务不存在',
                                        'info' if ok else 'warning'))
        self.push(ops.snapshot())

    def _on_ops_task_toggle(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        ok = ops.tasks.enable(str((payload or {}).get('name') or ''),
                              bool((payload or {}).get('enabled')))
        self.push(_protocol.patch_toast('已更新' if ok else '任务不存在',
                                        'info' if ok else 'warning'))
        self.push(ops.snapshot())

    def _on_ops_task_run(self, payload=None) -> None:
        """立即执行（异步：立刻回执，跑完再推结果 ✓）"""
        ops = self.ops_view()
        if ops is None:
            return
        name = str((payload or {}).get('name') or '').strip()
        if not name:
            count = ops.submit_due()
            self.push(_protocol.patch_toast(
                f'已提交 {count} 个到期任务' if count else '当前没有到期任务',
                'info' if count else 'warning'))
            return
        out = ops.run_task(name)
        self.push(_protocol.patch_toast(
            f'已开始执行「{name}」' if out.get('ok')
            else str(out.get('error') or '执行失败'),
            'info' if out.get('ok') else 'warning'))

    def _on_ops_task_history(self, payload=None) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        self.push({'type': 'ops_tasks', 'results': [],
                   'tasks': ops.task_snapshot()})

    def _on_ops_alert_log(self, payload=None) -> None:
        """告警中心：按关键词 / 等级 / 规则查历史（分页 ✓ v1.3.7-97）"""
        ops = self.ops_view()
        if ops is None:
            return
        data = payload or {}
        result = ops.alert_log.query(
            str(data.get('query') or ''), str(data.get('level') or ''),
            str(data.get('rule') or ''), int(data.get('limit') or 50),
            int(data.get('offset') or 0))
        self.push({'type': 'ops_alert_log', **result,
                   'stats': ops.alert_log.stats(),
                   'daily': ops.alert_log.daily(14),
                   'catalog': [{'id': row['id'], 'label': row['label'],
                                'source': row['source']}
                               for row in ops.alert_rules.items()],
                   'query': str(data.get('query') or ''),
                   'level': str(data.get('level') or ''),
                   'rule': str(data.get('rule') or '')})

    def _on_ops_alert_log_clear(self, payload=None) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        count = ops.alert_log.clear()
        self.push(_protocol.patch_toast(f'已清空 {count} 条告警记录', 'success'))
        self.push({'type': 'ops_alert_log', 'items': [], 'total': 0,
                   'stats': ops.alert_log.stats()})

    def _on_ops_equity(self, payload=None) -> None:
        """账户净值曲线 / 回撤（设置页 & 告警依据 ✓ v1.3.7-95）"""
        ops = self.ops_view()
        if ops is None:
            return
        days = int((payload or {}).get('days') or 30)
        key = str((payload or {}).get('key') or '').strip()
        if not key:
            keys = list(getattr(ops, 'equity_keys', []) or [])
            key = keys[0] if keys else 'account'
        self.push({'type': 'ops_equity', 'key': key,
                   'stats': ops.equity.stats(key, days)})

    def _on_ops_alert_rules(self, payload=None) -> None:
        """告警规则：list / save（交易回执 · 预警 · 行情 · 任务失败 ✓）"""
        ops = self.ops_view()
        if ops is None:
            return
        data = payload or {}
        action = str(data.get('action') or 'list').lower()
        if action == 'reset':
            ops.alert_rules.reset()
            self.push(_protocol.patch_toast('告警规则已恢复默认', 'success'))
        if action in ('settings', 'save_settings'):
            try:
                quiet = dict(data.get('quiet') or {})
                digest = dict(data.get('digest') or {})
                fields: dict[str, Any] = {'quiet': quiet, 'digest': digest}
                if 'keywords' in data:
                    fields['keywords'] = data.get('keywords')
                ops.alert_rules.save_settings(fields)
            except Exception as error:                           # noqa: BLE001
                self.push(_protocol.patch_toast(f'保存告警设置失败：{error}',
                                                'warning'))
                return
            self.push(_protocol.patch_toast('告警设置已保存', 'success'))
        if action == 'save':
            try:
                ops.alert_rules.save(data.get('rules') or [])
            except Exception as error:                           # noqa: BLE001
                self.push(_protocol.patch_toast(f'保存告警规则失败：{error}',
                                                'warning'))
                return
            self.push(_protocol.patch_toast('告警规则已保存', 'success'))
        self.push({'type': 'ops_alert_rules',
                   'rules': ops.alert_rules.items(),
                   'settings': ops.alert_rules.settings()})

    def _on_ops_catalog(self, payload=None) -> None:
        """定时任务界面用：工具目录（说明 / 参数 / 参数骨架）+ 内置任务说明 ✓"""
        from .ops import BUILTIN_DOCS
        if getattr(self, '_ops_catalog', None) is None:
            try:
                from . import tools as _tools
                tools_rows = _tools.ui_catalog()
            except Exception as error:                       # noqa: BLE001
                self.push_log(f'[运维] 工具目录不可用：{error!r}', 'warning')
                tools_rows = []
            self._ops_catalog = {'tools': tools_rows,
                                 'builtins': [{'name': name, **doc}
                                              for name, doc in
                                              BUILTIN_DOCS.items()]}
        self.push({'type': 'ops_catalog', **self._ops_catalog})

    def _on_ops_task_template(self, payload=None) -> None:
        """按模板新建任务（动作 / 触发 / 保护原样复制 ✓）"""
        ops = self.ops_view()
        if ops is None:
            return
        data = payload or {}
        try:
            task = ops.add_from_template(str(data.get('template') or ''),
                                         str(data.get('name') or ''),
                                         bool(data.get('enabled')))
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'用模板新建失败：{error}',
                                            'warning'))
            return
        self.push({'type': 'ops_tasks', 'results': [],
                   'tasks': ops.task_snapshot()})
        self.push(_protocol.patch_toast(
            f"已按模板新建「{task.get('name')}」（默认停用，确认后点启用）",
            'success'))

    def _on_ops_task_export(self, payload=None) -> None:
        """导出任务 JSON（前端存文件 ✓）"""
        ops = self.ops_view()
        if ops is None:
            return
        data = ops.export_tasks()
        rows = data.get('tasks') or []
        self.push({'type': 'ops_task_export', 'count': len(rows),
                   'json': json.dumps(data, ensure_ascii=False, indent=1)})
        self.push_log(f'[定时] 已导出 {len(rows)} 个任务', 'info')

    def _on_ops_task_import(self, payload=None) -> None:
        """导入任务（`text` 为空 → 让用户选文件由前端读；这里只处理文本 ✓）"""
        ops = self.ops_view()
        if ops is None:
            return
        data = payload or {}
        text = str(data.get('text') or '')
        if not text.strip():
            self.push(_protocol.patch_toast(
                '导入：把导出的 JSON 粘进「导入任务」对话框（或改天做文件选择）',
                'info'))
            return
        try:
            result = ops.import_tasks(text, bool(data.get('overwrite')))
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'导入失败：{error}', 'warning'))
            return
        self.push({'type': 'ops_task_import_result',
                   'added': result.get('added') or [],
                   'skipped': result.get('skipped') or [],
                   'failed': result.get('failed') or []})
        self.push({'type': 'ops_tasks', 'results': [],
                   'tasks': ops.task_snapshot()})

    def _on_ops_holidays(self, payload=None) -> None:
        """手工维护休市日（`skip_holidays` 用 ✓）"""
        ops = self.ops_view()
        if ops is None:
            return
        data = payload or {}
        action = str(data.get('action') or 'toggle').lower()
        try:
            if action == 'add':
                result = ops.tasks.holidays.add(str(data.get('day') or ''))
            elif action == 'remove':
                result = ops.tasks.holidays.remove(str(data.get('day') or ''))
            else:
                result = ops.tasks.holidays.toggle(str(data.get('day') or ''))
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'休市日设置失败：{error}',
                                            'warning'))
            return
        self.push({'type': 'ops_holidays', 'days': result.get('days') or [],
                   'tasks': ops.task_snapshot()})
        self.push(_protocol.patch_toast(
            '休市日：' + ('、'.join(result.get('days') or []) or '（无）'),
            'success'))

    def _on_ops_notify_config(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        kind = str((payload or {}).get('kind') or 'wecom')
        block = ops.notifier.configure(
            kind, (payload or {}).get('values') or {})
        self.push({'type': 'ops_notify', 'kind': kind, 'values': block,
                   'notify': ops.notifier.snapshot()})
        self.push(_protocol.patch_toast('告警通道已保存', 'success'))

    def _on_ops_notify_test(self, payload=None) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        record = ops.notify('minibt desk 测试告警',
                            '这是一条测试消息；看到就说明通道可用 ✓',
                            level='info')
        ok = all(item.get('ok') for item in record.get('results') or [])
        self.push({'type': 'ops_notify', 'notify': ops.notifier.snapshot()})
        self.push(_protocol.patch_toast(
            '测试告警已发送' if ok else '测试告警部分失败（看明细）',
            'success' if ok else 'warning',
            detail='；'.join(f"{item.get('channel')}: {item.get('detail')}"
                            for item in record.get('results') or [])))

    def _on_ops_version_snapshot(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        path = str((payload or {}).get('path') or '')
        try:
            record = ops.versions.snapshot(
                path, str((payload or {}).get('note') or ''))
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'版本快照失败：{error}',
                                            'warning'))
            return
        self.push({'type': 'ops_versions', 'path': path,
                   'items': ops.versions.items(path)})
        self.push(_protocol.patch_toast(
            f"已保存版本 {record.get('version')}", 'success'))

    def _on_ops_versions(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        path = str((payload or {}).get('path') or '')
        self.push({'type': 'ops_versions', 'path': path,
                   'items': ops.versions.items(path)})

    def _on_ops_version_rollback(self, payload) -> None:
        ops = self.ops_view()
        if ops is None:
            return
        path = str((payload or {}).get('path') or '')
        try:
            result = ops.versions.rollback(
                path, str((payload or {}).get('version') or ''))
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'回滚失败：{error}', 'warning'))
            return
        self.push({'type': 'ops_versions', 'path': path,
                   'items': ops.versions.items(path)})
        self.push(_protocol.patch_toast(
            f"已回滚到 {result.get('version')}", 'success'))

    COMMANDS: ClassVar[dict[str, str]] = {
        'ops': '_on_ops',
        'ops_token_issue': '_on_ops_token_issue',
        'ops_token_revoke': '_on_ops_token_revoke',
        'ops_token_revoke_all': '_on_ops_token_revoke_all',
        'ops_task_add': '_on_ops_task_add',
        'ops_task_update': '_on_ops_task_update',
        'ops_task_history': '_on_ops_task_history',
        'ops_holidays': '_on_ops_holidays',
        'ops_catalog': '_on_ops_catalog',
        'ops_alert_rules': '_on_ops_alert_rules',
        'ops_equity': '_on_ops_equity',
        'ops_alert_log': '_on_ops_alert_log',
        'ops_alert_log_clear': '_on_ops_alert_log_clear',
        'ops_task_template': '_on_ops_task_template',
        'ops_task_export': '_on_ops_task_export',
        'ops_task_import': '_on_ops_task_import',
        'ops_task_remove': '_on_ops_task_remove',
        'ops_task_toggle': '_on_ops_task_toggle',
        'ops_task_run': '_on_ops_task_run',
        'ops_notify_config': '_on_ops_notify_config',
        'ops_notify_test': '_on_ops_notify_test',
        'ops_version_snapshot': '_on_ops_version_snapshot',
        'ops_version_rollback': '_on_ops_version_rollback',
        'ops_versions': '_on_ops_versions',
    }
