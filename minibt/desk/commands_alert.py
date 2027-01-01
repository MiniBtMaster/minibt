# -*- coding: utf-8 -*-
"""价格预警 / 本地预警命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from . import protocol as _protocol
from .alert_series import AlertSeriesCache
from .app_helpers import _alert_crossed
from .feeds import pick_feed
from .values import _num_local

__all__ = ['AlertCommands']


class AlertCommands:
    COMMANDS = {
        'clear_alerts': '_on_clear_alerts',
        'alerts': '_on_alerts',
        'alert_template': '_on_alert_template',
        'alert_state': '_on_alert_state',
        'add_alert': '_on_add_alert',
        'drop_alert': '_on_drop_alert',
        'local_alerts': '_on_local_alerts',
        'local_alerts_save': '_on_local_alerts_save',
    }

    def _on_alert_template(self, payload=None) -> None:
        """批量预警模板：list / save / delete / apply / default / import ✓"""
        from . import user_prefs as _prefs
        payload = payload or {}
        action = str(payload.get('action') or 'list').strip().lower()
        if action == 'save':
            name = str(payload.get('name') or '').strip()
            rule = payload.get('rule')
            if not name or not isinstance(rule, dict):
                self.push(_protocol.patch_toast(
                    '保存预警模板需要 name 与 rule', 'warning'))
                return
            allowed = ('cycle', 'cross', 'offset_pct', 'action', 'qty',
                       'message', 'repeat', 'repeat_interval',
                       'notify_channels')
            clean = {}
            for key in allowed:
                if key in rule and rule.get(key) is not None:
                    clean[key] = rule.get(key)
            if 'notify_channels' in clean:
                raw_channels = clean.get('notify_channels')
                if isinstance(raw_channels, list):
                    allowed_channels = ('sound', 'desktop', 'ops')
                    clean['notify_channels'] = [
                        str(item).strip().lower() for item in raw_channels
                        if str(item).strip().lower() in allowed_channels]
                else:
                    clean.pop('notify_channels', None)
            default_flag = payload.get('default')
            if default_flag is None and 'default' in rule:
                default_flag = rule.get('default')
            _prefs.save_alert_template(name, clean,
                                       default=None if default_flag is None
                                       else bool(default_flag))
            self.push_log(f'[预警] 已保存批量预警模板：{name}', 'info')
            self.push(_protocol.patch_toast(f'已保存预警模板：{name}',
                                            'success'))
            items = self._alert_template_list()
            self.push({'type': 'alert_templates', 'items': items})
            self._push_alerts()
            return
        if action in ('default', 'set_default'):
            name = str(payload.get('name') or '').strip()
            if not name or not _prefs.set_default_alert_template(name):
                self.push(_protocol.patch_toast(
                    f'预警模板不存在：{name}', 'warning'))
                return
            self.push_log(f'[预警] 默认批量预警模板：{name}', 'info')
            self.push(_protocol.patch_toast(f'已设为默认模板：{name}',
                                            'success'))
            items = self._alert_template_list()
            self.push({'type': 'alert_templates', 'items': items})
            return
        if action == 'import':
            raw_items = payload.get('items')
            if not isinstance(raw_items, list):
                self.push(_protocol.patch_toast(
                    '导入预警模板需要 items 列表', 'warning'))
                return
            result = _prefs.import_alert_templates(
                raw_items, replace=bool(payload.get('replace')))
            if not result.get('ok'):
                self.push(_protocol.patch_toast(
                    str(result.get('error') or '导入失败'), 'warning'))
                return
            count = int(result.get('count') or 0)
            total = int(result.get('total') or 0)
            self.push_log(
                f'[预警] 已导入 {count} 个批量预警模板（共 {total} 个）', 'info')
            self.push(_protocol.patch_toast(
                f'已导入 {count} 个模板（共 {total} 个）', 'success'))
            items = self._alert_template_list()
            self.push({'type': 'alert_templates', 'items': items})
            return
        if action in ('delete', 'drop'):
            name = str(payload.get('name') or '').strip()
            if not name or not _prefs.delete_alert_template(name):
                self.push(_protocol.patch_toast(
                    f'预警模板不存在：{name}', 'warning'))
                return
            items = self._alert_template_list()
            self.push({'type': 'alert_templates', 'items': items})
            self._push_alerts()
            return
        if action == 'apply':
            name = str(payload.get('name') or '').strip()
            template = next((item for item in self._alert_template_list()
                             if str(item.get('name') or '') == name), None)
            if template is None:
                self.push(_protocol.patch_toast(
                    f'预警模板不存在：{name}', 'warning'))
                return
            rule = dict(template.get('rule') or {})
            symbols = [str(item) for item in (payload.get('symbols') or [])
                       if str(item or '')]
            cross = '下穿' if str(rule.get('cross') or '') == '下穿' \
                else '上穿'
            try:
                offset = float(rule.get('offset_pct') or 0.0)
            except (TypeError, ValueError):
                offset = 0.0
            try:
                cycle = max(1, int(rule.get('cycle') or 60))
            except (TypeError, ValueError):
                cycle = 60
            action_name = str(rule.get('action') or 'none').lower()
            if action_name not in ('none', 'buy', 'sell', 'close'):
                action_name = 'none'
            try:
                qty = max(1, int(rule.get('qty') or 1))
            except (TypeError, ValueError):
                qty = 1
            raw_channels = rule.get('notify_channels')
            notify_channels = None
            if isinstance(raw_channels, list):
                allowed_channels = ('sound', 'desktop', 'ops')
                notify_channels = [
                    str(item).strip().lower() for item in raw_channels
                    if str(item).strip().lower() in allowed_channels]
            page = str(payload.get('page') or '')
            cell = payload.get('cell')
            created = 0
            skipped = 0
            for symbol in symbols:
                last = self._alert_last_price(symbol, {
                    'symbol': symbol, 'page': page, 'account': '',
                    'cell': cell})
                try:
                    base_price = float(last or 0)
                except (TypeError, ValueError):
                    base_price = 0.0
                if base_price <= 0:
                    skipped += 1
                    continue
                factor = 1.0 if cross == '上穿' else -1.0
                alert_price = base_price * (1.0 + factor * offset / 100.0)
                if alert_price <= 0:
                    skipped += 1
                    continue
                alert_payload = {
                    'symbol': symbol, 'price': alert_price, 'cross': cross,
                    'cycle': cycle, 'action': action_name, 'qty': qty,
                    'message': str(rule.get('message') or '')
                    or f'批量预警 {cross} {offset:g}%',
                    'repeat': bool(rule.get('repeat')),
                    'repeat_interval': int(rule.get('repeat_interval') or 0),
                    'page': page, 'cell': cell, '_silent': True,
                }
                if notify_channels is not None:
                    alert_payload['notify_channels'] = list(notify_channels)
                self._on_add_alert(alert_payload)
                created += 1
            self.push_log(
                f'[预警] 模板 {name} 批量创建 {created} 条'
                + (f'，跳过 {skipped} 个无报价品种' if skipped else ''), 'info')
            self.push(_protocol.patch_toast(
                f'已按模板 {name} 创建 {created} 条预警',
                'success' if created else 'warning'))
            self._push_alerts()
            return
        self.push({'type': 'alert_templates',
                   'items': self._alert_template_list()})


    def _on_alert_state(self, payload) -> None:
        """预警暂停 / 恢复 / 删除（右侧预警面板 ✓）"""
        payload = payload or {}
        action = str(payload.get('action') or payload.get('state')
                     or '').strip().lower()
        alert_id = payload.get('id')
        ids = payload.get('ids')
        if (action in ('batch_edit', 'batch_update')
                and isinstance(ids, (list, tuple))):
            self._batch_edit_alerts(ids, payload.get('edit') or {})
            return
        if action in ('batch_undo', 'undo_batch'):
            self._undo_batch_edit_alerts()
            return
        if action in ('batch_redo', 'redo_batch'):
            self._redo_batch_edit_alerts()
            return
        if action in ('delete', 'drop'):
            self._on_drop_alert({'id': alert_id})
            return
        target = None
        for item in self.alerts:
            if str(item.get('id')) == str(alert_id):
                target = item
                break
        if target is None:
            self._push_alerts()
            return
        if action in ('pause', 'paused'):
            target['paused'] = True
        elif action in ('mute', 'snooze'):
            try:
                minutes = max(1, int(float(
                    payload.get('minutes') or payload.get('duration')
                    or 15)))
            except (TypeError, ValueError):
                minutes = 15
            target['muted_until'] = time.time() + minutes * 60
            target['muted_minutes'] = minutes
        elif action in ('unmute', 'unmute_all'):
            target.pop('muted_until', None)
            target.pop('muted_minutes', None)
        elif action in ('ack', 'acknowledge', 'confirm'):
            target['acknowledged_at'] = time.time()
        elif action in ('resume', 'active', 'restart'):
            target['paused'] = False
            target['fired'] = False
            target['expired'] = False
            target.pop('triggered_bar', None)
            target.pop('_live_baseline', None)
            target.pop('muted_until', None)
            target.pop('muted_minutes', None)
            target['prev'] = None
            target['_prev_target'] = None
            target.pop('_touch_count', None)
            target.pop('_breakout_count', None)
            target['drawing_missing'] = False
            target['triggered_at'] = None
            target['last_fired_at'] = None
            target['acknowledged_at'] = None
        self._prune_alert_series_cache()
        self._save_alerts()
        self._push_alerts()


    def _on_add_alert(self, payload) -> None:
        """加 / 改一条预警（方向 / 到期 / 重复 / 消息 / 动作 / 手数 ✓）"""
        payload = payload or {}
        edit_id = payload.get('id')
        target = None
        if edit_id is not None and edit_id != '':
            for item in self.alerts:
                if str(item.get('id')) == str(edit_id):
                    target = item
                    break
        symbol = str(payload.get('symbol')
                     or (target.get('symbol') if target else '') or '')
        signal_spec = payload.get('signal')
        kind_name = str(payload.get('kind') or '').lower()
        is_signal = kind_name == 'signal' or isinstance(signal_spec, dict)
        is_indicator = kind_name == 'indicator_line'
        is_drawing = kind_name == 'drawing'
        preserve_kind = str(payload.get('preserve_kind') or '').lower()
        if target is not None and preserve_kind in ('signal',
                                                     'indicator_line',
                                                     'drawing'):
            kind_name = preserve_kind
            is_signal = preserve_kind == 'signal'
            is_indicator = preserve_kind == 'indicator_line'
            is_drawing = preserve_kind == 'drawing'
        elif target is not None and not kind_name:
            old_kind = str(target.get('kind') or 'price')
            kind_name = old_kind
            is_signal = old_kind == 'signal'
            is_indicator = old_kind == 'indicator_line'
            is_drawing = old_kind == 'drawing'
        price = payload.get('price')
        try:
            price = float(price or 0)
        except (TypeError, ValueError):
            price = 0.0
        if not is_signal and not is_indicator and not is_drawing:
            if price <= 0:
                self.push(_protocol.patch_toast('预警价格不合法', 'warning'))
                return
        if not symbol:
            return
        action_map = {'买': 'buy', '卖': 'sell', '平': 'close',
                      'buy': 'buy', 'sell': 'sell', 'close': 'close'}
        action = action_map.get(str(payload.get('action') or '无操作'),
                                'none')
        try:
            expire = int(payload.get('expire') or 0)
        except (TypeError, ValueError):
            expire = 0
        repeat = bool(payload.get('repeat',
                                  target.get('repeat') if target else False))
        interval_raw = payload.get('repeat_interval')
        if interval_raw is None and payload.get('min_interval') is not None:
            interval_raw = payload.get('min_interval')
            if 'repeat' not in payload:
                try:
                    repeat = repeat or int(interval_raw or 0) > 0
                except (TypeError, ValueError):
                    ...
        if interval_raw is None and target is not None:
            interval_raw = target.get('repeat_interval')
        try:
            repeat_interval = max(0, int(interval_raw or 0))
        except (TypeError, ValueError):
            repeat_interval = 0
        if not repeat:
            repeat_interval = 0
        page = str(payload.get('page') or '')
        cell = payload.get('cell')
        try:
            cell_index = int(cell) if cell is not None else None
        except (TypeError, ValueError):
            cell_index = None
        cycle_raw = payload.get('cycle')
        if cycle_raw is None and target is not None:
            cycle_raw = target.get('cycle')
        try:
            alert_cycle = max(0, int(float(cycle_raw or 0)))
        except (TypeError, ValueError):
            alert_cycle = 0
        now = time.time()
        if target is None:
            self._alert_seq += 1
            account = self._alert_account_of(page, symbol, cell_index)
            target = {
                'id': self._alert_seq, 'symbol': symbol,
                'fired': False, 'paused': False, 'expired': False,
                'created_at': now, 'prev': None, 'triggered_at': None,
                'last_fired_at': None, 'repeat_count': 0,
                'page': page, 'cell': cell_index, 'account': account,
            }
            self.alerts.append(target)
        else:
            if page:
                target['page'] = page
            if cell is not None:
                target['cell'] = cell_index
            if payload.get('account'):
                target['account'] = str(payload.get('account') or '')
            target['symbol'] = symbol
            target['paused'] = False
            target['fired'] = False
            target['expired'] = False
            target['prev'] = None
            target['triggered_at'] = None
            target['last_fired_at'] = None
            target.pop('triggered_bar', None)
            target.pop('_live_baseline', None)
        target.update({
            'price': price,
            'cross': str(payload.get('cross') or '穿过'),
            'action': action,
            'qty': max(1, int(payload.get('qty') or 1)),
            'message': str(payload.get('message') or ''),
            'line': bool(payload.get('line', not is_drawing)),
            'expires_at': (now + expire) if expire else None,
            'repeat': repeat,
            'repeat_interval': repeat_interval,
            'cycle': alert_cycle,
        })
        if is_signal:
            spec = dict(signal_spec or (target.get('signal') or {}))
            target.update({
                'kind': 'signal',
                'key': str(payload.get('key') or spec.get('key') or
                           target.get('key') or ''),
                'signal': spec,
                'op': str(payload.get('op') or target.get('op')
                           or 'buy').lower(),
                'price': 0.0,
                'cross': '信号',
            })
        elif is_indicator:
            target.update({
                'kind': 'indicator_line',
                'indicator': str(payload.get('indicator')
                                 or target.get('indicator') or ''),
                'instance': str(payload.get('instance')
                                or target.get('instance') or ''),
                'indicator_label': str(
                    payload.get('indicator_label')
                    or target.get('indicator_label') or ''),
                'line_key': str(payload.get('line_key')
                                or target.get('line_key') or ''),
                'line_label': str(payload.get('line_label')
                                  or target.get('line_label') or ''),
                'params': str(payload.get('params')
                              or target.get('params') or ''),
            })
        elif is_drawing:
            drawing_id = str(payload.get('drawing_id')
                             or target.get('drawing_id') or '')
            if not drawing_id:
                self.push(_protocol.patch_toast(
                    '画线预警缺少 drawing_id', 'warning'))
                return
            drawing_type = str(payload.get('drawing_type')
                               or target.get('drawing_type') or '')
            target.update({
                'kind': 'drawing',
                'drawing_id': drawing_id,
                'drawing_key': str(payload.get('drawing_key')
                                   or target.get('drawing_key') or ''),
                'drawing_type': drawing_type,
                'drawing_label': str(payload.get('drawing_label')
                                     or target.get('drawing_label') or ''),
                'drawing_level': str(payload.get('drawing_level')
                                     or target.get('drawing_level')
                                     or 'poc').lower(),
                'drawing_condition': str(payload.get('drawing_condition')
                                         or target.get('drawing_condition')
                                         or 'cross').lower(),
                'touch_count': max(1, int(payload.get('touch_count')
                                          or target.get('touch_count') or 1)),
                'breakout_horizon': (
                    int(payload.get('breakout_horizon')
                        or target.get('breakout_horizon') or 5)
                    if int(payload.get('breakout_horizon')
                           or target.get('breakout_horizon') or 5)
                    in (5, 10, 20) else 5),
                'breakout_min_pct': float(
                    payload.get('breakout_min_pct')
                    if payload.get('breakout_min_pct') is not None
                    else target.get('breakout_min_pct') or 0.5),
            })
            target.pop('drawing_missing', None)
            target['_prev_target'] = None
        else:
            target['kind'] = 'price'
        raw_conditions = payload.get('conditions')
        if isinstance(raw_conditions, list):
            ctx = {'symbol': symbol,
                   'page': str(target.get('page') or ''),
                   'cell': target.get('cell'),
                   'account': str(target.get('account') or '')}
            cleaned = []
            for raw in raw_conditions:
                cond = self._normalize_alert_condition(raw, ctx)
                if cond is not None:
                    cleaned.append(cond)
                if len(cleaned) >= 8:
                    break
            target['conditions'] = cleaned
        elif 'conditions' not in target:
            target['conditions'] = []
        logic = str(payload.get('cond_logic')
                    or target.get('cond_logic') or 'and').strip().lower()
        target['cond_logic'] = 'or' if logic == 'or' else 'and'
        channels = payload.get('notify_channels')
        if isinstance(channels, list):
            allowed_channels = ('sound', 'desktop', 'ops')
            target['notify_channels'] = [
                str(item).strip().lower() for item in channels
                if str(item).strip().lower() in allowed_channels]
        elif 'notify_channels' in payload and channels is None:
            target.pop('notify_channels', None)
        account = str(target.get('account') or '')
        target['account_label'] = self._alert_account_label(symbol, account)
        self._prune_alert_series_cache()
        self._save_alerts()
        silent = bool(payload.get('_silent'))
        if not silent:
            if is_drawing:
                target_text = (f'画线 {target.get("drawing_label") or "画线"}'
                               f' {target["cross"]}')
            else:
                target_text = f'{target["cross"]} {price}'
            self.push_log(
                f'[预警] {"修改" if edit_id else "新增"} {symbol} '
                f'{target_text}'
                f'（{target["action"]} {target["qty"]} 手'
                f'{ " · 重复" if repeat else "" }）'
                f' → 触发账户：{target["account_label"] or "—"}', 'info')
            self.push(_protocol.patch_toast(
                (f'已修改预警：{symbol}' if edit_id
                 else f'已加预警：{symbol} {target_text}')
                + (f'（触发按 {target["account_label"]} 下单）'
                   if target['account_label'] else ''), 'success'))
        self._push_alerts(symbol)


    def _on_drop_alert(self, payload) -> None:
        payload = payload or {}
        ids = payload.get('ids')
        if isinstance(ids, (list, tuple)):
            drop = {item for item in ids if item is not None}
            before = len(self.alerts)
            self.alerts = [item for item in self.alerts
                           if item.get('id') not in drop]
            if len(self.alerts) != before:
                self.push_log(
                    f'已批量删除 {before - len(self.alerts)} 条预警', 'info')
        else:
            alert_id = payload.get('id')
            self.alerts = [item for item in self.alerts
                           if item.get('id') != alert_id]
        self._prune_alert_series_cache()
        self._save_alerts()
        self._push_alerts()


    def _on_local_alerts(self, payload=None) -> None:
        """按本地 CSV 加载已保存的预警 ✓"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        try:
            from . import user_prefs as _prefs
            items = _prefs.local_alerts(symbol)
        except Exception:                                    # noqa: BLE001
            items = []
        self.push({'type': 'local_alerts', 'symbol': symbol,
                   'items': items})


    def _on_local_alerts_save(self, payload=None) -> None:
        """本地图表预警保存（按 CSV 分开，和实时预警互不覆盖 ✓）"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        items = payload.get('items')
        if not symbol or not isinstance(items, list):
            return
        try:
            from . import user_prefs as _prefs
            _prefs.save_local_alerts(symbol, items)
        except Exception as error:                           # noqa: BLE001
            self.push_log(f'本地预警保存失败：{error!r}', 'warning')

    def _on_alerts(self, payload) -> None:
        """前端要预警列表（打开 tab / 对话框时 ✓）"""
        payload = payload or {}
        if payload.get('trade_plan_action'):
            self._apply_trade_plan(payload)
        elif payload.get('sync_position'):
            self._sync_position_brackets(payload)
        self._push_alerts(str(payload.get('symbol') or ''))


    def _on_clear_alerts(self, payload=None) -> None:
        """右键「清除预警」：清空该 desk 的全部预警 ✓"""
        self.alerts = []
        cache = getattr(self, '_alert_series_cache', None)
        if cache is not None:
            try:
                cache.clear()
            except Exception:                                    # noqa: BLE001
                ...
        self._save_alerts()
        self._push_alerts()
        self.push_log('已清除全部价格预警', 'info')

    @staticmethod
    def _alert_check_budget() -> float:
        """每拍预警检查预算（秒；生产默认 0.25s，测试默认不限）✓

        预警多 / 带指标·公式·画线时，单拍全部同步检查会造成尖峰；超预算时
        本拍停下、游标轮转到下一条，下一拍继续（不丢预警，最多延后 1~2 拍）✓
        """
        raw = str(os.environ.get('MINIBT_DESK_ALERT_BUDGET') or '').strip()
        if raw:
            try:
                return max(0.0, float(raw))
            except (TypeError, ValueError):
                return 0.25
        if os.environ.get('PYTEST_CURRENT_TEST'):
            return 0.0
        return 0.25

    def check_alerts(self) -> None:
        """每拍检查：按**方向**（穿过/上穿/下穿）+ **到期** / 重复触发 ✓

        A8：只在 **live 已闭合 bar** 上评估；回放 / 历史 / 恢复期只建基线不误报；
        同一 bar 的触发标记随告警落盘，重启后不重复通知 ✓
        """
        if not self.alerts:
            return
        from . import alert_liveness as _alert_live
        now = time.time()
        changed = False
        saw_bar_context = False
        all_alerts = list(self.alerts)
        total_alerts = len(all_alerts)
        cursor = int(getattr(self, '_alert_cursor', 0) or 0) % total_alerts
        if cursor:
            all_alerts = all_alerts[cursor:] + all_alerts[:cursor]
        budget = self._alert_check_budget()
        started_at = time.monotonic()
        processed = 0
        incomplete = False
        self._alert_formula_tick_cache = {}
        for alert in all_alerts:
            if (budget > 0 and processed > 0
                    and time.monotonic() - started_at > budget):
                incomplete = True
                break
            processed += 1
            if alert.get('paused'):
                continue
            muted_until = float(alert.get('muted_until') or 0)
            if muted_until and now < muted_until:
                continue
            if muted_until and now >= muted_until:
                alert.pop('muted_until', None)
                alert.pop('muted_minutes', None)
                changed = True
            repeat = bool(alert.get('repeat'))
            if alert.get('fired') and not repeat:
                continue
            if repeat and alert.get('fired'):
                alert['fired'] = False
            symbol = str(alert.get('symbol') or '')
            expires_at = alert.get('expires_at')
            if expires_at and now >= float(expires_at):
                alert['fired'] = True
                alert['expired'] = True
                alert['triggered_at'] = now
                changed = True
                self._record_alert_event(alert, 'expired', None)
                self.push_log(f'[预警] {alert["symbol"]} 预警已过期', 'info')
                continue
            info = self._alert_symbol_info(alert)
            if int(alert.get('cycle') or 0) > 0:
                series_info = self._alert_series_info(alert)
                if series_info is not None:
                    info = series_info
            page = str(alert.get('page') or '')
            replay = bool(self.is_replaying(symbol)
                          or (page.startswith('local')
                              and bool(getattr(self, '_local_replay_active',
                                               False))))
            gate = _alert_live.alert_live_gate(
                alert, info, replay=replay,
                history_loading=bool((info or {}).get('_history_loading')),
                recovery=bool(getattr(self, '_alert_warmup', False)),
                now=now)
            if _alert_live.info_bar_time(info) > 0:
                saw_bar_context = True
            if not gate.get('allow'):
                prime_key = str(gate.get('prime_key') or gate.get('reason')
                                or '')
                if gate.get('primed') and prime_key:
                    if alert.get('_live_baseline') != prime_key:
                        alert['_live_baseline'] = prime_key
                        self._alert_prime_baseline(alert)
                continue
            alert.pop('_live_baseline', None)
            cooldown = max(0.0, float(alert.get('repeat_interval') or 0))
            last_fired = float(alert.get('last_fired_at') or 0)
            in_cooldown = bool(
                repeat and last_fired and cooldown > 0
                and now - last_fired < cooldown)
            primary_hit, last = self._alert_condition_hit(alert, alert)
            conditions = [cond for cond in (alert.get('conditions') or [])
                          if isinstance(cond, dict)]
            if not conditions:
                if not primary_hit:
                    continue
            else:
                logic = ('or' if str(alert.get('cond_logic') or 'and')
                         .lower() == 'or' else 'and')
                hits = [primary_hit]
                lasts = [last]
                for cond in conditions:
                    cond_hit, cond_last = self._alert_condition_hit(
                        alert, cond)
                    hits.append(cond_hit)
                    lasts.append(cond_last)
                if not (all(hits) if logic == 'and' else any(hits)):
                    continue
                if last is None:
                    for value in lasts[1:]:
                        if value is not None:
                            last = value
                            break
            if in_cooldown:
                continue
            if repeat:
                alert['fired'] = False
                alert['triggered_at'] = now
                alert['last_fired_at'] = now
                alert['repeat_count'] = int(alert.get('repeat_count') or 0) + 1
            else:
                alert['fired'] = True
                alert['triggered_at'] = now
                if gate.get('bar_key'):
                    # ★ A8：同 bar 触发标记随预警落盘 → 重启不重复通知 ✓
                    alert['triggered_bar'] = str(gate.get('bar_key'))
            changed = True
            is_drawing = str(alert.get('kind') or '') == 'drawing'
            fire_price = (alert.get('_hit_price')
                          if is_drawing else alert.get('price'))
            if is_drawing and fire_price is not None:
                try:
                    alert['price'] = float(fire_price)
                except (TypeError, ValueError):
                    pass
            summary = self._alert_condition_summary(alert)
            combo = bool(conditions)
            event = self._record_alert_event(
                alert, 'fired', last,
                fire_price if is_drawing else None)
            if alert.get('kind') == 'signal':
                log_text = (
                    f'[预警] {symbol} 指标信号命中（{alert.get("key")} '
                    f'→ {alert.get("op")}，最新 {last}）')
            elif is_drawing:
                label = (alert.get('drawing_label')
                         or alert.get('drawing_type') or '画线')
                log_text = (f'[预警] {symbol} 画线 {label} 触发'
                            f'（画线价 {fire_price}，最新 {last}）')
                # O8 画线触发附带事件统计（触碰 / 距离 / 突破后表现）✓
                try:
                    from . import drawing_alerts as _da_stats
                    key = str(alert.get('drawing_key') or '')
                    did = str(alert.get('drawing_id') or '')
                    saved = {}
                    if key and did:
                        from . import drawings as _drawings_mod
                        for row in (_drawings_mod.get(key) or []):
                            if isinstance(row, dict) and str(
                                    row.get('id') or '') == did:
                                saved = row
                                break
                    bars = self._alert_drawing_bars(alert)
                    stats = self._alert_drawing_stats_cached(
                        alert, saved, bars)
                    if stats:
                        alert['last_stats'] = stats
                        log_text += f' · 统计：{stats["summary"]}'
                except Exception:                            # noqa: BLE001
                    ...
                alert.pop('_hit_price', None)
            else:
                log_text = (f'[预警] {symbol} 到价 {alert["price"]}'
                            f'（最新 {last}）')
            # ★ 2026-12-25：这条预警用的源是**延迟**的（Yahoo 15~30 分钟）→
            #   文案里必须说清，别让人以为「实时价到这个数了」✗
            delay_note = self._alert_delay_note(symbol)
            if delay_note:
                log_text += ' · ' + delay_note
            if combo:
                log_text += f' · 组合条件：{summary}'
            self.push_log(log_text, 'warning')
            channels = alert.get('notify_channels')
            if isinstance(channels, list):
                channel_set = {str(item).strip().lower()
                               for item in channels}
            else:
                channel_set = None
            notify_ops = ('ops' in channel_set) if channel_set is not None \
                else True
            notify_sound = ('sound' in channel_set) \
                if channel_set is not None \
                else self._alert_pref_bool('alert_sound', True)
            notify_desktop = ('desktop' in channel_set) \
                if channel_set is not None \
                else self._alert_pref_bool('alert_desktop', True)
            # ★ v1.3.7-92：预警也推手机（规则里可关 ✓）
            try:
                _ops = self.ops_view() if notify_ops else None
                if _ops is not None:
                    notify_text = (
                        f'指标信号 {alert.get("key")} → {alert.get("op")}'
                        if alert.get('kind') == 'signal'
                        else (f'画线 {alert.get("drawing_label") or "画线"}'
                              f'（画线价 {fire_price}，最新 {last}）'
                              if is_drawing
                              else f'到价 {alert.get("price")}（最新 {last}）'))
                    if delay_note:
                        notify_text += f' · {delay_note}'
                    if combo:
                        notify_text += f' · {summary}'
                    _ops.notify_rule(
                        'price_alert',
                        f'预警触发：{symbol}', notify_text,
                        key=str(alert.get('id') or symbol), symbol=symbol)
            except Exception:                                # noqa: BLE001
                ...
            # ★ 桌面通知 + 声音（窗口不在前台时；前台由前端 beep / toast）
            try:
                from . import notify as _notify
                if _notify.price_alert_dnd_active():
                    notify_sound = False
                    notify_desktop = False
                _notify.notify_price_alert(
                    self,
                    {'id': alert.get('id'), 'symbol': symbol,
                     'title': '重复触发' if repeat else '预警触发',
                     'detail': ((f'画线 {alert.get("drawing_label") or "画线"}'
                                 f'（画线价 {fire_price}，最新 {last}）'
                                 if is_drawing else
                                 f'到价 {alert.get("price")}'
                                 f'（最新 {last}）')
                                + (f' · {delay_note}' if delay_note else ''))},
                    sound=bool(notify_sound),
                    desktop=bool(notify_desktop))
            except Exception:                                # noqa: BLE001
                ...
            try:
                if isinstance(event, dict):
                    event['delivery'] = {
                        'ops': bool(notify_ops),
                        'sound': bool(notify_sound),
                        'desktop': bool(notify_desktop),
                    }
            except Exception:                                # noqa: BLE001
                ...
            oco_group = str(alert.get('oco_group') or '')
            oco_cancelled = False
            if oco_group and not repeat:
                for other in self.alerts:
                    if other is alert:
                        continue
                    if str(other.get('oco_group') or '') != oco_group:
                        continue
                    if other.get('paused'):
                        continue
                    other['paused'] = True
                    other['oco_cancelled'] = True
                    changed = True
                    oco_cancelled = True
                if oco_cancelled:
                    self.push_log(
                        f'[OCO] {symbol} 交易计划一腿已触发，其它括号预警自动暂停',
                        'info')
            self.push({'type': 'alert_fired', 'id': alert['id'],
                       'symbol': symbol,
                       'oco_group': oco_group,
                       'auto_order': bool(alert.get('auto_order')),
                       'oco_cancelled': oco_cancelled,
                       'price': fire_price if is_drawing else alert['price'],
                       'last': last,
                       'kind': alert.get('kind') or 'price',
                       'drawing_id': alert.get('drawing_id') or '',
                       'drawing_label': alert.get('drawing_label') or '',
                       'stats': alert.get('last_stats') or None,
                       'action': alert.get('action') or 'none',
                       'decimals': self.decimals_of(symbol),
                       'message': alert.get('message') or '',
                       'repeat': repeat,
                       'repeat_interval': int(
                           alert.get('repeat_interval') or 0),
                       'condition_summary': summary if combo else '',
                       'cond_logic': ('or' if str(
                           alert.get('cond_logic') or 'and').lower() == 'or'
                           else 'and'),
                       'conditions': [
                           {'text': self._alert_condition_text(cond),
                            'last': cond.get('prev')}
                           for cond in conditions] if combo else [],
                       # ★ 下单要落到**创建预警那一页 / 那一格**的账户 ✓
                       'page': alert.get('page') or '',
                       'cell': alert.get('cell'),
                       'account': alert.get('account') or '',
                       'account_label': alert.get('account_label')
                       or self._alert_account_label(
                           symbol, str(alert.get('account') or '')),
                       'qty': int(alert.get('qty') or 1)})
        self._alert_formula_tick_cache = None
        if incomplete and total_alerts:
            self._alert_cursor = (cursor + processed) % total_alerts
        else:
            self._alert_cursor = 0
        if (saw_bar_context and not incomplete
                and getattr(self, '_alert_warmup', False)):
            self._alert_warmup = False
        if changed:
            self._save_alerts()
        self._push_alerts()


    #: 海外新闻缓存过期时，最多多久补抓一次（秒）✓
    OVERSEAS_NEWS_EVERY = 300

    def _maybe_refresh_overseas(self, info_mod, stale: bool) -> None:
        """海外新闻缓存过期 → 后台补抓（关键词告警要扫它 ✓）

        只在 `stale` 时动手：缓存新鲜（或调用方给的不是缓存数据）就什么都不做，
        免得每次扫描都起线程 ✓
        """
        if not stale:
            return
        now = time.monotonic()
        if now - float(getattr(self, '_overseas_news_at', 0.0)) \
                < float(self.OVERSEAS_NEWS_EVERY):
            return
        self._overseas_news_at = now
        try:
            info_mod.refresh_news('overseas', limit=40)
        except Exception:                                    # noqa: BLE001
            ...

    def _watch_alerts(self) -> None:
        """资讯类告警：重要宏观临近 + 自选/持仓命中新闻 ✓ v1.3.7-94"""
        now = time.monotonic()
        if now - float(getattr(self, '_news_at', 0.0)) < self.NEWS_EVERY:
            return
        self._news_at = now
        ops = self.ops_view()
        if ops is None:
            return
        macro_rule = ops.alert_rules.get('news_macro')
        keyword_rule = ops.alert_rules.get('news_keyword')
        if not ((macro_rule or {}).get('enabled')
                or (keyword_rule or {}).get('enabled')):
            return
        try:
            from . import info as _info
        except Exception:                                    # noqa: BLE001
            return
        # ① 重要宏观临近
        if (macro_rule or {}).get('enabled'):
            try:
                ahead = float(macro_rule.get('threshold') or 15) * 60
                items = _info.calendar(days=1) or {}
                rows = items.get('items') or []
                # ★ v1.3.7-102：**缓存过期就不推**（旧日历不算"即时事件" ✓）
                if items.get('stale'):
                    rows = []
            except Exception:                                # noqa: BLE001
                rows = []
            today = time.strftime('%Y-%m-%d')
            for row in rows:
                if str(row.get('day') or '') != today:
                    continue
                level = str(row.get('importance_level') or '').lower()
                if int(row.get('importance') or 0) < 2 and level not in (
                        'high', 'medium'):
                    continue
                title = str(row.get('event') or row.get('title') or '')
                if not title:
                    continue
                clock = str(row.get('time') or '--:--')
                try:
                    hour, minute = [int(part) for part in clock.split(':')[:2]]
                except ValueError:
                    continue
                stamp = time.mktime(time.strptime(
                    f'{today} {hour:02d}:{minute:02d}', '%Y-%m-%d %H:%M'))
                delta = stamp - time.time()
                if 0 <= delta <= ahead:
                    source = str(row.get('source') or '')
                    detail = (f"{row.get('region') or ''} {clock} 开始"
                              f"（还有 {int(delta // 60)} 分钟）")
                    if source:
                        detail += f" · {source}"
                    ops.notify_rule(
                        'news_macro', f"宏观临近：{title}", detail,
                        key=str(row.get('id') or f'{clock}:{title}'))
        # ② 自选 / 持仓命中的新闻
        if (keyword_rule or {}).get('enabled'):
            try:
                watch = set(self._watch_symbols())
            except Exception:                                # noqa: BLE001
                watch = set()
            try:
                data = _info.news('flash', limit=40) or {}
                rows = list(data.get('items') or [])
            except Exception:                                # noqa: BLE001
                rows = []
            # ★ 2026-12-26：**海外新闻（英文，Yahoo Finance）也扫关键词** ——
            #   `overseas` 是独立口径的缓存；过期就顺手补抓一次（不阻断扫描 ✓）
            try:
                extra = _info.news('overseas', limit=40) or {}
                rows = rows + list(extra.get('items') or [])
                self._maybe_refresh_overseas(_info, bool(extra.get('stale')))
            except Exception:                                # noqa: BLE001
                ...
            # ★ v1.3.7-95：自定义关键词（不依赖自选 / 持仓）✓
            words = [str(item) for item in
                     ((ops.alert_rules.settings().get('keywords')) or [])]
            if words:
                seen_kw = getattr(self, '_kw_seen', None)
                if not isinstance(seen_kw, set):
                    # ★ v1.3.7-102：**首次扫描只做基线**（把缓存里的旧新闻记下、
                    #   不推）—— 告警只认"本次运行里新出现"的新闻 ✓
                    seen_kw = self._kw_seen = {
                        f"{row.get('id') or row.get('title')}"
                        for row in rows}
                    seen_kw_ready = False
                else:
                    seen_kw_ready = True
                counts = getattr(self, '_kw_count', None)
                if not isinstance(counts, dict):
                    counts = self._kw_count = {}
                for row in rows:
                    text = f"{row.get('title') or ''} "                            f"{row.get('summary') or ''}"
                    if not text.strip():
                        continue
                    for word in words:
                        if word.lower() not in text.lower():
                            continue
                        key = f"{row.get('id') or row.get('title')}"
                        if key in seen_kw:
                            continue
                        stamp = counts.get(word)
                        if stamp and time.time() - float(stamp[0]) < 600 and int(stamp[1]) >= 3:
                            continue                # 同词 10 分钟最多 3 条 ✓
                        counts[word] = [time.time(),
                                        1 + (int(stamp[1]) if stamp
                                             and time.time() - float(stamp[0])
                                             < 600 else 0)]
                        seen_kw.add(key)
                        if len(seen_kw) > 400:
                            seen_kw.clear()
                            seen_kw.add(key)
                        if not seen_kw_ready:
                            continue        # 基线里的旧新闻不推 ✓
                        ops.notify_rule(
                            'news_keyword',
                            f'关键词「{word}」：{row.get("title")}',
                            f"{row.get('source') or ''} "
                            f"{row.get('published') or ''}", key=key)
            try:
                rows = self._annotate_news_symbols(list(rows))
            except Exception:                                # noqa: BLE001
                ...
            if not watch:
                return                       # 没有自选 / 持仓 → 只看关键词 ✓
            seen = getattr(self, '_news_seen', None)
            if not isinstance(seen, set):
                # ★ v1.3.7-102：同样先做基线（缓存里已有的旧新闻不推 ✓）
                seen = self._news_seen = {
                    str(row.get('id') or row.get('title') or '')[:80]
                    for row in rows}
                seen_news_ready = False
            else:
                seen_news_ready = True
            for row in rows:
                symbol = str(row.get('symbol') or '')
                if not symbol or symbol not in watch:
                    continue
                key = str(row.get('id') or row.get('title') or '')[:80]
                if not key or key in seen:
                    continue
                seen.add(key)
                if not seen_news_ready:
                    continue                     # 基线不推 ✓
                if len(seen) > 400:
                    seen.clear()
                    seen.add(key)
                ops.notify_rule(
                    'news_keyword', f"资讯：{row.get('title')}",
                    f"{row.get('source') or ''} {row.get('published') or ''}"
                    f"（{symbol}）", key=key)


    def _alert_condition_hit(self, alert: dict,
                             cond: dict) -> tuple[bool, Any]:
        """判断单个预警条件是否命中（同时维护 `prev` 穿越基准）✓"""
        kind = str(cond.get('kind') or 'price').lower()
        if kind == 'formula':
            return self._alert_formula_hit(cond, alert)
        probe = dict(cond)
        for key in ('symbol', 'page', 'cell', 'account'):
            if probe.get(key) in (None, ''):
                probe[key] = alert.get(key)
        if kind == 'indicator_line':
            last = self._indicator_last_value(probe)
            if last is None:
                return False, None
            price = float(probe.get('price') or 0)
            prev = cond.get('prev')
            cond['prev'] = last
            return _alert_crossed(probe.get('cross') or '穿过', prev,
                                  last, price), last
        if kind == 'signal':
            hit, last = self._signal_alert_hit(probe)
            for cache_key in ('_sig', '_sig_checked'):
                if cache_key in probe:
                    cond[cache_key] = probe[cache_key]
            if not hit:
                return False, None
            cond['prev'] = last
            return True, last
        if kind == 'drawing':
            from . import drawing_alerts as _da
            symbol = str(probe.get('symbol') or '')
            last = self._alert_last_price(symbol, probe)
            if last is None:
                return False, None
            now_time, now_logical = self._alert_drawing_now(probe)
            if now_time is None:
                now_time = time.time()
            target_price = self._alert_drawing_price(
                probe, now_time, now_logical)
            if target_price is None:
                return False, None
            prev = cond.get('prev')
            prev_target = cond.get('_prev_target')
            cond['prev'] = last
            cond['_prev_target'] = target_price
            cond['_hit_price'] = target_price
            condition = str(cond.get('drawing_condition')
                            or probe.get('drawing_condition') or 'cross')
            if condition in ('touch', 'breakout', 'breakout_move'):
                key = str(cond.get('drawing_key')
                          or probe.get('drawing_key') or '')
                did = str(cond.get('drawing_id')
                          or probe.get('drawing_id') or '')
                row = None
                if key and did:
                    try:
                        from . import drawings as _drawings_mod
                        for item in (_drawings_mod.get(key) or []):
                            if isinstance(item, dict) and str(
                                    item.get('id') or '') == did:
                                row = item
                                break
                    except Exception:                        # noqa: BLE001
                        row = None
                bars = self._alert_drawing_bars(probe)
                stats = self._alert_drawing_stats_cached(probe, row, bars)
                if not stats:
                    return False, last
                if condition == 'touch':
                    threshold = max(1, int(cond.get('touch_count')
                                           or probe.get('touch_count') or 1))
                    count = int(stats.get('touchCount') or 0)
                    previous_count = cond.get('_touch_count')
                    cond['_touch_count'] = count
                    hit = count >= threshold and (
                        previous_count is None or count > previous_count)
                elif condition == 'breakout':
                    count = int(stats.get('breakoutCount') or 0)
                    previous_count = cond.get('_breakout_count')
                    cond['_breakout_count'] = count
                    hit = count >= 1 and (
                        previous_count is None or count > previous_count)
                else:
                    count = int(stats.get('breakoutCount') or 0)
                    previous_count = cond.get('_breakout_count')
                    cond['_breakout_count'] = count
                    fresh_breakout = count >= 1 and (
                        previous_count is None or count > previous_count)
                    horizon = int(cond.get('breakout_horizon')
                                  or probe.get('breakout_horizon') or 5)
                    horizon = horizon if horizon in (5, 10, 20) else 5
                    follow = stats.get(f'followThrough{horizon}')
                    threshold = abs(float(cond.get('breakout_min_pct')
                                           if cond.get('breakout_min_pct')
                                           is not None
                                           else probe.get(
                                               'breakout_min_pct') or 0.5))
                    hit = bool(fresh_breakout and follow is not None
                               and abs(float(follow)) >= threshold)
                return hit, last
            hit = _da.dynamic_crossed(
                probe.get('cross') or '穿过', prev, prev_target,
                float(last), float(target_price))
            return hit, last
        symbol = str(probe.get('symbol') or '')
        last = self._alert_last_price(symbol, probe)
        if last is None:
            return False, None
        price = float(probe.get('price') or 0)
        prev = cond.get('prev')
        cond['prev'] = last
        return _alert_crossed(probe.get('cross') or '穿过', prev,
                              last, price), last


    def _normalize_alert_condition(self, raw: Any,
                                   ctx: dict) -> dict | None:
        """高级告警附加条件：价格到价 / 指标线 / 指标信号 ✓"""
        if not isinstance(raw, dict):
            return None
        kind = str(raw.get('kind') or '').strip().lower()
        if kind not in ('price', 'indicator_line', 'signal', 'drawing',
                        'formula'):
            if raw.get('drawing_id'):
                kind = 'drawing'
            elif raw.get('expr') or raw.get('formula'):
                kind = 'formula'
            elif raw.get('line_key') or raw.get('indicator'):
                kind = 'indicator_line'
            elif raw.get('signal') or (raw.get('key') and raw.get('op')):
                kind = 'signal'
            else:
                kind = 'price'
        out: dict[str, Any] = {
            'kind': kind,
            'symbol': str(raw.get('symbol') or ctx.get('symbol') or ''),
            'page': str(raw.get('page') or ctx.get('page') or ''),
            'account': str(raw.get('account') or ctx.get('account') or ''),
        }
        cell = raw.get('cell', ctx.get('cell'))
        try:
            out['cell'] = int(cell) if cell is not None else None
        except (TypeError, ValueError):
            out['cell'] = None
        try:
            price = float(raw.get('price') or 0)
        except (TypeError, ValueError):
            price = 0.0
        if kind == 'price':
            if price <= 0:
                return None
            out.update({'price': price,
                        'cross': str(raw.get('cross') or '穿过')})
            return out
        if kind == 'formula':
            from . import alert_formula as _formula
            expr = str(raw.get('expr') or raw.get('formula') or '').strip()
            checked = _formula.validate_formula(expr)
            if not checked.get('ok'):
                return None
            out.update({'kind': 'formula', 'expr': checked['expr'],
                        'label': str(raw.get('label') or '')[:80]})
            return out
        if kind == 'drawing':
            drawing_id = str(raw.get('drawing_id') or '')
            if not drawing_id:
                return None
            out.update({
                'kind': 'drawing',
                'drawing_id': drawing_id,
                'drawing_key': str(raw.get('drawing_key')
                                   or ctx.get('drawing_key') or ''),
                'drawing_type': str(raw.get('drawing_type') or ''),
                'drawing_label': str(raw.get('drawing_label') or ''),
                'drawing_level': str(raw.get('drawing_level') or 'poc'),
                'drawing_condition': str(raw.get('drawing_condition')
                                         or 'cross'),
                'cross': str(raw.get('cross') or '穿过'),
                'price': price,
            })
            return out
        if kind == 'indicator_line':
            line_key = str(raw.get('line_key') or '')
            if not line_key:
                return None
            out.update({
                'price': price,
                'cross': str(raw.get('cross') or '穿过'),
                'indicator': str(raw.get('indicator') or ''),
                'instance': str(raw.get('instance') or ''),
                'indicator_label': str(raw.get('indicator_label') or ''),
                'line_key': line_key,
                'line_label': str(raw.get('line_label') or ''),
                'params': str(raw.get('params') or ''),
            })
            return out
        spec = raw.get('signal')
        spec = dict(spec) if isinstance(spec, dict) else {}
        key = str(raw.get('key') or spec.get('key') or '')
        if not key:
            return None
        out.update({
            'key': key,
            'op': str(raw.get('op') or 'buy').lower(),
            'signal': spec,
            'indicator_label': str(raw.get('indicator_label') or ''),
        })
        return out

    def _batch_edit_alerts(self, ids, edit) -> None:
        """预警中心批量修改动作 / 手数 / 通知通道 ✓"""
        wanted = {str(item) for item in (ids or []) if item is not None}
        if not wanted or not isinstance(edit, dict):
            self._push_alerts()
            return
        action_map = {'无操作': 'none', 'none': 'none', '': 'none',
                      'buy': 'buy', '买': 'buy', 'sell': 'sell', '卖': 'sell',
                      'close': 'close', '平': 'close'}
        undo_keys = self._alert_undo_fields(edit)
        before: dict[str, dict] = {}
        updated = 0
        for item in self.alerts or []:
            if str(item.get('id')) not in wanted:
                continue
            item_before = (self._alert_field_snapshot(item, undo_keys)
                           if undo_keys else {})
            changed = False
            if 'action' in edit:
                mapped = action_map.get(str(edit.get('action') or '').strip())
                if mapped is not None:
                    item['action'] = mapped
                    changed = True
            if 'qty' in edit:
                try:
                    qty = max(1, int(float(edit.get('qty') or 1)))
                except (TypeError, ValueError):
                    qty = None
                if qty is not None and item.get('qty') != qty:
                    item['qty'] = qty
                    changed = True
            if 'expire_seconds' in edit:
                try:
                    seconds = max(0, int(float(
                        edit.get('expire_seconds') or 0)))
                except (TypeError, ValueError):
                    seconds = 0
                item['expires_at'] = (time.time() + seconds
                                      if seconds > 0 else None)
                if seconds > 0:
                    item['expired'] = False
                changed = True
            if 'repeat' in edit or 'repeat_interval' in edit:
                repeat_raw = edit.get('repeat')
                repeat = (item.get('repeat') is True
                          if repeat_raw is None else bool(repeat_raw))
                interval_raw = edit.get('repeat_interval')
                if interval_raw is None:
                    interval_raw = item.get('repeat_interval') or 0
                try:
                    interval = max(0, int(float(interval_raw or 0)))
                except (TypeError, ValueError):
                    interval = 0
                if not repeat:
                    interval = 0
                item['repeat'] = repeat
                item['repeat_interval'] = interval
                changed = True
            channels = edit.get('notify_channels')
            if isinstance(channels, list):
                allowed = ('sound', 'desktop', 'ops')
                item['notify_channels'] = [
                    str(channel).strip().lower() for channel in channels
                    if str(channel).strip().lower() in allowed]
                changed = True
            elif 'notify_channels' in edit and channels is None:
                item.pop('notify_channels', None)
                changed = True
            if changed:
                updated += 1
                if undo_keys:
                    before[str(item.get('id'))] = item_before
        if updated and undo_keys:
            entry = {'at': time.time(), 'ids': list(wanted),
                     'before': before}
            stack = list(getattr(self, '_alert_batch_undo_stack',
                                 None) or [])
            stack.append(entry)
            stack = stack[-5:]
            self._alert_batch_undo_stack = stack
            self._alert_batch_redo_stack = []
            self._alert_batch_undo = stack[-1]
            self._persist_alert_undo()
        if updated:
            changes = self._alert_batch_diff(before, list(wanted))
            self._record_batch_audit('batch_edit', updated, list(wanted),
                                     changes)
        self._prune_alert_series_cache()
        self._save_alerts()
        self._push_alerts()
        if updated:
            self.push_log(f'已批量修改 {updated} 条预警', 'info')

    def _alert_formula_context(self, alert: dict) -> dict[str, Any]:
        """公式变量：price / OHLCV（优先最后一根已闭合周期 bar）✓"""
        symbol = str(alert.get('symbol') or '')
        cycle = int(alert.get('cycle') or 0)
        page = str(alert.get('page') or '')
        account = str(alert.get('account') or '')
        tick_cache = getattr(self, '_alert_formula_tick_cache', None)
        cache_key = (symbol, cycle, page, account)
        if isinstance(tick_cache, dict) and cache_key in tick_cache:
            return dict(tick_cache[cache_key])
        values: dict[str, Any] = {
            'price': None, 'close': None, 'open': None, 'high': None,
            'low': None, 'volume': None, 'oi': None,
            'funding_rate': None, 'time': None,
        }
        frame = None
        ctx = None
        if cycle > 0 and not page.startswith('local') and account != 'local':
            frame = self._alert_series_frame(symbol, cycle)
            if frame is not None:
                try:
                    from . import alert_series as _series
                    ctx = _series.bar_context(frame, cycle)
                except Exception:                                # noqa: BLE001
                    ctx = None
        if frame is not None:
            try:
                idx = int((ctx or {}).get('closed_index', -1))
                row = frame.iloc[idx] if idx >= 0 else frame.iloc[-1]
                columns = {str(name).lower(): str(name)
                           for name in frame.columns}
                for key in ('open', 'high', 'low', 'close', 'volume'):
                    col = columns.get(key)
                    if col is None:
                        continue
                    value = _num_local(row[col])
                    if value is not None:
                        values[key] = float(value)
                for key in ('open_interest', 'funding_rate'):
                    col = columns.get(key)
                    if col is not None:
                        value = _num_local(row[col])
                        if value is not None:
                            values[key] = float(value)
                if values.get('open_interest') is not None:
                    values['oi'] = values['open_interest']
                if ctx and ctx.get('closed_time'):
                    values['time'] = int(ctx['closed_time'])
                if values.get('close') is not None:
                    values['price'] = values['close']
            except Exception:                                    # noqa: BLE001
                ...
        if values.get('price') is None:
            last = self._alert_last_price(symbol, alert)
            values['price'] = last
            if values.get('close') is None:
                values['close'] = last
        if isinstance(tick_cache, dict):
            tick_cache[cache_key] = dict(values)
        return values


    def _alert_formula_price_func(self, alert: dict):
        def price(symbol='', cycle=None, field='close'):
            target = str(symbol or alert.get('symbol') or '')
            field_name = str(field or 'close').strip().lower()
            if field_name == 'oi':
                field_name = 'open_interest'
            try:
                cyc = int(cycle if cycle not in (None, '') else
                          (alert.get('cycle') or 0))
            except (TypeError, ValueError):
                cyc = int(alert.get('cycle') or 0)
            same = (target == str(alert.get('symbol') or '')
                    and cyc == int(alert.get('cycle') or 0))
            if same:
                ctx = self._alert_formula_context(alert)
                if ctx.get(field_name) is not None:
                    return ctx[field_name]
            if cyc > 0:
                frame = self._alert_series_frame(target, cyc)
                if frame is not None:
                    try:
                        from . import alert_series as _series
                        ctx = _series.bar_context(frame, cyc)
                        idx = int((ctx or {}).get('closed_index', -1))
                        row = frame.iloc[idx] if idx >= 0 else frame.iloc[-1]
                        columns = {str(name).lower(): str(name)
                                   for name in frame.columns}
                        col = columns.get(field_name)
                        if col is not None:
                            value = _num_local(row[col])
                            if value is not None:
                                return float(value)
                    except Exception:                            # noqa: BLE001
                        ...
            probe = dict(alert)
            probe['symbol'] = target
            if target != str(alert.get('symbol') or ''):
                probe['page'] = ''
                probe['account'] = ''
            return self._alert_last_price(target, probe)
        return price


    def _alert_formula_ind_func(self, alert: dict):
        def ind(key=''):
            probe = dict(alert)
            line = str(key or alert.get('line_key') or '')
            if line:
                probe['line_key'] = line
            return self._indicator_last_value(probe)
        return ind


    def _alert_formula_hit(self, cond: dict,
                           alert: dict) -> tuple[bool, Any]:
        from . import alert_formula as _formula
        expr = str(cond.get('expr') or cond.get('formula') or '')
        if not expr:
            return False, None
        merged = dict(alert)
        for key in ('symbol', 'page', 'account', 'cell'):
            if cond.get(key) not in (None, ''):
                merged[key] = cond.get(key)
        values = self._alert_formula_context(merged)
        # ★ 纯字段公式（不调用 price()/ind()）按 (表达式 + 变量快照) 缓存
        #   求值结果：同一根 K 线 / 同一行情快照下每拍复用，降低主线程开销 ✓
        simple_formula = 'price(' not in expr and 'ind(' not in expr
        cache_key = None
        cache = None
        if simple_formula:
            try:
                cache_key = (expr, tuple(sorted(values.items())))
                cache = getattr(self, '_alert_formula_eval_cache', None)
                if isinstance(cache, dict) and cache_key in cache:
                    hit, value = cache[cache_key]
                    cond['prev'] = value
                    return bool(hit), value
            except Exception:                                    # noqa: BLE001
                cache_key = None
        funcs = {
            'price': self._alert_formula_price_func(merged),
            'ind': self._alert_formula_ind_func(merged),
        }
        hit, value = _formula.eval_formula(expr, values, funcs)
        if cache_key is not None:
            if not isinstance(cache, dict):
                cache = self._alert_formula_eval_cache = {}
            cache[cache_key] = (bool(hit), value)
            while len(cache) > 256:
                cache.pop(next(iter(cache)), None)
        cond['prev'] = value
        return bool(hit), value


    def _create_bracket_alerts(self, payload: dict, symbol: str,
                               side: str, volume: int, price) -> None:
        """自定义下单的止损 / 止盈 → 自动挂上「触发平仓」预警 ✓"""
        payload = payload or {}
        try:
            stop = float(payload.get('stop_loss') or 0)
        except (TypeError, ValueError):
            stop = 0.0
        try:
            take = float(payload.get('take_profit') or 0)
        except (TypeError, ValueError):
            take = 0.0
        if stop <= 0 and take <= 0:
            return
        try:
            ref = float(price or 0)
        except (TypeError, ValueError):
            ref = 0.0
        if ref <= 0:
            last = self._alert_last_price(symbol, {
                'symbol': symbol, 'page': payload.get('page') or '',
                'cell': payload.get('cell'),
                'account': payload.get('account') or ''})
            ref = float(last or 0)
        if ref <= 0:
            self.push_log(
                f'[预警] {symbol} 没有参考价，未挂止损 / 止盈预警', 'warning')
            return
        long_side = side != 'sell'
        specs = []
        if stop > 0:
            valid = stop < ref if long_side else stop > ref
            if valid:
                specs.append(('止损', stop, '下穿' if long_side else '上穿'))
            else:
                self.push(_protocol.patch_toast(
                    f'止损价不合法：{"多头需低于" if long_side else "空头需高于"}'
                    f'参考价 {ref:g}', 'warning'))
        if take > 0:
            valid = take > ref if long_side else take < ref
            if valid:
                specs.append(('止盈', take, '上穿' if long_side else '下穿'))
            else:
                self.push(_protocol.patch_toast(
                    f'止盈价不合法：{"多头需高于" if long_side else "空头需低于"}'
                    f'参考价 {ref:g}', 'warning'))
        done = []
        for label, value, cross in specs:
            self._on_add_alert({
                'symbol': symbol, 'price': value, 'cross': cross,
                'action': 'close', 'qty': max(1, int(volume or 1)),
                'message': f'{label}（{side} {max(1, int(volume or 1))} 手）',
                'line': True, 'page': payload.get('page') or '',
                'cell': payload.get('cell'), 'repeat': False,
                '_silent': True,
            })
            done.append(f'{label} {value:g}')
        if done:
            self.push_log(
                f'[预警] {symbol} 已随下单挂上：{" / ".join(done)}', 'info')
            self.push(_protocol.patch_toast(
                f'已挂 {" / ".join(done)} 预警', 'success'))


    @staticmethod
    def _signal_snapshot_value(frame, key: str, spec: dict) -> int:
        from . import ta as _ta
        value = 0
        if frame is not None and key:
            try:
                data = _ta.snapshot(frame, rows=[{
                    'key': key,
                    'group': str(spec.get('group') or 'other'),
                    'line': str(spec.get('line') or ''),
                    'signal': spec,
                }])
                rows = data.get('groups') or []
                for group in rows:
                    for row in group.get('rows') or []:
                        value = int(row.get('signal') or 0)
            except Exception:                                    # noqa: BLE001
                value = 0
        return value

    @staticmethod
    def _alert_signal_sig(frame, key: str, spec: dict):
        try:
            stamp = frame['datetime'].iloc[-1]
            stamp = int(getattr(stamp, 'value', stamp))
            close = round(float(frame['close'].iloc[-1]), 6)
            return (str(key or ''), len(frame), stamp, close,
                    json.dumps(spec or {}, sort_keys=True,
                               ensure_ascii=False, default=str))
        except Exception:                                        # noqa: BLE001
            return (str(key or ''), id(frame),
                    json.dumps(spec or {}, sort_keys=True,
                               ensure_ascii=False, default=str))

    def _signal_snapshot_async(self, frame, key: str,
                               spec: dict) -> int | None:
        """信号快照缓存 + 后台计算（未算完返回 None，下一拍再取）✓"""
        if not self._alerts_async_enabled():
            return self._signal_snapshot_value(frame, key, spec)
        sig = self._alert_signal_sig(frame, key, spec)
        cache = getattr(self, '_alert_signal_cache', None)
        if not isinstance(cache, dict):
            cache = self._alert_signal_cache = {}
        if sig in cache:
            return int(cache[sig] or 0)
        inflight = getattr(self, '_alert_signal_inflight', None)
        if not isinstance(inflight, dict):
            inflight = self._alert_signal_inflight = {}
        if inflight.get(sig):
            return None
        inflight[sig] = True

        def work() -> None:
            try:
                value = self._signal_snapshot_value(frame, key, spec)
                cache[sig] = value
                while len(cache) > 256:
                    cache.pop(next(iter(cache)), None)
            except Exception:                                    # noqa: BLE001
                ...
            finally:
                inflight.pop(sig, None)

        try:
            threading.Thread(target=work, name='desk-alert-signal',
                             daemon=True).start()
        except Exception:                                        # noqa: BLE001
            inflight.pop(sig, None)
            return self._signal_snapshot_value(frame, key, spec)
        return None

    def _signal_alert_hit(self, alert: dict):
        """信号预警是否命中（`op` = buy / sell / neutral）；15 秒缓存 ✓"""
        now = time.time()
        cached = alert.get('_sig_checked') or 0
        if now - float(cached) < 15.0 and alert.get('_sig'):
            value = int(alert.get('_sig') or 0)
        else:
            symbol = str(alert.get('symbol') or '')
            key = str(alert.get('key') or '')
            spec = dict(alert.get('signal') or {})
            if not spec.get('kind'):
                # ★ 没显式给信号定义 → 用目录里这个指标的**默认信号** ✓
                try:
                    from . import indicator_catalog as _catalog
                    declared = (_catalog.entry(key) or {}).get(
                        'signal_spec') or {}
                    if declared:
                        spec = dict(next(iter(declared.values())))
                except Exception:                            # noqa: BLE001
                    spec = {}
            if spec and not spec.get('key'):
                spec['key'] = key
            frame = None
            cycle = int(alert.get('cycle') or 0)
            page = str(alert.get('page') or '')
            account = str(alert.get('account') or '')
            if cycle > 0 and not page.startswith('local') \
                    and account != 'local':
                getter = getattr(self, '_alert_series_frame', None)
                if callable(getter):
                    frame = getter(symbol, cycle)
            if frame is None and symbol:
                frame = self._ta_frame(symbol) if symbol else None
            value = 0
            if frame is not None and key:
                pending = self._signal_snapshot_async(frame, key, spec)
                if pending is None:
                    # 后台算指标快照中：这拍先不判定（下一拍命中缓存再判）✓
                    return False, None
                value = int(pending or 0)
            alert['_sig'] = value
            alert['_sig_checked'] = now
        want = str(alert.get('op') or 'buy').lower()
        target = 1 if want == 'buy' else (-1 if want == 'sell' else 0)
        if value != target:
            return False, None
        last = self._alert_last_price(str(alert.get('symbol') or ''), alert)
        return True, last or value


    def _alert_drawing_now(self, alert: dict) -> tuple[Any, Any]:
        """画线预警当前 K 线时间 / bar 序号（从页面缓存帧取 ✓）"""
        symbol = str(alert.get('symbol') or '')
        page = str(alert.get('page') or '')
        cell = alert.get('cell')
        try:
            cell_index = int(cell) if cell is not None else 0
        except (TypeError, ValueError):
            cell_index = 0
        info = None
        try:
            if page and not page.startswith('local'):
                info = self._alert_page_info(page, symbol)
            elif symbol:
                info = self.tabs.get(symbol)
        except Exception:                                    # noqa: BLE001
            info = None
        if not isinstance(info, dict):
            return time.time(), None
        record = None
        if cell_index > 0:
            record = (info.get('_cell_frames') or {}).get(cell_index)
        if record is None:
            record = info.get('_last_frame')
        if record is None and cell_index > 0:
            record = (info.get('_cell_frames') or {}).get(0)
        now_time = None
        now_logical = None
        frame = None
        if isinstance(record, (tuple, list)) and len(record) >= 3:
            frame = record[2]
        if frame is not None:
            try:
                now_time = int(_protocol.to_seconds(frame['datetime'].iloc[-1]))
            except Exception:                                # noqa: BLE001
                now_time = None
            try:
                now_logical = max(0, len(frame) - 1)
            except Exception:                                # noqa: BLE001
                now_logical = None
        if now_time is None and cell_index == 0:
            raw = info.get('_kline_time')
            try:
                now_time = int(raw) if raw else None
            except (TypeError, ValueError):
                now_time = None
            raw_len = info.get('_kline_bars_len')
            try:
                now_logical = (max(0, int(raw_len) - 1)
                               if raw_len else None)
            except (TypeError, ValueError):
                now_logical = None
        if now_time is None:
            now_time = time.time()
        return now_time, now_logical


    def _alert_delay_note(self, symbol: str) -> str:
        """这条预警用的行情源是不是**延迟**的 → 人话提示（空 = 实时）✓

        ★ 用户 2026-12-25：全球（Yahoo）是 15~30 分钟延迟数据，预警文案里
          不写「延迟」会让人以为「实时价已经到这个数了」✗
        """
        try:
            from .feeds import pick_feed
            feed = pick_feed(getattr(self, 'feeds', None) or [],
                             str(symbol or ''))
            if feed is None:
                return ''
            caps = feed.capabilities() or {}
            if not caps.get('delayed'):
                return ''
            delay = str(caps.get('publish_delay') or '').strip()
            label = str(caps.get('label') or caps.get('source') or '').strip()
            bits = ['延迟数据']
            if label:
                bits.append(label)
            if delay:
                bits.append(delay)
            return '（' + ' · '.join(bits) + '）'
        except Exception:                                        # noqa: BLE001
            return ''

    @staticmethod
    def _alert_bars_sig(bars) -> Any:
        if not bars:
            return (0,)
        try:
            last = bars[-1] or {}
            return (len(bars), last.get('time'), last.get('close'),
                    last.get('high'), last.get('low'),
                    last.get('volume'))
        except Exception:                                    # noqa: BLE001
            return (len(bars),)

    def _alert_drawing_stats_cached(self, alert: dict, row: Any,
                                    bars: Any):
        """画线事件统计缓存（同一根 K 线 / 同一画线配置每拍复用）✓"""
        from . import drawing_alerts as _da
        key = (str((alert or {}).get('drawing_key') or ''),
               str((alert or {}).get('drawing_id') or ''),
               self._alert_bars_sig(bars),
               json.dumps(row or {}, sort_keys=True, ensure_ascii=False,
                          default=str))
        cache = getattr(self, '_alert_drawing_stats_cache', None)
        if not isinstance(cache, dict):
            cache = self._alert_drawing_stats_cache = {}
        if key in cache:
            return cache[key]
        try:
            stats = _da.event_stats(row, bars)
        except Exception:                                    # noqa: BLE001
            stats = None
        cache[key] = stats
        while len(cache) > 128:
            cache.pop(next(iter(cache)), None)
        return stats

    def _alert_drawing_bars(self, alert: dict) -> list[dict]:
        """画线预警所在格子的缓存 K 线（VolumeProfile 计算 POC/VAH/VAL 用）"""
        symbol = str(alert.get('symbol') or '')
        page = str(alert.get('page') or '')
        cell = alert.get('cell')
        try:
            cell_index = int(cell) if cell is not None else 0
        except (TypeError, ValueError):
            cell_index = 0
        info = None
        try:
            if page and not page.startswith('local'):
                info = self._alert_page_info(page, symbol)
            elif symbol:
                info = self.tabs.get(symbol)
        except Exception:                                    # noqa: BLE001
            info = None
        if not isinstance(info, dict):
            return []
        record = None
        if cell_index > 0:
            record = (info.get('_cell_frames') or {}).get(cell_index)
        if record is None:
            record = info.get('_last_frame')
        if record is None and cell_index > 0:
            record = (info.get('_cell_frames') or {}).get(0)
        frame = None
        if isinstance(record, (tuple, list)) and len(record) >= 3:
            frame = record[2]
        if frame is None:
            return []
        # ★ bars_from_frame(10k 行) 不便宜：同一帧缓存结果，画线 / VP 预警
        #   每拍复用（只保留最近 8 帧；帧对象被替换后旧缓存自然淘汰）✓
        cache = getattr(self, '_alert_bars_cache', None)
        if not isinstance(cache, dict):
            cache = self._alert_bars_cache = {}
        cache_key = (id(info), int(cell_index), id(frame))
        cached = cache.get(cache_key)
        if isinstance(cached, dict) and cached.get('frame') is frame:
            return cached.get('bars') or []
        try:
            bars = _protocol.bars_from_frame(frame)
        except Exception:                                    # noqa: BLE001
            return []
        cache[cache_key] = {'frame': frame, 'bars': bars}
        while len(cache) > 8:
            cache.pop(next(iter(cache)), None)
        return bars


    def _alert_drawing_price(self, alert: dict, now_time: Any = None,
                             now_logical: Any = None) -> float | None:
        """读当前画线（按 drawing_id）并计算当前 K 线处的价格 ✓"""
        key = str(alert.get('drawing_key') or '')
        drawing_id = str(alert.get('drawing_id') or '')
        if not key or not drawing_id:
            return None
        try:
            from . import drawings as _drawings
            from . import drawing_alerts as _da
            items = _drawings.get(key)
        except Exception:                                    # noqa: BLE001
            return None
        for item in items:
            if not isinstance(item, dict):
                continue
            if str(item.get('id') or '') == drawing_id:
                if str(item.get('type') or '') == 'VolumeProfile':
                    bars = self._alert_drawing_bars(alert)
                    level = str(alert.get('drawing_level') or 'poc')
                    cache_key = (
                        key, drawing_id, self._alert_bars_sig(bars), level,
                        json.dumps(item, sort_keys=True, ensure_ascii=False,
                                   default=str))
                    cache = getattr(self, '_alert_drawing_price_cache', None)
                    if not isinstance(cache, dict):
                        cache = self._alert_drawing_price_cache = {}
                    if cache_key in cache:
                        return cache[cache_key]
                    price = _da.volume_profile_level(item, bars, level)
                    cache[cache_key] = price
                    while len(cache) > 128:
                        cache.pop(next(iter(cache)), None)
                    return price
                return _da.drawing_line_price(item, now_time, now_logical)
        return None


    def _alert_last_price(self, symbol: str, alert: dict) -> float | None:
        """预警用的最新价：本地页走**本地模拟**，其它页走行情 ✓

        ⚠ 本地图表常用**本地数据文件**（`local:xxx`），没有行情源 → 以前
        `pick_feed()` 拿不到就一直不检查，本地预警形同虚设 ✗（2026-11-08）
        """
        page = str(alert.get('page') or '')
        cycle = int(alert.get('cycle') or 0)
        if (cycle > 0 and not page.startswith('local')
                and str(alert.get('account') or '') != 'local'):
            frame = self._alert_series_frame(symbol, cycle)
            if frame is not None:
                try:
                    from . import alert_series as _series
                    ctx = _series.bar_context(frame, cycle)
                except Exception:                            # noqa: BLE001
                    ctx = None
                if not ctx or ctx.get('closed_close') is None:
                    return None
                return float(ctx['closed_close'])
        if page.startswith('local') or str(alert.get('account') or '') == 'local':
            sim = None
            try:
                sim = self.local_sim()
            except Exception:                                    # noqa: BLE001
                sim = None
            if sim is not None:
                for name in ('last_price', 'price_of', 'price'):
                    getter = getattr(sim, name, None)
                    if not callable(getter):
                        continue
                    try:
                        value = _num_local(getter(symbol))
                    except Exception:                            # noqa: BLE001
                        value = None
                    if value:
                        return value
                # LocalSim 把现价存在 `prices[symbol]` 里（`set_price()` ✓）
                prices = getattr(sim, 'prices', None)
                if isinstance(prices, dict):
                    value = _num_local(prices.get(symbol))
                    if value:
                        return value
                book = getattr(sim, 'quotes', None)
                if callable(book):
                    try:
                        quote = book(symbol)
                    except Exception:                        # noqa: BLE001
                        quote = None
                    value = _num_local(getattr(quote, 'last_price', None))
                    if value:
                        return value
        feed = pick_feed(self.feeds, symbol) or self.current_feed()
        spec = getattr(feed, 'spec', None) if feed is not None else None
        try:
            quote = spec(symbol) if callable(spec) else None
        except Exception:                                        # noqa: BLE001
            quote = None
        return _num_local(getattr(quote, 'last_price', None)) \
            if quote is not None else None

    def _load_saved_alerts(self) -> None:
        """启动时加载实时预警（本地预警按 CSV 存在同一文件的 local 段 ✓）"""
        try:
            from . import user_prefs as _prefs
            saved = _prefs.alerts()
            items = saved.get('realtime') or []
            self.alerts = [dict(item) for item in items
                           if isinstance(item, dict)]
            self.alert_log = [dict(item) for item in
                              (saved.get('log') or [])
                              if isinstance(item, dict)][-200:]
            seq = 0
            for item in self.alerts:
                try:
                    seq = max(seq, int(item.get('id') or 0))
                except (TypeError, ValueError):
                    continue
            self._alert_seq = seq
            undo = _prefs.alert_undo()
            stack = [dict(item) for item in (undo.get('stack') or [])
                     if isinstance(item, dict)][-5:]
            redo = [dict(item) for item in (undo.get('redo') or [])
                    if isinstance(item, dict)][-5:]
            self._alert_batch_undo_stack = stack
            self._alert_batch_redo_stack = redo
            self._alert_batch_undo = stack[-1] if stack else None
        except Exception:                                    # noqa: BLE001
            self.alerts = []
            self.alert_log = []
            self._alert_batch_undo_stack = []
            self._alert_batch_redo_stack = []
            self._alert_batch_undo = None


    def _save_alerts(self) -> None:
        """保存实时预警 + 触发记录；保留 user_prefs 里的本地预警段 ✓"""
        try:
            from . import user_prefs as _prefs
            data = _prefs.alerts()
            data['realtime'] = [dict(item) for item in self.alerts]
            if self.alert_log:
                data['log'] = [dict(item) for item in self.alert_log[-200:]]
            else:
                data.pop('log', None)
            _prefs.save_alerts(data)
        except Exception:                                    # noqa: BLE001
            ...


    def _alert_patch(self, symbol: str = '') -> dict:
        templates = []
        try:
            from . import user_prefs as _prefs
            templates = _prefs.alert_templates()
        except Exception:                                    # noqa: BLE001
            templates = []
        stack = getattr(self, '_alert_batch_undo_stack', []) or []
        redo = getattr(self, '_alert_batch_redo_stack', []) or []
        return {'type': 'alerts', 'symbol': str(symbol or ''),
                'items': [self._alert_view(item) for item in self.alerts],
                'log': [dict(item) for item in self.alert_log[-200:]],
                'templates': templates,
                'can_undo_batch': bool(stack) or bool(
                    getattr(self, '_alert_batch_undo', None)),
                'undo_batch_count': len(stack),
                'can_redo_batch': bool(redo),
                'redo_batch_count': len(redo)}


    def _push_alerts(self, symbol: str = '') -> None:
        self.push(self._alert_patch(symbol))


    def _alert_review_snapshot(self, alert: dict, last: Any) -> dict:
        """触发复盘快照：bar OHLCV + 指标最新值 ✓"""
        snapshot: dict[str, Any] = {
            'symbol': str(alert.get('symbol') or ''),
            'cycle': int(alert.get('cycle') or 0),
            'last': last,
            'price': alert.get('price'),
            'bar': None,
            'indicators': [],
        }
        try:
            ctx = self._alert_formula_context(alert)
            bar = {}
            for key in ('time', 'open', 'high', 'low', 'close', 'volume',
                        'open_interest', 'funding_rate'):
                if ctx.get(key) is not None:
                    bar[key] = ctx.get(key)
            snapshot['bar'] = bar or None
        except Exception:                                    # noqa: BLE001
            snapshot['bar'] = None
        try:
            values = getattr(self, '_indicator_last_values', None)
            if isinstance(values, dict):
                symbol = str(alert.get('symbol') or '')
                rows = []
                for (sym, _page, key), value in values.items():
                    if str(sym) != symbol:
                        continue
                    rows.append({'key': str(key), 'value': value})
                    if len(rows) >= 12:
                        break
                snapshot['indicators'] = rows
        except Exception:                                    # noqa: BLE001
            ...
        return snapshot


    def _record_alert_event(self, alert: dict, kind: str,
                            last: Any = None,
                            target_price: Any = None) -> dict:
        event = {
            'id': alert.get('id'), 'at': time.time(), 'kind': kind,
            'symbol': str(alert.get('symbol') or ''),
            'cross': str(alert.get('cross') or ''),
            'price': (target_price if target_price is not None
                      else alert.get('price')),
            'last': last,
            'alert_kind': str(alert.get('kind') or 'price'),
            'cycle': int(alert.get('cycle') or 0),
            'triggered_bar': str(alert.get('triggered_bar') or ''),
            'drawing_id': str(alert.get('drawing_id') or ''),
            'drawing_label': str(alert.get('drawing_label') or ''),
            'action': alert.get('action') or 'none',
            'qty': int(alert.get('qty') or 1),
            'message': str(alert.get('message') or ''),
            'repeat': bool(alert.get('repeat')),
            'account_label': str(alert.get('account_label') or ''),
            'label': (str(alert.get('indicator_label') or '')
                      or str(alert.get('key') or '')
                      or str(alert.get('symbol') or '')),
            'condition_summary': self._alert_condition_summary(alert),
            'cond_logic': ('or' if str(alert.get('cond_logic') or 'and')
                           .lower() == 'or' else 'and'),
            'conditions': len([cond for cond in (alert.get('conditions') or [])
                               if isinstance(cond, dict)]),
            'notify_channels': list(alert.get('notify_channels') or []),
            'snapshot': self._alert_review_snapshot(alert, last),
        }
        self.alert_log.append(event)
        if len(self.alert_log) > 200:
            del self.alert_log[:-200]
        return event


    def _alert_condition_text(self, cond: dict) -> str:
        kind = str(cond.get('kind') or 'price').lower()
        try:
            price = float(cond.get('price') or 0)
        except (TypeError, ValueError):
            price = 0.0
        if kind == 'formula':
            label = str(cond.get('label') or '').strip()
            expr = str(cond.get('expr') or cond.get('formula') or '')
            return f'公式 {label + ": " if label else ""}{expr}'
        if kind == 'indicator_line':
            label = str(cond.get('indicator_label') or '')
            line = str(cond.get('line_label') or cond.get('line_key') or '')
            text = ' '.join(part for part in (
                label or '指标', line, str(cond.get('cross') or '穿过'),
                f'{price:g}') if part)
            return text
        if kind == 'signal':
            label = str(cond.get('indicator_label') or cond.get('key')
                        or '信号')
            op = str(cond.get('op') or 'buy').lower()
            op_text = {'buy': '看多', 'sell': '看空',
                       'neutral': '中立'}.get(op, op)
            return f'信号 {label} → {op_text}'
        if kind == 'heatmap':
            tag = str(cond.get('tag') or cond.get('cross') or '异动')
            try:
                chg = float(cond.get('chg_pct') or 0)
            except (TypeError, ValueError):
                chg = 0.0
            return f'热力图 {tag} {chg:+.2f}%'
        if kind == 'drawing':
            label = str(cond.get('drawing_label')
                        or cond.get('drawing_type') or '画线')
            level = str(cond.get('drawing_level') or '').upper()
            if level in ('POC', 'VAH', 'VAL'):
                label = f'{label}({level})'
            condition = str(cond.get('drawing_condition') or 'cross')
            if condition == 'touch':
                count = max(1, int(cond.get('touch_count') or 1))
                return f'画线 {label} 触碰 {count} 次'
            if condition == 'breakout':
                return f'画线 {label} 突破'
            if condition == 'breakout_move':
                horizon = int(cond.get('breakout_horizon') or 5)
                pct = float(cond.get('breakout_min_pct') or 0.5)
                return (f'画线 {label} 突破后 {horizon} 根'
                        f'涨跌幅 ≥ {pct:g}%')
            return f'画线 {label} {cond.get("cross") or "穿过"}'
        return f'价格 {cond.get("cross") or "穿过"} {price:g}'


    def _alert_condition_summary(self, alert: dict) -> str:
        parts = [self._alert_condition_text(alert)]
        extras = [self._alert_condition_text(cond) for cond in
                  (alert.get('conditions') or []) if isinstance(cond, dict)]
        if not extras:
            return parts[0]
        joiner = (' 或 ' if str(alert.get('cond_logic') or 'and').lower()
                  == 'or' else ' 且 ')
        return joiner.join(parts + extras)


    def _alert_template_list(self) -> list[dict]:
        try:
            from . import user_prefs as _prefs
            return _prefs.alert_templates()
        except Exception:                                    # noqa: BLE001
            return []


    @staticmethod
    def _alert_undo_fields(edit: dict) -> list[str]:
        keys: list[str] = []
        if 'action' in edit:
            keys.append('action')
        if 'qty' in edit:
            keys.append('qty')
        if 'expire_seconds' in edit:
            keys.extend(['expires_at', 'expired'])
        if 'repeat' in edit or 'repeat_interval' in edit:
            keys.extend(['repeat', 'repeat_interval'])
        if 'notify_channels' in edit:
            keys.append('notify_channels')
        return keys


    @staticmethod
    def _alert_field_snapshot(item: dict, keys: list[str]) -> dict:
        snapshot: dict[str, dict] = {}
        for key in keys:
            if key in item:
                value = item.get(key)
                if isinstance(value, list):
                    value = list(value)
                snapshot[key] = {'present': True, 'value': value}
            else:
                snapshot[key] = {'present': False}
        return snapshot


    def _persist_alert_undo(self) -> None:
        try:
            from . import user_prefs as _prefs
            _prefs.save_alert_undo({
                'stack': list(getattr(
                    self, '_alert_batch_undo_stack', []) or []),
                'redo': list(getattr(
                    self, '_alert_batch_redo_stack', []) or []),
            })
        except Exception:                                    # noqa: BLE001
            ...


    def _alert_batch_diff(self, before: dict, ids: Any) -> list[str]:
        wanted = [str(item) for item in (ids or [])
                  if item is not None]
        by_id = {str(item.get('id')): item for item in self.alerts or []
                 if isinstance(item, dict)}
        labels = {
            'action': '动作', 'qty': '手数',
            'notify_channels': '通知通道', 'expires_at': '到期',
            'expired': '过期', 'repeat': '重复',
            'repeat_interval': '重复间隔',
        }
        action_labels = {'none': '无操作', 'buy': '买',
                         'sell': '卖', 'close': '平'}

        def fmt(key: str, value: Any) -> str:
            if isinstance(value, bool):
                return '是' if value else '否'
            if value is None:
                return '无'
            if key == 'action':
                return action_labels.get(str(value), str(value))
            if key == 'expires_at' and isinstance(value, (int, float)):
                return time.strftime('%H:%M:%S', time.localtime(value))
            if key == 'repeat_interval' and isinstance(
                    value, (int, float)):
                return f'{int(value)}s'
            if isinstance(value, (list, tuple)):
                return ','.join(str(entry) for entry in value) or '无'
            return str(value)

        parts: list[str] = []
        seen: set[str] = set()
        for item_id in wanted:
            snapshot = before.get(item_id)
            item = by_id.get(item_id)
            if not isinstance(snapshot, dict) or not isinstance(item, dict):
                continue
            for key, entry in snapshot.items():
                if not isinstance(entry, dict) or key in seen:
                    continue
                old = entry.get('value') if entry.get('present') else None
                new = item.get(key) if key in item else None
                if old == new:
                    continue
                seen.add(key)
                parts.append(
                    f"{labels.get(key, key)} {fmt(key, old)}"
                    f"→{fmt(key, new)}")
                if len(parts) >= 6:
                    return parts
        return parts


    @staticmethod
    def _alert_snapshot_keys(snapshot: Any) -> list[str]:
        keys: list[str] = []
        if isinstance(snapshot, dict):
            for entry in snapshot.values():
                if not isinstance(entry, dict):
                    continue
                for key in entry:
                    if key not in keys:
                        keys.append(key)
        return keys


    def _apply_alert_snapshot(self, snapshot_map: dict) -> int:
        restored = 0
        for item in self.alerts or []:
            snapshot = snapshot_map.get(str(item.get('id')))
            if not isinstance(snapshot, dict):
                continue
            for key, entry in snapshot.items():
                if not isinstance(entry, dict):
                    continue
                if entry.get('present'):
                    value = entry.get('value')
                    if isinstance(value, list):
                        value = list(value)
                    item[key] = value
                else:
                    item.pop(key, None)
            restored += 1
        return restored


    def _capture_alert_snapshot(self, ids: Any,
                                keys: list[str]) -> dict:
        wanted = {str(item) for item in (ids or [])
                  if item is not None}
        out: dict[str, dict] = {}
        if not keys:
            return out
        for item in self.alerts or []:
            if str(item.get('id')) in wanted:
                out[str(item.get('id'))] = self._alert_field_snapshot(
                    item, keys)
        return out


    def _undo_batch_edit_alerts(self) -> None:
        """撤销上一次批量编辑（最多 5 步，可重做 ✓）"""
        stack = list(getattr(
            self, '_alert_batch_undo_stack', None) or [])
        if not stack:
            legacy = getattr(self, '_alert_batch_undo', None)
            if isinstance(legacy, dict):
                stack = [legacy]
            else:
                self.push_log('没有可撤销的批量修改', 'info')
                self._push_alerts()
                return
        entry = stack.pop()
        before = entry.get('before') or {}
        keys = self._alert_snapshot_keys(before)
        after = self._capture_alert_snapshot(entry.get('ids'), keys)
        restored = self._apply_alert_snapshot(before)
        redo = list(getattr(
            self, '_alert_batch_redo_stack', None) or [])
        redo.append({'at': time.time(),
                     'ids': list(entry.get('ids') or []),
                     'after': after})
        redo = redo[-5:]
        self._alert_batch_undo_stack = stack
        self._alert_batch_redo_stack = redo
        self._alert_batch_undo = stack[-1] if stack else None
        changes = self._alert_batch_diff(after, entry.get('ids'))
        self._record_batch_audit('batch_undo', restored,
                                 entry.get('ids') or [], changes)
        self._persist_alert_undo()
        self._prune_alert_series_cache()
        self._save_alerts()
        self._push_alerts()
        self.push_log(
            f'已撤销上次批量修改（{restored} 条，'
            f'剩余 {len(stack)} 步可撤销）', 'info')


    def _redo_batch_edit_alerts(self) -> None:
        """重做上一次被撤销的批量编辑 ✓"""
        redo = list(getattr(
            self, '_alert_batch_redo_stack', None) or [])
        if not redo:
            self.push_log('没有可重做的批量修改', 'info')
            self._push_alerts()
            return
        entry = redo.pop()
        after = entry.get('after') or {}
        keys = self._alert_snapshot_keys(after)
        before = self._capture_alert_snapshot(entry.get('ids'), keys)
        restored = self._apply_alert_snapshot(after)
        stack = list(getattr(
            self, '_alert_batch_undo_stack', None) or [])
        stack.append({'at': time.time(),
                      'ids': list(entry.get('ids') or []),
                      'before': before})
        stack = stack[-5:]
        self._alert_batch_undo_stack = stack
        self._alert_batch_redo_stack = redo
        self._alert_batch_undo = stack[-1] if stack else None
        changes = self._alert_batch_diff(before, entry.get('ids'))
        self._record_batch_audit('batch_redo', restored,
                                 entry.get('ids') or [], changes)
        self._persist_alert_undo()
        self._prune_alert_series_cache()
        self._save_alerts()
        self._push_alerts()
        self.push_log(
            f'已重做批量修改（{restored} 条，'
            f'剩余 {len(redo)} 步可重做）', 'info')


    def _alert_view(self, alert: dict) -> dict:
        symbol = str(alert.get('symbol') or '')
        account = str(alert.get('account') or '')
        return {'id': alert.get('id'), 'symbol': symbol,
                'name': str(alert.get('name') or ''),
                'tag': str(alert.get('tag') or ''),
                'chg_pct': alert.get('chg_pct'),
                'price': alert.get('price'), 'action': alert.get('action'),
                'qty': alert.get('qty'), 'message': alert.get('message'),
                'cross': alert.get('cross'), 'fired': alert.get('fired'),
                'paused': alert.get('paused') is True,
                'expired': alert.get('expired') is True,
                'muted': bool(float(alert.get('muted_until') or 0) > time.time()),
                'muted_until': alert.get('muted_until'),
                'acknowledged_at': alert.get('acknowledged_at'),
                'notify_channels': list(alert.get('notify_channels') or []),
                'triggered_bar': str(alert.get('triggered_bar') or ''),
                'created_at': alert.get('created_at'),
                'triggered_at': alert.get('triggered_at'),
                'last_fired_at': alert.get('last_fired_at'),
                'cycle': int(alert.get('cycle') or 0),
                'repeat': alert.get('repeat') is True,
                'repeat_interval': int(alert.get('repeat_interval') or 0),
                'repeat_count': int(alert.get('repeat_count') or 0),
                'line': alert.get('line', True),
                'decimals': self.decimals_of(symbol),
                'expires_at': alert.get('expires_at'),
                # ★ 触发时按**创建时那一页 / 那一格**的账户下单 ✓
                'page': alert.get('page') or '',
                'cell': alert.get('cell'),
                'account': account,
                'kind': alert.get('kind') or 'price',
                'drawing_id': alert.get('drawing_id') or '',
                'drawing_key': alert.get('drawing_key') or '',
                'drawing_type': alert.get('drawing_type') or '',
                'drawing_label': alert.get('drawing_label') or '',
                'drawing_level': alert.get('drawing_level') or '',
                'drawing_condition': alert.get('drawing_condition') or 'cross',
                'touch_count': int(alert.get('touch_count') or 1),
                'breakout_horizon': int(alert.get('breakout_horizon') or 5),
                'breakout_min_pct': float(alert.get('breakout_min_pct')
                                          or 0.5),
                'drawing_missing': alert.get('drawing_missing') is True,
                'indicator': alert.get('indicator') or '',
                'instance': alert.get('instance') or '',
                'indicator_label': alert.get('indicator_label') or '',
                'line_key': alert.get('line_key') or '',
                'line_label': alert.get('line_label') or '',
                'params': alert.get('params') or '',
                'conditions': [
                    {key: value for key, value in cond.items()
                     if key not in ('prev',) and not str(key).startswith('_')}
                    for cond in (alert.get('conditions') or [])
                    if isinstance(cond, dict)],
                'cond_logic': ('or' if str(alert.get('cond_logic') or 'and')
                               .lower() == 'or' else 'and'),
                'condition_summary': self._alert_condition_summary(alert),
                'account_label': alert.get('account_label')
                or self._alert_account_label(symbol, account)}


    def _alert_account_label(self, symbol: str, account: str) -> str:
        """预警触发时会用哪个账户（本地模拟 / 快期模拟 / 富途模拟 / TqAccount）✓

        用户 2026-11-08：预警里的「触发动作」必须落到**正确的账户**上 ——
        本地图表 = 本地模拟；实时图表 = 这一页 / 这一格当前选的账户。
        """
        key = str(account or '')
        if key == 'local':
            return '本地模拟'
        labels = {'kq': '快期模拟', 'futu': '富途模拟', 'real': 'TqAccount'}
        if key in labels:
            return labels[key]
        try:
            trader = self.trading_view()
            if trader is not None:
                return str(trader.account_label(symbol) or '')
        except Exception:                                        # noqa: BLE001
            ...
        return ''


    def _alert_pref_bool(self, key: str, default: bool = True) -> bool:
        try:
            from . import user_prefs as _prefs
            raw = (_prefs.settings() or {}).get(key, default)
        except Exception:                                        # noqa: BLE001
            return default
        if raw is None:
            return default
        if isinstance(raw, str):
            return raw.strip().lower() not in ('0', 'false', 'off', 'no', '')
        return bool(raw)


    def _alert_prefs_payload(self) -> dict:
        return {'type': 'alert_prefs',
                'alert_sound': self._alert_pref_bool('alert_sound', True),
                'alert_desktop': self._alert_pref_bool(
                    'alert_desktop', True)}


    def _record_alert_order(self, alert_id, ok: bool, text: str,
                            side: str = '', qty: int = 0,
                            price=None) -> None:
        """把预警触发的下单回执写进触发记录（联动显示 ✓）"""
        if alert_id is None or alert_id == '':
            return
        event = None
        for row in reversed(self.alert_log):
            if (str(row.get('id')) == str(alert_id)
                    and str(row.get('kind') or '') == 'fired'):
                event = row
                break
        if event is None:
            return
        event['order'] = {
            'ok': bool(ok), 'text': str(text or ''),
            'side': str(side or ''), 'qty': int(qty or 0),
            'price': price, 'at': time.time(),
        }
        self._save_alerts()
        self._push_alerts(str(event.get('symbol') or ''))


    def _alert_account_of(self, page: str, symbol: str,
                          cell: int | None = None) -> str:
        """预警属于哪个账户：本地页 → `local`，其它页 → 该页 / 该格的 key ✓"""
        page = str(page or '')
        if page.startswith('local'):
            return 'local'
        target = f'{page}#{cell}' if page and cell is not None else page
        try:
            return str(self.account_key_for(target or symbol) or '')
        except Exception:                                        # noqa: BLE001
            return ''


    def alert_series_cache(self):
        """A10：自选告警的周期行情缓存（最多 1 万根 + 尾部增量）✓"""
        cache = getattr(self, '_alert_series_cache', None)
        if cache is None:
            from .alert_series import AlertSeriesCache
            cache = self._alert_series_cache = AlertSeriesCache()
        return cache


    @staticmethod
    def _alert_series_key(alert: dict):
        """该告警需要周期行情缓存时的键 ``(symbol, cycle)`` ✓"""
        if not isinstance(alert, dict):
            return None
        try:
            cycle = int(alert.get('cycle') or 0)
        except (TypeError, ValueError):
            cycle = 0
        if cycle <= 0:
            return None
        page = str(alert.get('page') or '')
        if page.startswith('local') or str(
                alert.get('account') or '') == 'local':
            return None
        symbol = str(alert.get('symbol') or '')
        return (symbol, cycle) if symbol else None


    def _prune_alert_series_cache(self) -> None:
        """释放已删除 / 暂停 / 改周期告警不再需要的周期行情缓存 ✓"""
        cache = getattr(self, '_alert_series_cache', None)
        if cache is None:
            return
        keys = set()
        for item in (getattr(self, 'alerts', None) or []):
            if not isinstance(item, dict) or item.get('paused'):
                continue
            key = self._alert_series_key(item)
            if key is not None:
                keys.add(key)
        try:
            cache.prune_to(keys)
        except Exception:                                        # noqa: BLE001
            ...


    @staticmethod
    def _alerts_async_enabled() -> bool:
        """周期告警行情预热是否放后台（生产默认开，测试默认关）✓"""
        raw = str(os.environ.get('MINIBT_DESK_ALERTS_ASYNC') or '').strip()
        if raw:
            return raw.lower() not in ('0', 'false', 'off', 'no')
        return not os.environ.get('PYTEST_CURRENT_TEST')

    def _warm_alert_series(self, symbol: str, cycle: int, feed,
                           ensure, timeout: float = 3.0) -> None:
        """后台补拉周期告警帧（主线程禁止等 `ensure_klines(3s)`）✓"""
        key = (str(symbol or ''), int(cycle or 0))
        inflight = getattr(self, '_alert_series_warm', None)
        if not isinstance(inflight, dict):
            inflight = self._alert_series_warm = {}
        now = time.monotonic()
        last = float(inflight.get(key) or 0.0)
        if last and now - last < 2.0:
            return
        inflight[key] = now

        def work() -> None:
            frame = None
            try:
                try:
                    frame = ensure(symbol, cycle, 10000, timeout=timeout)
                except TypeError:
                    frame = ensure(symbol, cycle, 10000)
            except Exception:                                    # noqa: BLE001
                frame = None
            finally:
                try:
                    if getattr(self, '_closed', False):
                        return
                    if frame is not None and len(frame):
                        self.alert_series_cache().store(symbol, cycle, frame)
                except Exception:                                # noqa: BLE001
                    ...
                finally:
                    inflight.pop(key, None)

        try:
            threading.Thread(target=work, name='desk-alert-series',
                             daemon=True).start()
        except Exception:                                        # noqa: BLE001
            inflight.pop(key, None)

    def _alert_series_frame(self, symbol: str, cycle: int):
        """取该合约 / 周期的告警行情帧（无行情源返回 None）✓"""
        symbol = str(symbol or '')
        cycle = int(cycle or 0)
        if not symbol or cycle <= 0:
            return None
        try:
            feeds = getattr(self, 'feeds', None) or []
            feed = pick_feed(feeds, symbol)
        except Exception:                                        # noqa: BLE001
            feed = None
        if feed is None:
            return None
        try:
            available = getattr(feed, 'available', None)
            if callable(available) and not available():
                return None
            klines = getattr(feed, 'klines', None)
            if not callable(klines):
                return None
            # ★ 缓存型源（全球 / 加密）第一次 `klines()` 是空的 → 有
            #   `ensure_klines()` 就等一会儿（最多 3 秒）再拿 ✓
            ensure = getattr(feed, 'ensure_klines', None)
            if self._alerts_async_enabled():
                # ★ 主线程只读缓存 / 同步源 klines；缓存型源未命中 → 交给
                #   后台线程 `ensure_klines` 预热，下一拍直接用缓存（不卡 3s）✓
                def load_main(length):
                    return klines(symbol, cycle, int(length))
                frame = self.alert_series_cache().frame(
                    symbol, cycle, load_main)
                if (frame is None or not len(frame)) and callable(ensure):
                    kind = str(getattr(feed, 'kind', '') or '').lower()
                    if kind not in ('futures', 'stocks', 'ctp', ''):
                        self._warm_alert_series(symbol, cycle, feed, ensure)
                return frame

            def load(length):
                if callable(ensure):
                    try:
                        return ensure(symbol, cycle, int(length),
                                      timeout=3.0)
                    except TypeError:
                        return ensure(symbol, cycle, int(length))
                return klines(symbol, cycle, int(length))

            return self.alert_series_cache().frame(symbol, cycle, load)
        except Exception:                                        # noqa: BLE001
            return None


    def _alert_series_info(self, alert: dict) -> dict | None:
        """按 alert.cycle 构造告警用的行情上下文（只读已闭合 bar）✓"""
        cycle = int(alert.get('cycle') or 0)
        if cycle <= 0:
            return None
        page = str(alert.get('page') or '')
        if page.startswith('local') or str(
                alert.get('account') or '') == 'local':
            return None
        symbol = str(alert.get('symbol') or '')
        frame = self._alert_series_frame(symbol, cycle)
        if frame is None:
            return None
        try:
            from . import alert_series as _series
            ctx = _series.bar_context(frame, cycle)
        except Exception:                                        # noqa: BLE001
            ctx = None
        if not ctx:
            return None
        return {
            'symbol': symbol,
            'cycle': cycle,
            '_kline_time': int(ctx.get('live_time') or 0),
            '_last_closed_time': int(ctx.get('closed_time') or 0),
            '_kline_close': float(ctx.get('live_close') or 0.0),
            '_last_frame': (symbol, cycle, frame),
            '_alert_series': True,
        }


    def _alert_page_info(self, page: str, symbol: str = '') -> dict | None:
        """只读告警所在页的页级状态，不改绑已有的 `_PageInfo` 父字典 ✓

        左右布局的 cell1 合约与页签主合约不同；若直接 `_page_info(page, cell_symbol)`
        会把该页的 `parent` / `symbol` 重绑到 cell1 合约，破坏本页共享指标 / 策略。
        """
        page = str(page or '')
        if not page or page.startswith('local'):
            return None
        store = self.__dict__.get('_page_infos')
        if isinstance(store, dict):
            stored = store.get(page)
            if isinstance(stored, dict):
                return stored
        if not hasattr(self, '_page_info'):
            return None
        # 首次创建按页签主合约建，而不是按告警的 cell 合约建 ✓
        tab_symbol = symbol
        if page.startswith('chart:'):
            tab_symbol = page[6:].split('~', 1)[0] or symbol
        info = self._page_info(page, tab_symbol)
        return info if isinstance(info, dict) else None


    def _alert_symbol_info(self, alert: dict) -> dict | None:
        """告警关联的图表信息（用于 live bar 门控 / 恢复期判断 ✓）

        没有显式周期的告警仍走图表上下文；带 ``cycle`` 的自选 / 批量告警
        在 ``check_alerts`` 里会优先用 ``_alert_series_info``。
        """
        symbol = str(alert.get('symbol') or '')
        page = str(alert.get('page') or '')
        info = None
        try:
            if page and not page.startswith('local'):
                info = self._alert_page_info(page, symbol)
        except Exception:                                    # noqa: BLE001
            info = None
        if not isinstance(info, dict):
            info = self.tabs.get(symbol)
        return info if isinstance(info, dict) else None


    def _alert_prime_baseline(self, alert: dict) -> None:
        """A8：恢复 / 初始段只更新 prev / 缓存，不触发通知 ✓"""
        try:
            self._alert_condition_hit(alert, alert)
            for cond in (alert.get('conditions') or []):
                if isinstance(cond, dict):
                    self._alert_condition_hit(alert, cond)
        except Exception:                                    # noqa: BLE001
            ...


    def _sync_drawing_alerts_after_save(self, key: str,
                                        saved: list) -> None:
        """画线保存 / 删除后同步关联预警：移动后重置穿越基准 / 删除暂停 ✓"""
        ids = {str(item.get('id') or '') for item in (saved or [])
               if isinstance(item, dict) and item.get('id')}
        changed = False
        for alert in self.alerts:
            if str(alert.get('kind') or '') != 'drawing':
                continue
            if str(alert.get('drawing_key') or '') != str(key or ''):
                continue
            did = str(alert.get('drawing_id') or '')
            if did and did in ids:
                if alert.get('drawing_missing'):
                    alert['drawing_missing'] = False
                    changed = True
                if alert.get('prev') is not None or alert.get('_prev_target') is not None:
                    alert['prev'] = None
                    alert['_prev_target'] = None
                    alert.pop('_touch_count', None)
                    alert.pop('_breakout_count', None)
                    changed = True
            else:
                if not alert.get('paused') or not alert.get('drawing_missing'):
                    alert['paused'] = True
                    alert['drawing_missing'] = True
                    changed = True
                    self.push_log(
                        f'[预警] 画线已删除，关联预警已暂停：'
                        f'{alert.get("symbol")} '
                        f'{alert.get("drawing_label") or ""}', 'info')
        if changed:
            self._save_alerts()
            self._push_alerts()


    def _on_trade_alert(self, kind: str, payload) -> None:
        """trading 的拒单 / 成交回调 → 走「告警规则」推手机 ✓"""
        ops = self.ops_view()
        if ops is None:
            return
        data = dict(payload or {})
        symbol = str(data.get('symbol') or '')
        if kind == 'reject':
            ops.notify_rule(
                'trade_reject', f'拒单：{symbol}',
                f"{data.get('message') or '下单被拒绝'}"
                f"（{data.get('side') or ''} {data.get('volume') or ''} 手）",
                key=symbol, symbol=symbol)
        elif kind == 'stale':
            ops.notify_rule(
                'order_stale',
                f'挂单超时：{symbol}',
                (f"{data.get('side') or ''} {data.get('volume') or ''} 手 "
                 f"@ {data.get('price') or ''} 已挂 "
                 f"{data.get('minutes') or '?'} 分钟还没成交"),
                key=str(data.get('order_id') or symbol), symbol=symbol)
        elif kind == 'fill':
            ops.notify_rule(
                'trade_fill', f'成交：{symbol}',
                f"{data.get('side') or ''} {data.get('volume') or ''} 手"
                f" @ {data.get('price') or ''}"
                f"（{data.get('status') or 'FINISHED'}）",
                key=symbol, symbol=symbol)

    def _watch_cycle_warmup(self, tab: str, info: dict,
                            arrived: int = None, page: str = '') -> None:
        """换周期看门狗：数据到了就收工，超时就**退回原周期** ✓

        用户 2026-11-26：切换周期时工具栏已经显示新周期，但图没换（数据还在
        路上）→ 用户以为"切不过去"。所以这里分两种情况：

        1. `arrived` = 有新数据的格号 → 清掉等待标记（图下一拍就全量上图 ✓）；
        2. 已经超过 `CYCLE_WARMUP_SECONDS` 还没有数据 → 恢复旧周期、
           让前端把工具栏**退回原周期** + 弹提示（绝不留在切不过去的周期上 ✗）。
        """
        pending = info.get('_cycle_wait')
        if not isinstance(pending, dict):
            return
        cell = max(0, int(pending.get('cell') or 0))
        if arrived is not None and int(arrived) == cell:
            info.pop('_cycle_wait', None)
            return
        if time.monotonic() - float(pending.get('at') or 0.0) \
                < float(self.CYCLE_WARMUP_SECONDS):
            return
        previous = int(pending.get('previous') or 0)
        waited = time.monotonic() - float(pending.get('at') or 0.0)
        info.pop('_cycle_wait', None)
        layout = dict(info.get('layout') or {})
        cycles = [int(item or 0) for item in (layout.get('cycles') or [])]
        while len(cycles) <= cell:
            cycles.append(0)
        if previous > 0:
            cycles[cell] = previous
        layout['cycles'] = cycles
        info['layout'] = layout
        if cell == 0 and previous > 0:
            info['cycle'] = previous
        self._save_page_info(tab, info)
        # 下一拍按（恢复后的）旧周期重新全量推一遍 ✓
        self._reset_kline_state(info)
        state = info.get('_cell_state')
        if isinstance(state, dict):
            state.pop(cell, None)
        self._push_cycle_revert(tab, info, cell, page=page)
        label = str(pending.get('label') or self.cycle_label(
            int(pending.get('cycle') or 0)))
        message = (f'{label} 的 K 线一直没取到（行情未就绪 / 该周期没有数据）'
                   '→ 周期没有切换，工具栏已退回原周期')
        self.push(_protocol.patch_toast(message, 'warning'))
        self.push_log(message, 'warning')
        # ★ 排障明细（用户 2026-11-26：“有概率切不过去”→ 日志里要能看出原因）
        self.push_log(
            f'换周期未完成：{tab} → {label}，等了 {waited:.0f} 秒；'
            f'首拍 frame={pending.get("frame_len")} 行、'
            f'行情源{"可用" if pending.get("feed_ready") else "不可用"}'
            '（20 秒还没历史：天勤未订阅该周期 / 该周期无数据 / '
            'api.wait_update 被占用）', 'warning')
        self._cycle_error = message

    def _watch_symbols(self) -> list[str]:
        """自选 + 持仓的合约（资讯告警只关心它们 ✓）"""
        out: list[str] = []
        try:
            from . import watchlist  # type: ignore
            out.extend(str(item) for item in (watchlist.symbols() or []))
        except Exception:                                    # noqa: BLE001
            ...
        try:
            for symbol in list(self.tabs.keys())[:20]:
                if symbol and not str(symbol).startswith('local:'):
                    out.append(str(symbol))
        except Exception:                                    # noqa: BLE001
            ...
        try:
            view = self.account_view()
            symbol = next(iter(self.tabs), '')
            tables = view.tables(limit=50, symbol=symbol) or {}
            for item in ((tables.get('positions') or {}).get('raw') or []):
                if item.get('symbol'):
                    out.append(str(item['symbol']))
        except Exception:                                    # noqa: BLE001
            ...
        return sorted(set(item for item in out if item))

    def push_alert(self, title: str, message: str, detail: str = '',
                   level: str = 'warning') -> None:
        """弹一个**模态提醒**（体检不通过 / 加到图表失败 等 ✓）

        只有顶部 toast 的话一闪就没，用户实测"没有提醒"✗ —— 这种需要用户
        知道并去改代码的错误，统一走弹窗。
        """
        self.push(_protocol.patch_alert(title, message, detail, level))

