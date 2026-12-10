"""CTP 行情客户端（薄封装，**惰性 import**）。

支持两种 Python 绑定（谁装了用谁）：

* ``openctp-ctp``（推荐：``pip install openctp-ctp``）
* ``vnpy_ctp``

只做**行情**（MdApi）：连接、登录、订阅、查合约。
交易（TraderApi）留到实盘联调阶段——没有真实柜台不能瞎写 ✗

回调来自 CTP 自己的 C++ 线程 → 这里只做两件事：

1. 行情 tick 直接交给 ``on_tick(dict)``（`CtpFeed` 在锁里更新缓存）；
2. 查询结果（合约清单）塞进列表 + 唤醒等待的线程 ✓
"""
from __future__ import annotations

import importlib
import os
import threading
import time
import types
from collections.abc import Callable


class CtpError(RuntimeError):
    """CTP 连接 / 登录 / 查询失败（消息给人看 ✓）"""


def load_api():
    """找可用的 CTP 绑定，统一成 ``MdApi`` / ``TraderApi`` 两个类。

    openctp-ctp 6.7.2 把类放在 ``openctp_ctp.mdapi`` / ``tdapi`` 子模块
    （``CThostFtdcMdApi`` / ``CThostFtdcTraderApi``）；老版本和 vnpy_ctp
    则直接暴露 ``MdApi`` / ``TraderApi``。这里做一次适配 ✓
    """
    errors = []
    for name in ('openctp_ctp', 'vnpy_ctp'):
        try:
            module = importlib.import_module(name)
            md = getattr(module, 'MdApi', None) or getattr(
                getattr(module, 'mdapi', module), 'CThostFtdcMdApi', None)
            td = getattr(module, 'TraderApi', None) or getattr(
                getattr(module, 'tdapi', module), 'CThostFtdcTraderApi', None)
            if md is None or td is None:
                raise AttributeError('找不到 MdApi / TraderApi')
            md_mod = getattr(module, 'mdapi', module)
            td_mod = getattr(module, 'tdapi', module)
            return types.SimpleNamespace(
                MdApi=md, TraderApi=td, mdapi=md_mod, tdapi=td_mod,
                MdSpi=getattr(module, 'MdSpi', None)
                or getattr(md_mod, 'CThostFtdcMdSpi', None),
                TraderSpi=getattr(module, 'TraderSpi', None)
                or getattr(td_mod, 'CThostFtdcTraderSpi', None))
        except Exception as error:                            # noqa: BLE001
            errors.append(f'{name}: {error.__class__.__name__}')
    raise CtpError(
        '未安装 CTP 接口：请先 `pip install openctp-ctp`'
        '（或 `pip install vnpy_ctp`）' + (f'（已尝试：{", ".join(errors)}）'
                                         if errors else ''))


def field(api, side: str, name: str, values: dict):
    """openctp-ctp 的请求参数是 SWIG 结构体，不是 dict（vnpy_ctp 用 dict）✓

    side: ``'md'`` / ``'td'``；找不到结构体就退回 dict（兼容旧绑定）。
    """
    module = getattr(api, side + 'api', None)
    cls = getattr(module, name, None) if module is not None else None
    if cls is None:
        return dict(values)
    obj = cls()
    for key, value in values.items():
        try:
            setattr(obj, key, value)
        except Exception:                                    # noqa: BLE001
            ...
    return obj


def write_auth_key(request, key: str) -> None:
    """XTP / 长授权码：CTP 的 ``AuthCode`` 只有 17 字节。

    openctp 的 XTP 兼容层要求先写 AppID、再把超长授权码写到 AuthCode
    （越界覆盖后面的 AppID 字段）。SWIG 的 setter 会拒绝超长字符串，
    这里直接按 C 结构体内存布局写：

    ``BrokerID[11] + UserID[16] + UserProductInfo[11] = 38``，
    AuthCode 从偏移 38 开始，后面紧跟 AppID ✓
    """
    try:
        import ctypes
        pointer = int(request.this)
        raw = str(key or '').encode('utf-8')
        ctypes.memmove(pointer + 38, raw, len(raw))
        ctypes.memset(pointer + 38 + len(raw), 0, 1)
    except Exception:                                        # noqa: BLE001
        ...


def as_dict(obj) -> dict:
    """SWIG 回报结构体 / dict → 普通 dict（字段名保持 CTP 原样）✓"""
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return dict(obj)
    out = {}
    for name in dir(obj):
        if name.startswith('_') or name in ('this', 'thisown'):
            continue
        try:
            value = getattr(obj, name)
        except Exception:                        # noqa: BLE001,S112
            continue
        if callable(value):
            continue
        out[name] = value
    return out


def default_flow_dir(user_id: str = '') -> str:
    """CTP 流文件目录（登录后柜台会往这里写私有流 ✓）"""
    path = str(os.environ.get('MINIBT_DESK_CTP_FLOW') or '').strip()
    if path:
        return path
    base = os.path.join(os.path.expanduser('~'), '.minibt', 'ctp_flow')
    name = str(user_id or 'desk').strip() or 'desk'
    return os.path.join(base, name)


class CtpMdClient:
    """CTP 行情客户端（一个实例 = 一条 md 连接 ✓）"""

    def __init__(self, *, front: str = '', broker_id: str = '',
                 user_id: str = '', password: str = '',
                 flow_dir: str = '', on_tick: Callable[[dict], None] | None = None,
                 on_log: Callable[[str], None] | None = None) -> None:
        self.front = str(front or '').strip()
        self.broker_id = str(broker_id or '').strip()
        self.user_id = str(user_id or '').strip()
        self.password = str(password or '')
        self.flow_dir = str(flow_dir or '').strip() or default_flow_dir(
            self.user_id)
        self.on_tick = on_tick
        self.on_log = on_log
        self._api = None
        self._md = None
        self._lock = threading.RLock()
        self._connected = False
        self._logged_in = False
        self._login_event = threading.Event()
        self._instruments: list[dict] = []
        self._instruments_event = threading.Event()
        self._error = ''
        self._subscribed: set[str] = set()
        self._closed = False
        #: 重连次数（联调时看状态 ✓）
        self._reconnects = 0
        self._ever_connected = False

    # ------------------------------------------------------------ 状态
    @property
    def connected(self) -> bool:
        return bool(self._connected and self._logged_in and not self._closed)

    @property
    def error(self) -> str:
        return self._error

    @property
    def reconnects(self) -> int:
        return int(self._reconnects)

    @property
    def instruments(self) -> list[dict]:
        with self._lock:
            return list(self._instruments)

    def log(self, text: str) -> None:
        if callable(self.on_log):
            try:
                self.on_log(str(text))
            except Exception:                                # noqa: BLE001
                ...

    # ------------------------------------------------------------ 连接
    def start(self, timeout: float = 12.0) -> bool:
        """连接行情前置 + 登录（阻塞到登录回报；超时返回 False ✓）"""
        if not self.front:
            raise CtpError('CTP 行情前置地址为空（例如 '
                           'tcp://180.168.146.187:10211）')
        if not self.user_id:
            raise CtpError('CTP 需要「投资者账号」')
        api = load_api()
        self._api = api
        owner = self

        class _Handlers:                            # CTP 回调（两种绑定共用）
            def OnFrontConnected(self):
                if owner._ever_connected:
                    owner._reconnects += 1
                    owner.log(f'CTP 行情重连（第 {owner._reconnects} 次）')
                owner._ever_connected = True
                owner._connected = True
                owner._logged_in = False
                owner.log('CTP 行情前置已连接')
                owner._login()

            def OnFrontDisconnected(self, reason):
                owner._connected = False
                owner._logged_in = False
                owner.log(f'CTP 行情前置断开（{reason}）')

            def OnRspUserLogin(self, data, error, reqid, last):
                code = int(as_dict(error).get('ErrorID') or 0) \
                    if isinstance(error, dict) else 0
                if code:
                    owner._error = (f'CTP 登录失败：'
                                    f'{as_dict(error).get("ErrorMsg", code)}')
                    owner.log(owner._error)
                    owner._login_event.set()
                    return
                owner._logged_in = True
                owner.log(f'CTP 行情登录成功（{owner.user_id}）')
                # ★ 断线重连后**必须重放订阅**，否则报价永久停更 ✗
                owner._resubscribe()
                owner._login_event.set()

            def OnRspSubMarketData(self, data, error, reqid, last):
                return

            def OnRtnDepthMarketData(self, data):
                if not callable(owner.on_tick):
                    return
                try:
                    owner.on_tick(as_dict(data))
                except Exception as error:               # noqa: BLE001
                    owner._error = f'行情回调异常：{error!r}'

            def OnRspQryInstrument(self, data, error, reqid, last):
                item = as_dict(data) if data else {}
                if item:
                    with owner._lock:
                        owner._instruments.append(item)
                data_error = as_dict(error)
                if int(data_error.get('ErrorID') or 0):
                    owner._error = (f'CTP 查合约失败：'
                                    f'{data_error.get("ErrorMsg", "")}')
                    owner.log(owner._error)
                if last or int(data_error.get('ErrorID') or 0):
                    owner._instruments_event.set()

        try:
            os.makedirs(self.flow_dir, exist_ok=True)
        except OSError:
            ...
        try:
            if getattr(api, 'MdSpi', None) is not None:
                    # openctp-ctp 6.7.x：SPI 订阅者 + CreateFtdcMdApi 工厂 ✓
                _spi_cls = type('_Spi', (api.MdSpi,), {
                    name: value for name, value in vars(_Handlers).items()
                    if name.startswith('On')})
                spi = _spi_cls()
                self._spi = spi
                md = api.MdApi.CreateFtdcMdApi(self.flow_dir + os.sep)
                md.RegisterSpi(spi)
                self._md = md
                md.RegisterFront(self.front)
                md.Init()
            else:
                # vnpy_ctp / 老 openctp：直接继承 MdApi ✓
                class _Md(api.MdApi, _Handlers):         # type: ignore[misc]
                    def __init__(self):
                        try:
                            super().__init__()
                        except Exception:                # noqa: BLE001
                            ...
                md = _Md()
                self._md = md
                md.CreateFtdcMdApi(self.flow_dir + os.sep)
                md.RegisterFront(self.front)
                md.Init()
        except Exception as error:
            self._error = f'CTP 初始化失败：{error!r}'
            raise CtpError(self._error) from error
        self._login_event.wait(max(2.0, float(timeout)))
        if not self.connected:
            if not self._error:
                self._error = 'CTP 登录超时（检查前置地址 / 账号 / 网络）'
            raise CtpError(self._error)
        return True

    def _login(self) -> None:
        api = self._api
        md = self._md
        if md is None:
            return
        request = {'UserID': self.user_id, 'Password': self.password,
                   'BrokerID': self.broker_id}
        try:
            md.ReqUserLogin(field(api, 'md', 'CThostFtdcReqUserLoginField',
                                  request), int(time.time()) % 100000)
        except Exception as error:                           # noqa: BLE001
            self._error = f'CTP 登录请求失败：{error!r}'
            self._login_event.set()

    # ------------------------------------------------------------ 订阅
    def _resubscribe(self) -> None:
        """重连后重放已订阅的合约（分块，失败不抛错 ✓）"""
        md = self._md
        codes = sorted(self._subscribed)
        if md is None or not codes or not self._logged_in:
            return
        for start in range(0, len(codes), 200):
            chunk = codes[start:start + 200]
            try:
                md.SubscribeMarketData(chunk, len(chunk))
            except Exception as error:                       # noqa: BLE001
                self._error = f'CTP 重订阅失败：{error!r}'
                return
        self.log(f'CTP 重连后已重订阅 {len(codes)} 个合约')

    def subscribe(self, instruments: list[str]) -> None:
        """订阅行情（``rb2610`` 这种原生代码；可重复调用 ✓）"""
        md = self._md
        codes = [str(item) for item in (instruments or [])
                 if item and str(item) not in self._subscribed]
        if md is None or not codes or not self._logged_in:
            return
        try:
            md.SubscribeMarketData(codes, len(codes))
        except Exception as error:                           # noqa: BLE001
            self._error = f'CTP 订阅失败：{error!r}'
            return
        self._subscribed.update(codes)

    # ------------------------------------------------------------ 合约
    def query_instruments(self, timeout: float = 25.0) -> list[dict]:
        """查全部合约（几秒 ~ 十几秒；结果缓存由 `CtpFeed` 负责 ✓）"""
        api = self._api
        md = self._md
        if md is None or not self._logged_in:
            return []
        if not hasattr(md, 'ReqQryInstrument'):
            self._error = 'CTP 行情接口不支持查合约（请启用交易登录）'
            return []
        with self._lock:
            self._instruments = []
        self._instruments_event.clear()
        try:
            md.ReqQryInstrument(field(api, 'md', 'CThostFtdcQryInstrumentField',
                                     {}), int(time.time()) % 100000)
        except Exception as error:                           # noqa: BLE001
            self._error = f'CTP 查合约失败：{error!r}'
            return []
        self._instruments_event.wait(max(3.0, float(timeout)))
        with self._lock:
            return list(self._instruments)

    # ------------------------------------------------------------ 关闭
    def close(self) -> None:
        self._closed = True
        self._connected = False
        self._logged_in = False
        md = self._md
        self._md = None
        if md is None:
            return
        for name in ('Release', 'release'):
            closer = getattr(md, name, None)
            if callable(closer):
                try:
                    closer()
                except Exception:                            # noqa: BLE001
                    ...
                break
