# -*- coding: utf-8 -*-
"""指标和策略（TradingView）命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from . import protocol as _protocol
from .app_helpers import _is_stock
from .feeds import pick_feed

__all__ = ['TradingViewCommands']


class TradingViewCommands:
    COMMANDS = {
        'tv_list': '_on_tv_list',
        'tv_detail': '_on_tv_detail',
        'tv_snapshot': '_on_tv_snapshot',
        'tv_star': '_on_tv_star',
        'tv_comment': '_on_tv_comment',
        'tv_chart': '_on_tv_chart',
        'indicator_source': '_on_indicator_source',
        'tv_source': '_on_tv_source',
        'tv_script': '_on_tv_script',
        'tv_reload': '_on_tv_reload',
        'tv_card_reload': '_on_tv_card_reload',
        'tv_group_add': '_on_tv_group_add',
        'tv_group_remove': '_on_tv_group_remove',
        'tv_live': '_on_tv_live',
    }

    def _on_tv_list(self, payload=None) -> None:
        """卡片列表（关键词 / 收藏 tab / 分页 ✓）"""
        from . import tv_page as _tv
        data = _tv.list_payload(payload or {})
        data.update({'type': 'tv_list', 'id': self._tv_seq()})
        self.push(data)


    def _on_tv_detail(self, payload=None) -> None:
        """指标详情（简介 / 源码 / 参数 / 收藏 / 评论 ✓）"""
        from . import tv_page as _tv
        data = _tv.detail_payload(payload or {})
        data.update({'type': 'tv_detail',
                     'id': str((payload or {}).get('id') or '')})
        if not data.get('ok'):
            self.push_log(f'指标和策略：{data.get("reason")}', 'warning')
        self.push(data)


    def _on_tv_snapshot(self, payload=None) -> None:
        """按需生成 / 重新生成卡片缩略图 → data URI ✓"""
        from . import tv_page as _tv
        data = _tv.snapshot_payload(payload or {})
        data.update({'type': 'tv_snapshot',
                     'id': str((payload or {}).get('id') or '')})
        if not data.get('ok'):
            self.push_log('指标和策略：缩略图生成失败', 'warning')
        self.push(data)


    def _on_tv_star(self, payload=None) -> None:
        from . import tv_page as _tv
        data = _tv.star_payload(payload or {})
        data.update({'type': 'tv_star',
                     'id': str((payload or {}).get('id') or '')})
        self.push(data)


    def _on_tv_comment(self, payload=None) -> None:
        from . import tv_page as _tv
        data = _tv.comment_payload(payload or {})
        data.update({'type': 'tv_comment',
                     'id': str((payload or {}).get('id') or '')})
        if not data.get('ok'):
            self.push(_protocol.patch_toast(
                str(data.get('reason') or '评论失败'), 'warning'))
        self.push(data)


    def _on_tv_chart(self, payload=None) -> None:
        """详情页图表：浏览器走 `/tv_chart`，Qt（file://）走临时 HTML 文件 ✓"""
        from . import tv_page as _tv
        payload = payload or {}
        key = str(payload.get('key') or '')
        theme = str(payload.get('theme') or 'light')
        params = payload.get('params') or None
        symbol = str(payload.get('symbol') or '')
        url = ''
        try:
            if getattr(self, 'browser', False):
                from urllib.parse import quote
                url = (f'/tv_chart?key={quote(key)}'
                       f'&theme={quote(theme)}'
                       f'&symbol={quote(symbol)}'
                       + (f'&params={quote(json.dumps(params))}'
                          if params else '')
                       + f'&t={int(time.time() * 1000)}')
            else:
                url = _tv.chart_file(key, theme, params=params,
                                     symbol=symbol)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'指标和策略：图表生成失败 {error!r}', 'error')
        self.push({'type': 'tv_chart',
                   'id': str(payload.get('id') or ''),
                   'key': key, 'theme': theme, 'url': url})


    def _on_indicator_source(self, payload=None) -> None:
        """个人 / 内置指标源码：入口 + @tobtind + 被装饰函数一起只读显示 ✓"""
        payload = payload or {}
        key = str(payload.get('key') or payload.get('source') or '')
        page = str(payload.get('page') or '')
        if not key:
            return
        try:
            from . import source_trace
            data = source_trace.trace_indicator_source(key)
        except Exception as error:                           # noqa: BLE001
            data = {}
            self.push_log(f'追踪指标源码失败：{error!r}', 'warning')
        if not data or not str(data.get('source') or '').strip():
            self.push(_protocol.patch_toast(
                '这个指标没有可查看的源码文件', 'warning'))
            return
        self.push({'type': 'indicator_source', 'page': page,
                   'key': key, 'name': str(data.get('name') or key),
                   'path': str(data.get('path') or ''),
                   'source': str(data.get('source') or ''),
                   'sections': list(data.get('sections') or [])})


    def _on_tv_source(self, payload=None) -> None:
        """「指标和策略」页：把源码发给前端（只读代码视图 ✓）

        ★ 内容 = **编辑器中打开的那份代码**（`script_payload()` 生成的
        `# coding: utf-8` + `from minibt import *` + 对应类 + 必需 import）——
        以前用 `inspect.getsource(cls)` 只给「类本身的裸源码」，没有头部 /
        import，看起来和编辑器里的不是同一份 ✗（用户要求：直接从编辑器读 ✓）。

        `script_payload()` 是**幂等**的：文件已存在就直接读，不会覆盖用户
        改过的版本（和卡片「点开 → 编辑器里看到的内容」完全一致 ✓）。
        """
        from . import tv_page as _tv
        payload = payload or {}
        key = str(payload.get('key') or '')
        name = key.replace('tv:', '')
        source = ''
        path = ''
        if key.startswith('file:'):
            path = key[len('file:'):]
        try:
            # ★ `dry=True`：只看源码，**不**生成临时脚本 / 不写盘 ✓
            data = (_tv.script_payload({'path': path, 'dry': True}) if path
                    else _tv.script_payload({'key': key, 'dry': True}))
            if data.get('ok'):
                source = str(data.get('text') or '')
                name = str(data.get('name') or name)
                path = str(data.get('path') or path)
            else:
                self.push_log(
                    f'指标和策略：源码读取失败 {data.get("reason")}',
                    'warning')
                cls = _tv._lookup_class(key)
                if cls is not None:
                    source = _tv._source(cls)
                    name = getattr(cls, '__name__', name)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'指标和策略：源码读取失败 {error!r}', 'warning')
        self.push({'type': 'tv_source',
                   'page': str(payload.get('page') or ''),
                   'key': key, 'name': name, 'source': source,
                   'path': path})


    def _on_tv_script(self, payload=None) -> None:
        """「指标和策略」页：把指标源码写成**持久化**的 .py 并在编辑器里打开 ✓

        文件在 `~/.minibt/personal/indicators/<类名>.py`（minibt 默认的个人
        指标目录，已登记 → 指标菜单里也能直接用）；已存在就**直接加载**，
        不覆盖用户改过的版本 ✓
        """
        from . import tv_page as _tv
        payload = payload or {}
        data = _tv.script_payload(payload)
        if not data.get('ok'):
            self.push(_protocol.patch_toast(
                str(data.get('reason') or '生成指标脚本失败'), 'warning'))
            self.push_log(
                f'指标和策略：生成脚本失败 {data.get("reason")}', 'warning')
            return
        self.push({'type': 'editor_file', 'file': {
            'path': data['path'], 'name': data['name'], 'text': data['text'],
            'kind': data.get('kind') or 'indicator',
            # ★ 2026-11-22：**临时脚本**（不写个人目录）→ 前端「保存」显示为
            #   「另存」，保存时弹路径选择；保存后变普通文件 ✓
            'temp': bool(data.get('temp')),
            'suggested': str(data.get('suggested') or ''),
        }})
        # ★ 策略文件固定合约 → 告诉前端禁用本页商品搜索框（指标页为空 ✓）
        try:
            _page = str((payload or {}).get('page') or '')
            _path = str(data.get('source_path') or data.get('path')
                        or (payload or {}).get('path') or '')
            _kind = str(data.get('kind') or '')
            _pinned = (self.strategy_pinned_contracts(_path)
                       if _path and _kind == 'strategy' else [])
            if _page:
                self.push({'type': 'tv_pinned', 'page': _page,
                           'path': _path, 'pinned': _pinned})
        except Exception:                                    # noqa: BLE001
            ...
        if data.get('temp'):
            self.push_log(
                '指标和策略：已在编辑器中打开源码（**临时**，未写入个人目录；'
                '点「另存」才会保存）', 'info')
        else:
            action = '已生成' if data.get('created') else '已加载'
            self.push_log(f'指标和策略：{action}脚本 {data["path"]}', 'info')


    def _on_tv_reload(self, payload=None) -> None:
        """「重载图表」：重算当前页卡片的指标 / 策略 + 重新生成截图 ✓

        跑在后台线程（24 张卡片可能要十几秒，不能卡界面）：每完成一张就推一个
        `tv_snapshot`（卡片立刻换图），全部完成后推一次 `tv_list`（顺序 / 分页
        也刷新）✓
        """
        from . import tv_page as _tv
        payload = payload or {}
        theme = str(payload.get('theme') or 'light')
        query = {key: payload.get(key) for key in
                 ('query', 'group', 'star', 'page', 'size')}

        def worker() -> None:
            def progress(key: str, url: str) -> None:
                self.push({'type': 'tv_snapshot', 'id': '', 'ok': True,
                           'key': key, 'dataUrl': url,
                           'path': _tv.snapshot_path(key, theme)})
            self.push_log('指标和策略：正在重载图表（重算指标 / 策略 + 截图）…',
                          'info')
            result = _tv.reload_payload({**query, 'theme': theme},
                                        progress=progress)
            data = _tv.list_payload({**query, 'theme': theme})
            data.update({'type': 'tv_list', 'id': self._tv_seq()})
            self.push(data)
            failed = result.get('failed') or []
            message = (f'已重载 {result.get("done")} / {result.get("total")} '
                       '张卡片图表')
            if failed:
                message += f'（{len(failed)} 张失败）'
            self.push_log(message, 'success' if not failed else 'warning')
            self.push(_protocol.patch_toast(message, 'success'))

        threading.Thread(target=worker, name='tv-reload', daemon=True).start()


    def _on_tv_card_reload(self, payload=None) -> None:
        """卡片右键「重载图表」：**只重算这一张**（深浅两套封面都重生成 ✓）"""
        from . import tv_page as _tv
        payload = payload or {}
        key = str(payload.get('key') or '')
        theme = str(payload.get('theme') or 'light')
        if not key:
            return
        data = _tv.reload_card_payload({'key': key})
        if not data.get('ok'):
            self.push(_protocol.patch_toast('重载卡片图表失败', 'warning'))
            self.push_log(f'指标和策略：重载 {key} 的卡片图表失败', 'warning')
            return
        snapshot = _tv.snapshot_payload({'key': key, 'theme': theme})
        snapshot.update({'type': 'tv_snapshot', 'id': ''})
        self.push(snapshot)
        self.push({'type': 'tv_card_reload', 'ok': True, 'key': key})
        themes = '、'.join(data.get('themes') or [])
        name = key.replace('tv:', '').replace('file:', '')
        self.push_log(f'指标和策略：已重载 {name}（{themes}）的卡片图表',
                      'info')
        self.push(_protocol.patch_toast(
            f'已重载卡片图表：{os.path.basename(name)}', 'success'))


    def _on_tv_group_add(self, payload=None) -> None:
        """「指标和策略」→ 下拉框「添加指标和策略」→ 选文件夹 ✓

        选中的文件夹（含子文件夹里的 .py）会作为**分组**出现在下拉框里，
        下次打开 desk 仍然在（记在 `~/.minibt/desk/tv_groups.json`）✓
        """
        from . import tv_page as _tv
        payload = payload or {}
        path = str(payload.get('path') or '').strip()
        if not path:
            picker = getattr(self, 'choose_directory', None)
            if not callable(picker):
                self.push(_protocol.patch_toast('当前环境不能选择文件夹', 'warning'))
                return
            path = str(picker('选择指标 / 策略所在的文件夹') or '')
        if not path:
            self.push({'type': 'tv_group_add', 'ok': False, 'cancelled': True,
                       'groups': _tv.group_choices()})
            return
        data = _tv.add_group_payload({'path': path,
                                      'name': payload.get('name') or ''})
        data['type'] = 'tv_group_add'
        self.push(data)
        if data.get('ok'):
            self.push_log(
                f'指标和策略：已添加分组 {data.get("name")}'
                f'（{data.get("count")} 个文件）', 'info')
            self.push(_protocol.patch_toast(
                f'已添加分组：{data.get("name")}'
                f'（{data.get("count")} 个指标 / 策略）', 'success'))
        else:
            self.push(_protocol.patch_toast(
                str(data.get('reason') or '添加分组失败'), 'warning'))


    def _on_tv_group_remove(self, payload=None) -> None:
        """「指标和策略」→ 下拉框「删除指标和策略」→ 去掉这个分组 ✓"""
        from . import tv_page as _tv
        payload = payload or {}
        data = _tv.remove_group_payload({'path': payload.get('path') or ''})
        data['type'] = 'tv_group_remove'
        self.push(data)
        if data.get('ok'):
            self.push_log(
                f'指标和策略：已删除分组 {payload.get("path")}', 'info')


    def _on_tv_live(self, payload=None) -> None:
        """「指标和策略」页：连了行情 → 在线取这个合约的 K 线替换本页数据 ✓

        数据只缓存在内存里（`_tv_frames[页签]`），指标照旧按页重算；
        没连行情 / 取不到数据就弹提示，页面保持原来的本地数据 ✓
        """
        payload = payload or {}
        page = str(payload.get('page') or '')
        symbol = str(payload.get('symbol') or '')
        if not page or not symbol:
            return
        cycle = int(payload.get('cycle') or 60)
        # ★ 这一页挂了**固定合约**的策略 → 换商品直接拦下并提醒 ✓
        record = (getattr(self, '_local_strategies', {}) or {}).get(page) or {}
        if record.get('path') and self.block_switch_for_pinned_strategy(
                str(record.get('path') or ''), str(record.get('name') or ''),
                symbol):
            return
        feed = pick_feed(getattr(self, 'feeds', {}) or {}, symbol)
        available = bool(feed is not None and getattr(
            feed, 'available', lambda: False)())
        if not available:
            self.push(_protocol.patch_toast(
                '未连接股票 / 期货行情，无法在线加载数据', 'warning'))
            self.push_log('指标和策略：未连接行情，保持本地数据', 'warning')
            return
        try:
            frame = feed.klines(symbol, cycle, self.data_length())
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'在线取数失败：{error}', 'error'))
            return
        if frame is None or len(frame) == 0:
            self.push(_protocol.patch_toast(f'{symbol} 没有可用的 K 线', 'warning'))
            return
        frames = getattr(self, '_tv_frames', None)
        if frames is None:
            frames = self._tv_frames = {}
        frames[page] = frame
        bars = _protocol.bars_from_frame(frame)
        try:
            decimals = 2
            tick = 0.01
            if _is_stock(symbol):
                decimals, tick = 2, 0.01
        except Exception:                                        # noqa: BLE001
            decimals, tick = 2, 0.01
        self.push({'type': 'local_kline', 'page': page, 'name': symbol,
                   'symbol': symbol, 'duration': cycle,
                   'decimals': decimals, 'price_tick': tick,
                   'bars': bars, 'cell': 0, 'online': True})
        # 指标按新的在线数据重算（页里已加的指标全部重算 ✓）
        # ★ 指标是按**页 + 格**存的（`_local_state_key`）→ 换合约不会丢；
        #   这里显式再推一次全量，前端图例 / 删除菜单跟着换 ✓
        items = self._local_items(symbol, 0, page)
        out = self._local_indicator_payload(symbol, 0, page=page)
        out['page'] = page
        self.push(out)
        self.push_log(
            f'指标和策略：已切换到在线合约 {symbol}'
            f'（{len(bars)} 根 · {cycle}s · {len(items)} 个指标）', 'info')


    def tv_chart_html(self, key: str, theme: str = 'light',
                      params=None, symbol: str = '') -> str:
        """浏览器壳：`/tv_chart?key=&theme=&symbol=&params=` 用 ✓"""
        from . import tv_page as _tv
        return _tv.chart_html(key, theme, params=params, symbol=symbol)


    def _tv_seq(self) -> str:
        return f'tv_{int(time.time() * 1000)}'

