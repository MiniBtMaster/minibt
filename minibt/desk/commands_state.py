# -*- coding: utf-8 -*-
"""状态访问 / 辅助 getter 命令域（P3-1：从 app.py 收拢剩余薄方法）。"""
from __future__ import annotations

import os
import threading
import time
from typing import TYPE_CHECKING, Any

from . import protocol as _protocol
from .feed_health import FeedHealthManager
from .feed_recovery import FeedRecoveryManager
from .feeds import pick_feed

if TYPE_CHECKING:
    from .app import Desk

__all__ = ['StateCommands']


class StateCommands:
    def watch(self, symbols) -> Desk:
        """预订阅：默认把这些合约加到"自选"（P1 用）"""
        self.watchlist = [str(item) for item in (symbols or [])]
        return self


    def _feed_health_manager(self) -> FeedHealthManager:
        manager = getattr(self, 'feed_health', None)
        if not isinstance(manager, FeedHealthManager):
            manager = FeedHealthManager(self)
            self.feed_health = manager
        return manager


    def _feed_auto_retry_paused(self) -> bool:
        return self._feed_health_manager().auto_retry_paused()


    def _schedule_feed_retry(self, feed, reason: str = '',
                             remedy: str = '', error: str = '',
                             scope: str = 'source') -> dict:
        return self._feed_health_manager().schedule_retry(
            feed, reason=reason, remedy=remedy, error=error, scope=scope)


    def _process_feed_retries(self) -> None:
        self._feed_health_manager().process_retries()


    def _feed_health_snapshot(self) -> list:
        return self._feed_health_manager().snapshot()


    def _feed_outage_scope(self, feed, health: dict | None = None
                           ) -> tuple[str, str]:
        return self._feed_health_manager().outage_scope(feed, health)


    def _feed_health_of(self, feed) -> dict[str, Any]:
        return self._feed_health_manager().get(feed)


    def _feed_recovery_manager(self) -> FeedRecoveryManager:
        manager = getattr(self, 'feed_recovery', None)
        if not isinstance(manager, FeedRecoveryManager):
            manager = FeedRecoveryManager(self)
            self.feed_recovery = manager
        return manager


    def _on_feed_health_transition(self, kind: str, prev_state: str,
                                   state: str, row: dict | None = None,
                                   appended: dict | None = None) -> None:
        self._feed_recovery_manager().observe(
            kind, prev_state, state, row, appended)


    def _process_feed_compensation(self) -> int:
        return self._feed_recovery_manager().process_pending(1)


    @property
    def pending_ui(self) -> list[dict]:
        """还没执行的界面动作（排查 / 测试用 ✓）"""
        return list(getattr(self, '_ui_queue', []) or [])


    def push_local_plot_items(self, name: str, cell: int = 0) -> None:
        """把预计算的那份指标线推给前端（页面已经打开时用 ✓）"""
        if not name:
            return
        self.push(self._local_indicator_payload(
            name, max(0, int(cell or 0))))


    @staticmethod
    def _offload_disabled() -> bool:
        """显式关闭子进程计算（排查 / 无依赖环境兜底）✓"""
        return str(os.environ.get('MINIBT_DESK_INPROCESS') or '').strip().lower() \
            in ('1', 'true', 'yes', 'on')


    def _invalidate_frame_state(self, key: str) -> None:
        self._frame_send_state.pop(str(key or ''), None)


    def _invalidate_local_names_cache(self) -> None:
        self._local_names_at = 0.0


    def home_key(self) -> str:
        """首页当前账户 key（核对过可用性 ✓）"""
        return self._verified_account_key(getattr(self, '_home_key', ''))


    def _remember_default_account(self, key: str) -> None:
        """记住用户切到的默认账户（只记合法 key ✓）"""
        key = str(key or '').strip().lower()
        if key in ('kq', 'futu', 'real'):
            self._default_account_key = key


    def api_ready(self) -> bool:
        """当前行情源有没有 api（下单/账户都靠它 ✓）"""
        feed = self.current_feed()
        return bool(feed is not None and getattr(feed, 'api', None) is not None)


    def recorder(self):
        """行情录制器（惰性；`record_start` / `record_stop` 命令控制 ✓）"""
        if getattr(self, '_recorder', None) is None:
            from .recorder import MarketRecorder
            self._recorder = MarketRecorder()
        return self._recorder


    def tick_recorder_view(self):
        """逐笔录制器（惰性；`orderflow_record` 命令控制 ✓）"""
        if getattr(self, '_tick_recorder', None) is None:
            from .footprint import TickRecorder
            self._tick_recorder = TickRecorder()
        return self._tick_recorder


    def _book_store_view(self):
        """多档盘口存储（惰性；随逐笔录制器开启时落盘 ✓）"""
        if getattr(self, '_book_store', None) is None:
            from .liquidity import BookStore
            self._book_store = BookStore()
        return self._book_store


    def risk_manager(self):
        """交易风控（惰性建；规则默认全关 ✓）"""
        if getattr(self, '_risk_manager', None) is None:
            from .risk import RiskManager
            self._risk_manager = RiskManager(self)
        return self._risk_manager


    def _ticker_only_quoted(self) -> bool:
        """播放条是否只显示**有报价**的合约（`settings.ticker_only_quoted` ✓）"""
        from . import user_prefs as _prefs
        value = _prefs.settings().get('ticker_only_quoted')
        return value is True or value == 1 or value == 'true'


    def data_length(self) -> int:
        """首屏加载多少根（`chart_data_length`；无限历史开启时 < 历史长度 ✓）"""
        return int(self.chart_lengths()[1])


    def candles_length(self) -> int:
        """请求 K 线用多少根（`chart_history` ✓）"""
        return int(self.chart_lengths()[0])


    def _chart_update_interval_ms(self) -> int:
        """指标 / 策略共用的图表更新间隔（毫秒）✓"""
        return int(self._indicator_intervals()[0])


    def commands(self) -> dict[str, Any]:
        """命令表：各域 `COMMANDS` + `APP_COMMANDS` 合并（见 `command_table`）✓"""
        bus = self.command_bus()
        if bus is not None:
            return bus.commands()
        from .command_table import build_commands
        return build_commands(self)


    def _push_sim_position(self, symbol: str, local: bool = False) -> None:
        """推一根持仓线补丁（没有持仓 → 空补丁 = 让前端清掉 ✓）"""
        if not symbol:
            return
        self.push(self.sim_position(symbol, local=local))


    def _ui_hidden(self) -> bool:
        """窗口是否隐藏 / 最小化（旧客户端没上报 → False）✓"""
        state = getattr(self, 'ui_state', None) or {}
        return bool(state.get('hidden'))


    def _quotes_visible(self) -> bool:
        """首页 / 行情报价 是否可见（不可见就不拉报价 ✓）"""
        state = getattr(self, 'ui_state', None) or {}
        if not state:
            return True          # 没上报过 → 按旧行为（都刷）
        return bool(state.get('home') or state.get('quote'))


    def _static_of(self, item: dict) -> tuple:
        """图元**静态配置**的指纹（band / span / vp / table 用 ✓）"""
        return tuple(sorted(
            (key, str(value)) for key, value in (item or {}).items()
            if key not in self._OPTIONAL_KIND_FIELDS))


    def is_replaying(self, symbol: str = '') -> bool:
        """这个合约是不是正在回放（交易要切本地模拟 ✓）"""
        if not self.replay_symbols:
            return False
        return (not symbol) or symbol in self.replay_symbols


    def local_sim(self):
        if self._local_sim is None:
            from .local_data import LocalSim, default_sim_db
            self._local_sim = LocalSim(
                db_path=default_sim_db(), **self._sim_settings())
        return self._local_sim


    def _push_sim_analysis(self) -> None:
        """设置页「模拟账户」的曲线 / 统计（每次成交后刷新 ✓）"""
        try:
            self.push(self.local_sim().analysis())
        except Exception:                                        # noqa: BLE001
            ...


    def _local_items(self, name: str, cell: int = 0,
                     page: str = '') -> list:
        """某一页某一格现在的指标（**只读副本** ✓）"""
        key = self._local_state_key(name, page)
        cells = (getattr(self, '_local_indicators', {}) or {}).get(key) or {}
        return [dict(item) for item in (cells.get(max(0, int(cell))) or [])]


    def _summary_file(self) -> str:
        path = self.SUMMARY_FILE
        if path:
            return path
        return os.path.join(os.path.expanduser('~'), '.minibt', 'ai',
                            'summary.json')


    def _summary_day(self) -> str:
        import datetime as _dt
        return _dt.date.today().isoformat()                       # noqa: DTZ011


    def start_symbol_index(self, force: bool = False) -> None:
        """开始建索引（**主线程分批**，见 `_index_step`；不跨线程碰 tqsdk ✓）"""
        self.refresh_symbol_index(force=force)


    def explorer_root(self) -> str:
        """当前资源管理器根目录（存 `settings.explorer_root` ✓）"""
        from . import explorer as _fs
        from . import user_prefs as _prefs
        stored = str(_prefs.settings().get('explorer_root') or '')
        return _fs.root_of(stored)


    #: 资源管理器「同一目录」的结果缓存多久（秒）——反复展开 / 切页不重 stat ✓
    EXPLORER_LIST_TTL = 2.0

    def _push_explorer(self, path: str = '', fresh: bool = False) -> None:
        """列一个目录推给前端 —— **后台线程 + 短缓存**（不再卡主线程）✓

        用户 2026-12-26 实测：`explorer_list` 要 **1.3 ~ 4.6 秒**（371 个文件逐个
        `os.stat`，Windows 实时防护还会挨个扫一遍）。它以前在 **Qt 主线程**里跑
        → 事件循环被占住 → 前端 `requestAnimationFrame` 停摆，日志里就是
        「界面卡顿 3~8s（后端最近一步：…）」✗

        现在：
        * 缓存命中（< 2s）→ 立刻回声，零开销；
        * 否则丢后台线程算，算完再 `push`（`push` 在后台线程 → 自动入发件箱 ✓）；
        * 用 `_explorer_list_seq` **丢弃过期结果**（用户已经点了别的目录）✓
        """
        from . import explorer as _fs
        root = self.explorer_root()
        key = str(path or root)
        cache = getattr(self, '_explorer_list_cache', None)
        if not isinstance(cache, dict):
            cache = self._explorer_list_cache = {}
        now = time.monotonic()
        hit = cache.get(key)
        if (not fresh and isinstance(hit, (tuple, list)) and len(hit) == 2
                and (now - float(hit[0] or 0.0))
                < float(self.EXPLORER_LIST_TTL)):
            self.push({'type': 'explorer', **hit[1]})
            return
        seq = int(getattr(self, '_explorer_list_seq', 0) or 0) + 1
        self._explorer_list_seq = seq

        def work() -> None:
            try:
                data = _fs.entries(key, root)
            except Exception as error:                            # noqa: BLE001
                data = {'ok': False, 'error': f'读取失败：{error!r}',
                        'root': root, 'path': key, 'items': []}
            try:
                cache[key] = (time.monotonic(), data)
                if len(cache) > 64:
                    for stale in list(cache)[:-48]:
                        cache.pop(stale, None)
            except Exception:                                    # noqa: BLE001
                ...
            if int(getattr(self, '_explorer_list_seq', 0) or 0) != seq:
                return              # 已经有更新的请求（点了别的目录）→ 丢掉 ✓
            self.push({'type': 'explorer', **data})

        if os.environ.get('PYTEST_CURRENT_TEST'):
            work()                       # 单测：同步跑（要立刻读到补丁 ✓）
            return
        try:
            threading.Thread(target=work, name='desk-explorer-list',
                             daemon=True).start()
        except Exception:                                        # noqa: BLE001
            # 起不了线程（极少）→ 退回同步，至少结果能出来 ✓
            work()


    def _recent_dirs(self) -> list:
        from . import user_prefs as _prefs
        rows = _prefs.settings().get('explorer_recent') or []
        return [str(item) for item in rows if str(item or '').strip()]


    def _live_map(self) -> dict[str, Any]:
        """`file -> StrategyLive`（惰性初始化；测试里可直接塞 ✓）"""
        lives = getattr(self, '_strategy_lives', None)
        if not isinstance(lives, dict):
            lives = self._strategy_lives = {}
        return lives


    def dirty_files(self) -> list[str]:
        """还有哪些文件没保存（桌面端关窗 / `--check` 都能用 ✓）"""
        return list(getattr(self, '_dirty_files', None) or [])


    def _pi_root(self) -> str:
        """PI 独立界面用的目录（和资源管理器分开；空 = 退回全局 ✓）"""
        from . import user_prefs as _prefs
        value = str(_prefs.settings().get('pi_root') or '').strip()
        return value or self.explorer_root()


    def _pi_pins(self) -> list[str]:
        from . import user_prefs as _prefs
        rows = _prefs.settings().get('pi_pins') or []
        return [str(item) for item in rows if str(item)]


    def _push_pi_sessions(self, directory: str = '') -> None:
        self.push(self._pi_sessions_payload(directory))


    def _pi_compress_state(self) -> dict[str, str]:
        """每个会话的压缩状态：`queued`（本轮跑完补压）/ `running`（正在压）✓"""
        state = getattr(self, '_pi_compress_state_map', None)
        if not isinstance(state, dict):
            state = self._pi_compress_state_map = {}
        return state


    def _push_module_sdk(self, root: str = '') -> None:
        try:
            self.push(self.module_sdk_payload(root=root))
        except Exception:                                        # noqa: BLE001
            ...


    def _push_tab_orders(self, symbol: str = '') -> None:
        """下单 / 撤单之后立刻刷挂单线（回放走本地模拟账户 ✓）"""
        for item in ([symbol] if symbol else list(self.tabs)[:6]):
            if not item:
                continue
            self._push_orders(item, local=item in self.replay_symbols)


    def _export_dir(self) -> str:
        path = os.path.join(os.path.expanduser('~'), '.minibt', 'desk',
                            'exports')
        os.makedirs(path, exist_ok=True)
        return path


    def _push_workbench(self) -> None:
        bench = self.workbench_view()
        if bench is not None:
            self.push(bench.snapshot())

