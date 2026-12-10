"""登录 / 连接域命令（从 `app.py` 拆出的第八个域）。

包含：登录框读写 / 提示、天勤 / 富途 / CTP / XTP / 加密连接、登录测试、
连接后的默认账户与行情初始化。底层客户端仍在各自包（ctp / crypto / stocks）。

字段仍在 `Desk.__init__`，命令表见 `command_table.py`（本模块 `COMMANDS`）。
"""
from __future__ import annotations

import threading
import time
from typing import Any, ClassVar

from . import protocol as _protocol
from .feeds import FuturesFeed, StockFeed


class LoginCommands:
    """登录 / 连接 / 测试 ✓"""

    def login_payload(self, kind: str = 'futures') -> dict[str, Any]:
        """记住的登录信息（打开登录框时预填；**密码只在记住时才有** ✓）"""
        from . import user_prefs as _prefs
        kind = str(kind or 'futures')
        if kind not in ('futures', 'stocks', 'crypto', 'ctp', 'xtp'):
            kind = 'futures'
        return dict(_prefs.login().get(kind) or {})

    def _on_login_info(self, payload) -> None:
        """前端打开登录框 → 把记住的账号推过去 ✓"""
        kind = str((payload or {}).get('kind') or 'futures')
        self.push(_protocol.patch_login(kind, 'info',
                                        saved=self.login_payload(kind)))

    def _on_login_save(self, payload=None) -> None:
        """登录框**边填边存**（`onDirty` → 400ms 防抖 / 关窗前再存一次 ✓）

        用户 2026-11-05：以前只有点「登录」才保存 → 填完直接关窗、
        或者登录校验没过就退出，下次打开**还是空的** ✗
        """
        payload = payload or {}
        kind = str(payload.get('kind') or 'futures')
        if kind not in ('futures', 'stocks', 'crypto', 'ctp', 'xtp'):
            kind = 'futures'
        if kind == 'crypto':
            value = payload.get('values')
            if isinstance(value, dict):
                self._login_saved('crypto', {
                    'exchanges': value.get('exchanges'),
                    'markets': value.get('markets'),
                    'proxy': value.get('proxy')})
            return
        values = payload.get('values')
        if not isinstance(values, dict):
            return
        # 交易密码永远不落盘（`user_prefs.LOGIN_FIELDS` 会过滤 ✓）
        self._login_saved(kind, values)

    def _login_saved(self, kind: str, values: dict[str, Any]) -> None:
        """落盘记住的信息（失败不影响登录 ✓）"""
        try:
            from . import user_prefs as _prefs
            _prefs.save_login(kind, values)
        except Exception:                                        # noqa: BLE001
            ...

    def _login_failed(self, kind: str, text: str) -> None:
        """登录失败：登录框 + 运行日志 + toast + **模态弹窗**都说清楚 ✓

        用户 2026-11-05：实盘登录没选期货公司，连不上却"没有任何提醒"
        → 连试几次都失败。现在失败一定弹一个模态框（要先看到才会去改）✓
        """
        text = str(text or '') or '登录失败（原因未知）'
        self.push(_protocol.patch_login(kind, 'error', ok=False, text=text))
        self.push_log(text, 'error')
        self.push(_protocol.patch_toast(text, 'error'))
        title = ({'futures': '期货登录失败', 'stocks': '股票连接失败',
                  'crypto': '加密行情连接失败',
                  'ctp': 'CTP 连接失败',
                  'xtp': 'XTP 交易连接失败'}.get(kind)
                 or '连接失败')
        try:
            self.push_alert(title, text,
                            detail=self._login_hint(kind, text), level='error')
        except Exception:                                        # noqa: BLE001
            ...

    @staticmethod
    def _login_hint(kind: str, text: str = '') -> str:
        """把常见报错翻译成"下一步该改什么" ✓"""
        body = str(text or '')
        tips = []
        if kind == 'futures':
            if '期货公司' in body or 'broker' in body.lower():
                tips.append('实盘要选**期货公司**（下拉框别留空）')
            if any(key in body for key in ('交易密码', 'trade_password')):
                tips.append('实盘交易密码**每次都要重新输入**（不保存）')
            if any(key in body for key in ('资金账号', 'account')):
                tips.append('实盘要填**资金账号**')
            if any(key in body for key in ('密码', 'password', 'auth')):
                tips.append('检查天勤账号 / 密码')
            if any(key in body.lower() for key in ('network', 'timeout',
                                                   'connection', '连接')):
                tips.append('检查网络 / 天勤服务器状态')
        elif kind == 'ctp':
            if any(key in body.lower() for key in ('timeout', '超时',
                                                   'network', 'connect')):
                tips.append('检查行情前置地址 / 网络 / 柜台是否开放（simnow 有多个前置）')
            if '未安装' in body:
                tips.append('先 `pip install openctp-ctp`（或 `pip install vnpy_ctp`）')
            if any(key in body for key in ('登录', 'auth')):
                tips.append('核对经纪商代码 / 投资者账号 / 密码（CTP 区分大小写）')
            tips.append('CTP 本版只接行情；下单 / 持仓待实盘联调 ✓')
        elif kind == 'ctp':
            if any(key in body.lower() for key in ('timeout', '超时',
                                                   'network', 'connect')):
                tips.append('检查行情前置地址 / 网络 / 柜台是否开放'
                            '（simnow 有多个前置）')
            if '未安装' in body:
                tips.append('先 `pip install openctp-ctp`'
                            '（或 `pip install vnpy_ctp`）')
            if any(key in body for key in ('登录', 'auth')):
                tips.append('核对经纪商代码 / 投资者账号 / 密码（区分大小写）')
            tips.append('CTP 本版只接行情；下单 / 持仓待实盘联调 ✓')
        elif kind == 'xtp':
            if 'user already exists' in body:
                tips.append('XTP 同一时间只能有一个终端登录（ClientID 固定 80）'
                            '→ 关闭其它 desk / 等 30 秒再试')
            if '未安装' in body:
                tips.append('先 pip install "minibt[ctp]"（openctp-ctp）')
            if '动态库' in body or '版本' in body:
                tips.append('用 `python -m minibt.desk.ctp.xtp status` 检查'
                            'XTP 动态库，必要时 `... install --download 6.6.9`')
            if '登录' in body:
                tips.append('XTP 仿真账号到 xtp.zts.com.cn 注册；'
                            'BrokerID / AppID / AuthCode 留空')
            tips.append('XTP 只做交易；行情仍走富途 ✓')
        elif kind == 'crypto':
            if any(key in body for key in ('451', '403', '限制', 'restricted')):
                tips.append('币安在该地区限制直连 → 填代理（或设 '
                            'MINIBT_DESK_CRYPTO_PROXY）')
            if any(key in body.lower() for key in ('timeout', 'timed out',
                                                   '超时', 'network')):
                tips.append('检查网络 / 代理；现货会自动换 '
                            'data-api.binance.vision 再试')
            tips.append('加密行情只需网格（不需要账号）；连不上先点「测试连接」')
        else:
            tips.append('确认 FutuOpenD 已启动并登录，端口默认 11111')
        return '；'.join(dict.fromkeys(tips))

    def _apply_futures_login_default_account(self, real: bool) -> str:
        """按天勤登录方式设置首页默认账户 + 新开实时图表默认账户 ✓

        * 登录时未使用实盘（`TqKq` / 模拟）→ `kq`（快期模拟）
        * 登录时使用实盘 `TqAccount` → `real`（TqAccount）

        只改**首页账户概览 / 默认账户 / 全局账户 kind**；
        已打开图表的 `chart:X#cell` 账户保持不变（每页独立 ✓）。
        用户之后仍可在首页 / 交易账户页手动切换，切换会再次更新默认账户 ✓。
        """
        key = 'real' if bool(real) else 'kq'
        self._default_account_key = key
        self._home_key = key
        self._account_kind = key
        self._preferred_account_index = 1 if key == 'real' else 0
        # 账户面板的旧 `index` 也对齐（首页卡 / 部分 legacy 读取会用到 ✓）
        try:
            view = self.account_view()
            if view is not None:
                items = list(view.instances() or [])
                if items:
                    view.switch(self._preferred_account_index)
        except Exception:                                        # noqa: BLE001
            ...
        label = 'TqAccount（实盘）' if key == 'real' else '快期模拟'
        self.push_log(
            f'默认账户：{label}（登录{"含" if key == "real" else "不含"}实盘'
            '；新开实时图表跟随此账户）', 'info')
        return key

    def _after_connect(self, kind: str, text: str) -> None:
        """连上行情源之后：菜单 / 首页 / 报价 / 图表 / 账户 全刷一遍 ✓

        ⚠ **必须在主线程跑**：天勤的 `TqApi` 不是线程安全的，登录线程里再调
        `get_kline_serial` / `get_position` 会和主线程的 `pump()` 抢锁 →
        界面直接卡死（用户实测：登录后点换主题就转圈 ✗）。
        → 登录线程只负责建连，重活交给 `tick()` 里的 `_after_connect_job`。
        """
        self.no_service = False
        self.offline = False
        self.trader = None                 # 交易执行器按新 feeds 重建 ✓
        self.accounts = None               # 账户面板同上
        self.no_service = False
        self.offline = False
        self.trader = None                 # 交易执行器按新 feeds 重建 ✓
        self.accounts = None               # 账户面板同上
        if kind == 'futures':
            # ★ 按身份恢复"当前账户"（例如之前停在实盘 → 重连后仍是实盘 ✓）
            identity = str(getattr(self, '_preferred_identity', '') or '')
            view = self.account_view()
            if view is not None and identity:
                try:
                    view.switch_identity(identity)
                except Exception:                                # noqa: BLE001
                    ...
            # ★ 最后按**本次登录方式**定基线（优先于旧身份）：
            #   不带实盘登录 → 快期模拟；带 TqAccount 实盘登录 → 实盘 ✓
            #   （用户 2026-11-24 要求；之后再手动切换则跟随手动选择）
            self._apply_futures_login_default_account(
                bool(getattr(self, '_real_login', False)))
        self._reorder_feeds()          # 新源接入后按优先级重排（天勤优先 ✓）
        self.push(_protocol.patch_markets(self.market_map()))
        if kind == 'xtp':
            # 交易通道接入：没有新 feed → 不重拉行情，只刷菜单 / 状态 ✓
            self.push(_protocol.patch_login('xtp', 'ok', ok=True, text=text))
            self.push_log(text, 'success')
            self.push(_protocol.patch_toast(text, 'success'))
            self.push(self.trading_state(next(iter(self.tabs), '')))
            return
        # ★ 账户目录（快期模拟 / 富途模拟 / TqAccount）→ 首页 + 交易账户页 ✓
        try:
            self.push(self.account_kind_payload())
        except Exception:                                        # noqa: BLE001
            ...
        self.push(_protocol.patch_login(kind, 'ok', ok=True, text=text))
        self.push_log(text, 'success')
        self.push(_protocol.patch_toast(text, 'success'))
        self._reload_pending = True        # 报价页：缓存 → 实时 ✓
        if self._home_active:
            try:
                self.push(self.home_payload())
            except Exception:                                    # noqa: BLE001
                ...
        try:
            # ★ 必须带 `symbol` / `page`：不带的话前端会当成"全局账户数据"
            #   刷到**所有**页面 → 连了富途后，期货图表页显示股票账户的
            #   资金和持仓（用户 2026-11-05 截图 ✗）
            active_symbol = next(iter(self.tabs), '')
            payload = self.account_payload(
                symbol=active_symbol,
                key=self.account_key_for(f'chart:{active_symbol}'
                                         if active_symbol else ''))
            if active_symbol:
                payload['symbol'] = active_symbol
                payload['page'] = f'chart:{active_symbol}'
            self.push(payload)
        except Exception:                                        # noqa: BLE001
            ...
        self.push(self.trading_state(next(iter(self.tabs), '')))
        # ★ 换账户：关掉旧连接（主线程，api 也是主线程建的 ✓）并重订阅
        old_feed = getattr(self, '_old_feed_pending', None)
        self._old_feed_pending = None
        if old_feed is not None:
            try:
                old_feed.close()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 关闭旧行情源失败: {error!r}')
            self.push_log(
                f'已切换到账户：{account_fp_label(tuple(self._account_fp or ()))}'
                '（图表正在重新订阅）', 'success')
            self.push(_protocol.patch_toast(
                f'账户已切换：{account_fp_label(tuple(self._account_fp or ()))}',
                'success'))
            # 二级报价 / 买卖盘重新订阅（焦点按当前 tab 重算 ✓）
            seen = getattr(self, '_book_seen', None)
            if isinstance(seen, dict):
                seen.clear()
            self._book_at = 0.0
            self._push_book_watch(force=True)
        if self.tabs:
            # ★ 离线时打开的图要补数据，但**不要**在这里同步拉（用户实测：
            #   登录后界面卡 1~2 分钟 ✗）。这里只把状态标脏，`_refresh_tabs`
            #   下一拍各自全量重推 —— 每拍只处理一个 tab，界面保持响应 ✓
            for info in self.tabs.values():
                try:
                    self._reset_kline_state(info or {})
                except Exception:                            # noqa: BLE001
                    ...
            self.push_log('已连上行情：图表正在后台补齐数据…', 'info')

    def _run_connect(self) -> None:
        """在**主线程**建立行情连接（`TqApi` / `StockApi` 只能在创建线程用 ✓）

        * 登录框已推 `pending` 状态，这里同步连（tqsdk 连接通常 1~3 秒）；
        * 连上后把刷新任务交给 `_after_connect`（同一个线程 ✓）；
        * 失败只弹提示，不影响界面。
        """
        job = self._connect_pending
        self._connect_pending = None
        if not job:
            return
        kind, params = job
        self._login_busy = True
        # ★ 连接（tqsdk `TqApi(...)`）会阻塞 4~10 秒 → 先把"正在连接"刷到界面上，
        #   否则 Windows 直接给窗口标「未响应」（用户实测 ✗）
        try:
            self.push(_protocol.patch_login(kind, 'busy',
                                            text='正在连接，请稍候…'))
            pump = getattr(self, 'pump_events', None)
            if callable(pump):
                pump()
        except Exception:                                    # noqa: BLE001
            ...
        try:
            if kind == 'futures':
                # ★ 主线程建 api（tqsdk 只能在创建线程用 ✓）；合约清单已经
                #   改成读本地已下载的符号字典 → 不会再触发阻塞请求 ✓
                from tqsdk import (TqAccount, TqApi, TqAuth, TqKq,                  # noqa: I001
                                   TqMultiAccount)
                auth = TqAuth(params['username'], params['password'])
                # ★ 实盘登录时**同时挂快期模拟 + 实盘**：
                #   账户面板可切换，图表策略 / 策略实盘都跟随当前账户 ✓
                self._preferred_account_index = (
                    1 if params.get('real') else 0)
                if params.get('real'):
                    accounts = [
                        TqKq(),
                        TqAccount(params['broker'], params['account'],
                                  params['trade_password']),
                    ]
                    target = TqMultiAccount(accounts)
                else:
                    target = TqKq()
                api = TqApi(target, auth=auth)
                # ★ 登录后把**账户列表**记一行：多账户下"下单到底用哪个实例"
                #   全靠它对齐（排查"界面显示模拟、实际下到实盘" ✓）
                try:
                    inner = getattr(api, '_account', None)
                    rows = list(getattr(inner, '_account_list', None) or [])
                    names = []
                    for item in rows:
                        broker = str(getattr(item, 'broker_id', '') or '')
                        code = str(getattr(item, 'account_id', '') or '')
                        names.append(
                            f'{type(item).__name__}'
                            f'{"/" + broker if broker else ""}'
                            f'{"/" + code if code else ""}')
                    self.push_log(
                        f'账户列表：{type(target).__name__}'
                        f' → {", ".join(names) or "（单账户）"}', 'info')
                except Exception:                                # noqa: BLE001
                    ...
                self._real_account = bool(params.get('real'))
                # ★ 记一笔"本次登录带实盘"（判可用性用，不依赖 proxy api ✓）
                self._real_login = bool(params.get('real'))
                # 首选账户：**按身份**保留（重连后 `_account_list` 下标会变 ✓）
                preferred_identity = str(
                    params.get('_preferred_identity') or '')
                self._preferred_account_index = (
                    1 if params.get('real') else 0)
                # ★ 换账户：先记下旧 feed（**主线程**再 close，别跨线程碰 tqsdk ✗）
                old_feed = self.futures
                self.accounts = None
                feed = FuturesFeed(api, 'futures')
                self.futures = feed
                # ★ 新 feed 放最前，其余**同一类**的旧 feed 直接摘掉（不留僵尸 ✓）
                self.feeds = [feed] + [
                    item for item in self.feeds
                    if item is not old_feed and item is not feed
                    and getattr(item, 'kind', '') != 'futures']
                if old_feed is not None and old_feed is not feed:
                    self._old_feed_pending = old_feed
                # ★ 换账户 → 清掉按账户缓存的交易状态（详见 trading）✓
                self._account_fp = tuple(params.get('_fp') or ())
                for name in ('_book_focus', '_book_watch', '_book_seen',
                             '_book_cache'):
                    holder = getattr(self, name, None)
                    if isinstance(holder, dict):
                        holder.clear()
                self._book_at = 0.0
                self._reset_trade_caches()
                # 首选账户身份（换账户前选的是谁，重连后仍选谁 ✓）
                self._preferred_identity = preferred_identity or (
                    'sim' if not params.get('real') else '')
                # 新连接：清掉上一轮“空合约跳过”的缓存，允许自动重试 ✓
                try:
                    self._skip_markets.clear()
                    self._empty_rows_retry_at = 0.0
                except Exception:                            # noqa: BLE001
                    ...
                label = (f"实盘 {params['broker']} {params['account']}"
                         if params.get('real') else '快期模拟')
                self._after_connect_pending = (
                    'futures', f"天勤已连接：{params['username']}（{label}）")
            elif kind == 'crypto':
                # ★ 加密：**不需要账号**，只建后台线程 + 读磁盘合约缓存 ✓
                #   主线程只登记 feed；网络全在 feed 自己的 worker 里 ✗
                from .crypto import CryptoFeed, enabled_exchanges
                markets = {str(item).upper() for item in
                           (params.get('markets') or ['SPOT'])}
                exchanges = enabled_exchanges(
                    markets, proxy=str(params.get('proxy') or ''),
                    names=params.get('names'))
                if not exchanges:
                    raise RuntimeError(
                        '没有可用的加密交易所（检查 MINIBT_DESK_CRYPTO / '
                        '市场选择，或代理是否可通）')
                old_feed = self.cryptos
                feed = CryptoFeed(exchanges, ttl=float(params.get('ttl') or 0))
                self.cryptos = feed
                self.feeds = [feed] + [
                    item for item in self.feeds
                    if item is not old_feed and item is not feed
                    and getattr(item, 'kind', '') != 'crypto']
                if old_feed is not None and old_feed is not feed:
                    self._old_feed_pending = old_feed
                self._crypto_markets = tuple(sorted(markets))
                self._crypto_names = tuple(sorted(
                    str(item).lower() for item in (params.get('names')
                                                   or ['binance'])))
                self._crypto_proxy = str(params.get('proxy') or '')
                try:
                    self._skip_markets.clear()
                    self._empty_rows_retry_at = 0.0
                except Exception:                            # noqa: BLE001
                    ...
                names = ' / '.join(item.describe() for item in exchanges)
                self._after_connect_pending = (
                    'crypto', f'加密行情已连接：{names}（只读）')
            elif kind == 'ctp':
                # ★ 国内期货柜台：行情必连；交易是**可选骨架**（未联调默认关 ✓）
                from .ctp import CtpFeed, CtpMdClient, CtpTraderClient
                client = CtpMdClient(
                    front=params['front'], broker_id=params['broker_id'],
                    user_id=params['user_id'], password=params['password'],
                    flow_dir=str(params.get('flow_dir') or ''),
                    on_log=lambda text: self.push_log(text, 'info'))
                feed = CtpFeed(client, 'ctp',
                               broker_id=params['broker_id'],
                               user_id=params['user_id'],
                               front=params['front'])
                client.on_tick = feed.on_tick
                try:
                    client.start(timeout=12.0)
                except Exception:
                    try:
                        client.close()
                    except Exception:                        # noqa: BLE001
                        ...
                    raise
                # ---- 交易通道（可选；**未联调不算可用** ✓）----
                trade_enabled = bool(params.get('trade'))
                trader = None
                if trade_enabled:
                    trader = CtpTraderClient(
                        front=str(params.get('trade_front')
                                  or params['front']),
                        broker_id=params['broker_id'],
                        user_id=params['user_id'],
                        password=params['password'],
                        app_id=str(params.get('app_id') or ''),
                        auth_code=str(params.get('auth_code') or ''),
                        flow_dir=str(params.get('flow_dir') or ''),
                        on_log=lambda text: self.push_log(text, 'info'))
                    try:
                        trader.start(timeout=15.0)
                    except Exception as error:               # noqa: BLE001
                        self.push_log(
                            'CTP 交易登录失败（已降级为只读行情）：'
                            f'{error}', 'warning')
                        try:
                            trader.close()
                        except Exception:                    # noqa: BLE001
                            ...
                        trader = None
                        trade_enabled = False
                feed.trader = trader
                feed.trade_enabled = bool(trade_enabled
                                          and trader is not None)
                if feed.trade_enabled:
                    feed.api = trader
                old_feed = self.ctp
                self.ctp = feed
                self.feeds = [item for item in self.feeds
                              if item is not old_feed and item is not feed
                              and getattr(item, 'kind', '') != 'ctp']
                self.feeds.append(feed)
                self._reorder_feeds()        # 默认天勤在前、CTP 兜底 ✓
                if old_feed is not None and old_feed is not feed:
                    self._old_feed_pending = old_feed
                feed.warm()                  # 合约清单后台加载（磁盘缓存优先 ✓）
                try:
                    self._skip_markets.clear()
                    self._empty_rows_retry_at = 0.0
                except Exception:                            # noqa: BLE001
                    ...
                label = (f'CTP 行情已连接：{params["user_id"]}'
                         f'（{params["front"]}）')
                self._after_connect_pending = ('ctp', label)
            elif kind == 'xtp':
                # ★ XTP：标准 CTP 主进程 + XTP 子进程网关 → 一个窗口同时
                #   连 SimNow 和 XTP；XTP 模式下才直接进主进程 ✓
                from .ctp import runtime_mode
                kwargs = {
                    'front': str(params.get('trade_front')
                              or params.get('front') or ''),
                    'broker_id': str(params.get('broker_id') or ''),
                    'user_id': params['user_id'],
                    'password': params['password'],
                    'app_id': str(params.get('app_id') or ''),
                    'auth_code': str(params.get('auth_code') or ''),
                    'flow_dir': str(params.get('flow_dir') or ''),
                    'exchange_map': dict(params.get('exchange_map') or {}),
                    'label': 'XTP 账户（中泰）', 'simulated': True,
                    'on_log': lambda text: self.push_log(text, 'info')}
                if runtime_mode() == 'xtp':
                    from .ctp import CtpTraderClient
                    trader = CtpTraderClient(**kwargs)
                else:
                    from .ctp.gateway import GatewayTrader
                    trader = GatewayTrader(runtime='xtp', **kwargs)
                try:
                    trader.start(timeout=15.0)
                except Exception:
                    try:
                        trader.close()
                    except Exception:                        # noqa: BLE001
                        ...
                    raise
                old_trader = self.stock_trader
                self.stock_trader = trader
                if old_trader is not None and old_trader is not trader:
                    try:
                        old_trader.close()
                    except Exception:                        # noqa: BLE001
                        ...
                label = (f'XTP 交易已连接：{params["user_id"]}'
                         '（行情仍用富途 ✓）')
                self._after_connect_pending = ('xtp', label)
            else:
                from ..stock_api import StockApi
                # ★ 模拟盘一定要连**富途官方模拟账户**（`trd_env=SIMULATE`）：
                #   以前"启用交易"没勾就退回本地记账 → 持仓 / 权益和富途 App
                #   对不上（用户 2026-11-06 截图 ✗）。模拟盘不涉及真钱 ✓
                trade_env = str(params.get('trd_env') or 'SIMULATE').upper()
                want_trade = (bool(params.get('trade'))
                              or trade_env == 'SIMULATE')
                api = StockApi(host=params['host'], port=params['port'],
                               trade=want_trade,
                               trd_env=trade_env,
                               trd_market=str(params.get('trd_market')
                                              or 'CN'),
                               sim_account='desk')
                feed = StockFeed(api, 'stocks')
                self.stocks = feed
                self.feeds.append(feed)
                self._after_connect_pending = (
                    'stocks', f"富途行情已连接：{params['host']}:{params['port']}")
        except KeyboardInterrupt:                                 # pragma: no cover
            raise
        except BaseException as error:                            # noqa: BLE001
            # ★ tqsdk 认证失败会 `sys.exit(1)`（SystemExit）——必须一起兜住，
            #   否则登录线程静默死掉、界面只显示"正在连接"（用户实测 ✗）
            text = str(error) or repr(error)
            if kind == 'futures':
                self._login_failed(
                    'futures', f'天勤登录失败：{text}'
                    '（密码错误 / 账号在别处登录 / 网络 / tqsdk 是否安装 ✓）')
            elif kind == 'xtp':
                self._login_failed('xtp', f'XTP 交易连接失败：{text}')
            elif kind == 'ctp':
                self._login_failed('ctp', f'CTP 连接失败：{text}')
            else:
                self._login_failed(
                    'stocks', f'股票连接失败：{text}（先启动并登录 FutuOpenD ✓）')
        finally:
            self._login_busy = False

    def _run_after_connect(self) -> None:
        """登录线程建好 api → 主线程这里统一刷新（**不要**在登录线程里调 tqsdk ✗）"""
        job = self._after_connect_pending
        self._after_connect_pending = None
        if not job:
            return
        self._login_busy = False          # 主线程接管 api ✓
        kind, text = job
        try:
            self._after_connect(kind, text)
        except Exception as error:                               # noqa: BLE001
            where = getattr(self, '_tick_step', '') or '?'
            self.push_log(f'刷新失败（{where}）：{error!r}', 'error')
            self.push(_protocol.patch_toast(
                f'已连接，但刷新界面失败：{error!r}', 'warning'))

    def _on_connect_futures(self, payload) -> None:
        """登录天勤（快期模拟 / 实盘）—— 离线启动后也能接入 ✓"""
        payload = payload or {}
        username = str(payload.get('username') or '').strip()
        password = str(payload.get('password') or '')
        real = bool(payload.get('real'))
        broker = str(payload.get('broker') or '').strip()
        account = str(payload.get('account') or '').strip()
        trade_password = str(payload.get('trade_password') or '')
        auto_login = (bool(payload.get('auto_login')) and not real
                      and bool(payload.get('remember')))
        # ★ 先落盘已填内容（用户名 / 实盘 / 期货公司 / 资金账号）→ 下次预填 ✓
        #   （交易密码不进 prefs，见 `user_prefs.LOGIN_FIELDS` ✓）
        self._login_saved('futures', {
            'username': username, 'remember': bool(payload.get('remember')),
            'real': real, 'broker': broker, 'account': account,
            'auto_login': auto_login,
            'password': password if payload.get('remember') else '',
        })
        # ★ 落盘后把"记住的内容"推回前端 → 再打开登录框一定有数据 ✓
        self.push(_protocol.patch_login('futures', 'info',
                                        saved=self.login_payload('futures')))
        if not username:
            self._login_failed('futures', '请填写天勤**用户名**（手机号 / 邮箱）')
            return
        if not password:
            self._login_failed('futures', '请填写天勤**登录密码**')
            return
        if real:
            missing = []
            if not broker:
                missing.append('期货公司')
            if not account:
                missing.append('资金账号')
            if not trade_password:
                missing.append('交易密码（每次都要输入）')
            if missing:
                self._login_failed(
                    'futures',
                    '实盘账户缺少：' + ' / '.join(missing) + '，请补齐后再登录')
                return
        new_fp = account_fingerprint({'username': username, 'real': real,
                                      'broker': broker, 'account': account})
        if self.futures is not None and self.futures.available():
            if new_fp == tuple(self._account_fp or ()):
                # ★ 同一组账户 → 不再重连（用户 2026-11-05 确认的规则 ✓）
                #   但仍按本次登录方式对齐默认账户（幂等 ✓）
                self._real_login = bool(real)
                self._apply_futures_login_default_account(bool(real))
                self.push(_protocol.patch_login(
                    'futures', 'ok', ok=True,
                    text=f'已是当前账户：{account_fp_label(new_fp)}'
                         '（无需重复登录）'))
                self.push(self.account_kind_payload())
                if self._home_active:
                    self.push({'type': 'home_account',
                               'account': self.home_account()})
                self.push_log('登录信息未变化，保持当前连接', 'info')
                return
            switch = True
            self.push_log(
                f'切换天勤账户：{account_fp_label(tuple(self._account_fp or ()))}'
                f' → {account_fp_label(new_fp)}', 'info')
        else:
            switch = False
        login_values = {
            'username': username, 'password': password,
            'remember': bool(payload.get('remember')),
            'real': real, 'broker': broker, 'account': account,
            'auto_login': auto_login,
            'trade_password': trade_password,
        }
        login_values['_fp'] = new_fp
        login_values['_switch'] = switch
        # 换账户前把"当前选中的账户"记下来 → 重连后按身份恢复 ✓
        login_values['_preferred_identity'] = self.current_account_identity()
        self._login_futures = dict(login_values)
        self._login_saved('futures', login_values)
        self.push(_protocol.patch_login('futures', 'pending',
                                        text='正在登录天勤…（首次连接要 3~10 秒）'))
        self.push_log(f'正在登录天勤：{username}', 'info')
        # ★ **必须建在主线程**：tqsdk 的 TqApi 只能在创建它的线程里用，
        #   `close()` 还不能在协程里调用（用户实测：登录后数据不更新 +
        #   「不能在协程中调用 close」✗）。这里只登记，真正连接由 tick 执行 ✓
        # ★ 连带指纹 / 切换标记 / 首选账户身份一起交给登录线程 ✓
        self._connect_pending = ('futures', dict(login_values))

    def _on_connect_xtp(self, payload) -> None:
        """连接 XTP 股票柜台（**只做交易**；行情仍用富途 ✓）

        XTP 通过 openctp 的 CTPAPI 兼容动态库接入 —— 代码就是 CTP 交易客户端，
        只是前置 / 账号换成 XTP 的（见 `python -m minibt.desk.ctp.xtp status`）。
        """
        payload = dict(payload or {})
        payload['profile'] = 'xtp'
        # 标准 CTP 模式下自动走 XTP 子进程网关；XTP 模式下直接连 ✓
        from .ctp.profiles import apply_defaults, profile
        data = apply_defaults(payload)
        entry = profile('xtp')
        user_id = str(data.get('user_id') or '').strip()
        password = str(data.get('password') or '')
        front = str(data.get('trade_front') or data.get('front') or '').strip()
        # 旧版 XTP 预设是 6101；XTP 3.0 仿真交易网关是 6104 ✓
        if front.rstrip('/').endswith(':6101'):
            front = front.rstrip('/')[:-5] + ':6104'
            data['trade_front'] = front
        broker_id = str(data.get('broker_id') or '').strip()
        flow_dir = str(data.get('flow_dir') or '').strip()
        exchange_map = str(data.get('exchange_map') or '').strip()
        app_id = str(data.get('app_id') or '').strip()
        auth_code = str(data.get('auth_code') or '').strip()
        remember = bool(data.get('remember'))
        missing = []
        if not front:
            missing.append('交易前置')
        if not user_id:
            missing.append('投资者账号')
        if not password:
            missing.append('密码')
        if entry['broker_required'] and not broker_id:
            missing.append('经纪商代码')
        if missing:
            self._login_failed('xtp', 'XTP 缺少：' + ' / '.join(missing))
            return
        self._login_saved('xtp', {
            'profile': entry['key'], 'front': str(data.get('front') or ''),
            'trade_front': front, 'broker_id': broker_id,
            'user_id': user_id, 'flow_dir': flow_dir,
            'exchange_map': exchange_map, 'app_id': app_id,
            'auth_code': auth_code, 'remember': remember,
            'password': password if remember else ''})
        self.push(_protocol.patch_login('xtp', 'info',
                                        saved=self.login_payload('xtp')))
        if (self.stock_trader is not None
                and getattr(self.stock_trader, 'connected', False)
                and str(getattr(self.stock_trader, 'user_id', '')) == user_id
                and str(getattr(self.stock_trader, 'front', '')) == front):
            self.push(_protocol.patch_login(
                'xtp', 'ok', ok=True,
                text='XTP 交易已经连上了（无需重复连接）'))
            return
        if self.stock_trader is not None:
            try:
                self.stock_trader.close()
            except Exception:                                # noqa: BLE001
                ...
            self.stock_trader = None
        mapping = {}
        for item in exchange_map.replace('，', ',').split(','):
            if ':' in item:
                key, _, value = item.partition(':')
                mapping[key.strip().upper()] = value.strip()
        self.push(_protocol.patch_login('xtp', 'pending',
                                        text='正在连接 XTP 交易…'))
        self.push_log(f'正在连接 XTP 交易：{user_id} @ {front}', 'info')
        self._connect_pending = ('xtp', {
            'profile': entry['key'], 'front': str(data.get('front') or ''),
            'trade_front': front, 'broker_id': broker_id,
            'user_id': user_id, 'password': password,
            'flow_dir': flow_dir, 'exchange_map': mapping,
            'app_id': app_id, 'auth_code': auth_code})

    def _on_test_xtp(self, payload) -> None:
        """「测试连接」：只测交易登录（几秒），不落盘任何状态 ✓"""
        payload = dict(payload or {})
        payload['profile'] = 'xtp'
        from .ctp import runtime_mode
        from .ctp.profiles import apply_defaults
        data = apply_defaults(payload)
        front = str(data.get('trade_front') or data.get('front') or '').strip()
        if front.rstrip('/').endswith(':6101'):
            front = front.rstrip('/')[:-5] + ':6104'
        user_id = str(data.get('user_id') or '').strip()
        password = str(data.get('password') or '')
        broker_id = str(data.get('broker_id') or '').strip()
        flow_dir = str(data.get('flow_dir') or '').strip()
        app_id = str(data.get('app_id') or '').strip()
        auth_code = str(data.get('auth_code') or '').strip()
        self.push(_protocol.patch_login('xtp', 'test',
                                        text='正在测试 XTP 交易登录…'))

        def work() -> None:
            if runtime_mode() == 'xtp':
                from .ctp import CtpTraderClient
                trader = CtpTraderClient(
                    front=front, broker_id=broker_id,
                    user_id=user_id, password=password,
                    app_id=app_id, auth_code=auth_code,
                    flow_dir=flow_dir,
                    label='XTP 账户（中泰）', simulated=True)
            else:
                from .ctp.gateway import GatewayTrader
                trader = GatewayTrader(
                    runtime='xtp', front=front, broker_id=broker_id,
                    user_id=user_id, password=password,
                    app_id=app_id, auth_code=auth_code,
                    flow_dir=flow_dir,
                    label='XTP 账户（中泰）')
            try:
                trader.start(timeout=15.0)
                self.push(_protocol.patch_login(
                    'xtp', 'test', ok=True,
                    text='XTP 交易登录成功（行情仍用富途）'))
            except Exception as error:                       # noqa: BLE001
                self.push(_protocol.patch_login(
                    'xtp', 'test', ok=False,
                    text=f'XTP 交易连接失败：{error}'))
            finally:
                try:
                    trader.close()
                except Exception:                            # noqa: BLE001
                    ...

        threading.Thread(target=work, daemon=True,
                         name='desk-test-xtp').start()

    def _on_connect_ctp(self, payload) -> None:
        """连接国内期货柜台（CTP）的**行情** ✓

        行情优先级：默认**天勤优先**（`feed_priority_futures='futures,ctp'`），
        CTP 只作为第二路 / 没有天勤账号时的兜底；下单 / 持仓本版不接 ✓
        """
        payload = payload or {}
        from .ctp import runtime_mode
        if runtime_mode() == 'xtp':
            self._login_failed(
                'ctp', '当前是 XTP 运行环境（XTP 动态库），不能连标准 CTP；'
                '请关闭后双击 run_desk_ctp.cmd 重新启动')
            return
        front = str(payload.get('front') or '').strip()
        broker_id = str(payload.get('broker_id') or '').strip()
        user_id = str(payload.get('user_id') or '').strip()
        password = str(payload.get('password') or '')
        flow_dir = str(payload.get('flow_dir') or '').strip()
        remember = bool(payload.get('remember'))
        trade = bool(payload.get('trade'))
        trade_front = str(payload.get('trade_front') or '').strip()
        app_id = str(payload.get('app_id') or '').strip()
        auth_code = str(payload.get('auth_code') or '').strip()
        if trade and not trade_front:
            trade_front = front            # 部分柜台行情 / 交易同一前置 ✓
        missing = []
        if not front:
            missing.append('行情前置地址')
        if not broker_id:
            missing.append('经纪商代码')
        if not user_id:
            missing.append('投资者账号')
        if not password:
            missing.append('密码')
        if missing:
            self._login_failed('ctp', 'CTP 缺少：' + ' / '.join(missing))
            return
        self._login_saved('ctp', {
            'front': front, 'broker_id': broker_id, 'user_id': user_id,
            'flow_dir': flow_dir, 'remember': remember,
            'trade': trade, 'trade_front': trade_front,
            'app_id': app_id, 'auth_code': auth_code,
            'password': password if remember else ''})
        self.push(_protocol.patch_login('ctp', 'info',
                                        saved=self.login_payload('ctp')))
        if self.ctp is not None and self.ctp.available():
            same = (str(getattr(self.ctp, 'front', '')) == front
                    and str(getattr(self.ctp, 'broker_id', '')) == broker_id
                    and str(getattr(self.ctp, 'user_id', '')) == user_id)
            if same:
                self.push(_protocol.patch_login(
                    'ctp', 'ok', ok=True,
                    text='CTP 行情已经连上了（无需重复连接）'))
                return
            try:
                self.ctp.close()
            except Exception:                                # noqa: BLE001
                ...
            self.feeds = [feed for feed in self.feeds
                          if feed is not self.ctp]
            self.ctp = None
        self.push(_protocol.patch_login('ctp', 'pending',
                                        text='正在连接 CTP 行情…'))
        self.push_log(f'正在连接 CTP 行情：{user_id} @ {front}', 'info')
        self._connect_pending = ('ctp', {
            'front': front, 'broker_id': broker_id, 'user_id': user_id,
            'password': password, 'flow_dir': flow_dir,
            'trade': trade, 'trade_front': trade_front,
            'app_id': app_id, 'auth_code': auth_code})

    def _on_test_ctp(self, payload) -> None:
        """「测试连接」：真连一次（登录 + 查合约数），然后立刻断开 ✓"""
        payload = payload or {}
        from .ctp import runtime_mode
        if runtime_mode() == 'xtp':
            self.push(_protocol.patch_login(
                'ctp', 'test', ok=False,
                text='当前是 XTP 运行环境，不能连标准 CTP；'
                     '请用 run_desk_ctp.cmd 重启'))
            return
        front = str(payload.get('front') or '').strip()
        broker_id = str(payload.get('broker_id') or '').strip()
        user_id = str(payload.get('user_id') or '').strip()
        password = str(payload.get('password') or '')
        flow_dir = str(payload.get('flow_dir') or '').strip()
        self.push(_protocol.patch_login('ctp', 'test',
                                        text='正在测试 CTP 行情…'))

        trade = bool(payload.get('trade'))
        trade_front = str(payload.get('trade_front') or '').strip() or front
        app_id = str(payload.get('app_id') or '').strip()
        auth_code = str(payload.get('auth_code') or '').strip()

        def work() -> None:
            from .ctp import CtpError, CtpMdClient, CtpTraderClient
            client = CtpMdClient(front=front, broker_id=broker_id,
                                 user_id=user_id, password=password,
                                 flow_dir=flow_dir)
            trader = None
            try:
                client.start(timeout=10.0)
                items = client.query_instruments(timeout=20.0)
                if trade:
                    trader = CtpTraderClient(
                        front=trade_front, broker_id=broker_id,
                        user_id=user_id, password=password,
                        app_id=app_id, auth_code=auth_code,
                        flow_dir=flow_dir)
                    trader.start(timeout=15.0)
                sample = ''
                for item in items:
                    if str(item.get('ProductClass') or '1') == '1':
                        sample = str(item.get('InstrumentID') or '')
                        break
                text = f'CTP 连接成功：{len(items)} 个合约'
                if sample:
                    text += f'（样例 {sample}）'
                if trade:
                    text += ' · 交易登录成功（未联调，先别下真单）'
                self.push(_protocol.patch_login('ctp', 'test', ok=True,
                                                text=text))
            except (CtpError, Exception) as error:           # noqa: BLE001
                self.push(_protocol.patch_login(
                    'ctp', 'test', ok=False,
                    text=f'CTP 连接失败：{error}'))
            finally:
                for closer in (trader, client):
                    if closer is None:
                        continue
                    try:
                        closer.close()
                    except Exception:                        # noqa: BLE001
                        ...

        threading.Thread(target=work, daemon=True,
                         name='desk-test-ctp').start()

    def _on_connect_crypto(self, payload) -> None:
        """连接加密行情（币安；**只读**，不需要 API Key ✓）

        参数：``markets``（``SPOT`` / ``UM`` / ``CM``）、``proxy``、``ttl``。
        连上后由 `CryptoFeed` 的后台线程拉 exchangeInfo / ticker / K 线，
        desk 主线程只读缓存 → 不卡界面 ✓
        """
        payload = payload or {}
        raw_markets = payload.get('markets') or ['SPOT']
        if isinstance(raw_markets, str):
            raw_markets = [item for item in raw_markets.split(',') if item]
        markets = sorted({str(item).upper() for item in raw_markets
                          if str(item).upper() in ('SPOT', 'UM', 'CM')})
        if not markets:
            markets = ['SPOT']
        raw_names = payload.get('exchanges')
        if raw_names is None:
            raw_names = payload.get('names')
        if isinstance(raw_names, str):
            raw_names = [item for item in raw_names.split(',') if item]
        from .crypto import FACTORIES
        names = [str(item).strip().lower() for item in (raw_names or [])
                 if str(item).strip().lower() in FACTORIES]
        names = sorted(set(names)) or ['binance']
        proxy = str(payload.get('proxy') or '').strip()
        try:
            ttl = float(payload.get('ttl') or 0)
        except (TypeError, ValueError):
            ttl = 0.0
        # ★ 先落盘（市场 / 代理）→ 下次打开登录框预填 ✓（没有密码要存）
        self._login_saved('crypto', {'exchanges': ','.join(names),
                                     'markets': ','.join(markets),
                                     'proxy': proxy})
        self.push(_protocol.patch_login('crypto', 'info',
                                        saved=self.login_payload('crypto')))
        if self.cryptos is not None and self.cryptos.available():
            same = (tuple(sorted(getattr(self, '_crypto_markets', ())))
                    == tuple(markets)
                    and tuple(sorted(getattr(self, '_crypto_names', ())))
                    == tuple(names)
                    and str(getattr(self, '_crypto_proxy', '')) == proxy)
            if same:
                self.push(_protocol.patch_login(
                    'crypto', 'ok', ok=True,
                    text='加密行情已经连上了（无需重复连接）'))
                return
            # 换市场 / 换代理 → 先关旧连接，再按新参数重连 ✓
            try:
                self.cryptos.close()
            except Exception:                                # noqa: BLE001
                ...
            self.feeds = [feed for feed in self.feeds
                          if feed is not self.cryptos]
            self.cryptos = None
        self.push(_protocol.patch_login(
            'crypto', 'pending',
            text=f'正在连接加密行情（{", ".join(markets)}）…'))
        self.push_log(f'正在连接加密行情：{", ".join(markets)}'
                      f'{"（代理 " + proxy + "）" if proxy else ""}', 'info')
        self._connect_pending = ('crypto', {'markets': markets,
                                            'names': names,
                                            'proxy': proxy, 'ttl': ttl})

    def _on_test_crypto(self, payload) -> None:
        """「测试连接」：拉一次合约清单 + 一条报价（几秒出结果 ✓）"""
        payload = payload or {}
        raw_markets = payload.get('markets') or ['SPOT']
        if isinstance(raw_markets, str):
            raw_markets = [item for item in raw_markets.split(',') if item]
        markets = sorted({str(item).upper() for item in raw_markets
                          if str(item).upper() in ('SPOT', 'UM', 'CM')})
        self.push(_protocol.patch_login('crypto', 'test', text='正在测试币安…'))

        raw_names = payload.get('exchanges') or payload.get('names')
        if isinstance(raw_names, str):
            raw_names = [item for item in raw_names.split(',') if item]

        def work() -> None:
            from .crypto import enabled_exchanges
            try:
                exchanges = enabled_exchanges(markets or {'SPOT'},
                                              names=raw_names)
            except Exception as error:                       # noqa: BLE001
                self.push(_protocol.patch_login(
                    'crypto', 'test', ok=False, text=f'初始化失败：{error!r}'))
                return
            if not exchanges:
                self.push(_protocol.patch_login(
                    'crypto', 'test', ok=False,
                    text='没有可用的交易所（MINIBT_DESK_CRYPTO 为空？）'))
                return
            lines = []
            ok = False
            for exchange in exchanges:
                try:
                    items = exchange.refresh_instruments()
                except Exception as error:                   # noqa: BLE001
                    lines.append(f'{exchange.describe()} 失败：{error}')
                    continue
                sample = items[0]['native'] if items else ''
                last = ''
                if sample:
                    data = exchange.fetch_tickers([sample])
                    raw = data.get(sample) or {}
                    last = str(raw.get('lastPrice') or '')
                if items:
                    ok = True
                lines.append(f'{exchange.describe()} {len(items)} 个合约'
                             + (f'（{sample} = {last}）' if last else ''))
            self.push(_protocol.patch_login(
                'crypto', 'test', ok=ok, text='；'.join(lines)[:300]))

        threading.Thread(target=work, daemon=True,
                         name='desk-test-crypto').start()

    def _on_connect_stocks(self, payload) -> None:
        """连接富途 OpenD 网关（不需要账号，只要网关开着 ✓）"""
        payload = payload or {}
        host = str(payload.get('host') or '').strip() or self.FUTU_HOST
        try:
            port = int(payload.get('port') or self.FUTU_PORT)
        except (TypeError, ValueError):
            self._login_failed('stocks', '网关端口要是数字 ✓')
            return
        trd_env = str(payload.get('trd_env') or 'SIMULATE').upper()
        if trd_env not in ('SIMULATE', 'REAL'):
            trd_env = 'SIMULATE'
        # ★ 模拟盘**始终**连富途官方模拟账户（不涉及真钱；不勾"启用交易"
        #   也要读它的持仓 / 权益，否则和富途 App 对不上 ✗ 用户 2026-11-06）
        trade = bool(payload.get('trade')) or trd_env == 'SIMULATE'
        trd_market = str(payload.get('trd_market') or 'CN').upper()
        if trd_market not in ('CN', 'HK', 'US', 'JP'):
            trd_market = 'CN'
        # ★ **先落盘**再判断要不要重连：以前"已经连上了"直接 return，
        #   改了交易环境 / 市场 / 启用交易却没保存（用户 2026-11-06 ✗）
        self._login_saved('stocks', {
            'host': host, 'port': port, 'trade': bool(payload.get('trade')),
            'trd_env': trd_env, 'trd_market': trd_market})
        self.push(_protocol.patch_login('stocks', 'info',
                                        saved=self.login_payload('stocks')))
        if self.stocks is not None and self.stocks.available():
            api = getattr(self.stocks, 'api', None)
            same = (bool(getattr(api, '_trade_enabled', False)) == trade
                    and str(getattr(api, '_trd_env', '') or '').upper()
                    == trd_env
                    and (not trade or str(getattr(api, 'trd_market', '')
                                          or '').upper() == trd_market))
            if same:
                self.push(_protocol.patch_login(
                    'stocks', 'ok', ok=True,
                    text='股票行情已经连上了（无需重复连接）'))
                return
            # ★ 已连行情 / 别的市场 → 先关旧连接，再按新参数重连
            try:
                self.stocks.close()
            except Exception:                                # noqa: BLE001
                ...
            try:
                self.feeds = [feed for feed in self.feeds
                              if feed is not self.stocks]
            except Exception:                                # noqa: BLE001
                ...
            self.stocks = None
            self.accounts = None
            self.trader = None
        self.push(_protocol.patch_login(
            'stocks', 'pending',
            text=f'正在连接 FutuOpenD {host}:{port}'
                 f'（交易：{trd_env if trade else "关闭"}'
                 f'，市场：{trd_market}）…'))
        self.push_log(f'正在连接 FutuOpenD：{host}:{port}'
                      f'（trade={trade}, env={trd_env}, '
                      f'market={trd_market}）', 'info')
        # ★ 同样交给主线程（StockApi 的 futu 上下文不是线程安全的 ✓）
        self._connect_pending = ('stocks', {
            'host': host, 'port': port, 'trade': trade,
            'trd_env': trd_env, 'trd_market': trd_market})

    def _on_test_futu(self, payload) -> None:
        """「测试连接」：只探端口（不建行情上下文，几毫秒出结果 ✓）"""
        payload = payload or {}
        host = str(payload.get('host') or '').strip() or self.FUTU_HOST
        try:
            port = int(payload.get('port') or self.FUTU_PORT)
        except (TypeError, ValueError):
            port = self.FUTU_PORT
        self.push(_protocol.patch_login('stocks', 'test',
                                        text=f'正在检测 {host}:{port} …'))

        def work() -> None:
            import socket
            try:
                with socket.create_connection((host, port), timeout=3):
                    ...
            except OSError as error:
                self.push(_protocol.patch_login(
                    'stocks', 'test', ok=False,
                    text=f'连不上 {host}:{port}（{error}）'
                         '（请先启动并登录 FutuOpenD）'))
                return
            self.push(_protocol.patch_login(
                'stocks', 'test', ok=True,
                text=f'网关可用：{host}:{port} → 可以点「连接」✓'))

        threading.Thread(target=work, daemon=True,
                         name='desk-test-futu').start()

    def _check_login_state(self) -> None:
        """交易连接从「好」变「断」→ 推一条（规则可关 ✓）"""
        now = time.monotonic()
        if now - float(getattr(self, '_conn_at', 0.0)) < self.CONN_EVERY:
            return
        self._conn_at = now
        if not getattr(self, 'trading', False):
            return
        ops = self.ops_view()
        if ops is None:
            return
        rule = ops.alert_rules.get('login_lost')
        if not rule or not rule.get('enabled'):
            return
        symbol = next(iter(self.tabs), '')
        try:
            trader = self.trading_view()
            ready = bool(trader is not None and trader.ready(symbol))
        except Exception:                                    # noqa: BLE001
            ready = False
        state = getattr(self, '_conn_state', None)
        self._conn_state = ready
        if state is True and not ready:
            ops.notify_rule(
                'login_lost', '交易连接掉线',
                f'{symbol or "账户"} 的交易连接断了（下单会失败，重新登录一下）',
                key='trading')



    COMMANDS: ClassVar[dict[str, str]] = {
        'login_info': '_on_login_info',
        'login_save': '_on_login_save',
        'connect_futures': '_on_connect_futures',
        'connect_stocks': '_on_connect_stocks',
        'connect_crypto': '_on_connect_crypto',
        'test_crypto': '_on_test_crypto',
        'connect_ctp': '_on_connect_ctp',
        'test_ctp': '_on_test_ctp',
        'connect_xtp': '_on_connect_xtp',
        'test_xtp': '_on_test_xtp',
        'test_futu': '_on_test_futu',
    }

def account_fingerprint(values: dict[str, Any]) -> tuple:
    """天勤**账户指纹**：`(天勤用户名, 期货公司, 资金账号)` ✓

    * 天勤用户名（`TqAuth`）决定"模拟账户"身份（`TqKq` 跟随用户名）；
    * `broker_id + account_id` 决定"实盘账户"身份；
    * 只登录模拟 → 实盘部分是空串。

    判定规则（用户 2026-11-05 确认）：**任一段不同**就算"换了账户"
    （例如原来只有模拟、现在加了实盘 → 不同 ✓）。
    """
    values = values or {}
    username = str(values.get('username') or '').strip()
    if not bool(values.get('real')):
        return (username, '', '')
    return (username,
            str(values.get('broker') or '').strip(),
            str(values.get('account') or '').strip())


def account_fp_label(fp: tuple) -> str:
    """指纹 → 人话（「模拟 u」/「模拟 u + 实盘 B/A」）✓"""
    username, broker, code = (list(fp) + ['', '', ''])[:3]
    if not username:
        return '未连接'
    text = f'模拟 {username}'
    if broker or code:
        text += f' + 实盘 {broker}/{code}'.rstrip('/')
    return text

