# -*- coding: utf-8 -*-
"""指标选择器 / 后台指标任务命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from . import protocol as _protocol
from .app_helpers import (
    _as_params, _same_indicator_key, _merge_indicator_entry,
    _update_indicator_entry, _apply_indicator_styles, _apply_overlay_override,
    _attach_indicator_errors, _indicator_split)
from .feeds import pick_feed
from .kline_utils import kline_signature as _kline_signature

__all__ = ['IndicatorCommands']


class IndicatorCommands:
    COMMANDS = {
        'add_indicator': '_on_add_indicator',
        'indicator_menu': '_on_indicator_menu',
        'remove_indicator': '_on_remove_indicator',
        'indicator_job': '_on_indicator_job',
        'indicator_picker': '_on_indicator_picker',
    }

    def _on_indicator_job(self, payload=None) -> None:
        """指标计算任务：list / status / cancel / cancel_all ✓"""
        payload = payload or {}
        action = str(payload.get('action') or 'list').lower()
        registry = self.indicator_jobs()
        if action == 'cancel':
            job_id = str(payload.get('id') or payload.get('job_id') or '')
            if registry.cancel(job_id):
                self.push_log(f'已取消指标计算：{job_id}', 'info')
            else:
                self.push(_protocol.patch_toast(
                    f'任务不存在或已结束：{job_id}', 'warning'))
        elif action == 'cancel_all':
            cancelled = 0
            for job in registry.active():
                if registry.cancel(str(job.get('id') or '')):
                    cancelled += 1
            if cancelled:
                self.push_log(f'已取消 {cancelled} 个指标计算任务', 'info')
        elif action == 'clear_cache':
            instances = getattr(self, '_indicator_instance_registry', None)
            removed = 0
            try:
                if instances is not None:
                    removed = len(instances.stats())
                    instances.clear()
            except Exception:                                    # noqa: BLE001
                ...
            self.push_log(f'已清空指标实例缓存：{removed} 个', 'info')
            self.push(_protocol.patch_toast(
                f'已清空指标实例缓存（{removed} 个）', 'success'))
            self._push_ops_indicators()
        elif action == 'invalidate':
            instances = getattr(self, '_indicator_instance_registry', None)
            kind = str(payload.get('kind') or '').strip()
            symbol = str(payload.get('symbol') or '').strip()
            if not kind and not symbol:
                self.push(_protocol.patch_toast(
                    '失效指标实例需要 kind 或 symbol', 'warning'))
            else:
                removed = 0
                try:
                    invalidate = getattr(instances, 'invalidate_kind', None)
                    if callable(invalidate):
                        removed = int(invalidate(kind=kind, symbol=symbol) or 0)
                except Exception:                            # noqa: BLE001
                    ...
                self.push_log(
                    f'已失效指标实例：{kind or "*"} / {symbol or "*"}'
                    f'（{removed} 个）', 'info')
                self.push(_protocol.patch_toast(
                    f'已失效指标实例（{removed} 个）', 'success'))
                self._push_ops_indicators()
        elif action == 'reset_stats':
            instances = getattr(self, '_indicator_instance_registry', None)
            jobs = getattr(self, '_indicator_job_registry', None)
            reset_instances = 0
            removed_jobs = 0
            try:
                reset = getattr(instances, 'reset_stats', None)
                if callable(reset):
                    reset_instances = int(reset() or 0)
            except Exception:                                    # noqa: BLE001
                ...
            try:
                reset = getattr(jobs, 'reset_stats', None)
                if callable(reset):
                    removed_jobs = int(reset() or 0)
            except Exception:                                    # noqa: BLE001
                ...
            self.push_log(
                f'指标统计已重置：实例 {reset_instances} 个 / '
                f'结束任务 {removed_jobs} 个', 'info')
            self.push(_protocol.patch_toast(
                f'指标统计已重置（实例 {reset_instances} · 任务 {removed_jobs}）',
                'success'))
            self._push_ops_indicators()
        self._push_indicator_jobs()


    @staticmethod
    def _picker_async_enabled() -> bool:
        """选择器冷启动是否放后台（生产默认开，测试默认关）✓"""
        raw = str(os.environ.get('MINIBT_DESK_PICKER_ASYNC') or '').strip()
        if raw:
            return raw.lower() not in ('0', 'false', 'off', 'no')
        return not os.environ.get('PYTEST_CURRENT_TEST')

    def _push_indicator_picker(self, items, error: str,
                               payload=None, *, loading: bool = False) -> None:
        from . import user_prefs as _prefs
        payload = payload or {}

        def count(rows):
            out: dict[str, int] = {}
            for row in rows:
                key = str(row.get('section') or '')
                out[key] = out.get(key, 0) + 1
            return out

        counts = count(items)
        if not error and not loading:
            self.push_log('指标选择器：' + ' · '.join(
                f'{key}={value}' for key, value in sorted(counts.items())),
                'info')
        self.push({'type': 'indicator_picker',
                   'groups': self._picker_groups(),
                   'items': items,
                   'counts': counts,
                   'total': len(items),
                   'error': error,
                   'loading': bool(loading),
                   'reload': bool(payload.get('reload')),
                   'favorites': _prefs.favorites('indicator'),
                   'strategyFavorites': _prefs.favorites('strategy')})

    def _on_indicator_picker(self, payload) -> None:
        """「更多指标和策略…」→ 选择器（分组 + 条目 + 收藏 ✓）

        ⚠ 必须**永远有回包**：以前 `picker_items()` 一抛异常整份选择器就空白
        （用户看到「0 个 / 没有匹配的指标」✗）；现在兜住、把错误带给前端，
        并且「只有常用 6 个」时强制重建一次目录 ✓

        ★ 生产环境目录冷启动 / 重建都放后台（`catalog_async`）：主线程先回
        缓存（可能为空 + loading），建好后回调补推完整选择器；测试默认同步
        （`MINIBT_DESK_PICKER_ASYNC=1` 可显式启用异步）✓
        """
        payload = payload or {}
        async_mode = self._picker_async_enabled()
        from_ready = bool(payload.get('_from_ready'))
        try:
            if async_mode:
                items = self.picker_items(
                    allow_background=True,
                    on_ready=lambda _rows: self._on_indicator_picker(
                        {**payload, '_from_ready': True}))
            else:
                items = self.picker_items()
            error = ''
        except Exception as exc:                                 # noqa: BLE001
            items = []
            error = repr(exc)
            self.push_log(f'指标选择器加载失败：{exc!r}', 'error')
            self.push(_protocol.patch_toast(f'指标选择器加载失败：{exc!r}',
                                            'error'))
        counts = {}
        for row in items:
            key = str(row.get('section') or '')
            counts[key] = counts.get(key, 0) + 1
        loading = False
        if async_mode:
            if not error and len(items) <= 6:
                from . import indicator_catalog as _cat
                if from_ready:
                    error = '指标目录为空（minibt.indicators 反射失败）'
                else:
                    loading = True
                    try:
                        _cat.catalog_async(
                            on_ready=lambda _rows: self._on_indicator_picker(
                                {**payload, '_from_ready': True}),
                            refresh=True)
                    except Exception as exc:                     # noqa: BLE001
                        error = repr(exc)
                        loading = False
        elif not error and len(items) <= 6:
            from . import indicator_catalog as _cat
            try:
                _cat.catalog(refresh=True)
            except Exception as exc:                             # noqa: BLE001
                error = repr(exc)
            else:
                try:
                    items = self.picker_items()
                except Exception as exc:                         # noqa: BLE001
                    error = repr(exc)
                if len(items) <= 6 and not error:
                    error = '指标目录为空（minibt.indicators 反射失败）'
        if async_mode and items:
            loading = False
        self._push_indicator_picker(items, error, payload, loading=loading)

    def _on_remove_indicator(self, payload) -> None:
        """删指标（**支持按格** ✓）

        `cell` 缺省 = 0（第 1 格，也就是 tab 的指标列表）；`cell>0` 删该格
        自己的那份（多布局各格指标独立 ✓）；`key='*'` 清空（`cell` 缺省时
        清 **所有** 格，即工具栏「删除全部指标」✓）。
        """
        symbol = str(payload.get('symbol') or '')
        key = str(payload.get('key') or '')
        if key.upper() in ('*', 'ALL'):
            key = '*'
        # ★ 只读叠加（本地 / 实时）：按 key 删，不影响策略 / 指标 ✓
        if str(payload.get('kind') or '') == 'overlay':
            if payload.get('local'):
                self._remove_local_overlay(
                    str(payload.get('key') or ''),
                    str(payload.get('page') or ''))
            else:
                self._remove_realtime_overlay(
                    str(payload.get('key') or ''),
                    str(payload.get('page') or ''))
            return
        # ★ 删策略（`kind='strategy'` / key = st|strategy ✓）
        if str(payload.get('kind') or '') == 'strategy' or key in (
                'st', 'strategy'):
            self._remove_strategy_of(symbol)
            return
        symbol = self._resolve_tab_symbol(symbol)
        info = self.tabs.setdefault(symbol, {})
        cell = int(payload.get('cell') or 0)
        layout = dict(info.get('layout') or {})
        cells = [dict(item) for item in (layout.get('cells') or [])]
        if key.startswith(('rl:', 'research:')):
            parts = key.split(':')
            snapshot_id = parts[1] if len(parts) >= 2 else ''
            if not self._drop_research_entry(info, cell, snapshot_id):
                self._drop_research_entry(info, cell)
            self.push(self.indicator_payload(symbol))
            self._push_cell_indicators(symbol, info)
            self.push_log(f'已移除研究图层：{key}', 'info')
            return
        if key == '*':
            if payload.get('cell') is None:
                # 策略也一起删（含 runner / 所有格的策略线 ✓）
                self._remove_strategy_of(symbol)
                info = self.tabs.setdefault(symbol, {})
                layout = dict(info.get('layout') or {})
                cells = [dict(item) for item in (layout.get('cells') or [])]
                info['indicators'] = []                # 全部移除（所有格 ✓）
                info.pop('research_layers', None)
                for index in range(len(cells)):
                    cells[index]['indicators'] = []
            elif cell <= 0:
                self._drop_research_entry(info, 0)
                # ★ 第 1 格（单图就是这一格）：指标存在 `info['indicators']`，
                #   而 `cells` 往往是**空的**（没存布局）→ 以前 `_drop_cell_indicators`
                #   直接 return，工具栏「删除全部指标」点了没反应 ✗
                #   （用户 2026-11-06：加载 uta_macd 模板后删不掉，本地图表正常）
                info['indicators'] = []
                if cells:
                    cells[0] = dict(cells[0], indicators=[])
            else:
                self._drop_research_entry(info, cell)
                self._drop_cell_indicators(info, cells, cell, '')
        elif cell > 0:
            self._drop_cell_indicators(info, cells, cell, key)
        else:
            def matches(item) -> bool:
                return _same_indicator_key(item.get('key'), key)

            info['indicators'] = [item for item in info.get('indicators', [])
                                  if not matches(item)]
            if cells:
                cells[0] = dict(cells[0], indicators=[
                    dict(item) for item in info['indicators']])
        if cells:
            layout['cells'] = cells
            info['layout'] = layout
        self.push(self.indicator_payload(symbol))
        self._push_cell_indicators(symbol, info)
        # 某格删空了 → 前端要收到「空补丁」才会把那格的线清掉 ✓
        # ★ 但**不能连策略线一起清掉**：以前这里推的是裸 `items: []` →
        #   在有策略的格子里删一个指标，主图均线也跟着消失（下一拍策略补丁
        #   又恢复，看起来就是「轮流消失 / 出现」✗，用户 2026-10-30 实测）
        if key == '*' and (payload.get('cell') is None
                           or int(payload.get('cell') or 0) <= 0):
            if payload.get('cell') is None:
                # 所有格都清了 → 每格都推一次空补丁 ✓
                for index in range(1, len(cells)):
                    self.push({'type': 'indicator', 'symbol': symbol,
                               'cell': index, 'items': [],
                               'strategy': '', 'strategyContracts': []})
            else:
                # 只清第 1 格 → 该格的空补丁（策略线不动 ✓）
                group, strat_name, contracts = self._cell_strategy_group(
                    info, 0, symbol)
                self.push({'type': 'indicator', 'symbol': symbol, 'cell': 0,
                           'items': list(group), 'strategy': strat_name,
                           'strategyContracts': contracts})
        elif payload.get('cell') is not None and int(
                payload.get('cell') or 0) > 0:
            index = int(payload.get('cell') or 0)
            cell_record = (cells[index] if index < len(cells) else {}) or {}
            remaining = list(cell_record.get('indicators') or [])
            group, strat_name, contracts = self._cell_strategy_group(
                info, index, str(cell_record.get('symbol') or symbol))
            self.push({'type': 'indicator', 'symbol': symbol,
                       'cell': index,
                       'items': list(group) + remaining,
                       'strategy': strat_name,
                       'strategyContracts': contracts})

    def _on_indicator_menu(self, payload) -> None:
        """工具栏「指标」→ 常用 6 个 + **完整指标库**（459 个，可搜索 ✓）"""
        from . import indicators as _ind
        symbol = str(payload.get('symbol') or '')
        items = [{'key': item['key'], 'label': item['label'],
                  'group': '常用', 'overlap': item['overlay'],
                  'params': [{'name': param['name'],
                              'label': param.get('label', param['name']),
                              'default': param['default'],
                              'type': param.get('type', 'float')}
                             for param in item.get('params', [])]}
                 for item in _ind.CATALOG]
        try:
            from . import orderflow as _orderflow
            items.extend([{
                'key': item['key'], 'label': item['label'],
                'group': '订单流', 'overlap': bool(item.get('overlay')),
                'params': [],
            } for item in _orderflow.CATALOG])
        except Exception:                                        # noqa: BLE001
            ...
        try:
            from . import indicator_catalog as _cat
            # ★ 非阻塞：首次构建要反射 8 个指标库（2~5s），启动时同步跑会把
            #   Qt 主线程占满 → 启动动画停住、鼠标一直转圈（用户 2026-12-09 ✗）
            items.extend(_cat.catalog_async(
                on_ready=lambda _rows: self._on_catalog_ready(symbol)))
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'指标目录加载失败: {error!r}', 'warning')
        try:
            from . import personal as _pi
            items.extend(_pi.scan_async('indicator',
                                        on_ready=self._on_personal_scanned))
            # 策略只登记展示；同样走缓存（后台刷新，别卡住界面 ✓）
            items.extend(_pi.scan_async('strategy',
                                        on_ready=self._on_personal_scanned))
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'个人指标加载失败: {error!r}', 'warning')
        # ★ `open=False` = **只刷新数据，别弹菜单**（启动时后台建库 / 扫个人脚本
        #   完成后的补推就走这条）；用户点「指标」按钮才是 `open=True` ✓
        #   （用户 2026-12-09：启动后指标搜索菜单自己弹出来了 ✗）
        self.push({'type': 'indicator_menu', 'symbol': symbol,
                   'items': items, 'open': bool(payload.get('open', True))})


    def _on_add_indicator(self, payload) -> bool:
        """加指标到图表；**返回是否真的加上**（失败已弹窗 + 写日志）✓

        返回值给「编辑器 → 加到图表」用：以前它不管成没成都提示「已加到图表」
        （用户实测 2026-10-31：`test_indicator` 报错没加上，却弹了 SUCCESS ✗）
        """
        from . import indicators as _ind
        # ★ 让工具（desk_add_indicator）知道「已登记但这一格没 K 线」→ 回话别
        #   骗模型说"已加指标"（用户 2026-12-17：九格图第 5 格加了看不到线 ✗）
        self._indicator_data_missing = None
        # ★ 多布局：前端发的是**该格合约**（`symbolForCell(cell)`），不是 tab 名。
        #   不解析就会 `setdefault(格子合约)` 建出一个幽灵 tab → 指标落到那个
        #   空 tab 的第 1 格上，页面上什么也看不到（用户 2026-10-30 反馈 ✗）。
        #   `_on_remove_indicator` / `_on_layout_sync` 早就这么做了 ✓
        page = str(payload.get('page') or '')
        # ★ 第 57 轮：带 page 的请求优先按页签 owner 归到对应 tab（`chart:X~2`
        #   的格 2 合约可能只出现在第 2 页布局里；`_resolve_tab_symbol` 以前只
        #   扫 tabs → 恢复指标会建幽灵 tab / 落错格 ✗）。无 page 仍走格子解析 ✓
        symbol = str(payload.get('symbol') or '')
        page_owner = (self._page_symbol(page)
                      if page.startswith('chart:') else '')
        if page_owner and page_owner in self.tabs:
            symbol = page_owner
        else:
            symbol = self._resolve_tab_symbol(symbol)
        raw_batch = payload.get('entries')
        batch_rows = ([row for row in raw_batch if isinstance(row, dict)]
                      if isinstance(raw_batch, list) else [])
        is_batch = bool(batch_rows)
        raw_keys = ([str(row.get('key') or '') for row in batch_rows]
                    if is_batch else [str(payload.get('key') or '')])
        known = _ind.known_keys()
        if not symbol or not raw_keys or any(not item for item in raw_keys):
            return False
        normalized_keys: list[str] = []
        for raw_key in raw_keys:
            key = raw_key
            if key.upper() in known:
                key = key.upper()
            elif key.startswith('pi:'):
                from . import personal as _pi
                # ★ 兼容旧工作区里的文件级 key（pi:basic/live_trading_modes
                #   → pi:basic/live_trading_modes#CCI）✓
                scanned = _pi.scan('indicator')
                entries = {item['key']: item for item in scanned}
                if key not in entries:
                    resolved = _pi.resolve_key(key, entries=scanned)
                    if resolved != key:
                        self.push_log(
                            f'个人指标旧 key 已迁移：{key} → {resolved}', 'info')
                        key = resolved
                if key not in entries:
                    message = (f'加指标失败：{key} 不在「我的脚本」里'
                               '（目录没收录 / 没有 BtIndicator 类或函数 / 语法错误）')
                    self.push_log(message, 'error')          # 运行日志里能看到 ✓
                    self.push(_protocol.patch_toast(message, 'warning'))
                    return False
                # ★ A5：加到图表前预检（危险调用 / 运行时报错提前给出具体行号）
                pre = self._preflight_personal_key(key, kind='indicator')
                if not pre.get('ok'):
                    where = (f'（第 {pre.get("line")} 行）'
                             if pre.get('line') else '')
                    message = (f'加指标失败：{key} 预检未通过：'
                               f'{pre.get("error") or "脚本无效"}{where}')
                    self.push_log(message, 'error')
                    self.push(_protocol.patch_toast(message, 'warning'))
                    return False
            else:
                from . import indicator_catalog as _cat
                if _cat.entry(key) is None:
                    self.push(_protocol.patch_toast(f'未知指标 {key}', 'warning'))
                    return False
            normalized_keys.append(key)
        key = normalized_keys[0]
        shared_info = self.tabs.setdefault(symbol, {})
        page = str(payload.get('page') or '')
        page_key = page or f'chart:{symbol}'
        # ★ 第 53 轮：同合约多页恢复指标按页归属 ✓
        #   - 规范页 / 未带 page：info 就是共享 `tabs[symbol]`（兼容旧前端/测试）
        #   - `chart:X~2`：布局 / 格子级指标写本页自己的 _PageInfo；第 1 格
        #     指标列表仍与合约共享（`indicators` 不在 PAGE_KEYS，读写父级）
        info = self._page_info(page, symbol) if page else shared_info
        restore = bool(payload.get('restore'))
        cell = max(0, int(payload.get('cell') or 0))
        # 新页尚未收到 layout_sync → 可先以规范页布局为骨架（写时复制到本页）
        layout_now = info.get('layout')
        if isinstance(layout_now, dict) and layout_now:
            layout = dict(layout_now)
        else:
            parent_layout = shared_info.get('layout')
            layout = (dict(parent_layout)
                      if isinstance(parent_layout, dict) else {})
        cells = [dict(item) for item in (layout.get('cells') or [])]
        # ★ 只登记了 `symbols`（前端 `layout_sync` 之前 / 老布局）→ 按 symbols
        #   补齐 `cells`：否则 `cell >= len(cells)` 会把第 2 格静音退回第 1 格 ✗
        names = [str(item or '') for item in (layout.get('symbols') or [])]
        if names and len(cells) < len(names):
            cells += [{'symbol': names[index], 'indicators': []}
                      for index in range(len(cells), len(names))]
        if cell >= len(cells):
            # 布局未建 / 非法 cell → 退回第 1 格，避免越界
            cell = 0
        # ★ 指标和策略**共存**（P66）：加指标不动策略 ✓
        if cell > 0:
            cell_record = cells[cell] if cells else {}
            selected = list(cell_record.get('indicators') or [])
        else:
            selected = list(shared_info.get('indicators', []))
        # ★ 参数记忆：没传的参数用**上次保存的**，传了就用这次的并持久化 ✓
        passed = _as_params(payload.get('params'))
        merged_params = {**self.saved_indicator_params(key), **passed}
        if passed:
            self.remember_indicator_params(key, passed)
        # ★ 设置页「应用」= 更新这一条实例；指标菜单添加 = 永远新实例
        # ★ 第 53 轮：启动恢复（restore=True）幂等 —— 同 key 已恢复过则跳过，
        #   否则同合约双页恢复同一指标会 merge 出 `KEY#2` 幽灵实例 ✗
        if is_batch:
            # ★ 整格指标一次性恢复：同名同参数多实例按 uid / 出现顺序完整保留；
            #   并且只计算、推送一次，避免逐个加载副图指标时旧副图先消失 ✓
            if payload.get('replace', True):
                selected = []
            for index, row in enumerate(batch_rows):
                row_key = normalized_keys[index]
                row_passed = _as_params(row.get('params'))
                row_params = {**self.saved_indicator_params(row_key),
                              **row_passed}
                if row_passed:
                    self.remember_indicator_params(row_key, row_passed)
                row_uid = str(row.get('uid') or '').strip()
                if row_uid:
                    instance_key = f'{row_key}#{row_uid}'
                    if any(_same_indicator_key(item.get('key'), instance_key)
                           for item in selected):
                        continue
                    selected = _merge_indicator_entry(
                        selected, row_key, row_params, row.get('overlay'),
                        uid=row_uid)
                else:
                    if restore and not payload.get('replace', True) and any(
                            str(item.get('key') or '') == row_key
                            for item in selected):
                        continue
                    selected = _merge_indicator_entry(
                        selected, row_key, row_params, row.get('overlay'))
        elif payload.get('update'):
            selected, _found = _update_indicator_entry(
                selected, key, merged_params,
                str(payload.get('instance') or payload.get('key') or ''),
                payload.get('overlay'))
            if not _found:
                selected = _merge_indicator_entry(
                    selected, key, merged_params, payload.get('overlay'))
        elif restore and str(payload.get('uid') or '').strip():
            instance_key = f"{key}#{str(payload.get('uid')).strip()}"
            if any(_same_indicator_key(item.get('key'), instance_key)
                   for item in selected):
                pass
            else:
                selected = _merge_indicator_entry(
                    selected, key, merged_params, payload.get('overlay'),
                    uid=str(payload.get('uid')).strip())
        elif restore and any(
                str(item.get('key') or '') == key for item in selected):
            pass
        else:
            selected = _merge_indicator_entry(
                selected, key, merged_params, payload.get('overlay'))
        if cell == 0:
            shared_info['indicators'] = selected
        if cells:
            cells[cell] = dict(cells[cell] if cell < len(cells) else {},
                               indicators=list(selected))
            layout['cells'] = cells
            info['layout'] = layout

        def selected_now() -> list:
            """当前这一格**最新**的指标配置（异步计算期间可能又加了新指标）"""
            try:
                if cell == 0:
                    return [dict(item) for item in
                            (shared_info.get('indicators') or [])]
                lay = info.get('layout') or {}
                rows = lay.get('cells') or []
                if cell < len(rows) and isinstance(rows[cell], dict):
                    return [dict(item) for item in
                            (rows[cell].get('indicators') or [])]
            except Exception:                                    # noqa: BLE001
                ...
            return [dict(item) for item in (selected or [])]

        def selection_sig(rows: list) -> str:
            return json.dumps(rows or [], sort_keys=True, default=str,
                              ensure_ascii=False)

        # ★ 指标算不出来（参数非法 / 数据不够 / 脚本报错）→ **不加载上图表**：
        #   先把刚加的那一条撤回去，再弹窗 + 写日志（用户要求 ✓）
        def compute() -> bool:
            nonlocal selected
            # ★ 连续快速添加多个指标时每个请求都在后台线程算；旧线程若拿
            #   发起时的旧 selected 快照推送，会把后面刚加的指标覆盖掉
            #   （第 4 条不出现、加到第 5 条才出现第 4 条 ✗）。计算前先对齐
            #   到这一格的最新配置，推送前再次校验，过期结果直接丢弃 ✓
            latest = selected_now()
            if selection_sig(latest) != selection_sig(selected):
                selected = latest
            sig_used = selection_sig(selected)
            errors: dict[str, str] = {}
            buffered: list = []
            if cell == 0:
                payload_out = self.indicator_payload(
                    symbol, errors=errors, page=page_key)
            else:
                cell_symbol = str(cells[cell].get('symbol') or symbol)
                payload_out = self._cell_indicator_payload(
                    symbol, info, cell, cell_symbol, selected, errors=errors,
                    page=page_key)
                # ★ `symbol` 必须是**主 tab**（前端 `pages.get('chart:<symbol>')`
                #   按它找页面）；`cell` 指定格子 —— 和 `_push_cell_indicators` 一致 ✓
            buffered = [payload_out]
            if payload_out.get('dataMissing'):
                # ★ K 线还是占位表（TqSdk 历史还在下载 / 刚切合约 / 开盘前）→
                #   先把指标留在配置里，别推空补丁也不回滚；数据到了节拍器会
                #   自动全量补推 ✓（cell 0 同样处理：启动恢复时历史常要 5~10 秒，
                #   以前用占位 frame 直接推空 items / 回滚 → 重启后指标像没恢复 ✗）
                if cell > 0:
                    # ★ 必须标 dirty：`_push_cell_bars` 的补推带**节流**（`_cell_ind_at`），
                    #   不标的话数据到位那一拍可能正好被节流挡掉，下一拍 K 线指纹没变
                    #   又不进分支 → 这一格加的指标**永远不显示**（用户 2026-12-17）
                    info.setdefault('_cell_ind_dirty', {})[cell] = True
                    self._indicator_data_missing = int(cell)
                    self.push_log(
                        f'指标 {key.split(":")[0]} 已登记，但第 {cell + 1} 格的 K 线'
                        '还没到（行情占位表）→ 数据到位后自动显示',
                        'warning')
                else:
                    shared_info.pop('_ind_cache', None)
                    if info is not shared_info:
                        info.pop('_ind_cache', None)
                    self.push_log(
                        f'指标 {key.split(":")[0]} 已登记，K 线还在加载'
                        '（占位表）→ 数据到位后自动显示', 'info')
                return True
            reason = errors.get(key) or errors.get(str(key).upper())
            if reason:
                # 过期线程（用户已继续加/改其它指标）不能回滚最新配置 ✓
                if selection_sig(selected_now()) != sig_used:
                    return False
                reverted = [item for item in selected
                            if item.get('key') != key]
                if cell == 0:
                    shared_info['indicators'] = reverted
                if cells:
                    cells[cell] = dict(cells[cell], indicators=list(reverted))
                    info['layout'] = layout
                message = f'指标 {key.split(":")[0]} 加不上图：{reason}'
                self.push_log(message, 'error')
                self.push(_protocol.patch_toast(
                    f'指标加不上图：{key.split(":")[0]}', 'error',
                    detail=str(reason)[:300]))
                # 撤掉之后再推一次（图上干净，和没点过一样 ✓）
                if cell == 0:
                    self.push(self.indicator_payload(
                        symbol, page=page_key))
                else:
                    self.push(self._cell_indicator_payload(
                        symbol, info, cell,
                        str(cells[cell].get('symbol') or symbol), reverted,
                        page=page_key))
                return False
            # ★ 推送前最后校验一次：期间又有新请求改了配置 → 本次结果过期，
            #   不要推（最新那次请求的后台线程会推完整结果）✓
            if selection_sig(selected_now()) != sig_used:
                return True
            for item in buffered:
                self.push(item)
            return True

        def run_compute() -> bool:
            try:
                return compute()
            finally:
                busy_now = info.get('_ind_add_busy')
                if isinstance(busy_now, dict) and busy_now.get(cell) == key:
                    busy_now.pop(cell, None)

        # ★ 添加指标 = 首个 miss 可能同步等 worker / 个人脚本计算（几十~几秒）：
        #   生产环境从前端命令进来时整段丢后台（和 local_add_indicator 一致），
        #   主线程立即返回；测试默认同步（环境变量可显式启用后台）✓
        async_add = False
        if str(getattr(self, '_in_command', '') or '') in (
                'add_indicator', 'editor_add_indicator'):
            raw_async = str(os.environ.get('MINIBT_DESK_ADD_INDICATOR_ASYNC')
                            or '').strip()
            if raw_async:
                async_add = raw_async.lower() not in ('0', 'false', 'off', 'no')
            else:
                async_add = not os.environ.get('PYTEST_CURRENT_TEST')
        if not async_add:
            # 单测 / 显式测试后台：允许命令上下文 + 环境变量 opt-in
            raw_async = str(os.environ.get('MINIBT_DESK_ADD_INDICATOR_ASYNC')
                            or '').strip()
            if raw_async and raw_async.lower() not in (
                    '0', 'false', 'off', 'no'):
                async_add = str(getattr(self, '_in_command', '') or '') in (
                    'add_indicator', 'editor_add_indicator')
        if async_add:
            try:
                info.setdefault('_ind_add_busy', {})[cell] = key
                threading.Thread(
                    target=run_compute, name=f'desk-ind-add-{symbol}',
                    daemon=True).start()
                return True
            except Exception:                                    # noqa: BLE001
                busy_now = info.get('_ind_add_busy')
                if isinstance(busy_now, dict):
                    busy_now.pop(cell, None)
        return run_compute()

    def indicator_payload(self, symbol: str, frame=None,
                          errors=None, page: str = '',
                          frame_cycle: int = 0) -> dict[str, Any]:
        """算当前 tab 选中的指标（常用 6 个同步；完整库走后台 ✓）

        ``errors``：出错的指标 ``{key: 信息}``（「加到图表」据此回滚 + 弹窗 ✓）
        ``page``：实时页的**页签 id**（`chart:SHFE.ad2612~2`）。同一合约开多页时
        策略 / 布局按页取，否则第二页会继承第一页的策略（用户 2026-11-20 实测 ✗）
        """
        from . import indicators as _ind
        from .app import _attach_indicator_params
        info = self._page_info(page, symbol)
        # ★ 策略和指标**共存**（P66）：策略最多 1 个，指标不限 ✓
        strategy_items = list(info.get('strategy_items') or [])
        strategy_name = (info.get('strategy') or {}).get('name', '')
        strategy_items = self._cell0_strategy_items(info, symbol)
        layout_now = info.get('layout') or {}
        layout_cells_now = layout_now.get('cells') or []
        cell0_symbol = ''
        if layout_cells_now and isinstance(layout_cells_now[0], dict):
            cell0_symbol = str(layout_cells_now[0].get('symbol') or '')
        if not cell0_symbol:
            layout_syms = [str(item or '') for item in
                           (layout_now.get('symbols') or [])]
            cell0_symbol = layout_syms[0] if layout_syms and layout_syms[0] \
                else symbol
        # ★ 第 62 轮：cell0 的**实际合约**可能已经不是 tab 主合约（左右布局里把
        #   左格从 l2701 切到 l2705，页签 id 仍是 chart:DCE.l2701）。
        #   指标计算 / 缓存键 / 行情源 / 预警值必须用 cell0 的实际合约，
        #   以前全用 `symbol`（tab 主合约）→ 左格指标算成旧合约（用户实测：
        #   K 线 7893，Envelope 却在 9158 附近），回放重算才正常 ✗
        data_symbol = cell0_symbol or symbol
        research_items, research_desc = self._research_for_info_cell(
            info, 0, cell0_symbol or symbol)
        page_key = str(page or f'chart:{symbol}')
        overlay_records = self._realtime_overlay_records(symbol, page_key)
        overlay_items: list = []
        for record in overlay_records:
            overlay_items += self._overlay_lines_for(
                record, symbol, cell0_symbol or symbol)
        overlay_meta = self._overlay_metadata(overlay_records)
        selected = info.get('indicators') or []
        if not selected and not strategy_items and not overlay_items:
            items_only = list(research_items) if research_items else []
            if items_only:
                self._remember_indicator_values(
                    data_symbol, str(page or f'chart:{symbol}'), items_only)
            return {'page': page_key,
                    'type': 'indicator', 'symbol': symbol,
                    'items': items_only,
                    'overlays': overlay_meta,
                    'strategy': '', 'strategyContracts': [],
                    'researchLayers': research_desc}
        feed = (pick_feed(self.feeds, data_symbol)
                or info.get('feed') or pick_feed(self.feeds, symbol))
        if frame is None:
            frame = feed.klines(data_symbol, info.get('cycle') or 60,
                                self.tab_length(info)) \
                if feed is not None else None
        known = _ind.known_keys()
        def _local_base(item) -> str:
            return _indicator_split(str(item.get('key') or ''))[0]
        builtin = [item for item in selected
                   if _local_base(item).upper() in known]
        personal = [item for item in selected
                    if _local_base(item).startswith('pi:')]
        custom = [item for item in selected
                  if _local_base(item).upper() not in known
                  and not _local_base(item).startswith('pi:')]
        # ★ `limit` 必须覆盖**全部**已加载 K 线（原来默认 600 →
        #   1000 根的图指标只画到 60% 处，看起来像“只从 1/3 开始算”✗）
        chart_frame_key = (
            f'chart:{page or symbol}:{data_symbol}:'
            f'{int(frame_cycle or info.get("cycle") or 60)}')
        # ★ 占位表（TqSdk 历史还在下载：datetime=0 / close=NaN）：
        #   指标先登记，但不要拿空 frame 推空线 / 也不要写进 `_ind_cache`
        #   （否则真正 K 线到了会被缓存当成"没变化"跳过 ✗）
        ready = bool(frame is None or not len(frame)
                     or _kline_signature(frame)[0] > 0)
        payload = self._compute_builtin(
            data_symbol, frame, builtin,
            limit=max(600, len(frame) if frame is not None else 600),
            errors=errors, frame_key=chart_frame_key,
            owner=str(page or f'chart:{symbol}'),
            cycle=int(frame_cycle or info.get('cycle') or 60),
            async_owner=info)
        builtin_pending = bool(payload.get('pending'))
        builtin_pending_keys = list(payload.get('pending_keys') or [])
        # ★ 完整库指标（custom）后台重算期间：优先拿上一份完整结果垫底，
        #   这样同步补丁仍是完整 item 集合 → 能压成 `mode='last'` 增量；
        #   否则每秒回退成缺 custom 的 pending 全量 → 前端整份重绘卡死 ✗
        cached_custom: list = []
        missing_custom: list = []
        previous_full = list(info.get('_ind_full_items') or [])
        full_symbol = str(info.get('_ind_full_symbol') or '')
        if full_symbol and full_symbol != data_symbol:
            # ★ 第 64 轮：全量基线属于另一个 cell0 合约 → 不能拿来垫底 ✓
            previous_full = []
        # 只有缓存对应**同一帧**（新 K 线 / 切数据后旧 custom 时间戳已过期）
        # 才能拿旧 custom 垫底；否则等后台新结果，避免同步推旧时间轴全量 ✗
        try:
            cache_now = info.get('_ind_cache') or {}
            cache_ok = bool(
                cache_now
                and frame is not None
                and cache_now.get('symbol') in (None, data_symbol)
                and (not full_symbol or full_symbol == data_symbol)
                and cache_now.get('time') == self._frame_stamp(frame)
                and cache_now.get('length') == len(frame)
                and cache_now.get('sig') == self._indicator_sig(
                    info.get('indicators') or []))
        except Exception:                                    # noqa: BLE001
            cache_ok = False
        if custom and previous_full and cache_ok:
            for entry in custom:
                raw_key = str(entry.get('key') or '')
                base, uid = _indicator_split(raw_key)
                matched = [item for item in previous_full
                           if isinstance(item, dict)
                           and self._indicator_item_matches(
                               item, base, uid)]
                if matched:
                    cached_custom.extend(matched)
                else:
                    missing_custom.append(entry)
        else:
            missing_custom = list(custom)
        # 同步先标 pending 仅当仍有完全没算过的 custom；已有缓存垫底时
        # 可以按完整集推增量（后台算完会再推最新值 ✓）
        payload['pending'] = bool(missing_custom) or builtin_pending
        # ★ v1.3.7-109：pending 时前端"只加不删"会把**已删掉的**旧指标留在图上 ✗
        #   （用户实测：格 1 还挂着一个大写 `tqta_MACD`，删除菜单里又看不到）
        #   → 把"还在算的 key"也告诉前端，前端只保留 `items + pending_keys` 的序列
        pending_keys = [str(item.get('key') or '')
                        for item in missing_custom
                        if str(item.get('key') or '')]
        for value in builtin_pending_keys:
            if value and value not in pending_keys:
                pending_keys.append(value)
        payload['pending_keys'] = pending_keys
        base_items = list(payload.get('items') or [])
        personal_items = self._compute_personal(
            frame, personal, errors, frame_key=chart_frame_key,
            symbol=data_symbol,
            cycle=int(frame_cycle or info.get('cycle') or 60),
            owner=str(page or f'chart:{symbol}'))
        payload['items'] = base_items + list(personal_items) \
            + list(cached_custom)
        if custom:
            # ★ 后台线程拿到的是**独立快照**（只含 builtin + personal）：
            #   以前直接传 `payload` 引用，随后这里又往 payload.items 前插
            #   策略线/缓存 custom → 后台合并时再插一遍 → 每拍重复累积
            #   （5→8→11→…把 3000 点数组越堆越多，前端直接卡死 ✗）
            async_payload = dict(payload)
            async_payload['items'] = base_items + list(personal_items)
            async_payload.pop('pending_keys', None)
            self._compute_custom(
                data_symbol, info, frame, custom, async_payload, errors,
                frame_key=f'custom:{chart_frame_key}',
                owner=str(page or f'chart:{symbol}'))
        _attach_indicator_params(payload, self._with_saved_params(selected))
        _attach_indicator_errors(payload, errors, self._with_saved_params(selected))
        _apply_overlay_override(payload, selected)
        _apply_indicator_styles(payload, selected)
        if not ready:
            payload['pending'] = True
            payload['dataMissing'] = True
        if strategy_items or overlay_items:     # 策略 / 只读叠加放最前 ✓
            payload['items'] = list(strategy_items) + list(overlay_items) + \
                list(payload.get('items') or [])
        if research_items:
            payload['items'] = list(payload.get('items') or []) + \
                list(research_items)
        payload['overlays'] = overlay_meta
        payload['researchLayers'] = research_desc
        # 始终带 strategy（空字符串 = 清掉旧策略图例；不传前端会保留旧名 ✗）
        payload['strategy'] = strategy_name
        # 前端工作区快照要能按路径恢复策略 ✓
        payload['strategyPath'] = str(
            ((info.get('strategy') or {}).get('path') if isinstance(
                info.get('strategy'), dict) else '') or '')
        strat_obj = (info.get('strategy')
                     if isinstance(info.get('strategy'), dict) else {})
        payload['strategyParams'] = dict(strat_obj.get('params') or {})
        payload['strategyParamMeta'] = dict(strat_obj.get('paramMeta') or {})
        # ★ 策略需要的合约数（前端布局菜单：格数 < 这个数就禁用 ✓）
        payload['strategyContracts'] = [
            str(item) for item in (info.get('strategy_contracts') or [])
        ] if strategy_name else []
        # ★ 指标线预警：记住每条线最新值（在后台计算线程里只写内存 ✓）
        self._remember_indicator_values(
            data_symbol, str(page or f'chart:{symbol}'),
            list(payload.get('items') or []))
        # ★ 没传 page（老的 symbol 级调用）→ 归到**规范页**
        #   否则前端会把它广播给同合约的每一页 → 第二页也"长出"策略 ✗
        payload['page'] = str(page or f'chart:{symbol}')
        # ★ 缓存完整结果：同一根 K 线内只更新最后一点时不用重算全历史 ✓
        if ready and frame is not None and len(frame):
            try:
                info['_ind_cache'] = {
                    'sig': self._indicator_sig(selected),
                    # ★ 第 63 轮：缓存标明对应 cell0 实际合约，切格后旧合约
                    #   同时间戳同长度也不会被误当成同一份缓存 ✓
                    'symbol': data_symbol,
                    'time': self._frame_stamp(frame),
                    'first': self._frame_first_stamp(frame),
                    'length': len(frame),
                    'close': float(frame['close'].iloc[-1]),
                    # ★ 缓存对应的是哪一周期 frame：切周期/fallback 旧周期时
                    #   必须区分，否则新周期第一帧会走增量把旧周期时间戳留下 ✗
                    'cycle': int(frame_cycle or info.get('cycle') or 60),
                    'items': list(payload.get('items') or []),
                }
            except Exception:                                # noqa: BLE001
                info.pop('_ind_cache', None)
        return payload


    def _indicator_payload_for(self, symbol: str, indicators: list,
                               errors=None, frame=None, thrift=False,
                               defer_custom=False, tab_symbol: str = '',
                               cell: int = 0, tail_rows: int = 0,
                               owner: str = '', page_info: dict | None = None):
        """指定指标列表 → 指标补丁（复用 indicator_payload 的分支 ✓）

        `frame`：调用方已经取到的 K 线（自己取会再查一次行情源 ✓）
        `thrift`：`limit` 只按实际长度（节拍器里每格用，省 CPU ✓）
        `page_info`：第 53 轮多页支持 —— 传入页级 _PageInfo 时，布局 / 周期 /
        feed 都按这一页取（否则同合约第二页第 2..N 格会读规范页的周期 ✗）
        """
        from . import indicators as _ind
        from .app import _attach_indicator_params
        info = self.tabs.get(symbol) or {}
        tab_info = (page_info if isinstance(page_info, dict)
                    else (self.tabs.get(tab_symbol) or info))
        layout = tab_info.get('layout') or {}
        cycles = [int(item or 0) for item in (layout.get('cycles') or [])]
        cycle = (cycles[int(cell)]
                 if 0 <= int(cell) < len(cycles) and cycles[int(cell)]
                 else int(tab_info.get('cycle') or info.get('cycle') or 60))
        feed = (tab_info.get('feed') or info.get('feed')
                or pick_feed(self.feeds, symbol) or self.current_feed())
        if frame is None:
            frame = (feed.klines(symbol, cycle, 500)
                     if feed is not None else None)
        # ★ 行情还是**占位表**（刚切到新合约 / 开盘前）→ 算出来全是空的：
        #   标 `pending` 让前端先**别删**旧线，等下一拍有数据再推 ✓
        ready = bool(frame is None
                     or (len(frame) and _kline_signature(frame)[0] > 0))
        limit = (max(1, len(frame)) if (thrift and frame is not None
                                        and len(frame)) else
                 max(600, len(frame) if frame is not None else 600))
        known = _ind.known_keys()

        def _cell_base(item) -> str:
            # 同 key 多实例带 `#2` 后缀：必须先拆出基础 key 再分类，
            # 否则内置指标的第二份会被误丢进完整库 custom → 永久 pending ✗
            return _indicator_split(str(item.get('key') or ''))[0]

        builtin = [item for item in indicators
                   if _cell_base(item).upper() in known]
        personal = [item for item in indicators
                    if _cell_base(item).startswith('pi:')]
        custom = [item for item in indicators
                  if _cell_base(item).upper() not in known
                  and not _cell_base(item).startswith('pi:')]
        # ★ worker 帧缓存按 (页, 合约, 周期) 共享：同合约 9 格不重复传帧 ✓
        cell_frame_key = (
            f'cell:{tab_symbol or symbol}:{symbol}:{int(cycle or 0)}')
        payload = self._compute_builtin(
            symbol, frame, builtin, limit=limit, errors=errors,
            frame_key=cell_frame_key, tail_rows=tail_rows,
            owner=str(owner or f'chart:{tab_symbol or symbol}'),
            cycle=int(cycle or 0), async_owner=tab_info,
            async_cell=int(cell))
        builtin_pending = bool(payload.get('pending'))
        builtin_pending_keys = list(payload.get('pending_keys') or [])
        # ★ 记录本次计算使用的周期（后台完整库签名 / 回调也要用 ✓）
        payload['cycle'] = int(cycle)
        payload['items'] = list(payload.get('items') or []) + \
            self._compute_personal(
                frame, personal, errors, frame_key=cell_frame_key,
                symbol=symbol, cycle=int(cycle or 0),
                owner=str(owner or f'chart:{tab_symbol or symbol}'))
        if custom and frame is not None and defer_custom and ready:
            # ★ 完整库指标（TV / TA-Lib / PandasTA…）放**后台线程**算：
            #   以前在这里同步算 → 加个指标要等好几秒、界面像卡住 ✗
            payload['pending'] = True
            # ★ 关键：必须告诉前端**还在算哪些 key**（否则格 2..N 每次
            #   `_push_cell_bars` 推 pending 快照时前端把旧 MACD 线删掉 →
            #   后台算完又加回来 → 副图一闪一闪 ✗ 用户 2026-12-16 实测）
            pending_keys = [
                str(item.get('key') or '') for item in custom
                if str(item.get('key') or '')]
            for value in builtin_pending_keys:
                if value and value not in pending_keys:
                    pending_keys.append(value)
            payload['pending_keys'] = pending_keys
            self._spawn_cell_custom(str(tab_symbol or symbol), symbol,
                                    int(cell), frame, custom, payload,
                                    limit=limit, errors=errors,
                                    frame_key=f'custom:{cell_frame_key}',
                                    owner=str(owner or f'chart:{tab_symbol or symbol}'))
        elif custom and frame is not None:
            try:
                holder = {'items': self._catalog_compute_shared(
                    frame, custom, symbol=symbol,
                    cycle=int(cycle or 0),
                    owner=str(owner or f'chart:{tab_symbol or symbol}'),
                    limit=limit, errors=errors)}
                _attach_indicator_params(holder, custom)
                payload['items'] += list(holder.get('items') or [])
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'{symbol} 指标计算失败：{error!r}',
                              'warning')
        _attach_indicator_params(payload, self._with_saved_params(indicators))
        _attach_indicator_errors(payload, errors,
                                 self._with_saved_params(indicators))
        _apply_overlay_override(payload, indicators)
        _apply_indicator_styles(payload, indicators)
        payload['strategyContracts'] = [
            str(item) for item in (info.get('strategy_contracts') or [])]
        if builtin_pending and not payload.get('pending'):
            payload['pending'] = True
            pending_keys = list(payload.get('pending_keys') or [])
            for value in builtin_pending_keys:
                if value and value not in pending_keys:
                    pending_keys.append(value)
            payload['pending_keys'] = pending_keys
        elif builtin_pending:
            payload['pending'] = True
            pending_keys = list(payload.get('pending_keys') or [])
            for value in builtin_pending_keys:
                if value and value not in pending_keys:
                    pending_keys.append(value)
            payload['pending_keys'] = pending_keys
        if not ready:
            # 数据没准备好（占位表）→ 标记一下，调用方**不要**推空补丁 ✓
            payload['pending'] = True
            payload['dataMissing'] = True
        return payload


    @staticmethod
    def _frame_first_stamp(frame) -> int:
        """K 线第一根的纳秒时间戳（窗口滑动判断 ✓）"""
        if frame is None or len(frame) == 0:
            return 0
        try:
            value = frame['datetime'].iloc[0]
            return int(getattr(value, 'value', value))
        except Exception:                                        # noqa: BLE001
            return 0

    def _refresh_indicator_last(self, symbol: str, info: dict,
                                frame, keys=None, count: int = 1,
                                frame_cycle: int = 0,
                                page: str = '',
                                defer_updates: list | None = None) -> bool:
        """同一根 K 线内只重算尾部 + 只推最后一点（避免全历史重算/传输）✓

        返回 False 表示缓存不匹配，调用方应退回完整 ``indicator_payload``。
        ``defer_updates`` 给定时只收集更新行、不单独推送，由调用方合并成
        一条统一补丁再发（第 51 轮：策略 + 指标同拍合并）✓
        """
        from . import indicators as _ind
        cache = info.get('_ind_cache') or {}
        selected = info.get('indicators') or []
        if keys is not None:
            selected = [item for item in selected
                        if str(item.get('key') or '') in keys]
        if (not cache or frame is None or len(frame) == 0
                or cache.get('sig') != self._indicator_sig(
                    info.get('indicators') or [])):
            return False
        # ★ 窗口滑动了（第一根时间变了：新 K 线挤掉最旧一根）→ 尾部增量
        #   会把旧行留着再 append 新行（3000→3001→3002…），前端时间轴压缩
        #   也会整体错位 → 返回 False 让调用方走完整重算覆盖旧序列 ✓
        first_now = self._frame_first_stamp(frame)
        cached_first = cache.get('first')
        if (cached_first is not None and first_now
                and int(cached_first) != first_now):
            return False
        known = _ind.known_keys()
        builtin = [item for item in selected
                   if str(item.get('key') or '').upper() in known]
        personal = [item for item in selected
                    if str(item.get('key') or '').startswith('pi:')]
        if not builtin and not personal:
            return False
        try:
            from . import orderflow as _orderflow
            if any(_indicator_split(str(item.get('key') or ''))[0].upper()
                   in _orderflow.KEYS for item in builtin):
                # 订单流 CVD 需要完整历史（尾部 frame 会重置累计）→ 走全量 ✓
                return False
        except Exception:                                        # noqa: BLE001
            ...
        tail_len = min(len(frame), int(self.INDICATOR_TAIL_BARS))
        tail = frame.tail(tail_len)
        tail_frame_key = (
            f'tail:{symbol}:{int(frame_cycle or info.get("cycle") or 60)}')
        payload = self._compute_builtin(
            symbol, tail, builtin, limit=tail_len,
            frame_key=tail_frame_key,
            owner=f'chart:{symbol}',
            cycle=int(frame_cycle or info.get('cycle') or 60),
            async_owner=info)
        tail_items = list(payload.get('items') or []) \
            + self._compute_personal(
                tail, personal, frame_key=tail_frame_key,
                symbol=symbol,
                cycle=int(frame_cycle or info.get('cycle') or 60),
                owner=f'chart:{symbol}')
        cache_items = list(cache.get('items') or [])
        current = {str(item.get('key')): item
                   for item in cache_items if isinstance(item, dict)}
        updates = []
        replaced: dict = {}
        n_tail = max(1, int(count or 1))
        for item in tail_items:
            key = str(item.get('key') or '')
            data = item.get('data') or []
            old = current.get(key)
            if not key or not data or not isinstance(old, dict):
                continue
            tail_rows = list(data[-n_tail:])
            tail_rows = [list(row) for row in tail_rows
                         if isinstance(row, (list, tuple)) and len(row) >= 2]
            if not tail_rows:
                continue
            rows = old.get('data')
            if not isinstance(rows, list):
                continue
            # ★ 第 51 轮：复制 rows 再更新，避免原地修改与 `_ind_full_items`
            #   共享的 list/dict（否则统一差分看不到同拍指标变化）✓
            rows = [list(row) if isinstance(row, (list, tuple)) else row
                    for row in rows]
            for row in tail_rows:
                if rows and rows[-1] and rows[-1][0] == row[0]:
                    rows[-1] = row
                elif not rows or row[0] > rows[-1][0]:
                    rows.append(row)
                else:
                    # 时间倒退 / 重复补洞：找到同时间戳覆盖，否则忽略
                    for index in range(len(rows) - 1, -1, -1):
                        if rows[index] and rows[index][0] == row[0]:
                            rows[index] = row
                            break
            updated_item = dict(old)
            updated_item['data'] = rows
            replaced[key] = updated_item
            updates.append({'key': key, 'kind': item.get('kind'),
                            'data': tail_rows,
                            'color': item.get('color'),
                            'base': item.get('base'),
                            'upColor': item.get('upColor'),
                            'downColor': item.get('downColor')})
        if not updates:
            return False
        cache['items'] = [
            replaced.get(str(item.get('key') or ''), item)
            if isinstance(item, dict) else item
            for item in cache_items]
        try:
            cache['close'] = float(frame['close'].iloc[-1])
            cache['time'] = self._frame_stamp(frame)
            cache['first'] = first_now
            # 新 K 线是增量的，但 frame 长度已经变了；不同步会让下一拍
            # 误判为「缓存不匹配」→ 每拍都全量重算。
            cache['length'] = len(frame)
            if frame_cycle:
                cache['cycle'] = int(frame_cycle)
        except Exception:                                    # noqa: BLE001
            ...
        if defer_updates is not None:
            defer_updates.extend(updates)
            return True
        self.push({'type': 'indicator', 'symbol': symbol,
                   'page': str(page or f'chart:{symbol}'),
                   'mode': 'last', 'items': updates,
                   'strategy': (info.get('strategy') or {}).get('name', '')})
        full_items = info.get('_ind_full_items')
        if isinstance(full_items, list):
            info['_ind_full_items'] = [
                replaced.get(str(item.get('key') or ''), item)
                if isinstance(item, dict) else item
                for item in full_items]
        info['_ind_full_symbol'] = self._info_data_symbol(info, symbol)
        return True

    def _indicator_intervals(self):
        """图表指标 / 策略 __init__ 的统一更新频率（ms）+ 自定义指标新股开关 ✓"""
        from . import user_prefs as _prefs
        values = _prefs.settings()

        def ms(key: str, default: int) -> int:
            try:
                number = int(float(values.get(key, default)))
            except (TypeError, ValueError):
                number = default
            return max(10, min(3000, number))

        return (ms('indicator_refresh_interval_ms', 1000),
                bool(values.get('indicator_custom_new_bar', False)))

    def picker_items(self, *, allow_background: bool = False,
                     on_ready=None):
        """指标选择器条目：常用 6 个 + 完整库 + 个人（带 provider / section ✓）"""
        from . import indicator_catalog as _cat
        from . import personal as _pi
        from . import user_prefs as _prefs
        from .app import _SECTION_OF

        favorite = set(_prefs.favorites('indicator'))
        # ★ 「常用」组已删除（P59）：选择器里只有 minibt 指标库的内容 ✓
        items = []
        try:
            if allow_background:
                catalog = _cat.catalog_async(on_ready=on_ready)
            else:
                catalog = _cat.catalog()
        except Exception as error:                               # noqa: BLE001
            # 目录构建失败（某个库 import 炸了）→ 记下来，别让选择器全空 ✗
            catalog = []
            self.push_log(f'指标目录构建失败：{error!r}', 'error')
        for entry in catalog:
            provider = str(entry.get('group') or '').strip()
            prefix = str(entry.get('prefix') or '').strip()
            # 交易系统按 `ts_<分类>` 分组（左栏「交易系统」下）；其余按库分组 ✓
            section = entry.get('section') or _SECTION_OF.get(prefix) \
                or _SECTION_OF.get(provider) or _SECTION_OF.get(provider.lower()) \
                or 'pta'
            items.append({'key': entry['key'], 'label': entry['label'],
                          'desc': entry.get('desc') or entry.get('name') or '',
                          'provider': provider, 'section': section,
                          # 目录里字段叫 `overlap`（常用 6 个叫 `overlay`）✓
                          'overlay': bool(entry.get('overlap',
                                                    entry.get('overlay'))),
                          'favorite': entry['key'] in favorite,
                          'params': entry.get('params') or []})
        try:
            # ★ 用 `scan_async`（只读缓存 + 后台刷新）：`scan()` 要 import
            #   上百个个人脚本，启动时同步跑会把 Qt 主线程占满 → 启动动画停住、
            #   鼠标一直转圈（用户 2026-12-09 ✗）。扫完回调里再补推一次 ✓
            for entry in _pi.scan_async('indicator',
                                        on_ready=self._on_personal_scanned):
                items.append({'key': entry['key'],
                              'label': entry['label'],
                              'desc': entry.get('file') or '',
                              'provider': '个人',
                              'section': 'my_scripts',
                              'favorite': entry['key'] in favorite,
                              'params': entry.get('params') or []})
            for entry in _pi.scan_async('strategy',
                                        on_ready=self._on_personal_scanned):
                items.append({'key': entry['key'],
                              'label': entry['label'],
                              'desc': entry.get('file') or '',
                              'provider': '个人',
                              'section': 'my_strategies',
                              'strategy': True,
                              'favorite': entry['key'] in _prefs.favorites(
                                  'strategy'),
                              'params': []})
        except Exception:                                        # noqa: BLE001
            ...
        return items

    @staticmethod
    def _builtin_line_key(raw: str, known: set) -> tuple:
        """内置指标的**线条 key** → (目录 key, 参数) ✓

        内置 6 个（MA/EMA/BOLL/MACD/KDJ/RSI）的线 key 长这样：
        `MA20` / `EMA12` / `BOLL20UP` / `MACD_DIF` / `KDJ_K` / `RSI14`，
        而**目录 key** 是 `MA` / `EMA` / `BOLL` / `MACD` / `KDJ` / `RSI`。
        布局里存的是线条 key → 直接拿去算指标 = 未知 key → 一条线都没有
        （用户 2026-12-17：加载布局后 8 格只有 K 线 ✗）。

        不是内置线 key（`pta_sma` / `tv:X` / `KDJX` 之类）→ 返回 ``('', {})`` ✓
        """
        text = str(raw or '').strip().upper()
        if not text or text in {str(item or '').upper() for item in known}:
            return '', {}
        best = ''
        for item in known or set():
            name = str(item or '').upper()
            if not name or not text.startswith(name):
                continue
            if len(name) > len(best):
                best = name
        if not best:
            return '', {}
        tail = text[len(best):]
        if not tail:
            return best, {}
        # 尾巴只认 `_K` / `_DIF` / `20` / `20UP` / `20DN` 这些写法
        if not (tail[0] == '_' or tail[0].isdigit()):
            return '', {}
        digits = ''
        for char in tail.lstrip('_'):
            if char.isdigit():
                digits += char
            else:
                break
        params: dict = {}
        if digits:
            try:
                length = int(digits)
            except ValueError:
                length = 0
            if length > 0:
                params['length'] = length
        return best, params


    def _picker_groups(self):
        """左栏分组（个人 / 内置指标 / 交易系统 ✓）

        顺序是**固定**的（用户 2026-11-20）：个人 → 内置指标 → 交易系统。
        分组标题可点击收起 / 展开（前端 `IndicatorPicker.toggleGroup` ✓）。
        """
        trading_sections = []
        try:
            from minibt.tradingsymtem.tradingsystem import CATEGORIES
            trading_sections = [
                {'key': f'ts_{category}', 'label': label}
                for category, label in CATEGORIES.items()
            ]
        except Exception:                                        # noqa: BLE001
            trading_sections = []
        return [
            {'key': 'personal', 'label': '个人', 'sections': [
                {'key': 'favorites', 'label': '收藏'},
                {'key': 'my_scripts', 'label': '我的脚本'},
                {'key': 'my_strategies', 'label': '我的策略'},
            ]},
            {'key': 'builtin', 'label': '内置指标', 'sections': [
                # 「常用」按用户要求删掉：全部指标都来自 minibt 指标库 ✓
                {'key': 'all', 'label': '全部指标'},
                {'key': 'tradingview', 'label': 'TradingView'},
                {'key': 'pta', 'label': 'PandasTa'},
                {'key': 'tqta', 'label': 'TqTa'},
                {'key': 'tqfunc', 'label': 'TqFunc'},
                {'key': 'ti', 'label': 'TuLip'},
                {'key': 'btind', 'label': 'BtInd'},
                {'key': 'talib', 'label': 'TA-Lib'},
                {'key': 'finta', 'label': 'FinTa'},
                {'key': 'pine', 'label': 'Pine'},
                {'key': 'alpha', 'label': 'Alpha'},      # 可选依赖（Rust）✓
                {'key': 'kand', 'label': 'Kand'},        # 第三方 Rust 库 ✓
                {'key': 'wickra', 'label': 'Wickra'},    # 第三方 Rust 库（520 个类）✓
                {'key': 'vta', 'label': 'VectorTA'},     # vector-ta（小写）✓
                {'key': 'ferro', 'label': 'FerroTA'},    # ferro-ta（大写）✓
                {'key': 'tulip', 'label': 'TulipRS'},    # tulip-rs（大写）✓
                {'key': 'pta_rs', 'label': 'PtaRS'},    # pandas_ta 的 Rust 版 ✓
                {'key': 'alpha101', 'label': 'Alpha101'},  # WQ 101 ✓
                {'key': 'alpha191', 'label': 'Alpha191'},  # GTJA 191 ✓
            ]},
            {'key': 'tradingsystem', 'label': '交易系统',
             'sections': trading_sections},
        ]


    def _ind_last_patch(self, prev_items, payload):
        """全量 payload → `mode='last'` 增量补丁（只变尾部时）✓

        TradingView（`tv:`）/ 完整库指标走**后台全量重算**，每秒都推整套线 →
        前端 `apply()` 重建图例行 + 重设信号箭头 → 图上箭头 / 左上角标签
        一闪一闪（用户 2026-11-22 实测 ✗）。

        这里把"历史没变、只变最后几根"的全量补丁压成增量：前端走 `applyLast()`
        （只更新线条数据、图例原地改数字、箭头只合并新增点）→ 不闪 ✓
        """
        items = list((payload or {}).get('items') or [])
        prev = list(prev_items or [])
        if not prev or len(prev) != len(items):
            return None
        prev_by = {str(item.get('key') or ''): item for item in prev}
        updates = []
        for item in items:
            key = str(item.get('key') or '')
            old = prev_by.get(key)
            kind = str(item.get('kind') or 'line')
            if not isinstance(old, dict) or str(old.get('kind') or 'line') != kind:
                return None
            if kind in ('band', 'span', 'vp', 'table', 'watermark'):
                # ★ 这类图元没有逐点 `data`：只要**配置没变**就不用动
                #   （色带 / 水平线跟着线走；VP / 表格变了才整推 ✓）
                if self._static_of(old) != self._static_of(item):
                    return None
                continue
            if kind not in ('line', 'hist', 'candles', 'marker'):
                return None
            # 样式 / 归属变了 → 整推（前端 `apply()` 才会改）
            for field in ('color', 'lineWidth', 'lineStyle', 'overlay', 'pane',
                          'base', 'upColor', 'downColor', 'visible', 'label',
                          'priceLine', 'priceLabel', 'legend'):
                if old.get(field) != item.get(field):
                    return None
            row = {'key': key, 'kind': kind}
            old_data = old.get('data')
            new_data = item.get('data')
            drop_before = 0
            tail = None
            # ★ 行情窗口滑动（丢掉最旧一根 / 多根）：旧的完整数据比新数据
            #   多出开头若干根 → 裁掉这些旧点再压成尾部增量，前端 `dropBefore`
            #   同步裁剪本地序列，不再为每根新 K 线推 500KB 级全量指标 ✓
            if kind in ('line', 'hist') and isinstance(old_data, list) \
                    and isinstance(new_data, list) and old_data and new_data:
                try:
                    old_start = int(old_data[0][0])
                    new_start = int(new_data[0][0])
                except Exception:                                # noqa: BLE001
                    old_start = new_start = 0
                if new_start > old_start:
                    lo, hi = 0, len(old_data)
                    while lo < hi:
                        mid = (lo + hi) // 2
                        try:
                            stamp = int(old_data[mid][0])
                        except Exception:                        # noqa: BLE001
                            return None
                        if stamp < new_start:
                            lo = mid + 1
                        else:
                            hi = mid
                    cut = lo
                    if cut <= 0 or cut >= len(old_data):
                        return None
                    cropped = old_data[cut:]
                    tail = self._tail_rows(cropped, new_data)
                    if tail is None and self._is_strategy_line(old, item):
                        # ★ 第 53 轮：纯滚动类策略线（窗口滑动后只有左端热身段
                        #   数值变化，稳定重叠区逐点一致）→ 安全走 dropBefore：
                        #   只发尾部新增行，不再交替整推 full patch ✓
                        tail = self._rolling_strategy_tail(cropped, new_data)
                    if tail is None:
                        # EWM 类内置指标（MACD / KDJ …）换了窗口后历史起点
                        # 变了，重叠时间戳的数值会有极微小漂移 → 尾部增量
                        # 近似只更新最后 1~2 根（和同根 K 线增量同一口径）✓
                        src = str(item.get('source')
                                  or old.get('source') or '').upper()
                        if src in {'MA', 'EMA', 'BOLL', 'MACD', 'KDJ', 'RSI'}:
                            width = min(int(self.IND_LAST_MAX_ROWS),
                                        max(1, len(new_data) - len(cropped))
                                        + 1)
                            tail = list(new_data[-width:])
                        else:
                            return None
                    drop_before = new_start
            if not drop_before:
                tail = self._tail_rows(old_data, new_data)
                if tail is None:
                    return None
            if drop_before:
                row['dropBefore'] = int(drop_before)
            if tail:
                row['data'] = tail
            for field in ('markers', 'shapeRows'):
                if field not in old and field not in item:
                    continue
                rows = self._tail_rows(old.get(field), item.get(field))
                if rows is None:
                    return None
                if rows:
                    # `*Tail` = 只把这几行**追加 / 覆盖**到前端已有的箭头里 ✓
                    row[f'{field}Tail'] = rows
            if len(row) == 2:
                continue                 # 这个序列没变
            updates.append(row)
        if not updates:
            # ★ 逐项都没变（例如 ExhaustionLevels 在同一根 K 线内重算结果完全
            #   一样）→ 明确告诉调用方"这拍不用推"。以前返回 None 会被当成
            #   "压不了"→ 整推 → 前端每秒 `apply()` → 闪 ✗
            return {'type': 'indicator', 'symbol': payload.get('symbol'),
                    'page': payload.get('page'), 'mode': 'last',
                    'items': [], 'strategy': payload.get('strategy', ''),
                    'nochange': True}
        return {'type': 'indicator', 'symbol': payload.get('symbol'),
                'page': payload.get('page'), 'mode': 'last',
                'items': updates, 'strategy': payload.get('strategy', '')}

    @staticmethod
    def _is_strategy_line(old, item) -> bool:
        """策略编辑器画出的 `editor:` 线（或带 editor source 的线）✓"""
        key = str((item or {}).get('key') or (old or {}).get('key') or '')
        source = str((item or {}).get('source') or (old or {}).get('source')
                     or '')
        return key.startswith('editor:') or source.startswith('editor:')

    def _rolling_strategy_tail(self, cropped, new_data):
        """纯滚动类策略线的窗口滑动尾部裁剪（第 53 轮）✓

        前提：窗口滑动后 `cropped` 与 `new_data[:len(cropped)]` 重叠区逐点完全
        一致（纯滚动类策略线）；累计型 / 递归型策略线会整体漂移，不会通过这项
        检查 → 仍走整推。通过后只需追加窗口右端新增的 0~IND_LAST_MAX_ROWS 行，
        前端 `dropBefore` 裁掉旧起点即可；返回 `None` 表示不安全，调用方回退整推。
        """
        if not isinstance(cropped, list) or not isinstance(new_data, list):
            return None
        n = len(cropped)
        if n == 0 or len(new_data) < n:
            return None
        extra = len(new_data) - n
        if extra > int(self.IND_LAST_MAX_ROWS):
            return None
        # 重叠区必须**逐点完全一致**（含时间戳）才允许只裁剪起点 + 追加尾部：
        # 前端 `dropBefore` 只删旧起点、不重写重叠区；若热身段数值有变，
        # 裁剪后旧值仍会留在图上 → 必须回退整推 ✓
        for index in range(n):
            try:
                if cropped[index] != new_data[index]:
                    return None
            except Exception:                                # noqa: BLE001
                return None
        return list(new_data[n:])

    def _drop_failed_indicators(self, symbol: str, info: dict,
                                failed: dict[str, str]) -> None:
        """算失败的指标**不留在图上**：撤掉 + 弹窗（同一指标只提醒一次 ✓）

        `errors` 的 key 可能是目录 key（`tv:ADX_and_DI`）或线条 key
        （`pta_adx:adxx`）→ 按前缀匹配，确保 line key 也能撤掉 ✓
        """
        keys = {str(key) for key in failed}
        if not keys:
            return

        def bad(item) -> bool:
            key = str(item.get('key') or '')
            return any(key == one or key.startswith(one + ':')
                       for one in keys)

        dropped = [item for item in (
            info.get('indicators') or []) if bad(item)]
        info['indicators'] = [item for item in (info.get('indicators') or [])
                              if not bad(item)]
        cells = (info.get('layout') or {}).get('cells') or []
        for cell in cells:
            if isinstance(cell, dict) and cell.get('indicators'):
                cell['indicators'] = [item for item in cell['indicators']
                                      if not bad(item)]
        if not dropped:
            return
        for key, message in failed.items():
            short = str(key).split(':')[0]
            if self.push_log_once(f'ind-fail-{symbol}-{key}',
                                  f'指标 {short} 算不出来，已从图表移除：'
                                  f'{message}', 'error'):
                self.push(_protocol.patch_toast(
                    f'指标加不上图：{short}', 'error',
                    detail=str(message)[:300]))
            print(f'[desk] 指标 {short} 算不出来：{message}')


    def _indicator_groups(self, info: dict):
        """按「主图叠加 / 副图 / 完整库（VP / 表格）」分组已选指标 ✓"""
        from . import indicators as _ind
        selected = info.get('indicators') or []
        known = _ind.known_keys()
        cache = info.get('_ind_cache') or {}
        cached = {str(item.get('key')): item
                  for item in (cache.get('items') or [])}
        main: list[str] = []
        sub: list[str] = []
        custom: list[str] = []
        for entry in selected:
            key = str(entry.get('key') or '')
            if not key:
                continue
            if str(key).upper() in known or key.startswith('pi:'):
                found = None
                for item_key, item in cached.items():
                    if (item_key == key or item_key.startswith(key + ':')
                            or str(item.get('source') or '') == key):
                        found = item
                        break
                if found is not None and found.get('overlay'):
                    main.append(key)
                elif found is not None:
                    sub.append(key)
                elif entry.get('overlay') is not None:
                    (main if entry.get('overlay') else sub).append(key)
                else:
                    sub.append(key)
            else:
                custom.append(key)
        return main, sub, custom

    def audit_indicators(self) -> None:
        """启动时**指标目录完整性自查**（用户 2026-11-08 要求 ✓）

        目录 = 各库（BtInd / TqFunc / TqTa / TuLip / PandasTa / TA-Lib /
        FinTa / Pine）里带 ``@tobtind`` 的方法减去各库自己的
        ``NON_KLINE_INDICATORS``。少一个就写进运行日志（附名字），
        这样「内置指标少了很多」当场就能定位 ✓
        """
        from . import indicator_catalog as _cat
        try:
            missing = _cat.missing_indicators()
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'[指标目录] 自查失败：{error!r}', 'warning')
            return
        if not missing:
            return
        rows = '；'.join(f'{lib} 缺 {len(names)} 个（'
                        + '、'.join(names[:6])
                        + ('…' if len(names) > 6 else '') + '）'
                        for lib, names in missing.items())
        self.push_log(f'[指标目录] {rows}', 'warning')


    def saved_indicator_params(self, key: str = '') -> dict[str, Any]:
        """指标**上次用的参数**（用户 2026-11-19：参数要持久化）✓

        `key` 为空 → 返回整张表 `{指标key: {参数: 值}}`；否则返回该指标的一层。
        """
        from . import user_prefs as _prefs
        try:
            values = _prefs.settings() or {}
        except Exception:                                    # noqa: BLE001
            return {}
        table = values.get('indicator_params') or {}
        if not isinstance(table, dict):
            return {}
        if not key:
            return {str(name): dict(item) for name, item in table.items()
                    if isinstance(item, dict)}
        item = table.get(key)
        if item is None:
            item = table.get(str(key).upper())
        return dict(item) if isinstance(item, dict) else {}


    def remember_indicator_params(self, key: str, params) -> None:
        """记住某个指标的参数（设置卡片「应用」/ 加到图表时调用）✓"""
        key = str(key or '')
        if not key:
            return
        patch = _as_params(params)
        if not patch:
            return
        table = self.saved_indicator_params()
        current = dict(table.get(key) or {})
        merged = {**current, **patch}
        if merged == current:
            return
        table[key] = merged
        try:
            from . import user_prefs as _prefs
            _prefs.set_setting('indicator_params', table)
        except Exception:                                    # noqa: BLE001
            ...


    def _remember_indicator_values(self, symbol: str, page: str,
                                   items: list) -> None:
        """缓存指标线最新值（指标线预警检查用；计算线程只写内存 ✓）"""
        page_key = str(page or '')
        for item in items or []:
            if not isinstance(item, dict):
                continue
            key = str(item.get('key') or '')
            data = item.get('data') or []
            if not key or not data:
                continue
            try:
                last = data[-1]
                value = float(last.get('value') if isinstance(last, dict)
                              else last[1])
            except (TypeError, ValueError, IndexError, KeyError):
                continue
            if value == value:                               # NaN 过滤
                self._indicator_last_values[
                    (str(symbol or ''), page_key, key)] = value


    def _indicator_tail_count(self, cache: dict, frame, info: dict):
        """新 K 线 / 重连缺口 → 需要增量更新的尾部根数。

        1 根新 K 线至少推 2 根；断线重连时按 (新时间 - 旧时间) / 周期 推算。
        超过尾部重算窗口则返回 ``None``（调用方走完整重算）。
        """
        if frame is None or len(frame) == 0:
            return None
        old_stamp = int(cache.get('time') or 0)
        new_stamp = int(self._frame_stamp(frame) or 0)
        if old_stamp <= 0 or new_stamp <= old_stamp:
            return None
        cycle = max(1, int(info.get('cycle') or 60))
        try:
            delta_seconds = (new_stamp - old_stamp) / 1_000_000_000.0
        except (TypeError, ValueError, OverflowError):
            return None
        count = max(2, int(round(delta_seconds / cycle)) + 1)
        tail_len = min(len(frame), int(self.INDICATOR_TAIL_BARS))
        return count if count <= tail_len else None

    @classmethod
    def _indicator_item_matches(cls, item, base: str, uid: str) -> bool:
        if not isinstance(item, dict):
            return False
        want = str(base or '').upper()
        if not want:
            return False
        src = str(item.get('source') or '').upper()
        key = str(item.get('key') or '')
        if not src:
            head = key.split(':', 1)[0]
            if '#' in head:
                head = head.rsplit('#', 1)[0]
            src = head.upper()
        if src != want:
            return False
        item_uid = cls._indicator_item_uid(item)
        if uid:
            return item_uid == uid
        return not item_uid


    def _push_indicator_jobs(self, force: bool = True) -> None:
        """推送指标计算任务进度（默认强制；高频进度可节流）✓"""
        try:
            now = time.monotonic()
            if not force and now - float(
                    getattr(self, '_indicator_jobs_pushed_at', 0.0)
                    or 0.0) < 0.2:
                return
            self._indicator_jobs_pushed_at = now
            registry = self.indicator_jobs()
            jobs = registry.snapshot(limit=12)
            self.push({'type': 'indicator_jobs', 'jobs': jobs,
                       'active': [job for job in jobs
                                  if job.get('status') in (
                                      'queued', 'running')]})
        except Exception:                                        # noqa: BLE001
            ...

    def _indicator_last_value(self, alert: dict) -> float | None:
        """取指标线预警那一根线的最新值 ✓"""
        symbol = str(alert.get('symbol') or '')
        page = str(alert.get('page') or '')
        line = str(alert.get('line_key') or '')
        if not line:
            return None
        values = self._indicator_last_values
        for candidate in ((symbol, page, line), (symbol, '', line)):
            if candidate in values:
                return values[candidate]
        # 多页 / 旧缓存：只按 symbol + line 兜底（同一合约同一条线）
        for (sym, _page, key), value in values.items():
            if sym == symbol and key == line:
                return value
        return None


    def _with_saved_params(self, selected: list) -> list:
        """把「上次用的参数」补进 `selected`（图例 ⚙ 卡片据此显示 ✓）"""
        out: list = []
        for entry in selected or []:
            if not isinstance(entry, dict):
                continue
            key = str(entry.get('key') or '')
            saved = self.saved_indicator_params(key) if key else {}
            if saved:
                out.append({**entry,
                            'params': {**saved, **_as_params(entry.get('params'))}})
            else:
                out.append(entry)
        return out


    @staticmethod
    def _info_data_symbol(info, symbol: str = '') -> str:
        """页信息里 cell0 的实际合约（没有布局时回退页签主合约）✓"""
        if isinstance(info, dict):
            layout = info.get('layout') or {}
            if isinstance(layout, dict):
                cells = layout.get('cells') or []
                if cells and isinstance(cells[0], dict):
                    value = str(cells[0].get('symbol') or '')
                    if value:
                        return value
                syms = layout.get('symbols') or []
                if syms and syms[0]:
                    return str(syms[0])
        return str(symbol or '')

    def _push_indicator(self, payload, info=None) -> None:
        """推指标补丁：能压成增量就压（避免每秒全量重绘 ✗）✓"""
        if info is None:
            self.push(payload)
            return
        # ★ 第 78 轮：本次补丁已带最新只读叠加（indicator_payload / 策略刷新
        #   载荷都含 `overlays`）→ 清掉本拍延迟叠加载荷，不再兜底重复推 ✓
        if isinstance(payload, dict) and 'overlays' in payload:
            info.pop('_overlay_pending_push', None)
        data_symbol = self._info_data_symbol(
            info, (payload or {}).get('symbol'))
        bound = str(info.get('_ind_full_symbol') or '')
        prev = list(info.get('_ind_full_items') or [])
        if bound and bound != data_symbol:
            # ★ 第 64 轮：缓存基线绑定 cell0 实际合约 —— 切格后旧合约基线
            #   既不参与差分，也不继续留在页信息里 ✓
            prev = []
            info.pop('_ind_full_items', None)
            info.pop('_ind_full_symbol', None)
        patch = self._ind_last_patch(prev, payload)
        # ★ 只有完整 item 集（含已算好的完整库指标）才能当增量基线 ✓
        if not (payload or {}).get('pending'):
            info['_ind_full_items'] = list((payload or {}).get('items') or [])
            info['_ind_full_symbol'] = data_symbol
        if patch is not None and patch.get('nochange'):
            return                      # 这拍什么都没变 → 不推（避免整推闪 ✗）
        self.push(patch or payload)


    @staticmethod
    def _indicator_required_columns(builtin: list) -> tuple:
        """内置指标最小列集合（预取帧裁剪：MA/MACD 不带 open/volume）✓"""
        need = {'datetime', 'close'}
        for item in builtin or []:
            key = (str(item.get('key') or '').split('#', 1)[0]).upper()
            if key == 'KDJ':
                need.update(('high', 'low'))
            elif key not in ('MA', 'EMA', 'BOLL', 'MACD', 'RSI'):
                return ('datetime', 'open', 'high', 'low', 'close',
                        'volume')
        return tuple(col for col in (
            'datetime', 'open', 'high', 'low', 'close', 'volume')
            if col in need)


    def _ind_cache_lookup(self, key: str):
        if not key:
            return None
        cache = getattr(self, '_ind_result_cache', None) or {}
        row = cache.get(key)
        if not isinstance(row, dict):
            return None
        try:
            import copy
            return {'items': copy.deepcopy(row.get('items') or []),
                    'errors': dict(row.get('errors') or {})}
        except Exception:                                    # noqa: BLE001
            return None


    @staticmethod
    def _drop_cell_indicators(info: dict, cells: list, cell: int,
                              key: str) -> None:
        """删某格里的指标（`key=''` = 清空该格 ✓）"""
        if cell < 0 or cell >= len(cells):
            return
        cell_record = dict(cells[cell])
        kept = [] if not key else [
            dict(item) for item in (cell_record.get('indicators') or [])
            if not _same_indicator_key(item.get('key'), key)]
        cell_record['indicators'] = kept
        cells[cell] = cell_record
        if cell == 0:
            info['indicators'] = [dict(item) for item in kept]


    @staticmethod
    def _tip_value(value: Any) -> str:
        """参数值 → 卡片上的文字（布尔写 true/false、整数值不带 .0 ✓）"""
        if isinstance(value, bool):
            return 'true' if value else 'false'
        if isinstance(value, float):
            return str(int(value)) if value.is_integer() else f'{value:g}'
        if isinstance(value, (int, str)):
            return str(value)
        if value is None:
            return ''
        try:
            return json.dumps(value, ensure_ascii=False)
        except Exception:                                        # noqa: BLE001
            return str(value)

    @staticmethod
    def _indicator_sig(selected) -> str:
        """指标选择 / 参数 + 价格变换模式签名（用于判断是否必须完整重算 ✓）"""
        try:
            from . import feeds as _feeds
            transform = 'log' if _feeds.price_transform_enabled() else 'raw'
        except Exception:                                        # noqa: BLE001
            transform = ''
        return json.dumps([
            [str(item.get('key') or ''), item.get('params') or {}]
            for item in (selected or [])] + [transform],
            sort_keys=True, ensure_ascii=False, default=str)


    def _ind_cache_store(self, key: str, items, errors=None) -> None:
        if not key:
            return
        cache = getattr(self, '_ind_result_cache', None)
        if cache is None:
            cache = self._ind_result_cache = {}
        cache.pop(key, None)
        cache[key] = {'items': list(items or []),
                      'errors': dict(errors or {})}
        # ★ 内存上限：完整库指标结果每份都含整段 K 线数据，且 cache key
        #   带最后一根收盘价（实时每秒变化）→ 旧上限 128 会让几十～上百份
        #   大结果常驻内存（回放退出后仍不回落的主因之一）。只保留最近少量
        #   结果，未命中时本来就会重算，不影响功能 ✓
        while len(cache) > 12:
            cache.pop(next(iter(cache)), None)


    def _on_catalog_ready(self, symbol: str = '') -> None:
        """完整指标库在**后台**建好了 → 补推一次工具栏「指标」菜单 ✓

        启动时先给内存里那份（可能只有常用 7 个），用户在正常操作；建完这里
        再推一次，459 个指标才出现。以前是同步建（实测 5s）→ 主线程占满，
        启动动画停住（用户 2026-12-09 ✗）
        """
        try:
            self._on_indicator_menu({'symbol': str(symbol or ''),
                                     'open': False})
        except Exception:                                        # noqa: BLE001
            ...
        try:
            self._on_favorites({})
        except Exception:                                        # noqa: BLE001
            ...

    @staticmethod
    def _indicator_item_uid(item) -> str:
        uid = str(item.get('uid') or '')
        if uid:
            return uid
        key = str(item.get('key') or '')
        if '#' in key:
            _head, tail = key.rsplit('#', 1)
            if tail and tail.isalnum():
                return tail
        return ''


    def _ind_result_key(self, kind: str, frame, extra) -> str:
        sig = self._frame_cache_sig(frame)
        if sig is None:
            return ''
        try:
            payload = json.dumps(extra, sort_keys=True, ensure_ascii=False,
                                 default=str)
        except Exception:                                    # noqa: BLE001
            payload = repr(extra)
        return f'{kind}|{sig}|{payload}'


    @staticmethod
    def _builtin_prefetch_key(frame_key: str, symbol: str, builtin: list,
                              limit: int, tail_rows: int) -> tuple:
        try:
            selected = json.dumps(builtin or [], sort_keys=True,
                                  ensure_ascii=False, default=str)
        except Exception:                                        # noqa: BLE001
            selected = repr(builtin)
        return (str(frame_key or ''), str(symbol or ''),
                int(limit or 0), int(tail_rows or 0), selected)


    def indicator_instances(self):
        """指标结果实例共享注册表（代码摘要 + 参数 + 窗口 + owner 引用）✓"""
        registry = getattr(self, '_indicator_instance_registry', None)
        if registry is None:
            from .indicator_instances import IndicatorInstanceRegistry
            registry = self._indicator_instance_registry = \
                IndicatorInstanceRegistry(release_delay=5.0)
        return registry


    def indicator_jobs(self):
        """慢指标 / 完整库计算任务进度 / 取消注册表 ✓"""
        registry = getattr(self, '_indicator_job_registry', None)
        if registry is None:
            from .indicator_instances import IndicatorJobRegistry
            registry = self._indicator_job_registry = IndicatorJobRegistry()
        return registry


    @staticmethod
    def _copy_indicator_items(items) -> list:
        try:
            import copy as _copy
            return _copy.deepcopy(list(items or []))
        except Exception:                                        # noqa: BLE001
            return [dict(item) if isinstance(item, dict) else item
                    for item in (items or [])]

