# -*- coding: utf-8 -*-
"""回放 / 历史加载命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json

import time

from typing import Any

from . import protocol as _protocol
from .app_helpers import _indicator_split
from .feeds import pick_feed

__all__ = ['ReplayCommands']


class ReplayCommands:
    COMMANDS = {
        'replay_price': '_on_replay_price',
        'replay_exit': '_on_replay_exit',
        'replay': '_on_replay',
        'replay_order': '_on_replay_order',
        'replay_action': '_on_replay_action',
        'history_load': '_on_history_load',
    }

    def _on_replay(self, payload, _retry: bool = False) -> None:
        """回放：把一段历史 K 线交给前端逐根播放（后端不参与 ✓）"""
        payload = dict(payload or {})
        symbol = str(payload.get('symbol') or '') or next(iter(self.tabs), '')
        info = self.tabs.get(symbol) or {}
        self.tabs[symbol] = info
        replay_request = dict(payload)
        replay_request.setdefault('symbol', symbol)
        info['_replay_request'] = replay_request
        replay_page = str(payload.get('page') or '') or f'chart:{symbol}'
        # ★ 第 71 轮：同合约多页（`chart:X~2` / `~3`）回放必须按**该页自己的
        #   布局 / 格合约 / 策略**生成回放切片；以前一律读规范页 `tabs[symbol]`
        #（单格）→ 左右布局回放少了 cell1，第 3 页单格还拿页签主合约而非
        #   cell0 实际合约算指标 ✗
        page_info = (self._page_info(replay_page, symbol)
                     if replay_page != f'chart:{symbol}' else info)
        layout = page_info.get('layout') or {}
        cells_preview = layout.get('cells') or []
        cell0_symbol = ''
        if cells_preview and isinstance(cells_preview[0], dict):
            cell0_symbol = str(cells_preview[0].get('symbol') or '')
        if not cell0_symbol:
            layout_symbols = [str(item or '')
                              for item in (layout.get('symbols') or [])]
            cell0_symbol = layout_symbols[0] if layout_symbols else symbol
        cell0_symbol = cell0_symbol or symbol
        layout_cycles = layout.get('cycles') or []
        cell0_cycle = 0
        if layout_cycles:
            try:
                cell0_cycle = int(layout_cycles[0] or 0)
            except (TypeError, ValueError):
                cell0_cycle = 0
        cycle = max(1, int(payload.get('cycle') or cell0_cycle
                           or page_info.get('cycle')
                           or info.get('cycle') or 60))
        # ★ 回放总长度默认 = 图表历史长度（≥ 数据长度）；以前写死 300 根 ✗
        default_count = self.candles_length()
        count = int(payload.get('count') or 0) or default_count
        count = max(30, min(count, 5000))
        feed = (pick_feed(self.feeds, cell0_symbol)
                or page_info.get('feed') or info.get('feed')
                or pick_feed(self.feeds, symbol))
        cycle_error = self._replay_cycle_error(feed, cycle)
        if cycle_error:
            info.pop('_replay_pending', None)
            self.push_log(cycle_error, 'warning')
            self.push(_protocol.patch_toast(
                cycle_error, 'warning', placement='top'))
            return
        frame = self._replay_frame_for(cell0_symbol, page_info, feed, cycle, count)
        bars = _protocol.bars_from_frame(frame)
        if not bars:
            # ★ 新周期 / 首次订阅的历史还在下载（休市同样会下载历史）→
            #   不要立刻弹「没有可用的历史 K 线」：登记后由下一拍续上 ✓
            if feed is not None and not _retry:
                info['_replay_pending'] = {
                    'payload': dict(payload),
                    'started': time.monotonic(),
                    'attempts': 1,
                }
                self.push(_protocol.patch_toast(
                    '回放：正在加载历史 K 线…', 'info'))
                return
            if isinstance(info.get('_replay_pending'), dict):
                pending = info['_replay_pending']
                elapsed = time.monotonic() - float(
                    pending.get('started') or time.monotonic())
                if _retry and elapsed < 20.0:
                    pending['attempts'] = int(pending.get('attempts') or 0) + 1
                    return
                info.pop('_replay_pending', None)
            self.push(_protocol.patch_toast(
                '回放：没有可用的历史 K 线', 'warning'))
            return
        # 成功拿到历史 → 清掉等待状态
        info.pop('_replay_pending', None)
        info['_replay_page'] = replay_page
        # ★ 有策略 → 回放开始先用策略的 minibt 账户参数重置本地模拟账户 ✓
        runner = page_info.get('strategy_runner')
        if runner is not None:
            self._prepare_replay_account(runner)
        # ★ 回放中：交易走**本地模拟账户**（和本地图表一样 ✓）
        self.replay_symbols.add(symbol)
        # ⚠ 这里**不**登记 `_replay_open_symbols`：那条记录只给本地图表的
        #   "退出回放 / 关窗平仓"用，登记实时合约会在关窗时误平 ✗
        #   （用户 2026-11-21：别影响实时图表）
        self.push(self.replay_account_kind_payload(symbol, replay_page))
        self.push(self.replay_account_payload(symbol))
        self.push(self.trading_state(symbol))
        self._push_sim_position(symbol)      # 已有持仓 → 回放里直接画线 ✓
        # ★ 回放用的本地模拟账户也要按真实合约乘数算盈亏 ✓
        multiple = 1.0
        try:
            multiple = float(frame['volume_multiple'].iloc[0])
        except Exception:                                        # noqa: BLE001
            try:
                spec = getattr(feed, 'spec', None)
                quote = spec(symbol) if callable(spec) else None
                multiple = float(getattr(quote, 'volume_multiple', 1.0))
            except Exception:                                    # noqa: BLE001
                multiple = 1.0
        self.local_sim().set_contract(symbol, multiple)
        bars = bars[-count:]
        # ★ P0-1：大回放（>1500 根且有指标）把指标批量计算搬进 worker 子进程
        if self._replay_offload(symbol, page_info, frame):
            self._start_replay_worker(symbol, page_info, frame, bars, cycle,
                                      payload, page=replay_page,
                                      cell0_symbol=cell0_symbol)
            return
        # ★ 指标 / 策略一起回放：小数据量同步算全（测试 / 首屏立即显示）
        indicator_items: list = []
        try:
            indicator_items = self._replay_indicator_items(
                cell0_symbol, frame, info=page_info, page=replay_page,
                cycle=cycle)
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 回放指标计算失败: {error!r}')
        # ★ 多图回放：每格用自己的合约 + 指标（长度对齐到最短 ✓）
        cells_payload = []
        cells = (page_info.get('layout') or {}).get('cells') or []
        replay_frames: dict = {}
        replay_bars: dict = {}
        replay_items: dict = {}
        for index, cell in enumerate(cells):
            cell_symbol = str(cell.get('symbol') or symbol)
            if index == 0:
                cell_bars = bars
                cell_items = indicator_items
            else:
                cell_feed = (pick_feed(self.feeds, cell_symbol)
                             or page_info.get('feed'))
                frame_key = (id(cell_feed), str(cell_symbol), int(cycle))
                if frame_key in replay_frames:
                    cell_frame = replay_frames[frame_key]
                else:
                    cell_frame = self._replay_frame_for(
                        cell_symbol, page_info, cell_feed, cycle, count,
                        cell=index)
                    replay_frames[frame_key] = cell_frame
                try:
                    self.local_sim().set_contract(
                        cell_symbol,
                        float(cell_frame['volume_multiple'].iloc[0]))
                except Exception:                            # noqa: BLE001
                    try:
                        spec = getattr(cell_feed, 'spec', None)
                        quote = spec(cell_symbol) if callable(spec) else None
                        self.local_sim().set_contract(
                            cell_symbol,
                            float(getattr(quote, 'volume_multiple', 1.0)))
                    except Exception:                        # noqa: BLE001
                        ...
                if frame_key in replay_bars:
                    cell_bars = replay_bars[frame_key]
                else:
                    cell_bars = (_protocol.bars_from_frame(cell_frame)[-count:]
                                 if cell_frame is not None else [])
                    replay_bars[frame_key] = cell_bars
                ind_key = (frame_key, json.dumps(
                    cell.get('indicators') or [], sort_keys=True,
                    ensure_ascii=False, default=str))
                if ind_key in replay_items:
                    cell_items = list(replay_items[ind_key])
                else:
                    try:
                        cell_items = self._indicator_payload_for(
                            cell_symbol, cell.get('indicators') or [],
                            frame=cell_frame).get('items') or []
                    except Exception as error:                   # noqa: BLE001
                        print(f'[desk] 回放第 {index + 1} 格指标失败：{error!r}')
                        cell_items = []
                    replay_items[ind_key] = list(cell_items)
            cells_payload.append({'cell': index, 'symbol': cell_symbol,
                                  'bars': cell_bars, 'indicators': cell_items})
        shortest = min((len(item['bars']) for item in cells_payload),
                       default=len(bars))
        for item in cells_payload:
            item['bars'] = item['bars'][-shortest:] if shortest else item['bars']
        bars = cells_payload[0]['bars'] if cells_payload else bars
        indicator_items = cells_payload[0]['indicators'] \
            if cells_payload else indicator_items
        self._emit_replay_result(symbol, bars, cycle, indicator_items,
                                 cells_payload, payload, page=replay_page)


    def _on_replay_order(self, payload=None) -> None:
        """回放中的下单 → 本地模拟账户（和本地图表同一套 ✓）

        ⚠ 这是**实时图表**的回放下单通道：不做"策略回放禁止手动下单"的拦截
        （那条限制只针对本地图表页，用户 2026-11-21 明确要求 ✓）
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        sim = self.replay_sim(symbol)
        side = str(payload.get('side') or '')
        qty = payload.get('qty') or 0
        price = payload.get('price') or (self._last_rows.get(symbol, {})
                                         .get('last') or 0)
        close = (str(payload.get('offset') or '').lower() == 'close'
                 or bool(payload.get('close')))
        result = sim.order(symbol, side, qty, price, close)
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                f"回放下单失败：{result.get('error')}", 'warning'))
            return
        self.push(self.replay_account_payload(symbol))
        self._push_sim_position(symbol)
        self._push_orders(symbol)
        self._push_sim_analysis()
        self.push_log(f"回放模拟下单：{symbol} {'平仓' if close else '开仓'}",
                      'success')


    def _on_replay_action(self, payload=None) -> None:
        """回放中的 平 / 反 / 全 → 本地模拟账户（和本地图表一致 ✓）"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        action = str(payload.get('action') or '').lower()
        sim = self.replay_sim(symbol)
        if action == 'all':
            sim.close_all()
            text = '回放模拟账户：平掉全部持仓'
        elif action == 'reverse':
            sim.reverse_all()
            text = '回放模拟账户：反手'
        elif action in ('close', 'close_main'):
            book = sim.book(symbol)
            long_volume = float(book.get('long') or 0.0)
            short_volume = float(book.get('short') or 0.0)
            if long_volume <= 0 and short_volume <= 0:
                self.push(_protocol.patch_toast(f'{symbol} 没有持仓', 'info'))
                return
            sim.order(symbol, 'sell' if long_volume > 0 else 'buy',
                      long_volume or short_volume, sim._price(symbol), True)
            text = f'回放模拟账户：主价平仓 {symbol}'
        elif action in ('cancel', 'cancel_all'):
            count = sim.cancel_pending(symbol)
            if not count:
                self.push(_protocol.patch_toast('没有未成交的挂单', 'info'))
                return
            text = f'回放模拟账户：已撤 {count} 笔挂单'
        else:
            return
        self.push(self.replay_account_payload(symbol))
        self._push_sim_position(symbol)
        self._push_orders(symbol)
        self._push_sim_analysis()
        self.push_log(text, 'info')


    def _on_history_load(self, payload=None) -> None:
        """**无限历史**：图表往左翻到边界时补一批更早的 K 线 ✓

        上限是「设置 → 图表配置 → 期货历史长度」；和历史长度相等时
        （`chart_history == chart_data_length`）就相当于**关闭**无限历史 ✓
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        tab_symbol = str(payload.get('tab') or '')
        info = (self.tabs.get(tab_symbol or symbol)
                or self.tabs.get(symbol) or {})
        if not symbol or not info:
            return
        history, data_length = self.chart_lengths()
        loaded_store = info.get('_history_loaded')
        if not isinstance(loaded_store, dict):
            loaded_store = {}
            info['_history_loaded'] = loaded_store
        default_loaded = int(info.get('loaded_len') or data_length)
        loaded = int(loaded_store.get(symbol, default_loaded))
        cell = max(0, int(payload.get('cell') or 0))
        if loaded >= history:
            self.push({'type': 'history_bars', 'symbol': symbol,
                       'tab': tab_symbol, 'cell': cell, 'bars': [],
                       'loaded': loaded, 'exhausted': True})
            return
        page = max(50, min(int(payload.get('page') or 500), 5000))
        want = min(history, loaded + page)
        feed = info.get('feed') or pick_feed(self.feeds, symbol)
        cycle = int(info.get('cycle') or 60)
        page_id = str(payload.get('page') or tab_symbol or f'chart:{symbol}')
        owner = f'{page_id}#{cell}'
        frame = self._window_klines(
            feed, symbol, cycle, want, owner=owner,
            window='hist', replace_name='hist:') if feed is not None else None
        bars = _protocol.bars_from_frame(frame)
        before = payload.get('before')
        older = bars
        if before is not None:
            try:
                limit = int(float(before))
                older = [bar for bar in bars
                         if int(bar.get('time') or 0) < limit]
            except (TypeError, ValueError):
                older = bars
        loaded_store[symbol] = want
        if not tab_symbol or symbol == tab_symbol:
            info['loaded_len'] = want
        # ★ A8：补历史期间告警只建基线，不拿旧历史 bar 误触发 ✓
        info['_alert_recovery_until'] = time.time() + 1.0
        self.tabs[tab_symbol or symbol] = info
        self.push({'type': 'history_bars', 'symbol': symbol,
                   'tab': tab_symbol, 'cell': cell,
                   'bars': older[-page:] if len(older) > page else older,
                   'loaded': want, 'exhausted': want >= history})
        self.push_log(f'往左补历史：{symbol} → {want} 根'
                      f'（上限 {history}）', 'info')

    def _on_replay_exit(self, payload) -> None:
        """退出回放 → **先按当前价平仓**，再重新拉实时数据 ✓"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '') or next(iter(self.tabs), '')
        names, prices = self._replay_cell_prices(payload)
        # ★ 用户要求（本地图表）：退出回放时有持仓 → 以当前收盘价平掉
        #   ⚠ **只对本地图表生效**（`local: true`）；实时图表退出回放保持
        #   原行为，不去动账户（用户 2026-11-21 明确：别影响实时图表 ✓）
        if payload.get('local'):
            self.close_replay_positions(names, prices)
        self._local_replay_active = False
        # ★ 退出回放：清掉回放期间累计的大体积指标结果缓存（完整库指标
        #   每份都含整段 K 线；缓存只是加速，清空不影响功能，可立即释放内存）✓
        try:
            result_cache = getattr(self, '_ind_result_cache', None)
            if isinstance(result_cache, dict):
                result_cache.clear()
        except Exception:                                    # noqa: BLE001
            ...
        if payload.get('local'):
            # 本地图表：没有"实时数据"可拉 → 只把账户 / 持仓刷新一次 ✓
            try:
                self.push(self.local_sim().payload(''))
                for name in names:
                    self._push_sim_position(name, local=True)
                self._push_orders('', local=True)
                self._push_sim_analysis()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 本地回放退出刷新失败：{error!r}')
            return
        if not symbol:
            return
        info = dict(self.tabs.get(symbol) or {})
        info.pop('_ind_bar', None)
        info.pop('_ind_at', None)
        info.pop('_replay_pending', None)
        # ★ 多格回放退出：每格 K 线 / 指标也要重推（以前只推第 1 格 →
        #   其它格退出后空白 / 图例变 -- ✗）
        for key in ('_cell_state', '_cell_feed_ver', '_cell_cheap_state',
                    '_cell_ind_dirty', '_cell_full_items', '_cell_ind_key'):
            info.pop(key, None)
        self.tabs[symbol] = info
        feed = info.get('feed') or pick_feed(self.feeds, symbol)
        cycle = int(info.get('cycle') or 60)
        frame = feed.klines(symbol, cycle, self.tab_length(info))
        bars = _protocol.bars_from_frame(frame)
        self._reset_kline_state(info)
        self._note_kline_state(
            info, bars, len(frame) if frame is not None else 0)
        replay_page = self._replay_page_for(symbol,
                                            str(payload.get('page') or ''))
        self.replay_symbols.discard(symbol)
        self.push(_protocol.patch_kline(symbol, bars, True))
        self.push(self.indicator_payload(symbol))
        self._push_cell_bars(symbol, info)
        self._push_cell_indicators(symbol, info, page=replay_page)
        self.push(self.book_payload(symbol, feed))
        info.pop('_replay_page', None)
        # ★ 回放用的本地模拟持仓线要收起来（实时持仓线上面已经推了 ✓）
        self.push({'type': 'position', 'symbol': symbol})
        self.push(self.position_payload(symbol, feed))
        self._push_sim_position(symbol, local=True)
        # 恢复普通账户目录（页面下拉框从「本地模拟」切回快期/实盘 ✓）
        kind = self.account_kind_payload()
        kind['page'] = replay_page
        kind['active'] = self.account_key_for(replay_page)
        self.push(kind)
        account = self._account_patch(symbol)
        if replay_page:
            account['page'] = replay_page
        self.push(account)
        self.push(self.trading_state(symbol))
        self.push_log('已退出回放，回到实时', 'info')


    def _on_replay_price(self, payload=None) -> None:
        """回放推进时把**所有格子**的最新收盘价写进本地模拟账户 ✓

        `payload` 同时兼容两种来源：

        * 看盘窗口：``{symbol, price, time}``（单合约）；
        * 本地图表多布局：``{symbol, price, time, index, cells, advance,
          reset}``，``cells=[{symbol, price, time, index}, …]``。

        关键点（用户反馈的三个问题都在这）：

        * 每个合约都用**当前回放那一根**的收盘价 → 账户「现价」= 图表现价；
        * `advance=True` 才推进策略 —— 进入回放 / 暂停 / 拖动时间轴时只
          对齐价格，**绝不成交**；
        * `reset=True`（进入回放 / 换时间段）→ 策略内部账户归零，历史
          replay 产生的 orders / targets 全部丢弃，不会"还没点播放就成交" ✗
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        price = payload.get('price')
        cells = [item for item in (payload.get('cells') or [])
                 if isinstance(item, dict)]
        updates: list[tuple] = []
        for item in cells:
            name = str(item.get('symbol') or '')
            try:
                value = float(item.get('price'))
            except (TypeError, ValueError):
                continue
            if name and value > 0:
                updates.append((name, value, item.get('time')))
        if symbol and price is not None:
            try:
                value = float(price)
            except (TypeError, ValueError):
                value = 0.0
            if symbol and value > 0 and not any(name == symbol
                                                for name, *_ in updates):
                # ★ 看盘窗口（单合约）仍然用旧的 `bar=payload.get('time')`
                sim_for_primary = self.local_sim()
                decimals = sim_for_primary.decimals.get(
                    sim_for_primary.resolve(symbol))
                if decimals is None:
                    decimals = self.decimals_of(symbol)
                sim_for_primary.set_price(symbol, value, decimals,
                                          bar=payload.get('time'))
                updates.append((symbol, value, payload.get('time')))
        if not updates:
            return
        # ★ 进入回放 / seek：先用策略的 minibt 账户参数重置 desk 本地账户 ✓
        #   只在**本地图表**（带 cells）时做；看盘窗口回放没 runner。
        reset = bool(payload.get('reset'))
        if reset and cells and getattr(self, '_local_runners', None):
            self._prepare_replay_account()
        sim = self.local_sim()

        def sim_decimals(name: str) -> int:
            """优先用合约规格（minibt price_tick）的小数位 ✓"""
            value = sim.decimals.get(sim.resolve(name))
            return self.decimals_of(name) if value is None else int(value)

        for name, value, bar in updates:
            # ★ `bar` = 当前这根 K 线：刚开仓那根不覆盖开仓价（浮盈 0 ✓）
            sim.set_price(name, value, sim_decimals(name), bar=bar)

        names = [item[0] for item in updates]
        # ★ 只有**本地图表**的回放带 `cells`（实时图表回放只有单个 symbol）：
        #   记"正在回放"（策略回放拦手动下单）+ "动过的合约"（退出平仓 ✓）
        #   —— 实时图表完全不参与，避免影响它的下单 / 账户（用户要求 ✓）
        if cells:
            self._local_replay_active = True
            try:
                self._replay_open_symbols.update(
                    str(name) for name in names if name)
            except Exception:                                    # noqa: BLE001
                ...
        active = str(getattr(self, 'last_symbol', '') or '')
        if active not in names:
            active = symbol or names[0]
        active_price = next((item[1] for item in updates
                             if item[0] == active), None)
        active_time = next((item[2] for item in updates
                            if item[0] == active), None)

        advance = payload.get('advance')
        if advance is None:                 # 旧前端（看盘窗口）只有 playing ✓
            advance = bool(payload.get('playing', True))
        index = payload.get('index')
        if index is None and getattr(self, '_local_runners', None):
            # ★ 只有本地图表（有策略 runner）才需要反查下标；看盘窗口回放
            #   传的时间不一定是本地 CSV，硬查还会白读文件 ✗
            index = self._replay_index_of_time(active, active_time)
        try:
            index = None if index is None else int(index)
        except (TypeError, ValueError):
            index = None

        try:
            self._local_strategy_replay_step(
                active, active_price, time_value=active_time,
                index=index, advance=bool(advance), reset=reset)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'策略回放步进失败：{error!r}', 'warning')
        # ★ 进入回放（reset）时把**每一格**的指标重推一遍：
        #   前端 `startReplay()` 用 `localIndicators[cell].items` 作为该格回放
        #   指标；万一之前那一格的补丁被路由/时序丢掉，回放里就会"没有指标" ✗
        #   （用户 2026-11-26：5 分钟那格回放时没有 MA/RSI）
        if reset and cells:
            try:
                page_id = str(payload.get('page') or '')
                for cell_index, cell_name in list(
                        (getattr(self, '_local_cell_names', {}) or {}).items()):
                    patch = self._local_indicator_payload(
                        str(cell_name), int(cell_index), page=page_id)
                    if page_id:
                        patch['page'] = page_id
                    self.push(patch)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'回放前重推指标失败：{error!r}', 'warning')
        # ★ 大周期格的**指标**：正在合成那根按小周期重算 → 前端覆盖最后一点 ✓
        if cells and index is not None:
            try:
                page_id = str(payload.get('page') or '')
                stores = getattr(self, '_local_runners', None) or {}
                for info in stores.values():
                    items = self._local_replay_last_items(
                        info, int(index), page_id,
                        main_time=payload.get('main_time'))
                    if not items:
                        continue
                    patch = {'type': 'local_replay_last', 'cells': items}
                    if page_id:
                        patch['page'] = page_id
                    self.push(patch)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'多周期回放指标推送失败：{error!r}', 'warning')

        # ★ 成交会把 sim 现价改成「下单那根」；这里再对齐回当前回放根
        #   （策略按市价 / 目标手数成交时，成交价就是这根收盘价；清掉
        #    `_hold` 是为了避免"跳了几根"时停在旧成交价上 ✗）
        for name, value, bar in updates:
            try:
                sim.clear_hold(name)
            except Exception:                                    # noqa: BLE001
                ...
            sim.set_price(name, value, sim_decimals(name), bar=bar)

        local = symbol not in self.replay_symbols
        if local:
            self.push(self.local_account_payload(active))
        else:
            self.push(self.replay_account_payload(active))
        for name, _value, _bar in updates:
            self._push_sim_position(name, local=local)
            self._push_orders(name, local=local)

        # ★ 设置页「模拟账户」的权益曲线 / 各品种累计盈亏也要跟着回放走：
        #   单合约原来的逻辑是「有持仓就每拍推 sim_analysis」；多合约路径
        #   之前漏了这一句 → 页面显示的还是进入回放前的旧值 ✗
        #   无持仓时权益不随价格变化，只在真正成交时由 `_on_local_order` 推 ✓
        has_position = any(
            float(book.get('long') or 0.0) > 0
            or float(book.get('short') or 0.0) > 0
            for book in (sim.positions or {}).values())
        if has_position:
            self._push_sim_analysis()

    def _local_replay_last_items(self, info: dict, index: int,
                                 page: str = '',
                                 main_time=None) -> list[dict[str, Any]]:
        """回放中：为大周期格算"正在合成那根"的**指标值** ✓

        用户 2026-11-26 需求④ / ⑦：desk 本地图表回放时，5 分钟格的 K 线已经
        按 1 分钟累加（前端做），但那一格的指标还是"收线值" ✗。
        这里用 `multi_period.recompute_indicator_last()` 按合成 K 线重算，
        前端用 `local_replay_last` 补丁把这些点覆盖上去 → 这根内也跟着动。

        返回 ``[{cell, items: [{label, time, value}]}]``（空 = 没有大周期格）。
        节流 200ms（重算是 O(window) 的，回放每根都做会拖慢播放）。
        """
        runner = info.get('runner')
        if runner is None:
            return []
        strategy = getattr(runner, 'strategy', None)
        if strategy is None:
            return []
        # ★ 用**策略自己的** K 线集合（`resample()` 出来的大周期不一定在
        #   `runner._klines` 里 —— 那里面还有 prepare 阶段的 seed ✓）
        # ⚠ `_btklinedataset` 是 `KLinesSet`：直接 `list()` 拿到的是**键**
        #   （'kline' / 'k5'…）→ 必须 `.values()` 才是 KLine ✓
        klines = list((getattr(strategy, '_btklinedataset', {}) or {}).values())
        if len(klines) < 2:
            return []
        # ★ 节流：默认 200ms；上一次重算很慢（自定义指标 / 大窗口）就自动
        #   放宽到「4 × 耗时」，保证算的时候不拖慢回放（用户 2026-11-26）
        now = time.monotonic()
        gap = max(0.2, float(getattr(self, '_replay_last_cost', 0.0)) * 4.0)
        if now - float(getattr(self, '_replay_last_at', 0.0)) < gap:
            return []
        self._replay_last_at = now
        started = now
        # 开关 / 窗口：和 pylightcharts / bokeh 回放同一套配置 ✓
        config = getattr(strategy, 'config', None)
        if not bool(getattr(config, 'replay_indicator_recompute', True)):
            return []
        try:
            window = int(getattr(config, 'replay_indicator_window', 600) or 0)
        except (TypeError, ValueError):
            window = 600
        try:
            import numpy as _np
            import pandas as _pd  # app.py 顶层没有 pandas ✓

            from minibt.strategy import multi_period as _mp
        except Exception:                                        # noqa: BLE001
            return []
        main = klines[0]
        datasets = getattr(strategy, '_btindicatordataset', {}) or {}
        # 覆盖点的时间 = **大周期那根自己的起点时间**（不是主周期的时间）：
        #   * 前端按"时间"匹配线上的点 → 必须命中已有时间点才能**替换**；
        #   * 用主周期时间会多出一个"半路"的点（5 分钟线上不在整 5 分的时间）
        #     → 图上多一下抖动 ✗（用户 2026-11-26）
        def _coarse_time(frame_now) -> int:
            try:
                stamp = _pd.Timestamp(frame_now['datetime'].iloc[-1])
                stamp = stamp.tz_localize(None) if stamp.tzinfo else stamp
                return int(stamp.timestamp())
            except Exception:                                    # noqa: BLE001
                return 0
        out: list[dict[str, Any]] = []
        for cell, kline in enumerate(klines):
            cycle = int(getattr(kline, 'cycle', 0) or 0)
            if cycle <= int(getattr(main, 'cycle', 0) or 0):
                continue
            try:
                # ★ **缓存**：`progressive_frame()` 是 2000 个分组的 python 循环
                #   （万行主数据要 ~100ms）；回放中主数据不变 → 建一次就够。
                #   以前每拍都重建 → 一次 `local_replay_last` 130ms 以上，
                #   0.1x 慢速回放都会被拖（用户 2026-11-26）✗
                cache = getattr(self, '_replay_progress_cache', None)
                if cache is None:
                    cache = self._replay_progress_cache = {}
                def _rows_of(item) -> int:
                    data = getattr(item, 'pandas_object', None)
                    try:
                        return len(data) if data is not None else 0
                    except TypeError:
                        return 0

                cache_key = (id(main), id(kline),
                             _rows_of(main), _rows_of(kline))
                entry = cache.get(cache_key)
                if entry is None:
                    progress = _mp.progressive_frame(main, kline)
                    if progress is None or progress.empty:
                        continue
                    times_all = _pd.to_datetime(progress['datetime'])
                    if getattr(times_all.dt, 'tz', None) is not None:
                        times_all = times_all.dt.tz_localize(None)
                    if len(cache) > 8:      # 换策略 / 换合约 → 别越攒越多
                        cache.clear()
                    entry = cache[cache_key] = {'frame': progress,
                                                'times': times_all}
                progress = entry['frame']
                if progress.empty:
                    continue
                # ★ 优先按**主图那根的时间**切（`main_time`）：行号是前端
                #   传来的，点在 5 分钟格上时会给错（现在前端已改成主图行号，
                #   这里再兜一层时间，回放暂停 / seek 跳格也不会算偏 ✓）
                cut = max(0, int(index) + 1)
                if main_time not in (None, '', 0):
                    try:
                        stamp_main = _pd.Timestamp(float(main_time), unit='s')
                        # `times` 和 progress 一起缓存（每次 1 万行 to_datetime
                        # 要 ~9ms，回放每拍都算太浪费 ✓）
                        times_now = entry['times']
                        hit = int(times_now.searchsorted(stamp_main,
                                                         side='right'))
                        if hit > 0:
                            cut = hit
                    except Exception:                            # noqa: BLE001
                        ...
                sliced = progress.iloc[:cut]
                frame = sliced.drop_duplicates('datetime', keep='last')
                frame = frame.reset_index(drop=True)
                if frame.empty:
                    continue
                # ★ 方案②：只留最后 `window` 根大周期做重算（0 = 全量）。
                #   MA / RSI / ATR 这类有限记忆指标完全等价；EMA / Wilder 这类
                #   无限记忆在窗口边界会有一点差异 → 要严格一致就设 0 ✓
                if window > 0 and len(frame) > window:
                    frame = frame.iloc[-window:].reset_index(drop=True)
                items: list[dict[str, Any]] = []
                stamp_now = _coarse_time(frame)
                if not stamp_now:
                    continue
                plot_id = int(getattr(kline, 'plot_id', cell) or 0)
                try:
                    specs_now = list(runner.specs(plot_id) or [])
                except Exception:                                # noqa: BLE001
                    specs_now = []
                for spec in specs_now:
                    name = str(getattr(spec, 'name', '') or '')
                    dataset = datasets.get(str(getattr(spec, 'source', '') or ''))
                    if not name or dataset is None:
                        continue
                    value = _mp.recompute_indicator_last(dataset, kline, frame)
                    if value is None:
                        continue
                    try:
                        row = _np.asarray(value, dtype=float).reshape(-1)
                    except (TypeError, ValueError):
                        continue
                    names = list(getattr(dataset, 'lines', None) or [])
                    try:
                        at = names.index(name)
                    except ValueError:
                        at = 0
                    if at >= len(row) or not _np.isfinite(row[at]):
                        continue
                    items.append({'label': name, 'time': int(stamp_now),
                                  'value': float(row[at])})
                if items:
                    # 大周期 K 线没有自己的格 → 落到它**源 CSV** 那一格 ✓
                    #   （desk 的格子按 CSV 名排；`collect()` 也是按 `source_of`
                    #    分组的，所以这里要用同一口径，不能用 plot_id ✗）
                    #
                    # ⚠ `source_of()` 对"策略自己 get_kline 拿到的真实 CSV"
                    #   有时返回 ''（按帧匹配不上）→ 以前**兜底成第 0 格**，
                    #   于是 5 分钟的指标值被写到**1 分钟主图**的最后一根上
                    #   （用户 2026-11-26：主图均线最后一点明显不对 ✗）。
                    #   现在：先按名匹配，再按**周期**匹配帧的 `duration`；
                    #   都对不上就**跳过**（宁可没有覆盖，也不能写错格 ✓）。
                    source_cell = None
                    try:
                        source_name = str(runner.source_of(plot_id) or '')
                    except Exception:                            # noqa: BLE001
                        source_name = ''
                    frames_now = info.get('frames') or []
                    for position, entry in enumerate(frames_now):
                        try:
                            name_now = str(entry[0] or '')
                        except Exception:                        # noqa: BLE001
                            continue
                        if source_name and name_now == source_name:
                            source_cell = position
                            break
                    if source_cell is None:
                        for position, entry in enumerate(frames_now):
                            frame_now = entry[1] if len(entry) > 1 else None
                            if frame_now is None:
                                continue
                            try:
                                duration_now = int(
                                    frame_now['duration'].iloc[0])
                            except Exception:                    # noqa: BLE001
                                continue
                            if duration_now == cycle:
                                source_cell = position
                                break
                    if source_cell is None:
                        continue
                    out.append({'cell': source_cell, 'items': items})
            except Exception as error:                               # noqa: BLE001
                self.push_log(f'多周期指标回放计算失败：{error!r}', 'warning')
        # ★ 记下耗时（下一拍按它自适应节流；也方便排查慢指标 ✓）
        try:
            self._replay_last_cost = max(0.0, time.monotonic() - started)
        except Exception:                                        # noqa: BLE001
            ...
        return out

    def _replay_frame_for(self, symbol: str, info: dict, feed,
                          cycle: int, count: int = 0,
                          cell: int | None = None):
        """取回放用的历史 K 线帧（**任何时段**可用：午休 / 收盘 / 周末）✓

        优先级：
        1. 图表已缓存的同合约 + 同周期有效帧（`_last_frame` / `_cell_frames`）——
           实时图上已经显示出来的历史 K 线直接复用，不等网络重新下载；
        2. 用**图表当前已有的序列长度**向行情源取（命中已有天勤 serial 缓存，
           不会因为请求 `count+200` 新长度而拿到占位表）；
        3. 只有缓存里根数不够时才请求更大的长度（例如回放 5000 根）。

        返回 `None` = 行情源首拍还是占位表 → 调用方进入「等待重试」，
        下一拍拿到历史后再继续，不误报没有 K 线 ✓。
        """
        symbol = str(symbol or '')
        cycle = int(cycle or 0)
        try:
            chart_len = int(self.tab_length(info) or 0)
        except Exception:                                        # noqa: BLE001
            chart_len = 0

        def valid(frame_data) -> bool:
            if frame_data is None:
                return False
            try:
                return bool(_protocol.bars_from_frame(frame_data))
            except Exception:                                    # noqa: BLE001
                return False

        # ① 先看图表已经有的有效历史帧（按合约 + 周期精确匹配）
        if cell in (None, 0):
            cached = info.get('_last_frame')
        else:
            cached = (info.get('_cell_frames') or {}).get(int(cell))
        if cached:
            try:
                cached_symbol, cached_cycle, cached_frame = cached
            except Exception:                                    # noqa: BLE001
                cached_symbol = cached_cycle = cached_frame = None
            if (cached_frame is not None
                    and str(cached_symbol) == symbol
                    and int(cached_cycle or 0) == cycle
                    and valid(cached_frame)):
                return cached_frame

        # ② 行情源：优先使用图表当前序列长度（命中缓存），不够再扩
        if feed is None:
            return None
        targets: list[int] = []
        want = max(0, int(count or 0)) + 200
        if chart_len > 0 and (not count or int(count) <= chart_len):
            targets.append(chart_len)
        else:
            if want > 0:
                targets.append(max(want, chart_len))
            if chart_len > 0:
                targets.append(chart_len)
        if not targets:
            targets.append(max(want, 500))
        seen: set[int] = set()
        for length in targets:
            if length in seen:
                continue
            seen.add(length)
            try:
                frame_data = feed.klines(symbol, cycle, length)
            except Exception:                                    # noqa: BLE001
                frame_data = None
            if valid(frame_data):
                return frame_data
        return None

    def _start_replay_worker(self, symbol: str, info: dict, frame, bars: list,
                             cycle: int, payload: dict,
                             page: str = '', cell0_symbol: str = '') -> None:
        """大回放异步算指标（★ 第 72 轮：按当前页 / cell0 实际合约 / 周期）✓"""
        from . import indicator_catalog as _cat
        from . import indicators as _ind
        from .app import _attach_indicator_params

        work_symbol = str(cell0_symbol or '') or str(symbol or '')
        page_key = str(page or f'chart:{symbol}')
        selected = list(info.get('indicators') or [])
        known = _ind.known_keys()
        builtin = [item for item in selected
                   if str(item.get('key') or '').upper() in known]
        from . import orderflow as _orderflow
        orderflow_builtin = [
            item for item in builtin
            if _indicator_split(str(item.get('key') or ''))[0].upper()
            in _orderflow.KEYS]
        builtin = [item for item in builtin
                   if item not in orderflow_builtin]
        custom = [item for item in selected
                  if str(item.get('key') or '').upper() not in known
                  and not str(item.get('key') or '').startswith('pi:')]
        strategy_items = list(info.get('strategy_items') or [])
        token = int(info.get('_replay_seq') or 0) + 1
        info['_replay_seq'] = token
        # ★ 第 73 轮：回放补丁带 page；前端按 page 定页，不再只按合约名
        #   找 `_chartPageFor`（同合约多页且本页 cell0 换了合约时会打到
        #   规范页 / 别的页 ✗）✓
        strategy_items = list(info.get('strategy_items') or [])
        try:
            for record in self._realtime_overlay_records(
                    work_symbol, page_key):
                strategy_items.extend(
                    self._overlay_lines_for(record, work_symbol, work_symbol))
        except Exception:                                    # noqa: BLE001
            ...
        worker = self._compute_worker_client()
        if worker is None:
            items = self._replay_indicator_items(
                work_symbol, frame, info=info, page=page_key, cycle=cycle)
            cells = [{'cell': 0, 'symbol': work_symbol, 'bars': bars,
                      'indicators': items}]
            self._emit_replay_result(symbol, bars, cycle, items, cells, payload,
                                     page=page_key)
            return
        self.push_log(f'回放：正在后台计算 {len(selected)} 个指标…', 'info')

        def done(result, error) -> None:
            # ★ 第 72 轮：token 存 / 校验都用**本页 info**（规范页就是 tabs；
            #   多页时 tabs[symbol] 是另一页，旧写法会把本页异步结果误判过期）✓
            latest = info
            if int(latest.get('_replay_seq') or 0) != token:
                return
            if error is not None:
                self.push(_protocol.patch_toast(
                    f'回放指标计算失败：{error}', 'warning'))
                items = []
            else:
                items = list((result or {}).get('items') or [])
            if orderflow_builtin:
                try:
                    items.extend(self._orderflow_items(
                        work_symbol, frame, orderflow_builtin,
                        limit=max(600, len(frame))))
                except Exception:                                # noqa: BLE001
                    ...
            merged = [dict(item) for item in strategy_items + items]
            holder = {'items': merged}
            try:
                _attach_indicator_params(holder, selected)
            except Exception:                                # noqa: BLE001
                ...
            cells = [{'cell': 0, 'symbol': work_symbol, 'bars': bars,
                      'indicators': holder['items']}]
            self._emit_replay_result(symbol, bars, cycle, holder['items'],
                                     cells, payload, page=page_key)

        try:
            self._worker_frame_call_async(
                worker, 'replay_batch', frame,
                {'symbol': work_symbol,
                 'builtin': builtin, 'custom': custom,
                 'limit': max(600, len(frame)),
                 'cache_file': str(getattr(_cat, 'CACHE_FILE', '') or '')},
                frame_key=f'replay-batch:{page_key}:{work_symbol}',
                on_done=done)
        except Exception as error:                           # noqa: BLE001
            self.push_log(f'回放 worker 失败，改同步计算：{error!r}', 'warning')
            items = self._replay_indicator_items(
                work_symbol, frame, info=info, page=page_key, cycle=cycle)
            cells = [{'cell': 0, 'symbol': work_symbol, 'bars': bars,
                      'indicators': items}]
            self._emit_replay_result(symbol, bars, cycle, items, cells, payload,
                                     page=page_key)

    def replay_account_payload(self, symbol: str = '') -> dict[str, Any]:
        """把本地模拟账户转成 `AccountDock` 的账目补丁（回放时用 ✓）"""
        sim = self.replay_sim(symbol)
        payload = sim.payload(symbol)
        values = payload.get('values') or {}
        sim_values = {
            'pre_balance': values.get('initial_cash'),
            'balance': values.get('balance'),
            'position_profit': values.get('float_profit'),
            'close_profit': values.get('realized_pnl'),
            'float_profit': values.get('float_profit'),
            'commission': values.get('commission'),
            'margin': values.get('margin', values.get('market_value')),
            'frozen_margin': 0.0,
            'frozen_commission': 0.0,
            'available': values.get('available'),
            'risk_ratio': values.get('risk_ratio', 0.0),
        }
        fields = [{'key': key, 'title': title, 'percent': percent}
                  for key, title, percent in (
                      ('pre_balance', '静态权益', False),
                      ('balance', '账户权益', False),
                      ('position_profit', '持仓盈亏', False),
                      ('close_profit', '平仓盈亏', False),
                      ('float_profit', '浮动盈亏', False),
                      ('commission', '手续费', False),
                      ('margin', '占用保证金', False),
                      ('frozen_margin', '冻结保证金', False),
                      ('frozen_commission', '冻结手续费', False),
                      ('available', '可用资金', False),
                      ('risk_ratio', '资金使用率', True))]
        tables = dict(payload.get('tables') or {})
        # 本地账户没有「未成委托」（即时成交）→ 给个空表 ✓
        unfilled = dict(tables.get('unfilled') or {})
        unfilled.setdefault('columns', (tables.get('orders') or {})
                            .get('columns') or [])
        unfilled.setdefault('rows', [])
        tables['unfilled'] = unfilled
        try:
            book = sim.book(str(symbol or ''))
            long_qty = float(book.get('long') or 0.0)
            short_qty = float(book.get('short') or 0.0)
        except Exception:                                        # noqa: BLE001
            long_qty = short_qty = 0.0
        payload = {
            'type': 'account', 'kind': 'replay', 'index': 0,
            'symbol': str(symbol or ''),
            'page': self._replay_page_for(symbol),
            'cell': 0,
            'labels': ['本地模拟（回放）'], 'fields': fields,
            'values': sim_values, 'tables': tables,
            'position': {'long': long_qty, 'short': short_qty},
            'replay': True, 'locked': True,
        }
        try:
            price = float(sim._price(str(symbol or '')) or 0.0)
            if price > 0:
                payload['last_price'] = price
        except Exception:                                        # noqa: BLE001
            ...
        return payload

    def _prepare_replay_account(self, runner=None) -> None:
        """回放开始：用 minibt 策略账户重置 desk 本地模拟账户 ✓

        初始资金 = `strategy.config.value`；每合约的乘数 / 最小变动 /
        保证金率 / 手续费 / 滑点都从 KLine / Broker 快照过来。
        """
        if runner is None:
            for info in (getattr(self, '_local_runners', {}) or {}).values():
                runner = info.get('runner')
                if runner is not None:
                    break
        if runner is None:
            return
        try:
            spec = runner.account_spec()
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'读取策略账户配置失败：{error!r}', 'warning')
            return
        contracts = spec.get('contracts') or {}
        initial = spec.get('initial_cash')
        try:
            initial_value = float(initial)
        except (TypeError, ValueError):
            initial_value = None
        sim = self.local_sim()
        sim.prepare_replay(initial_value, contracts)
        self._active_account_spec = spec
        try:
            self._push_sim_analysis()
        except Exception:                                        # noqa: BLE001
            ...
        detail = []
        for name, item in list(contracts.items())[:8]:
            commission = item.get('commission') or {}
            fee_text = next((f'{key}={value}'
                             for key, value in commission.items()
                             if value), '0')
            detail.append(
                f'{name}（乘数 {item.get("volume_multiple")}，'
                f'tick {item.get("price_tick")}，'
                f'保证金率 {item.get("margin_rate")}，手续费 {fee_text}）')
        self.push_log(
            f'本地模拟账户 ← 策略配置：初始资金 {float(sim.initial_cash):,.2f}'
            + ('；' + '；'.join(detail) if detail else ''), 'info')

    def close_replay_positions(self, symbols=None, prices=None,
                              only_opened=True) -> list[str]:
        """退出回放 / 关闭 desk：按**当前收盘价**平掉本地模拟账户持仓 ✓

        `only_opened=True` 时只平"回放里真的动过"的合约（`_replay_open_symbols`）
        —— 用户平时（非回放）的持仓不能被误平 ✗
        """
        sim = getattr(self, '_local_sim', None)
        if sim is None:
            return []
        opened = set(getattr(self, '_replay_open_symbols', set()) or set())
        names = [str(name) for name in (symbols or []) if str(name or '')]
        if not names:
            names = sorted(opened)
        elif only_opened and opened:
            resolved = {sim.resolve(name) for name in opened}
            names = [name for name in names
                     if sim.resolve(name) in resolved] or sorted(opened)
        if not names:
            return []
        try:
            closed = sim.close_positions(names, prices or {})
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'退出回放平仓失败：{error!r}', 'warning')
            return []
        if closed:
            for name in closed:
                self._replay_open_symbols.discard(name)
            detail = '、'.join(closed[:6])
            self.push_log(f'退出回放：已按当前收盘价平仓 {detail}'
                          '（本地模拟账户）', 'info')
            self.push(_protocol.patch_toast(
                f'回放结束：已按当前价平仓 {detail}', 'info'))
            try:
                self.push(self.local_sim().payload(''))
                self._push_orders('', local=True)
                for name in closed:
                    self._push_sim_position(name, local=True)
                self._push_sim_analysis()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 回放平仓后刷新账户失败：{error!r}')
        return closed

    def _replay_index_of_time(self, symbol: str,
                              time_value) -> int | None:
        """回放时间 → 本地 K 线下标（前端没带 `index` 时兜底 ✓）"""
        if time_value is None or not symbol:
            return None
        try:
            import pandas as _pd
            frame = self.local_store().frame(symbol)
            if frame is None or not len(frame):
                return None
            stamps = _pd.to_datetime(frame['datetime'])
            text = str(time_value).strip()
            numeric = isinstance(time_value, (int, float)) or (
                text.lstrip('-').replace('.', '', 1).isdigit())
            moment = (_pd.to_datetime(float(time_value), unit='s')
                      if numeric else _pd.to_datetime(time_value))
            if getattr(moment, 'tzinfo', None) is not None:
                moment = moment.tz_localize(None)
            if getattr(getattr(stamps, 'dt', None), 'tz', None) is not None:
                stamps = stamps.dt.tz_localize(None)
            found = stamps[stamps <= moment]
            if not len(found):
                return 0
            return int(found.index[-1])
        except Exception:                                        # noqa: BLE001
            return None


    def _replay_cycle_error(self, feed, cycle: int) -> str:
        """回放周期校验（与 `_on_set_cycle` 同一套规则）✓

        天勤：日线以内（1~86400 秒）任意整数秒；日线以上整天且 ≤28 天。
        其它行情源：仍走支持清单。
        """
        if feed is None:
            return ''
        kind = str(getattr(feed, 'kind', '') or '')
        if kind == 'futures':
            allowed = bool(
                1 <= int(cycle) <= 86400
                or (1 <= int(cycle) <= 86400 * 28
                    and int(cycle) % 86400 == 0))
            if allowed:
                return ''
            label = self.cycle_label(cycle)
            if int(cycle) > 86400 * 28:
                return (f'回放失败：天勤行情最大支持 28 天周期，'
                        f'{label} 暂不支持')
            return (f'回放失败：不支持的周期 {cycle}'
                    '（天勤日线以内支持任意秒；日线以上需整天且不超过 28 天）')
        if int(cycle) in self.CYCLES_SUPPORTED:
            return ''
        return (f'回放失败：不支持的周期 {cycle}'
                '（周期单位是秒，5 分钟 = 300）')


    def _replay_cell_prices(self, payload) -> tuple[list, dict]:
        """从回放补丁里取「合约 → 当前那根 K 线的收盘价」（平仓要用 ✓）"""
        cells = [item for item in ((payload or {}).get('cells') or [])
                 if isinstance(item, dict)]
        names: list[str] = []
        prices: dict[str, float] = {}
        single = str((payload or {}).get('symbol') or '')
        if single:
            names.append(single)
        price = (payload or {}).get('price')
        try:
            if single and price is not None:
                prices[single] = float(price)
        except (TypeError, ValueError):
            ...
        for item in cells:
            name = str(item.get('symbol') or '')
            if not name:
                continue
            if name not in names:
                names.append(name)
            try:
                prices[name] = float(item.get('price') or 0.0)
            except (TypeError, ValueError):
                ...
        return names, prices

    def _runner_fill_price(self, info: dict, csv_name: str,
                           bar_index: int | None, fallback=None) -> float | None:
        """策略成交价 = **下单那根** K 线的收盘价 ✓"""
        from .strategy_runner import _same_contract

        for frame_name, frame_data in (info.get('frames') or []):
            if str(frame_name) != csv_name and not _same_contract(
                    str(frame_name), str(csv_name)):
                continue
            try:
                position = max(0, min(int(bar_index), len(frame_data) - 1))
                return float(frame_data.iloc[position].get('close'))
            except (TypeError, ValueError):
                break
            except Exception:                                    # noqa: BLE001
                break
        try:
            return float(self.local_store().bars(csv_name)[-1].get('close'))
        except Exception:                                        # noqa: BLE001
            return float(fallback or 0.0)


    def _replay_offload(self, symbol: str, info: dict, frame) -> bool:
        """回放指标能不能交给子进程算（大数据 + 无个人脚本 + 单图）✓"""
        if frame is None or len(frame) <= 1500:
            return False
        if self._offload_disabled():
            return False
        if not self._can_offload('minibt.desk.indicators'):
            return False
        if not self._can_offload('minibt.desk.indicator_catalog'):
            return False
        cells = (info.get('layout') or {}).get('cells') or []
        if len(cells) > 1:
            return False
        selected = info.get('indicators') or []
        if not selected:
            return False
        if any(str(item.get('key') or '').startswith('pi:')
               for item in selected):
            return False
        return True

    def _emit_replay_result(self, symbol: str, bars: list, cycle: int,
                            indicator_items: list, cells_payload: list,
                            payload: dict, page: str = '') -> None:
        """推回放补丁（同步 / worker 异步回调共用 ✓）"""
        # `seek` = 从哪开始（0.3 = 30%，前端「选择时间段」用 ✓）
        try:
            seek = float(payload.get('seek') or 0.1)
        except (TypeError, ValueError):
            seek = 0.1
        seek = min(0.95, max(0.02, seek))
        page_id = str(page or '')
        patch = {'type': 'replay', 'symbol': symbol, 'cycle': cycle,
                 'bars': bars, 'indicators': indicator_items,
                 'cells': cells_payload,
                 'seek': seek,
                 'adjust': getattr(self, '_chart_adjust', 'none'),
                 'speed': int(payload.get('speed') or 5)}
        if page_id:
            patch['page'] = page_id
        self.push(patch)
        self.push_log(f'进入回放：{symbol} {cycle // 60 or cycle}'
                      f'{"秒" if cycle < 60 else "分"} {len(bars)} 根'
                      f'（从 {round(seek * 100)}% 处开始）', 'info')


    def replay_account_kind_payload(self, symbol: str = '',
                                    page: str = '') -> dict[str, Any]:
        """回放期间锁定为唯一的「本地模拟」账户（不能切换 ✓）"""
        page_id = self._replay_page_for(symbol, page)
        return {
            'type': 'account_kind',
            'page': page_id,
            'cell': 0,
            'items': [{'key': 'local', 'label': '本地模拟',
                       'kind': 'local', 'available': True}],
            'labels': ['本地模拟'],
            'available': {'local': True},
            'active': 'local',
            'local': True,
            'replay': True,
            'locked': True,
        }

    def replay_sim(self, symbol: str = ''):
        """回放用的本地模拟账户（优先回放合约的价格 ✓）"""
        sim = self.local_sim()
        price = None
        try:
            row = self._last_rows.get(symbol) or {}
            price = row.get('last')
        except Exception:                                        # noqa: BLE001
            price = None
        # ★ 只在「还不知道价格」时铺一次：否则会把刚开仓的价格冲掉 ✗
        if price and sim._price(symbol) <= 0:
            sim.set_price(symbol, price, self.decimals_of(symbol))
        return sim

    def _replay_page_for(self, symbol: str = '', page: str = '') -> str:
        """回放所属页签 id（同合约多页时不能把回放账户发给别的页 ✓）"""
        page = str(page or '')
        if page:
            return page
        info = self.tabs.get(str(symbol or '')) or {}
        return str(info.get('_replay_page') or f'chart:{symbol or ""}')

    def _runner_bar_index(self, info: dict, symbol: str, index,
                          time_value) -> int | None:
        """当前回放根在策略 K 线里的下标（前端 `index` 优先 ✓）"""
        target = index
        if target is None and time_value is not None:
            for name, _frame in (info.get('frames') or []):
                if str(name) == symbol:
                    target = self._replay_index_of_time(str(name), time_value)
                    break
        if target is None:
            return None
        try:
            target = int(target)
        except (TypeError, ValueError):
            return None
        lengths = []
        for _name, frame in (info.get('frames') or []):
            try:
                lengths.append(len(frame))
            except Exception:                                    # noqa: BLE001 S112
                continue
        if lengths:
            target = max(0, min(target, max(lengths) - 1))
        return target

