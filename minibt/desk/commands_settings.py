# -*- coding: utf-8 -*-
"""UI 设置 / 主题 / 合约刷新命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import os
import time
from typing import Any

from . import protocol as _protocol
from .app_helpers import _watch_symbols, _is_online_symbol

__all__ = ['SettingsCommands']


class SettingsCommands:
    COMMANDS = {
        'watch_get': '_on_watch_get',
        'watch_set': '_on_watch_set',
        'set_layout': '_on_set_layout',
        'set_chart_type': '_on_set_chart_type',
        'ticker_refresh': '_on_ticker_refresh',
        'symbols_refresh': '_on_symbols_refresh',
        'set_theme': '_on_set_theme',
        'theme_preset': '_on_theme_preset',
    }

    def _on_watch_get(self, _payload=None) -> None:
        """前端启动时拉一次收藏 / 自选分组（并兼容旧版脏数据 ✓）"""
        from . import user_prefs as _prefs
        repaired = _prefs.repair_watch(
            local_names=self._local_dataset_names())
        if repaired.get('moved'):
            self.push_log(
                f"已整理 {repaired['moved']} 处本地数据到本地收藏"
                + (f"（备份：{repaired['backup']}）"
                   if repaired.get('backup') else ''), 'info')
        self.push({'type': 'watch', **repaired['watch']})


    def _on_watch_set(self, payload) -> None:
        """前端改完（★ / 加入自选 / 新建分组）→ 整份落盘 ✓"""
        from . import user_prefs as _prefs
        value = _prefs.set_watch(payload or {})
        self.push({'type': 'watch', **value})
        # 这些合约也要跟着刷（首页自选行 / 迷你图 ✓）；本地 CSV 跳过 ✓
        self._home_extra = self._online_symbols(
            _watch_symbols(value), check_local=True)[:200]


    def _on_set_layout(self, payload) -> None:
        """工具栏「布局」→ 单图 / 左右两图 / 四图 ✓"""
        symbol = str(payload.get('symbol') or '') or next(iter(self.tabs), '')
        cols = max(1, int(payload.get('cols') or 1))
        rows = max(1, int(payload.get('rows') or 1))
        # ★ 布局按**页**存（同合约多页各自一种布局 ✓ 2026-11-20）
        tab_id = str(payload.get('page') or '')
        info = (self._page_info(tab_id, symbol) if tab_id
                else dict(self.tabs.get(symbol) or {}))
        need = len(info.get('strategy_contracts') or [])
        if need and cols * rows < need:
            message = (f'策略需要 {need} 个图表，不能切到 {cols}x{rows} 布局')
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        current = ((info.get('layout') or {}).get('symbols') or [])
        symbols = [current[i] if i < len(current) else symbol
                   for i in range(cols * rows)]
        # 先取旧的 cells / **每格周期**（否则下面覆盖 layout 就丢了 ✓）
        current_cells = list((info.get('layout') or {}).get('cells') or [])
        current_cycles = [int(item or 0) for item in
                          ((info.get('layout') or {}).get('cycles') or [])]
        page_cycle = int(info.get('cycle') or 60)
        cycles = [current_cycles[i] if i < len(current_cycles)
                  and current_cycles[i] else page_cycle
                  for i in range(len(symbols))]
        info['layout'] = {'cols': cols, 'rows': rows, 'symbols': symbols,
                          'cycles': cycles}
        # 新格默认没有指标，第 1 格保留原来的 ✓
        cells = []
        for index, cell_symbol in enumerate(symbols):
            if index == 0:
                cells.append({'symbol': cell_symbol,
                              'indicators': list(info.get('indicators') or [])})
            elif index < len(current_cells):
                cells.append(dict(current_cells[index]))
            else:
                cells.append({'symbol': cell_symbol, 'indicators': []})
        info['layout']['cells'] = cells
        layers_now = (info.get('research_layers')
                      if isinstance(info.get('research_layers'), dict) else None)
        if isinstance(layers_now, dict):
            for key_name in list(layers_now):
                try:
                    value = int(key_name)
                except (TypeError, ValueError):
                    continue
                if value >= len(symbols):
                    layers_now.pop(key_name, None)
        if not tab_id:
            # 页级 info（`_PageInfo`）不能写回合约级，否则所有页都继承 ✗
            self.tabs[symbol] = info
        cycles = list(info['layout'].get('cycles') or [])   # 已按格补齐 ✓
        self.push({**self._page_tag(tab_id),
                   'type': 'layout', 'symbol': symbol, 'cols': cols,
                   'rows': rows, 'symbols': symbols,
                   'cycle': page_cycle, 'cycles': cycles[:len(symbols)]})
        self._push_cell_bars(symbol, info)
        self._push_cell_indicators(symbol, info)


    def _on_set_chart_type(self, payload) -> None:
        """蜡烛 / 空心 / 线 / 面积 / 基准 / 柱 / Footprint ✓"""
        kind = str(payload.get('kind') or 'candle').lower()
        kinds = ('bar', 'candle', 'hollow', 'black-gold', 'volume-candle',
                 'line', 'line-markers', 'step-line', 'area', 'hlc-area',
                 'baseline', 'columns', 'high-low', 'heikin-ashi', 'renko',
                 'kagi', 'pnf', 'line-break', 'range', 'footprint')
        if kind not in kinds:
            return
        symbol = str(payload.get('symbol') or '') or next(iter(self.tabs), '')
        try:
            cell = int(payload.get('cell') or 0)
        except (TypeError, ValueError):
            cell = 0
        try:
            cycle = int(payload.get('cycle') or 0)
        except (TypeError, ValueError):
            cycle = 0
        info = dict(self.tabs.get(symbol) or {})
        info['chart_type'] = kind
        self.tabs[symbol] = info
        self.push({'type': 'chart_type', 'symbol': symbol, 'kind': kind,
                   'cell': cell})
        if kind == 'footprint':
            push = getattr(self, 'push_footprint_patch', None)
            if callable(push):
                push(symbol, cell=cell, cycle=cycle)


    def _on_ticker_refresh(self, payload=None) -> None:
        """重推一次播放条（开关变化 / 手动刷新 ✓）"""
        rows = list(getattr(self, '_ticker_source', None) or [])
        if not rows:
            rows = list(self._last_rows.values())
        self._refresh_ticker(rows)


    def _on_symbols_refresh(self, payload=None) -> None:
        """手动触发索引**增量更新**（报价页「刷新」/ 搜索框也会用到 ✓）"""
        force = bool((payload or {}).get('force', True))
        self.refresh_symbol_index(force=force)
        self.push(_protocol.patch_toast('正在增量更新合约索引…', 'info'))


    def _theme_state(self) -> dict[str, Any]:
        """当前生效的外观（主题 + 三个旋钮）—— 存命名预设 / 回给工具用 ✓"""
        from . import theme_presets as _presets
        from . import user_prefs as _prefs
        values = _prefs.settings() or {}
        return _presets.clean_override({
            'theme': getattr(self, 'theme', ''),
            'background': values.get('theme_bg'),
            'accent': values.get('theme_accent'),
            'contrast': values.get('theme_contrast'),
            'surface_accent': values.get('theme_surface_accent'),
            'surface_accent_opacity': values.get(
                'theme_surface_accent_opacity', 100),
        })


    def _theme_push_state(self) -> None:
        """把整份设置推回前端（`_applySettings` 会应用底色 / 对比度 / 强调色）✓"""
        try:
            from . import user_prefs as _prefs
            self.push({'type': 'settings', 'settings': _prefs.settings()})
        except Exception:                                        # noqa: BLE001
            ...


    def _on_set_theme(self, payload) -> None:
        """前端切主题（工具栏 / 设置页 / AI 工具）→ **落盘** + 广播 ✓

        * `theme`：5 套预设 id 之一（可缺省 = 只改配色旋钮）；
        * `background` / `accent`：`#RRGGBB`（空串 = 不覆盖）；
        * `contrast`：0..100（50 = 默认）；
        * `preset`：套用「我的主题」里存的名字（没找到就忽略）；
        * `reset: true`：清掉三个旋钮（回到预设原样 ✓）；
        * `save_as`：顺手把「改完之后」的配色存成命名预设 ✓。

        ★ 用户 2026-12-26：以前这个命令只认 5 个预设 id（AI 也没法设底色 /
          对比度 / 强调色）→ 现在三个旋钮一起管，并支持命名预设 ✓
        """
        from . import theme_presets as _presets
        from . import user_prefs as _prefs
        payload = payload if isinstance(payload, dict) else {}

        # ① 先套用命名预设（后面显式给的字段再覆盖它）
        preset_name = str(payload.get('preset') or '').strip()
        if preset_name:
            entry = _presets.find(preset_name)
            if entry is not None:
                merged = dict(entry)
                merged.update({key: value for key, value in payload.items()
                               if key != 'preset'})
                payload = merged

        # ② 主题 id（可缺省）
        theme = str(payload.get('theme') or '')
        if theme:
            if theme not in self.THEME_SETTINGS:
                return
            self.theme = theme
            self.push({'type': 'theme', 'theme': theme})
            self.save_theme(theme)

        # ③ 各旋钮
        if payload.get('reset'):
            _prefs.set_setting('theme_bg', '')
            _prefs.set_setting('theme_accent', '')
            _prefs.set_setting('theme_contrast', 50)
            _prefs.set_setting('theme_surface_accent', '')
            _prefs.set_setting('theme_surface_accent_opacity', 100)
        else:
            if 'background' in payload:
                _prefs.set_setting(
                    'theme_bg', _presets.normalize_hex(payload.get('background')))
            if 'accent' in payload:
                _prefs.set_setting(
                    'theme_accent', _presets.normalize_hex(payload.get('accent')))
            if 'contrast' in payload:
                _prefs.set_setting(
                    'theme_contrast',
                    _presets.normalize_contrast(payload.get('contrast')))
            if 'surface_accent' in payload:
                _prefs.set_setting(
                    'theme_surface_accent',
                    _presets.normalize_hex(payload.get('surface_accent')))
            if 'surface_accent_opacity' in payload:
                _prefs.set_setting(
                    'theme_surface_accent_opacity',
                    _presets.normalize_contrast(
                        payload.get('surface_accent_opacity'), 100))

        # ④ 顺手存成命名预设
        save_as = str(payload.get('save_as') or '').strip()
        if save_as:
            _presets.save(save_as, self._theme_state())

        self._theme_push_state()


    def _on_theme_preset(self, payload) -> None:
        """「我的主题」命名预设：list / save / apply / delete ✓

        * `list`：回推 `{'type': 'theme_presets', 'items': [...]}`；
        * `save`：把**当前**配色存成 `name`（空名 → 「我的主题 N」）；
        * `apply`：套用 `name`（等价 `set_theme{preset: …}`）；
        * `delete`：删掉 `name`；
        * `rename`：`name` → `to`（重名 / 空名不覆盖 ✓）；
        * `export`：整份导出 JSON（默认 `~/.minibt/ai/theme_presets.json`）；
        * `import`：从 `path` 或 `data`（JSON 文本）导入（同名覆盖、合并）。
        """
        from . import theme_presets as _presets
        payload = payload if isinstance(payload, dict) else {}
        action = str(payload.get('action') or 'list').strip().lower()
        name = str(payload.get('name') or '').strip()

        if action == 'save':
            if not name:
                name = '我的主题 %d' % (len(_presets.load()) + 1)
            _presets.save(name, self._theme_state())
            self._theme_push_state()
        elif action == 'apply':
            entry = _presets.find(name)
            if entry is not None:
                self._on_set_theme(dict(entry))
        elif action in ('delete', 'remove'):
            _presets.remove(name)
            self._theme_push_state()
        elif action in ('rename', 'rename_preset'):
            renamed = _presets.rename(name, str(payload.get('to') or ''))
            if renamed is not None:
                self._theme_push_state()
                self.push_log(
                    f"我的主题：已改名为「{renamed['name']}」", 'info')
            else:
                self.push_log('改名失败：名字为空 / 重名 / 找不到这个主题',
                              'warning')
        elif action == 'export':
            result = _presets.export_all(str(payload.get('path') or ''))
            if result.get('ok'):
                self.push_log(
                    f"已导出 {result['count']} 个主题 → {result['path']}",
                    'info')
            else:
                self.push_log(f"导出失败：{result.get('error')}", 'warning')
        elif action == 'import':
            raw = payload.get('data')
            if raw in (None, ''):
                result = _presets.import_file(str(payload.get('path') or ''))
            else:
                result = _presets.import_entries(raw)
            if result.get('ok'):
                self._theme_push_state()
                self.push_log(
                    f"已导入 {result['added']} 个新主题"
                    f"（覆盖 {result['updated']} 个 · 现在共 "
                    f"{result['total']} 个）", 'info')
            else:
                self.push_log(f"导入失败：{result.get('error')}", 'warning')
        items = _presets.load()
        self.push({'type': 'theme_presets', 'items': items,
                   'state': self._theme_state()})


    def _apply_log_settings(self, values: dict[str, Any] = None) -> None:
        """「运行日志」输出开关（终端 / 程序内）✓

        默认：**终端输出** + 程序内都开；用户可以在
        「设置 → 系统设置 → 运行日志」里单独关掉 ✓
        """
        values = values or {}
        terminal = values.get('log_terminal')
        ui = values.get('log_ui')
        self.log_to_stdout = True if terminal is None else bool(terminal)
        self.log_to_ui = True if ui is None else bool(ui)

