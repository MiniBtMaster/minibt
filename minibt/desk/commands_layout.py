# -*- coding: utf-8 -*-
"""布局命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from . import protocol as _protocol
from .app_helpers import _cycle_text, _is_stock
from .feeds import pick_feed
from .kline_utils import (
    frame_looks_incomplete as _frame_looks_incomplete,
    kline_signature as _kline_signature,
)

__all__ = ['LayoutCommands']


class LayoutCommands:
    COMMANDS = {
        'layouts': '_on_layouts',
        'layouts_export': '_on_layouts_export',
        'layouts_import': '_on_layouts_import',
        'layout_save': '_on_layout_save',
        'layout_apply': '_on_layout_apply',
        'layout_update': '_on_layout_update',
        'layout_delete': '_on_layout_delete',
        'layout_favorite': '_on_layout_favorite',
        'layout_sync': '_on_layout_sync',
    }

    def _on_layouts(self, payload=None) -> None:
        from . import user_prefs as _prefs
        local = bool((payload or {}).get('local'))
        scope = 'local' if local else 'realtime'
        records = _prefs.layouts(scope)
        rows = [self._layout_view(item) for item in records]
        rows.sort(key=lambda row: (not row['favorite'], row['name'].lower()))
        # 导出文本随列表一起给 → 浏览器/Qt 都能「导出」✓
        try:
            text = json.dumps({'layouts': records},
                              ensure_ascii=False, indent=2)
        except Exception:                                        # noqa: BLE001
            text = ''
        self.push({'type': 'layouts', 'items': rows,
                   'local': local, 'scope': scope, 'exportText': text})


    def _on_layouts_export(self, payload=None) -> None:
        """导出当前作用域的布局（本地 / 实时分开）✓"""
        from . import user_prefs as _prefs

        local = bool((payload or {}).get('local'))
        records = _prefs.layouts('local' if local else 'realtime')
        folder = os.path.join(os.path.expanduser('~'), '.minibt', 'exports')
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(
                folder, f'desk_layouts_{time.strftime("%Y%m%d_%H%M%S")}.json')
            text = json.dumps({'layouts': records},
                              ensure_ascii=False, indent=2)
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(text)
        except OSError as error:
            self.push(_protocol.patch_toast(f'导出失败：{error}', 'warning'))
            return
        self.push_log(f'已导出布局：{path}', 'success')
        self.push(_protocol.patch_toast(f'已导出：{path}', 'success'))


    def _on_layouts_import(self, payload) -> None:
        """导入布局 JSON（同名覆盖；导入到当前作用域 ✓）"""
        from . import user_prefs as _prefs

        local = bool((payload or {}).get('local'))
        scope = 'local' if local else 'realtime'
        text = payload.get('text')
        if isinstance(text, str):
            try:
                data = json.loads(text)
            except (TypeError, ValueError):
                self.push(_protocol.patch_toast('导入失败：不是合法 JSON',
                                                'warning'))
                return
        else:
            data = text or {}
        records = data.get('layouts') if isinstance(data, dict) else data
        if not isinstance(records, list):
            self.push(_protocol.patch_toast('导入失败：缺少 layouts 数组',
                                            'warning'))
            return
        added = 0
        for item in records:
            if not isinstance(item, dict) or not item.get('name'):
                continue
            cells = item.get('cells') or []
            if not cells:
                continue
            _prefs.save_layout(str(item['name']),
                               int(item.get('cols') or 1),
                               int(item.get('rows') or 1),
                               int(item.get('cycle') or 60),
                               cells, key=str(item.get('key') or ''),
                               scope=scope)
            added += 1
        self.push_log(f'已导入 {added} 个布局', 'success')
        self.push(_protocol.patch_toast(f'已导入 {added} 个布局', 'success'))
        self._on_layouts({'local': local})


    def _layout_theme_to_save(self, payload) -> dict[str, Any] | None:
        """保存布局时带上当前主题（`withTheme: false` 可关）✓

        布局 = 工作区：以后应用这个布局时它的主题也一起套用（用户 2026-12-26）✓
        """
        payload = payload if isinstance(payload, dict) else {}
        if payload.get('withTheme') is False:
            return None
        state = payload.get('theme')
        if isinstance(state, dict) and str(state.get('theme') or ''):
            return dict(state)
        getter = getattr(self, '_theme_state', None)
        if callable(getter):
            try:
                current = dict(getter() or {})
            except Exception:                                    # noqa: BLE001
                current = {}
            if str(current.get('theme') or ''):
                return current
        return None


    def _layout_apply_theme(self, record, payload) -> None:
        """应用布局→套用它记住的主题（`keepTheme: true` 可跳过）✓"""
        payload = payload if isinstance(payload, dict) else {}
        if payload.get('keepTheme') is True:
            return
        theme = record.get('theme') if isinstance(record, dict) else None
        if not isinstance(theme, dict) or not str(theme.get('theme') or ''):
            return
        try:
            self._on_set_theme(dict(theme))
            name = str(record.get('name') or record.get('key') or '')
            self.push_log(f'已套用布局「{name}」的主题', 'info')
        except Exception:                                        # noqa: BLE001
            ...


    def _on_layout_save(self, payload) -> None:
        from . import research_layer as _research_layer
        from . import user_prefs as _prefs
        if payload.get('local'):
            cells = [dict(cell) for cell in (payload.get('cells') or [])]
            if not cells:
                self.push(_protocol.patch_toast('当前布局没有可保存的格子',
                                                'warning'))
                return
            # ★ 记住每个格子当前的本地策略（path）→ 应用布局时一并恢复 ✓
            strategies = getattr(self, '_local_strategies', {}) or {}
            names = getattr(self, '_local_cell_names', {}) or {}
            for index, cell in enumerate(cells):
                name = str(cell.get('symbol') or '')
                record = strategies.get(self._local_state_key(name))
                if not record and index in names:
                    key = self._local_state_key(str(names[index]))
                    record = strategies.get(key)
                if isinstance(record, dict) and record.get('path'):
                    cell['strategy'] = {
                        'name': str(record.get('name') or ''),
                        'path': str(record.get('path') or ''),
                    }
                layers_all = getattr(self, '_local_research_layers', {}) or {}
                page_now = str(payload.get('page') or '')
                candidates = [self._local_state_key(name, page_now),
                              self._local_state_key(name)]
                if index < len(names):
                    candidates.append(self._local_state_key(str(names[index])))
                bucket = None
                for key_name in candidates:
                    found = layers_all.get(key_name)
                    if isinstance(found, dict):
                        bucket = found
                        break
                if isinstance(bucket, dict):
                    entry = bucket.get(index)
                    if entry is None:
                        entry = bucket.get(str(index))
                    if isinstance(entry, dict):
                        persisted = _research_layer.persisted(entry)
                        if persisted:
                            cell['research'] = persisted
            record = _prefs.save_layout(
                str(payload.get('name') or ''),
                max(1, int(payload.get('cols') or 1)),
                max(1, int(payload.get('rows') or 1)),
                int(payload.get('cycle') or 60), cells,
                key=str(payload.get('key') or ''),
                scope='local',
                theme=self._layout_theme_to_save(payload))
            if payload.get('_silent'):
                return
            page_ids = [str(payload.get('page') or ''),
                        str(getattr(self, '_active_local_page', '') or '')]
            for pid in page_ids:
                if pid:
                    self.push({'type': 'layout_named', 'local': True,
                               'page': pid,
                               'symbol': str(payload.get('symbol') or ''),
                               'key': record['key'], 'name': record['name']})
                    break
            self.push_log(f'已保存本地布局：{record["name"]}', 'success')
            self.push(_protocol.patch_toast(
                f'已保存布局：{record["name"]}', 'success'))
            self._on_layouts({'local': True})
            return
        symbol = self._resolve_tab_symbol(
            str(payload.get('symbol') or '')) or next(iter(self.tabs), '')
        info = self.tabs.get(symbol) or {}
        layout = info.get('layout') or {}
        cells = [dict(cell) for cell in
                 (payload.get('cells') or self._layout_cells(symbol))]
        # ★ 前端保存的是**逐线条**的 key（`tqta_BOLL:mid` / `KDJ_K`）→
        #   落盘前还原成指标级（`tqta_BOLL` / `KDJ`），否则下次「应用布局」
        #   按目录 key 算指标时算不出来 → 整页只有 K 线（用户 2026-12-17 ✗）
        for cell in cells:
            cell['indicators'] = self._base_indicator_entries(
                [dict(item) for item in (cell.get('indicators') or [])
                 if isinstance(item, dict)])
        # ★ 实时图表的策略是 tab 级的：把策略文件路径也写进布局 ✓
        strategy = dict(info.get('strategy') or {})
        path = str(strategy.get('path') or '')
        if path and os.path.isfile(path):
            for index, cell in enumerate(cells):
                has_editor = any(str(item.get('key') or '').startswith(
                    ('editor:', 'st:')) for item in
                    (cell.get('indicators') or []) if isinstance(item, dict))
                if index == 0 or has_editor:
                    cell['strategy'] = {
                        'name': str(strategy.get('name') or ''),
                        'path': path,
                    }
        research_layers = (info.get('research_layers')
                           if isinstance(info.get('research_layers'), dict)
                           else {})
        for index, cell in enumerate(cells):
            entry = research_layers.get(index)
            if entry is None:
                entry = research_layers.get(str(index))
            if isinstance(entry, dict):
                persisted = _research_layer.persisted(entry)
                if persisted:
                    cell['research'] = persisted
        record = _prefs.save_layout(
            str(payload.get('name') or ''),
            max(1, int(payload.get('cols') or layout.get('cols') or 1)),
            max(1, int(payload.get('rows') or layout.get('rows') or 1)),
            int(payload.get('cycle') or info.get('cycle') or 60), cells,
            key=str(payload.get('key') or ''),
            scope='realtime',
            theme=self._layout_theme_to_save(payload))
        if payload.get('_silent'):
            return
        page_id = str(payload.get('page') or '') or f'chart:{symbol}'
        self.push({'type': 'layout_named', 'local': False,
                   'page': page_id, 'symbol': symbol,
                   'key': record['key'], 'name': record['name']})
        self.push_log(f'已保存布局：{record["name"]}', 'success')
        self.push(_protocol.patch_toast(f'已保存布局：{record["name"]}',
                                        'success'))
        self._on_layouts({'local': False})


    def _on_layout_apply(self, payload) -> None:
        from . import user_prefs as _prefs
        local = bool(payload.get('local'))
        scope = 'local' if local else 'realtime'
        record = _prefs.find_layout(str(payload.get('key') or ''),
                                    scope=scope)
        if record is None:
            self.push(_protocol.patch_toast(
                f'没找到布局（{scope}）', 'warning'))
            return
        # ★ 加载了策略：格数不能少于策略合约数（否则策略放不下 ✗）
        if local:
            need = 0
            for rec in (getattr(self, '_local_strategies', {}) or {}).values():
                need = max(need, len((rec or {}).get('contracts') or []))
        else:
            tab = self._resolve_tab_symbol(
                str(payload.get('symbol') or '') or next(iter(self.tabs), ''))
            need = len((self.tabs.get(tab) or {}).get('strategy_contracts')
                       or [])
        target = max(1, len(record.get('cells') or []) or 1)
        if need and target < need:
            message = (f'这个布局只有 {target} 格，策略需要 {need} 格 → '
                       '不能应用（会丢掉策略的合约）')
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        if local:
            cells = record.get('cells') or []
            symbols = [str(cell.get('symbol') or '') for cell in cells]
            symbols = [name for name in symbols if name] or ['']
            page = str(payload.get('page')
                       or getattr(self, '_active_local_page', '') or '')
            # ★ ① 先体检：布局里的 CSV 必须都在本地数据里（不通过 → 界面不动）
            store = self.local_store()
            known = {str(item.get('name') or '') for item in store.items()}
            missing = [name for name in symbols if name and name not in known]
            if missing:
                message = f'布局里的本地数据找不到：{"、".join(missing)}'
                self.push_log(message, 'warning')
                self.push_alert(
                    '布局数据不在本地', message,
                    detail='本地数据：' + ('、'.join(sorted(known)) or '（空）'),
                    level='warning')
                return
            # ★ ② 快照 → 清空这一页（否则旧布局的指标 / 策略会叠在新布局上 ✗）
            snapshot = self._local_page_snapshot(page)
            self._local_page_clear(page)
            self._layout_apply_theme(record, payload)
            self.push({'type': 'layout', 'local': True,
                       'symbol': symbols[0], 'key': record.get('key') or '',
                       'count': len(symbols),
                       'cols': max(1, int(record.get('cols') or 1)),
                       'rows': max(1, int(record.get('rows') or 1)),
                       'symbols': symbols,
                       'cellSettings': [cell.get('settings')
                                        for cell in cells],
                       # ★ 每格可视 K 线根数（按根数还原视窗 ✓）
                       'visibleBars': [int(cell.get('visibleBars') or 0)
                                       for cell in cells],
                       # ★ A1：每格锁定状态（布局应用后恢复 ✓）
                       'cellLocked': [bool(cell.get('locked'))
                                      for cell in cells],
                       'cycle': int(record.get('cycle') or 60)})
            strategies: dict[str, tuple] = {}
            had_editor = False
            try:
                for index, cell in enumerate(cells):
                    name = str(cell.get('symbol') or '')
                    if not name:
                        continue
                    # 策略线（editor:…）是派生数据，不能当普通指标再算一遍 ✓
                    raw_indicators = list(cell.get('indicators') or [])
                    if any(str(item.get('key') or '').startswith(
                            ('editor:', 'st:')) for item in raw_indicators
                           if isinstance(item, dict)):
                        had_editor = True
                    indicators = [dict(item) for item in raw_indicators
                                  if isinstance(item, dict)
                                  and not str(item.get('key') or '').startswith(
                                      ('editor:', 'st:'))]
                    # ★ 先加载 K 线（加载会清掉这一格的指标），再把布局里保存
                    #   的指标写回去并推给前端 ✓
                    self._on_local_load({'name': name, 'cell': index})
                    self._local_set_items(name, index, indicators)
                    research = cell.get('research')
                    if isinstance(research, dict) and (
                            research.get('snapshotId')
                            or research.get('snapshot_id')):
                        self._restore_research_layer(
                            {}, index, research, symbol=name, local=True,
                            name=name, page=page)
                    self.push(self._local_indicator_payload(name, index,
                                                            page=page))
                    # 布局里保存了策略文件 → 应用布局时把策略也重新挂上 ✓
                    # ★ 用户实测 2026-11-16：两个**只存指标**的本地布局，应用时却弹出
                    #   「策略合约不在本地数据里：DCE.l2701、DCE.pp2701」——
                    #   因为布局里没有策略时，这里**沿用了当前页面上一条策略**
                    #   （之前加过的 test_8.py）→ 又去校验它的合约 ✗。
                    #   现在只认**布局记录里真实保存的策略**；布局没策略就一格都不挂。
                    strategy = cell.get('strategy')
                    path = str((strategy or {}).get('path') or '') if isinstance(
                        strategy, dict) else ''
                    # 旧布局 / 测试残留可能指向已删除的临时文件 → 忽略 ✓
                    if path and os.path.isfile(path):
                        # ★ 带上保存的**策略类名**：恢复布局时不要再弹「选哪个策略」✓
                        strategies.setdefault(
                            path, (name, index,
                                   str((strategy or {}).get('name') or '')))
                # 旧布局（只有 editor 线、没有 strategy 路径）→ 按合约猜一次 ✓
                if not strategies and had_editor:
                    guessed = self._guess_local_strategy(symbols)
                    if guessed:
                        strategies[guessed] = (symbols[0], 0, '')
                        self.push_log(
                            f'布局没有保存策略路径，已按合约匹配：'
                            f'{os.path.basename(guessed)}', 'info')
                for path, placement in strategies.items():
                    name, index = placement[0], placement[1]
                    saved_class = (placement[2] if len(placement) > 2 else '')
                    try:
                        self._on_editor_add_indicator({
                            'local': True, 'path': path,
                            'symbol': name, 'cell': index,
                            **({'strategy': saved_class} if saved_class else {}),
                        })
                    except Exception as error:                       # noqa: BLE001
                        self.push_log(
                            f'布局恢复策略失败（{os.path.basename(path)}）：'
                            f'{error!r}', 'warning')
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'应用布局失败（{record.get("name")}）：'
                              f'{type(error).__name__}: {error}', 'error')
                self._local_page_restore(snapshot)
                return
            local_page = str(payload.get('page') or page or '')
            self.push({'type': 'layout_named', 'local': True,
                       'page': local_page, 'symbol': symbols[0],
                       'key': record.get('key') or record['name'],
                       'name': record['name']})
            self.push_log(f'应用本地布局：{record["name"]}', 'info')
            self.push(_protocol.patch_toast(
                f'已应用布局：{record["name"]}', 'success'))
            return
        symbol = self._resolve_tab_symbol(
            str(payload.get('symbol') or '')) or next(iter(self.tabs), '')
        info = dict(self.tabs.get(symbol) or {})
        cycles = int(record.get('cycle') or info.get('cycle') or 60)
        cells = record.get('cells') or []
        symbols = [str(cell.get('symbol') or symbol)
                   for cell in cells] or [symbol]
        # ★ 布局里的合约先自动重取一次合约清单；仍找不到就提醒并跳过该格 ✓
        bad = self._ensure_realtime_contracts(symbols)
        if bad:
            bad_symbols = {item['symbol'] for item in bad}
            self.push_alert(
                '布局中的合约无法加载',
                '已跳过：' + '、'.join(sorted(bad_symbols)),
                detail=chr(10).join(
                    f"{item['symbol']}：{item['reason']}" for item in bad),
                level='warning')
            cells = [cell for cell in cells
                     if str(cell.get('symbol') or symbol) not in bad_symbols]
            symbols = [str(cell.get('symbol') or symbol) for cell in cells]
            if not symbols:
                return
        # 策略线是派生数据，不能当普通指标重算；路径单独恢复 ✓
        strategy_path = ''
        for cell in cells:
            strategy = cell.get('strategy')
            path = str((strategy or {}).get('path') or '')
            if path and os.path.isfile(path):
                strategy_path = path
                break
        saved_research: dict[int, dict] = {}
        for index, cell in enumerate(cells):
            research = cell.get('research') if isinstance(cell, dict) else None
            if isinstance(research, dict) and (
                    research.get('snapshotId')
                    or research.get('snapshot_id')):
                saved_research[index] = dict(research)
        # ★ 同上：布局里没策略就不要沿用当前 tab 的策略（否则会拿旧策略的
        #   合约去校验，弹出不相干的提醒 ✗）
        current_strategy = dict(info.get('strategy') or {})
        clean_cells = []
        for cell in cells:
            # ★ 布局里每格存的是**线条 key**（`tqta_BOLL:mid` / `KDJ_K`）→
            #   还原成目录 key（`tqta_BOLL` / `KDJ`）再算；否则算不出来 →
            #   加载布局后只有 K 线、没有指标（用户 2026-12-17 ✗）
            indicators = self._base_indicator_entries([dict(item) for item in
                                                       (cell.get('indicators') or [])
                                                       if isinstance(item, dict)
                                                       and not str(item.get('key') or '').startswith(
                                                           ('editor:', 'st:'))])
            try:
                visible_bars = int(cell.get('visibleBars') or 0)
            except (TypeError, ValueError):
                visible_bars = 0
            clean_cells.append({'symbol': str(cell.get('symbol') or symbol),
                                'indicators': indicators,
                                'locked': bool(cell.get('locked')),
                                **({'visibleBars': visible_bars}
                                   if visible_bars > 0 else {}),
                                **({'settings': dict(cell.get('settings'))}
                                   if isinstance(cell.get('settings'), dict)
                                   else {})})
        info.update({
            'cycle': cycles,
            'layout': {'cols': int(record.get('cols') or 1),
                       'rows': int(record.get('rows') or 1),
                       'symbols': symbols,
                       # ★ 每格的指标 + 样式也一起恢复（多图各画各的 ✓）
                       'cells': clean_cells},
            'indicators': [dict(item) for item in
                           ((clean_cells[0] if clean_cells else {})
                            .get('indicators') or [])],
        })
        info.pop('research_layers', None)
        info.pop('_research_notified', None)
        for index, research in sorted(saved_research.items()):
            cell_symbol = (clean_cells[index].get('symbol')
                           if index < len(clean_cells) else symbol)
            self._restore_research_layer(
                info, index, research,
                symbol=str(cell_symbol or symbol), cycle=cycles)
        self.tabs[symbol] = info
        # ★ 换了布局 = 每格的**合约可能全变了**：必须把「已推过的 K 线 / 指标」
        #   指纹全部作废，否则下一拍 `_refresh_tabs` 会以为"根数 / 首尾时间没变"
        #   （两个合约同为 1 分钟、根数和首根时间恰好相同）→ 只推增量 2 根 →
        #   新图上**残留旧合约的蜡烛**，要等下一次真正变化才消失
        #   （用户实测 2026-11-16：加载布局后旧合约还在图上停一会儿 ✗）。
        self._reset_kline_state(info)
        info.pop('_ind_cache', None)
        for key in ('_cell_state', '_cell_feed_ver', '_cell_cheap_state',
                    '_cell_ind_at', '_cell_full_items', '_cell_ind_key'):
            info.pop(key, None)
        self.push_log(f'应用布局：{record["name"]}', 'info')
        self._layout_apply_theme(record, payload)
        self.push({'type': 'layout', 'symbol': symbol,
                   'key': str(record.get('key') or ''),
                   'count': len(symbols),
                   'cols': info['layout']['cols'],
                   'rows': info['layout']['rows'],
                   'symbols': symbols, 'cycle': cycles,
                   'cellSettings': [cell.get('settings')
                                    for cell in cells],
                   # ★ 每格可视 K 线根数（按根数还原视窗，不按时间 ✓）
                   'visibleBars': [int(cell.get('visibleBars') or 0)
                                   for cell in cells],
                   # ★ A1：每格锁定状态（布局应用后恢复 ✓）
                   'cellLocked': [bool(cell.get('locked')) for cell in cells]})
        self.push({'type': 'layout_named', 'local': False,
                   'page': str(payload.get('page') or '') or f'chart:{symbol}',
                   'symbol': symbol,
                   'key': record.get('key') or record['name'],
                   'name': record['name']})
        self.push(self.indicator_payload(symbol))
        # ★ 先把格 1 的**新合约**整份推上去（旧合约的蜡烛立刻被替换掉 ✓）
        self._push_cell0_bars(symbol, info)
        self._push_cell_bars(symbol, info)
        self._push_cell_indicators(symbol, info)
        # ★ 布局保存了实时策略 → 应用布局时重新挂上（含指标线）✓
        if strategy_path and str(current_strategy.get('path') or '') != strategy_path:
            try:
                self._remove_strategy_of(symbol)
                feed = info.get('feed') or pick_feed(self.feeds, symbol)
                frame = (feed.klines(symbol, cycles, self.tab_length(info))
                         if feed is not None else None)
                if frame is not None:
                    cls_name = ''
                    for cell in cells:
                        strategy = cell.get('strategy') or {}
                        if str(strategy.get('path') or '') == strategy_path:
                            cls_name = str(strategy.get('name') or '')
                            break
                    self._add_strategy_to_chart(
                        symbol, strategy_path, frame, cycles,
                        cls_name=cls_name)
            except Exception as error:                           # noqa: BLE001
                self.push_log(
                    f'布局恢复策略失败（{os.path.basename(strategy_path)}）：'
                    f'{error!r}', 'warning')


    def _on_layout_update(self, payload) -> None:
        """布局里**指标参数**的可视化编辑结果（cells 整份回写 ✓）"""
        from . import user_prefs as _prefs
        scope = 'local' if payload.get('local') else 'realtime'
        record = _prefs.find_layout(str(payload.get('key') or ''),
                                    scope=scope)
        if record is None:
            self.push(_protocol.patch_toast('没找到布局', 'warning'))
            return
        cells = payload.get('cells') or record.get('cells') or []
        updated = _prefs.save_layout(record['name'],
                                     int(record.get('cols') or 1),
                                     int(record.get('rows') or 1),
                                     int(record.get('cycle') or 60),
                                     cells, key=record['key'],
                                     scope=scope)
        self.push_log(f'已更新布局指标参数：{updated["name"]}', 'success')
        self.push(_protocol.patch_toast('已保存指标参数', 'success'))
        self._on_layouts({'local': scope == 'local'})
        if payload.get('local'):
            return
        # 如果这个布局正好是当前图（名字/合约一致），顺手应用一次 ✓
        for symbol, info in list(self.tabs.items()):
            symbols = (info.get('layout') or {}).get('symbols') or []
            if symbols and symbols[:len(updated['cells'])] == [
                    cell.get('symbol') for cell in updated['cells']]:
                self._on_layout_apply(
                    {'key': updated['key'], 'symbol': symbol})
                break


    def _on_layout_delete(self, payload) -> None:
        from . import user_prefs as _prefs
        key = str(payload.get('key') or '')
        scope = 'local' if payload.get('local') else 'realtime'
        ok = _prefs.delete_layout(key, scope=scope)
        self.push(_protocol.patch_toast('已删除布局' if ok else '没找到布局',
                                        'success' if ok else 'warning'))
        self._on_layouts({'local': scope == 'local'})


    def _on_layout_favorite(self, payload) -> None:
        from . import user_prefs as _prefs
        local = bool(payload.get('local'))
        _prefs.toggle_layout_favorite(str(payload.get('key') or ''),
                                      bool(payload.get('on')),
                                      scope='local' if local else 'realtime')
        self._on_layouts({'local': local})


    def _on_layout_sync(self, payload=None) -> None:
        """前端切了布局（工具栏「布局」/ 关闭某一格）→ 后端记住每格合约 ✓

        以前布局只在前端生效（`chart-page.setLayoutSpec()` 纯本地）→ 后端
        `info['layout']` 还是**单格**，于是：
        * 第 2..N 格拿不到自己的 K 线 / 持仓线 / 挂单线（`_push_cell_bars`
          按 `layout.symbols` 推）→ 第 2 格显示的是**第 1 格复制过来的**数据
          （用户看到「两个图都是同一个合约、只有 2 根 K 线」✗）；
        * 商品搜索 / 键盘精灵切合约会退化成整页重开（所有格一起换 ✗）。

        这里把 `cols / rows / symbols` 存进 `info['layout']`，并立刻给
        第 2..N 格补一次全量 K 线（持仓 / 挂单由节拍器下一拍补 ✓）。
        """
        payload = payload or {}
        tab = self._resolve_tab_symbol(str(payload.get('symbol') or ''))
        # ★ 布局是**页级**的（同合约多页各自一种 ✓ 2026-11-20）
        tab_id = str(payload.get('page') or '')
        info = (self._page_info(tab_id, tab) if tab_id
                else self.tabs.get(tab))
        if not info:
            return
        symbols = [str(item or '') for item in (payload.get('symbols') or [])]
        if not symbols:
            return
        cols = max(1, int(payload.get('cols') or 1))
        rows = max(1, int(payload.get('rows') or 1))
        old_layout = dict(info.get('layout') or {})
        old_cells = [dict(item) if isinstance(item, dict) else {}
                     for item in (old_layout.get('cells') or [])]
        cells = []
        changed_cells: list[int] = []
        for index, symbol in enumerate(symbols):
            base = dict(old_cells[index]) if index < len(old_cells) else {}
            if str(base.get('symbol') or '') != symbol:
                # 合约变了 → 该格指标 / 策略作废（换合约不保留旧线 ✓）
                base['indicators'] = []
                base.pop('strategy', None)
                base.pop('strategy_items', None)
                changed_cells.append(index)
            base['symbol'] = symbol
            cells.append(base)
        given = payload.get('cycles')
        cycles = []
        if isinstance(given, (list, tuple)):
            for item in given:
                try:
                    cycles.append(max(1, int(item or 60)))
                except (TypeError, ValueError):
                    cycles.append(int(info.get('cycle') or 60))
        while len(cycles) < len(symbols):
            cycles.append(int(info.get('cycle') or 60))
        # ★ A1：每格锁定状态同步到后端布局记录 ✓
        locked_given = payload.get('locked')
        for index, entry in enumerate(cells):
            if (isinstance(locked_given, (list, tuple))
                    and index < len(locked_given)):
                entry['locked'] = bool(locked_given[index])
            else:
                entry['locked'] = bool(entry.get('locked'))
        info['layout'] = {'cols': cols, 'rows': rows,
                          'symbols': symbols, 'cells': cells,
                          'cycles': cycles[:len(symbols)],
                          'locked': [bool(cell.get('locked'))
                                     for cell in cells]}
        if not tab_id:
            # ⚠ 页级 info 是 `_PageInfo`（带 parent）→ **不能**写回
            #   `self.tabs[symbol]`，否则合约级变成某页的状态，所有页都继承 ✗
            self.tabs[tab] = info
        research_layers = (info.get('research_layers')
                           if isinstance(info.get('research_layers'), dict)
                           else None)
        if isinstance(research_layers, dict):
            for key_name in list(research_layers):
                try:
                    value = int(key_name)
                except (TypeError, ValueError):
                    continue
                if value >= len(symbols):
                    research_layers.pop(key_name, None)
        for index in changed_cells:
            entry = None
            if isinstance(research_layers, dict):
                entry = (research_layers.get(index)
                         or research_layers.get(str(index)))
            if isinstance(entry, dict):
                self._notify_research_mismatch(
                    entry, symbols[index], info=info,
                    notify_key=str(index))
        # ★ 布局同步 = 每格合约可能全变了 → 清掉旧的每格 K 线指纹 / 缓存
        #   以及版本 / 尾部指纹（否则同一行情版本下 `_push_cell_bars` 会跳过
        #   全部格，重启后 9 格空白 ✗）
        for key_name in ('_cell_state', '_cell_frames', '_cell_ind_at',
                         '_cell_pending', '_cell_ind_dirty',
                         '_cell_full_items', '_cell_ind_key',
                         '_cell_feed_ver', '_cell_cheap_state',
                         '_cell_checked_at', '_frame_incomplete_at',
                         '_kline_feed_ver', '_kline_cheap_state'):
            store = info.get(key_name)
            if isinstance(store, dict):
                store.clear()
            elif key_name in ('_kline_feed_ver', '_kline_cheap_state'):
                info.pop(key_name, None)
        # 第 2..N 格立刻补一次全量 K 线（否则前端会把第 1 格的数据复制过去，
        # 看起来「两个图同一个合约、只有 2 根」✗）
        if len(symbols) <= 1:
            return
        # ★ 第 1 格也要立刻补一次：以前只补 2..N 格，第 1 格等下一拍
        #   `_refresh_tabs`（它走共享窗口）→ 共享窗口缓存旧 / 空帧时第 1 格
        #   一直空白（用户实测 DCE.pp2701 格 1 无图，切其它合约正常 ✗）
        try:
            self._push_cell0_bars(tab, info)
        except Exception:                                        # noqa: BLE001
            ...
        cycle = int(info.get('cycle') or 60)
        cell_cycles = [int(item or 0) for item
                       in ((info.get('layout') or {}).get('cycles') or [])]
        length = self.tab_length(info)
        layout_frames: dict = {}
        for index, symbol in enumerate(symbols[1:], start=1):
            if not symbol:
                continue
            cell_cycle = (cell_cycles[index]
                          if index < len(cell_cycles) and cell_cycles[index]
                          else cycle)
            feed = pick_feed(self.feeds, symbol) or self.current_feed()
            cache_key = (id(feed), str(symbol), int(cell_cycle))
            cached = layout_frames.get(cache_key)
            if cached is None:
                # 第 1 格刚推过同一合约/周期的 K 线 → 直接复用（不重复取数）✓
                last = info.get('_last_frame')
                frame = None
                if (isinstance(last, (list, tuple)) and len(last) >= 3
                        and str(last[0]) == str(symbol)
                        and int(last[1] or 0) == int(cell_cycle)):
                    frame = last[2]
                elif feed is not None:
                    frame = feed.klines(symbol, cell_cycle, length)
                bars = _protocol.bars_from_frame(
                    frame) if frame is not None else []
                sig = _kline_signature(frame) if bars else (0, 0, 0)
                cached = (frame, bars, sig)
                layout_frames[cache_key] = cached
            frame, bars, sig = cached
            if (bars and _frame_looks_incomplete(frame)
                    and self._frame_incomplete_hold(info, index, frame)):
                bars = []
            if bars:
                count, first_time, last_time = sig
                info.setdefault('_cell_state', {})[index] = (
                    self._cell_kline_key(frame, count, first_time, last_time))
                self._cache_kline_frame(info, symbol, cell_cycle, frame,
                                        cell=index)
                self.push(dict(_protocol.patch_kline(tab, bars, True),
                               cell=index, cycle=cell_cycle))
        # ★ 换布局后前端把每一格都重建了 → 指标 / 策略线按新格子重推 ✓
        #   （以前不推 → 换完布局策略线全没了 / 两格变成同一个合约 ✗）
        self._push_cell_indicators(tab, info)
        if info.get('strategy') or info.get('strategy_items'):
            self.push(self.indicator_payload(tab))
            self._push_strategy_cells(tab, info)

    def _switch_layout_cell(self, tab: str, new: str, cell: int,
                            name: str = '', symbols=None,
                            cols=None) -> None:
        """多布局：只把**第 `cell` 格**换成 `new`（其余格原样 ✓）

        商品搜索 / 键盘精灵在多图布局里换合约时走这里：只清这一格的
        指标 / 策略、只推这一格的 K 线 / 持仓线 / 挂单线，tab 名不变 ✓

        ``symbols`` = 前端报的**每格合约**（工具栏切的布局后端可能不知道，
        以它为准并补登记一份 `layout` ✓）。
        """
        info = dict(self.tabs.get(tab) or {})
        layout = dict(info.get('layout') or {})
        stored = [str(item or '') for item in (layout.get('symbols') or [])]
        symbols = [str(item or '') for item in (symbols or [])] or stored
        # 前端报的格子数可能比后端记的多（手动切布局）→ 用 tab 名补齐 ✓
        while len(symbols) <= cell:
            symbols.append(stored[len(symbols)]
                           if len(symbols) < len(stored) else new)
        if cell < 0 or cell >= len(symbols):
            return
        prev = symbols[cell]
        if new == prev:
            return
        # ★ 策略固定了合约 → 不能换（第 1 格 / 策略用到的那一格都算 ✓）
        strategy_now = dict(info.get('strategy') or {})
        strategy_path = str(strategy_now.get('path') or '')
        if strategy_path:
            pinned = self.strategy_pinned_contracts(strategy_path)
            if pinned and (cell == 0 or prev in pinned):
                self.block_switch_for_pinned_strategy(
                    strategy_path, str(strategy_now.get('name') or ''), new)
                return
        if cols:
            layout['cols'] = max(1, int(cols))
            layout['rows'] = max(1, int(round(len(symbols) / layout['cols'])))          # noqa: RUF046
        symbols[cell] = new
        raw_cells = layout.get('cells') or []
        cells = [dict(item) if isinstance(item, dict) else {}
                 for item in raw_cells]
        while len(cells) < len(symbols):
            index = len(cells)
            cells.append({'symbol': symbols[index]})
        cell_info = dict(cells[cell])
        # ★ 指标（key + 参数）跟着新合约走（按新合约重算 ✓，用户 2026-11-27）
        carry = [dict(item) for item in
                 ((cells[cell].get('indicators') if cells else None)
                  or (info.get('indicators') if cell == 0 else None) or [])
                 if isinstance(item, dict)]
        cell_info['symbol'] = new
        cell_info['indicators'] = carry
        cell_info.pop('strategy', None)
        cell_info.pop('strategy_items', None)
        cells[cell] = cell_info
        name = name or self._name_of(new)
        layout['symbols'] = symbols
        layout['cells'] = cells
        names = [str(item or '') for item in (layout.get('names') or [])]
        while len(names) < len(symbols):
            names.append('')
        if name:
            names[cell] = name
        layout['names'] = names
        info['layout'] = layout
        # ★ 换这一格合约 → 清掉该格旧 K 线指纹 / 缓存 / 等待标记（否则下一拍
        #   `_push_cell_bars` 会拿旧合约指纹比较，误判只推最后 2 根 / 错位闪 2 根 ✗）
        for key_name in ('_cell_state', '_cell_frames', '_cell_ind_at',
                         '_cell_pending', '_cell_full_items',
                         '_cell_ind_key', '_cell_feed_ver',
                         '_cell_cheap_state', '_frame_incomplete_at'):
            store = info.get(key_name)
            if isinstance(store, dict):
                store.pop(int(cell), None)
        # 第 1 格 = tab 的主合约 → tab 级指标 / 策略也属于它，一起清掉
        if cell == 0:
            # ★ 第 1 格的指标 = tab 级指标 → 也**带过去**（按新合约重算 ✓）
            info['indicators'] = carry
            for key in ('strategy_items', 'strategy', 'strategy_runner',
                        'strategy_config', '_strat_stamp', '_strat_at',
                        '_kline_time', '_kline_at', '_kline_bars_len',
                        '_kline_first_time', '_kline_feed_ver',
                        '_kline_cheap_state', '_ind_bar', '_ind_at',
                        '_ind_sig', '_ind_gen', '_ind_cache',
                        '_ind_full_items', '_ind_full_symbol', '_book_stamp'):
                info.pop(key, None)
            if prev:
                self.replay_symbols.discard(prev)
        self.tabs[tab] = info
        layers_now = (info.get('research_layers')
                      if isinstance(info.get('research_layers'), dict) else None)
        if isinstance(layers_now, dict):
            entry = layers_now.get(int(cell))
            if entry is None:
                entry = layers_now.get(str(int(cell)))
            if isinstance(entry, dict):
                self._notify_research_mismatch(
                    entry, new, info=info, notify_key=str(int(cell)))
        feed = pick_feed(self.feeds, new) or self.current_feed()
        cycle = int(info.get('cycle') or (86400 if _is_stock(new) else 60))
        # ★ 格 2..N 可能各有自己的周期 → 按该格周期取数，不能用页面周期 ✗
        cycles_now = [int(item or 0) for item in
                      (layout.get('cycles') or [])]
        cell_cycle = (cycles_now[int(cell)]
                      if int(cell) < len(cycles_now)
                      and cycles_now[int(cell)] else cycle)
        # ① 前端：只更新这一格的标题 / 合约（tab 名不变 ✓）
        self.push({'type': 'switch_symbol', 'old': tab, 'new': new,
                   'name': name, 'cell': int(cell), 'multi': True})
        # ② 这一格的 K 线 / 持仓线 / 挂单线 / 指标（空 → 清掉旧线 ✓）
        frame = (feed.klines(new, cell_cycle, self.tab_length(info))
                 if feed is not None else None)
        bars = _protocol.bars_from_frame(frame) if frame is not None else []
        if (bars and _frame_looks_incomplete(frame)
                and self._frame_incomplete_hold(info, int(cell), frame)):
            bars = []
        if bars:
            count, first_time, last_time = _kline_signature(frame)
            info.setdefault('_cell_state', {})[int(cell)] = (
                self._cell_kline_key(frame, count, first_time, last_time))
            info.get('_frame_incomplete_at', {}).pop(int(cell), None)
            self._cache_kline_frame(info, new, cell_cycle, frame,
                                    cell=int(cell))
            self.push(dict(_protocol.patch_kline(tab, bars, True),
                           cell=int(cell), cycle=cell_cycle))
        try:
            self.push(dict(self.position_payload(new, feed),
                           symbol=tab, cell=cell))
        except Exception:                                        # noqa: BLE001
            ...
        if tab not in getattr(self, 'replay_symbols', set()):
            try:
                self.push(dict(self.orders_payload(new),
                               symbol=tab, cell=cell))
            except Exception:                                    # noqa: BLE001
                ...
        # ★ 这一格的指标按**新合约**重算后推上去（以前推空 → 切完指标就没了 ✗）
        try:
            if cell == 0:
                self.push(self.indicator_payload(tab))
            else:
                self.push(self._cell_indicator_payload(
                    tab, info, int(cell), new, carry))
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'切换格合约后重算指标失败：{error!r}', 'warning')
            self.push({'type': 'indicator', 'symbol': tab, 'cell': int(cell),
                       'items': []})
        # 这一格有没有策略线？→ 未固定合约就按新合约重新挂（策略是页级的 ✓）
        if strategy_path and cell == 0:
            self._reload_strategy_after_switch(
                new, strategy_path, str(strategy_now.get('name') or ''),
                cycle=int(cycle or 60), info=info, page='')
        # ③ 第 1 格：报价面板 / 账户 / 预警按新合约刷
        if cell == 0:
            book = self.book_payload(new, feed)
            book['symbol'] = new
            book['page'] = f'chart:{tab}'
            self.push(book)
            self.push(self._account_patch(tab))
            self._on_alerts({'symbol': new})
        self.push_log(
            f'切换格 {cell + 1} 合约 → {new} {name}'.strip(), 'info')

    def _layout_view(self, record: dict) -> dict:
        """布局列表里那一行（`单图 · 1分 · SHFE.ag2612 · …` ✓）"""
        cells = record.get('cells') or []
        cols = max(1, int(record.get('cols') or 1))
        rows = max(1, int(record.get('rows') or 1))
        count = cols * rows
        names = {(1, 1): '单图', (2, 1): '左右两图', (1, 2): '上下两图',
                 (2, 2): '四图'}
        shape = names.get((cols, rows), f'{cols}×{rows}（{count} 图）')
        cycle = int(record.get('cycle') or 60)
        # 布局管理只显示：布局形状 / 合约 / 周期；指标 & 参数不展示，
        # 但仍保留在 cells 里，应用布局时照常恢复 ✓
        parts = [str(cell.get('symbol') or '') for cell in cells]
        view = {'key': record.get('key') or record.get('name'),
                'name': record.get('name'),
                'favorite': bool(record.get('favorite')),
                'scope': str(record.get('scope') or 'realtime'),
                'cols': int(record.get('cols') or 1),
                'rows': int(record.get('rows') or 1),
                'cycle': cycle,
                'count': count,
                'shape': shape,
                'indicators': sum(len(cell.get('indicators') or [])
                                  for cell in cells),
                'desc': f'{shape} · {_cycle_text(cycle)} · ' + ' | '.join(parts),
                # ★ 悬停卡片用的**简化指标清单**（每格一份，每个指标一条 ✓）：
                #   框式指标（IndFrame，例如 pta_adx 的 4 条线）合并成
                #   `pta_adx(14, 14, 100, rma, 1, 0)`，不再把每条线都列一遍
                #   （用户实测 2026-11-17 ✗）。
                'cells': [{**cell,
                           'tipIndicators': self._layout_tip_indicators(
                               cell.get('indicators') or [])}
                          for cell in cells]}
        # ★ 2026-12-26：已保存的主题（前端可据此标「带主题」）
        theme = record.get('theme')
        if isinstance(theme, dict) and str(theme.get('theme') or ''):
            view['theme'] = dict(theme)
        return view


    @classmethod
    def _layout_tip_indicators(cls, indicators) -> list[str]:
        """布局卡片里的指标 — **每个指标一条**，多线的框式指标（IndFrame）合并 ✓

        * `pta_sma:sma`（单线 IndSeries）→ `pta_sma:sma(10, true, 0)`
        * `pta_adx:adxx / adxr / dmp / dmn`（IndFrame 四条线）→
          `pta_adx(14, 14, 100, rma, 1, 0)`（参数只写一遍）
        """
        groups: dict[str, dict] = {}
        for item in indicators or []:
            if not isinstance(item, dict):
                continue
            raw = str(item.get('key') or '')
            if raw.startswith(('editor:', 'st:')):
                continue                       # 策略线：策略单独一行 ✓
            base, line = cls._layout_tip_base(item)
            if not base:
                continue
            group = groups.get(base)
            if group is None:
                group = groups[base] = {'lines': [],
                                        'params': item.get('params') or {}}
            if line and line not in group['lines']:
                group['lines'].append(line)
        out: list[str] = []
        for base, group in groups.items():
            params = cls._tip_params(group['params'])
            lines = group['lines']
            if len(lines) > 1:
                out.append(f'{base}{params}')     # 框式指标：只写一次参数
            else:
                out.append(f'{base}:{lines[0]}{params}' if lines
                           else f'{base}{params}')
        return out

    @staticmethod
    def _layout_tip_base(item: dict) -> tuple[str, str]:
        """线条 key → (指标 base, 线条名) ✓

        布局里存的是**线条**（`pta_adx:adxx` / `tv:AdaptiveTrendTrail:trend`），
        和 `_base_indicator_entries()` 同一套切分规则。
        """
        key = str((item or {}).get('key') or '')
        if not key:
            return '', ''
        if key.startswith('tv:'):
            parts = key.split(':')
            return ':'.join(parts[:2]), ':'.join(parts[2:])
        if key.startswith('pi:'):
            if key.count(':') >= 2:
                base, _, line = key.rpartition(':')
                return base, line
            return key, ''
        base, _, line = key.partition(':')
        return base, line


    @staticmethod
    def _layout_override(target, count: int):
        """策略声明的 `desk_layout` → `(key, cols, rows)`；格数不符返回 None ✓

        `target` 可以是策略类 / 实例（本地图表和实时图表都能拿到 cls）✓
        """
        from ..utils import resolve_desk_layout, strategy_desk_layout
        wanted = strategy_desk_layout(target)
        if wanted is None:
            return None
        try:
            # 格数不符时 `resolve_desk_layout` 会打一行提示（回退默认 ✓）
            resolve_desk_layout(count, wanted)
        except Exception:                                        # noqa: BLE001
            ...
        if wanted.count != max(1, int(count or 1)):
            return None          # 交给默认布局（`_layout_for_count`）✓
        return (wanted.key, max(1, int(wanted.cols)),
                max(1, int(wanted.rows)))


    def _layout_cells(self, symbol: str) -> list[dict]:
        """当前 tab 的每格信息（symbol + 每格真正的指标）✓"""
        info = self.tabs.get(symbol) or {}
        layout = info.get('layout') or {}
        symbols = list(layout.get('symbols') or []) or [symbol]
        cells = layout.get('cells') or []
        out: list[dict] = []
        for index, name in enumerate(symbols):
            cell = cells[index] if index < len(cells) and isinstance(
                cells[index], dict) else {}
            indicators = cell.get('indicators')
            if indicators is None:
                indicators = info.get('indicators') if index == 0 else []
            out.append({'symbol': str(name or symbol),
                        'indicators': [dict(item) for item in
                                       (indicators or [])]})
        return out

    @staticmethod
    def _layout_for_count(count: int):
        """N 个合约 → 默认布局 `(key, cols, rows)`（和前端预设同名 ✓）

        1/2/3/4 与旧行为一致；**5+ 用网格**（5 横排 / 6 → 2×3 / 7-9 → 3×3，
        10+ 一行排开），见 `minibt.utils.desk_layout_for_count()` ✓
        """
        from ..utils import desk_layout_for_count
        layout = desk_layout_for_count(count)
        return (layout.key, max(1, int(layout.cols)),
                max(1, int(layout.rows)))

