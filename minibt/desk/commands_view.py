# -*- coding: utf-8 -*-
"""截图 / K 线数量 / 雪碧图搜索 / 切换标的命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from . import protocol as _protocol
from . import symbols as _symbols
from .app_helpers import _is_stock, _safe_filename
from .feeds import pick_feed
from .kline_utils import frame_looks_incomplete as _frame_looks_incomplete

__all__ = ['ViewCommands']


class ViewCommands:
    COMMANDS = {
        'screenshot': '_on_screenshot',
        'bars': '_on_bars',
        'sprite_search': '_on_sprite_search',
        'switch_symbol': '_on_switch_symbol',
    }

    def _on_screenshot(self, payload=None) -> None:
        """图表截图 → PNG 落盘 ``~/.minibt/exports/``（Qt 不处理下载 ✓）

        前端（图表 iframe 里的 `takeScreenshot()`）把 dataURL 传回来，
        这里解码写文件并给「打开文件 / 打开文件夹」两个按钮 ——
        和「导出 CSV」同一套落盘 + 提示（Qt 的 QWebEngine 不处理
        `<a download>`，点了没反应 ✗）。
        """
        from .app import _write_export_binary
        payload = payload or {}
        url = str(payload.get('dataUrl') or '')
        if not url.startswith('data:'):
            self.push(_protocol.patch_toast('截图失败：没有图片数据', 'warning'))
            pending = getattr(self, '_shot_pending', None)
            if pending is not None:
                pending['error'] = (str(payload.get('error') or '')
                                    or '前端没有返回图片数据（页面不是图表页？）')
            self._shot_done('')          # 别让 `desk_screenshot` 一直等 ✓
            return
        try:
            head, _, body = url.partition(',')                   # noqa: RUF059
            import base64
            raw = base64.b64decode(body)
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'截图失败：{type(error).__name__}: {error}', 'warning'))
            # ★ 以前这里直接 return → `desk_screenshot` 一直等到超时 ✗
            pending = getattr(self, '_shot_pending', None)
            if pending is not None:
                pending['error'] = f'{type(error).__name__}: {error}'
            self._shot_done('')
            return
        stamp = time.strftime('%Y%m%d-%H%M%S')
        name = _safe_filename(str(payload.get('name') or f'chart-{stamp}.png'),
                              'chart.png')
        if not name.lower().endswith('.png'):
            name += '.png'
        path = _write_export_binary(name, raw)
        if path is None:
            self.push(_protocol.patch_toast('截图保存失败', 'warning'))
            self._shot_done('')
            return
        self._shot_done(path)
        # ★ 「指标和策略」打开的图表页：这张图同时**覆盖卡片封面** ✓
        #   （普通本地图表 / 实时图表不带 `card_key`，行为不变 ✓）
        card_key = str(payload.get('card_key') or '')
        if card_key:
            from . import tv_page as _tv
            theme = str(payload.get('theme') or '')
            saved = _tv.save_card_png(card_key, raw, theme)
            if saved:
                snapshot = _tv.snapshot_payload({'key': card_key,
                                                 'theme': theme})
                snapshot.update({'type': 'tv_snapshot', 'id': ''})
                self.push(snapshot)
                self.push_log(f'已更新「指标和策略」卡片封面：{saved}', 'info')
        from . import user_prefs as _prefs
        items = _prefs.record_export(path, os.path.basename(path), 0)
        size = max(1, len(raw) // 1024)
        self.push_log(f'已保存截图（{size} KB）：{path}', 'success')
        self.push(_protocol.patch_toast(
            f'已保存截图：{os.path.basename(path)}', 'success',
            actions=[{'label': '打开文件', 'cmd': 'open_export',
                      'payload': {'path': path}},
                     {'label': '打开文件夹', 'cmd': 'open_export',
                      'payload': {'path': path, 'folder': True}}],
            detail=path))
        self.push({'type': 'exports', 'items': items})


    def _on_bars(self, payload=None) -> None:
        """前端回执：右键「全部K线 / 最新K线（N 根）」执行完了（PI 工具用 ✓）

        用户 2026-11-08：模型找不到这两个功能，只能去改设置里的
        `chart_data_length`（那是**加载长度**，不是视图缩放）→ 现在工具直连
        右键动作，前端跑完把「这一格一共多少根」回给工具，模型能核对 ✓
        """
        payload = payload or {}
        pending = getattr(self, '_bars_pending', None)
        if pending is not None:
            pending['ack'] = dict(payload)
            event = pending.get('event')
            if event is not None:
                event.set()
        mode = str(payload.get('mode') or '')
        bars = payload.get('bars')
        page = str(payload.get('page') or '当前图表')
        if payload.get('ok') is False:
            self.push_log(f'图表缩放失败（{page}）：'
                          f'{payload.get("error") or "未知原因"}', 'warning')
            return
        what = '全部K线' if mode == 'all' else f'最新 {payload.get("count")} 根'
        self.push_log(f'{what}（{page}，共 {bars} 根）', 'info')


    def _on_sprite_search(self, payload) -> None:
        """键盘精灵（空格键）→ **指标 / 策略 / 合约 / 股票** 一起搜 ✓

        和 miniqt 的键盘精灵一个意思：一个输入框搜全部，回车（列表第一行）
        或双击 → 指标/策略「加到鼠标最后点击的那张图」，合约/股票「切到它」。
        """
        text = str(payload.get('text') or '').strip()
        limit = int(payload.get('limit') or self.SPRITE_LIMIT)
        lower = text.lower()
        items: list[dict[str, Any]] = []

        def match(*values) -> bool:
            if not lower:
                return True
            return any(lower in str(value or '').lower() for value in values)

        # ★ 本地图表：键盘精灵初始先列本地 CSV（用户要求）✓
        if payload.get('local'):
            try:
                for row in self.local_store().items():
                    if match(row.get('name'), row.get('symbol'),
                             row.get('source')):
                        items.append({
                            'kind': 'symbol',
                            'key': str(row.get('name') or ''),
                            'symbol': str(row.get('name') or ''),
                            'label': str(row.get('name') or ''),
                            'name': str(row.get('source') or ''),
                            'group': '本地数据',
                        })
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 键盘精灵：本地数据不可用 {error!r}')

        # ---- ① 常用指标（6 个）+ 完整库（766 个）----
        try:
            from . import indicator_catalog as _cat
            from . import indicators as _ind
            for entry in _ind.CATALOG:
                if match(entry['key'], entry.get('label')):
                    items.append({'kind': 'indicator', 'key': entry['key'],
                                  'label': str(entry.get('label') or
                                               entry['key']),
                                  'group': '常用指标'})
            try:
                from . import orderflow as _orderflow
                for entry in _orderflow.CATALOG:
                    if match(entry['key'], entry.get('label')):
                        items.append({
                            'kind': 'indicator', 'key': entry['key'],
                            'label': str(entry.get('label') or entry['key']),
                            'group': '订单流'})
            except Exception:                                    # noqa: BLE001
                ...
            for entry in _cat.catalog():
                if match(entry['key'], entry.get('name'),
                         entry.get('label'), entry.get('group')):
                    items.append({'kind': 'indicator', 'key': entry['key'],
                                  'label': str(entry.get('label') or
                                               entry['name']),
                                  'group': str(entry.get('group') or '指标')})
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 键盘精灵：指标目录不可用 {error!r}')

        # ---- ② 个人指标 / 个人策略（用户自己加的 ✓）----
        try:
            from . import personal as _pi
            for entry in _pi.scan('indicator'):
                if match(entry.get('key'), entry.get('name')):
                    items.append({'kind': 'indicator', 'key': entry['key'],
                                  'label': str(entry.get('name') or
                                               entry['key']),
                                  'group': '个人指标'})
            for entry in _pi.scan('strategy'):
                if match(entry.get('key'), entry.get('name')):
                    items.append({'kind': 'strategy', 'key': entry['key'],
                                  'label': str(entry.get('name') or
                                               entry['key']),
                                  'group': '个人策略'})
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 键盘精灵：个人指标不可用 {error!r}')

        indicators = [item for item in items if item['kind'] != 'symbol']
        indicators.sort(key=lambda item: (
            0 if str(item['label']).lower().startswith(lower) else 1,
            0 if item['group'] == '常用指标' else 1,
            len(str(item['label'])), str(item['label']).lower()))

        # ---- ③ 合约 / 股票 / 加密（全市场：索引 ∪ 缓存 ∪ 全球/外汇 ∪ 当前加密合约 ✓）----
        contracts: list[dict[str, Any]] = []
        try:
            from . import symbol_index as _index
            # ★ 精灵以前不触发索引刷新，索引没建好 / 没有币安数据时永远搜不到 ✗
            #   和商品搜索一样先让后台增量建索引，再在当前全量候选里即时搜索 ✓
            try:
                self.refresh_symbol_index()
            except Exception:                                    # noqa: BLE001
                ...
            rows = (self._search_candidates()
                    if hasattr(self, '_search_candidates')
                    else self.symbol_index())
            if rows:
                found = _index.search(rows, text, '',
                                      limit=max(limit, 60))
                for row in found[:limit]:
                    symbol = str(row.get('symbol') or '')
                    name = str(row.get('name') or '')
                    if not name:
                        try:
                            name = self._name_of(symbol)
                        except Exception:                        # noqa: BLE001
                            name = ''
                    contracts.append({
                        'kind': 'symbol',
                        'key': symbol,
                        'symbol': symbol,
                        'label': symbol,
                        'name': name,
                        'group': str(row.get('type_label') or
                                     row.get('market') or '合约'),
                        # ★ 主力标记（前端代码 / 名称右上角 M）✓
                        'main': bool(row.get('main')),
                    })
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 键盘精灵：合约索引不可用 {error!r}')

        locals_ = [item for item in items if item['kind'] == 'symbol'
                   and item.get('group') == '本地数据']
        self.push({'type': 'sprite', 'text': text,
                   'items': locals_ + indicators[:limit] + contracts,
                   'total': len(locals_) + len(indicators) + len(contracts),
                   'loading': bool(getattr(self, '_symbol_building', False))})


    def _on_switch_symbol(self, payload) -> None:
        """看盘 tab 换合约（K 线 / 报价 / 持仓 / 账户 / 指标 全部重来 ✓）

        多布局（`payload['cell']` + 该 tab 有 2 格以上）→ **只换那一格**，
        其余格的合约 / 指标 / 策略都不动（商品搜索、键盘精灵用 ✓）。

        切换合约时**先撤掉旧策略**（包括 old runner / strategy_items），
        如果旧策略有文件路径，再按新合约重新跑一遍并挂上 ✓
        """
        old = str(payload.get('from') or '')
        new = str(payload.get('to') or '')
        if not new:
            return
        # ★ 换合约前先做行情源 / 数据可用性体检（服务器维护 / FutuOpenD 没开
        #   都直接拦下，不能让界面卡死 / 切到空白页 ✗）
        if not payload.get('local'):
            channel = _symbols.owner_of(new)
            # ★ 三条行情途径都先检查：富途股票 / 币安等加密 / 天勤·CTP 期货；
            #   未登录时直接提醒并保持原合约（offline 且没有任何源的测试跳过）
            if (channel in ('stocks', 'crypto')
                    or not self.offline or bool(self.feeds)):
                reason = self._session_tab_reason(new)
                if reason:
                    self.push_log(f'切换合约失败：{reason}', 'error')
                    self.push(_protocol.patch_toast(
                        reason, 'error', detail=new, placement='top'))
                    return
            feed = pick_feed(self.feeds, new)
            if (feed is not None
                    and getattr(feed, 'available', lambda: False)()
                    and getattr(feed, 'api', None) is not None):
                reason = self._preflight(new)
                if reason:
                    self.push_log(f'切换合约失败：{reason}', 'error')
                    self.push(_protocol.patch_toast(
                        reason, 'error', detail=new, placement='top'))
                    return
        # ★ 多布局：只切某一格（用户实测：以前会把所有格子都换掉 ✗）
        cell_raw = payload.get('cell')
        cell = None
        if cell_raw is not None and not isinstance(cell_raw, bool):
            try:
                cell = int(cell_raw)
            except (TypeError, ValueError):
                cell = None
        if cell is not None and old:
            # ★ 以**前端**为准：`cells` = 当前每格显示的合约（工具栏切的布局
            #   后端可能还不知道！只看 `tabs[old]['layout']` 会退回整页重开 ✗）
            given = [str(item or '') for item in (payload.get('cells') or [])]
            stored = [str(item or '') for item in
                      (((self.tabs.get(old) or {}).get('layout') or {})
                       .get('symbols') or [])]
            symbols = given or stored
            multi = bool(payload.get('multi')) or len(symbols) > 1
            if multi and (cell >= 0):
                self._switch_layout_cell(
                    old, new, cell, str(payload.get('name') or ''),
                    symbols=symbols,
                    cols=int(payload.get('cols') or 0) or None)
                return
        info = dict(self.tabs.pop(old, {}) if old else {})
        # ★ 策略**固定了合约**（文件里写死 `get_kline('DCE.pp2609')`）→ 不能换：
        #   弹提示 + 写日志，页面保持原样（用户 2026-11-27 要求 ✓）
        strategy_before = dict(info.get('strategy') or {})
        strategy_path = str(strategy_before.get('path') or '')
        strategy_name = str(strategy_before.get('name') or '')
        if strategy_path and self.block_switch_for_pinned_strategy(
                strategy_path, strategy_name, new):
            if old:
                self.tabs[old] = info            # 状态放回去（页面不动 ✓）
            return
        # ★ 换合约 = 换**数据**，指标（key + 参数）要**带到新合约上重算**：
        #   以前一律清空 → 切完合约指标就没了，还得重新加一遍 ✗
        #   （用户 2026-11-27：应该"先删掉旧的、再按新合约重新加载"）
        carry_indicators = [dict(item) for item in
                            (info.get('indicators') or [])
                            if isinstance(item, dict)]
        # ★ 切换的是「合约 + 该合约的指标 + 该合约的策略」：
        #   旧合约的**线 / runner** 不能带过去（否则旧线还在跑，图表会闪、
        #   出现旧价位的 K 线 / 成交量 ✗）
        info.pop('strategy_items', None)
        info.pop('strategy', None)
        info.pop('strategy_runner', None)
        info.pop('strategy_config', None)
        info.pop('_strat_stamp', None)
        info.pop('_strat_at', None)
        info['indicators'] = carry_indicators
        info.pop('layout', None)
        info.pop('_layout', None)
        info.pop('_kline_time', None)
        info.pop('_kline_at', None)
        self._reset_disconnected_info(info)
        # ★ 换合约：根数 / 首根时间也可能和新合约**恰好相同** → 指纹一起作废，
        #   否则只推增量，旧合约蜡烛会残留一拍（同"加载布局"的坑 ✓）
        self._reset_kline_state(info)
        # ★ 换合约 = 每格缓存全部作废（旧合约的 K 线指纹 / 版本 / 等待标记
        #   不能留给新合约；否则同一版本号下 `_push_cell_bars` 直接跳过 ✓）
        for key_name in ('_cell_state', '_cell_frames', '_cell_ind_at',
                         '_cell_pending', '_cell_ind_dirty',
                         '_cell_full_items', '_cell_ind_key',
                         '_cell_feed_ver', '_cell_cheap_state',
                         '_cell_checked_at', '_frame_incomplete_at',
                         '_cell_items', '_cell_prefetch_memo'):
            info.pop(key_name, None)
        info.pop('_ind_bar', None)
        info.pop('_ind_at', None)
        info.pop('_ind_sig', None)
        info.pop('_ind_gen', None)
        info.pop('_book_stamp', None)
        if old:
            self.replay_symbols.discard(old)
            # ★ 单图换标的：账户 key 跟着页签一起搬（旧 key 不该留成孤儿）
            page_old, page_new = f'chart:{old}', f'chart:{new}'
            for suffix in ('', '#0'):
                if f'{page_old}{suffix}' in self._account_keys:
                    moved = self._account_keys.pop(f'{page_old}{suffix}')
                    self._set_account_key(f'{page_new}{suffix}', moved,
                                          '换合约搬 key')
        feed = pick_feed(self.feeds, new) or self.current_feed()
        cycle = int(info.get('cycle') or (86400 if _is_stock(new) else 60))
        info.update({'feed': feed, 'cycle': cycle})
        name = str(payload.get('name') or '') or self._name_of(new)
        info['name'] = name
        self.tabs[new] = info
        self.last_symbol = new
        self.push({'type': 'switch_symbol', 'old': old, 'new': new,
                   'name': name, 'cycle': cycle})
        self.push_log(f'切换合约 → {new} {name}'.strip(), 'info')
        # ★ 和 `_on_open_chart` 同一套：长度取 `data_length()`、并记下
        #   K 线状态（`_note_kline_state`）。以前这里只按 `tab_length(info)`
        #   拉一次、也不记状态 → 天勤刚订阅返回**定长占位表**（2 根）时，
        #   `_refresh_tabs` 以为"没变化"不再补全 → 图上是 2 根 K 线，
        #   切一下周期才正常（用户实测 2026-11-03 ✗）
        length = max(int(self.data_length() or 0), int(
            info.get('loaded_len') or 0))
        info['loaded_len'] = length
        self.tabs[new] = info
        switch_error = ''
        try:
            frame = (feed.klines(new, cycle, length)
                     if feed is not None else None)
        except Exception as error:                           # noqa: BLE001
            frame = None
            switch_error = str(error)
        bars = _protocol.bars_from_frame(frame)
        self._reset_kline_state(info)
        # ★ 天勤刚换合约首拍可能只有 2 根有效 K 线（其余占位 NaN）→ 等下一拍
        #   历史下完再全量推；否则会先正常图 / 空白 → 2 根 K 线闪一下 ✓
        if (bars and _frame_looks_incomplete(frame)
                and self._frame_incomplete_hold(info, 0, frame)):
            bars = []
        if bars:
            self._note_kline_state(
                info, bars, len(frame) if frame is not None else 0)
            self._cache_kline_frame(info, new, cycle, frame)
        self.push(_protocol.patch_kline(new, bars, True))
        unavailable = bool(
            feed is not None and not self.offline
            and not bool(getattr(feed, 'available', lambda: True)()))
        if not bars and (switch_error or unavailable):
            # ★ 行情断开时切换合约：不再让刷新节拍每拍拉网络 → 直接进入
            #   Talyx 式断线状态，左上角显示「行情断开 / 重连」✓
            self._mark_market_disconnected(
                new, info, feed,
                '行情连接已断开（切换合约失败 / 网络异常）'
                if not switch_error else f'切换合约失败：{switch_error}')
        elif not bars and feed is not None and not self.offline:
            info['_kline_empty_since'] = time.monotonic()
        book = self.book_payload(new, feed)
        book['symbol'] = new
        book['page'] = f'chart:{new}'
        self._book_focus[f'chart:{new}'] = new
        self.push(book)
        self.push(self.position_payload(new, feed))
        # ★ **单图换标的 → 账户按品种自动切**（用户 2026-11-06 要求 ✓）
        #   期货 → 快期模拟；股票 → 富途模拟；已经是那个账户就不动 ✓
        self._auto_account_for_symbol(new)
        # 预警线是全局列表，但前端只画当前合约；切合约后立刻重推一次，
        # 避免旧合约的预警线 / 左侧价格块残留 ✓
        self._on_alerts({'symbol': new})
        self.push(self._account_patch(new))
        # ★ 指标按**新合约**重算（`info['indicators']` 里的 key / 参数已经带过来了）
        self.push(self.indicator_payload(new))
        if carry_indicators:
            self.push_log(
                f'切换合约：已按 {new} 重新加载 {len(carry_indicators)} 个指标',
                'info')
        # ★ 策略**没有**固定合约（跟着图表合约走）→ 换完自动重新挂上
        #   （用户 2026-11-27 要求：先撤掉旧策略 → 换合约 → 重新加载策略 ✓）
        if strategy_path:
            self._reload_strategy_after_switch(
                new, strategy_path, strategy_name,
                cycle=int(cycle or 60), info=info, page='')

