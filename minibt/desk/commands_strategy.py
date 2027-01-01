# -*- coding: utf-8 -*-
"""策略启动 / 管理 / 实盘控制命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from . import protocol as _protocol
from . import symbols as _symbols
from .app_helpers import _is_stock, _pick_strategy_class
from .feeds import pick_feed

__all__ = ['StrategyCommands']


def _tag_strategy_items(items, owner: str = ''):
    """给策略产出的线打上 owner/source，供左上角「策略」标签分组 ✓"""
    owner = str(owner or '')
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        if owner:
            row['strategyOwner'] = owner
            src = str(row.get('source') or '')
            if not src.startswith('editor:'):
                row['source'] = f'editor:{owner}'
        out.append(row)
    return out


def _tag_strategy_groups(groups, owner: str = ''):
    out = {}
    for key, group in dict(groups or {}).items():
        out[key] = _tag_strategy_items(group, owner)
    return out


class StrategyCommands:
    COMMANDS = {
        'strategy_check': '_on_strategy_check',
        'strategy_indicator_params': '_on_strategy_indicator_params',
        'strategy_start': '_on_strategy_start',
        'strategy_select': '_on_strategy_select',
        'strategy_cancel': '_on_strategy_cancel',
        'strategy_trial_run': '_on_strategy_trial_run',
        'strategy_chart_file': '_on_strategy_chart_file',
        'strategy_manage': '_on_strategy_manage',
        'strategy_manage_update': '_on_strategy_manage_update',
        'strategy_live_start': '_on_strategy_live_start',
        'strategy_live_stop': '_on_strategy_live_stop',
    }

    def _on_strategy_start(self, payload) -> None:
        from .strategy_lab import StrategyLab
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        if not session_id:
            self._strategy_seq += 1
            session_id = f'strategy_{self._strategy_seq}'
        lab = self._strategy_labs.get(session_id)
        if lab is None:
            lab = StrategyLab(self, session_id)
            self._strategy_labs[session_id] = lab
        lab.start(payload)


    def _on_strategy_select(self, payload) -> None:
        lab = self._strategy_labs.get(str((payload or {}).get('id') or ''))
        if lab is not None:
            lab.select(payload or {})


    def _on_strategy_cancel(self, payload) -> None:
        lab = self._strategy_labs.get(str((payload or {}).get('id') or ''))
        if lab is not None:
            lab.cancel()


    def _on_strategy_trial_run(self, payload) -> None:
        payload = payload or {}
        lab = self._strategy_labs.get(str(payload.get('id') or ''))
        if lab is None:
            return
        lab.start({'file': lab.file, 'mode': 'backtest',
                   'params': payload.get('params') or {},
                   'id': lab.id})


    def _on_strategy_chart_file(self, payload) -> None:
        """Qt/file:// 壳：生成真实 HTML 文件，返回 file URL 给 iframe ✓"""
        payload = payload or {}
        session_id = str(payload.get('id') or '')
        lab = self._strategy_labs.get(session_id)
        if lab is None:
            self.push({'type': 'strategy_error', 'id': session_id,
                       'message': '策略会话不存在'})
            return
        key = str(payload.get('key') or '')
        theme = str(payload.get('theme') or 'dark')
        try:
            url = lab.chart_file(key, theme)
        except Exception as error:                               # noqa: BLE001
            self.push({'type': 'strategy_error', 'id': session_id,
                       'message': f'{type(error).__name__}: {error}'})
            return
        self.push({'type': 'strategy_chart_file', 'id': session_id,
                   'key': key, 'url': url})


    def _on_strategy_manage(self, payload=None) -> None:
        """打开「策略管理」：列出所有图表的策略 + 两个运行开关 ✓

        `payload.open is False` 时只同步策略行（给右侧栏「对象 / 数据」页用），
        不要自动弹出策略管理窗口 ✓
        """
        from . import user_prefs as _prefs
        payload = payload if isinstance(payload, dict) else {}
        settings = _prefs.settings()
        self.push({
            'type': 'strategy_manage',
            'open': payload.get('open') is not False,
            'rows': self._strategy_manage_rows(),
            'next_on_new_bar': bool(
                settings.get('strategy_next_on_new_bar', True)),
            'run_next': bool(settings.get('strategy_run_next', True)),
        })

    def _push_strategy_manage_rows(self) -> None:
        """策略增删改后静默同步行（侧栏对象页 + 已打开的策略管理）✓"""
        try:
            self._on_strategy_manage({'open': False})
        except Exception:                                        # noqa: BLE001
            ...


    def _on_strategy_manage_update(self, payload) -> None:
        """策略管理 / 对象页里的操作：改开关 / 删除某个策略 ✓"""
        payload = payload or {}
        from . import user_prefs as _prefs
        action = str(payload.get('action') or 'settings')
        page = str(payload.get('page') or '')
        cell = max(0, int(payload.get('cell') or 0))
        # ★ 策略实盘的行：`live=True`（symbol 是策略名，`file` 才是钥匙）
        if payload.get('live'):
            self._on_strategy_live_manage(payload)
            self._on_strategy_manage({'open': False})
            return
        if action == 'toggle':
            if payload.get('overlay'):
                return               # 只读叠加没有 next 开关（前端也是禁用 ✓）
            key_name = str(payload.get('key') or '')
            if key_name not in ('next_on_new_bar', 'run_next'):
                self._on_strategy_manage({'open': False})
                return
            value = bool(payload.get('value'))
            if payload.get('local'):
                # ★ 本地策略：按 key（页签 id）/ page / symbol 找到记录 ✓
                strategies = getattr(self, '_local_strategies', {}) or {}
                row_key = str(payload.get('row_key') or '')
                symbol = str(payload.get('symbol') or '')
                rec_key = ''
                record = None
                for candidate in (row_key, page, symbol):
                    if candidate and candidate in strategies:
                        rec_key, record = candidate, strategies.get(candidate)
                        break
                if record is None:
                    for cand_key, cand in list(strategies.items()):
                        cand = cand or {}
                        if ((page and str(cand.get('page') or cand_key) == page)
                                or (symbol and symbol in (
                                    str(cand.get('symbol') or ''),
                                    str(cand.get('name') or ''),
                                    str(cand_key)))):
                            rec_key, record = str(cand_key), cand
                            break
                if record is not None:
                    conf = dict(record.get('strategy_config') or {})
                    conf[key_name] = value
                    record['strategy_config'] = conf
                    label = str(record.get('name') or '')
                    runner_rec = (getattr(self, '_local_runners', {}) or {}).get(label)
                    runner = (runner_rec or {}).get('runner') if isinstance(
                        runner_rec, dict) else None
                    if runner is not None:
                        runner.override = dict(conf)
                    self.push_log(
                        f'策略 {label or rec_key}：{key_name} = {value}', 'info')
            else:
                symbol = self._resolve_tab_symbol(
                    str(payload.get('symbol') or ''))
                info = (self._page_info(page, symbol) if page
                        else (self.tabs.get(symbol) or {}))
                if cell > 0:
                    layout = dict(info.get('layout') or {})
                    cells = layout.get('cells') or []
                    cell_info = None
                    if isinstance(cells, dict):
                        value_cell = cells.get(str(cell))
                        if value_cell is None:
                            value_cell = cells.get(cell)
                        cell_info = value_cell if isinstance(value_cell, dict) else None
                    elif isinstance(cells, list) and cell < len(cells):
                        value_cell = cells[cell]
                        cell_info = value_cell if isinstance(value_cell, dict) else None
                    if isinstance(cell_info, dict):
                        conf = dict(cell_info.get('strategy_config') or {})
                        conf[key_name] = value
                        cell_info['strategy_config'] = conf
                        layout['cells'] = cells
                        info['layout'] = layout
                        runner = cell_info.get('strategy_runner')
                        if runner is not None:
                            try:
                                runner.override = dict(conf)
                            except Exception:                    # noqa: BLE001
                                ...
                        self.push_log(
                            f'策略 {cell_info.get("strategy") or symbol}：'
                            f'{key_name} = {value}', 'info')
                else:
                    conf = dict(info.get('strategy_config') or {})
                    conf[key_name] = value
                    info['strategy_config'] = conf
                    runner = info.get('strategy_runner')
                    if runner is not None:
                        try:
                            runner.override = dict(conf)
                        except Exception:                        # noqa: BLE001
                            ...
                    if page and page != f'chart:{symbol}':
                        # PageInfo 直接写本页字典即可（`_page_info` 已返回本页）
                        pass
                    self.push_log(
                        f'策略 {((info.get("strategy") or {}).get("name") or symbol)}：'
                        f'{key_name} = {value}', 'info')
        elif action == 'delete':
            symbol = self._resolve_tab_symbol(
                str(payload.get('symbol') or ''))
            if payload.get('local'):
                if payload.get('overlay'):
                    # 只读叠加：按名字删（同名叠加在所有页一起清 ✓）
                    self._remove_local_overlay(str(
                        payload.get('key') or payload.get('row_key') or ''))
                else:
                    # ★ 用行上的 `key`（页签 id / CSV 名）删；没有就退回 symbol ✓
                    self._remove_local_strategy(str(
                        payload.get('key') or payload.get('row_key')
                        or symbol))
            elif payload.get('overlay'):
                self._remove_realtime_overlay(
                    str(payload.get('key') or payload.get('row_key') or ''),
                    page)
            else:
                self._remove_strategy_of(symbol, page=page)
        else:
            for key, name in (('next_on_new_bar', 'strategy_next_on_new_bar'),
                              ('run_next', 'strategy_run_next')):
                if key in payload:
                    _prefs.set_setting(name, bool(payload.get(key)))
            self.push_log('策略运行设置已更新', 'success')
        self._on_strategy_manage({'open': False})


    def _on_strategy_live_start(self, payload) -> None:
        """策略实盘 / 模拟盘：常驻运行（`Bt(live=True)`）✓

        ★ 支持**多个策略同时跑**：一个文件一个子进程（`_strategy_lives`）。
        同一文件重复启动 = 提示已在运行（不会起第二个进程 ✓）。
        """
        payload = payload or {}
        path = str(payload.get('file') or payload.get('path') or '')
        if not path or not os.path.isfile(path):
            self.push_log('策略实盘：文件不存在', 'warning')
            self._push_strategy_live('策略文件不存在')
            return
        # ★ 全局交易开关必须也拦策略实盘（以前只拦手动下单 ✗）
        if not bool(getattr(self, 'trading', False)):
            self.push_log('策略实盘：当前禁止交易（allow_trading=False / '
                          '未连接交易接口）', 'warning')
            self._push_strategy_live('当前禁止交易')
            return
        # ★ 二次确认：前端会弹窗；HTTP 直连也必须带 confirm ✓
        if not bool(payload.get('confirm')):
            self.push_log('策略实盘：未确认，已取消启动', 'warning')
            self._push_strategy_live('未确认启动')
            return
        from . import live_control
        from .strategy_live import StrategyLive
        key = live_control.normalize(path)
        lives = self._live_map()
        known = lives.get(key)
        # ★ 异步 stop 期间旧进程还没完全退出 → 不允许立即再起一个（双进程下单 ✗）
        try:
            stopping = self._live_stopping().get(key)
        except Exception:                                    # noqa: BLE001
            stopping = None
        if stopping is not None and (getattr(stopping, 'stopping', False)
                                     or getattr(stopping, 'running', False)):
            self.push_log(
                f'策略实盘：{os.path.basename(path)} 正在停止，请稍后重新启动',
                'warning')
            self._push_strategy_live('策略正在停止，请稍候再启动')
            return
        if known is not None and getattr(known, 'running', False):
            self.push_log(
                f'策略实盘：{os.path.basename(path)} 已在运行', 'warning')
            self._push_strategy_live()
            return
        if known is not None and getattr(known, 'stopping', False):
            self.push_log(
                f'策略实盘：{os.path.basename(path)} 正在停止，请稍后重新启动',
                'warning')
            self._push_strategy_live('策略正在停止，请稍候再启动')
            return
        # 崩了是否自动重启（默认不重启；可在 payload / 设置里打开 ✓）
        try:
            from . import user_prefs as _prefs
            settings = _prefs.settings()
            default_retry = bool(settings.get('strategy_live_retry'))
        except Exception:                                    # noqa: BLE001
            settings = {}
            default_retry = False
        config = {
            'next_on_new_bar': bool(settings.get('strategy_next_on_new_bar',
                                                 True)),
            'run_next': bool(settings.get('strategy_run_next', True)),
        }
        for name in ('next_on_new_bar', 'run_next'):
            if name in payload:
                config[name] = bool(payload.get(name))
        live = StrategyLive(self, path, payload.get('params') or {},
                            config=config)
        live.retry = bool(payload.get('retry', default_retry))
        live.on_change = lambda live_obj=live: self._strategy_live_changed(
            live_obj)
        lives[key] = live
        self._strategy_live = live        # 兼容旧入口（最近一次启动的那个）
        status = live.start()
        self._notify_strategy('start', live, status)
        if not status.get('running'):
            # 启动失败（缺账号 / 禁止交易…）：不留在列表里 ✓
            lives.pop(key, None)
            self._strategy_live = (next(iter(lives.values()), None)
                                   if lives else None)
            self._push_strategy_live(str(status.get('error') or ''))
            return
        self._push_strategy_live()


    def _live_stopping(self) -> dict:
        """正在异步停止的实盘实例（防重复启动；停干净后自动清理）✓"""
        store = getattr(self, '_strategy_live_stopping', None)
        if not isinstance(store, dict):
            store = self._strategy_live_stopping = {}
        for key, item in list(store.items()):
            if not getattr(item, 'stopping', False) and not getattr(
                    item, 'running', False):
                store.pop(key, None)
        return store

    def _track_live_stopping(self, key: str, live) -> None:
        try:
            if key and (getattr(live, 'stopping', False)
                        or getattr(live, 'running', False)):
                self._live_stopping()[key] = live
        except Exception:                                    # noqa: BLE001
            ...

    @staticmethod
    def _stop_live_instance(live, *, wait: bool = False) -> None:
        """兼容真实 StrategyLive（stop_wait）与测试 FakeLive（stop()）✓"""
        if wait:
            stopper = getattr(live, 'stop_wait', None)
            if callable(stopper):
                stopper()
                return
        live.stop()

    def _strategy_live_changed(self, live=None) -> None:
        """子进程状态变化（可能来自后台线程）→ 主线程发件箱推状态 ✓"""
        try:
            self._live_stopping()
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self._push_strategy_live()
        except Exception:                                    # noqa: BLE001
            ...
        if live is None:
            return
        try:
            flag = getattr(live, 'stop_flag', None)
            if bool(getattr(flag, 'is_set', lambda: False)()):
                return                       # 正常停止（error 可能是停止过程噪音）✓
            error = str(getattr(live, 'error', '') or '')
            if (not error or bool(getattr(live, 'running', False))
                    or getattr(live, '_notified_error', '') == error):
                return
            setattr(live, '_notified_error', error)
            label = os.path.basename(str(getattr(live, 'file', '') or ''))
            self.push_log(
                f'策略实盘异常{"（" + label + "）" if label else ""}：{error}',
                'error')
            self.push_alert(
                '策略实盘异常',
                error,
                detail=(f'{label} 的后台子进程已退出；'
                        '查看「运行日志」确认原因，修好后重新启动实盘。'),
                level='error')
        except Exception:                                    # noqa: BLE001
            ...

    def _on_strategy_live_stop(self, payload=None) -> None:
        """停止策略实盘：带 `file` = 只停那一个；不带 = **停止并删除全部** ✓

        普通停止是**非阻塞**的（主线程只 terminate，后台线程收尾）；
        `silent=True`（关程序）走 `stop_wait()` 确保子进程真的结束 ✓
        """
        payload = payload or {}
        from . import live_control
        file = str(payload.get('file') or payload.get('path') or '')
        key = live_control.normalize(file) if file else ''
        lives = self._live_map()
        targets = [key] if key and key in lives else list(lives)
        # 兼容旧入口：`_strategy_live` 上挂的实例（老代码 / 测试）也要停 ✓
        legacy = getattr(self, '_strategy_live', None)
        if (legacy is not None
                and all(legacy is not item for item in lives.values())):
            try:
                self._stop_live_instance(
                    legacy, wait=bool(payload.get('wait')))
            except Exception:                                # noqa: BLE001
                ...
            self._strategy_live = None
        if not targets:
            self._push_strategy_live()
            return
        silent = bool(payload.get('silent'))
        wait = bool(silent or payload.get('wait'))
        for name in targets:
            live = lives.pop(name, None)
            if live is not None:
                try:
                    self._stop_live_instance(live, wait=wait)
                    if not wait:
                        self._track_live_stopping(name, live)
                    if not silent:
                        self._notify_strategy('stop', live, {'name': name})
                except Exception as error:                   # noqa: BLE001
                    self.push_log(f'停止策略实盘失败：{error!r}', 'warning')
            try:
                live_control.clear(name)
            except Exception:                                # noqa: BLE001
                ...
        self._strategy_live = (next(iter(lives.values()), None)
                               if lives else None)
        self.push_log(f'已停止 {len(targets)} 个策略实盘', 'success')
        self._push_strategy_live()

    def _on_strategy_indicator_params(self, payload) -> None:
        """回测图图例齿轮 → 指标参数（重算 + 刷新图表 ✓）"""
        lab = self._strategy_labs.get(str((payload or {}).get('id') or ''))
        if lab is not None:
            lab.indicator_params(payload or {})


    def _on_strategy_check(self, payload) -> None:
        """回测 / 参数优化前的**体检**（语法 / 是否有 Strategy / 有没有 op_config）✓

        前端点「策略回测 / 参数优化」先发这个命令；通过才真的开策略 Tab，
        否则只在顶部中间弹一条提示（不再白开一个空 Tab ✗）。
        """
        from . import personal as _pi
        payload = payload or {}
        path = str(payload.get('path') or '')
        mode = 'optimize' if str(payload.get(
            'mode')) == 'optimize' else 'backtest'
        result = _pi.check_strategy_file(path)
        ok = bool(result.get('ok'))
        reason = str(result.get('reason') or '')
        # strategy / indicator
        kind = str(result.get('mode') or 'strategy')
        if ok and mode == 'optimize' and not result.get('has_op_config'):
            if kind == 'indicator':
                # 指标信号：没写 op_config 时后端会**按 params 自动生成网格** ✓
                ...
            else:
                ok = False
                reason = ('这个策略没有 `op_config`，无法做参数优化 → '
                          '在策略类里加一行 `op_config = dict(...)` 再试')
        if not ok:
            self.push_log(f'[体检] {path}: {reason}', 'warning')
            # ★ 不能只有顶部 toast（一闪就没了，用户说"没有弹窗信息提醒"✗）
            title = ('参数优化前体检没通过' if mode == 'optimize'
                     else '回测前体检没通过')
            self.push_alert(title, reason,
                            detail=f'{os.path.basename(path)}  ·  {mode}')
        self.push({
            'type': 'strategy_check', 'id': str(payload.get('id') or ''),
            'path': path, 'mode': mode, 'ok': ok, 'reason': reason,
            'strategies': result.get('strategies') or [],
            'has_op_config': bool(result.get('has_op_config')),
            'kind': kind,                     # strategy / indicator ✓
        })

    def _reuse_realtime_strategy_prepared(self, symbol: str, info: dict,
                                          cycle: int, page: str = ''):
        """参数修改（`_params_update`）时复用当前策略的合约 K 线 ✓

        参数修改只影响策略 `params`，不需要重新走完整 plan / 布局 / 合约解析 /
        推送 K 线。直接用现有 runner 声明的合约重新取当前帧（含最新 K 线），
        失败返回 None → 调用方回退完整 `_prepare_realtime_strategy()`。
        """
        info = info or {}
        runner = info.get('strategy_runner')
        if runner is None or not getattr(runner, 'strategy', None):
            return None
        try:
            frame = self._strategy_frame(symbol, info, cycle)
        except Exception:                                        # noqa: BLE001
            frame = None
        if frame is None:
            return None
        try:
            symbols = [str(name) for name in (runner.update_symbols() or [])]
        except Exception:                                        # noqa: BLE001
            symbols = []
        symbols = [name for name in symbols if name]
        if not symbols:
            symbols = [symbol]
        # 主合约保持当前 symbol 对应的真实名字优先
        frames: list = []
        if symbols[0] == symbol:
            frames.append((symbol, frame))
        for name in symbols:
            if name == symbol and frames:
                continue
            try:
                item = self._strategy_frame(name, info, cycle)
            except Exception:                                    # noqa: BLE001
                item = None
            if item is None:
                if name == symbol:
                    item = frame
                else:
                    return None
            frames.append((name, item))
        if not frames:
            return None
        contracts = [str(item) for item in
                     (info.get('strategy_contracts') or [])] or [
                         name for name, _frame in frames]
        return {
            'ok': True, 'frame': frames[0][1], 'frames': frames,
            'symbol': str(frames[0][0] or symbol),
            'contracts': contracts, 'cells': [],
        }

    def _prepare_realtime_strategy(self, symbol: str, info: dict,
                                   path: str, cls, cycle: int,
                                   page: str = '') -> dict:
        """实时图表：按策略需要**自动选布局 + 选合约 + 载入 K 线** ✓

        返回 ``{ok, frame, frames, symbol, error, detail}``，真正运行策略仍由
        调用方做（这里只准备数据 / 界面）。
        """
        from .strategy_plan import analyze as _analyze
        plan = _analyze(path)
        contracts = [str(item) for item in (plan.get('contracts') or [])
                     if str(item)]
        # ★ 一个文件里多个策略（08_live_multi）时，plan 会把整个文件的合约
        #   都算进来；优先用**当前策略类 params 里的 symbol/leg_* ✓**
        explicit: list[str] = []
        try:
            params = getattr(cls, 'params', None) or {}
            for key in ('symbol', 'contract', 'code', 'instrument',
                        'instrument_id', 'leg_a', 'leg_b'):
                try:
                    value = (params.get(key) if hasattr(params, 'get')
                             else getattr(params, key, None))
                except Exception:                            # noqa: BLE001
                    value = None
                if isinstance(value, str) and value and value not in explicit:
                    explicit.append(value)
        except Exception:                                    # noqa: BLE001
            explicit = []
        if explicit:
            contracts = explicit
        if not contracts:
            # test_3 这种 `klines1/2`：没有明确合约名 → 用现有布局 / tab ✓
            frames = self._strategy_frames_for_chart(symbol, info, cls, path)
            need = max(1, int(plan.get('klines') or 1))
            try:
                from .strategy_runner import _same_contract
                distinct: list[str] = []
                for name, _frame in frames:
                    if not any(_same_contract(str(name), item)
                               for item in distinct):
                        distinct.append(str(name))
            except Exception:                                # noqa: BLE001
                distinct = [str(name) for name, _frame in frames]
            if len(distinct) < need:
                return {'ok': False, 'retry': not frames,
                        'error': f'策略使用 klines1..klines{need} 写法（没有 '
                                 'get_kline 合约名）→ 必须先在图表里选好布局并'
                                 f'加载 {need} 个不同合约，再加策略；当前只有 '
                                 f'{len(distinct)} 个不同合约。'}
            return {'ok': True, 'frame': frames[0][1], 'frames': frames,
                    'symbol': str(frames[0][0] or symbol), 'contracts': [
                        str(name) for name, _frame in frames]}
        if len(contracts) > 4:
            return {'ok': False,
                    'error': f'策略需要 {len(contracts)} 个合约；自动布局'
                             '目前最多支持 4 个，请先手动打开对应图表。'}
        resolved = [self._resolve_realtime_contract(item, info)
                    for item in contracts]
        bad = self._validate_realtime_contracts(resolved)
        if bad:
            detail = chr(10).join(
                f'{item["symbol"]}：{item["reason"]}' for item in bad)
            return {'ok': False, 'error': '策略里的合约在天勤报价中找不到',
                    'detail': detail}
        # ★ 布局决策：策略合约数 **≤ 现有格数 → 保持当前布局**（多余格不关 ✓，
        #   用户可以继续在那些格看别的合约）；> 现有格数 才自动加格。
        layout_now = dict(info.get('layout') or {})
        current_symbols = [str(item or '') for item in
                           (layout_now.get('symbols') or [])]
        current_cells = [dict(item) if isinstance(item, dict) else {}
                         for item in (layout_now.get('cells') or [])]
        placements: list[tuple] = []          # (格号, 合约)
        push_layout = False
        if current_symbols and len(resolved) <= len(current_symbols):
            from .strategy_runner import _same_contract as _same
            symbols = list(current_symbols)
            used = set()
            for name in resolved:
                index = None
                for i, existing in enumerate(symbols):
                    if i in used:
                        continue
                    try:
                        hit = bool(existing) and _same(existing, name)
                    except Exception:                        # noqa: BLE001
                        hit = existing == name
                    if hit:
                        index = i
                        break
                if index is None:
                    for i in range(len(symbols)):
                        if i not in used:
                            index = i
                            break
                used.add(index)
                if symbols[index] != name:
                    symbols[index] = name
                    push_layout = True
                placements.append((index, name))
            if push_layout:
                for index, name in placements:
                    while len(current_cells) <= index:
                        current_cells.append({'symbol': '', 'indicators': []})
                    base = dict(current_cells[index])
                    base['symbol'] = name
                    base['indicators'] = []       # 换合约 → 清旧指标 ✓
                    current_cells[index] = base
                info['layout'] = {
                    'cols': max(1, int(layout_now.get('cols') or 1)),
                    'rows': max(1, int(layout_now.get('rows') or 1)),
                    'symbols': symbols, 'cells': current_cells,
                    'key': str(layout_now.get('key') or ''),
                }
                first = current_cells[0] if current_cells else {}
                info['indicators'] = list(first.get('indicators') or [])
                self.push({**self._page_tag(page),
                           'type': 'layout', 'symbol': symbol,
                           'count': len(symbols),
                           'key': str(layout_now.get('key') or ''),
                           'cols': max(1, int(layout_now.get('cols') or 1)),
                           'rows': max(1, int(layout_now.get('rows') or 1)),
                           'symbols': symbols})
        else:
            # ★ 策略声明了 `desk_layout`（且格数对得上）→ 用它摆图 ✓
            override = self._layout_override(cls, len(resolved))
            if override is not None:
                key, cols, rows = override
                self.push_log(f'策略指定布局 {key}（{cols}×{rows}，'
                              f'{len(resolved)} 个合约）', 'info')
            else:
                key, cols, rows = self._layout_for_count(len(resolved))
            if current_symbols != list(resolved):
                cells = []
                for index, name in enumerate(resolved):
                    base = (dict(current_cells[index])
                            if index < len(current_cells) else {})
                    base['symbol'] = name
                    base['indicators'] = []   # 新合约 → 清掉旧指标 ✓
                    cells.append(base)
                info['layout'] = {'cols': cols, 'rows': rows,
                                  'symbols': list(resolved), 'cells': cells,
                                  'key': key}
                info['indicators'] = []
                push_layout = True
                # ① 切布局（前端 applyLayout 选左/右两张之类 ✓）
                self.push({**self._page_tag(page),
                           'type': 'layout', 'symbol': symbol,
                           'count': len(resolved), 'key': key,
                           'cols': cols, 'rows': rows,
                           'symbols': list(resolved)})
            placements = list(enumerate(resolved))

        # 先取全部 K 线（取不到就不要改布局，避免只改一半 ✗）
        frames: list[Any] = []
        for _index, name in placements:
            frame = self._strategy_frame(name, info, cycle)
            if frame is None:
                return {'ok': False, 'retry': True,
                        'error': f'取不到合约 {name} 的 K 线（检查行情连接）'}
            frames.append((name, frame))
        info.pop('_strat_frame_cache', None)
        info['_strat_stamp'] = None
        # ② 每格自己的 K 线（`patch.symbol` 用**主 tab**，`cell` 定格子 ✓）
        for (index, name), (_label, frame) in zip(placements, frames):
            bars = _protocol.bars_from_frame(frame)
            if not bars:
                continue
            payload = _protocol.patch_kline(symbol, bars, True)
            payload['cell'] = index
            self.push({**payload, **self._page_tag(page)})
            # ★ 策略初始化时已有持仓 → 立刻把持仓线推上去（不等下一拍）✓
            try:
                feed = pick_feed(self.feeds, name) or self.current_feed()
                position = self.position_payload(name, feed)
                position['symbol'] = symbol
                position['cell'] = index
                self.push({**position, **self._page_tag(page)})
            except Exception:                                # noqa: BLE001
                ...
        self.last_symbol = resolved[0]
        self.push_log(
            f'策略需要 {len(resolved)} 个合约 → '
            + ('布局已匹配，直接加载合约：' if not push_layout
               else '在当前布局里加载合约：') + '、'.join(resolved), 'success')
        return {'ok': True, 'frame': frames[0][1], 'frames': frames,
                'symbol': resolved[0], 'contracts': resolved,
                'cells': [index for index, _name in placements]}


    def _apply_realtime_strategy_result(self, item: dict) -> None:
        """应用后台策略结果：重试 / 报错弹窗 / 成功上图 ✓（主线程）"""
        from . import strategy_overlay as _overlay
        symbol_of = str(item.get('symbol') or '')
        path = str(item.get('path') or '')
        cls = item.get('cls')
        prepared = dict(item.get('prepared') or {})
        result = dict(item.get('result') or {})
        live = bool(item.get('live'))
        payload = dict(item.get('payload') or {})
        params_override = (payload.get('strategy_params')
                           if isinstance(payload.get('strategy_params'), dict)
                           else None)
        page = str(payload.get('page') or '')
        info = (self._page_info(page, symbol_of) if page
                else self.tabs.setdefault(symbol_of, {}))
        # ★ 第 81 轮：结果对应某一轮 `_strat_job`；期间删除 / 替换策略 / 切页
        #   后 job 已递增，迟到的旧结果直接丢弃，不能把旧策略挂回来 ✓
        job = int(item.get('job') or 0)
        if job and int(info.get('_strat_job') or 0) != job:
            return
        cost = float(item.get('cost') or 0.0)
        if cost >= 1.0:
            self.push_log(f'[性能] 策略计算 {cost:.2f}s', 'info')
        if not result.get('ok') and '没有产生可画的指标线' in str(result.get('error') or ''):
            self.push_log('策略首次计算没有产出，自动重试一次…', 'warning')
            try:
                result = _overlay.run_overlay(
                    prepared.get('frame'), cls,
                    str(prepared.get('symbol') or symbol_of), 60,
                    live=live, api=None, account=None,
                    frames=prepared.get('frames') or None,
                    fetch_frame=None, params=params_override)
            except Exception as error:                           # noqa: BLE001
                result = {'ok': False, 'items': [],
                          'error': f'{type(error).__name__}: {error}'}
        if not result.get('ok'):
            raw_error = str(result.get('error') or '')
            attempts = int(payload.get('_retry') or 0)
            frames_for_check = prepared.get('frames') or []
            too_short = any(
                (len(entry[1]) < 60 or _protocol.valid_bars(entry[1]) < 60)
                for entry in frames_for_check
                if isinstance(entry, tuple) and len(entry) > 1)
            # ★ 首次加载时 K 线还在路上：策略里 `get_kline(合约)` 可能拿到
            #   None（`策略缺少K线数据（数据不够）`）→ 2 秒后**整条重来**
            #   （重新取数 + 重算，不是拿旧帧重跑）✓
            #   用户 2026-11-20 实测：第一次点"加到图表"必报这个，第二次就好 ✗
            lane_missing = ('NoneType' in raw_error) or ('None' in raw_error
                                                         and 'K 线' in raw_error)
            # ★ 「没有产出」只在 K 线不够时重试：纯交易策略本来就没有画线，
            #   重跑也只是白等（用户 2026-11-26 ✗）
            if (attempts < 2 and raw_error
                    and (lane_missing
                         or ('没有产生可画的指标线' in raw_error
                             and too_short))):
                retry_payload = dict(payload or {})
                retry_payload['_retry'] = attempts + 1
                if page:
                    retry_payload['page'] = page
                retry_job = job if job else int(info.get('_strat_job') or 0)
                retry_payload['_retry_job'] = retry_job
                self._strategy_retries.append({
                    'at': time.monotonic() + 2.0,
                    'payload': retry_payload,
                    'guard_info': info,
                    'guard_job': retry_job,
                })
                reason = ('K 线还没到齐' if lane_missing
                          else '首次计算没有产出')
                self.push_log(
                    f'策略 {getattr(cls, "__name__", "")} 的{reason}，'
                    f'2 秒后自动重试（第 {attempts + 1}/2 次）…', 'info')
                return
            message = f'策略 {getattr(cls, "__name__", "")} 加到图表失败：{raw_error}'
            self.push_log(message, 'error')
            none_type = ('NoneType' in raw_error and 'attribute' in raw_error)
            if none_type:
                self.push_alert(
                    '策略缺少K线数据（数据不够）',
                    '策略初始化失败：某组 K 线是 None'
                    '（`klines1..klinesN` 或用 `get_kline(合约)` 取到的那组）',
                    detail=(
                        '① 策略里写的合约（`get_kline("SHFE.ag2612")` / '
                        '`params.symbol`）要在当前图表能加载：实时图表需连上'
                        '行情且合约可交易，本地图表需加载对应 CSV；' + chr(10) +
                        '② 用 `klines1..klinesN` 写法的，先用「布局」打开'
                        '足够的格子并各加载一个合约；' + chr(10) +
                        '③ 用不到的 `klinesN` 删掉即可。'),
                    level='error')
            else:
                self.push_alert('策略加到图表失败', raw_error,
                                detail=os.path.basename(path),
                                level='error')
            return
        # ★ 策略只保留 1 个（换策略 = 替换），指标**不动** ✓
        strat_name = str(result.get('name')
                         or getattr(cls, '__name__', '策略'))
        strat_items = _tag_strategy_items(result.get('items'), strat_name)
        strat_groups = _tag_strategy_groups(result.get('groups'), strat_name)
        strat_params = (result.get('params')
                        or params_override
                        or _overlay.strategy_params_dict(None, cls))
        strat_meta = (result.get('paramMeta')
                      or _overlay.strategy_param_meta(cls, strat_params))
        # ★ 第 80 轮：替换策略前清掉旧策略本拍还没推出去的延迟补丁 ✓
        self._clear_pending_strategy_pushes(info)
        info['strategy_items'] = strat_items
        old_runner = info.get('strategy_runner')
        new_runner = result.get('runner')
        if (old_runner is not None and old_runner is not new_runner
                and callable(getattr(old_runner, 'dispose', None))):
            try:
                old_runner.dispose()
            except Exception:                                    # noqa: BLE001
                ...
        info['strategy'] = {'name': strat_name, 'path': path,
                            'params': dict(strat_params or {}),
                            'paramMeta': dict(strat_meta or {})}
        info['strategy_runner'] = new_runner
        info['_strat_live_gen'] = int(info.get('_strat_live_gen') or 0) + 1
        info.pop('_strat_live_seq', None)
        info['strategy_groups'] = strat_groups
        info['strategy_contracts'] = [
            str(entry) for entry in (prepared.get('contracts') or [])]
        info.pop('_strat_bar', None)
        info.pop('_strat_idle', None)
        contracts_text = '、'.join(
            str(entry) for entry in (prepared.get('contracts') or []))
        self.push_log(
            f'已把策略 {info["strategy"]["name"]} 加到图表 {symbol_of}'
            f'（{"天勤实盘/模拟" if live else "本地/回测"}）：'
            f'{len(result["items"])} 条线'
            + (f'；合约：{contracts_text}' if contracts_text else ''),
            'success')
        self.push(_protocol.patch_toast(
            f'已加策略：{info["strategy"]["name"]}', 'success'))
        # ★ 必须作废指标缓存：否则下一拍 `_refresh_indicators` 认为
        #   "同一根 K 线 + 同一个 close" → 直接 return，**新加的副图指标
        #   永远不推**（用户实测：第一次加载策略少一个副图 ✗）
        info.pop('_ind_cache', None)
        self.push(self.indicator_payload(symbol_of, page=page))
        # ★ 多布局：格 2..N 的策略线也要**立刻**推，不能等下一拍
        #   （以前只推主格 → 第一次加载只有主格有策略线 ✗）
        self._push_cell_indicators(symbol_of, info, page=page)
        # 策略增删 → 同步策略行（策略管理 / 侧栏对象 / 页签）✓
        self._push_strategy_manage_rows()

    def _realtime_strategy_rows_for_page(self, page: str, symbol: str,
                                         info: dict) -> list[dict]:
        """单页（含多布局每格）的实时策略行；带 `page` 便于侧栏按页过滤 ✓"""
        info = info or {}
        page = str(page or '')
        symbol = str(symbol or '')
        rows: list[dict] = []
        items = list(info.get('strategy_items') or [])
        name = str((info.get('strategy') or {}).get('name') or '')
        if items or name:
            conf = dict(info.get('strategy_config') or {})
            rows.append({
                'symbol': symbol,
                'cell': 0,
                'page': page,
                'name': name or '策略',
                'path': str((info.get('strategy') or {}).get('path') or ''),
                'lines': len(items),
                'next_on_new_bar': conf.get('next_on_new_bar', True) is not False,
                'run_next': conf.get('run_next', True) is not False,
            })
        # 多布局：每格可能有自己的策略（`layout.cells` 是 **list**：
        # `[{'symbol':…, 'indicators':…}]`；旧代码当 dict 用 → 报
        # `'list' object has no attribute 'get'` ✗）
        layout = dict(info.get('layout') or {})
        cells = layout.get('cells') or []

        def _cell_of(index: int) -> dict:
            if isinstance(cells, dict):                                         # noqa: B023
                value = (cells.get(str(index)) if str(index) in cells           # noqa: B023
                         else cells.get(index))                                 # noqa: B023
                return value if isinstance(value, dict) else {}
            if isinstance(cells, list) and index < len(cells):                  # noqa: B023
                value = cells[index]                                            # noqa: B023
                return value if isinstance(value, dict) else {}
            return {}

        for index, cell_symbol in enumerate(layout.get('symbols') or []):
            cell_info = _cell_of(index)
            cell_items = list(cell_info.get('strategy_items') or [])
            cell_name = str((cell_info.get('strategy') or {}).get('name')
                            or '')
            if not cell_items and not cell_name:
                continue
            cconf = dict(cell_info.get('strategy_config') or {})
            rows.append({
                'symbol': str(cell_symbol or symbol),
                'cell': int(index),
                'page': page,
                'name': cell_name or '策略',
                'path': str((cell_info.get('strategy') or {})
                            .get('path') or ''),
                'lines': len(cell_items),
                'next_on_new_bar': cconf.get(
                    'next_on_new_bar', True) is not False,
                'run_next': cconf.get('run_next', True) is not False,
            })
        return rows

    def _strategy_manage_rows(self) -> list[dict]:
        """所有图表（含多布局每格）上的策略 → 「策略管理」弹窗 / 侧栏对象行 ✓"""
        rows: list[dict] = []
        for symbol, info in list((self.tabs or {}).items()):
            rows.extend(self._realtime_strategy_rows_for_page(
                f'chart:{symbol}', str(symbol), info or {}))
        # ★ 同合约开多页（`chart:X~2`）的页级策略存在 `_page_infos` 里：
        #   以前只遍历 `self.tabs` → 第二页的策略在策略管理 / 侧栏里看不到 ✗
        canonical_pages = {f'chart:{key}' for key in (self.tabs or {})}
        for page, info in list((getattr(self, '_page_infos', {}) or {}).items()):
            page = str(page)
            if page in canonical_pages:
                continue
            info = info or {}
            symbol = str(info.get('symbol') or self._page_symbol(page) or '')
            rows.extend(self._realtime_strategy_rows_for_page(
                page, symbol, info))
        # 本地图表上的策略（`_local_strategies`）
        for key, record in list(
                getattr(self, '_local_strategies', {}).items()):
            record = record or {}
            groups = record.get('groups') or {}
            lines = sum(len(group or []) for group in groups.values()) or len(
                record.get('items') or [])
            key_text = str(key)
            conf = dict(record.get('strategy_config') or {})
            rows.append({
                # ★ `key` = `_local_strategies` 的键（页签 id / CSV 名）→
                #   删除必须用它（以前只发 symbol，页面记录删不掉 ✗）
                'key': key_text,
                'symbol': str(record.get('symbol') or key_text),
                'cell': 0,
                'page': str(record.get('page') or (
                    key_text if key_text.startswith('local:') else '')),
                'name': str(record.get('name') or '策略'),
                'path': str(record.get('path') or ''),
                'lines': lines,
                'local': True,
                'next_on_new_bar': conf.get('next_on_new_bar', True) is not False,
                'run_next': conf.get('run_next', True) is not False,
            })
        # 只读叠加（本地 + 实时）：可以删，但没有开关（不交易 ✓）
        for local_flag, store_name in ((True, '_local_overlays'),
                                       (False, '_realtime_overlays')):
            for page_key, records in list(
                    (getattr(self, store_name, {}) or {}).items()):
                for record in records or []:
                    groups = record.get('groups') or {}
                    rows.append({
                        'key': str(record.get('key')
                                   or record.get('name') or ''),
                        'symbol': str(record.get('page_symbol')
                                      or record.get('symbol') or ''),
                        'cell': 0,
                        'name': f"{record.get('name')}（只读叠加）",
                        'path': str(record.get('path') or ''),
                        'lines': sum(len(group or [])
                                     for group in groups.values())
                        or len(record.get('items') or []),
                        'local': local_flag,
                        'overlay': True,
                        'page': str(page_key),
                        'next_on_new_bar': True,
                        'run_next': True,
                    })
        # ★ 策略实盘（`Bt(live=True)` 常驻子进程）：一个文件一行，三个按钮
        #   （新K线next / 运行next / 删除=停止）与图表上的策略完全一样 ✓
        for item in self.strategy_live_items():
            path = str(item.get('file') or '')
            rows.append({
                'symbol': str(item.get('name') or ''),
                'cell': 0,
                'name': str(item.get('name') or os.path.basename(path)),
                'path': path,
                'file': path,
                'lines': 0,
                'live': True,
                'running': bool(item.get('running')),
                'pid': int(item.get('pid') or 0),
                'next_on_new_bar': bool(item.get('next_on_new_bar', True)),
                'run_next': bool(item.get('run_next', True)),
            })
        return rows

    def _strategy_live_context(self, cls, symbol: str = ''):
        """实时图表加策略：天勤已连接 + 允许交易 → 真下单 ✓

        不再要求策略类写 ``live=True``：实时图表本来只有这一种运行语义；
        本地图表 / 回测 / 参数优化仍传 ``live=False``，不会误下单。
        """
        live = bool(self.trading
                    and self.futures is not None
                    and getattr(self.futures, 'available', lambda: False)())
        api = getattr(self.futures, 'api', None) if live else None
        account = None
        if live:
            # ★ 用户 2026-11-08：先登录富途再登录期货 → 加策略报
            #   「多账户模式下，需要指定账户实例 account」✗。
            #   根因：这里取的是**全局** `current()`，多账户 / 混合登录时可能是
            #   富途账户或 None，而策略初始化就要下单实例 → 直接抛错。
            #   现在按**这一页 / 这一格**的账户 key 取实例（`account_key_for`），
            #   拿不到再按「模拟 → 实盘 → 第一个」兜底，绝不返回 None ✓
            key = str(getattr(self, '_strategy_account_key', '') or '')
            if not key and symbol:
                try:
                    key = self.account_key_for(symbol)
                except Exception:                                # noqa: BLE001
                    key = ''
            try:
                view = self.account_view()
                account = view.instance_for(key) if key else None
                if account is None:
                    account = view.current()
            except Exception:                                    # noqa: BLE001
                account = None
            if account is None:
                try:
                    account = self._fallback_trade_account()
                except Exception:                                # noqa: BLE001
                    account = None
        return bool(live and api is not None), api, account


    def _add_strategy_to_chart(self, symbol: str, path: str, frame,
                               cycle: int = 60, cls_name: str = '',
                               page: str = '') -> bool:
        """把策略文件跑一遍并挂到**当前图表**（实时图表可 live 下单）。

        用于「加到图表」以及**切换合约后重新添加策略**。返回是否成功。
        """
        from . import personal as _pi
        from . import strategy_overlay as _overlay
        if not path or not os.path.isfile(path):
            return False
        module = _pi._import_file(path)
        if module is None:
            return False
        strategies = _overlay.classes_of(module).get('strategy') or []
        if not strategies:
            return False
        info = (self._page_info(page, symbol) if page
                else self.tabs.setdefault(symbol, {}))
        wanted = str(cls_name or (info.get('strategy') or {}).get('name')
                     or '')
        cls = _pick_strategy_class(strategies, wanted)
        live, api, account = self._strategy_live_context(cls, symbol)
        # ★ 自动流程：按策略需要选布局 / 选合约 / 载入 K 线（本地名也按
        #   品种对到真实合约）→ 然后再运行策略 ✓
        prepared = self._prepare_realtime_strategy(
            symbol, info, path, cls, cycle, page=page)
        if not prepared.get('ok'):
            self.push_log(f'策略 {cls.__name__} 加到图表失败：'
                          f'{prepared.get("error")}', 'error')
            if prepared.get('detail'):
                self.push_alert('策略合约无法加载',
                                str(prepared.get('error')),
                                detail=str(prepared.get('detail')),
                                level='warning')
            return False
        frames = prepared.get('frames') or []
        fetch = self._fetch_strategy_frame(info, cycle) if live else None
        def _current_account(cls_=cls, sym_=symbol):
            # 每次推进前按**当前切换的账户**取实例（切账户策略立刻跟着换 ✓）
            try:
                return self._strategy_live_context(cls_, sym_)[2]
            except Exception:                                    # noqa: BLE001
                return None

        result = _overlay.run_overlay(
            prepared.get('frame'), cls, str(prepared.get('symbol') or symbol),
            cycle, live=live, api=api, account=account,
            account_provider=_current_account,
            frames=frames or None, fetch_frame=fetch)
        # ★ 只在「K 线还不够」时重试：纯交易策略（没有画线）重跑一百次也是
        #   没线，反而让「加到图表」白等几十秒（用户 2026-11-26 ✗）
        short_frame = bool(prepared.get('frame') is None or
                           len(prepared.get('frame')) < 60)
        if (short_frame and not result.get('ok')
                and '没有产生可画的指标线' in str(result.get('error') or '')):
            # 首次切布局 / K 线缓存刚灌入时偶尔取到的是空帧 → 重试一次 ✓
            self.push_log('策略首次计算没有产出（K 线未到齐），自动重试一次…',
                          'warning')
            result = _overlay.run_overlay(
                prepared.get('frame'), cls,
                str(prepared.get('symbol') or symbol), cycle,
                live=live, api=api, account=account,
                frames=frames or None, fetch_frame=fetch)
        if not result.get('ok'):
            self.push_log(
                f'策略 {cls.__name__} 加到图表失败：{result.get("error")}',
                'error')
            return False
        strat_name = str(result.get('name') or cls.__name__)
        strat_params = (result.get('params')
                        or _overlay.strategy_params_dict(None, cls))
        # ★ 第 80 轮：替换策略前清掉旧策略本拍还没推出去的延迟补丁 ✓
        self._clear_pending_strategy_pushes(info)
        # ★ 第 81 轮：本地加策略 / 切合约重挂策略时也推进 job，让仍在后台跑的
        #   旧策略初始计算结果返回后自动作废 ✓
        info['_strat_job'] = int(info.get('_strat_job') or 0) + 1
        info['strategy_items'] = _tag_strategy_items(result.get('items'),
                                                     strat_name)
        info['strategy'] = {'name': strat_name, 'path': path,
                            'params': dict(strat_params or {}),
                            'paramMeta': dict(result.get('paramMeta') or
                                              _overlay.strategy_param_meta(
                                                  cls, strat_params))}
        info['strategy_runner'] = result.get('runner')
        info['_strat_live_gen'] = int(info.get('_strat_live_gen') or 0) + 1
        info.pop('_strat_live_seq', None)
        info['strategy_groups'] = _tag_strategy_groups(
            result.get('groups'), strat_name)
        info['strategy_contracts'] = [
            str(item) for item in (prepared.get('contracts') or [])]
        # 新策略 → 行情指纹作废，下一拍一定重算一次 ✓
        info.pop('_strat_bar', None)
        info.pop('_strat_idle', None)
        self.push_log(
            f'已把策略 {info["strategy"]["name"]} 加到图表：'
            f'{len(result["items"])} 条线', 'success')
        # ★ 同上：作废缓存 + 立刻把这一轮（含格 2..N 的策略线 / 副图）推上去，
        #   否则"应用布局后第一次只有主格有策略线，要点第二次才齐" ✗
        info.pop('_ind_cache', None)
        self.push(self.indicator_payload(symbol, page=page))
        self._push_cell_indicators(symbol, info, page=page)
        return True

    def _update_strategy_items(self, symbol: str, info: dict, frame,
                               main_symbol: str = '',
                               defer_push: bool = False,
                               page: str = '') -> None:
        """**策略指标增量更新**（每拍一次，最多 1 秒 ✓）

        `symbol` = tab 键（前端 page 路由）；`main_symbol` = 第 1 格真实合约
        （自动布局后可能 ≠ tab 键）；`page` = 具体页（同合约多页 `chart:X~2`）✓
        `defer_push=True`：本轮先暂存策略补丁，等 `_refresh_indicators`
        合并成单条指标补丁再推（第 51 轮）✓
        """
        page_key = str(page or f'chart:{symbol}')
        runner = info.get('strategy_runner')
        if runner is None or not getattr(runner, 'strategy', None):
            return
        focus = str(main_symbol or symbol or '')
        # ★ 策略 __init__（指标）与普通指标共用同一个更新频率；
        #   next 是否真正运行由 runner 根据「新K线next / on_close」决定 ✓
        now = time.monotonic()
        interval = self._chart_update_interval_ms() / 1000.0
        if now - float(info.get('_strat_at') or 0.0) < interval:
            return
        # ★ 数据没变（同一根 K 线重复 / 收盘后行情不动）→ **不重算** ✓
        #   `advance()` 每次都会重跑 `__init__`（全部指标），收盘后每秒算一遍
        #   纯属浪费（用户实测「收盘了后台还在算」✗）
        stamp = self._frame_stamp(frame) if frame is not None else 0
        try:
            last_close = (round(float(frame['close'].iloc[-1]), 6)
                          if frame is not None and len(frame) else 0.0)
        except Exception:                                        # noqa: BLE001
            last_close = 0.0
        bar_key = (stamp, last_close,
                   len(frame) if frame is not None else 0)
        if info.get('_strat_bar') == bar_key:
            return
        info['_strat_bar'] = bar_key
        # ★ 行情很久没更新（收盘 / 停牌）→ 挂起，等新数据自动恢复 ✓
        if stamp:
            idle = time.time() - stamp / 1_000_000_000.0
            cycle = max(1, int(info.get('cycle') or 60))
            if idle > max(600.0, cycle * 5):
                if not info.get('_strat_idle'):
                    info['_strat_idle'] = True
                    self.push_log(
                        f'行情 {int(idle // 60)} 分钟没有新 K 线（可能已收盘）'
                        ' → 策略计算已挂起，有新数据会自动恢复 ✓', 'info')
                return
            if info.get('_strat_idle'):
                info['_strat_idle'] = False
                self.push_log('检测到新 K 线 → 策略计算已恢复 ✓', 'info')
        info['_strat_at'] = now
        try:
            frames = self._strategy_update_frames(runner, focus, info, frame)
        except Exception as error:                               # noqa: BLE001
            self._report_strategy_runtime_error(
                symbol, info, runner,
                error=f'{type(error).__name__}: {error}')
            return
        # ★ Phase B：非实盘策略的 `advance()` + `collect_chart_model()` 放到
        #   StrategyRunner 自己的后台线程（单任务 + 最新帧覆盖）；主线程只提交
        #   快照，结果由 `_drain_strategy_results` 在下一拍应用 ✓
        #   实盘（`runner.live`）仍同步串行，交易指令绝不跨线程并发。
        async_enabled = str(
            os.environ.get('MINIBT_DESK_STRATEGY_ASYNC', '')
            or '').strip().lower() not in ('0', 'false', 'off', 'no')
        submit = getattr(runner, 'submit_live_update', None)
        if (async_enabled and not bool(getattr(runner, 'live', False))
                and callable(submit)):
            generation = int(info.get('_strat_live_gen') or 0) + 1
            info['_strat_live_gen'] = generation

            def _done(outcome, sym=symbol, info_ref=info, run=runner,
                      gen=generation, main_frame=frame, focus_ref=focus,
                      page_ref=page_key):
                item = {
                    'symbol': sym, 'info': info_ref, 'runner': run,
                    'gen': gen, 'focus': focus_ref, 'frame': main_frame,
                    'page': page_ref,
                    'outcome': outcome,
                }
                lock = getattr(self, '_strategy_live_lock', None)
                queue_ref = getattr(self, '_strategy_live_results', None)
                if queue_ref is None:
                    return
                if lock is None:
                    queue_ref.append(item)
                    return
                with lock:
                    queue_ref.append(item)

            try:
                seq = submit(frames, _done)
            except Exception:                                    # noqa: BLE001
                seq = 0
            if seq:
                info['_strat_live_seq'] = int(seq)
                return
        try:
            if not runner.advance(frames):
                # ★ `next()` 报错：**图表保持不动**（不清线 / 不删策略），
                #   第一次弹窗 + 之后只写日志（用户要求 ✓）
                self._report_strategy_runtime_error(symbol, info, runner)
                return
            from . import strategy_overlay as _overlay
            result = _overlay.collect_chart_model(runner, frame, None)
        except Exception as error:                               # noqa: BLE001
            self._report_strategy_runtime_error(
                symbol, info, runner,
                error=f'{type(error).__name__}: {error}')
            return
        self._apply_strategy_refresh_result(
            symbol, info, runner, result, frame, focus,
            tagged_funcs=(_tag_strategy_items, _tag_strategy_groups),
            defer_push=defer_push, page=page_key)

    def _apply_strategy_refresh_result(self, symbol: str, info: dict,
                                       runner, result: dict, frame,
                                       focus: str = '',
                                       tagged_funcs=None,
                                       defer_push: bool = False,
                                       page: str = '') -> None:
        """应用一拍策略刷新结果（主线程：同步路径 / 后台完成都走这里 ✓）"""
        page_key = str(page or f'chart:{symbol}')
        tag_items, tag_groups = tagged_funcs or (
            _tag_strategy_items, _tag_strategy_groups)
        strat_name = str((info.get('strategy') or {}).get('name') or '')
        items = tag_items((result or {}).get('items'), strat_name)
        groups = tag_groups((result or {}).get('groups'), strat_name)
        info['strategy_groups'] = groups
        if (result or {}).get('params') is not None and isinstance(
                info.get('strategy'), dict):
            info['strategy']['params'] = dict(result.get('params') or {})
            if result.get('paramMeta') is not None:
                info['strategy']['paramMeta'] = dict(
                    result.get('paramMeta') or {})
        if not items:
            return
        # ★ 主图这一格用**属于主图合约**的那一组（不是“线最多的一组”）✓
        focus = str(focus or symbol or '')
        try:
            from .strategy_runner import _same_contract, _same_underlying
            for key, group in (groups or {}).items():
                if (_same_contract(key, focus)
                        or _same_underlying(key, focus)):
                    items = group
                    break
        except Exception:                                        # noqa: BLE001
            ...
        strat_name = str((info.get('strategy') or {}).get('name') or '')
        tagged = tag_items(items, strat_name)
        info['strategy_items'] = tagged
        # ★ 快速路径：复用上一份完整指标集，只替换策略线 → `_push_indicator`
        #   压成 `mode=last` 只发最后 1 点；以前每秒重建整份 `indicator_payload`
        #   （同步 worker 重算内置指标 + 又来一遍完整库重算）拖慢策略刷新 ✗
        # 策略线必须每拍都推（新 K 线时 `_refresh_indicators` 的尾部增量
        # 路径不包含策略线 → 跳过会把策略线停在上一根 ✗）
        payload = self._strategy_refresh_payload(
            symbol, info, tagged, page=page_key)
        if payload is None:
            payload = self.indicator_payload(
                symbol, frame=frame, page=page_key)
        if defer_push:
            # ★ 第 51 轮：和本轮 `_refresh_indicators` 合并成一条补丁再推 ✓
            info['_pending_strategy_payload'] = payload
        else:
            self._push_indicator(payload, info)
        # ★ 多布局：第 2..N 格各自的策略线（按组合约对回格子 ✓）
        if defer_push:
            info['_defer_strategy_cells'] = True
        try:
            self._push_strategy_cells(
                symbol, info, groups, page=page_key)
        finally:
            info.pop('_defer_strategy_cells', None)

    def _strategy_refresh_payload(self, symbol: str, info: dict,
                                  tagged: list,
                                  page: str = '') -> dict[str, Any] | None:
        """策略刷新用的轻量补丁载荷（复用缓存指标项，不重算指标）✓"""
        if not isinstance(info, dict) or not tagged:
            return None
        if info.get('research_layers'):
            return None
        prev = list(info.get('_ind_full_items') or [])
        bound = str(info.get('_ind_full_symbol') or '')
        data_symbol = self._info_data_symbol(info, symbol)
        if bound and bound != data_symbol:
            prev = []
        if not prev:
            return None
        # ★ 第 69 轮：只读叠加线的 key 也是 `editor:*`，但不是当前策略线 →
        #   以前被这里一并过滤 → 策略每拍刷新都会把只读叠加从补丁里抹掉
        #   （第 3 页单格同时挂策略 + 只读叠加时交替闪没，实机探针复现）✓
        # ★ 第 78 轮：直接按**最新**叠加记录重取本格叠加线（不再复用 prev
        #   里的旧叠加快照）；否则异步叠加更新被延迟合并时，策略载荷仍带旧值 ✓
        _strategy_keys = {str(item.get('key') or '') for item in tagged
                          if isinstance(item, dict)}
        page_key = str(page or f'chart:{symbol}')
        layout_now = info.get('layout') or {}
        layout_cells_now = layout_now.get('cells') or []
        cell0_symbol = ''
        if layout_cells_now and isinstance(layout_cells_now[0], dict):
            cell0_symbol = str(layout_cells_now[0].get('symbol') or '')
        if not cell0_symbol:
            syms_now = [str(x or '') for x in (layout_now.get('symbols') or [])]
            cell0_symbol = syms_now[0] if syms_now else str(symbol or '')
        overlay_items: list = []
        try:
            overlay_records = self._realtime_overlay_records(symbol, page_key)
            overlay_meta = self._overlay_metadata(overlay_records)
            for rec in overlay_records:
                overlay_items += self._overlay_lines_for(
                    rec, symbol, cell0_symbol or symbol)
        except Exception:                                    # noqa: BLE001
            overlay_meta = []
        if not overlay_items:
            # 兼容未登记 `_realtime_overlays` 的旧路径 / 测试：沿用缓存里的旧叠加
            overlay_items = [item for item in prev
                             if isinstance(item, dict)
                             and (item.get('strategyOverlay')
                                  or item.get('strategyOverlayKey'))]
        overlay_items = [item for item in overlay_items
                         if str(item.get('key') or '') not in _strategy_keys]
        others = [item for item in prev
                  if isinstance(item, dict)
                  and not str(item.get('key') or '').startswith('editor:')]
        strat_obj = info.get('strategy')
        strat_obj = strat_obj if isinstance(strat_obj, dict) else {}
        name = str(strat_obj.get('name') or '')
        if not name:
            return None
        payload: dict[str, Any] = {
            'page': page_key,
            'type': 'indicator',
            'symbol': symbol,
            'items': list(tagged) + overlay_items + others,
            'overlays': overlay_meta,
            'strategy': name,
            'strategyPath': str(strat_obj.get('path') or ''),
            'strategyParams': dict(strat_obj.get('params') or {}),
            'strategyParamMeta': dict(strat_obj.get('paramMeta') or {}),
            'strategyContracts': [
                str(entry) for entry in (info.get('strategy_contracts') or [])
            ],
        }
        return payload


    def _refresh_indicators(self, symbol: str, info: dict, bars: list,
                            frame=None, _page: str = '',
                            frame_cycle: int = 0) -> None:
        """最后一根 K 线**变了**才重算指标（新 K 线全量；同根只推最后一点）✓

        以前只比较「最后一根的时间」→ 同一根内条件很快失效、**每秒重算**；
        现在：
        * 同一根 K 线内 close 变化 → 只算尾部，只推最后 1 点；
        * 新 K 线 → 至少推最后 2 点；断线重连按周期 / 时间差推缺口；
        * 缺口太大 / 自定义完整库 → 退回完整重算；
        * 没变化 / 半秒内重复 → 直接跳过。
        """
        if not info or not info.get('indicators') or not bars:
            return
        # ★ 添加指标的后台计算未完成 → 这一格先别重复算（避免双份结果 / 竞态）
        add_busy = info.get('_ind_add_busy')
        if isinstance(add_busy, dict) and add_busy.get(0):
            return
        # ★ 同一合约开了多页 → **每页各推一份**（策略按页不同 ✓）
        #   以前只推一份（不带 page）→ 前端广播给每页 → 第二页也长出第一页的策略 ✗
        pages = self._pages_of(symbol)
        if len(pages) > 1 and not _page:       # 只在**最外层**扇出一次 ✓
            for _page in pages:
                page_info = (self._page_info(_page, symbol)
                             if _page != f'chart:{symbol}' else info)
                self._refresh_indicators(
                    symbol, page_info, bars, frame, _page=_page,
                    frame_cycle=frame_cycle)
            return
        frame_cycle = int(frame_cycle or info.get('cycle') or 60)
        last_bar = bars[-1] or {}
        stamp = int(last_bar.get('time') or 0)
        try:
            close = round(float(last_bar.get('close') or 0.0), 6)
        except (TypeError, ValueError):
            close = 0.0
        key = (stamp, close)
        # 兼容不传 frame 的旧调用（测试 / 其它模块）：保持 1 秒节流 ✓
        if frame is None:
            if info.get('_ind_bar') == key and \
                    time.monotonic() - float(info.get('_ind_at') or 0.0) < 1.0:
                return
            info['_ind_bar'] = key
            info['_ind_at'] = time.monotonic()
            payload = self.indicator_payload(
                symbol, page=_page, frame_cycle=frame_cycle)
            if isinstance(info.get('_pending_strategy_payload'), dict):
                info.pop('_pending_strategy_payload', None)
                self._push_indicator(payload, info)
            else:
                self.push(payload)
            return
        cache = info.get('_ind_cache') or {}
        data_symbol = self._info_data_symbol(info, symbol)
        if cache and str(cache.get('symbol') or '') not in ('', data_symbol):
            # ★ 第 64 轮：缓存对应的 cell0 合约已切换 → 不能继续走尾部增量 ✓
            cache = {}
        cache_time = self._frame_stamp(frame) if frame is not None else 0
        same_sig = bool(
            cache and cache.get('sig') == self._indicator_sig(
                info.get('indicators') or []))
        # ★ 周期不同（fallback 旧周期 / 刚切周期）→ 旧缓存不能拿来增量 ✓
        cache_cycle = int(cache.get('cycle') or frame_cycle) if cache else 0
        same_cycle = bool(cache and cache_cycle == frame_cycle)
        same_bar = bool(
            cache
            and same_cycle
            and cache_time
            and cache.get('time') == cache_time
            and cache.get('length') == (len(frame) if frame is not None else 0)
            and same_sig)
        if same_bar and cache.get('close') == close:
            return
        now = time.monotonic()
        # 新 K 线（或断线重连后补了几根）→ 至少推最后 2 根；按周期与时间
        # 差推算缺口。缺口太大 / 缓存签名不对 → 退回完整重算 ✓
        if (cache and frame is not None and same_sig and same_cycle
                and not same_bar):
            # 完整库（custom）可能依赖整段历史；新 K 线直接走完整重算分支，
            # 避免只更新内置指标而把自定义指标落下 ✓
            _main, _sub, custom_keys = self._indicator_groups(info)
            # ★ 第 51 轮：内置 fast path 收敛。新 K 线 / 窗口滑动首拍不再走
            #   复杂尾部增量（重复算尾巴、同根近似，且不更新 `_ind_full_items`
            #   基线）→ 直接完整重算后交给 `_push_indicator` 统一差分
            #   （自动得到 `mode='last'` / `dropBefore`，并同步完整基线）✓
            #   仅当尚无完整基线（旧测试 / 恢复中间态）才保留兼容尾部路径。
            if not custom_keys and not info.get('_ind_full_items'):
                count = self._indicator_tail_count(cache, frame, info)
                if count is not None:
                    info['_ind_bar'] = key
                    info['_ind_at'] = now
                    if self._try_refresh_indicator_last(
                            symbol, info, frame, count=count,
                            frame_cycle=frame_cycle, page=_page):
                        return
        if same_bar and frame is not None:
            # ★ 主图 / 副图 / VP / 表格 / 策略 __init__ 共用一个更新频率 ✓
            main, sub, custom = self._indicator_groups(info)
            interval_ms, custom_new_bar = self._indicator_intervals()
            # ★ 第 60 轮：本拍有暂存策略补丁（后台策略结果已在 tick 开头应用）
            #   时，即使指标节流未到点，也要跑一次尾部增量与策略合并成同一条
            #   补丁；否则 `_flush_deferred_indicator_pushes` 会单独推策略补丁，
            #   稳态同一根 K 线下退化成「策略补丁 / 指标补丁」交替两条 ✗
            has_pending_strategy = isinstance(
                info.get('_pending_strategy_payload'), dict)
            if (not has_pending_strategy
                    and now - float(info.get('_ind_at') or 0.0)
                    < interval_ms / 1000.0):
                return
            info['_ind_bar'] = key
            info['_ind_at'] = now
            # VP / 表格需要完整重算（后台线程）→ 与其它指标同一频率
            if custom and not custom_new_bar:
                # ★ 只**生成**（顺带起后台线程），**不推这份快照**：
                #   这份是 `pending`（缺 TV / 完整库那几条线），推出去会和后台
                #   算完的完整版**交替**到达（条数不同 → 压缩不成增量）→ 每拍
                #   一次全量 `apply()` → 图表 / 箭头 / 图例闪 ✗
                #   （用户 2026-11-23 实测：G_Channels / EnvelopeRSISignals 闪）
                payload_sync = self.indicator_payload(
                    symbol, frame=frame, page=_page)
                if payload_sync and not payload_sync.get('pending'):
                    info.pop('_pending_strategy_payload', None)
                    self._push_indicator(payload_sync, info)
                return
            # 没有完整库（或开启「只在新 K 线」）→ 主/副图只推最后一点
            due = list(main) + list(sub)
            if due and self._try_refresh_indicator_last(
                    symbol, info, frame, keys=set(due),
                    frame_cycle=frame_cycle, page=_page):
                return
            # 缓存不匹配 / 自定义指标只在新股更新 → 下一拍再试
            if custom and custom_new_bar:
                return
            # 分组增量失败 → 退回完整重算
        info['_ind_bar'] = key
        info['_ind_at'] = now
        payload = self.indicator_payload(
            symbol, frame=frame, page=_page, frame_cycle=frame_cycle)
        if payload.get('pending'):
            # ★ 同上：有完整库时等后台那一份（带全部线），别推"缺项全量"✗
            return
        info.pop('_pending_strategy_payload', None)
        self._push_indicator(payload, info)

    def _try_refresh_indicator_last(self, symbol: str, info: dict, frame,
                                    keys=None, count: int = 1,
                                    frame_cycle: int = 0,
                                    page: str = '') -> bool:
        """同根尾部增量；若本轮有暂存策略补丁 → 合成一条统一补丁推 ✓"""
        pending = info.get('_pending_strategy_payload')
        if not isinstance(pending, dict):
            return self._refresh_indicator_last(
                symbol, info, frame, keys=keys, count=count,
                frame_cycle=frame_cycle, page=page)
        captured: list = []
        if not self._refresh_indicator_last(
                symbol, info, frame, keys=keys, count=count,
                frame_cycle=frame_cycle, page=page,
                defer_updates=captured):
            return False
        merged = self._merge_strategy_and_last_updates(
            pending, info, captured)
        info.pop('_pending_strategy_payload', None)
        self._push_indicator(merged, info)
        return True

    @staticmethod
    def _merge_strategy_and_last_updates(pending_payload, info: dict,
                                         updates) -> dict:
        """把策略刷新后的完整 items + 指标尾部更新合成一份完整载荷 ✓"""
        cache = info.get('_ind_cache') or {}
        cache_items = {
            str(item.get('key') or ''): item
            for item in (cache.get('items') or [])
            if isinstance(item, dict)}
        updated = {str(entry.get('key') or '')
                   for entry in (updates or []) if isinstance(entry, dict)}
        items: list = []
        present: set = set()
        for item in list((pending_payload or {}).get('items') or []):
            if not isinstance(item, dict):
                items.append(item)
                continue
            key = str(item.get('key') or '')
            if key in updated and key in cache_items:
                items.append(cache_items[key])
            else:
                items.append(item)
            present.add(key)
        for key in updated:
            if key not in present and key in cache_items:
                items.append(cache_items[key])
        payload = dict(pending_payload or {})
        payload['items'] = items
        return payload

    def _flush_deferred_indicator_pushes(self) -> None:
        """补发本轮未合并的策略补丁（隐藏页 / 无指标 / 刷新中断时）✓"""
        seen: set = set()
        infos: list = []
        for store in (getattr(self, 'tabs', None),
                      getattr(self, '_page_infos', None)):
            if isinstance(store, dict):
                infos.extend(store.values())
        for info in infos:
            if not isinstance(info, dict) or id(info) in seen:
                continue
            seen.add(id(info))
            # ★ 第 60 轮：行情版本未变的版本跳过拍先不单独推策略补丁，留给
            #   下一次真实刷新与指标尾部增量合并（只有无指标页立即补发兜底）✓
            if info.get('_ind_defer_hold') and info.get('indicators'):
                continue
            payload = info.pop('_pending_strategy_payload', None)
            if not isinstance(payload, dict):
                continue
            try:
                self._push_indicator(payload, info)
            except Exception as error:                           # noqa: BLE001
                try:
                    self.push_log(
                        f'策略指标补丁发送失败：{error!r}', 'warning')
                except Exception:                                # noqa: BLE001
                    ...


    def _check_strategy_data_names(self, runner, result) -> None:
        """策略里 `get_kline(LocalDatas.xxx)` 的 xxx 必须**真的存在** ✓

        为什么要校验：`get_kline` 找不到名字时会**按位置兜底**（拿图表自己的
        数据）→ 指标照样画出来，但用的其实不是那个合约（手误极难发现 ✗）。
        这里在「加到图表」时逐个核对：数据名必须能在
        `本地图表列表（含外部文件夹）/ ~/.minibt/datas / 包内数据` 里找到。
        """
        if runner is None:
            return
        try:
            declared = [str(item[0] or '')
                        for item in (getattr(runner, '_requests', None) or [])]
        except Exception:                                        # noqa: BLE001
            declared = []
        declared = [name for name in declared if name]
        if not declared:
            return
        known = set()
        try:
            known = {str(item.get('name') or '').lower()
                     for item in self.local_store().items()}
        except Exception:                                        # noqa: BLE001
            known = set()
        try:
            from ..data.tools import list_csv_names as _csv_names
            known |= {str(name).lower() for name in _csv_names()}
        except Exception:                                        # noqa: BLE001
            ...
        missing = [name for name in declared if name.lower() not in known]
        if not missing:
            return
        # ★ 说清楚**是"合约对不上"这件事**，并给出图表里已有的合约 +
        #   最接近的正确写法（用户反馈原来的提示看不懂 ✗）
        import difflib
        chart_names = []
        try:
            chart_names = [str(item) for item in
                           (getattr(self, '_local_cell_names', {}) or {}).values()]
        except Exception:                                        # noqa: BLE001
            chart_names = []
        if not chart_names:
            try:
                chart_names = [str(item[0]) for item in (
                    getattr(self, '_pending_strategy_frames', None)
                    or [])]
            except Exception:                                    # noqa: BLE001
                chart_names = []
        candidates = list(known) + chart_names
        hints = []
        for name in missing:
            close = difflib.get_close_matches(
                name, candidates, n=1, cutoff=0.6)
            hints.append(f'{name} → 是不是 {close[0]} ？' if close else name)
        declared_text = '、'.join(missing)
        chart_text = ('、'.join(chart_names) or '（当前图表还没有加载合约）')
        message = (f'策略里写的合约「{declared_text}」跟图表加载的合约'
                   f'「{chart_text}」对不上 —— 这几个名字在本地数据里不存在')
        self.push_log(message, 'warning')
        self.push_alert(
            '策略合约与图表合约对不上', message,
            detail='策略里的 ' + '；'.join(hints)
            + chr(10) + chr(10)
            + '两种改法：① 把策略里的名字改成图表加载的那个合约；'
            + '② 或者用本地图表打开策略里写的那个合约。',
            level='warning')


    def _validate_realtime_contracts(self, contracts: list[str]) -> list[dict]:
        """天勤报价里有没有这些合约（没有 → 弹出提醒并中止 ✓）"""
        bad: list[dict] = []
        known_by_exchange: dict[str, set] = {}
        refreshed: set = set()
        feed = getattr(self, 'futures', None)
        api = getattr(feed, 'api', None) if feed is not None else None
        available = bool(feed is not None
                         and getattr(feed, 'available', lambda: False)())
        for symbol in contracts:
            symbol = str(symbol or '')
            if not symbol:
                continue
            if not available or api is None:
                bad.append({'symbol': symbol,
                            'reason': '未连接天勤行情/交易接口'})
                continue
            if not _symbols.is_tradeable(symbol):
                bad.append({'symbol': symbol,
                            'reason': '主连 / 指数不能交易，请用具体月份合约'})
                continue
            # ★ 图表已经开出来 / 有报价 / 有名称 → 合约肯定可用，
            #   不要因为合约清单慢一拍就误报“找不到” ✗
            if (symbol in self.tabs or symbol in self._last_rows
                    or feed.name_of(symbol)):
                continue
            # ★ 不要直接 `api.get_quote(ag2701)`：不存在的合约会让 TqSdk
            #   在 `wait_update` 里抛 GraphQL 错误，连累整个行情泵 ✗。
            #   改为先查合约清单（本地 symbols / query_quotes 缓存）。
            exchange = symbol.split('.')[0].upper() if '.' in symbol else ''
            known = known_by_exchange.get(exchange)
            if known is None:
                try:
                    names = (feed.contracts_local('FUT', exchange)
                             or feed.contracts('FUT', exchange) or [])
                except Exception:                            # noqa: BLE001
                    names = []
                known = {str(item) for item in names}
                known_by_exchange[exchange] = known
            # ★ 第一次找不到 → 强制重取一次（用户明确要求）；仍没有才报错 ✓
            if (not known or symbol not in known) and exchange not in refreshed:
                refreshed.add(exchange)
                known = self._refresh_futures_contracts(feed, exchange)
                known_by_exchange[exchange] = known
            if not known:
                # ★ 合约清单还没下完（刚登录 / 只浏览过别的交易所）→ **不拦截**：
                #   以前这里直接中止，「策略合约无法加载：清单尚未加载，
                #   请稍后重试」→ 用户点第二次才好（实测 ✗）。
                #   放行后行情泵会正常订阅；真不存在的合约由 `valid_symbol`
                #   拉黑，界面显示「暂无行情」而不是加载失败 ✓
                self._queue_contract_refresh(exchange)
                self.push_log(f'{symbol}：本地合约清单还没到（已放行）',
                              'info')
                continue
            if symbol not in known:
                bad.append({'symbol': symbol,
                            'reason': '天勤合约列表里没有这个合约'
                            '（已重取一次；可能已下市 / 代码过期）'})
                continue
            name = str(feed.name_of(symbol) or '')
            if not name:
                # 名称不是必填；报价里会补，但这里不订阅不存在的合约 ✓
                ...
        return bad

    def _push_strategy_cells(self, symbol: str, info: dict,
                             groups=None, page: str = '',
                             defer_push: bool = False) -> None:
        """多布局：把策略线按合约推到第 2..N 格 ✓

        * `groups` = `{合约: 线}`（不传就用 `info['strategy_groups']`）；
        * 策略合约数 **小于** 格子数时，多出来的格子**不画策略线**
          （用户要求：多余格保持原样 ✓）。
        * ``defer_push``（tick 开头应用异步策略结果）：暂存每格补丁，由本拍
          ``_push_cell_bars_pages`` 的完整格子补丁合并推送；末尾
          ``_flush_deferred_strategy_cells`` 只补推没被覆盖的格子 ✓
        """
        cells = (info.get('layout') or {}).get('cells') or []
        if len(cells) <= 1:
            return
        defer_push = bool(defer_push or info.get('_defer_strategy_cells'))
        groups = dict(groups or info.get('strategy_groups') or {})
        strat_name = str((info.get('strategy') or {}).get('name') or '')
        contracts = [str(item) for item in
                     (info.get('strategy_contracts') or [])]
        try:
            from .strategy_runner import _same_contract as _same_c
            from .strategy_runner import _same_underlying as _same_u
        except Exception:                                    # noqa: BLE001
            _same_c = _same_u = lambda *_a: False           # type: ignore
        for index, cell in enumerate(cells):
            if index == 0 or not isinstance(cell, dict):
                continue
            cell_symbol = str(cell.get('symbol') or symbol)
            group = []
            if not contracts or index < len(contracts):
                for key, value in groups.items():
                    if _same_c(key, cell_symbol) or _same_u(key, cell_symbol):
                        group = _tag_strategy_items(value, strat_name)
                        break
            # ★ 第 57 轮：这一格没有策略线（策略只跑在 cell0 另一合约）时不要
            #   每拍跟着推一份完整指标补丁 → 和 `_push_cell_bars` 的补丁重复，
            #   每拍同页同格发 2 条、白做序列重绘。曾有过策略线时（prev=True）
            #   再推一次空组用于清除图例残留 ✓
            strat_flags = info.setdefault('_cell_strategy', {})
            prev_has = bool(strat_flags.get(index))
            if not group and not prev_has and cell_symbol != symbol:
                continue
            strat_flags[index] = bool(group)
            # ★ 第 76 轮：本格只读叠加也必须拼进策略刷新补丁；否则前端
            #   非 `mode='last'` 整包 apply 会把 cell1/cellN 的叠加线抹掉 ✗
            page_key = str(page or f'chart:{symbol}')
            cell_overlays = self._realtime_overlay_records(symbol, page_key)
            cell_overlay_items: list = []
            for overlay_rec in cell_overlays:
                cell_overlay_items += self._overlay_lines_for(
                    overlay_rec, symbol, cell_symbol)
            overlay_keys = {str(item.get('key') or '')
                            for item in cell_overlay_items}
            # ★ 这一格的指标线（`_cell_indicator_payload` 缓存的那份）：
            #   有缓存就拼成完整补丁（策略线 + 本格只读叠加 + 指标线）整包推；
            #   没有就只推策略线 + 叠加 + `strategyOnly`（前端保留原有非
            #   策略指标 ✓）—— 两条路都不会把对方的线清掉 ✓
            cached = (info.get('_cell_items') or {}).get(index)
            cached_items = [
                item for item in (list(cached) if cached is not None else [])
                if not (isinstance(item, dict) and (
                    item.get('strategyOverlay')
                    or item.get('strategyOverlayKey')
                    or str(item.get('key') or '') in overlay_keys))
            ]
            payload = {
                'type': 'indicator', 'symbol': symbol, 'cell': index,
                'items': (list(group or []) + cell_overlay_items
                          + cached_items),
                'overlays': self._overlay_metadata(cell_overlays),
                'strategy': strat_name,
                'strategyOnly': cached is None,
                'pending': bool((info.get('_cell_pending') or {}).get(index)),
                'strategyContracts': contracts,
            }
            if page:
                payload['page'] = page
            if defer_push:
                # 本拍稍后 `_push_cell_bars_pages` 会推同样（或更新）的完整
                # 格子补丁 → 先暂存，避免同格同拍两条全量补丁 ✓
                pending = info.get('_cell_strategy_pending')
                if not isinstance(pending, dict):
                    pending = info['_cell_strategy_pending'] = {}
                pending[index] = payload
                deferred = getattr(self, '_cell_strategy_deferred', None)
                if not isinstance(deferred, list):
                    deferred = self._cell_strategy_deferred = []
                deferred.append((info, index))
                continue
            self.push(payload)

    def _flush_deferred_strategy_cells(self) -> None:
        """tick 末尾兜底：本拍 `_push_cell_bars_pages` 没覆盖到的策略格补丁才推 ✓"""
        deferred = getattr(self, '_cell_strategy_deferred', None)
        if not isinstance(deferred, list) or not deferred:
            return
        self._cell_strategy_deferred = []
        seen: set = set()
        for info, index in deferred:
            if not isinstance(info, dict):
                continue
            key = (id(info), int(index))
            if key in seen:
                continue
            seen.add(key)
            pending = info.get('_cell_strategy_pending')
            if not isinstance(pending, dict):
                continue
            payload = pending.pop(int(index), None)
            if not isinstance(payload, dict):
                continue
            try:
                self.push(payload)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'策略格延迟推送失败：{error!r}', 'warning')
        for info, _index in deferred:
            if isinstance(info, dict):
                pending = info.get('_cell_strategy_pending')
                if isinstance(pending, dict) and not pending:
                    info.pop('_cell_strategy_pending', None)

    def _clear_pending_strategy_pushes(self, info: dict) -> None:
        """清掉某页本拍尚未推送的策略延迟载荷（替换 / 删除策略前调用）✓"""
        if not isinstance(info, dict):
            return
        info.pop('_pending_strategy_payload', None)
        info.pop('_cell_strategy_pending', None)
        info.pop('_defer_strategy_cells', None)

    def _remove_strategy_of(self, symbol: str, page: str = '') -> bool:
        """删掉某个 tab 上的策略（**所有布局格**，指标保留 ✓）

        ``page`` 给了就只删**这一页**（同合约多页互不影响 ✓）
        """
        symbol = self._resolve_tab_symbol(symbol)
        info = (self._page_info(page, symbol) if page
                else (self.tabs.get(symbol) or {}))
        name = str((info.get('strategy') or {}).get('name', ''))
        removed = bool(info.get('strategy_items') or info.get('strategy')
                       or info.get('strategy_runner'))
        old_runner = info.get('strategy_runner')
        if old_runner is not None:
            dispose = getattr(old_runner, 'dispose', None)
            if callable(dispose):
                try:
                    dispose()
                except Exception:                            # noqa: BLE001
                    ...
        info['strategy_items'] = []
        info['_strat_live_gen'] = int(info.get('_strat_live_gen') or 0) + 1
        info.pop('_strat_live_seq', None)
        # ★ 第 79/80 轮：删除策略时清掉本拍还没推出去的延迟策略载荷
        #   （cell0 `_pending_strategy_payload` / 多格 `_cell_strategy_pending`），
        #   否则 tick 末尾兜底会把已删除的策略线又画回去 ✗
        self._clear_pending_strategy_pushes(info)
        info.pop('_cell_strategy', None)
        # ★ 第 81 轮：删除策略时推进 `_strat_job`，正在后台计算的初始策略结果
        #   返回后会因 job 不匹配被丢弃，不会把刚删掉的策略又挂回来 ✓
        info['_strat_job'] = int(info.get('_strat_job') or 0) + 1
        for key in ('strategy', 'strategy_runner', 'strategy_groups',
                    'strategy_config', '_strat_stamp', '_strat_at',
                    '_strat_frame_cache', '_strat_error',
                    '_strat_error_shown', '_strat_error_at',
                    '_strat_error_last', 'strategy_contracts',
                    '_strat_bar', '_strat_idle'):
            info.pop(key, None)
        # ★ 多布局：每格前端各自缓存了策略线；只推 cell0 会留下格 2 的线 ✗
        layout = dict(info.get('layout') or {})
        cells = layout.get('cells') or []
        if not isinstance(cells, list):
            cells = []
        cell_count = max(len(cells), len(layout.get('symbols') or []))
        for index, cell in enumerate(cells):
            if not isinstance(cell, dict):
                continue
            if any(cell.get(key) for key in (
                    'strategy', 'strategy_items', 'strategy_runner',
                    'strategy_groups', 'strategy_config')):
                removed = True
            for key in ('strategy', 'strategy_items', 'strategy_runner',
                        'strategy_groups', 'strategy_config'):
                cell.pop(key, None)
        if cells:
            layout['cells'] = cells
            info['layout'] = layout
        if removed:
            self.push_log(f'已删除图表上的策略：{name or symbol}', 'info')
        # 第 1 格：其它指标由 indicator_payload 重算；策略线已清空
        self.push(self.indicator_payload(symbol, page=page))
        # 第 2..N 格：空补丁 + strategyOnly → 只清策略线，保留普通指标
        for index in range(1, cell_count):
            self.push({**self._page_tag(page),
                       'type': 'indicator', 'symbol': symbol, 'cell': index,
                       'items': [], 'strategy': '', 'strategyOnly': True})
        if removed:
            self._push_strategy_manage_rows()
        return removed


    def _report_strategy_runtime_error(self, symbol: str, info: dict,
                                       runner=None, error: str = '') -> None:
        """策略 `next()` 运行出错：**图表 / 指标不受影响** ✓

        用户要求（2026-10-30）：策略跑起来后 `next()` 报错不能把图表关掉、
        也不能把图上的线清掉 ——
        * **第一次**：弹窗（带错误信息 + 怎么恢复）+ 运行日志；
        * **之后**：只在终端 / 日志里提醒（每 10 秒最多一条，不刷屏），
          让用户去「删除策略 → 改代码 → 重新加到图表」。
        """
        text = str(error or getattr(runner, 'error', '') or '')
        if not text:
            return
        name = str((info.get('strategy') or {}).get('name') or '策略')
        trace = str(getattr(runner, 'traceback', '') or '')
        tail = ''
        if trace:
            lines = [line for line in trace.strip().splitlines()
                     if line.strip()]
            tail = lines[-1] if lines else ''
        info['_strat_error'] = text
        now = time.monotonic()
        if not info.get('_strat_error_shown'):
            info['_strat_error_shown'] = True
            info['_strat_error_at'] = now
            info['_strat_error_last'] = text
            self.push_log(
                f'策略 {name} 的 next() 运行出错（图表不受影响）：{text}',
                'error')
            self.push_alert(
                f'策略 {name} 运行出错',
                text,
                detail=chr(10).join(filter(None, [
                    tail,
                    '图表 / 指标不受影响，策略线停在最后一次成功的状态。',
                    '修好后：先删除策略（工具栏 🗑 → 1 editor.xxx / '
                    '「策略管理」），再重新「加到图表」。'])),
                level='error')
            return
        # 之后：终端打印 + 日志节流提醒（同一错误不刷屏 ✓）
        print(f'[desk] 策略 {name} 的 next() 仍然报错：{text}')
        if now - float(info.get('_strat_error_at') or 0.0) >= 10.0:
            info['_strat_error_at'] = now
            info['_strat_error_last'] = text
            self.push_log(
                f'策略 {name} 的 next() 仍然报错（已跳过这一拍）：{text}',
                'warning')

    def _check_strategy_klines_usage(self, path: str, frames,
                                     result=None) -> bool:
        """`self.klines1 … klines9` 的个数必须 ≤ 已加载的图表数 ✓

        * 写法 2 里 `klinesN` 就是"第 N 张图表的数据"；
        * 只开了 2 张图却写 `self.klines3` → 拿到 `None` →
          `'NoneType' object has no attribute 'close'`（报错很难懂 ✗）
        * 这里在「加到图表」时按源码扫描用到的最大编号，超过就**明确提示**：
          要么少开几个 klines，要么再打开几张图表 ✓
        """
        if not path or not os.path.isfile(path):
            return True
        try:
            source = open(path, encoding='utf-8', errors='ignore').read()
        except Exception:                                        # noqa: BLE001
            return True
        import re as _re
        used = sorted({int(match) for match in _re.findall(
            r'klines([1-9])', source)})
        if not used:
            return True
        available = len(frames or [])
        highest = used[-1]
        if highest <= available:
            return True
        names = '、'.join(f'klines{index}' for index in used
                         if index > available)
        chart_text = ('、'.join(item[0] for item in (frames or []))
                      or '（当前没有加载任何图表数据）')
        message = (f'策略要用 {highest} 组 K 线（用到了 {names}），'
                   f'但当前图表只加载了 {available} 个合约：{chart_text}')
        self.push_log(message, 'warning')
        self.push_alert(
            '策略需要的K线数量不够', message,
            detail=f'策略里写了 {names}（第 {highest} 组），'
                   f'可图表只有 {available} 组 → 多出来的 `klinesN` 是 None，'
                   '`.close` 就会报错。' + chr(10) + chr(10)
                   + '两种改法：① 用多布局 / 多 tab 打开缺少的合约'
                     '（本地图表加载 CSV；实时图表分格或开对应合约）；'
                     '② 或者删掉策略里用不到的 klinesN。',
            level='warning')
        return False

    def _ensure_realtime_contracts(self, symbols: list[str]) -> list[dict]:
        """布局 / 开图用：合约不在缓存时自动重取一次；仍没有 → 返回 bad ✓"""
        feed = getattr(self, 'futures', None)
        if feed is None or not getattr(feed, 'available', lambda: False)():
            return []
        bad: list[dict] = []
        refreshed: dict[str, set] = {}
        for symbol in symbols:
            symbol = str(symbol or '')
            if not symbol or _is_stock(symbol) or symbol.startswith('KQ.'):
                continue
            # 已经有 tab / 报价 / K 线 → 合约已在用，不需要再校验 ✓
            if symbol in self.tabs or symbol in self._last_rows:
                continue
            exchange = symbol.split('.')[0].upper()
            known = refreshed.get(exchange)
            if known is None:
                try:
                    known = {str(item) for item in
                             (feed.contracts_local('FUT', exchange) or [])}
                except Exception:                            # noqa: BLE001
                    known = set()
                if not known or symbol not in known:
                    known = self._refresh_futures_contracts(feed, exchange)
                refreshed[exchange] = known
            if symbol not in known:
                # ★ 本地清单可能**只加载了别的交易所**（用户只浏览过 CFFEX 时
                #   `_data['symbols']` 就只有 CFFEX，DCE 一条都没有）→ 这时
                #   报"没有这个合约"是误杀（用户实测：明明已登录天勤，
                #   应用布局却提示 DCE.l2701 / DCE.pp2701 不存在 ✗）。
                #   只在**清单非空**时才当成"真的没有"；空清单一律放行，
                #   后台再补（错合约由行情泵的 `valid_symbol` 拉黑 ✓）。
                if not known:
                    self._queue_contract_refresh(exchange)
                    self.push_log(f'{symbol}：本地合约清单还没到（已放行）',
                                  'info')
                else:
                    bad.append({'symbol': symbol,
                                'reason': '天勤合约列表里没有这个合约'
                                '（已重取一次；可能已下市 / 代码过期）'})
        return bad


    def _check_strategy_drawdown(self) -> None:
        """账户净值**回撤超阈值** → 推（数据来自 equity.db 序列 ✓ v1.3.7-95）"""
        now = time.monotonic()
        if now - float(getattr(self, '_dd_at', 0.0)) < 300.0:
            return
        self._dd_at = now
        ops = self.ops_view()
        if ops is None:
            return
        rule = ops.alert_rules.get('strategy_drawdown')
        if not rule or not rule.get('enabled'):
            return
        limit = float(rule.get('threshold') or 10.0)
        keys = list(getattr(ops, 'equity_keys', []) or []) or ['account']
        fired = getattr(self, '_dd_fired', None)
        if not isinstance(fired, dict):
            fired = self._dd_fired = {}
        for key in keys[:3]:
            try:
                stats = ops.equity.stats(key, 30)
                series = ops.equity.series(key, 1)        # 今天（本次运行）的样本
            except Exception:                                # noqa: BLE001 S112
                continue
            # ★ v1.3.7-102：必须有**本次运行**的采样（今天 ≥2 条）才算"即时"，
            #   光靠历史峰值不算事件 ✓
            if len(series) < 2:
                continue
            drawdown = float(stats.get('drawdown') or 0.0)
            if drawdown < limit:
                fired.pop(key, None)
                continue
            if fired.get(key):
                continue
            fired[key] = True
            ops.notify_rule(
                'strategy_drawdown', f'账户回撤超阈值（{key}）',
                f"净值 {stats.get('current'):,.0f}，峰值 "
                f"{stats.get('peak'):,.0f}，回撤 {drawdown:.1f}%"
                f"（阈值 {limit:g}%，近 30 天最大回撤 "
                f"{stats.get('max_drawdown')}%）",
                key=key)


    def _watch_strategy_jobs(self) -> None:
        """超时的策略任务：**强制解除忙状态**（否则行情 / 风控永久停摆 ✗）"""
        timeout = self.strategy_timeout_seconds()
        now = time.monotonic()
        expired: list[tuple[int, dict]] = []
        with self._strat_lock:
            for job, meta in list(self._strat_jobs.items()):
                if now - float(meta.get('started') or now) >= timeout:
                    expired.append((job, self._strat_jobs.pop(job, {})))
            for _job, meta in expired:
                self._heavy_jobs = max(0, int(self._heavy_jobs) - 1)
                path = str(meta.get('path') or '')
                if path:
                    self._strat_blocked[path] = now
        if not expired:
            return
        self._heavy_since = 0.0
        for job, meta in expired:
            name = str(meta.get('cls') or '策略')
            path = str(meta.get('path') or '')
            detail = os.path.basename(path) if path else ''
            text = (f'策略 {name} 计算超过 {timeout:.0f} 秒，已强制解除忙状态；'
                    '行情 / 风控已恢复。该策略已暂停自动运行，'
                    '修好后重新「加到图表」即可。')
            self.push_log(text, 'error')
            try:
                self.push_alert('策略计算超时', text, detail=detail,
                                level='error')
            except Exception:                                    # noqa: BLE001
                ...
            if path:
                self.push_log_once(
                    f'strat-timeout-{path}',
                    f'策略文件已暂停：{detail or path}', 'warning')
        try:
            self.push(_protocol.patch_toast(
                f'策略计算超时（>{timeout:.0f}s），已恢复行情 / 风控',
                'warning'))
        except Exception:                                        # noqa: BLE001
            ...

    def _strategy_update_frames(self, runner, symbol: str, info: dict,
                                frame):
        """实时策略每拍要灌的 frames（多合约 → `{合约: frame}` ✓）"""
        try:
            symbols = list(runner.update_symbols())
        except Exception:                                        # noqa: BLE001
            symbols = []
        if len(symbols) <= 1:
            return [frame]
        from .strategy_runner import _same_contract
        cache = info.setdefault('_strat_frame_cache', {})
        now = time.monotonic()
        frame_map: dict[str, Any] = {}
        main_key = ''
        for name in symbols:
            if _same_contract(name, symbol):
                frame_map[name] = frame
                main_key = name
                continue
            item = cache.get(name)
            fetched = None
            if item and now - float(item[0]) < 0.8:
                fetched = item[1]
            else:
                fetched = self._strategy_frame(name, info)
                if fetched is not None:
                    cache[name] = (now, fetched)
                elif item:
                    fetched = item[1]        # 没取到 → 用上一拍缓存 ✓
                else:
                    self.push_log_once(
                        f'strategy-frame-{name}',
                        f'多合约策略：暂时取不到 {name} 的 K 线（稍后重试）',
                        'warning')
            if fetched is not None:
                frame_map[name] = fetched
        if not main_key:
            frame_map[str(symbol)] = frame
        return frame_map


    def _on_strategy_live_manage(self, payload: dict) -> None:
        """策略管理弹窗里**实盘**那一行：改开关 / 删除（= 停止该策略）✓"""
        from . import live_control
        action = str(payload.get('action') or 'toggle')
        file = str(payload.get('file') or payload.get('path') or '')
        key = live_control.normalize(file) if file else ''
        lives = self._live_map()
        live = lives.get(key)
        name = (os.path.basename(file) if file
                else str(payload.get('symbol') or '策略'))
        if action == 'delete':
            # 删除 = 停止该策略实盘 + 从列表 / 控制文件里摘掉 ✓
            if live is not None:
                lives.pop(key, None)
                self._strategy_live = (next(iter(lives.values()), None)
                                       if lives else None)
                try:
                    live.stop()
                    self._track_live_stopping(key, live)
                except Exception as error:                   # noqa: BLE001
                    self.push_log(f'停止策略实盘失败：{error!r}', 'warning')
            try:
                live_control.clear(key)
            except Exception:                                # noqa: BLE001
                ...
            self.push_log(f'策略实盘已停止并移除：{name}', 'success')
            self._push_strategy_live()
            return
        # 改开关：写控制文件（子进程下个 tick 就生效 ✓）+ 更新内存状态
        name_key = str(payload.get('key') or '')
        if name_key in ('next_on_new_bar', 'run_next'):
            value = bool(payload.get('value'))
            if live is not None:
                setattr(live, name_key, value)
            if key:
                live_control.set_value(key, name_key, value)
            self.push_log(f'策略实盘 {name}：{name_key} = {value}', 'info')
            self._push_strategy_live()

    def _reload_strategy_after_switch(self, symbol: str, path: str,
                                      strategy_name: str = '', cycle: int = 60,
                                      info=None, page: str = '') -> None:
        """换合约后**重新挂上**策略（策略没固定合约时才会走到这里 ✓）

        用户 2026-11-27：「没有指定具体合约时则同指标一样，先删除策略再切换
        商品再加载策略」。这里和「切换账户后重绑策略」用同一套
        `_add_strategy_to_chart()`，失败只写日志、不弹错误（页面还能用 ✓）。
        """
        if not path or not os.path.isfile(path):
            return
        try:
            self.push_log(
                f'切换合约：正在按 {symbol} 重新加载策略 '
                f'{strategy_name or os.path.basename(path)}…', 'info')
            info = info if isinstance(info, dict) else (
                self._page_info(page, symbol) if page
                else self.tabs.setdefault(symbol, {}))
            feed = info.get('feed') or pick_feed(self.feeds, symbol)                 or self.current_feed()
            frame = (feed.klines(symbol, int(cycle or 60),
                                 self.tab_length(info))
                     if feed is not None else None)
            if frame is None:
                self.push_log('切换合约：取不到 K 线，策略暂未重新加载',
                              'warning')
                return
            ok = self._add_strategy_to_chart(
                symbol, path, frame, int(cycle or 60),
                cls_name=strategy_name, page=page)
            if not ok:
                self.push_log(
                    f'切换合约：策略 {strategy_name or os.path.basename(path)} '
                    '重新加载失败（可在「策略管理」里手动再加一次）', 'warning')
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'切换合约后重新加载策略失败：{error!r}', 'warning')


    def _pump_one(self, feed, span: float) -> None:
        """泵一路行情源（优先用 feed.pump_update()，串行锁防 wait_update 污染 ✓）"""
        kind = str(getattr(feed, 'kind', '') or 'feed')
        before = time.perf_counter()
        pump_update = getattr(feed, 'pump_update', None)
        if callable(pump_update):
            error = None
            try:
                error = pump_update(span)
            except Exception as exc:                             # noqa: BLE001
                error = exc
            self._perf.record(f'market_pump.{kind}',
                              time.perf_counter() - before)
            if error is not None:
                self._pump_error(error)
            return
        # 测试 / 老的自定义 feed（没有 BaseFeed.pump_update）→ 兼容旧路径
        api = getattr(feed, 'api', None)
        wait = getattr(api, 'wait_update', None)
        if not callable(wait):
            return
        # ⚠ 两套语义：tqsdk 的 `deadline` 是**绝对时间戳**，
        #   富途 `StockApi.wait_update(deadline)` 是**等多少秒** ✓
        #   以前统一传时间戳 → 富途那侧会 sleep 满 `poll_interval`，
        #   一拍被拖慢好几倍（用户实测"更新很慢" ✗ 2026-11-05）
        deadline = (span if hasattr(api, 'poll_interval')
                    else time.time() + span)
        error = None
        try:
            wait(deadline=deadline)
        except Exception as exc:                                 # noqa: BLE001
            error = exc
        self._perf.record(f'market_pump.{kind}', time.perf_counter() - before)
        if error is not None:
            self._pump_error(error)

    def _fetch_strategy_frame(self, info: dict, cycle: int = 0):
        """给 runner 的 `fetch_frame` 回调（策略 get_kline 其它合约时用）

        返回 ``(真实合约, frame)``：test_2.py 的 `LocalDatas.pp2609_60`
        会按品种代码对到已打开的 `DCE.pp2609` ✓
        """
        def fetch(symbol: str, duration_seconds=None):
            from .strategy_runner import _same_contract, _same_underlying
            text = str(symbol or '')
            if not text:
                return None
            layout = dict((info or {}).get('layout') or {})
            candidates: list[str] = []
            for item in list(layout.get('symbols') or []):
                item = str(item or '')
                if item and item not in candidates:
                    candidates.append(item)
            for key in list(getattr(self, 'tabs', {}) or {}):
                key = str(key or '')
                if key and key not in candidates:
                    candidates.append(key)
            real = text
            for item in candidates:
                if _same_contract(item, text):
                    real = item
                    break
            else:
                for item in candidates:
                    if _same_underlying(item, text):
                        real = item
                        break
            frame = self._strategy_frame(real, info,
                                         int(duration_seconds or cycle or 0))
            return (real, frame) if frame is not None else None
        return fetch

    def strategy_pinned_contracts(self, path: str) -> list:
        """策略文件里**写死**的合约（`get_kline('DCE.pp2609')` / `LocalDatas.pp2609_60`）

        空列表 = 策略跟着**图表当前合约**走（`self.kline = self.get_kline()` /
        ``self.klines1`` / ``self.klines2`` …）→ 换合约时可以重新加载 ✓；
        非空 = 已经固定了合约 → 换合约要**拦下来并提醒**（用户 2026-11-27 要求）✓
        """
        path = str(path or '')
        if not path or not os.path.isfile(path):
            return []
        cache = getattr(self, '_strategy_plan_cache', None)
        if cache is None:
            cache = self._strategy_plan_cache = {}
        try:
            stamp = os.path.getmtime(path)
        except OSError:
            stamp = 0.0
        hit = cache.get(path)
        if hit is not None and hit[0] == stamp:
            return list(hit[1])
        try:
            from .strategy_plan import analyze as _plan
            plan = _plan(path)
        except Exception:                                        # noqa: BLE001
            plan = {}
        contracts = [str(item) for item in (plan.get('contracts') or [])
                     if str(item)]
        cache[path] = (stamp, contracts)
        return list(contracts)


    def _strategy_frames_for_chart(self, symbol: str, info: dict,
                                   cls=None, path: str = '') -> list[Any]:
        """**klines1/2/…** 写法：只用当前**已选好的布局格**做 frames ✓

        这种写法里没有 `get_kline('合约')`，程序无法知道合约名 → 必须由用户
        先选好布局、加载好对应合约，再添加策略。这里**不会**擅自切布局 /
        补其它 tab；数量不够时由调用方提醒。
        """
        layout = dict((info or {}).get('layout') or {})
        symbols: list[str] = []
        for item in list(layout.get('symbols') or []):
            text = str(item or '')
            if text and text not in symbols:
                symbols.append(text)
        for cell in (layout.get('cells') or []):
            if isinstance(cell, dict):
                text = str(cell.get('symbol') or '')
                if text and text not in symbols:
                    symbols.append(text)
        if not symbols:
            symbols = [str(symbol or '')]
        frames: list[Any] = []
        cycle = int((info or {}).get('cycle') or 60)
        for name in symbols:
            frame = self._strategy_frame(name, info, cycle)
            if frame is not None:
                frames.append((name, frame))
        return frames


    def _run_realtime_strategy_job(self, job: int, symbol: str, path: str,
                                   cls, prepared: dict, frames, live,
                                   api, account, fetch, cycle: int,
                                   payload=None) -> None:
        """**后台线程**：跑一遍策略（只计算；结果交回主线程应用 ✓）"""
        from . import strategy_overlay as _overlay
        started = time.monotonic()
        params_in = None
        if isinstance(payload, dict) and isinstance(
                payload.get('strategy_params'), dict):
            params_in = dict(payload.get('strategy_params') or {})
        try:
            result = _overlay.run_overlay(
                prepared.get('frame'), cls,
                str(prepared.get('symbol') or symbol), int(cycle or 60),
                live=live, api=api, account=account,
                frames=frames or None, fetch_frame=fetch,
                params=params_in)
        except Exception as error:                               # noqa: BLE001
            result = {'ok': False, 'items': [],
                      'error': f'{type(error).__name__}: {error}'}
        with self._strat_lock:
            active = self._strat_jobs.pop(int(job), None)
        if active is None:
            # 超时 / 手动解除 → 结果丢弃（线程还活着，但不再影响界面 ✓）
            return
        self._heavy_jobs = max(0, int(getattr(self, '_heavy_jobs', 0)) - 1)
        self._strategy_results.append({
            'job': int(job), 'symbol': symbol, 'path': path, 'cls': cls,
            'prepared': prepared, 'result': result, 'live': live,
            'payload': dict(payload or {}),
            'cost': time.monotonic() - started,
        })

    def _cell_strategy_group(self, info: dict, index: int,
                             cell_symbol: str):
        """该格的策略线 → `(items, 策略名, 策略合约数)` ✓

        策略合约数 **小于** 格子数时，多出来的格子**不画**策略线
        （用户要求：多余格保持原样 ✓）。
        """
        name = str((info.get('strategy') or {}).get('name') or '')
        contracts = [str(item) for item in
                     (info.get('strategy_contracts') or [])]
        if not name:
            return [], '', []
        groups = dict(info.get('strategy_groups') or {})
        group: list = []
        if not contracts or index < len(contracts):
            try:
                from .strategy_runner import (_same_contract as _same_c,                       # noqa: I001
                                              _same_underlying as _same_u)
            except Exception:                                # noqa: BLE001
                _same_c = _same_u = lambda *_a: False        # type: ignore
            for key, value in groups.items():
                if _same_c(key, cell_symbol) or _same_u(key, cell_symbol):
                    group = _tag_strategy_items(list(value or []), name)
                    break
        return group, name, contracts

    def _cell_has_strategy(self, info: dict, index: int,
                           cell_symbol: str, tab_symbol: str = '') -> bool:
        """这一格是否真的有策略线（按格判断，不再用页面级 strategy 一刀切）✓

        * 页面没有策略 → False；
        * 策略合约数不足（`index >= len(contracts)`）→ 该格无策略线 → False；
        * 同合约重复格（`cell_symbol == 主 tab`）保持旧行为：有策略页面时
          不走尾增量（该格策略图例 / 线仍按整推维护，兼容既有行为）；
        * 策略组按 underlying 匹配到别的合约格 → 真有线 → True；
        * 计算异常保守返回 True（宁可不压增量，也不能漏策略线）。
        """
        if not (info.get('strategy') or info.get('strategy_groups')):
            return False
        try:
            main_symbol = str(tab_symbol or info.get('symbol') or '')
            if cell_symbol and main_symbol and cell_symbol == main_symbol:
                return True
            group, _name, _contracts = self._cell_strategy_group(
                info, index, cell_symbol)
            return bool(group)
        except Exception:                                        # noqa: BLE001
            return True

    def _check_strategy_errors(self) -> None:
        """每 30s 看一次策略实盘状态：error 变了就推（规则可关 ✓）"""
        now = time.monotonic()
        if now - float(getattr(self, '_strat_at', 0.0)) < 30.0:
            return
        self._strat_at = now
        ops = self.ops_view()
        if ops is None:
            return
        rule = ops.alert_rules.get('strategy_error')
        if not rule or not rule.get('enabled'):
            return
        seen = getattr(self, '_strat_seen', None)
        if not isinstance(seen, dict):
            seen = self._strat_seen = {}
        for item in self.strategy_live_items():
            name = str(item.get('name') or item.get('file') or '')
            error = str(item.get('error') or '')
            if not name or not error:
                continue
            if seen.get(name) == error:
                continue
            seen[name] = error
            ops.notify_rule('strategy_error', f'策略异常：{name}', error,
                            key=name)

    def block_switch_for_pinned_strategy(self, path: str, strategy_name: str,
                                         new: str = '') -> bool:
        """策略固定了合约 → 弹提示 + 写日志，返回 True（调用方直接 return ✓）

        用户 2026-11-27：「如果是固定了具体的合约，当切换商品时请进行提醒，
        策略已固定了合约，无法切换其它合约」
        """
        pinned = self.strategy_pinned_contracts(path)
        if not pinned:
            return False
        label = str(strategy_name or '').strip() or os.path.basename(
            str(path or ''))
        text = (f'策略 {label} 已固定合约（{"、".join(pinned)}），'
                f'无法切换到其它合约')
        if new:
            text += f'（{new}）'
        try:
            self.push_log(text, 'warning')
            self.push(_protocol.patch_toast(text, 'warning',
                                            detail=label))
        except Exception:                                        # noqa: BLE001
            ...
        return True

    def _run_strategy_retries(self) -> None:
        """K 线首屏只有占位行时，等历史下来后再挂一次策略 ✓"""
        if not self._strategy_retries:
            return
        now = time.monotonic()
        due = [item for item in self._strategy_retries
               if float(item.get('at') or 0.0) <= now]
        if not due:
            return
        self._strategy_retries = [item for item in self._strategy_retries
                                  if item not in due]
        for item in due:
            payload = dict(item.get('payload') or {})
            path = str(payload.get('path') or '')
            if path and path in self._strat_blocked:
                continue                  # 超时被暂停的策略不自动重试 ✓
            # ★ 第 82 轮：排队期间删除 / 替换策略 → 本页 `_strat_job` 变了，
            #   旧重试丢弃（`_on_editor_add_indicator` 内还有一次目标页校验）✓
            guard_info = item.get('guard_info')
            if isinstance(guard_info, dict) and (
                    int(guard_info.get('_strat_job') or 0)
                    != int(item.get('guard_job') or 0)):
                continue
            try:
                self._on_editor_add_indicator(payload)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'策略延迟重试失败：{error!r}', 'warning')


    def _strategy_frame(self, symbol: str, info: dict = None,
                        cycle: int = 0):
        """取某个合约的实时 K 线（多合约策略的第二条腿 ✓）"""
        symbol = str(symbol or '')
        if not symbol:
            return None
        info = info or {}
        feed = pick_feed(self.feeds, symbol) or info.get('feed') \
            or self.current_feed()
        if feed is None:
            return None
        try:
            frame = feed.klines(symbol, int(cycle or info.get('cycle') or 60),
                                self.tab_length(info))
        except Exception:                                        # noqa: BLE001
            return None
        if frame is None or len(frame) == 0:
            return None
        # ★ 占位表（历史还在下载）不是有效 K 线：别拿全 NaN 帧跑策略
        #   （算出来全是空线 → 重启恢复时策略看起来“没加载” ✗）
        try:
            from .kline_utils import kline_signature as _kline_sig
            if _kline_sig(frame)[0] <= 0:
                return None
        except Exception:                                        # noqa: BLE001
            ...
        return frame


    def _drain_strategy_results(self, _defer: bool = False) -> None:
        """主线程：把后台算好的策略结果应用上去（写 tab / 推补丁）✓

        `_defer=True`（tick 内）：暂存策略补丁，和同拍指标刷新合并一条推送 ✓
        """
        # ★ 只读叠加后台结果（本地 / 实时 / 实时刷新）✓
        try:
            self._drain_overlay_results(_defer=bool(_defer))
        except Exception as error:                           # noqa: BLE001
            self.push_log(f'只读叠加结果处理失败：{error!r}', 'warning')
        # ★ Phase B：后台每拍策略结果（可能一次积压多拍 → 只应用最新 seq ✓）
        live_queue = getattr(self, '_strategy_live_results', None)
        if live_queue:
            lock = getattr(self, '_strategy_live_lock', None)
            if lock is not None:
                with lock:
                    live_items = list(live_queue)
                    live_queue.clear()
            else:
                live_items = list(live_queue)
                live_queue.clear()
            for item in live_items:
                try:
                    info = item.get('info')
                    runner = item.get('runner')
                    if not isinstance(info, dict) or runner is None:
                        continue
                    # ★ 第 82 轮：页面关闭 / 重建后旧 info 不再是当前页对象，
                    #   即便 runner / gen 还匹配，也不能把旧线推到新页 ✓
                    symbol = str(item.get('symbol') or '')
                    page_key = str(item.get('page') or '')
                    if page_key and page_key != f'chart:{symbol}':
                        store = getattr(self, '_page_infos', None)
                        if not isinstance(store, dict) or store.get(page_key) is not info:
                            continue
                    elif self.tabs.get(symbol) is not info:
                        continue
                    if info.get('strategy_runner') is not runner:
                        continue
                    if int(info.get('_strat_live_gen') or 0) != int(
                            item.get('gen') or 0):
                        continue
                    outcome = item.get('outcome') or {}
                    seq = int(outcome.get('seq') or 0)
                    if seq and seq != int(info.get('_strat_live_seq') or 0):
                        continue
                    symbol = str(item.get('symbol') or '')
                    if not outcome.get('ok'):
                        self._report_strategy_runtime_error(
                            symbol, info, runner,
                            error=str(outcome.get('error') or
                                      getattr(runner, 'error', '') or ''))
                        continue
                    result = outcome.get('result')
                    if not isinstance(result, dict):
                        continue
                    self._apply_strategy_refresh_result(
                        symbol, info, runner, result, item.get('frame'),
                        str(item.get('focus') or symbol),
                        defer_push=_defer,
                        page=str(item.get('page') or ''))
                except Exception as error:                       # noqa: BLE001
                    self.push_log(f'策略后台结果应用失败：{error!r}', 'error')
        pending = list(getattr(self, '_strategy_results', []) or [])
        if not pending:
            if not _defer:
                self._flush_deferred_indicator_pushes()
            return
        self._strategy_results.clear()
        for item in pending:
            page = str((item.get('payload') or {}).get('page') or '')
            info = (self._page_info(page, str(item.get('symbol') or ''))
                    if page else (self.tabs.get(item.get('symbol')) or {}))
            # 期间又加了别的策略 / 删掉了 → 这份结果作废 ✓
            if int(info.get('_strat_job') or 0) != int(item.get('job') or 0):
                continue
            try:
                self._apply_realtime_strategy_result(item)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'策略结果应用失败：{error!r}', 'error')
        if not _defer:
            self._flush_deferred_indicator_pushes()


    def _cell0_strategy_items(self, info: dict, symbol: str) -> list:
        """格 0（主格）该画哪些**策略线** ✓

        `info['strategy_items']` 是"线最多的那组"，配对策略里很可能是**另一格**
        合约的组 → 以前格 0 无条件画它，于是左右两图都挂同一套策略线
        （用户实测：两个合约都显示 `zscores` ✗）。
        多布局时改成按**格 0 自己的合约**精确取组；取不到就不画
        （该格本来就不属于这套策略 ✓）。单图仍用 `strategy_items`。
        """
        items = list(info.get('strategy_items') or [])
        name = str((info.get('strategy') or {}).get('name') or '')
        cells = (info.get('layout') or {}).get('cells') or []
        if not name or len(cells) <= 1:
            return _tag_strategy_items(items, name)
        own = str(cells[0].get('symbol') or symbol)
        group, _n, _c = self._cell_strategy_group(info, 0, own)
        return list(group or [])

    def wait_strategy_results(self, timeout: float = 60.0) -> bool:
        """等后台策略算完并应用（**测试 / 脚本用**；界面走 tick 自动应用 ✓）"""
        deadline = time.monotonic() + max(0.5, float(timeout))
        while time.monotonic() < deadline:
            self._drain_strategy_results()
            if not int(getattr(self, '_heavy_jobs', 0)) and not getattr(self, '_strategy_results', None):
                time.sleep(0.02)
                self._drain_strategy_results()
                if not int(getattr(self, '_heavy_jobs', 0)):
                    return True
            time.sleep(0.02)
        return False


    def strategy_timeout_seconds(self) -> float:
        """策略计算超时（默认 45s；设置 `strategy_timeout_sec` / 环境变量可改）✓"""
        raw = ''
        try:
            from . import user_prefs as _prefs
            raw = str(_prefs.settings().get('strategy_timeout_sec') or '')
        except Exception:                                        # noqa: BLE001
            raw = ''
        raw = raw or os.environ.get('MINIBT_DESK_STRATEGY_TIMEOUT') or ''
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = self.STRATEGY_TIMEOUT_DEFAULT
        return max(5.0, min(600.0, value))


    def _reset_local_runner(self, info: dict, index: int) -> None:
        """进入回放 / seek：策略内部账户归零 + 丢弃历史成交 ✓"""
        runner = info.get('runner')
        if runner is None:
            return
        try:
            runner.reset_replay(index)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'策略回放重置失败：{error!r}', 'warning')
        info['replay_index'] = int(index)
        info['steps'] = int(index)
        info['orders'] = 0
        info['targets'] = 0
        info['last_time'] = None

    def strategy_live_items(self) -> list[dict]:
        """所有策略实盘的状态（策略管理弹窗 / 编辑器按钮都用它 ✓）"""
        items: list[dict] = []
        for live in self._live_map().values():
            try:
                items.append(live.status())
            except Exception:                                # noqa: BLE001 S112
                continue
        items.sort(key=lambda item: str(item.get('file') or ''))
        return items

    def _restart_strategy_live_all(self) -> None:
        """切账户后：按新账户重启所有策略实盘（真实进程放后台，不卡界面）✓"""
        targets = [live for live in list(self._live_map().values())
                   if getattr(live, 'running', False)]
        if not targets:
            return
        # FakeLive（测试）没有 `stop_wait` → 保持同步，测试立即可断言 ✓
        real = [live for live in targets
                if callable(getattr(live, 'stop_wait', None))]

        def run(seq) -> None:
            for live in seq:
                try:
                    self._stop_live_instance(live, wait=True)
                    live.start()
                except Exception as error:                   # noqa: BLE001
                    self.push_log(
                        f'切换账户重启策略实盘失败：{error!r}', 'warning')
            try:
                self._push_strategy_live()
            except Exception:                                # noqa: BLE001
                ...

        if real:
            threading.Thread(target=run, args=(targets,),
                             name='desk-live-restart', daemon=True).start()
            return
        run(targets)


    def start_strategy_live(self, file: str, params=None, **kwargs):
        """Python API：启动策略实盘（等价编辑器「策略实盘」，需要确认语义）✓

        ``params`` 会覆盖策略类 `params`；kwargs 可传 `next_on_new_bar` /
        `run_next` / `retry`。返回启动后的状态 dict（失败也可从 error 看原因）。
        """
        payload: dict[str, Any] = {
            'file': str(file or ''), 'confirm': True,
            'params': dict(params or {}) if isinstance(params, dict) else {},
        }
        for key in ('next_on_new_bar', 'run_next', 'retry'):
            if key in kwargs:
                payload[key] = kwargs[key]
        self._on_strategy_live_start(payload)
        try:
            from . import live_control
            live = self._live_map().get(live_control.normalize(str(file or '')))
            if live is not None:
                return live.status()
        except Exception:                                    # noqa: BLE001
            ...
        return {'file': str(file or ''), 'running': False}

    def stop_strategy_live(self) -> None:
        """程序退出 / 关窗口时调用：停掉**所有**策略实盘（不再下单 ✓）

        ★ v1.3.7-102：`silent=True` —— 关窗口不是"用户停止策略"，
        不该推一条「策略停止」✗（用户实测：关 desk 也收到通知）
        ``wait=True``：退出前等子进程真正结束（普通停止按钮不等待 ✓）。
        """
        self._on_strategy_live_stop({'silent': True, 'wait': True})


    def strategy_chart_html(self, session_id: str, key: str,
                            theme: str = 'dark') -> str:
        """浏览器壳 iframe 用：返回 MiniQT 图表 HTML ✓"""
        lab = self._strategy_labs.get(str(session_id or ''))
        if lab is None:
            raise RuntimeError('策略会话不存在')
        return lab.chart_html(key, theme)

