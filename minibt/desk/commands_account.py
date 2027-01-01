"""账户域命令（从 `app.py` 拆出的第六个域）。

包含：账户目录（快期模拟 / 富途模拟 / TqAccount / CTP / XTP）、账户 key
（按页 / 按格）、账户补丁、切换账户、默认账户推断、策略重启。
底层账户实例仍由 :mod:`minibt.desk.accounts` 管理。

字段仍在 `Desk.__init__`，命令表仍在 `app.py`。
"""
from __future__ import annotations

import threading
from contextlib import nullcontext
from typing import Any, ClassVar

from . import protocol as _protocol
from . import symbols as _symbols
from .accounts import account_diag, account_is_real
from .feeds import pick_feed


def _account_is_stock(symbol: str) -> bool:
    """股票代码（`SSE.` / `SZSE.` / `SH.` / `SZ.` / `HK.` / `US.`）✓"""
    return _symbols.owner_of(str(symbol or '')) == 'stocks'


class AccountCommands:
    """账户目录 / key / 切换 ✓"""

    def _futu_trade_online(self) -> bool:
        """Futu quotes connected but trade not logged in (show hint)."""
        feed = getattr(self, 'stocks', None)
        api = getattr(feed, 'api', None) if feed is not None else None
        if api is None:
            return False
        return bool(getattr(api, '_trd', None) is not None
                    or getattr(api, '_trade_enabled', False))

    def account_catalog(self) -> list[dict[str, Any]]:
        """三个账户 + **可用状态**（是否登录了对应账户 ✓）

        * ``kq``   快期模拟（天勤 `TqKq`）—— 期货
        * ``futu`` 富途模拟（FutuOpenD 模拟盘）—— 股票
        * ``real`` TqAccount 实盘 —— 期货

        用户 2026-11-05：两个下拉框（首页账户概览 / 交易账户页）**选项一致**，
        没登录的那项置灰不可选 ✓
        """
        futures_on = bool(self.futures is not None
                          and getattr(self.futures, 'available',
                                      lambda: False)())
        stocks_on = bool(self.stocks is not None
                         and getattr(self.stocks, 'available',
                                     lambda: False)())
        # ★ 可用性**以天勤账户列表里真实存在的那种账户为准**：
        #   · 登录的是实盘（TqAccount）→ 列表里没有「无 broker_id 的模拟账户」
        #     → 「快期模拟」应当置灰（以前照样可选，选了显示实盘数据 ✗）
        #   · 登录的是快期模拟 → 「TqAccount」置灰
        #   （用户实测 2026-11-18：切到实盘后数据还是模拟，就是因为两边都能选 ✗）
        real_available = bool(getattr(self, '_real_account', False)
                              or getattr(self, '_real_login', False))
        sim_available = True
        if futures_on:
            try:
                api = getattr(self.futures, 'api', None)
                account = getattr(api, '_account', None)
                items = list(getattr(account, '_account_list', None) or [])
                if items:
                    has_real = any(account_is_real(item) for item in items)
                    has_sim = any(not account_is_real(item) for item in items)
                    real_available = real_available or has_real
                    sim_available = has_sim
            except Exception:                                    # noqa: BLE001
                real_available = False
        ctp_trader = getattr(getattr(self, 'ctp', None), 'trader', None)
        ctp_on = bool(ctp_trader is not None
                      and getattr(ctp_trader, 'connected', False))
        xtp_on = bool(getattr(self, 'stock_trader', None) is not None
                      and getattr(self.stock_trader, 'connected', False))
        items: list[dict[str, Any]] = []
        futu_trade = self._futu_trade_online()
        for key, label, kind in self.ACCOUNT_KEYS:
            if key == 'futu' and stocks_on and not futu_trade:
                label = f'{label}（账户未登录）'
            if key == 'kq':
                available = futures_on and sim_available
            elif key == 'futu':
                available = stocks_on
            elif key == 'ctp':
                available = ctp_on
            elif key == 'xtp':
                available = xtp_on
            else:
                available = futures_on and real_available
            items.append({'key': key, 'label': label, 'kind': kind,
                          'available': bool(available)})
        return items

    def _feed_online(self, kind: str) -> bool:
        """这个**品种**的行情源在不在（kq/real → 期货；futu → 股票）✓"""
        if kind == 'xtp':
            trader = getattr(self, 'stock_trader', None)
            return bool(trader is not None
                        and getattr(trader, 'connected', False))
        if kind == 'ctp':
            trader = getattr(getattr(self, 'ctp', None), 'trader', None)
            return bool(trader is not None
                        and getattr(trader, 'connected', False))
        feed = self.stocks if kind == 'stocks' else self.futures
        return bool(feed is not None
                    and getattr(feed, 'available', lambda: False)())

    def account_key_for(self, target: str = '') -> str:
        """某个页面 / 合约的账户 key（**按页独立** ✓）

        `target` 可以是页签 id（`chart:SHFE.ag2612`）、合约名、或空（=首页）。
        没设置过的页面 → 用首页当前 key（新开图表跟着首页起步 ✓）。
        """
        text = str(target or '')
        keys = getattr(self, '_account_keys', None) or {}
        if not text:
            return self.home_key()
        # ★ `page#cell` / `symbol` 两种写法都要认（多布局每格独立 ✓）
        if '#' in text:
            head, _, tail = text.partition('#')
            page = head
            try:
                cell_index = int(tail)
            except ValueError:
                cell_index = 0
            symbol = self._cell_symbol(page, cell_index)
            cell = cell_index
            if f'{page}#{cell}' in keys:
                return keys[f'{page}#{cell}']
            if page in keys:
                return keys[page]
            if symbol and _account_is_stock(symbol):
                return 'futu'
            return self.home_key()
        page = text if text.startswith(
            ('chart:', 'local:')) else f'chart:{text}'
        # ★ **格 key 优先于页 key**：单图两处同时存在时（旧版只写了页 key /
        #   多格只写了页 key），`page` 可能是旧的快期模拟，而用户刚切的是
        #   `page#0 = real` → trading_state / 下单会读回旧账户（用户实测
        #   2026-12-23：界面 TqAccount，下单却是快期模拟 ✗）
        if text.startswith('chart:'):
            focus = (getattr(self, '_focus_symbols', {}) or {}).get(page)
            symbol = focus or self._page_symbol(page) or text
        else:
            symbol = text
            if text in keys:
                return keys[text]
        # ★ 多布局：**每格**可以有自己的账户（`page#cell`）✓
        try:
            cell = self._cell_index_of(page, symbol)
        except Exception:                                        # noqa: BLE001
            cell = 0
        if f'{page}#{cell}' in keys:
            return keys[f'{page}#{cell}']
        if page in keys:
            return keys[page]
        # ★ **按品种收敛**（绝不把股票账户用到期货合约上 / 反之 ✗）：
        #   用户 2026-11-06：期货页提示「当前账户是富途模拟」—— 因为这一页
        #   没有登记过 key 时直接退回**首页账户**，而首页正好是富途 ✗
        if _account_is_stock(symbol):
            return 'futu'
        home = self.home_key()
        return home if home in ('kq', 'real') else 'kq'

    def _default_account_for(self, symbol: str) -> str:
        """新开实时图表用哪个账户（默认账户优先，品种不匹配时退回 ✓）

        * 股票只能富途模拟 → 固定 `futu`；
        * 期货只在 `kq` / `real` 里选默认账户；默认是股票账户 → `kq`；
        * 默认实盘已经不可用（掉线 / 换登录）→ 退回快期模拟。
        """
        default = self.default_account_key()
        items = {item['key']: item for item in self.account_catalog()}
        if _account_is_stock(str(symbol or '')):
            if default in ('futu', 'xtp') and items.get(
                    default, {}).get('available'):
                return default
            if items.get('futu', {}).get('available'):
                return 'futu'
            if items.get('xtp', {}).get('available'):
                return 'xtp'
            return 'futu'
        if default in ('kq', 'real', 'ctp') and items.get(
                default, {}).get('available'):
            return default
        # 默认账户不可用 / 没设过 → 优先快期模拟，其次实盘（都没有则保持 kq 兼容）
        if items.get('kq', {}).get('available'):
            return 'kq'
        if items.get('real', {}).get('available'):
            return 'real'
        return default if default in ('kq', 'real') else 'kq'

    def _apply_login_default_keys(self, key: str) -> None:
        """登录带 / 不带实盘 → **自动初始化**的页 / 格账户跟着默认走 ✓

        页面若在登录完成前恢复，`_on_open_chart()` 会先写一个「快期模拟」
        默认 key（那时账户还没连上，`_default_account_for()` 只能回落），
        之后登录完成却没人改它 → 图表页永远停在快期模拟（首页已是
        TqAccount ✗，用户实测 2026-12-23）。

        用户手动切过的页 / 格（`_account_user`）绝不覆盖 ✓
        """
        key = str(key or '').strip().lower()
        if key not in ('kq', 'real'):
            return
        keys = getattr(self, '_account_keys', None)
        if not isinstance(keys, dict) or not keys:
            return
        user = getattr(self, '_account_user', None) or set()
        changed = []
        for store, current in list(keys.items()):
            if current not in ('kq', 'real') or current == key:
                continue
            page = str(store).split('#', 1)[0]
            if store in user or page in user:
                continue
            self._set_account_key(store, key, '登录默认')
            changed.append(str(store))
        if changed:
            self.push_log(
                f'登录默认账户同步：{", ".join(changed)} → {key}', 'info')
        if not getattr(self, 'offline', False):
            account_diag(
                f'login_default key={key} changed={changed} '
                f'keys={dict(getattr(self, "_account_keys", {}) or {})}')

    def _push_all_account_panels(self) -> None:
        """连接后：**每个打开的实时页**各自推账户数据 + 目录 ✓

        以前只推 `tabs` 里的第一个合约，多标签 / 多页时其它页的账户面板
        永远停在登录前（下拉选项 / 数据都旧 ✗）。
        """
        symbols = list(self.tabs)[:6]
        if not symbols:
            try:
                payload = self.account_payload(key=self.home_key())
                payload['type'] = 'account'
                self.push(payload)
            except Exception:                                    # noqa: BLE001
                ...
            return
        seen = set()
        for symbol in symbols:
            pages = [f'chart:{symbol}']
            try:
                pages += [str(item) for item in (self._pages_of(symbol) or [])
                          if str(item) != f'chart:{symbol}']
            except Exception:                                    # noqa: BLE001
                ...
            for page in pages[:3]:
                if page in seen:
                    continue
                seen.add(page)
                try:
                    payload = self._account_patch(symbol, page)
                    self.push(payload)
                    kind = self.account_kind_payload()
                    kind['page'] = page
                    kind['active'] = str(payload.get('key')
                                          or self.account_key_for(f'{page}#0'))
                    self.push(kind)
                except Exception:                                # noqa: BLE001
                    continue

    def active_account_key(self) -> str:
        """当前账户 key ✓

        ⚠ 一旦用户选过（`_account_kind`），**只看该品种有没有连上**——
          不再因为"实盘账户是否可用"这类抖动把选择打回模拟（用户实测
          2026-11-05：首页在 快期模拟 / TqAccount 之间反复切换 ✗）。
        """
        key = str(getattr(self, '_account_kind', '') or '')
        if key == 'futu' and self._feed_online('stocks'):
            return key
        if key in ('kq', 'real') and self._feed_online('futures'):
            return key
        if key in ('ctp', 'xtp') and self._feed_online(key):
            return key
        items = self.account_catalog()
        available = [item['key'] for item in items if item['available']]
        fallback = ('kq' if 'kq' in available else
                    ('futu' if 'futu' in available else
                     (available[0] if available else 'kq')))
        # ★ **不要**在这里改 `self._account_kind`：行情源短暂不可用（盘前 /
        #   断线重连）时会走到这里，偷偷把用户选的实盘改成模拟 →
        #   「切换后很快又跳回快期模拟」（用户实测 2026-11-18 ✗）。
        #   只返回一个"当下可用"的 key 给调用方，用户的选择原样保留，
        #   等行情恢复 `_feed_online()` 为真时自然回到他选的账户 ✓
        return fallback

    def _set_account_key(self, store: str, key: str,
                         reason: str = '') -> None:
        """**唯一**的账户 key 写入点（变更时记一行日志 ✓）

        用户实测 2026-11-18：切到实盘后"很快就跳回快期模拟"，但不知道是谁改的
        → 所有写入都走这里，日志里会写明 `账户切换：chart:X#0 → kq（自动/镜像…）`。
        """
        store = str(store or '')
        key = str(key or '')
        if not store or not key:
            return
        keys = getattr(self, '_account_keys', None)
        if keys is None:
            keys = self._account_keys = {}
        before = keys.get(store)
        if before == key:
            return
        keys[store] = key
        if before is not None:          # 首次登记不吵 ✓
            self.push_log(
                f'账户切换：{store} → {key}（{reason or "未标明"}）', 'info')

    def _verified_account_key(self, key: str = '') -> str:
        """核对后的当前账户 key（**以天勤账户列表的实际内容为准** ✓）

        用户 2026-11-05 实测的两个问题都靠这里收口：

        1. 「切到实盘但数值还是模拟」—— 说明 `AccountView` 的选中项没对齐
           （只改了 key）→ 这里**每次都按身份重新对齐**；
        2. 「首页在 快期模拟 / TqAccount 之间来回切」—— 说明"实盘是否可用"
           这类判断在抖 → 这里不用可用性标记，只看**账户列表里有没有
           `real:`**：有就对齐过去，没有就整齐地退回模拟（只记一次日志）✓
        """
        explicit = str(key or '').strip().lower()
        if explicit:
            # ★ 页面级核对：**只判断可用性，不改全局选中项** ✓
            #   （否则两个图表页会互相抢全局 index → 数值串台 ✗）
            if explicit == 'real':
                items = self.account_catalog()
                if any(item['key'] == 'real' and item['available']
                       for item in items):
                    return 'real'
                return 'kq'
            if explicit == 'kq':
                items = self.account_catalog()
                if any(item['key'] == 'kq' and item['available']
                       for item in items):
                    return 'kq'
                return 'kq'
            return explicit
        key = self.active_account_key()
        if key not in ('kq', 'real'):
            return key
        view = self.account_view()
        if view is None:
            return key
        try:
            identities = [str(item) for item in (view.identities() or [])]
        except Exception:                                        # noqa: BLE001
            identities = []
        if not identities:
            return key
        real_identity = next(
            (item for item in identities if item.startswith('real:')), '')
        if key == 'real':
            # ★ 实盘身份由 `AccountView.identity_of()` 判断（它连「类型是
            #   TqAccount、但 CTP 还没回填 broker_id」也算实盘）→ 这里只用
            #   身份判断，不再额外信任登录标记（否则账户掉线时会一直卡在实盘 ✗）
            if not real_identity:
                # 确实没有实盘账户 → 整齐退回模拟（只提示一次 ✓）
                self._account_kind = 'kq'
                if 'sim' in identities:
                    try:
                        view.switch_identity('sim')
                    except Exception:                            # noqa: BLE001
                        ...
                if not getattr(self, '_no_real_warned', False):
                    self._no_real_warned = True
                    self.push_log(
                        '天勤账户里没有实盘（TqAccount）→ 已回到快期模拟',
                        'warning')
                return 'kq'
            try:
                view.switch_identity(real_identity)
            except Exception:                                    # noqa: BLE001
                ...
            return 'real'
        if 'sim' in identities:
            try:
                view.switch_identity('sim')
            except Exception:                                    # noqa: BLE001
                ...
        return 'kq'

    def account_kind_payload(self) -> dict[str, Any]:
        """`account_kind` 补丁（两个下拉框都用它渲染 ✓）"""
        items = self.account_catalog()
        active = self._verified_account_key()
        return {'type': 'account_kind', 'items': items, 'active': active,
                'labels': [item['label'] for item in items],
                'available': {item['key']: item['available']
                              for item in items}}

    def set_account_kind(self, key: str, page: str = '',
                         cell=None) -> bool:
        """切换账户 —— **首页 / 每个实时图表页各自独立** ✓

        用户 2026-11-05（第二轮）：以前是全局切，首页切一下所有图表页都跟着变 ✗
        → 现在 `page` 为空 = 只改首页；`page` = 页签 id（`chart:SHFE.ag2612`）
          只改这一页，其它页面 / 首页不受影响 ✓

        数据读取也不再依赖 `AccountView` 的全局选中项，而是**按 key 显式取**
        （`AccountView.payload(..., key=)`），两个页面看不同账户也不会串 ✓
        """
        key = str(key or '').lower()
        page = str(page or '')
        # ★ 本地图表**只关联本地模拟账户**（用户 2026-11-2x 要求）：
        #   切实盘 / 快期模拟都不能把它带跑 ✓
        if self.is_local_page(page):
            self.push(_protocol.patch_toast(
                '本地图表只用「本地模拟账户」，不受实盘 / 快期模拟切换影响',
                'info'))
            self._restore_account_kind(page)
            return False
        if page and self.is_replaying(self._page_symbol(page)):
            self.push(_protocol.patch_toast(
                '回放中已锁定「本地模拟」账户，退出回放后才能切换账户',
                'info'))
            self._restore_account_kind(page)
            return False
        items = {item['key']: item for item in self.account_catalog()}
        if key not in items or not items[key]['available']:
            if not getattr(self, 'offline', False):
                account_diag(
                    f'switch reject unavailable key={key} page={page} '
                    f'available={items.get(key, {}).get("available")}')
            label = (items.get(key) or {}).get('label') or key
            hint = ''
            if key == 'real':
                hint = '（看盘账号里没有实盘 TqAccount → 请在登录里勾选「实盘」重连）'
            elif key == 'kq':
                hint = '（当前登录的是实盘，没有快期模拟 → 想用模拟请重新登录）'
            self.push_log(f'账户不可用（没登录）：{label}{hint}', 'warning')
            self.push(_protocol.patch_toast(
                f'{label} 未登录，无法切换{hint}', 'warning'))
            return False
        if page:
            has_cell = cell is not None and str(cell) != ''
            symbol = (self._cell_symbol(page, cell) if has_cell
                      else self._page_symbol(page))
            if symbol:
                stock = _account_is_stock(symbol)
                if key == 'futu' and not stock:
                    self.push_log(
                        f'{symbol} 是期货 → 不能用「富途模拟」（只能交易股票）',
                        'warning')
                    self.push(_protocol.patch_toast(
                        '富途模拟只能交易股票，期货请用 快期模拟 / TqAccount',
                        'warning'))
                    self._restore_account_kind(page)
                    return False
                if key in ('kq', 'real', 'ctp') and stock:
                    self.push_log(
                        f'{symbol} 是股票 → 「{items[key]["label"]}」只能交易期货',
                        'warning')
                    self.push(_protocol.patch_toast(
                        '股票请切换到「富途模拟」或「XTP 交易」', 'warning'))
                    self._restore_account_kind(page)
                    return False
                if key == 'xtp' and not stock:
                    self.push_log(
                        f'{symbol} 是期货 → 「XTP 交易」只能交易股票',
                        'warning')
                    self.push(_protocol.patch_toast(
                        '期货请切换到「快期模拟」/「TqAccount」/「CTP 交易」',
                        'warning'))
                    self._restore_account_kind(page)
                    return False
            # ★ 目标账户在这个行情源里**真的存在**吗？（kq / real 要能取到实例，
            #   否则写进去也没数据 → 按钮变了、面板不变 ✗ 用户实测 2026-11-18）
            try:
                view_check = self.account_view()
                need_check = key in ('kq', 'real') and view_check is not None
                if need_check and symbol:
                    found = view_check.instance_for(key, symbol)
                    if found is None:
                        if not getattr(self, 'offline', False):
                            account_diag(
                                f'switch reject no-instance key={key} '
                                f'page={page} symbol={symbol}')
                        label_ = items[key]['label']
                        self.push_log(
                            f'{symbol} 所属的行情账号里没有「{label_}」'
                            '（没登录那种账户）→ 无法切换', 'warning')
                        self.push(_protocol.patch_toast(
                            f'没有「{label_}」账户，无法切换'
                            '（请在登录里勾选对应账户后重连）', 'warning'))
                        self._restore_account_kind(page)
                        return False
            except Exception:                                    # noqa: BLE001
                ...
            store = (f'{page}#{int(cell)}' if has_cell else page)
            previous = (self.account_key_for(store) if has_cell
                        else self.account_key_for(page))
            self._set_account_key(store, key, '用户切换')
            # ★ 记下「用户手动切过这一页 / 这一格」→ 换标的时不再自动覆盖 ✓
            try:
                marks = getattr(self, '_account_user', None)
                if marks is None:
                    marks = self._account_user = set()
                marks.add(store)
                marks.add(page)
            except Exception:                                # noqa: BLE001
                ...
            # ★ 读的地方有 `page#cell` / `page` 两种口径（`_account_patch()`
            #   带 `#cell`，单布局切换只写 `page`）——只写一处时另一处读到的
            #   还是旧 key → 下拉框每秒被顶回去，看起来就是「切换实盘账户
            #   失败」（用户实测 2026-11-18 ✗）。这里把**另一处也补上**
            #   （用 `setdefault`：不覆盖别格已经单独设过的账户 ✓）
            try:
                # ⚠ 多布局（一格一个账户）**不能**镜像到 `page`：
                #   那会让别的格读到这一格的账户（股票格被写成实盘 ✗）
                info = self.tabs.get(self._page_symbol(page)) or {}
                cells = (info.get('layout') or {}).get('symbols') or []
                if len(cells) <= 1:
                    mirror = (page if has_cell
                              else f'{page}#{int(cell) if has_cell else 0}')
                    # ★ 单图必须**覆盖**镜像：以前 `mirror not in keys` 时跳过，
                    #   页级 key 停在旧的 `kq` → `account_key_for(symbol)` /
                    #   `trading_state` / 下单仍读快期模拟（用户实测 2026-12-23）
                    self._set_account_key(mirror, key, '镜像同页')
                # ★ 下拉框给的 cell 和「每秒补丁读的 cell（焦点格）」可能不是
                #   同一格（用户点了另一格 / 挂单后焦点变了）→ 写一处读另一处，
                #   表现就是「切了没反应，按钮又弹回去」（用户实测 2026-11-18 ✗）
                #   → 焦点格也写一份，读写永远一致 ✓
                focus = (getattr(self, '_focus_symbols', {}) or {}).get(page)
                focus_cell = self._cell_index_of(page, focus) if focus else 0
                if focus == '' or focus is None:
                    focus_cell = 0
                target_store = f'{page}#{int(focus_cell)}'
                if target_store != store:
                    self._set_account_key(target_store, key, '同页焦点格')
            except (TypeError, ValueError):
                ...
        else:
            previous = self.home_key()
            # ★ 先核对身份**再写 key**：以前先 `self._home_key = key` 再
            #   `return False` → 状态不一致，下一秒核对又把界面打回模拟 ✗
            #   （用户实测 2026-11-18：切实盘后"又转回快期模拟"）
            if key in ('kq', 'real'):
                view = self.account_view()
                if view is not None:
                    identity = ''
                    try:
                        identities = [str(item)
                                      for item in (view.identities() or [])]
                    except Exception:                            # noqa: BLE001
                        identities = []
                    if key == 'kq':
                        identity = 'sim' if 'sim' in identities else ''
                    else:
                        identity = next(
                            (item for item in identities
                             if str(item).startswith('real:')), '')
                    if identity:
                        try:
                            view.switch_identity(identity)
                        except Exception:                        # noqa: BLE001
                            ...
                    elif key == 'real':
                        self.push_log(
                            '天勤里没有实盘账户（TqAccount），无法切到实盘',
                            'warning')
                        self.push(_protocol.patch_toast(
                            '没有实盘账户：请在登录里勾选「实盘」并填期货公司 / '
                            '资金账号', 'warning'))
                        self._restore_account_kind(page)
                        return False
            self._home_key = key
            # 首页的选择同时作为**全局默认**（新开的图表页跟着它起步 ✓）
            self._account_kind = key
        # TargetPosTask / 拒单回执按账户缓存 → 换账户必须清 ✓
        self.invalidate_orders_cache()
        trader = getattr(self, 'trader', None)
        if trader is not None:
            try:
                trader.clear_account_cache()
            except Exception:                                    # noqa: BLE001
                ...
        label = items[key]['label']
        if key == previous:
            # 已经就是这个账户 → 也给一句反馈（用户点了要有回应 ✓）
            where = '首页' if not page else page.replace('chart:', '')
            self.push_log(f'「{where}」当前已是 {label}', 'info')
        if key != previous:
            where = '首页' if not page else page.replace('chart:', '')
            self.push_log(f'「{where}」交易账户 → {label}', 'info')
        # ★ 顺序很重要：**先**账户数据，**最后** account_kind
        #   （否则前端先拿到新 key + 旧数据，会闪一下 ✗）
        active_cell = cell if (cell is not None and str(cell) != '') else None
        symbol = ((self._cell_symbol(page, active_cell) if active_cell
                   is not None else self._page_symbol(page))
                  or next(iter(self.tabs), ''))
        account = self._fast_account_payload(symbol, key)
        # ★ 用户主动切换 → 打 `force`：前端**不要**因为 `cell` 和当前格不一致
        #   就丢掉这一包（以前正是被丢掉 → "切了完全没反应" ✗ 用户实测 2026-11-18）
        account['force'] = True
        if symbol:
            account['symbol'] = symbol              # 按页路由 ✓
        if page:
            account['page'] = page
        if active_cell is not None:
            account['cell'] = int(active_cell)
        self.push(account)
        if not getattr(self, 'offline', False):
            try:
                values = (account.get('values') or {})
                account_diag(
                    f'switch ok key={key} page={page} cell={active_cell} '
                    f'payload_key={account.get("key")} '
                    f'label={account.get("label")} '
                    f'balance={values.get("balance")} '
                    f'keys={dict(getattr(self, "_account_keys", {}) or {})}')
            except Exception:                                    # noqa: BLE001
                ...
        state = self.trading_state(symbol)
        state['key'] = key
        state['force'] = True
        if page:
            state['page'] = page
        self.push(state)
        if not page:
            self.push({'type': 'home_account', 'account': self.home_account()})
        # ★ 切完立刻回一句**实际生效的账户 + 权益**（用户实测 2026-11-18：
        #   「切到 TqAccount 但数值还是模拟」时，靠这一行日志就能判断是
        #   账户没换（key 不对）还是数据源没换（数值一样）✓）
        try:
            values = (account.get('values') or {}) if isinstance(
                account, dict) else {}
            effective = str((account or {}).get('key') or '') if isinstance(
                account, dict) else ''
            # ★ 请求实盘但拿到的是「快期」标签 → 说明取到的账户对象不对
            #   （数据源没换），这时候要**明确报出来**，不要静默 ✓
            got_label = str((account or {}).get('label') or '') if isinstance(
                account, dict) else ''
            if key == 'real' and got_label and '快期' in got_label:
                self.push_log(
                    f'切到实盘但取到的仍是「{got_label}」的账户数据'
                    '（账户对象没换，请把这条日志发我）', 'warning')
            elif key == 'kq' and got_label and '快期' not in got_label:
                self.push_log(
                    f'切到快期模拟但取到的是「{got_label}」的数据'
                    '（账户对象没换，请把这条日志发我）', 'warning')
            balance = values.get('balance')
            text = f'账户已生效：{label}'
            if balance is not None:
                text += f'｜权益 {float(balance):,.2f}'
            if effective and effective != key:
                self.push_log(f'{text}（注意：请求 {key} → 实际 {effective}）',
                              'warning')
            else:
                self.push_log(text, 'info')
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 切完立刻推**持仓线 / 挂单线 / 交易状态**（用户 2026-11-18：
        #   「切换账户后持仓线 / 挂单 / 交易页都要跟着换」）——
        #   以前只推了账户面板，图上的持仓线和挂单线要等下一拍才换 ✗
        # ★ 持仓线 / 挂单线的读取也可能阻塞（实盘 + 挂单）→ 放后台线程，
        #   切账户这条命令**立刻**返回，界面不会"卡住不动" ✗
        def _refresh_lines() -> None:
            try:
                cells = [active_cell] if active_cell is not None else []
                if page and not cells:
                    cells = list(range(max(1, len(
                        (self.tabs.get(self._page_symbol(page)) or {})
                        .get('layout', {}).get('symbols') or [1]))))
                for index in cells:
                    cell_symbol = (self._cell_symbol(page, index)
                                   if page else symbol)
                    self._push_orders(cell_symbol,
                                      local=cell_symbol in self.replay_symbols,
                                      cell=int(index))
                    payload_pos = self.position_payload(cell_symbol)
                    if page:
                        payload_pos['cell'] = int(index)
                    self.push(payload_pos)
                if symbol:
                    self.push(self.trading_state(symbol))
            except Exception as error:                       # noqa: BLE001
                print(f'[desk] 切换账户后推送持仓 / 挂单失败: {error!r}')
        threading.Thread(target=_refresh_lines, name='desk-account-lines',
                         daemon=True).start()
        kind = self.account_kind_payload()
        kind['active'] = key
        kind['force'] = True
        if page:
            kind['page'] = page
        if active_cell is not None:
            kind['cell'] = int(active_cell)
        self.push(kind)
        # ★ 首页 / 实时图表里切到的账户 = **默认账户**（新开实时图表跟着它 ✓）
        self._remember_default_account(key)
        return True

    #: 每个页面**焦点格**的合约（`{'chart:SHFE.ag2612': 'SH.600000'}`）
    _focus_symbols: dict[str, str] = {}  # noqa: RUF012

    # ------------------------------------------------------------------
    # 实时页的**页级**状态（用户 2026-11-20）
    #
    # 背景：前端允许「同一合约开多页」（`chart:X` / `chart:X~2`），但后端把所有
    # 实时状态都挂在 `self.tabs[symbol]` 上 → 两页共享同一份**策略 / 布局 /**
    # 指标，于是：新开的那页继承了上一页的策略（顶栏名字、删除菜单都在），
    # 在任一页删策略两页都受影响 ✗
    #
    # 现在：**页级字段**（策略 / 布局 / 格缓存）写进 `_page_infos[page]`；
    # 其它字段（`feed` / `cycle` / `indicators` / `loaded_len` …）继续读
    # **symbol 级** —— 两页看同一个合约，行情与指标列表本来就该一样 ✓
    # `page` 为空 → 直接返回 `self.tabs[symbol]`（兼容旧前端 / 测试 / 脚本）✓
    _page_infos: dict[str, dict] = {}  # noqa: RUF012

    class _PageInfo(dict):
        """页级状态：**本页写的字段优先**，缺的读 symbol 级（行情 / 指标共享）✓

        这样 `info.get('strategy_items')` 拿到的是本页的策略，而
        `info.get('indicators')` / `info.get('cycle')` 仍然来自合约 —— 不用把
        `tabs[symbol]` 整个复制两份（复制会让"加指标"两页不同步 ✗）。
        """

        #: **只属于这一页**的字段（不回退到合约级）✓
        PAGE_KEYS = frozenset({
            'strategy', 'strategy_items', 'strategy_runner', 'strategy_groups',
            'strategy_contracts', 'strategy_config', 'layout',
            '_strat_job', '_strat_stamp', '_strat_at', '_strat_bar',
            '_strat_idle', '_strat_error', '_strat_error_shown',
            '_strat_error_at', '_strat_error_last', '_strat_frames',
            '_strat_frame_cache', '_strat_live_gen', '_strat_live_seq',
            # ★ 第 54 轮：多页多格的布局 / 缓存 / 脏标记全部按页隔离。
            #   这些字段以前缺在 PAGE_KEYS 里 → `_PageInfo.setdefault` 会
            #   回退拿到合约级的同一个 dict，page2 写 `_cell_ind_dirty` 会改到
            #   规范页，`_cell_state` / `_cell_full_items` 也会串增量基线 ✗
            '_cell_items', '_cell_pending', '_cell_strategy',
            '_cell_state', '_cell_frames', '_cell_ind_at', '_cell_ind_dirty',
            '_cell_feed_ver', '_cell_cheap_state', '_cell_checked_at',
            '_cell_full_items', '_cell_ind_key', '_cell_prefetch_memo',
            '_frame_incomplete_at',
            # ★ 第 56 轮：换周期等待标记按页隔离（否则第 2 页切格周期
            #   会读到/清掉规范页的 `_cycle_wait`，看门狗互相误杀 ✗）
            '_cycle_wait',
            # ★ 第 63 轮：非规范页 cell0 页级刷新 —— K 线指纹 / 节流 / 缓存
            #   全部按页隔离，避免写到规范页或读到规范页旧基线 ✗
            '_kline_frame_len', '_kline_bars_len', '_kline_first_time',
            '_kline_time', '_kline_close', '_kline_high', '_kline_low',
            '_kline_at', '_kline_checked_at', '_kline_feed_ver',
            '_kline_cheap_state', '_last_frame',
            '_last_closed_time', '_last_bar_change_from', '_last_closed_at',
            '_ind_bar', '_ind_at', '_ind_cache', '_ind_full_items',
            '_ind_full_symbol',
            '_ind_add_busy',
            '_pending_strategy_payload',
            # ★ 第 60 轮：行情版本未变拍暂存策略补丁的合并保持标记按页隔离
            '_ind_defer_hold',
            'research_layers', '_research_notified',
        })

        def __init__(self, parent: dict | None = None, symbol: str = ''):
            super().__init__()
            self.parent = parent if isinstance(parent, dict) else {}
            if symbol:
                dict.__setitem__(self, 'symbol', symbol)

        # ---- 读（页级字段**只读本页**；行情字段回退合约级） ----
        def _fallback(self, key) -> bool:
            """这个 key 能不能读父级？

            ★ 策略 / 布局 / 格缓存**绝对不能**回退：合约级里可能残留着
              "上一页刚写进去的"策略（老路径按 symbol 存），一旦回退，
              同合约的第二个页就继承了第一页的策略 / 布局（用户 2026-11-20 ✗）。
              行情 / 指标（`feed` / `cycle` / `indicators` …）本来就该共享 ✓
            """
            return key not in type(self).PAGE_KEYS

        def __getitem__(self, key):
            if dict.__contains__(self, key):
                return dict.__getitem__(self, key)
            if self._fallback(key):
                return self.parent[key]
            raise KeyError(key)

        def get(self, key, default=None):
            if dict.__contains__(self, key):
                return dict.__getitem__(self, key)
            if self._fallback(key):
                return self.parent.get(key, default)
            return default

        def __contains__(self, key):
            if dict.__contains__(self, key):
                return True
            return self._fallback(key) and key in self.parent

        def __iter__(self):
            seen = set()
            for key in list(self.parent) + list(dict.keys(self)):
                if key in seen:
                    continue
                # 父级的策略字段不算本页的（除非本页自己写了）
                if (key in self.parent and not self._fallback(key)
                        and not dict.__contains__(self, key)):
                    continue
                seen.add(key)
                yield key

        def keys(self):
            return list(iter(self))

        def items(self):
            return [(key, self[key]) for key in self]

        def values(self):
            return [self[key] for key in self]

        def __len__(self):
            return len(list(iter(self)))

        def __bool__(self):
            return True

        # ---- 写（只写本地） ----
        def setdefault(self, key, default=None):
            if key in self:
                return self[key]
            dict.__setitem__(self, key, default)
            return default

        def copy(self):
            return {key: self[key] for key in self}

    #: 写进页级 dict 的字段（其余字段走 symbol 级 fallback ✓）
    #: 单一来源 = `_PageInfo.PAGE_KEYS`，避免两份名单漂移 ✓
    _PAGE_KEYS = _PageInfo.PAGE_KEYS

    def _account_patch(self, symbol: str = '',
                       page: str = '', *,
                       tables_ttl: float = 0.0) -> dict[str, Any]:
        """当前页 / 指定合约的账户补丁（**带 page + cell** ✓）

        多布局里每格账户可以不同（期货格 kq / 股票格 futu）→ 补丁必须说清
        是哪一格的，否则前端会把格 2 的数据盖到格 1 的下拉框上 ✗

        ``page`` 显式给出时（前端点开交易账户页签会带 `pageId`）
        按那个页签取——同合约多页（`chart:X~2`）不会取到规范页的旧账户 ✗
        """
        page = str(page or '')
        symbol = str(symbol or '')
        if page:
            if not symbol:
                symbol = self._page_symbol(page)
        else:
            symbol = symbol or next(iter(self.tabs), '')
            page = (self._replay_page_for(symbol) if self.is_replaying(symbol)
                    else f'chart:{symbol}')
        # ★ 第 62 轮：回放页锁定本地模拟账户 —— 不管当前焦点格/推送带的
        #   symbol 是哪一个合约，都按**这一页正在回放的合约**取回放账户。
        #   以前 focus 取了别的格（左右布局点过另一格）→ 不是 replay symbol
        #   → 偶尔取到快期模拟 10,195,284.62，和本地模拟 1,000,000 来回闪 ✗
        page_symbol = self._page_symbol(page) if page else ''
        replay_symbol = page_symbol if (
            page_symbol and self.is_replaying(page_symbol)) else ''
        focus_now = (
            (getattr(self, '_focus_symbols', {}) or {}).get(page) or symbol)
        focus = replay_symbol or focus_now
        # ★ 第 70 轮：回放补丁的 `cell` 要跟当前焦点格走（左右布局 cell1 回放
        #   时仍写 cell=0 → 前端多格路由丢弃补丁，退出回放后账户卡停在旧值 ✗）✓
        cell = self._cell_index_of(
            page, focus_now if replay_symbol else focus)
        key = self.account_key_for(f'{page}#{cell}')
        if tables_ttl:
            payload = self.account_payload(
                symbol=focus, key=key, tables_ttl=tables_ttl)
        else:
            payload = self.account_payload(symbol=focus, key=key)
        if not getattr(self, 'offline', False):
            try:
                marker = f'{page}#{cell}'
                seen = getattr(self, '_account_key_seen', None)
                previous_key = (seen or {}).get(marker)
                if previous_key != key or getattr(
                        self, '_patch_diag_seen', None) != (
                            marker, payload.get('key'), payload.get('label')):
                    self._patch_diag_seen = (
                        marker, payload.get('key'), payload.get('label'))
                    values = payload.get('values') or {}
                    account_diag(
                        f'patch page={page} sym={symbol} focus={focus} '
                        f'cell={cell} key={key} '
                        f'payload_key={payload.get("key")} '
                        f'label={payload.get("label")} '
                        f'balance={values.get("balance")}')
            except Exception:                                    # noqa: BLE001
                ...
        # ★ 只在 key **变化**时记一行（诊断「下拉框被顶回快期模拟」这类问题 ✓）
        #   ⚠ 放在账户补丁**之后**：这样第一包还是 `account`（测试 / 前端都按序 ✓）
        try:
            marker = f'{page}#{cell}'
            seen = getattr(self, '_account_key_seen', None)
            if seen is None:
                seen = self._account_key_seen = {}
            previous_key = seen.get(marker)
            if previous_key is not None and previous_key != key:
                # 只在**变化**时记（第一次见到这个页不算"被顶回去" ✓）
                self.push_log(f'账户补丁：{marker} → {key}', 'info')
            seen[marker] = key
        except Exception:                                    # noqa: BLE001
            ...
        payload['symbol'] = focus
        payload['page'] = page
        payload['cell'] = int(cell)
        return payload

    def _auto_account_for_symbol(self, symbol: str) -> str:
        """**单布局单图**换标的 → 按品种自动切账户 ✓

        * 期货合约 → `kq`（快期模拟）；股票合约 → `futu`（富途模拟）
        * **已经是那个账户就不动**（用户手选的实盘也不覆盖 ✓）
        * 多布局（>1 格）不在这里改：每格账户各自独立、由用户自己切 ✓
        返回最终的 key。
        """
        symbol = str(symbol or '')
        if not symbol:
            return ''
        page = f'chart:{symbol}'
        # 自动切换关闭（默认）→ 原样返回这一页当前的 key（绝不改 ✓）
        if not self.AUTO_ACCOUNT_ON_SWITCH:
            return self.account_key_for(f'{page}#0')
        info = self.tabs.get(symbol) or {}
        symbols = [str(item or '')
                   for item in ((info.get('layout') or {}).get('symbols') or [])]
        if len(symbols) > 1:
            return self.account_key_for(f'{page}#0')      # 多布局 → 不自动切
        wanted = 'futu' if _account_is_stock(symbol) else 'kq'
        cell_key = f'{page}#0'
        current = self._account_keys.get(
            cell_key) or self._account_keys.get(page) or ''
        # ★ 用户**手动切过**的页 / 格：换标的时**绝不覆盖**
        #   （用户实测 2026-11-18：手动切到 TqAccount，切个合约又被顶回快期模拟 ✗）
        if (page in (getattr(self, '_account_user', set()) or set())
                or cell_key in (getattr(self, '_account_user', set()) or set())):
            return current or wanted
        if current == wanted:
            return wanted
        # 目标账户没登录 → 不要硬切（保持现状，日志里说一声 ✓）
        catalog = {item['key']: item for item in self.account_catalog()}
        if not catalog.get(wanted, {}).get('available'):
            if current:
                return current
            return ''
        self._set_account_key(cell_key, wanted, '换标的自动')
        self._account_keys.pop(page, None)
        label = catalog[wanted]['label']
        self.push_log(
            f'{symbol} 是{"股票" if wanted == "futu" else "期货"} → '
            f'交易账户切到「{label}」', 'info')
        # 立刻把这一页的账户数据 + 目录 + 交易状态推过去（下拉框 / 卡片同步 ✓）
        self._push_cell_account(page, symbol)
        return wanted

    def _push_cell_account(self, page: str, symbol: str) -> None:
        """把「这一格」的账户数据 + 账户目录 + 交易状态推过去 ✓

        多布局里第 1 格是期货、第 2 格是股票时，账户必须**按格**区分
        （用户 2026-11-05 提问：多布局能不能自由切股票 / 期货账户）。
        """
        page = str(page or '')
        symbol = str(symbol or '')
        if not page or not symbol:
            return
        cell = self._cell_index_of(page, symbol)
        key = self.account_key_for(f'{page}#{cell}')
        try:
            # ★ 第 70 轮：回放页锁定本地模拟账户 —— 以前这里直接按格合约
            #   `account_payload(symbol=DCE.pp2702)`，不是正在回放的页主合约
            #   → 后端回出快期模拟补丁（前端虽丢弃，但后端补丁流仍泄漏，
            #   实机探针第 1 拍即捕获）✗
            page_symbol = self._page_symbol(page)
            if page_symbol and self.is_replaying(page_symbol):
                account = self.replay_account_payload(page_symbol)
                account['symbol'] = page_symbol
            else:
                account = self.account_payload(symbol=symbol, key=key)
                account['symbol'] = symbol
            account['page'] = page
            account['cell'] = int(cell)
            self.push(account)
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 第 70 轮：回放页的账户目录也必须锁定本地模拟（以前这里仍推
        #   快期模拟目录 active=kq/replay=false，实机探针捕获）✓
        if page_symbol and self.is_replaying(page_symbol):
            kind = self.replay_account_kind_payload(page_symbol, page)
            kind['cell'] = int(cell)
        else:
            kind = self.account_kind_payload()
            kind['page'] = page
            kind['cell'] = int(cell)
            kind['active'] = key
        self.push(kind)
        state = self.trading_state(symbol)
        state['page'] = page
        state['cell'] = int(cell)
        self.push(state)

    def _restore_account_kind(self, page: str) -> None:
        """拒绝切换后：把这一页的下拉框**恢复成真实账户**（别停在错误值 ✗）"""
        page = str(page or '')
        if self.is_local_page(page):
            kind = self.local_account_kind_payload()
            kind['page'] = page
            self.push(kind)
            return
        if page and self.is_replaying(self._page_symbol(page)):
            symbol = self._page_symbol(page)
            self.push(self.replay_account_kind_payload(symbol, page))
            try:
                self.push(self.replay_account_payload(symbol))
            except Exception:                                    # noqa: BLE001
                ...
            return
        kind = self.account_kind_payload()
        kind['page'] = page
        kind['active'] = self.account_key_for(page)
        self.push(kind)
        symbol = self._page_symbol(page)
        if not symbol:
            return
        try:
            payload = self.account_payload(
                symbol=symbol, key=self.account_key_for(page))
            payload['symbol'] = symbol
            payload['page'] = str(page or '')
            self.push(payload)
        except Exception:                                        # noqa: BLE001
            ...

    def _on_set_account_kind(self, payload=None) -> None:
        """切换账户（**按页面独立**：`page` = 页签 id，空 = 首页 ✓）"""
        payload = payload or {}
        key = str(payload.get('key') or payload.get('kind') or '').lower()
        page = str(payload.get('page') or '')
        cell = payload.get('cell')
        self.set_account_kind(key, page, cell)
        if not page:
            self.push({'type': 'home_account',
                       'account': self.home_account()})

    def _on_account_kind(self, payload=None) -> None:
        """前端要账户目录（首页 / 某一页的当前 key ✓）"""
        payload = payload or {}
        page = str(payload.get('page') or '')
        cell = payload.get('cell')
        if self.is_local_page(page):
            kind = self.local_account_kind_payload()
            kind['page'] = page
            if cell is not None and str(cell) != '':
                kind['cell'] = int(cell)
            self.push(kind)
            return
        if page and self.is_replaying(self._page_symbol(page)):
            symbol = self._page_symbol(page)
            kind = self.replay_account_kind_payload(symbol, page)
            if cell is not None and str(cell) != '':
                kind['cell'] = int(cell)
            self.push(kind)
            return
        kind = self.account_kind_payload()
        if page:
            kind['page'] = page
            has_cell = cell is not None and str(cell) != ''
            kind['active'] = self.account_key_for(
                f'{page}#{int(cell)}' if has_cell else page)
            if has_cell:
                kind['cell'] = int(cell)
        self.push(kind)

    def _on_home_account_kind(self, payload=None) -> None:
        """首页账户卡切换账户（快期模拟 / 富途模拟 / TqAccount ✓）

        兼容旧写法：`kind` = futures / stocks；新写法：`key` = kq / futu / real ✓
        """
        payload = payload or {}
        key = str(payload.get('key') or '').lower()
        if not key:
            kind = str(payload.get('kind') or '').lower()
            key = 'futu' if kind == 'stocks' else 'kq'
        # ★ 首页下拉框**只切首页**（不影响任何图表页 ✓ 用户 2026-11-05）
        self.set_account_kind(key, '')
        self.push({'type': 'home_account', 'account': self.home_account()})

    def _fast_account_payload(self, symbol: str = '', key: str = '',
                              timeout: float = 1.5) -> dict[str, Any]:
        """拿账户补丁，但**最多等 `timeout` 秒**（超时用上一份缓存 ✓）

        用户实测 2026-11-18：pp2701 有**限价挂单**时切换账户"完全没反应" ——
        实盘账户的 `get_order()` / `get_position()` 在这时可能阻塞好几秒，
        命令线程被拖住，补丁一直发不出来 ✗

        现在：后台线程取数据；超时就用上一个成功的补丁（标 `stale`），
        下一拍自然会刷新成最新值 ✓
        """
        cache = getattr(self, '_account_cache', None)
        if cache is None:
            cache = self._account_cache = {}
        slot = (str(symbol or ''), str(key or ''))
        box: dict[str, Any] = {}

        def run() -> None:
            try:
                box['payload'] = self.account_payload(symbol=symbol, key=key)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 账户补丁失败: {error!r}')

        worker = threading.Thread(target=run, name='desk-account',
                                  daemon=True)
        worker.start()
        worker.join(timeout)
        payload = box.get('payload') or {}
        if payload and not payload.get('empty'):
            cache[slot] = payload
            return payload
        cached = cache.get(slot)
        if cached:
            stale = dict(cached)
            stale['stale'] = True
            return stale
        return payload or {'type': 'account', 'empty': True}

    def account_view(self):
        """账户面板视图（惰性建；失败 → None ✓）"""
        if self.accounts is None:
            try:
                from .accounts import AccountView
                self.accounts = AccountView(self)
                # 登录实盘 → 默认选中 index 1（快期模拟是 0）
                preferred = int(getattr(self, '_preferred_account_index', 0))
                try:
                    self.accounts.index = max(
                        0, min(preferred, len(self.accounts.labels()) - 1))
                except Exception:                            # noqa: BLE001
                    ...
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 账户面板不可用: {error!r}')
                return None
        return self.accounts

    def account_payload(self, limit: int = 100, symbol: str = '',
                        key: str = '', *, tables_ttl: float = 0.0):
        """账户 / 持仓 / 委托 / 成交（跟**看盘 tab 的合约**走 ✓）

        以前没有 `symbol` → `AccountView.api()` 用报价页筛选：
        报价页停在「股票」时会显示股票账户，天勤刚下的单自然看不到 ✗
        """
        # ★ 本地图表的 CSV 合约：**永远**只显示本地模拟账户 ✓
        #   （切实盘 / 快期模拟都不能影响它——用户 2026-11-2x 要求）
        if self.is_local_symbol(symbol):
            try:
                return self.local_account_payload(symbol)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 本地模拟账户失败: {error!r}')
                return {'type': 'local_account', 'kind': 'local',
                        'empty': True}
        # ★ 回放中：账户面板显示**本地模拟账户**（和本地图表一样 ✓）
        if self.is_replaying(symbol):
            try:
                return self.replay_account_payload(symbol)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 回放账户失败: {error!r}')
        view = self.account_view()
        if view is None:
            return {'type': 'account', 'empty': True}
        try:
            account_key = key or self.account_key_for(
                f'chart:{symbol}' if symbol else '')
            if tables_ttl:
                try:
                    return view.payload(limit, symbol, account_key,
                                        tables_ttl=tables_ttl)
                except TypeError:
                    return view.payload(limit, symbol, account_key)
            return view.payload(limit, symbol, account_key)
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 账户数据失败: {error!r}')
            return {'type': 'account', 'empty': True}

    def _account_scope(self, trader, scope: str):
        """把下单目标钉在某个账户上（老 trader / 测试替身没有 `account_scope`
        时退化成"不做作用域" ✓）"""
        scope = str(scope or '')
        if not scope or scope == 'local':
            return nullcontext()
        factory = getattr(trader, 'account_scope', None)
        if not callable(factory):
            return nullcontext()
        try:
            return factory(scope)
        except Exception:                                    # noqa: BLE001
            return nullcontext()

    def _on_account(self, payload) -> None:
        """切回看盘 tab / 刷新按钮 → 立刻推一次账户面板 ✓

        前端会带 `page` / `cell`：以前忽略它们、总推 `tabs` 里的**第一个**
        合约 → 同合约多页 / 多标签时拿到的是别页的账户（下拉框与资金卡
        对不上 ✗）
        """
        payload = payload or {}
        page = str(payload.get('page') or '')
        cell = payload.get('cell')
        symbol = str(payload.get('symbol') or '')
        if page and not page.startswith('chart:'):
            page = ''
        if not symbol and page:
            if cell is not None and str(cell) != '':
                symbol = self._cell_symbol(page, cell)
            else:
                symbol = self._page_symbol(page)
        if not symbol:
            symbol = next(iter(self.tabs), '')
            page = ''
        if not getattr(self, 'offline', False):
            account_diag(
                f'on_account page={page} cell={cell} symbol={symbol} '
                f'raw={payload!r}')
        self.push(self._account_patch(symbol, page))

    def _restart_chart_strategies_for_account(self) -> None:
        """切账户后，图表里的策略要按**新账户**重新绑定/运行 ✓

        旧 runner / TqObjs 还指向旧账户；只改 AccountView.index 不会影响它。
        这里先清掉旧策略，再用同一文件按当前合约重跑一遍。
        """
        for symbol, info in list(self.tabs.items()):
            path = str((info.get('strategy') or {}).get('path') or '')
            if not path:
                continue
            old = dict(info)
            # ★ 天勤 `Base._tqobjs` 是全局缓存（按合约名）；不删的话
            #   新账户还会复用旧账户的 TqObjs / TargetPosTask → 仍下到旧账户 ✗
            try:
                from ..utils import Base as _Base
                old_runner = info.get('strategy_runner')
                names = list(symbol)
                if old_runner is not None and hasattr(old_runner,
                                                      'update_symbols'):
                    names += list(old_runner.update_symbols())
                for name in names:
                    _Base._tqobjs.pop(str(name or ''), None)
            except Exception:                                    # noqa: BLE001
                ...
            for key in ('strategy_items', 'strategy', 'strategy_runner',
                        'strategy_config', '_strat_stamp', '_strat_at',
                        'strategy_groups', '_strat_frame_cache'):
                info.pop(key, None)
            try:
                feed = info.get('feed') or pick_feed(self.feeds, symbol)
                cycle = int(info.get('cycle') or 60)
                frame = (feed.klines(symbol, cycle, self.tab_length(info))
                         if feed is not None else None)
                if frame is not None:
                    self._add_strategy_to_chart(
                        symbol, path, frame, cycle,
                        cls_name=str((old.get('strategy') or {}).get('name')
                                     or ''))
                    self.push(self.indicator_payload(symbol))
            except Exception as error:                           # noqa: BLE001
                self.push_log(
                    f'切换账户后重绑策略 {symbol} 失败：{error!r}', 'warning')
                # 失败也别让旧策略复活
                for key in ('strategy_items', 'strategy',
                            'strategy_runner'):
                    info.pop(key, None)
                _ = old

    def current_account_identity(self) -> str:
        """当前账户身份串（换账户时用来保留选择 ✓）"""
        view = self.account_view()
        if view is None:
            return ''
        try:
            return str(view.identity_of(view.current()) or '')
        except Exception:                                        # noqa: BLE001
            return ''

    def _on_switch_account(self, payload) -> None:
        """账户页切换：快期模拟 / 实盘（TqMultiAccount ✓）

        切换是**全局**的：图表策略、策略实盘都跟随；旧账户已成交持仓不会自动平。
        """
        view = self.account_view()
        if view is None:
            return
        try:
            index = int(payload.get('index') or 0)
        except (TypeError, ValueError):
            index = 0
        old_index = int(view.index)
        view.switch(index)
        if old_index == view.index:
            return
        # ★ TargetPosTask 是**按 symbol 缓存**的，里面绑定了旧 account →
        #   不清的话「平/反/全」还会发到旧模拟/实盘账户 ✗
        trader = getattr(self, 'trader', None)
        if trader is not None:
            try:
                trader.clear_account_cache()
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'清理旧账户目标仓缓存失败：{error!r}', 'warning')
        labels = view.labels()
        current = labels[view.index] if labels else ''
        try:
            self._real_account = bool(account_is_real(view.current()))
        except Exception:                                        # noqa: BLE001
            ...
        self.push_log(f'切换交易账户 → {current}', 'success')
        # 图表策略重新绑定到当前账户 ✓
        self._restart_chart_strategies_for_account()
        # 策略实盘如果正在跑：用同一文件/参数按新账户重启（**所有** ✓）
        self._restart_strategy_live_all()
        self.push(self._account_patch())

    COMMANDS: ClassVar[dict[str, str]] = {
        'home_account_kind': '_on_home_account_kind',
        'set_account_kind': '_on_set_account_kind',
        'account_kind': '_on_account_kind',
        'account': '_on_account',
        'switch_account': '_on_switch_account',
    }

    def default_account_key(self) -> str:
        """默认账户 key（首页 / 任一实时图表里最近一次切换的账户 ✓）

        用户 2026-11-24 要求：首页账户概览和所有实时图表中切到的账户
        都记为默认账户；**新开**实时图表时从这里起步。
        """
        return str(getattr(self, '_default_account_key', '') or '')

