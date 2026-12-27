# -*- coding: utf-8 -*-
"""技术分析模板 / 表格 / 右键菜单命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
from typing import Any

from . import protocol as _protocol
from . import symbols as _symbols
from .feeds import pick_feed

__all__ = ['TACommands']


class TACommands:
    COMMANDS = {
        'table_row_at': '_on_table_row_at',
        'draw_toolbox': '_on_draw_toolbox',
        'ta_options': '_on_ta_options',
        'ta_snapshot': '_on_ta_snapshot',
        'ta_signals': '_on_ta_signals',
        'ta_template': '_on_ta_template',
        'row_click': '_on_row_click',
        'context_menu': '_on_context_menu',
    }

    def _on_table_row_at(self, payload) -> None:
        """鼠标移动到某根 K 线 → 用**那一行**重算动态表格 ✓

        minibt 的语义：`table_rows(index=None)` 不给 index 就是最后一根；
        这里鼠标优先，鼠标离开（`index=None`）→ 回到实时 ✓
        """
        payload = payload or {}
        key = str(payload.get('key') or '')
        if not key:
            return
        raw = payload.get('index')
        index = None if raw is None else int(raw)
        try:
            from .indicator_catalog import TABLE_HOOKS, table_rows_at
            if key not in TABLE_HOOKS:
                # 诊断：静态表格不该跟随（但要看得到"命令到了 ✓"）
                self.push_log_once(f'table-at-{key}',
                                   f'表格 {key} 是静态表（不跟随鼠标）', 'info')
                return
            self.push_log_once(f'table-at-{key}',
                               f'表格 {key} 跟随鼠标：index={index}', 'info')
            rows = table_rows_at(key, index)
        except Exception:                                    # noqa: BLE001
            return
        self.push({'type': 'table_rows', 'key': key, 'rows': rows,
                   'index': index})


    def _on_draw_toolbox(self, payload=None) -> None:
        """前端回执：右键「画线」工具箱开 / 关（PI 工具用 ✓）"""
        payload = payload or {}
        pending = getattr(self, '_draw_pending', None)
        if pending is not None:
            pending['ack'] = dict(payload)
            event = pending.get('event')
            if event is not None:
                event.set()
        if payload.get('ok') is False:
            self.push_log(f'画线工具箱切换失败：'
                          f'{payload.get("error") or "未知原因"}', 'warning')
            return
        self.push_log('画线工具箱已'
                      + ('打开' if payload.get('on') else '收起')
                      + f'（{payload.get("page") or "当前图表"}）', 'info')


    def _on_ta_options(self, payload=None) -> None:
        """技术分析可选指标（默认只列带信号的；`all=true` 列全部 ✓）"""
        payload = payload or {}
        from . import ta as _ta
        data = _ta.options(only_signal=payload.get('all') is not True)
        data['template'] = _ta.template()
        self.push({'type': 'ta_options', **data})


    def _on_ta_snapshot(self, payload=None) -> None:
        """按模板算技术分析（没有模板 → pylightcharts 内置默认 ✓）"""
        import threading as _threading
        payload = payload or {}
        symbol = str(payload.get('symbol') or '') \
            or str(getattr(self, 'last_symbol', '') or '')
        page = str(payload.get('page') or '')
        rows = payload.get('rows')
        if not isinstance(rows, list):
            rows = None
        from . import ta as _ta

        def work() -> None:
            frame = self._ta_frame(symbol) if symbol else None
            if frame is None:
                self.push({'type': 'ta_snapshot', 'ok': False,
                           'symbol': symbol, 'page': page,
                           'error': '没有 K 线数据（先打开图表）'})
                return
            try:
                data = _ta.snapshot(frame, rows)
            except Exception as error:                        # noqa: BLE001
                data = {'ok': False,
                        'error': f'{type(error).__name__}: {error}'}
            data['symbol'] = symbol
            data['page'] = page
            self.push({'type': 'ta_snapshot', **data})

        _threading.Thread(target=work, daemon=True).start()


    def _on_ta_signals(self, payload=None) -> None:
        """技术分析信号 → 图上圆点（`{symbol, page}`；后台算 ✓ v1.3.7-74）"""
        import threading as _threading
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        page = str(payload.get('page') or '')
        if not symbol:
            return
        from . import ta as _ta

        def work() -> None:
            frame = self._ta_frame(symbol)
            if frame is None:
                self.push({'type': 'ta_signals', 'ok': False, 'symbol': symbol,
                           'page': page, 'error': '没有 K 线数据'})
                return
            try:
                data = _ta.snapshot(frame)
            except Exception as error:                        # noqa: BLE001
                data = {'ok': False,
                        'error': f'{type(error).__name__}: {error}'}
            data['symbol'] = symbol
            data['page'] = page
            self.push({'type': 'ta_signals', **data})

        _threading.Thread(target=work, daemon=True).start()


    def _on_ta_template(self, payload=None) -> None:
        """技术分析模板：`items` → 保存；`reset=true` → 恢复默认 ✓"""
        payload = payload or {}
        from . import ta as _ta
        action = str(payload.get('action') or '').lower()
        if payload.get('reset') or action == 'reset':
            data = _ta.reset_template()
        elif action == 'activate':
            data = _ta.activate(payload.get('name') or '')
        elif action == 'delete':
            data = _ta.delete_named(payload.get('name') or '')
        elif isinstance(payload.get('items'), list):
            name = str(payload.get('name') or '').strip()
            if name:
                data = _ta.save_named(name, payload.get('items') or [])
            else:
                data = _ta.save_template(payload.get('items') or [])
        else:
            data = {'ok': True, 'items': _ta.template()}
        data['template'] = _ta.template()
        self.push({'type': 'ta_template', **data})
        if payload.get('reset'):
            self.push_log('[技术分析] 已恢复默认模板', 'info')
        elif isinstance(payload.get('items'), list):
            self.push_log(f'[技术分析] 模板已保存（{data.get("count") or 0} 项）',
                          'info')


    def _on_row_click(self, payload) -> None:
        """左键 → 「合约概览」气泡（当前行数据 + 走势缓存 ✓）"""
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        row = dict(self._last_rows.get(symbol) or
                   _symbols.row(symbol=symbol,
                                name=str(payload.get('name') or '')))
        # ★ 首页自选行自带数字 → 合并进来（离线 / 未打开报价页也能显示 ✓）
        given = payload.get('row')
        if isinstance(given, dict):
            for key, value in given.items():
                if value is not None and row.get(key) in (None, ''):
                    row[key] = value
            for key in ('last', 'chg', 'chg_pct', 'open', 'high', 'low',
                        'pre_close', 'volume', 'name'):
                if given.get(key) is not None:
                    row[key] = given[key]
        feed = pick_feed(self.feeds, symbol)
        if not row.get('name') and feed is not None:
            row['name'] = feed.name_of(symbol)
        if not row.get('last') and feed is not None and feed.available():
            quotes = feed.quotes([symbol])
            if quotes:
                row.update({key: value for key, value in quotes[0].items()
                            if value is not None})
        data = {key: row.get(key) for key in (
            'symbol', 'name', 'last', 'chg', 'chg_pct', 'open', 'high',
            'low', 'pre_close', 'volume', 'decimals')}
        if data.get('decimals') is None:
            data['decimals'] = self.decimals_of(symbol)   # 气泡同一套小数位 ✓
        data['spark'] = self.spark_values(symbol)
        self.push(_protocol.patch_preview(data, payload.get('x') or 0,
                                          payload.get('y') or 0))
        # ★ 2026-11-22：点一下只喂了气泡，**列表里的走势列还是空的** →
        #   用户看到"要点一下才有走势"（其实是列表没收到 spark ✗）
        #   这里顺手把 spark 推给列表（同一个缓存，零额外请求 ✓）
        if data['spark']:
            signature = (len(data['spark']),
                         round(float(data['spark'][-1]), 6))
            if self._spark_pushed.get(symbol) != signature:
                self._spark_pushed[symbol] = signature
                self.push(_protocol.patch_rows_update(
                    [{'symbol': symbol, 'spark': data['spark']}]))


    def _on_context_menu(self, payload) -> None:
        """右键 → 周期菜单（选完前端直接开图，不用再来回一次 ✓）"""
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        self.push(_protocol.patch_menu(payload.get('x') or 0,
                                       payload.get('y') or 0, symbol,
                                       str(payload.get('name') or '')))

