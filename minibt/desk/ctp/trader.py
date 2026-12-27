"""CTP 交易客户端（骨架：**实盘联调前不启用**）。

⚠ 重要：本文件在**没有真实 SimNow / 期货公司账号联调**之前，**不要**当成
可用交易通道。默认 ``enabled=False``；登录框里勾「启用交易」才会构造并在
连接成功后把 `CtpFeed.supports_trade` 打开。

提供两套口子：

1. **CTP 原生**：``query_positions()`` / ``query_account()`` / ``query_orders()``
   （`ReqQryInvestorPosition` / `ReqQryTradingAccount` / `ReqQryOrder`）
2. **tqsdk 兼容 shim**（`Trading` 现有代码直接就能用）：
   ``get_position(symbol)`` / ``get_position_list()`` / ``get_order(order_id)``
   / ``get_order_list()`` / ``get_account()`` / ``insert_order(...)`` / ``cancel_order(id)``

字段映射（CTP → desk）：

* ``Direction``：``0`` 买 / ``1`` 卖
* ``CombOffsetFlag``：``0`` 开仓 / ``1`` 平仓 / ``3`` 平今 / ``4`` 平昨
* ``OrderPriceType``：``1`` 市价 / ``2`` 限价
* ``OrderStatus``：``0`` 全成交 / ``1`` 部分成交 / ``3`` 未成交在队列 /
  ``5`` 已撤 / ``a`` 未知
"""
from __future__ import annotations

import itertools
import os
import threading
import time
from types import SimpleNamespace
from typing import Any

from .client import CtpError, as_dict, default_flow_dir, field, load_api, write_auth_key
from .profiles import profile as profile_of

#: 交易所 → 平今/平昨要求（上期所 / 能源中心必须区分 ✓）
SPLIT_CLOSE_EXCHANGES = ('SHFE', 'INE')

#: CTP OrderStatus → desk（tqsdk 风格）状态
_STATUS = {
    '0': 'FINISHED',          # 全部成交
    '1': 'ALIVE',             # 部分成交还在队列
    '2': 'ALIVE',             # 部分成交不在队列
    '3': 'ALIVE',             # 未成交在队列
    '4': 'ALIVE',             # 未成交不在队列
    '5': 'CANCELLED',         # 已撤
    'a': 'ALIVE',             # 未知
    'b': 'ALIVE',             # 未触发
    'c': 'ALIVE',             # 已触发
}


def _float(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value, default=0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _error_text(error) -> str:
    data = as_dict(error)
    return str(data.get('ErrorMsg') or data.get('ErrorID') or '')


class CtpTraderClient:
    """CTP 交易客户端（骨架；需真实柜台联调后才建议启用 ✓）"""

    def __init__(self, *, front: str = '', broker_id: str = '',
                 user_id: str = '', password: str = '',
                 app_id: str = '', auth_code: str = '',
                 flow_dir: str = '', product_info: str = '',
                 exchange_map: dict[str, str] | None = None,
                 label: str = '', simulated: bool | None = None,
                 on_order=None, on_trade=None, on_log=None) -> None:
        self.front = str(front or '').strip()
        self.broker_id = str(broker_id or '').strip()
        self.user_id = str(user_id or '').strip()
        self.password = str(password or '')
        self.app_id = str(app_id or '').strip()
        self.auth_code = str(auth_code or '').strip()
        self.flow_dir = str(flow_dir or '').strip() or default_flow_dir(
            self.user_id)
        self.product_info = str(product_info or '').strip()
        #: desk 交易所前缀 → 柜台 ``ExchangeID``（XTP 等股票柜台可能要 SH/SZ）
        self.exchange_map = {
            str(key).upper(): str(value)
            for key, value in (exchange_map or {}).items()}
        env_map = str(os.environ.get('MINIBT_DESK_XTP_EXCHANGE_MAP') or '')
        for item in env_map.split(','):
            if ':' in item:
                key, _, value = item.partition(':')
                self.exchange_map[key.strip().upper()] = value.strip()
        #: 界面 / 日志里的账户名（默认按柜台类型）
        entry = profile_of(os.environ.get('MINIBT_DESK_CTP_PROFILE') or 'ctp')
        self.label = str(label or ('XTP 账户（中泰）' if entry['key'] == 'xtp'
                                   else 'CTP 交易账户'))
        self.simulated = (bool(entry.get('simulated'))
                          if simulated is None else bool(simulated))
        self.on_order = on_order
        self.on_trade = on_trade
        self.on_log = on_log
        self._api = None
        self._trader = None
        self._lock = threading.RLock()
        self._connected = False
        self._ready = False
        self._authenticated = False
        self._login_event = threading.Event()
        self._position_event = threading.Event()
        self._account_event = threading.Event()
        self._order_event = threading.Event()
        self._trade_event = threading.Event()
        self._trade_query_at = 0.0
        self._order_query_at = 0.0
        self._error = ''
        self._orders: dict[str, dict] = {}
        self._positions: dict[str, dict] = {}
        #: 查询中的临时持仓（**查完才替换**，避免查询瞬间“没有持仓” ✗）
        self._pending_positions: dict[str, dict] | None = None
        self._account: dict = {}
        self._order_rows: list[dict] = []
        self._instruments: list[dict] = []
        self._instruments_event = threading.Event()
        self._position_rows: list[dict] = []
        self._trade_rows: list[dict] = []
        self._closed = False
        self._ref = itertools.count(1)
        self._order_seq = itertools.count(1)
        #: 重连次数（登录成功过之后再握手算一次 ✓）
        self._reconnects = 0
        self._ever_ready = False
        #: 后台查询节流（**UI 调用绝不阻塞** ✓）
        self._last_refresh: dict[str, float] = {}
        self._refreshing: dict[str, bool] = {}

    # ------------------------------------------------------------ 状态
    @property
    def connected(self) -> bool:
        return bool(self._ready and not self._closed)

    @property
    def error(self) -> str:
        return self._error

    @property
    def reconnects(self) -> int:
        return int(self._reconnects)

    def log(self, text: str) -> None:
        if callable(self.on_log):
            try:
                self.on_log(str(text))
            except Exception:                                # noqa: BLE001
                ...

    # ------------------------------------------------------------ 连接
    def start(self, timeout: float = 15.0) -> bool:
        """连接交易前置 → 认证（可选）→ 登录 → 结算确认（阻塞到 ready ✓）"""
        if not self.front:
            raise CtpError('CTP 交易前置地址为空')
        if not self.user_id:
            raise CtpError('CTP 需要「投资者账号」')
        api = load_api()
        self._api = api
        owner = self

        class _Handlers:                             # CTP 回调（两种绑定共用）
            # ---- 连接 / 登录 ----
            def OnFrontConnected(self):
                owner._connected = True
                owner.log('CTP 交易前置已连接')
                owner._authenticate()

            def OnFrontDisconnected(self, reason):
                owner._connected = False
                owner._ready = False
                owner.log(f'CTP 交易前置断开（{reason}）')

            def OnRspAuthenticate(self, data, error, reqid, last):
                code = _int(as_dict(error).get('ErrorID'))
                if code:
                    owner._error = f'CTP 认证失败：{_error_text(error)}'
                    owner.log(owner._error)
                    owner._login_event.set()
                    return
                owner._authenticated = True
                owner._login()

            def OnRspUserLogin(self, data, error, reqid, last):
                if _int(as_dict(error).get('ErrorID')):
                    owner._error = f'CTP 登录失败：{_error_text(error)}'
                    owner.log(owner._error)
                    owner._login_event.set()
                    return
                owner._settle_confirm()

            def OnRspSettlementInfoConfirm(self, data, error, reqid, last):
                if _int(as_dict(error).get('ErrorID')):
                    owner._error = (f'CTP 结算确认失败：'
                                    f'{_error_text(error)}')
                    owner.log(owner._error)
                    owner._login_event.set()
                    return
                reconnected = owner._ever_ready
                owner._ready = True
                owner._ever_ready = True
                if reconnected:
                    owner._reconnects += 1
                    owner.log(f'CTP 交易重连（第 {owner._reconnects} 次）')
                    owner._after_ready()
                owner.log(f'CTP 交易登录成功（{owner.user_id}）')
                owner._login_event.set()

            # ---- 报单 / 成交 ----
            def OnRspOrderInsert(self, data, error, reqid, last):
                if _int(as_dict(error).get('ErrorID')):
                    owner._mark_reject(data, _error_text(error))

            def OnErrRtnOrderInsert(self, data, error):
                owner._mark_reject(data, _error_text(error))

            def OnRtnOrder(self, data):
                owner._update_order(as_dict(data))

            def OnRtnTrade(self, data):
                item = as_dict(data)
                with owner._lock:
                    owner._trade_rows.append(item)
                    owner._trade_rows = owner._trade_rows[-500:]
                if callable(owner.on_trade):
                    try:
                        owner.on_trade(item)
                    except Exception:                        # noqa: BLE001
                        ...

            # ---- 查询 ----
            def OnRspQryInvestorPosition(self, data, error, reqid, last):
                item = as_dict(data) if data else {}
                if item:
                    exchange = str(item.get('ExchangeID') or '')
                    native = str(item.get('InstrumentID') or '')
                    key = f'{exchange}.{native}'
                    with owner._lock:
                        target = (owner._pending_positions
                                  if owner._pending_positions is not None
                                  else owner._positions)
                        current = dict(target.get(key) or {})
                        current['symbol'] = key
                        # ★ XTP 的 `Position` 有时只含昨日仓位，今天新买的在
                        #   `TodayPosition`；用 max(Position, 昨仓+今仓) 兼容 ✓
                        def _total() -> int:
                            position = _int(item.get('Position'))
                            yd = _int(item.get('YdPosition'))
                            today = _int(item.get('TodayPosition'))
                            return max(position, yd + today, 0)
                        current['pos_long'] = (
                            _int(current.get('pos_long'))
                            + (_total() if str(
                                item.get('PosiDirection')) == '2' else 0))
                        current['pos_short'] = (
                            _int(current.get('pos_short'))
                            + (_total() if str(
                                item.get('PosiDirection')) == '3' else 0))
                        if str(item.get('PosiDirection')) == '2':
                            current['pos_long_today'] = (
                                _int(current.get('pos_long_today'))
                                + _int(item.get('TodayPosition')))
                            current['pos_long_his'] = (
                                _int(current.get('pos_long_his'))
                                + _int(item.get('YdPosition')))
                        else:
                            current['pos_short_today'] = (
                                _int(current.get('pos_short_today'))
                                + _int(item.get('TodayPosition')))
                            current['pos_short_his'] = (
                                _int(current.get('pos_short_his'))
                                + _int(item.get('YdPosition')))
                        target[key] = current
                        owner._position_rows.append(item)
                        owner._position_rows = owner._position_rows[-2000:]
                if last or _int(as_dict(error).get('ErrorID')):
                    with owner._lock:
                        if owner._pending_positions is not None:
                            if owner._pending_positions:
                                owner._positions = owner._pending_positions
                            owner._pending_positions = None
                    owner._position_event.set()

            def OnRspQryTradingAccount(self, data, error, reqid, last):
                item = as_dict(data)
                if item:
                    with owner._lock:
                        owner._account = item
                owner._account_event.set()

            def OnRspQryTrade(self, data, error, reqid, last):
                item = as_dict(data) if data else {}
                if item:
                    with owner._lock:
                        owner._trade_rows.append(item)
                        owner._trade_rows = owner._trade_rows[-500:]
                if last or _int(as_dict(error).get('ErrorID')):
                    owner._trade_event.set()

            def OnRspQryOrder(self, data, error, reqid, last):
                item = as_dict(data) if data else {}
                if item:
                    with owner._lock:
                        owner._order_rows.append(item)
                        owner._order_rows = owner._order_rows[-1000:]
                if last or _int(as_dict(error).get('ErrorID')):
                    owner._order_event.set()

            def OnRspQryInstrument(self, data, error, reqid, last):
                item = as_dict(data)
                if item:
                    with owner._lock:
                        owner._instruments.append(item)
                info = as_dict(error)
                if int(info.get('ErrorID') or 0):
                    owner._error = f'CTP 查合约失败：{_error_text(error)}'
                    owner.log(owner._error)
                if last or int(info.get('ErrorID') or 0):
                    owner._instruments_event.set()

            def OnRspError(self, error, reqid, last):
                owner._error = f'CTP 回报错误：{_error_text(error)}'

        try:
            os.makedirs(self.flow_dir, exist_ok=True)
        except OSError:
            ...
        try:
            if getattr(api, 'TraderSpi', None) is not None:
                # openctp-ctp 6.7.x：SPI 订阅者 + CreateFtdcTraderApi 工厂 ✓
                _spi_cls = type('_TraderSpi', (api.TraderSpi,), {
                    name: value for name, value in vars(_Handlers).items()
                    if name.startswith('On')})
                spi = _spi_cls()
                self._spi = spi
                trader = api.TraderApi.CreateFtdcTraderApi(
                    self.flow_dir + os.sep)
                trader.RegisterSpi(spi)
                self._trader = trader
                trader.SubscribePrivateTopic(0)
                trader.SubscribePublicTopic(0)
                trader.RegisterFront(self.front)
                trader.Init()
            else:
                # vnpy_ctp / 老 openctp：直接继承 TraderApi ✓
                class _Trader(api.TraderApi, _Handlers):  # type: ignore[misc]
                    def __init__(self):
                        try:
                            super().__init__()
                        except Exception:                # noqa: BLE001
                            ...
                trader = _Trader()
                self._trader = trader
                trader.CreateFtdcTraderApi(self.flow_dir + os.sep)
                trader.SubscribePrivateTopic(0)
                trader.SubscribePublicTopic(0)
                trader.RegisterFront(self.front)
                trader.Init()
        except Exception as error:
            self._error = f'CTP 交易初始化失败：{error!r}'
            raise CtpError(self._error) from error
        self._login_event.wait(max(3.0, float(timeout)))
        if not self.connected:
            if not self._error:
                self._error = 'CTP 交易登录超时（检查前置 / 账号 / 网络）'
            raise CtpError(self._error)
        return True

    def _authenticate(self) -> None:
        trader = self._trader
        if trader is None:
            return
        if not self.app_id and not self.auth_code:
            self._login()                        # 老柜台不要求认证 ✓
            return
        request = field(
            self._api, 'td', 'CThostFtdcReqAuthenticateField', {
                'BrokerID': self.broker_id, 'UserID': self.user_id,
                'AppID': self.app_id, 'AuthCode': ''})
        if self.auth_code:
            write_auth_key(request, self.auth_code)
        trader.ReqAuthenticate(request, self._next())

    def _login(self) -> None:
        trader = self._trader
        if trader is None:
            return
        try:
            trader.ReqUserLogin(field(
                self._api, 'td', 'CThostFtdcReqUserLoginField', {
                    'BrokerID': self.broker_id, 'UserID': self.user_id,
                    'Password': self.password}), self._next())
        except Exception as error:                           # noqa: BLE001
            self._error = f'CTP 登录请求失败：{error!r}'
            self._login_event.set()

    def _settle_confirm(self) -> None:
        trader = self._trader
        if trader is None:
            return
        try:
            trader.ReqSettlementInfoConfirm(field(
                self._api, 'td', 'CThostFtdcSettlementInfoConfirmField', {
                    'BrokerID': self.broker_id,
                    'InvestorID': self.user_id}), self._next())
        except Exception as error:                           # noqa: BLE001
            self._error = f'CTP 结算确认失败：{error!r}'
            self._login_event.set()

    def _after_ready(self) -> None:
        """重连后补查状态（持仓 / 资金 / 委托）—— 后台线程，不阻塞界面 ✓"""
        if self._closed:
            return
        self._last_refresh.clear()          # 绕过 3 秒节流，立刻补一次
        for which in ('positions', 'account', 'orders'):
            try:
                self.refresh(which)
            except Exception:                                # noqa: BLE001
                ...

    def _next(self) -> int:
        return next(self._ref)

    # ------------------------------------------------------------ 报单
    def insert_order(self, symbol: str, direction: str, offset: str,
                     volume: int, limit_price=None, **kwargs) -> Any:
        """下单（tqsdk 形状）：返回带 ``order_id`` 的对象给 `Trading` 记账 ✓"""
        del kwargs                                    # account=… 忽略
        exchange, _, native = str(symbol).partition('.')
        if not native:
            raise ValueError(f'合约代码不合法：{symbol}')
        exchange = self.exchange_map.get(exchange.upper(), exchange.upper())
        side = str(direction or '').upper()
        act = str(offset or 'OPEN').upper()
        volume = max(1, _int(volume, 1))
        price = _float(limit_price)
        market = price <= 0
        use_offset = '0' if act == 'OPEN' else '1'
        if act == 'CLOSE' and exchange.upper() in SPLIT_CLOSE_EXCHANGES:
            # 有今仓就平今（否则柜台拒单：“平昨/平今”不匹配）
            today = self._today_volume(symbol, side)
            if today > 0:
                use_offset = '3'
        ref = str(next(self._order_seq))
        request = {
            'BrokerID': self.broker_id, 'InvestorID': self.user_id,
            'UserID': self.user_id,
            'InstrumentID': native, 'ExchangeID': exchange.upper(),
            'OrderRef': ref,
            'Direction': '0' if side == 'BUY' else '1',
            'CombOffsetFlag': use_offset,
            'CombHedgeFlag': '1',
            'OrderPriceType': '1' if market else '2',
            'LimitPrice': 0.0 if market else price,
            'VolumeTotalOriginal': volume,
            'TimeCondition': '3' if market else '1',
            'VolumeCondition': '1',
            'MinVolume': 1,
            'ContingentCondition': '1',
            'StopPrice': 0.0,
            'ForceCloseReason': '0',
            'IsAutoSuspend': 0,
            'RequestID': self._next(),
        }
        local_id = f'{self.user_id}-{ref}'
        raw = {'OrderRef': ref, 'InstrumentID': native,
               'ExchangeID': exchange.upper(), 'Direction': request['Direction'],
               'CombOffsetFlag': use_offset,
               'VolumeTotalOriginal': volume, 'LimitPrice': request['LimitPrice'],
               'OrderStatus': '3', 'StatusMsg': '', 'FrontID': '',
               'SessionID': '', 'OrderSysID': ''}
        with self._lock:
            self._orders[local_id] = raw
        trader = self._trader
        if trader is None:
            raise CtpError('CTP 交易未连接')
        trader.ReqOrderInsert(field(self._api, 'td',
                                     'CThostFtdcInputOrderField', request),
                               request['RequestID'])
        return self._order_obj(local_id, raw)

    def cancel_order(self, order_id: str, **kwargs) -> str:
        """撤单（`order_id` 用 `insert_order` 返回的那个 ✓）"""
        del kwargs
        with self._lock:
            raw = dict(self._orders.get(str(order_id)) or {})
        if not raw:
            raise ValueError(f'找不到委托：{order_id}')
        trader = self._trader
        if trader is None:
            raise CtpError('CTP 交易未连接')
        request = {
            'BrokerID': self.broker_id, 'InvestorID': self.user_id,
            'UserID': self.user_id,
            'InstrumentID': raw.get('InstrumentID', ''),
            'ExchangeID': raw.get('ExchangeID', ''),
            'OrderRef': raw.get('OrderRef', ''),
            'FrontID': _int(raw.get('FrontID')),
            'SessionID': _int(raw.get('SessionID')),
            'OrderSysID': raw.get('OrderSysID', ''),
            'ActionFlag': '0', 'LimitPrice': 0.0, 'VolumeChange': 0,
            'OrderActionRef': self._next(),
            'RequestID': self._next(),
        }
        trader.ReqOrderAction(field(
            self._api, 'td', 'CThostFtdcInputOrderActionField', request),
            request['RequestID'])
        return f'已提交撤单：{order_id}'

    # ------------------------------------------------------------ 回报
    def _mark_reject(self, data: dict, text: str) -> None:
        raw = as_dict(data)
        ref = str(raw.get('OrderRef') or '')
        local_id = f'{self.user_id}-{ref}' if ref else ref
        with self._lock:
            current = dict(self._orders.get(local_id) or {})
            current.update(raw)
            current['OrderStatus'] = 'rejected'
            current['StatusMsg'] = text or '下单被拒绝'
            self._orders[local_id] = current
        self._error = text
        self.log(f'CTP 拒单：{text}')

    def _update_order(self, raw: dict) -> None:
        ref = str(raw.get('OrderRef') or '')
        if not ref:
            return
        local_id = f'{self.user_id}-{ref}'
        with self._lock:
            current = dict(self._orders.get(local_id) or {})
            current.update(raw)
            self._orders[local_id] = current
        if callable(self.on_order):
            try:
                self.on_order(raw)
            except Exception:                                # noqa: BLE001
                ...

    def _order_obj(self, order_id: str, raw: dict) -> SimpleNamespace:
        status = str(raw.get('OrderStatus') or '')
        mapped = 'REJECTED' if status == 'rejected' else _STATUS.get(
            status, 'ALIVE')
        total = _int(raw.get('VolumeTotalOriginal'))
        traded = _int(raw.get('VolumeTraded'))
        exchange = str(raw.get('ExchangeID') or '')
        native = str(raw.get('InstrumentID') or '')
        return SimpleNamespace(
            order_id=order_id,
            instrument_id=f'{exchange}.{native}' if exchange else native,
            status=mapped,
            last_msg=str(raw.get('StatusMsg') or ''),
            volume_orign=total, volume_left=max(0, total - traded),
            trade_price=_float(raw.get('LimitPrice')) or None,
            direction=str(raw.get('Direction') or ''),
            offset=str(raw.get('CombOffsetFlag') or ''),
        )

    # ------------------------------------------------- tqsdk 兼容查询
    def get_order(self, order_id: str = '', **kwargs):
        del kwargs
        if not order_id and (not self._order_rows
                             or time.monotonic() - self._order_query_at > 3):
            # 账户面板四张表：本地只有 OnRtnOrder 时可能为空 → 主动查一次 ✓
            self._order_query_at = time.monotonic()
            try:
                self.query_orders(timeout=3.0)
            except Exception:                                # noqa: BLE001
                ...
        with self._lock:
            if order_id:
                raw = self._orders.get(str(order_id))
                return self._order_obj(str(order_id), raw) if raw else None
            return [self._order_obj(key, raw)
                    for key, raw in self._orders.items()]

    def get_order_list(self, **kwargs):
        del kwargs
        return list(self._order_rows)

    @staticmethod
    def _trade_obj(row: dict) -> SimpleNamespace:
        exchange = str(row.get('ExchangeID') or '')
        native = str(row.get('InstrumentID') or '')
        return SimpleNamespace(
            trade_id=str(row.get('TradeID') or ''),
            order_id=str(row.get('OrderRef') or ''),
            instrument_id=f'{exchange}.{native}' if exchange else native,
            volume=int(_int(row.get('Volume'))),
            price=_float(row.get('Price')) or 0.0,
            direction=str(row.get('Direction') or ''),
            offset=str(row.get('OffsetFlag') or ''),
            trade_date_time=' '.join(str(row.get(key) or '')
                                     for key in ('TradingDay', 'TradeTime')
                                     if row.get(key)))

    def get_trade(self, trade_id: str = '', **kwargs):
        del kwargs
        if not trade_id and (not self._trade_rows
                             or time.monotonic() - self._trade_query_at > 3):
            self._trade_query_at = time.monotonic()
            try:
                self.query_trades(timeout=3.0)
            except Exception:                                # noqa: BLE001
                ...
        with self._lock:
            rows = list(self._trade_rows)
        items: list[SimpleNamespace] = []
        seen: set[str] = set()
        for row in rows:
            item = self._trade_obj(row)
            if item.trade_id and item.trade_id in seen:
                continue
            seen.add(item.trade_id)
            items.append(item)
        if trade_id:
            for item in items:
                if item.trade_id == str(trade_id):
                    return item
            return None
        return items

    def get_trade_list(self, **kwargs):
        del kwargs
        return self.get_trade()

    def get_position(self, symbol: str = '', **kwargs):
        del kwargs
        self.refresh('positions')
        row = self._find_position(str(symbol))
        if not row:
            return None
        return self._position_obj(row)

    def _find_position(self, symbol: str) -> dict:
        """按 desk 代码找持仓：兼容柜台返回 ``SH.600000`` / ``SSE.600000`` ✓

        行情代码是 ``SSE.600000``，而 XTP / CTP 回报里的 ``ExchangeID``
        可能是 ``SH``（或反过来）→ 先精确匹配，再按「原生代码」后缀兜底，
        否则"有持仓却提示没有可平" ✗
        """
        symbol = str(symbol or '')
        native = symbol.split('.')[-1] if '.' in symbol else symbol
        exchange, _, _tail = symbol.partition('.')
        mapped = self.exchange_map.get(exchange.upper(), exchange.upper())
        candidates = [symbol, f'{mapped}.{native}']
        with self._lock:
            for key in candidates:
                row = self._positions.get(key)
                if row:
                    return dict(row)
            # 后缀匹配（交换所在不同柜台可能写法不同 ✓）
            for key, row in self._positions.items():
                if str(key).split('.')[-1] == native:
                    return dict(row)
        return {}

    def get_position_list(self, **kwargs):
        del kwargs
        self.refresh('positions')          # 后台查，不阻塞 UI ✓
        with self._lock:
            rows = [self._position_obj(as_dict(item))
                    for item in self._positions.values()]
        return rows

    @staticmethod
    def _position_obj(row: dict) -> SimpleNamespace:
        long_total = _int(row.get('pos_long'))
        short_total = _int(row.get('pos_short'))
        return SimpleNamespace(
            symbol=str(row.get('symbol') or ''),
            pos_long=long_total, volume_long=long_total,
            pos_short=short_total, volume_short=short_total,
            pos_long_today=_int(row.get('pos_long_today')),
            pos_short_today=_int(row.get('pos_short_today')),
            pos_long_his=_int(row.get('pos_long_his')),
            pos_short_his=_int(row.get('pos_short_his')),
            open_price_long=_float(row.get('open_price_long')),
            open_price_short=_float(row.get('open_price_short')),
        )

    def get_account(self, **kwargs):
        del kwargs
        self.refresh('account')
        with self._lock:
            data = dict(self._account)
        balance = _float(data.get('Balance'))
        available = _float(data.get('Available'))
        margin = _float(data.get('CurrMargin'))
        return SimpleNamespace(
            balance=balance, available=available,
            margin=margin, market_value=margin,
            float_profit=_float(data.get('PositionProfit')),
            position_profit=_float(data.get('PositionProfit')),
            close_profit=_float(data.get('CloseProfit')),
            commission=_float(data.get('Commission')),
            risk_ratio=(margin / balance) if balance else 0.0,
            currency='CNY',
        )

    def query_instruments(self, timeout: float = 20.0) -> list[dict]:
        """查全部合约（**交易接口**才支持；md 接口没有这一项 ✓）"""
        trader = self._trader
        if trader is None or not self.connected:
            return []
        with self._lock:
            self._instruments = []
        self._instruments_event.clear()
        try:
            trader.ReqQryInstrument(field(
                self._api, 'td', 'CThostFtdcQryInstrumentField', {}),
                self._next())
        except Exception as error:                           # noqa: BLE001
            self._error = f'CTP 查合约请求失败：{error!r}'
            return []
        self._instruments_event.wait(max(3.0, float(timeout)))
        with self._lock:
            return list(self._instruments)

    # ------------------------------------------------------------ 查询
    #: 后台查询的最小间隔（秒）——账户面板 / 持仓行每拍都会调 ✓
    REFRESH_INTERVAL = 3.0

    def refresh(self, which: str = 'positions') -> None:
        """**非阻塞**刷新持仓 / 资金（UI 线程只读缓存 ✓）

        `Trading` / 账户面板每 0.5 秒就会问一次持仓 —— 若在这里同步
        `ReqQryInvestorPosition`（要等柜台回报几十 ~ 几百毫秒，网络差时更久），
        整个窗口会卡住 ✗。所以：缓存直接返回，后台线程去查 ✓
        """
        if not self.connected:
            return
        which = str(which or 'positions').lower()
        if which not in ('positions', 'account', 'orders'):
            which = 'positions'
        now = time.monotonic()
        if self._refreshing.get(which):
            return
        if now - float(self._last_refresh.get(which) or 0.0) <                 self.REFRESH_INTERVAL:
            return
        self._last_refresh[which] = now
        self._refreshing[which] = True

        def work() -> None:
            try:
                if which == 'account':
                    self.query_account()
                elif which == 'orders':
                    self.query_orders()
                else:
                    self.query_positions()
            except Exception:                                # noqa: BLE001
                ...
            finally:
                self._refreshing[which] = False

        threading.Thread(target=work, daemon=True,
                         name=f'desk-ctp-{which}').start()

    def _today_volume(self, symbol: str, side: str) -> int:
        row = self._find_position(symbol)
        key = 'pos_long_today' if side == 'SELL' else 'pos_short_today'
        return _int(row.get(key))

    def query_positions(self, timeout: float = 8.0) -> list[dict]:
        """查持仓（阻塞到 ``OnRspQryInvestorPosition last`` ✓）"""
        trader = self._trader
        if trader is None or not self.connected:
            return []
        with self._lock:
            self._pending_positions = {}
            self._position_rows = []
        self._position_event.clear()
        request = {'BrokerID': self.broker_id, 'InvestorID': self.user_id}
        try:
            trader.ReqQryInvestorPosition(field(
                self._api, 'td', 'CThostFtdcQryInvestorPositionField',
                request), self._next())
        except Exception:
            with self._lock:
                self._pending_positions = None
            raise
        self._position_event.wait(max(1.0, float(timeout)))
        with self._lock:
            # 超时 / 没回报 → 保留旧持仓，别把面板清空 ✗
            if self._pending_positions is not None:
                self._pending_positions = None
            return list(self._position_rows)

    def query_account(self, timeout: float = 8.0) -> dict:
        trader = self._trader
        if trader is None or not self.connected:
            return {}
        self._account_event.clear()
        trader.ReqQryTradingAccount(field(
            self._api, 'td', 'CThostFtdcQryTradingAccountField',
            {'BrokerID': self.broker_id, 'InvestorID': self.user_id}),
            self._next())
        self._account_event.wait(max(1.0, float(timeout)))
        with self._lock:
            return dict(self._account)

    def query_trades(self, timeout: float = 8.0) -> list[dict]:
        """查成交（XTP / CTP 柜台都支持 ``ReqQryTrade`` ✓）"""
        trader = self._trader
        if trader is None or not self.connected:
            return []
        self._trade_event.clear()
        try:
            trader.ReqQryTrade(field(
                self._api, 'td', 'CThostFtdcQryTradeField',
                {'BrokerID': self.broker_id,
                 'InvestorID': self.user_id}), self._next())
        except Exception:                                    # noqa: BLE001
            return []
        self._trade_event.wait(max(1.0, float(timeout)))
        with self._lock:
            return list(self._trade_rows)

    def query_orders(self, timeout: float = 8.0) -> list[dict]:
        trader = self._trader
        if trader is None or not self.connected:
            return []
        with self._lock:
            self._order_rows = []
        self._order_event.clear()
        trader.ReqQryOrder(field(self._api, 'td', 'CThostFtdcQryOrderField',
                                  {'BrokerID': self.broker_id,
                                   'InvestorID': self.user_id}), self._next())
        self._order_event.wait(max(1.0, float(timeout)))
        with self._lock:
            rows = list(self._order_rows)
        # 查询结果同步进本地缓存 → 撤单后 get_order() 不再永远 ALIVE ✓
        for row in rows:
            self._update_order(row)
        return rows

    # ------------------------------------------------------------ 关闭
    def close(self) -> None:
        self._closed = True
        self._ready = False
        trader = self._trader
        self._trader = None
        if trader is None:
            return
        # ★ 先发登出：XTP 的 ClientID 固定 80，不登出的话柜台会认为
        #   「user already exists」→ 另一个 desk / 下一次登录都连不上 ✗
        try:
            logout = field(
                self._api, 'td', 'CThostFtdcUserLogoutField',
                {'BrokerID': self.broker_id, 'UserID': self.user_id})
            trader.ReqUserLogout(logout, self._next())
            time.sleep(0.3)
        except Exception:                                    # noqa: BLE001
            ...
        for name in ('Release', 'release'):
            closer = getattr(trader, name, None)
            if callable(closer):
                try:
                    closer()
                except Exception:                            # noqa: BLE001
                    ...
                break
