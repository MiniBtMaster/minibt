# -*- coding: utf-8 -*-
"""收藏 / 指标模板命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from . import protocol as _protocol

__all__ = ['TemplateCommands']


class TemplateCommands:
    COMMANDS = {
        'toggle_favorite': '_on_toggle_favorite',
        'favorites': '_on_favorites',
        'templates': '_on_templates',
        'save_template': '_on_save_template',
        'apply_template': '_on_apply_template',
        'delete_template': '_on_delete_template',
    }

    def _on_toggle_favorite(self, payload) -> None:
        from . import user_prefs as _prefs
        kind = 'strategy' if payload.get('strategy') else 'indicator'
        keys = _prefs.toggle_favorite(str(payload.get('key') or ''),
                                      bool(payload.get('on')), kind)
        self.push({'type': 'favorites', 'kind': kind, 'keys': keys})
        self._on_favorites({})


    def _on_favorites(self, payload=None) -> None:
        """工具栏下拉：★ 收藏指标 / 收藏策略 ✓"""
        from . import user_prefs as _prefs
        indicator_keys = list(_prefs.favorites('indicator'))
        strategy_keys = list(_prefs.favorites('strategy'))
        if not indicator_keys and not strategy_keys:
            self.push({'type': 'favorites', 'kind': 'indicator',
                       'items': [], 'strategies': []})
            return
        index = self._favorite_entry_index()
        rows = []
        for key in indicator_keys:
            item = index.get(key) or {}
            rows.append({'key': key,
                         'label': item.get('label') or key,
                         'provider': item.get('provider', ''),
                         'params': item.get('params', [])})
        strategies = []
        for key in strategy_keys:
            item = index.get(key) or {}
            strategies.append({
                'key': key,
                'label': item.get('label') or key,
                'path': item.get('desc') or '',
                'provider': item.get('provider') or '个人',
                'params': [],
            })
        self.push({'type': 'favorites', 'kind': 'indicator',
                   'items': rows, 'strategies': strategies})


    def _on_templates(self, payload=None) -> None:
        from . import user_prefs as _prefs
        rows = []
        for item in _prefs.templates():
            rows.append({'key': item['key'], 'name': item['name'],
                         'count': len(item.get('items') or []),
                         'items': item.get('items') or []})
        rows.sort(key=lambda row: row['name'].lower())
        self.push({'type': 'templates', 'items': rows})


    def _on_save_template(self, payload) -> None:
        from . import user_prefs as _prefs
        if payload.get('local'):
            name = str(payload.get('symbol') or '')
            cell = max(0, int(payload.get('cell') or 0))
            # ★ 指标按「页 + 格」存（多开本地图表时各自独立 ✓）
            items = self._local_items(
                name, cell, str(payload.get('page') or '')) if name else []
            if not items:
                self.push(_protocol.patch_toast(
                    '当前图还没有指标，无法保存模板', 'warning'))
                return
            title = str(payload.get('name') or '').strip() or (
                f'{name or "本地图表"} {time.strftime("%m-%d %H:%M")}')
            record = _prefs.save_template(title, items)
            self.push_log(f'已保存本地指标模板：{record["name"]}', 'success')
            self.push(_protocol.patch_toast(
                f'已保存模板：{record["name"]}', 'success'))
            self._on_templates({})
            return
        symbol = self._resolve_tab_symbol(
            str(payload.get('symbol') or '') or next(iter(self.tabs), ''))
        info = self.tabs.get(symbol) or {}
        cell = max(0, int(payload.get('cell') or 0))
        cells = (info.get('layout') or {}).get('cells') or []
        if cell > 0 and cell < len(cells) and isinstance(cells[cell], dict):
            # ★ 右键「保存当前指标模板」= 存**鼠标最后点击的那一格** ✓
            items = list(cells[cell].get('indicators') or [])
        else:
            items = list(info.get('indicators') or [])
        if not items:
            self.push(_protocol.patch_toast('当前图上还没有指标，无法保存模板',
                                            'warning'))
            return
        name = str(payload.get('name') or '').strip()
        if not name:
            timestamp = time.strftime('%m-%d %H:%M')
            name = f'{symbol} {timestamp}'
        record = _prefs.save_template(name, items)
        self.push_log(f'已保存指标模板：{record["name"]}', 'success')
        self.push(_protocol.patch_toast(f'已保存模板：{record["name"]}',
                                        'success'))
        self._on_templates({})


    def _on_apply_template(self, payload) -> None:
        from . import user_prefs as _prefs
        key = str(payload.get('key') or '')
        template = _prefs.find_template(key)
        if template is None:
            self.push(_protocol.patch_toast(f'没找到模板 {key}', 'warning'))
            return
        overrides = payload.get('params') or {}
        entries = []
        for item in template.get('items') or []:
            entry = {'key': item.get('key'),
                     'params': dict(item.get('params') or {})}
            extra = overrides.get(str(item.get('key')) or '')
            if isinstance(extra, dict):
                entry['params'].update(extra)
            entries.append(entry)
        if payload.get('local'):
            name = str(payload.get('symbol') or '')
            cell = max(0, int(payload.get('cell') or 0))
            if not name:
                return
            self._local_set_items(name, cell, entries,
                                  str(payload.get('page') or ''))
            self.push_log(f'应用本地指标模板：{template["name"]}'
                          f'（{len(entries)} 个指标）', 'info')
            self.push(_protocol.patch_toast(
                f'已应用模板：{template["name"]}', 'success'))
            self.push(self._local_indicator_payload(
                name, cell, page=str(payload.get('page') or '')))
            return
        symbol = self._resolve_tab_symbol(
            str(payload.get('symbol') or '') or next(iter(self.tabs), ''))
        info = dict(self.tabs.get(symbol) or {})
        cell = max(0, int(payload.get('cell') or 0))
        cells = [dict(item) for item in
                 ((info.get('layout') or {}).get('cells') or [])]
        names = [str(item or '') for item in
                 ((info.get('layout') or {}).get('symbols') or [])]
        if names and len(cells) < len(names):
            cells += [{'symbol': names[index], 'indicators': []}
                      for index in range(len(cells), len(names))]
        if cell >= len(cells):
            cell = 0
        # ★ 右键「我的模板」作用在**鼠标最后点击的那一格**（cell ✓）
        if cell == 0:
            info['indicators'] = entries
            if cells:
                cells[0] = dict(cells[0],
                                indicators=[dict(item) for item in entries])
                info['layout'] = dict(info.get('layout') or {}, cells=cells)
        else:
            cells[cell] = dict(cells[cell],
                               indicators=[dict(item) for item in entries])
            info['layout'] = dict(info.get('layout') or {}, cells=cells)
        self.tabs[symbol] = info
        self.push_log(f'应用指标模板：{template["name"]}'
                      f'（{len(entries)} 个指标）', 'info')
        self.push(_protocol.patch_toast(f'已应用模板：{template["name"]}',
                                        'success'))
        if cell == 0:
            self.push(self.indicator_payload(symbol))
        else:
            cell_symbol = str(cells[cell].get('symbol') or symbol)
            self.push(self._cell_indicator_payload(
                symbol, info, cell, cell_symbol, entries))


    def _on_delete_template(self, payload) -> None:
        from . import user_prefs as _prefs
        key = str(payload.get('key') or '')
        ok = _prefs.delete_template(key)
        self.push(_protocol.patch_toast('已删除模板' if ok else f'没找到模板 {key}',
                                        'success' if ok else 'warning'))
        self._on_templates({})

