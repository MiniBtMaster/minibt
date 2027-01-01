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
from . import symbols as _symbols
from .feeds import FuturesFeed, StockFeed, api_lock, pick_feed
from .i18n import LocalizedText, t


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
                    'proxy': value.get('proxy'),
                    'ttl': value.get('ttl'),
                    'auto_login': bool(value.get('auto_login'))})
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

    def _login_failed(self, kind: str, text: Any) -> None:
        """登录失败：登录框 + 运行日志 + toast + **模态弹窗**都说清楚 ✓

        用户 2026-11-05：实盘登录没选期货公司，连不上却"没有任何提醒"
        → 连试几次都失败。现在失败一定弹一个模态框（要先看到才会去改）✓
        """
        msg: Any = (text if isinstance(text, LocalizedText)
                    else (str(text or '') or '登录失败（原因未知）'))
        self.push(_protocol.patch_login(kind, 'error', ok=False, text=msg))
        self.push_log(str(msg), 'error')
        self.push(_protocol.patch_toast(msg, 'error'))
        title = ({'futures': '期货登录失败', 'stocks': '股票连接失败',
                  'crypto': '加密行情连接失败',
                  'ctp': 'CTP 连接失败',
                  'xtp': 'XTP 交易连接失败'}.get(kind)
                 or '连接失败')
        try:
            self.push_alert(title, msg,
                            detail=self._login_hint(kind, str(msg)), level='error')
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
        # ★ 登录前就已恢复的图表页：自动写的 kq 默认 key 要跟着登录默认改 ✓
        #   （用户手选过的页 / 格不覆盖）
        try:
            self._apply_login_default_keys(key)
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 同步登录默认账户失败: {error!r}')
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

    def _retire_feed(self, old) -> None:
        """安全关闭旧行情源：绝不与后台行情泵线程并发 `close()` ✓"""
        if old is None:
            return
        api = getattr(old, 'api', None)
        if api is None:
            return
        lock = api_lock(api)
        acquired = False
        try:
            acquired = lock.acquire(timeout=0.25)
        except Exception:                                    # noqa: BLE001
            acquired = False
        if not acquired:
            # 行情泵正在这条旧连接里 wait_update（或它卡住了）→ 交给泵线程
            # 在释放锁后自行关闭；主线程绝不能在锁外 close 抢跑 ✗
            queue = getattr(self, '_retired_feeds', None)
            if not isinstance(queue, list):
                queue = self._retired_feeds = []
            if old not in queue:
                queue.append(old)
            try:
                self.push_log('旧天勤连接仍在被行情泵使用，稍后自动关闭', 'warning')
            except Exception:                                # noqa: BLE001
                ...
            return
        try:
            old.close()
        except Exception as error:                               # noqa: BLE001
            try:
                self.push_log(f'关闭旧天勤连接失败：{error!r}', 'warning')
            except Exception:                                    # noqa: BLE001
                ...
        finally:
            if acquired and lock is not None:
                try:
                    lock.release()
                except Exception:                                # noqa: BLE001
                    ...

    def _close_retired_feeds(self) -> None:
        """行情泵每次循环顺手回收已摘下来的旧连接（非阻塞）✓"""
        queue = getattr(self, '_retired_feeds', None)
        if not isinstance(queue, list) or not queue:
            return
        remain = []
        for old in list(queue):
            api = getattr(old, 'api', None)
            if api is None:
                continue
            lock = api_lock(api)
            acquired = False
            try:
                acquired = lock.acquire(blocking=False)
            except Exception:                                    # noqa: BLE001
                acquired = False
            if not acquired:
                remain.append(old)
                continue
            try:
                old.close()
            except Exception:                                # noqa: BLE001
                ...
            finally:
                try:
                    lock.release()
                except Exception:                                # noqa: BLE001
                    ...
        self._retired_feeds = remain

    def _close_old_futures_connection(self) -> None:
        """新天勤连接建好后立刻关旧 TqApi（避免同账号双会话抢行情）✓

        用户 2026-12-31 实测：重连后右侧行情源 live、账户推送正常，但
        行情报价 / K 线只拿到登录瞬间快照就冻结。旧连接在新连接建立后
        仍保持登录到下一拍 `_after_connect` 才关，同账号双会话会干扰
        新连接 md 行情订阅。这里在新 `TqApi` 成功后马上关旧连接；若
        新连接失败则不会走到这里，旧连接仍保留（不把用户踢下线）✓
        """
        old = getattr(self, 'futures', None)
        if old is None:
            return
        self._retire_feed(old)

    def _after_connect(self, kind: str, text: str,
                       recovered: bool = False) -> None:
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
        try:
            self._note_feed_health(kind, 'live', scope='source')
        except Exception:                                    # noqa: BLE001
            ...
        if recovered:
            text = f'已恢复：{text}'
        if kind == 'futures':
            # ★ 刷新中国期货节假日表（后台线程，失败不影响连接）：
            #   节假日没有新行情，不能把“休市无数据”误判为连接僵死而重连 ✓
            try:
                from . import cn_holidays as _cn_holidays
                _cn_holidays.ensure_loaded_async()
            except Exception:                                    # noqa: BLE001
                ...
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
        # ★ 行情源集合变了（例如刚登录加密 / 换账户）→ 允许下一次搜索
        #   重新跑增量索引，把新行情源的合约补进全市场索引 ✓
        self._symbol_refresh_at = 0.0
        self.push(_protocol.patch_markets(self.market_map()))
        # ★ 右侧「行情源状态」立刻变成 live / 刷新（固定 5 个登录接口）✓
        try:
            self._on_market_sources({})
        except Exception:                                        # noqa: BLE001
            ...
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
            #   → 每个打开的实时页各自推一份（含账户目录）✓
            self._push_all_account_panels()
        except Exception:                                        # noqa: BLE001
            ...
        self.push(self.trading_state(next(iter(self.tabs), '')))
        # ★ 换账户：关掉旧连接（主线程，api 也是主线程建的 ✓）并重订阅
        old_feed = getattr(self, '_old_feed_pending', None)
        self._old_feed_pending = None
        if old_feed is not None:
            try:
                self._retire_feed(old_feed)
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
        if kind == 'futures' or self.tabs:
            # ★ 离线时打开的图要补数据，但**不要**在这里同步拉（用户实测：
            #   登录后界面卡 1~2 分钟 ✗）。这里只把状态标脏，`_refresh_tabs`
            #   下一拍各自全量重推 —— 每拍只处理一个 tab，界面保持响应 ✓
            # ★ 2026-12-31：多布局页的状态放在 `_page_infos`，以前只清 `tabs`
            #   → 自动 / 手动重连完成后页面还留着“行情断开”标记，永远不再取数 ✗
            stores: list[dict] = []
            for holder in (getattr(self, 'tabs', None),
                           getattr(self, '_page_infos', None)):
                if isinstance(holder, dict):
                    stores.extend(info for info in holder.values()
                                  if isinstance(info, dict))
            for info in stores:
                try:
                    self._reset_kline_state(info or {})
                    for key in ('_cell_state', '_cell_feed_ver',
                                '_cell_cheap_state', '_cell_ind_at',
                                '_kline_feed_ver', '_kline_checked_at',
                                '_kline_cheap_state', '_market_status_sig'):
                        info.pop(key, None)
                    self._reset_disconnected_info(info)
                except Exception:                            # noqa: BLE001
                    ...
            # ★ 断线暂停标记全部解除（页面下一拍重新取数；状态条在拿到
            #   有效数据后自然从「行情断开」恢复为 live ✓）
            try:
                self._clear_market_disconnected_tabs(kind)
            except Exception:                                # noqa: BLE001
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
        try:
            self._note_feed_health(kind, 'connecting',
                                   reason={'futures': '正在连接天勤行情…',
                                           'stocks': '正在连接 FutuOpenD…'}.get(
                                       kind, f'正在连接 {kind}…'),
                                   remedy='请稍候', scope='source')
        except Exception:                                    # noqa: BLE001
            ...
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
                # ★ 新连接已成功 → 立刻关掉旧 TqApi（避免同账号双会话抢行情）✓
                #   失败时不会走到这里，旧连接仍保留 ✓
                self._close_old_futures_connection()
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
                # ★ 换账户：先记下旧 feed（已在新连接建好后提前 close，幂等 ✓）
                old_feed = self.futures
                self.accounts = None
                feed = FuturesFeed(api, 'futures')
                self.futures = feed
                # ★ 新 feed 放最前，其余**同一类**的旧 feed 直接摘掉（不留僵尸 ✓）
                self.feeds = [feed] + [
                    item for item in self.feeds
                    if item is not old_feed and item is not feed
                    and getattr(item, 'kind', '') != 'futures']
                # ★ 关键：tab / 页里缓存的**旧 feed 引用**要一起摘掉 ——
                #   不然切换合约 / 切周期还是读到旧 feed → K 线永远占位 ✗
                #   （用户 2026-12-23：重启后第一次正常，从自选切合约就没数据）
                try:
                    self._drop_stale_feed_refs()
                except Exception:                            # noqa: BLE001
                    ...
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
                               timeout=1.5,
                               sim_account='desk')
                feed = StockFeed(api, 'stocks')
                self.stocks = feed
                self.feeds.append(feed)
                self._stock_link_states = {}
                self._stock_link_pending = None
                self._after_connect_pending = (
                    'stocks', f"富途行情已连接：{params['host']}:{params['port']}")
        except KeyboardInterrupt:                                 # pragma: no cover
            raise
        except BaseException as error:                            # noqa: BLE001
            # ★ tqsdk 认证失败会 `sys.exit(1)`（SystemExit）——必须一起兜住，
            #   否则登录线程静默死掉、界面只显示"正在连接"（用户实测 ✗）
            text = str(error) or repr(error)
            if kind == 'futures':
                try:
                    prev = self._feed_health_of('futures')
                    self._schedule_feed_retry(
                        'futures',
                        reason=f'天勤登录失败：{text}',
                        remedy='将自动重试；也可在「登录 → 期货」手动重连',
                        error=text,
                        scope=str(prev.get('scope') or 'network'))
                except Exception:                            # noqa: BLE001
                    ...
                self._login_failed(
                    'futures', t(
                        '天勤登录失败：{error}（密码错误 / 账号在别处登录 / 网络 / '
                        'tqsdk 是否安装 ✓）', error=text))
            elif kind == 'xtp':
                self._login_failed(
                    'xtp', t('XTP 交易连接失败：{error}', error=text))
            elif kind == 'ctp':
                self._login_failed(
                    'ctp', t('CTP 连接失败：{error}', error=text))
            else:
                self._login_failed(
                    'stocks', t('股票连接失败：{error}（先启动并登录 FutuOpenD ✓）',
                                error=text))
            try:
                if str(getattr(self, '_reconnect_watch_kind', '')) == str(kind):
                    self._reconnect_watch_kind = ''
                    row = self._feed_health_of(kind)
                    rt = t('{kind} 重连失败：{error}',
                           kind=kind, error=text)
                    self.push({
                        'type': 'open_login', 'kind': kind,
                        'error': rt.text,
                        'i18nKey': rt.template, 'params': dict(rt.params),
                        'retry_at': float(row.get('retry_at'))
                        if row.get('retry_at') else None,
                        'at': time.time()})
            except Exception:                                    # noqa: BLE001
                ...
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
        was_watch = False
        try:
            was_watch = (
                str(getattr(self, '_reconnect_watch_kind', '')) == str(kind))
            if was_watch:
                self._reconnect_watch_kind = ''
        except Exception:                                        # noqa: BLE001
            ...
        try:
            self._after_connect(kind, text, recovered=was_watch)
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
        # ★ 自动登录只用于启动时登录天勤行情（快期模拟），与本次是否实盘登录
        #   无关；实盘标记每次重启会被重置为未勾选，因此不会自动登录实盘 ✓
        auto_login = (bool(payload.get('auto_login'))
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
        #   ⚠ 这里只是界面回显，**不能**因为 keyring / 前端推送异常阻断重连：
        #   以前 `login_payload()` 抛错会让 `_on_connect_futures` 半途异常，
        #   自动重连只会停在 connecting（`retry_at=None`）不再发起 ✓
        try:
            self.push(_protocol.patch_login(
                'futures', 'info', saved=self.login_payload('futures')))
        except Exception:                                    # noqa: BLE001
            ...
        if not username:
            self._login_failed('futures', '请填写天勤**用户名**（手机号 / 邮箱）')
            return
        if not password:
            self._login_failed('futures', '请填写天勤**登录密码**')
            return
        try:
            self._futures_creds_invalid = False
        except Exception:                                    # noqa: BLE001
            ...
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
                    'futures', t('实盘账户缺少：{missing}，请补齐后再登录',
                                 missing=' / '.join(missing)))
                return
        new_fp = account_fingerprint({'username': username, 'real': real,
                                      'broker': broker, 'account': account})
        # ★ `force`：行情连接僵死时自动重连（同一个账户也要重连 ✓）
        #   用户 2026-12-23：切 9 格布局后所有合约都只剩占位 K 线
        force = bool(payload.get('force'))
        if self.futures is not None and self.futures.available():
            same_fp = new_fp == tuple(self._account_fp or ())
            if same_fp and not force:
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
            if force and same_fp:
                self.push_log('行情连接没有新数据 → 重连天勤（同一账户）', 'info')
            else:
                self.push_log(
                    f'切换天勤账户：'
                    f'{account_fp_label(tuple(self._account_fp or ()))}'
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
        try:
            preferred_identity = self.current_account_identity()
        except Exception:                                    # noqa: BLE001
            preferred_identity = str(
                getattr(self, '_preferred_identity', '') or '')
        login_values['_preferred_identity'] = preferred_identity
        # ★ 先登记凭据 + 待连接任务，再做日志 / 健康状态 / 前端推送：
        #   后面的界面侧异常不能拖死真正的重连 ✓
        self._login_futures = dict(login_values)
        self._futures_creds_invalid = False
        self._connect_pending = ('futures', dict(login_values))
        try:
            self._login_saved('futures', login_values)
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self._note_feed_health(
                'futures', 'recovering' if switch else 'connecting',
                reason=('正在重新连接天勤行情…' if switch
                        else '正在连接天勤行情…'),
                remedy='请稍候', retry_at=time.time() + 8.0,
                scope='network' if force else 'source')
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self.push(_protocol.patch_login('futures', 'pending',
                                            text='正在登录天勤…（首次连接要 3~10 秒）'))
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self.push_log(f'正在登录天勤：{username}', 'info')
        except Exception:                                    # noqa: BLE001
            ...
        # ★ **必须建在主线程**：tqsdk 的 TqApi 只能在创建它的线程里用，
        #   `close()` 还不能在协程里调用（用户实测：登录后数据不更新 +
        #   「不能在协程中调用 close」✗）。这里只登记，真正连接由 tick 执行 ✓
        # ★ 连带指纹 / 切换标记 / 首选账户身份一起交给登录线程 ✓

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
            self._login_failed(
                'xtp', t('XTP 缺少：{missing}', missing=' / '.join(missing)))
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
            self._login_failed(
                'ctp', t('CTP 缺少：{missing}', missing=' / '.join(missing)))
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

    def _auto_login_crypto_on_boot(self) -> None:
        """启动时自动连接上次保存的加密行情（登录框勾了「启动时自动登录」✓）

        只触发一次；真正建连仍走 `_run_connect()`，不阻塞启动 ✓
        """
        if getattr(self, '_crypto_auto_tried', False):
            return
        self._crypto_auto_tried = True
        if self.offline:
            return
        try:
            from . import user_prefs as _prefs
            saved = _prefs.login().get('crypto') or {}
        except Exception:                                    # noqa: BLE001
            return
        if not saved.get('auto_login'):
            return
        if self.cryptos is not None and self.cryptos.available():
            return
        names = str(saved.get('exchanges') or 'binance')
        markets = str(saved.get('markets') or 'SPOT')
        self._crypto_auto_cfg = {
            'names': {item.strip().lower()
                      for item in names.split(',') if item.strip()},
            'markets': {item.strip().upper()
                        for item in markets.split(',') if item.strip()},
        }
        self.push_log(f'启动自动登录加密行情：{names} / {markets}', 'info')
        self._on_connect_crypto({
            'exchanges': names,
            'markets': markets,
            'proxy': saved.get('proxy') or '',
            'ttl': saved.get('ttl') or 0,
            'auto_login': True,
        })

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
                                     'proxy': proxy,
                                     'ttl': ttl,
                                     'auto_login': bool(
                                         payload.get('auto_login'))})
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
            healthy_fn = getattr(api, 'healthy', None)
            healthy = True if not callable(healthy_fn) else bool(healthy_fn())
            same = (healthy
                    and bool(getattr(api, '_trade_enabled', False)) == trade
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

    def _drain_stock_link_state(self) -> None:
        """主线程处理股票连接断开 / 恢复提醒（OpenD 关闭不影响期货和本地）✓"""
        try:
            self._watch_stock_link()
        except Exception:                                    # noqa: BLE001
            ...
        pending = getattr(self, '_stock_link_pending', None)
        if not isinstance(pending, dict):
            return
        self._stock_link_pending = None
        feed = pending.get('feed')
        api = pending.get('api')
        if feed is None or api is None:
            return
        if getattr(feed, 'api', None) is not api:
            return
        connected = bool(pending.get('connected'))
        cache = getattr(self, '_account_cache', None)
        if isinstance(cache, dict):
            for key in list(cache):
                try:
                    if len(key) >= 2 and str(key[1]).lower() == 'futu':
                        cache.pop(key, None)
                except Exception:                            # noqa: BLE001
                    ...
        if connected:
            text = '股票行情连接已恢复（FutuOpenD 已重新连接）'
            try:
                self._note_feed_health(feed, 'live', scope='source')
            except Exception:                                # noqa: BLE001
                ...
            self.push_log(text, 'success')
            self.push(_protocol.patch_toast(text, 'success'))
            self.push(_protocol.patch_login(
                'stocks', 'ok', ok=True, text=text))
            self._reload_pending = True
            self._home_at = 0.0
            for symbol, info in list(getattr(self, 'tabs', {}).items()):
                if not isinstance(info, dict):
                    continue
                if info.get('feed') is not feed:
                    continue
                try:
                    self._reset_kline_state(info)
                    for key in ('_cell_state', '_cell_feed_ver',
                                '_cell_cheap_state', '_cell_ind_at'):
                        info.pop(key, None)
                except Exception:                            # noqa: BLE001
                    ...
            return
        host = str(pending.get('host')
                   or getattr(api, 'host', '') or '127.0.0.1')
        port = int(pending.get('port')
                   or getattr(api, 'port', 0) or 11111)
        text = (f'股票行情连接已断开（FutuOpenD {host}:{port} 已关闭或正在更新）'
                ' → 股票报价 / K 线暂停更新；期货 / 本地图表不受影响。'
                '请重新打开并登录 FutuOpenD 后，在「登录 → 股票」'
                '重新点「连接」')
        try:
            self._note_feed_health(
                feed, 'failed', reason=text,
                remedy='重新打开并登录 FutuOpenD 后，在「登录 → 股票」点「连接」',
                retry_at=time.time() + 2.0, scope='source',
                error=str(pending.get('error') or ''))
        except Exception:                                    # noqa: BLE001
            ...
        self.push_log(text, 'warning')
        self.push(_protocol.patch_toast(
            text, 'warning', detail='股票连接断开（FutuOpenD 已关闭）'))
        self.push(_protocol.patch_login(
            'stocks', 'error', ok=False,
            text='FutuOpenD 连接已断开：请重新打开并登录 FutuOpenD，'
                 '再在「登录 → 股票」点「连接」'))

    def _refresh_futures_contracts(self, feed, exchange: str,
                                   wait: float = 3.0) -> set:
        """用户输入合约找不到时**强制重新取一次**合约清单（最多等 2 秒）✓

        TqSdk 刚登录 / 切交易所时 `_data['symbols']` 可能还没下载完；
        这时直接报“找不到”会误杀合法合约。先 reset 再重查一次，
        真拿不到才让调用方提示并跳过。
        """
        if feed is None or not exchange:
            return set()
        # ★ 已有异步查询在跑时**不要 reset**（reset 会把刚发起的查询清掉，
        #   反而导致永远拿不到合约）；等 pump 把它填满 ✓
        try:
            pending = getattr(feed, '_symbol_lists', {}) or {}
            if ('FUT', exchange) not in pending:
                feed.reset_symbols('FUT', exchange, force=True)
        except Exception:                                    # noqa: BLE001
            ...
        deadline = time.monotonic() + max(0.0, float(wait))
        last: set = set()
        while True:
            # ★ 必须驱动一次 TqSdk loop；否则主线程干等，查询永远不会回来 ✗
            try:
                pump = getattr(self, 'pump', None)
                if callable(pump):
                    pump(0.05)
            except Exception:                                # noqa: BLE001
                ...
            # ★ 只读**本地合约字典**：`feed.contracts()` 在字典没下载完时会
            #   `list(Symbollist)` —— tqsdk 内部会一直等查询任务，
            #   服务器维护时**卡 188 秒**（用户实测 2026-11-04 ✗）
            try:
                reader = getattr(feed, 'contracts_local', None)
                rows = reader('FUT', exchange) if callable(reader) else []
            except Exception:                                # noqa: BLE001
                rows = []
            last = {str(item) for item in (rows or [])}
            if last or time.monotonic() >= deadline:
                return last
            time.sleep(0.1)


    def _watch_stock_link(self, feed=None) -> None:
        """盯股票连接状态变化（只记录，由主线程 tick 弹提醒 ✓）"""
        feed = feed or getattr(self, 'stocks', None)
        if feed is None or str(getattr(feed, 'kind', '')) != 'stocks':
            return
        api = getattr(feed, 'api', None)
        if api is None:
            return
        checker = getattr(api, 'healthy', None)
        if not callable(checker):
            checker = getattr(api, 'connected', None)
        if not callable(checker):
            return
        try:
            connected = bool(checker())
        except Exception:                                    # noqa: BLE001
            return
        states = getattr(self, '_stock_link_states', None)
        if not isinstance(states, dict):
            states = self._stock_link_states = {}
        key = id(api)
        previous = states.get(key)
        if previous is None:
            states[key] = connected
            return
        if previous == connected:
            return
        states[key] = connected
        status_fn = getattr(api, 'link_status', None)
        info = status_fn() if callable(status_fn) else {}
        info = info if isinstance(info, dict) else {}
        self._stock_link_pending = {
            'feed': feed, 'api': api, 'connected': connected,
            'error': str(info.get('error') or ''),
            'host': str(info.get('host') or ''),
            'port': int(info.get('port') or 0),
        }


    def _session_tab_reason(self, symbol: str) -> Any:
        """启动恢复前检查合约所属行情源；空串 = 可以恢复 ✓

        ★ 股票 / 加密不能靠"打开后再等数据"：OpenD 没开、币安没登录时
          `_refresh_tabs` 会每拍 `continue`，图表页就永远停在加载态 ✗
        ★ 返回 `LocalizedText`（``t()``）：前端 toast 可按 i18nKey 渲染英文，
          f-string 日志仍得到中文原文 ✓
        """
        symbol = str(symbol or '').strip()
        if not symbol or '.' not in symbol:
            return ''
        channel = _symbols.owner_of(symbol)
        if channel == 'stocks':
            if not (self.stocks and self.stocks.available()):
                # ★ 用户 2026-12-25：富途没连时，`US.AAPL` / `HK.00700` 这类
                #   「全球（Yahoo）能兜底」的代码照样放行（延迟 data 也是 data）✓
                global_feed = getattr(self, 'globals', None)
                try:
                    if (global_feed is not None
                            and global_feed.available()
                            and global_feed.valid_symbol(symbol)):
                        return ''
                except Exception:                                # noqa: BLE001
                    ...
                return t('股票行情未连接（请先打开并登录富途 OpenD）')
            return ''
        if channel == 'crypto':
            prefix = symbol.split('.')[0].upper()
            # ★ 启动自动登录已经登记、尚未完成时：允许先恢复这一页，
            #   连上后 `_refresh_tabs` 自然会补 K 线（不把用户的页吞掉 ✓）
            auto = getattr(self, '_crypto_auto_cfg', None) or {}
            pending = getattr(self, '_connect_pending', None)
            names = auto.get('names') or set()
            if (pending and pending[0] == 'crypto'
                    and any(prefix.lower().startswith(name)
                            for name in names)):
                return ''
            feed = self.cryptos
            if not (feed and feed.available()):
                return t('加密货币行情未登录（请先登录币安 / OKX / Bybit）')
            venues = {
                str(getattr(item, 'prefix', '')).upper()
                for item in (getattr(feed, 'exchanges_list', []) or [])
            }
            if venues and prefix not in venues:
                return t('{prefix} 行情未登录（请先登录对应交易所）',
                         prefix=prefix)
            return ''
        if channel == 'global':
            feed = getattr(self, 'globals', None)
            if not (feed and getattr(feed, 'available', lambda: False)()):
                return t('全球行情（Yahoo）已关闭 / 离线')
            return ''
        if channel == 'fx':
            feed = getattr(self, 'fx', None)
            if not (feed and getattr(feed, 'available', lambda: False)()):
                return t('实时外汇（Swissquote）已关闭 / 离线')
            return ''
        if channel == 'mt5':
            feed = getattr(self, 'mt5', None)
            if not (feed and getattr(feed, 'available', lambda: False)()):
                return t('MT5 未连接（先打开并登录 MetaTrader 5 终端）')
            return ''
        feed = pick_feed(self.feeds, symbol)
        if feed is None:
            return t('期货行情未登录（请先登录天勤 / CTP）')
        return ''

    def _reconnect_feed(self, feed) -> bool:
        """重连一路行情源（天勤期货复用保存的登录信息）✓

        返回 True 表示已排入 `_connect_pending`；返回 False 表示这次重连
        **没能发起**（缺凭据 / 登记异常），调用方必须继续推进重试状态，
        不能把状态留在 connecting + retry_at=None 的“假死”状态 ✓
        """
        kind = str(getattr(feed, 'kind', '') or '')
        if kind != 'futures':
            return True
        values = dict(getattr(self, '_login_futures', None) or {})
        # ★ 内存里的登录信息缺失（例如旧版本升级 / 只从磁盘恢复了登录）时，
        #   回退到 desk_login.json + keyring / 前端保存的凭据，而不是静默 return ✗
        if not values.get('username') or not values.get('password'):
            try:
                saved = dict(self.login_payload('futures') or {})
            except Exception:                                # noqa: BLE001
                saved = {}
            if not values.get('username') and saved.get('username'):
                values.update({
                    key: saved.get(key) for key in (
                        'username', 'password', 'real', 'broker', 'account',
                        'trade_password', 'remember', 'auto_login')
                    if saved.get(key) not in (None, '')})
            for key in ('password', 'trade_password', 'remember', 'auto_login',
                        'real', 'broker', 'account'):
                if values.get(key) in (None, '') and saved.get(key) not in (None, ''):
                    values[key] = saved.get(key)
        if not values.get('password') and values.get('username'):
            try:
                from . import credentials as _credentials
                values['password'] = _credentials.load(
                    'futures', str(values['username']).strip()) or ''
            except Exception:                                # noqa: BLE001
                ...
        username = str(values.get('username') or '').strip()
        password = str(values.get('password') or '')
        if not username or not password:
            why = ('缺少天勤用户名，无法自动重连' if not username
                   else '缺少天勤登录密码，无法自动重连')
            reason = f'{why}，请在「登录 → 期货」重新登录'
            try:
                self._futures_creds_invalid = True
            except Exception:                                # noqa: BLE001
                ...
            try:
                self.push_log(reason, 'warning')
            except Exception:                                # noqa: BLE001
                ...
            try:
                self._note_feed_health(
                    'futures', 'failed', reason=reason,
                    remedy='请重新输入天勤密码并登录（自动重连暂停）',
                    retry_at=None, scope='source', error=why,
                    attempt=0, auto_retry=False)
            except Exception:                                # noqa: BLE001
                ...
            try:
                self.push({'type': 'open_login', 'kind': 'futures',
                           'error': reason, 'at': time.time()})
            except Exception:                                # noqa: BLE001
                ...
            return False
        values['username'] = username
        values['password'] = password
        values['force'] = True          # 同一个账户也要重连 ✓
        try:
            self._login_futures = dict(values)
        except Exception:                                    # noqa: BLE001
            ...
        pending_before = getattr(self, '_connect_pending', None)
        # ★ 建 TqApi 必须在主线程：这里只登记，`tick()` 里 `_run_connect` 执行 ✓
        try:
            self._on_connect_futures(values)
        except Exception as error:                           # noqa: BLE001
            try:
                self.push_log(f'登记天勤重连失败：{error!r}', 'warning')
            except Exception:                                # noqa: BLE001
                ...
            return bool(getattr(self, '_connect_pending', None) is not None
                        and getattr(self, '_connect_pending', None)
                        is not pending_before)
        return bool(getattr(self, '_connect_pending', None) is not None
                    and getattr(self, '_connect_pending', None)
                    is not pending_before)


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
