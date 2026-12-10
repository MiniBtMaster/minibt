"""交易内核：全局状态 + 账户 / 券商 / 订单（2.0 重构第 3 步 ✓）

从 `minibt.utils` 整体搬出（闭包 = 自己人：9 个名字 / 1,789 行，
`scripts/arch_frontier.py --start Base,Broker,BtAccount` 验证过）✓

| 名字 | 作用 |
| --- | --- |
| `Base` | 全局状态 + 会话开关（`_tqobjs` / `_datas` / `_btplot` / `Logger()` / `BtPlot()`） |
| `Broker(Base)` | 交易执行核心：下单、仓位、手续费、保证金、盈亏 |
| `BtAccount(Base)` | 账户：资金、权益历史、订单队列、`_get_history_results()` |
| `TqObjs(Base)` | 天勤对象缓存（按合约） |
| `Orders` / `BtPosition` / `PositionCreator` / `StrategyInstances` / `OrderedAddict` | 小件 |

> `from minibt.utils import Broker, BtAccount, Base …` **永远可用**（同对象再导出）✓
> 依赖方向：本模块 → `..constant` / `..order` / 同级 `_parts.*`；
> 对 `logger` / `render` 只在**函数内**延迟导入（避免循环）✓
"""
from __future__ import annotations

import itertools
import time as _time
from collections import OrderedDict
from queue import LifoQueue, Queue
from contextlib import contextmanager
from functools import cache, cached_property, lru_cache, wraps
from itertools import cycle
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Callable, Optional, Union

import numpy as np
import pandas as pd
from addict import Addict, Dict

from ..constant import *
from ..order import *

from .paths import BASE_DIR

if TYPE_CHECKING:                       # 只在注解里用到（运行时不需要 ✓）
    from ..logger import Logger
    from ..strategy.strategy import Strategy

__all__ = ['Base', 'Broker', 'BtAccount', 'TqObjs', 'Orders', 'BtPosition',
           'PositionCreator', 'StrategyInstances', 'OrderedAddict']


class OrderedAddict(Addict):
    """## 有序Addict字典"""

    def _converted_key(self, key: str | int) -> str:
        if isinstance(key, int):
            # int 索引 -> 位置取键。回测里 `strategy_instance[ sid ]` 每根 bar
            # 都调，原来每次 `list(self.keys())` 重建一遍；这里缓存键列表，
            # 在增删时失效（实测回测里的 strategy_instance 查找快 ~10x）。
            keys = self.__dict__.get('_converted_key_cache')
            if keys is None or len(keys) != len(self):
                keys = list(self.keys())
                self.__dict__['_converted_key_cache'] = keys
            key = keys[key]
        return key

    def __getitem__(self, key: str | int) -> Line | IndSeries | IndFrame | KLine | Strategy:
        return super().__getitem__(self._converted_key(key))

    def __setitem__(self, name: str | int, value: Line | IndSeries | IndFrame | KLine | Strategy):
        name = self._converted_key(name)
        self.__dict__.pop('_converted_key_cache', None)
        isFrozen = (hasattr(self, '__frozen') and
                    object.__getattribute__(self, '__frozen'))
        if isFrozen and name not in super(Dict, self).keys():  # noqa
            raise KeyError(name)
        super(Dict, self).__setitem__(name, value)
        try:
            p = object.__getattribute__(self, '__parent')
            key = object.__getattribute__(self, '__key')
        except AttributeError:
            p = None
            key = None
        if p is not None:
            p[key] = self
            object.__delattr__(self, '__parent')
            object.__delattr__(self, '__key')

    def add_data(self, key: str | int, value: Iterable | Strategy) -> None:
        """## 向数据集中添加数据,当键相同时直接代替原数据"""
        self._validate_key(key)
        self._validate_value(
            value, ["Line", "IndSeries", "IndFrame"])
        self[key] = value

    @property
    def num(self) -> int:
        """## 数据集中数据的个数"""
        return len(self)

    def _validate_key(self, key: str | Any) -> None:
        """校验键类型（必须是 str）"""
        if not isinstance(key, str):
            raise TypeError(f"键必须是 str 类型，当前键「{key}」的类型为 {type(key).__name__}")

    def _validate_value(self, value: Any, class_name: str | list[str]) -> None:
        """校验值类型（类名必须是 class_name）"""
        # 方式1：严格校验类名（仅匹配当前类名，不匹配子类）
        if type(value).__name__ not in class_name:
            raise TypeError(
                f"值必须是「{class_name}」类型，当前值「{value}」的类型为 {type(value).__name__}"
            )


class StrategyInstances(OrderedDict, OrderedAddict):
    """## 策略实例有序字典"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, value in self.items():
            self._validate_key(key)
            self._validate_value(value)

    def _validate_value(self, value: Any, class_name: str | list[str] = "Strategy") -> None:
        """校验值类型（类名必须是 class_name）"""
        if not any(cls.__name__ == class_name for cls in type(value).__mro__):
            raise TypeError(
                f"值必须是「{class_name}」或其子类类型，当前值类型为 {type(value).__name__}"
            )

    def add_data(self, key: str | int, value: Iterable | Strategy) -> None:
        """## 向数据集中添加数据,当键相同时直接代替原数据"""
        self._validate_key(key)
        self._validate_value(value)
        self[key] = value


class BtPosition(int):
    """## 策略内部持仓对象

    - 多头: BtPosition(1)
    - 无仓位: BtPosition(0)
    - 空头: BtPosition(-1)"""
    broker: Broker

    @property
    def value(self) -> int:
        """### 值"""
        return int(self)

    @property
    def pos(self) -> int:
        """
        ### 仓位:正数为多头,负数为空头,0为无持仓
        """
        return self.broker._size*self.value

    @property
    def poses(self) -> list[int]:
        """### 逐笔合约成交手数"""
        return [size*self.value for size in self.broker._sizes]

    @property
    def pos_long(self) -> int:
        """
        ### 多头持仓:正数为多头,0为无持仓
        """
        return self > 0 and self.pos or 0

    @property
    def pos_short(self) -> int:
        """
        ### 空头持仓:正数为空头,0为无持仓
        """
        return self < 0 and self.pos or 0

    @property
    def open_price(self) -> int:
        """### 开仓价格"""
        return self.broker._open_price

    @property
    def open_price_long(self) -> float:
        """
        ### 多头开仓价格:无持仓返回0.
        """
        return 0. if self <= 0 else self.broker._open_price

    @property
    def open_cost_long(self) -> float:
        """
        ### 多头开仓成本价(包括开仓成本):无持仓返回0.
        """
        return 0. if self <= 0 else self.broker._cost_price

    @property
    def open_price_short(self) -> float:
        """
        ### 空头开仓价格:无持仓返回0.
        """
        return 0. if self >= 0 else self.broker._open_price

    @property
    def open_cost(self) -> float:
        """
        ### 开仓成本价
        """
        return self.broker._cost_price

    @property
    def open_cost_short(self) -> float:
        """
        ### 空头开仓成本价(包括开仓成本):无持仓返回0.
        """
        return 0. if self >= 0 else self.broker._cost_price

    @property
    def float_profit(self) -> float:
        """
        ### 持仓浮动盈亏:无持仓返回0.
        """
        return self.broker._float_profit

    @property
    def float_profit_long(self) -> float:
        """
        ### 多头持仓浮动盈亏:无持仓返回0.
        """
        return self.float_profit if self > 0 else 0.

    @property
    def float_profit_short(self) -> float:
        """
        ### 空头持仓浮动盈亏:无持仓返回0.
        """
        return self.float_profit if self < 0 else 0.

    @property
    def margin_long(self) -> float:
        """
        ### 多头持仓保证金:无持仓返回0.
        """
        return self > 0 and self.broker._margin or 0.

    @property
    def margin_short(self) -> float:
        """
        ### 空头持仓保证金:无持仓返回0.
        """
        return self < 0 and self.broker._margin or 0.

    @property
    def margin(self) -> float:
        """
        ### 持仓保证金:无持仓返回0.
        """
        return self.broker._margin

    @property
    def step_margin(self) -> list[float]:
        """### 合约逐笔保证金"""
        return self.broker._step_margin

    @property
    def current_commission(self) -> float:
        """### 当前交易手续费"""
        return self.broker._comm

    def __call__(self, broker: Broker):
        """### 绑定代理"""
        self.broker = broker
        return self


class PositionCreator:
    """## 账户内置仓位对象创建器"""
    @property
    def LONG(self):
        return BtPosition(1)

    @property
    def FLAT(self):
        return BtPosition(0)

    @property
    def SHORT(self):
        return BtPosition(-1)


class Base:
    """## 全局变量"""
    _isstart: bool = False
    _strategy_instances = StrategyInstances()  # 所有策略实例
    _is_live_trading: bool = False  # 是否为真正交易
    _api: TqApi | None = None  # 天勤API
    tq: bool = False
    _base_dir: str = BASE_DIR  # 基础路径
    _tqobjs: dict[str, TqObjs] = {}  # 天勤数据字典# noqa
    _tq_contracts_dict: dict = {}  # 期货合约字典# noqa
    _datas: list[pd.DataFrame] = []  # 外部传入数据列表# noqa
    # 策略回放
    _strategy_replay: bool = False
    _trading_view: TradingView | None = None
    _logger: Logger | None = None
    _btplot: Callable | None = None
    _light_chart: bool = False

    @classmethod
    def Logger(cls) -> Logger:
        """## 日志"""
        if cls._logger is None:
            from ..logger import get_logger
            cls._logger = get_logger()
        return cls._logger

    @classmethod
    def BtPlot(cls) -> Callable:
        """## 画图（渲染函数）

        ★ 2026-11-24：不再 `from .btplot import btplot`（底座依赖上层 ✗），
        改成问 `minibt.render` 注册表；注册表为空时按**名字**加载一次（兼容老调用）✓
        """
        if cls._btplot is None:
            from .. import render as _render                  # noqa: PLC0415

            function = _render.get('btplot')
            if function is None:                              # 兼容：按名字加载
                import importlib                              # noqa: PLC0415

                try:
                    module = importlib.import_module('..btplot', __package__)
                except Exception as error:                    # noqa: BLE001
                    raise RuntimeError(
                        '出图需要 bokeh：`pip install bokeh`，'
                        '或显式 `import minibt.btplot` 后再调用 ✓'
                    ) from error
                function = _render.get('btplot') or getattr(module, 'btplot')
                _render.register('btplot', function)
            cls._btplot = function
        return cls._btplot


class Orders(list):
    broker: Broker

    def __init__(self, broker: Broker):
        super().__init__()
        self.broker = broker

    @property
    def is_active(self: list[Order]) -> bool:
        """## 是否有订单"""
        return any([order.is_active for order in self])  # noqa

    @property
    def cancel_orders(self: list[Order]) -> None:
        """## 取消所有订单"""
        for order in self:
            self.broker.cancel_order(order)


class Broker(Base):
    """## 框架交易代理核心类（继承 Base 类）
        - 核心定位：作为 `KLine` 与 `BtAccount` 之间的中间层，统一处理交易执行、仓位管理、手续费计算、保证金核算、盈亏统计等量化交易核心逻辑，是回测与模拟交易的核心控制单元

        ### 核心职责：
            - 1. 交易生命周期管理：处理开仓（加仓）、平仓（减仓）、反手等完整交易流程，包含资金充足性校验
            - 2. 仓位与订单记录：通过队列维护逐笔交易详情（保证金、价格、手数、手续费），支持仓位均价、浮动盈亏计算
            - 3. 成本与风险控制：实现三种手续费计算模式，动态核算保证金（逐笔/总保证金），确保交易符合风险规则
            - 4. 账户联动更新：实时同步交易结果到关联的 `BtAccount`（如可用资金、总盈亏、累计手续费）
            - 5. 交易日志生成：支持开启交易日志（`islog=True`），自动生成中文格式的开仓/平仓记录


        ### 核心特性：
        1. 灵活的手续费体系：
            - 支持三种手续费类型：按 tick 价值（`tick_commission`）、固定金额（`fixed_commission`）、按成交金额百分比（`percent_commission`）
            - 通过 `_setcommission` 自动绑定对应计算函数，交易时实时计算手续费
        2. 精细化仓位管理：
            - 依赖 `PositionCreator` 生成仓位状态（`LONG` 多头/`SHORT` 空头/`FLAT` 平仓）
            - 用 `LifoQueue`（后进先出队列）记录逐笔交易信息，支持部分平仓、逐笔保证金核算
        3. 实时盈亏与成本计算：
            - 动态计算开仓均价（`_open_price`）、持仓成本价（`_cost_price`）
            - 实时更新浮动盈亏（`_float_profit`）、累计盈亏（`cum_profits`）
        4. 资金风险校验：
            - 开仓/加仓前校验可用资金是否覆盖「保证金+手续费」，不足时触发交易失败（调用 `account._fail_to_trade`）
            - 支持保证金率（`margin_rate`）配置，动态计算所需保证金
        5. 多场景适配：
            - 与 `KLine` 强关联，从 `KLine` 获取当前价格（`current_close`）、时间（`current_datetime`）、合约信息（最小变动单位、乘数）
            - 与 `BtAccount` 实时联动，更新账户资金状态（可用资金、总手续费、总盈亏）


        ### 初始化参数说明：
        Args:
            kline (KLine): 关联的K线数据实例（必须包含合约信息、账户对象 `account`）
            **kwargs: 额外配置参数（优先级：kwargs > KLine策略配置 > 框架默认）：
                - config (Config): 策略配置对象（默认从 `kline.strategy_instance.config` 获取，无则使用框架默认 `btconfig`）
                - margin_rate (float): 保证金率（默认从 config 获取，框架默认通常为 0.08，即8%）
                - commission (dict): 手续费配置（键为 `commission_keys` 中的类型，值为费率/金额，默认从 config 获取）
                - slip_point (float): 滑点（每笔交易额外成本，默认从 config 获取，单位：最小变动单位）
                - islog (bool): 是否开启交易日志（默认 False，开启后生成中文交易记录）
                - index: 账户中 broker 的索引标识（默认 None，用于多 broker 场景区分）


        ### 核心属性说明（按功能分类）：
        一、基础关联与标识
            - 1. kline (KLine): 关联的K线数据实例，提供价格、时间、合约信息（`price_tick`/`volume_multiple`）
            - 2. account (BtAccount): 关联的账户实例，用于更新资金状态（可用资金、总盈亏等）
            - 3. symbol (str): 合约名称（从 `kline.symbol_info` 获取）
            - 4. __name__ (str): Broker 唯一名称（格式：`合约名_周期_broker`，如 "SHFE.rb2410_60_broker"）
            - 5. islog (bool): 交易日志开关（True 时生成开仓/平仓中文日志）

        二、手续费与滑点配置
            - 1. commission_keys (list[str]): 支持的手续费类型列表（["tick_commission", "fixed_commission", "percent_commission"]）
            - 2. commission (dict): 手续费配置字典（键为类型，值为对应参数，如 {"fixed_commission": 1.5} 表示每手固定1.5元）
            - 3. commission_value (float): 当前手续费类型的参数值（如固定手续费1.5元则为1.5）
            - 4. commission_func (Callable): 手续费计算函数（自动绑定，如 `_get_comm_fixed` 对应固定手续费）
            - 5. slip_point (float): 滑点（每笔交易额外增加的成本，单位：最小变动单位）

        三、保证金与成本
            - 1. margin_rate (float): 保证金率（如 0.08 表示需缴纳成交金额8%的保证金）
            - 2. _step_margin (list[float]): 逐笔交易保证金列表（从 `mpsc` 队列提取，每笔对应一笔开仓的保证金）
            - 3. _margin (float): 总保证金（所有未平仓交易的保证金总和）
            - 4. cost_price (float): 持仓成本价（逐笔开仓成本加权平均，含手续费）
            - 5. tick_value (float): 每 tick 价值（= `volume_multiple`，即1个最小变动单位对应的资金价值）

        四、仓位与交易数据
            - 1. poscreator (PositionCreator): 仓位创建器，生成 `LONG`/`SHORT`/`FLAT` 三种仓位状态
            - 2. position (BtPosition): 当前仓位状态（多头/空头/平仓）
            - 3. mpsc (LifoQueue): 逐笔交易队列（后进先出，存储每笔开仓的 [保证金, 开仓价, 手数, 手续费]）
            - 4. history_queue (Queue): 交易历史队列（存储所有已完成的交易记录）
            - 5. _size (int): 当前总持仓手数（所有未平仓交易的手数总和）
            - 6. _open_price (float): 平均开仓价（逐笔开仓价按手数加权平均）
            - 7. _float_profit (float): 当前浮动盈亏（按最新收盘价计算所有未平仓仓位的盈亏）

        五、盈亏与统计
            - 1. profit (float): 单笔交易盈亏（每次开仓/平仓后更新）
            - 2. cum_profits (float): 累计盈亏（所有交易的盈亏总和）
            - 3. length (int): 关联K线数据的总周期数（从 `kline.length` 获取）


        ### 核心方法说明：
        1. __init__(self, kline: KLine, **kwargs):
            - 初始化 Broker 实例，关联 KLine 与 BtAccount，加载手续费、保证金、滑点等配置
            - 初始化仓位状态（默认平仓 `FLAT`）、交易队列（`mpsc`/`history_queue`）

        2. _setcommission(self, commission: dict):
            - 配置手续费类型与计算函数
            - 校验手续费类型是否在 `commission_keys` 中，无效时默认设为固定手续费（0元）
            - 绑定对应计算函数（如 `tick_commission` 绑定 `_get_comm_tick`）

        3. update(self, size: int, long: bool = True) -> None:
            - 核心交易执行方法，处理开仓、加仓、平仓、反手逻辑：
                - 1. 开仓（无持仓时）：校验可用资金，计算保证金与手续费，更新仓位与账户资金
                - 2. 平仓（持仓方向相反时）：支持部分/全部平仓，计算盈亏，同步账户资金，处理反手（若平仓后仍有剩余手数）
                - 3. 加仓（持仓方向相同时）：校验可用资金，追加保证金与手续费，更新逐笔交易队列
            - 开启日志时（`islog=True`），调用账户 `_optional_msg` 生成中文交易记录

        4. reset(self):
            - 重置 Broker 状态：恢复仓位为平仓（`FLAT`），清空逐笔交易队列（`mpsc`）与交易历史队列（`history_queue`）
            - 用于策略重新运行或多轮回测场景

        5. factor_analyzer(self, num: int):
            - 因子分析专用初始化方法：创建多组仓位记录、历史队列，预计算价格变动对应的资金价值（`diff_value`）
            - 用于多因子策略中多组仓位的并行回测与分析

        6. factor_update(self, index: Optional[int] = None, enter: bool = False, exit: bool = False, long=True):
            - 因子分析场景下的仓位与盈亏更新方法：根据开仓/平仓信号更新指定组的仓位，计算实时盈亏
            - 同步更新历史队列中的盈亏记录


        ### 关键计算逻辑说明：
        1. 手续费计算：
            - 按 tick 价值：`_get_comm_tick` → 手续费 = 合约乘数 × (手续费参数 + 滑点)
            - 固定金额：`_get_comm_fixed` → 手续费 = 固定金额 + 滑点 × 合约乘数
            - 按百分比：`_get_comm_percent` → 手续费 = (成交价格 × 百分比参数 + 滑点) × 合约乘数
        2. 保证金计算：
            - 单笔保证金 = 成交价格 × 保证金率 × 合约乘数 × 手数
            - 总保证金 = 所有未平仓单笔保证金之和
        3. 浮动盈亏计算：
            - 多头仓位：(当前收盘价 - 开仓价) × 手数 × 合约乘数 - 手续费
            - 空头仓位：(开仓价 - 当前收盘价) × 手数 × 合约乘数 - 手续费


        ### 使用示例：
        >>> #1. 关联 KLine 初始化 Broker
        >>> kline = KLine(raw_kline_data)  # 已初始化的 KLine 实例
        >>> #配置固定手续费1.5元/手，保证金率8%，滑点1个tick
        >>> broker = Broker(
        ... # noqa     kline,
        ... # noqa     commission={"fixed_commission": 1.5},
        ... # noqa     margin_rate=0.08,
        ... # noqa     slip_point=1,
        ... # noqa     islog=True  # 开启交易日志
        ... # noqa )
        >>>
        >>> #2. 执行多头开仓（2手）
        >>> broker.update(size=2, long=True)  # 校验资金后开仓，生成"创建多头开仓委托"日志
        >>>
        >>> #3. 执行多头加仓（1手）
        >>> broker.update(size=1, long=True)  # 同方向加仓，生成"多头加仓"日志
        >>>
        >>> #4. 执行多头平仓（3手，全部平仓）
        >>> broker.update(size=3, long=False)  # 反向交易平仓，计算盈亏，生成"多头平仓成交"日志
        >>>
        >>> #5. 查看当前状态
        >>> print(broker.position)  # 输出 FLAT（已平仓）
        >>> print(broker.cum_profits)  # 输出累计盈亏
        >>> print(broker._margin)  # 输出总保证金（平仓后为0）"""
    poscreator = PositionCreator()
    cols = ["total_profit", "positions",  # noqa
            "sizes", "float_profits", "cum_profits", "total_fee"]
    # cols["total_equity","positions","sizes","pnl","cum_profits"]
    commission_keys: list[str] = ["tick_commission",  # noqa
                                  "fixed_commission", "percent_commission"]
    commission_value: float
    commission: dict[str, float]
    cost_fixed: float
    # 成本的最小波动单位形式
    cost_tick: float
    cost_percent: float
    # 成本的价值形式
    cost_value: float
    # 成本的价格形式
    cost_price: float

    def __init__(self, kline: KLine, **kwargs):
        self.kline = kline
        config: Config = kwargs.pop(
            "config", kline.strategy_instance.config)
        self.account: BtAccount = kline.account
        self.account.add_broker(self)
        self.margin_rate: float = kwargs.pop(
            "margin_rate", config.margin_rate)
        commission: dict = kwargs.pop(
            "commission", config._get_commission())
        self.slip_point: float = kwargs.pop(
            "slip_point", config.slip_point)
        self.islog: bool = config.islog
        self.islogorder: bool = config.islogorder
        symbol_info = kline.symbol_info
        self.symbol = symbol_info.symbol
        self.__name__ = f"{self.symbol}_{symbol_info.cycle}_broker"
        self.strategy_name = kline.strategy_instance.__class__.__name__
        self.price_tick = symbol_info.price_tick
        self.volume_multiple = symbol_info.volume_multiple
        self.tick_value = symbol_info.volume_multiple
        self._setcommission(commission)
        self.reset()

    def factor_analyzer(self, num: int):
        self.positions: list[BtPosition] = [
            self.poscreator.FLAT(self) for _ in range(num)]
        self.last_trade_prices: list[float] = [0. for _ in range(num)]
        self.history_queues: LifoQueue = LifoQueue()
        self.diff_value = self.kline.pandas_object.close.diff().values * \
            self.volume_multiple
        self.diff_value[0] = 0.

    @property
    def btindex(self) -> int:
        return self.kline.btindex

    def reset(self):
        """## 重置"""
        self.profit = 0.
        self.cum_profits = 0.
        self.total_commission = 0.
        self.position: BtPosition = self.poscreator.FLAT(self)
        # 每笔交易的保证金margin，成交价price，手数size和手续费用commission的存放
        self.mpsc = LifoQueue()
        self.history_queue = Queue()
        self.length = self.kline.length

        # 新增订单相关属性
        self._orders: dict[int, Order] = {}  # 订单字典 {ref: Order}
        self._pending_orders: list[Order] = Orders(self)  # 待处理订单列表
        self._active_orders: list[Order] = []  # 活跃订单列表
        self._completed_orders: list[Order] = []  # 已完成订单列表
        self._cancelled_orders: list[Order] = []  # 已取消订单列表
        self._rejected_orders: list[Order] = []  # 已拒绝订单列表
        self._expired_orders: list[Order] = []  # 已过期订单列表
        self._order_ref_counter = itertools.count(1)  # 订单编号生成器

        # 订单执行配置
        self._default_exectype = OrderType.Close
        self._order_expiry_days = 30  # 订单默认有效期
        self._stop = None

        # 价格序列缓存，用于检查价格跳空
        self._current_bar_data = None

    def _setcommission(self, commission: dict):
        """设置手续费用"""
        if not commission:
            commission = {"fixed_commission": 0.}
        for key, value in commission.items():
            break
        if key not in self.commission_keys:
            commission = {"fixed_commission": 0.}
        for k in self.commission_keys:
            com_key = k.split("_")[0]
            if k == key:
                self.commission = commission
                self.commission_value = value
                self.commission_func = getattr(self, f"_get_comm_{com_key}")
                break

    @property
    def _sizes(self) -> list[int]:
        """## 逐笔合约成交手数"""
        return [0,] if self.mpsc.empty() else list(map(lambda x: x[2], self.mpsc.queue))  # noqa

    @property
    def _size(self) -> int:
        """## 合约成交手数"""
        return sum(self._sizes)

    def commission_func(self, close) -> float:
        ...

    @cache  # noqa
    def _get_comm_tick(self, close):
        return self.volume_multiple*self.commission_value

    @cache  # noqa
    def _get_comm_fixed(self, close):
        return self.commission_value

    def _get_comm_percent(self, close):
        return self.commission_value*close*self.volume_multiple

    @property
    def LONG(self) -> BtPosition:
        return self.poscreator.LONG

    @property
    def SHORT(self) -> BtPosition:
        return self.poscreator.SHORT

    @property
    def FLAT(self) -> BtPosition:
        return self.poscreator.FLAT

    @property
    def _diff_price(self) -> Callable:
        # 多头：盈利 = 现价 - 开仓价；空头：盈利 = 开仓价 - 现价 ✓
        # 旧实现写成 `pos / neg`（两个未定义名字）→ 每次读
        # `position.float_profit` 都抛 NameError，策略里被吞掉后恒为 0 ✗
        # （用户 2026-11-24：马丁策略永远检测不到浮亏 / 浮盈）。
        return (lambda value: value) if self.position > 0 else (
            lambda value: -value)

    @property
    def _open_price(self) -> float:
        return 0. if self.mpsc.empty() else sum(list(map(lambda x: x[1]*x[2], self.mpsc.queue)))/sum(list(map(lambda x: x[2], self.mpsc.queue)))  # noqa

    @property
    def _cost_price(self) -> float:
        return 0. if self.mpsc.empty() else sum(list(map(lambda x: x[1]*x[2]+(x[3] if self.position.pos > 0 else -x[3]), self.mpsc.queue)))/sum(list(map(lambda x: x[2], self.mpsc.queue)))  # noqa

    @property
    def _float_profit(self) -> float:
        return sum(list(map(lambda x: (self._diff_price(self.current_close-x[1]))*x[2]*self.volume_multiple, self.mpsc.queue)))  # noqa

    def _getmargin(self, price) -> float:
        """## 获取保证金"""
        return price*self.margin_rate*self.volume_multiple

    @property
    def _step_margin(self) -> list[float]:
        """## 合约逐笔保证金"""
        return [0,] if self.mpsc.empty() else list(map(lambda x: x[0], self.mpsc.queue))  # noqa

    @property
    def _margin(self) -> float:
        """## 合约保证金"""
        return sum(self._step_margin)

    @property
    def _comm(self) -> float:
        return 0. if self.mpsc.empty() else sum(list(map(lambda x: x[3], self.mpsc.queue)))  # noqa

    @property
    def current_open(self) -> float:
        return self.kline.current_open

    @property
    def current_close(self) -> float:
        return self.kline.current_close

    @property
    def current_datetime(self) -> str:
        return self.kline.current_datetime

    @property
    def current_time(self) -> str:
        return self.kline.current_time

    @property
    def current_diff_value(self) -> float:
        return self.diff_value[self.btindex]

    def factor_update(self, index: int | None = None, enter: bool = False, exit: bool = False, long=True):
        close = self.current_close
        comm = 0.
        if index is not None:
            if enter or exit:
                comm = -self.commission_func(close)
            if enter:
                self.positions[index] = long and 1 or -1
            elif exit:
                self.positions[index] = 0
        history = []
        diff = 0.
        queue = self.history_queues.queue[-1]
        for i, (pos, value) in enumerate(zip(self.positions, queue)):  # noqa
            if pos > 0:
                diff = self.current_diff_value
            elif pos < 0:
                diff = -self.current_diff_value
            value += diff
            if index == i:
                value += comm
            history.append(value)
        self.history_queues.put(history)

    def update(self, size: int, long: bool, exec_price: float | None = None) -> None:  # noqa
        """## 更新账户交易
        - exec_price: 执行价格，如果为None，则使用当前收盘价作为执行价格
        """
        if self.btindex < self.length:
            # 如果未提供执行价格，则使用当前收盘价
            if exec_price is None:
                exec_price = self.kline.current_close
            current_position = self.position
            price = exec_price
            datetime = self.current_datetime  # 总是定义 datetime 变量

            # 本笔买单：开多 / 平空；本笔卖单：开空 / 平多
            # open_side  = 本笔成交后要建立的方向
            # close_side = 本笔成交时要平掉的反向持仓
            open_side, close_side = (self.LONG, self.SHORT) if long else (
                self.SHORT, self.LONG)

            available = self.account._available

            # 开仓
            if not current_position:
                self._set_stop()
                exec_price = self._handle_slip_point(price, long)
                margin = size * self._getmargin(exec_price)
                comm = size * self.commission_func(exec_price)
                if available < margin + comm:
                    return self.Logger().log_insufficient_cash(datetime)
                self.position = open_side(self)
                self.profit = -comm
                # 逐笔记录
                self.mpsc.put([margin, exec_price, size, comm])
                self.account._available -= margin + comm
                self.account._total_commission += comm
                self.total_commission += comm
                self.account._total_profit -= comm
                if self.islog:
                    args = (self.strategy_name, self.symbol, datetime,
                            exec_price, size, comm, self.account.balance)
                    self.Logger().operation_msg('开多' if long else '开空', None, *args)
            # 平仓 / 减仓
            elif current_position == close_side:
                exec_price = self._handle_slip_point(price, long)
                # 逐笔平仓
                value, comm, margin, total_close_size = 0., 0., 0., 0
                for _ in range(self.mpsc.qsize()):
                    if size <= 0:
                        break
                    m, p, s, entry_comm = self.mpsc.get()
                    # 例:本次平仓手数,可能减仓 position long(s) 3, size 2, close_size 2
                    close_size = min(size, s)
                    total_close_size += close_size
                    size -= close_size
                    diff_price = exec_price - p if not long else p - exec_price
                    value += close_size * diff_price * self.volume_multiple
                    comm += close_size * self.commission_func(exec_price)
                    if close_size == s:                  # 本笔全部平掉
                        margin += m
                    else:                                # 本笔部分平掉
                        out_margin = m * close_size / s
                        margin += out_margin
                        remain_size = s - close_size
                        # ★ 修复：原实现把累计 comm 写回剩余仓，且只 break
                        #   → 若本次只平掉队列最后一笔的一部分，position 仍被设成
                        #   FLAT，队列里的剩余仓成为“幽灵仓”。之后再加仓会叠在
                        #   旧队列上，浮盈/浮亏、均价、手续费全部错乱。
                        remain_comm = entry_comm * remain_size / s
                        self.mpsc.put(
                            [m - out_margin, p, remain_size, remain_comm])
                        break
                # ★ 修复：是否清仓必须看队列是否还剩手数，不能看本次 size 是否为 0。
                #   size=0 只表示“本次要平的数已平完”，可能只是减仓。
                closed_all = self._size == 0
                if closed_all:
                    self.position = self.FLAT(self)
                else:
                    self.position = close_side(self)     # 仍有底仓 → 保持原方向
                value -= comm
                self.account._available += value + margin
                self.profit = value
                self.account._total_commission += comm
                self.total_commission += comm
                self.account._total_profit += value
                if self.islog:
                    args = (self.strategy_name, self.symbol, datetime, exec_price, total_close_size,
                            comm, self.account.balance)
                    if closed_all:
                        self.Logger().operation_msg('平空' if long else '平多', value, *args)
                    else:
                        self.Logger().operation_msg('减空' if long else '减多', value, *args)
                # 反手
                if size > 0:
                    exec_price = self._handle_slip_point(price, long)
                    self._set_stop()
                    margin = size * self._getmargin(exec_price)
                    comm = size * self.commission_func(exec_price)
                    if self.account._available < margin + comm:
                        return self.Logger().log_insufficient_cash(datetime)
                    else:
                        self.profit = value - comm
                        self.position = open_side(self)
                        self.mpsc.put([margin, exec_price, size, comm])
                        self.account._available -= margin + comm
                        value -= comm
                        self.account._total_commission += comm
                        self.total_commission += comm
                        self.account._total_profit += value
                        if self.islog:
                            args = (self.strategy_name, self.symbol, datetime, exec_price, size,
                                    comm, self.account.balance)
                            self.Logger().operation_msg('开多' if long else '开空', None, *args)
            # 加仓
            else:
                # 加仓
                exec_price = self._handle_slip_point(price, long)
                self._set_stop()
                margin = size * self._getmargin(exec_price)
                comm = size * self.commission_func(exec_price)
                if available < margin + comm:
                    return self.Logger().log_insufficient_cash(datetime)
                self.profit = -comm
                self.mpsc.put([margin, exec_price, size, comm])
                self.account._available -= margin + comm
                self.account._total_commission += comm
                self.total_commission += comm
                self.account._total_profit -= comm
                if self.islog:
                    args = (self.strategy_name, self.symbol, datetime, exec_price, size, comm,
                            self.account.balance)
                    self.Logger().operation_msg('加多' if long else '加空', None, *args)
            if self.profit:
                self.cum_profits += self.profit

    # 处理滑点后的执行价格
    def _handle_slip_point(self, exec_price: float, long: bool) -> float:
        """## 处理滑点后的执行价格"""
        if self.slip_point > 0:
            if long:
                # 多头滑点
                exec_price += self.slip_point
            else:
                # 空头滑点
                exec_price -= self.slip_point
        return exec_price

    def _set_stop(self):
        if self._stop and not self.kline._klinesetting.isstop:
            self.kline._set_stop(self._stop)
            self._stop = None

    @classmethod
    def is_immediate(self, exectype) -> bool:
        """## 是否为即时订单（Market或Close）"""
        return OrderType.is_immediate(exectype)

    @classmethod
    def is_conditional(self, exectype) -> bool:
        """## 是否为条件订单（Limit, Stop, StopLimit）"""
        return OrderType.is_conditional(exectype)

    @classmethod
    def requires_price(self, exectype) -> bool:
        """## 该订单是否需要价格参数"""
        return OrderType.requires_price(exectype)

    @classmethod
    def requires_bar_specification(self, exectype) -> bool:
        """## 该订单是否需要bar参数"""
        return OrderType.requires_bar_specification(exectype)

    def create_order(self, side: OrderSide, size: int,
                     exectype: OrderType | None = None,
                     price: float | None = None,
                     valid: datetime.datetime | datetime.timedelta | int | None = None,
                     oco: Order | None = None, **kwargs) -> Order:
        """## 创建订单"""
        if exectype is None:
            exectype = self._default_exectype
        # bar：Market 延后一根执行、Close 当根执行；
        # 条件单（Limit / Stop / StopLimit）靠**价格触发**，bar 不参与判断 →
        # 统一置 0。（以前只在 Market/Close 分支里赋值，条件单会
        # `UnboundLocalError: bar` ✗）
        bar = int(kwargs.pop('bar', 0) or 0)
        if exectype == OrderType.Market:
            bar = 1
        elif exectype == OrderType.Close:
            bar = 0
        # 即时订单中，如果已有订单则不再创建订单
        if self.is_immediate(exectype) and self._pending_orders:
            return
        # 手数校验
        size = int(size)
        if size <= 0:
            raise ValueError(f"手数必须为正整数，当前为: {size}")

        # 生成订单编号
        ref = next(self._order_ref_counter)

        # 获取当前K线时间（回测模式使用K线时间）
        create_time = self.kline.current_time if hasattr(
            self.kline, 'current_time') else datetime.datetime.now()

        # 创建订单
        order = Order(
            create_time=create_time,
            side=side,
            size=size,
            exectype=exectype,
            price=price,
            pricelimit=price if exectype == OrderType.StopLimit else None,
            valid=valid,
            oco=oco,
            ref=ref,
            bar=bar
        )

        # 设置止损参数
        self._stop = kwargs.pop("stop", None)

        # 设置初始状态
        order.update_status(OrderStatus.Submitted)

        # 存储订单
        self._orders[ref] = order

        # 如果是OCO订单，处理关联关系
        if oco:
            if 'oco_linked' not in oco.info:
                oco.info['oco_linked'] = []
            oco.info['oco_linked'].append(order.ref)

            if 'oco_linked' not in order.info:
                order.info['oco_linked'] = []
            order.info['oco_linked'].append(oco.ref)

        if self.islogorder:
            self.log_order_created(order)

        # 当 exectype == OrderType.Close 时，即时执行交易
        if exectype == OrderType.Close:
            # 获取执行价格
            execute_price = self._get_execute_price(order)
            # 执行交易
            self._execute_trade(order.side, order.size, execute_price)
            # 更新订单状态为已完成
            order.execute(
                price=execute_price,
                size=order.size,
                datetime=self.current_datetime,
                value=execute_price * order.size * self.volume_multiple,
                commission=self.commission_func(execute_price) * order.size
            )
            order.update_status(OrderStatus.Completed)
            # 添加到已完成订单列表
            self._completed_orders.append(order)
            # 处理OCO订单
            if 'oco_linked' in order.info:
                for linked_ref in order.info['oco_linked']:
                    if linked_ref in self._orders:
                        self.cancel_order(self._orders[linked_ref])
            if self.islogorder:
                self.log_order_executed(order)
        else:
            # 非 Close 订单，加入待处理队列
            self._pending_orders.append(order)
        return order

    def _get_execute_price(self, order: Order) -> float:
        """## 获取订单执行价格，考虑订单类型和价格跳空"""

        if order.exectype == OrderType.Market:
            # 市价单使用开盘价
            return self.kline.current_open

        elif order.exectype == OrderType.Close:
            # 收盘价单使用收盘价
            return self.kline.current_close

        elif order.exectype == OrderType.Limit:
            if order.is_buy:
                # 买入限价单：执行价格为限价与开盘价的较小值（如果开盘跳空低于限价）
                return min(order.price, self.kline.current_open)
            else:
                # 卖出限价单：执行价格为限价与开盘价的较大值（如果开盘跳空高于限价）
                return max(order.price, self.kline.current_open)

        elif order.exectype == OrderType.Stop:
            if order.is_buy:
                # 买入止损单：执行价格为止损价与开盘价的较大值
                return max(order.price, self.kline.current_open)
            else:
                # 卖出止损单：执行价格为止损价与开盘价的较小值
                return min(order.price, self.kline.current_open)

        elif order.exectype == OrderType.StopLimit:
            # 止损限价单：使用限价执行
            return order.pricelimit

        return self.kline.current_close

    def buy(self, size: int, **kwargs) -> Order:
        """## 创建买入订单"""
        return self.create_order(OrderSide.Buy, size, **kwargs)

    def sell(self, size: int, **kwargs) -> Order:
        """## 创建卖出订单"""
        return self.create_order(OrderSide.Sell, size, **kwargs)

    def log_order_created(self, order: Order):
        """## 记录订单创建日志"""
        order_type = OrderType.get_name(order.exectype)
        side = OrderSide.get_name(order.side)

        price_info = ""
        if order.exectype in [OrderType.Limit, OrderType.Stop]:
            price_info = f" 价格: {order.price}"
        elif order.exectype == OrderType.StopLimit:
            price_info = f" 触发: {order.price} 限价: {order.pricelimit}"

        valid_info = ""
        if order.valid:
            if isinstance(order.valid, int):
                valid_info = f" 有效期: {order.valid}周期"
            elif isinstance(order.valid, datetime.timedelta):
                valid_info = f" 有效期: {order.valid}"
            elif isinstance(order.valid, datetime.datetime):
                valid_info = f" 有效期至: {order.valid}"

        msg = (f"订单创建 [{order.ref}]: {side} {order.size}手 {order_type}"
               f"{price_info}{valid_info}")
        self.account.Logger().info(msg)

    def cancel_order(self, order: Order):
        """## 取消订单"""
        if order.is_active:
            order.cancel()
            self._active_orders.remove(order)

            # 如果是OCO订单，取消关联订单
            if 'oco_linked' in order.info:
                linked_ref = order.info['oco_linked']
                if linked_ref in self._orders:
                    self.cancel_order(self._orders[linked_ref])

    def process_orders(self):
        """## 处理所有待处理的订单"""

        # 处理待处理订单
        for order in list(self._pending_orders):
            # 检查订单是否过期
            if self._is_order_expired(order):
                order.update_status(OrderStatus.Expired)
                self._pending_orders.remove(order)
                self._expired_orders.append(order)

                if self.islogorder:
                    self.log_order_status_change(order, "过期")
                continue

            # 检查订单是否可以执行
            if self._can_order_execute(order):
                # 执行订单
                self._execute_order(order)

                # 从待处理列表移除
                self._pending_orders.remove(order)

                # 根据状态添加到相应列表
                if order.is_completed:
                    self._completed_orders.append(order)
                elif order.status == OrderStatus.Partial:
                    self._active_orders.append(order)
                elif order.status == OrderStatus.Rejected:
                    self._rejected_orders.append(order)

            # 更新订单的bar计数和有效期
            if order.bar > 0:
                order.bar -= 1

            if order._isnumvalid and order.valid >= 0:
                order.valid -= 1

    def _is_order_expired(self, order: Order) -> bool:
        """## 检查订单是否过期"""
        if order.valid is None:
            return False

        if isinstance(order.valid, int):
            # 相对时间（天数）
            return order.valid < 0
        else:
            current_time = self.current_time
            if isinstance(order.valid, datetime.datetime):
                return current_time > order.valid
            elif isinstance(order.valid, datetime.timedelta):
                # 这里需要订单创建时间，简化处理
                return current_time > order.create_time+order.valid

        return False

    def _can_order_execute(self, order: Order) -> bool:
        """## 检查订单是否可以执行"""
        if order.exectype == OrderType.Market:  # noqa
            return order.bar == 0

        elif order.exectype == OrderType.Close:
            return order.bar == 0

        elif order.exectype == OrderType.Limit:
            if order.is_buy:
                # 买入限价单：当前最低价 <= 限价
                return self.kline.current_low <= order.price
            else:
                # 卖出限价单：当前最高价 >= 限价
                return self.kline.current_high >= order.price

        elif order.exectype == OrderType.Stop:
            if order.is_buy:
                # 买入止损单：当前最高价 >= 止损价
                return self.kline.current_high >= order.price
            else:
                # 卖出止损单：当前最低价 <= 止损价
                return self.kline.current_low <= order.price

        elif order.exectype == OrderType.StopLimit:
            # 首先检查是否触发止损
            if 'triggered' not in order.info:
                if order.is_buy:
                    triggered = self.kline.current_high >= order.price
                else:
                    triggered = self.kline.current_low <= order.price

                if triggered:
                    order.info['triggered'] = True
                    # 触发后转为限价单
                    order.exectype = OrderType.Limit
                    order.price = order.pricelimit

            # 如果已触发，按限价单逻辑检查
            if 'triggered' in order.info:
                if order.is_buy:
                    return self.kline.current_low <= order.price
                else:
                    return self.kline.current_high >= order.price

            return False

        return False

    def _execute_order(self, order: Order):
        """## 执行订单，支持部分成交"""
        # 确定执行价格
        execute_price = self._get_execute_price(order)

        # 检查是否可以执行全部手数
        available_size = order.size
        executed_size = 0

        # 模拟部分成交：这里可以添加更复杂的部分成交逻辑
        # 例如：根据市场深度、成交量等因素决定成交数量
        # 简化处理：全部成交
        executed_size = available_size

        # 执行交易
        self._execute_trade(order.side, executed_size, execute_price)

        # 更新订单状态
        if executed_size == order.size:
            # 全部成交
            order.execute(
                price=execute_price,
                size=executed_size,
                datetime=self.current_datetime,
                value=execute_price * executed_size * self.volume_multiple,
                commission=self.commission_func(execute_price) * executed_size
            )
            order.update_status(OrderStatus.Completed)

            # 处理OCO订单
            if 'oco_linked' in order.info:
                for linked_ref in order.info['oco_linked']:
                    if linked_ref in self._orders:
                        self.cancel_order(self._orders[linked_ref])

        elif executed_size > 0:
            # 部分成交
            order.execute(
                price=execute_price,
                size=executed_size,
                datetime=self.current_datetime,
                value=execute_price * executed_size * self.volume_multiple,
                commission=self.commission_func(execute_price) * executed_size
            )
            order.update_status(OrderStatus.Partial)

            # 创建剩余手数的新订单
            remaining_size = order.size - executed_size
            if remaining_size > 0:
                # 创建新的订单用于剩余手数
                new_order = self.create_order(
                    side=order.side,
                    size=remaining_size,
                    exectype=order.exectype,
                    price=order.price,
                    valid=order.valid,
                    bar=0,  # 剩余部分立即执行
                    oco=None  # 不继承OCO关系
                )
                # 复制重要信息
                new_order.info['parent_order'] = order.ref
                order.info['child_order'] = new_order.ref
        else:
            # 没有成交
            pass

        if self.islogorder:
            self.log_order_executed(order)

    def _execute_trade(self, side: OrderSide, size: int, price: float):
        """## 执行交易（调用原有的update逻辑）"""
        long = side == OrderSide.Buy
        self.update(size, long, price)

    def cancel_order(self, order: Order, reason: str = "用户取消"):  # noqa
        """## 取消订单"""
        if order.is_active:
            order.cancel()

            # 从相应列表中移除
            if order in self._pending_orders:
                self._pending_orders.remove(order)
            if order in self._active_orders:
                self._active_orders.remove(order)

            # 添加到取消列表
            self._cancelled_orders.append(order)

            # 记录取消原因
            order.info['cancel_reason'] = reason

            # 处理OCO订单
            if 'oco_linked' in order.info:
                for linked_ref in order.info['oco_linked']:
                    if linked_ref in self._orders:
                        linked_order = self._orders[linked_ref]
                        if linked_order.is_active:
                            self.cancel_order(linked_order, "关联订单取消")

            if self.islogorder:
                self.log_order_status_change(order, f"取消: {reason}")

            return True
        return False

    def reject_order(self, order: Order, reason: str = "资金不足"):
        """## 拒绝订单"""
        if order.is_active:
            order.reject()

            # 从相应列表中移除
            if order in self._pending_orders:
                self._pending_orders.remove(order)
            if order in self._active_orders:
                self._active_orders.remove(order)

            # 添加到拒绝列表
            self._rejected_orders.append(order)

            # 记录拒绝原因
            order.info['reject_reason'] = reason

            # 处理OCO订单
            if 'oco_linked' in order.info:
                for linked_ref in order.info['oco_linked']:
                    if linked_ref in self._orders:
                        linked_order = self._orders[linked_ref]
                        if linked_order.is_active:
                            self.reject_order(linked_order, "关联订单拒绝")

            if self.islogorder:
                self.log_order_status_change(order, f"拒绝: {reason}")

            return True
        return False

    def log_order_executed(self, order: Order):
        """## 记录订单执行日志"""
        status = OrderStatus.get_name(order.status)
        side = OrderSide.get_name(order.side)

        if order.is_completed:
            msg = (f"订单完成 [{order.ref}]: {side} {order.size}手 "
                   f"成交价: {order.executed_price:.2f} "
                   f"手续费: {order.executed_commission:.2f}")
        elif order.status == OrderStatus.Partial:
            msg = (f"订单部分成交 [{order.ref}]: {side} {order.executed_size}/{order.size}手 "
                   f"成交价: {order.executed_price:.2f}")
        else:
            msg = f"订单状态更新 [{order.ref}]: {status}"

        self.account.Logger().info(msg)

    def get_orders(self, status: OrderStatus | None = None) -> list[Order]:
        """## 获取订单列表"""
        if status is None:
            return list(self._orders.values())
        return [order for order in self._orders.values() if order.status == status]

    def get_order(self, ref: int) -> Order | None:
        """## 获取指定订单"""
        return self._orders.get(ref)

    def log_order_status_change(self, order: Order, status_change: str):
        """## 记录订单状态变更日志"""
        side = OrderSide.get_name(order.side)
        msg = f"订单状态变更 [{order.ref}]: {side} {order.size}手 {status_change}"
        self.account.Logger().info(msg)

    def get_orders_by_status(self, status: OrderStatus) -> list[Order]:
        """## 按状态获取订单列表"""
        return [order for order in self._orders.values() if order.status == status]

    def get_orders_by_side(self, side: OrderSide) -> list[Order]:
        """## 按方向获取订单列表"""
        return [order for order in self._orders.values() if order.side == side]

    def get_orders_by_type(self, exectype: OrderType) -> list[Order]:
        """## 按类型获取订单列表"""
        return [order for order in self._orders.values() if order.exectype == exectype]

    def get_active_orders(self) -> list[Order]:
        """## 获取活跃订单列表"""
        return self._active_orders.copy()

    def get_pending_orders(self) -> list[Order]:
        """## 获取待处理订单列表"""
        return self._pending_orders.copy()

    def get_completed_orders(self) -> list[Order]:
        """## 获取已完成订单列表"""
        return self._completed_orders.copy()

    def get_order_statistics(self) -> Dict | dict:
        """## 获取订单统计信息"""
        total_orders = len(self._orders)
        active_orders = len(self._active_orders)
        pending_orders = len(self._pending_orders)
        completed_orders = len(self._completed_orders)
        cancelled_orders = len(self._cancelled_orders)
        rejected_orders = len(self._rejected_orders)
        expired_orders = len(self._expired_orders)

        # 计算成交统计
        total_executed_value = 0.0
        total_commission = 0.0
        buy_orders = 0
        sell_orders = 0

        for order in self._completed_orders + self._cancelled_orders:
            if order.executed_size > 0:
                total_executed_value += order.executed_value
                total_commission += order.executed_commission

            if order.side == OrderSide.Buy:
                buy_orders += 1
            else:
                sell_orders += 1

        return {
            'total_orders': total_orders,
            'active_orders': active_orders,
            'pending_orders': pending_orders,
            'completed_orders': completed_orders,
            'cancelled_orders': cancelled_orders,
            'rejected_orders': rejected_orders,
            'expired_orders': expired_orders,
            'buy_orders': buy_orders,
            'sell_orders': sell_orders,
            'total_executed_value': total_executed_value,
            'total_commission': total_commission
        }

    def clear_expired_orders(self):
        """## 清理过期订单，释放内存"""
        # 找出所有过期订单的ref
        expired_refs = [order.ref for order in self._expired_orders]

        # 从主订单字典中移除
        for ref in expired_refs:
            if ref in self._orders:
                del self._orders[ref]

        # 清空过期订单列表
        self._expired_orders.clear()

        if self.islogorder:
            self.account.Logger().info(f"已清理 {len(expired_refs)} 个过期订单")

    def reset_orders(self):
        """## 重置订单系统"""
        self._orders.clear()
        self._pending_orders.clear()
        self._active_orders.clear()
        self._completed_orders.clear()
        self._cancelled_orders.clear()
        self._rejected_orders.clear()
        self._expired_orders.clear()
        self._order_ref_counter = itertools.count(1)

        if self.islogorder:
            self.account.Logger().info("订单系统已重置")


@dataclass(eq=False)
class BtAccount(Base):
    """## 框架内置账户管理类（继承 Base 类，基于 dataclass 实现）
    - 核心定位：统一管理量化交易中的资金、持仓、盈亏、手续费等账户核心数据，关联多个交易代理（Broker），是回测与模拟交易的资金中枢

    ### 核心职责：
    - 1. 资金统筹管理：实时维护账户权益、可用现金、总保证金，动态计算盈利率、风险度等关键财务指标
    - 2. 交易代理联动：支持添加、替换多个 Broker（对应不同合约/策略），同步所有 Broker 的保证金、盈亏数据
    - 3. 历史记录追踪：初始化并更新账户历史数据（权益、仓位、盈亏等），支持事后回测结果分析与导出
    - 4. 交易风险控制：校验交易资金充足性，触发交易失败提醒，避免账户透支
    - 5. 日志与信息输出：根据交易结果生成中文日志（盈利/亏损/失败），支持账户状态打印，便于调试与复盘


    ### 核心特性：
    1. 多代理兼容：
        - 支持关联多个 Broker（通过 `add_broker` 方法），可同时管理多合约/多策略的交易，自动汇总所有 Broker 的保证金、盈亏
        - 支持 Broker 替换（指定 index 参数），适配策略调整或合约切换场景
    2. 资金动态核算：
        - 实时计算账户权益（`balance` = 可用现金 + 总保证金），反映账户实时净值
        - 自动汇总所有 Broker 的总保证金（`_margin`）、总盈亏（`total_profit`）、总手续费（`total_commission`）
    3. 风险指标实时计算：
        - 盈利率（`net`）：反映账户整体收益水平（(当前权益 - 初始现金) / 初始现金）
        - 风险度（`risk_ratio`）：衡量账户风险暴露（总保证金 / 账户权益），用于风险控制
    4. 历史数据完整追踪：
        - 初始化历史记录（`_init_history`），按周期存储账户关键数据（权益、仓位、盈亏等）
        - 支持导出历史结果（`get_history_results`）为 DataFrame，便于回测报告生成与可视化分析
    5. 交易日志分级：
        - 根据交易结果（盈利/亏损/失败）生成不同级别日志（info/error/warning），日志内容为中文，清晰易懂
        - 支持账户状态打印（`print` 属性），格式化输出当前资金、持仓、手续费等核心信息


    ### 初始化参数说明（dataclass 字段）：
    Args:
        cash (float): 账户初始现金（必填），作为账户的初始资金池，将自动赋值给 `_available`（可用现金）和 `_balance`（初始权益）
        islog (bool): 是否开启账户日志（默认 False，开启后将打印交易结果、失败提醒等信息）
        train (bool): 是否为强化学习训练模式（默认 False，训练模式下可能跳过部分日志与打印逻辑，优化性能）


    ### 核心属性说明（按功能分类）：
    一、基础资金数据
    - 1. cash (float): 账户初始现金（dataclass 初始化字段，不可修改）
    - 2. _available (float): 可用现金（初始等于 cash，随交易扣减/增加，用于开仓/加仓时的资金校验）
    - 3. _balance (float): 账户初始权益（固定为初始 cash，用于计算盈利率）
    - 4. balance (float, property): 当前账户权益（动态计算 = 可用现金 + 总保证金），反映账户实时净值
    - 5. available (float, property): 当前可用现金（对外暴露的只读属性，避免直接修改）

    二、盈亏与手续费统计
    - 1. _total_profit (float): 账户总盈亏（汇总所有 Broker 的盈亏，初始为 0）
    - 2. total_profit (float, property): 账户总盈亏（对外暴露的只读属性）
    - 3. _total_commission (float): 账户总手续费（汇总所有 Broker 的手续费，初始为 0）
    - 4. total_commission (float, property): 账户总手续费（对外暴露的只读属性）
    - 5. profit (float, property): 当前周期盈亏（汇总所有 Broker 当期的单笔盈亏，周期结束后重置）
    - 6. net (float, property): 账户盈利率（动态计算 = (当前权益 - 初始权益) / 初始权益，正数为盈利，负数为亏损）

    三、风险与保证金
    - 1. _margin (float, property): 账户总保证金（汇总所有 Broker 的未平仓仓位保证金，动态更新）
    - 2. risk_ratio (float, property): 账户风险度（动态计算 = 总保证金 / 当前权益，值越大风险越高）

    四、交易代理与历史
    - 1. brokers (list[Broker]): 关联的交易代理列表（初始为空，通过 `add_broker` 方法添加）
    - 2. num (int, property): 关联的 Broker 数量（动态计算 = 列表长度）
    - 3. history (list[pd.DataFrame]): 账户历史数据列表（每个元素对应一个 Broker 的历史记录，初始为 None，通过 `_init_history` 初始化）

    五、日志与提示
    - 1. islog (bool): 日志开关（dataclass 字段，控制是否打印交易日志）
    - 2. _fail (str): 交易失败提示文案（默认 "账户现金不足,交易失败!"，用于资金不足时的提醒）
    - 3. print (property): 账户状态打印属性（调用时格式化输出当前权益、现金、手续费等核心信息）


    ### 核心方法说明：
    1. __post_init__(self):
    - dataclass 后置初始化方法，自动初始化账户核心数据：
    - 可用现金（`_available`）、初始权益（`_balance`）设为初始现金（`cash`）
    - 总盈亏（`_total_profit`）、总手续费（`_total_commission`）初始化为 0
    - 初始化 Broker 列表（`brokers`）、历史记录（`history`）为空

    2. add_broker(self, broker: Broker, index=None):
    - 添加或替换交易代理（Broker）：
    - 未指定 index：将 Broker 追加到 `brokers` 列表（支持多 Broker 管理）
    - 指定 index：替换列表中对应索引的 Broker（用于策略调整或合约切换）

    3. reset(self, length):
    - 重置账户状态（用于策略重新运行或多轮回测）：
    - 恢复可用现金（`_available`）、初始权益（`_balance`）为初始现金（`cash`）
    - 重置总盈亏（`_total_profit`）、总手续费（`_total_commission`）为 0
    - 调用所有关联 Broker 的 `reset` 方法，重置其仓位与交易队列
    - 初始化历史记录（调用 `_init_history`，长度为 `length`）

    4. _init_history(self, length: int):
    - 初始化账户历史记录（按周期预填充空数据）：
    - 普通模式：为每个周期预存空的账户历史（权益、仓位、盈亏等）
    - 因子分析模式（`_is_factor_analyzer=True`）：为每个 Broker 预存多组因子分析所需的空值
    - 作用：确保策略从非0索引开始时，历史数据长度与策略周期匹配

    5. update_history(self):
    - 按周期更新账户历史记录：
    - 为每个 Broker 记录当期的账户权益、仓位状态、单笔盈亏、累计盈亏
    - 重置所有 Broker 的当期单笔盈亏（`broker.profit`），避免跨周期重复统计

    6. get_history_results(self) -> list[pd.DataFrame]:
    - 导出账户历史记录为 DataFrame 列表：
    - 每个元素对应一个 Broker 的历史数据，列名由 Broker 的 `cols` 定义（如 total_profit/positions/sizes 等）
    - 历史数据未初始化时自动创建，支持事后回测结果分析与可视化

    7. get_profits(self) -> Series:
    - 提取第一个 Broker 的历史总盈亏序列（`total_profit` 列），用于快速获取核心回测结果（如收益曲线绘制）


    ### 使用示例：
    >>> # 1. 初始化账户（初始现金100000元，开启日志）
    >>> account = BtAccount(cash=100000.0, islog=True)
    >>>
    >>> # 2. 关联 Broker（假设已初始化 kline1、kline2 两个 K线数据实例）
    >>> broker1 = Broker(kline1, commission={"fixed_commission": 1.5})
    >>> broker2 = Broker(kline2, commission={"percent_commission": 0.0001})
    >>> account.add_broker(broker1)  # 添加第一个 Broker
    >>> account.add_broker(broker2)  # 添加第二个 Broker
    >>> print(account.num)  # 输出 Broker 数量：2
    >>>
    >>> # 3. 执行交易（通过 Broker 间接触发账户资金更新）
    >>> broker1.update(size=2, long=True)  # 多头开仓2手，账户可用现金扣减保证金+手续费
    >>> broker2.update(size=1, long=False)  # 空头开仓1手，账户可用现金扣减保证金+手续费
    >>>
    >>> # 4. 查看账户当前状态
    >>> account.print  # 格式化输出：账户权益、现金、手续费、总盈亏、持仓保证金等
    >>> print(f"当前权益：{account.balance:.2f}")  # 输出当前账户权益
    >>> print(f"总盈亏：{account.total_profit:.2f}")  # 输出账户总盈亏
    >>> print(f"风险度：{account.risk_ratio:.4f}")  # 输出账户风险度
    >>>
    >>> # 5. 重置账户（用于重新回测，假设策略周期长度为 200）
    >>> account.reset(length=200)
    >>> print(f"重置后可用现金：{account.available:.2f}")  # 输出 100000.0（恢复初始现金）
    >>>
    >>> # 6. 导出历史记录（回测结束后）
    >>> history_dfs = account.get_history_results()
    >>> print(history_dfs[0].head())  # 查看第一个 Broker 的前5条历史数据"""
    strategy: Strategy
    cash: float
    # 是否打印
    islog: bool = False

    def __post_init__(self):
        self._available = self.cash
        self._balance = self.cash
        self._total_profit = 0.
        self._total_commission = 0.
        self.history = None
        self.account_info: list[str] = []
        self.brokers: list[Broker] = []
        self._fail: str = '账户现金不足,交易失败!'
        self._is_factor_analyzer: bool = False
        self._isreplay = self.strategy._isreplay

    def add_broker(self, broker: Broker | None = None):
        if broker is None:
            # 替换broker，即合约相同时同一个broker，例如一个合约多周期数据共用一个broker
            # self.brokers[index] = broker
            # self.brokers.append(self.brokers[index])
            return
        self.brokers.append(broker)

    def reset(self, length):
        """## broker重置"""
        self._available = self.cash
        self._balance = self.cash
        self._total_profit = 0.
        self._total_commission = 0.
        self.history = None
        self.account_info: list[str] = []
        assert self.brokers, "无法重置"
        [broker.reset() for broker in self.brokers]
        self._init_history(length)

    @property
    def num(self) -> int:
        """## broker数量"""
        return len(self.brokers)

    @property
    def balance(self) -> float:
        """## 权益"""
        return self._available+self.margin

    @property
    def available(self) -> float:
        """## 现金"""
        return self._available

    @property
    def total_profit(self) -> float:
        """## 总盈亏"""
        return self._total_profit

    @property
    def close_profit(self) -> float:
        return self._total_profit

    @property
    def total_commission(self) -> float:
        """## 总手续费用"""
        return self._total_commission

    @property
    def commission(self) -> float:
        """## 总手续费用"""
        return self._total_commission

    @property
    def margin(self) -> float:
        """## 总保证金"""
        return sum([broker._margin for broker in self.brokers])

    @property
    def profit(self) -> float:
        """## 持仓盈亏"""
        return sum([broker._float_profit for broker in self.brokers])

    @property
    def position_profit(self) -> float:
        """## 持仓盈亏"""
        return self.profit

    @property
    def float_profit(self) -> float:
        """## 持仓盈亏"""
        return self.profit

    def update_history(self):
        """## 更新账户历史（现在包含订单处理）"""
        # 1. 处理所有broker的订单
        for broker in self.brokers:
            broker.process_orders()

        # 2. 更新历史记录（原有逻辑）
        for broker in self.brokers:
            broker.history_queue.put([
                self.balance,
                broker.position.value,
                broker.position.pos,
                broker.profit,
                broker.cum_profits,
                broker.total_commission
            ])
            broker.profit = 0.

        # 3. 清理过期订单
        self._cleanup_expired_orders()
        if self._isreplay:
            self.account_info.append(self.strategy._get_account_info())

    def _cleanup_expired_orders(self):
        """## 清理过期订单"""
        for broker in self.brokers:
            # 快速跳过：没有活跃/挂单时不可能有过期订单，
            # 省掉每根 K 线都 get_orders() 的开销
            if not broker._pending_orders and not broker._active_orders:
                continue
            # 获取过期订单
            expired_orders = [
                order for order in broker.get_orders()
                if order.status == OrderStatus.Expired
            ]

            # 执行清理操作
            for order in expired_orders:
                # 从活跃列表中移除
                if order in broker._active_orders:
                    broker._active_orders.remove(order)

                if order in broker._pending_orders:
                    broker._pending_orders.remove(order)

                # 记录日志
                if broker.islog:
                    self.Logger().log("INFO",
                                      f"订单过期: {OrderSide.get_name(order.side)} {order.size}手")

    def _init_history(self, length: int):
        """## 策略索引从非0开始时初始化历史信息"""
        if length > 0:
            if self._is_factor_analyzer:
                for _ in range(length):
                    for broker in self.brokers:
                        broker.history_queues.put([0.,]*len(broker.positions))
                return
            for _ in range(length):
                self.update_history()

    def get_history_results(self) -> list[pd.DataFrame]:
        if not self.history:
            self.history = self._get_history_results()
        return self.history

    def _get_history_results(self) -> list[pd.DataFrame]:
        if self._is_factor_analyzer:
            return [pd.DataFrame(
                broker.history_queues.queue, columns=[f"values{i}" for i in len(broker.positions)]) for broker in self.brokers]
        else:
            return [pd.DataFrame(
                broker.history_queue.queue, columns=broker.cols) for broker in self.brokers]

    def _get_history_result(self, i, j) -> np.ndarray:
        """### cols="total_profit", "positions","sizes", "float_profits", "cum_profits" 
                列     总盈亏            方向       手数       每笔盈亏         累计盈亏  """
        return self._get_history_results()[i].iloc[j].values

    def get_profits(self) -> pd.Series:
        results = self._get_history_results()
        if not results:
            # 防护：brokers 为空时返回初始资金（避免 IndexError）
            # 常见原因：KLine 未通过 __setattr__ 注册到 _btklinedataset，
            # 或策略初始化阶段 _account 尚未创建 brokers
            import warnings
            warnings.warn(
                f"Account.get_profits(): brokers 为空，返回默认值。"
                f"可能原因: 策略 {getattr(self, '_owner_strategy', 'unknown')} "
                f"的 KLine 未正确注册到 _btklinedataset")
            return pd.Series([self._balance], index=[0])
        return results[0]["total_profit"]

    @property
    def net(self) -> float:
        """## 盈利率"""
        return (self.balance-self._balance)/self._balance

    @property
    def risk_ratio(self) -> float:
        """## 风险度(风险度 = 保证金 / 账户权益)"""
        return self.margin/self.balance

    @property
    def print(self):
        """## 账户打印"""
        self.Logger().print_account(self)


@dataclass
class TqObjs(Base):
    """## 天勤对象管理类（用于连接天勤API获取行情、持仓和交易任务）
    - 核心定位：封装天勤API的Quote、Position和TargetPosTask对象，实现与期货/股票市场的实时数据交互和仓位管理

    ### 核心职责：
    - 1. 行情数据获取：通过Quote对象获取实时行情数据（最新价、买卖盘、成交量等）
    - 2. 持仓信息同步：通过Position对象获取当前合约持仓情况（多空方向、持仓量、持仓成本等）
    - 3. 目标仓位管理：通过TargetPosTask实现目标仓位追踪和自动调仓（支持多策略同时运行）

    ### 核心特性：
    1. API连接验证：
        - 初始化时自动验证天勤API连接状态，确保API未关闭
        - 提供清晰的错误提示，帮助排查连接问题
    2. 对象延迟初始化：
        - Quote、Position、TargetPosTask在`__post_init__`中初始化，避免dataclass字段默认值问题
        - 支持动态获取最新行情和持仓状态
    3. 目标仓位任务支持：
        - TargetPosTask支持直接传入或使用工厂函数创建
        - 自动绑定API和合约代码，简化使用流程

    ### 初始化参数说明：
    Args:
        _api (TqApi): 天勤API实例（必填），用于获取行情、持仓和创建交易任务
        symbol (str): 合约代码（必填），如"SHFE.cu2401"表示上期所铜2401合约

    ### 核心属性说明：
    - 1. Quote (Quote | None): 行情对象，提供实时行情数据访问
    - 2. Position (Position | None): 持仓对象，提供当前合约持仓信息
    - 3. TargetPosTask (TargetPosTask | Callable | None): 目标仓位任务对象，用于自动仓位管理

    ### 使用示例：
    >>> # 1. 初始化天勤API（假设已安装tqsdk）
    >>> from tqsdk import TqApi
    >>> api = TqApi()
    >>>
    >>> # 2. 创建TqObjs对象（获取铜2401合约的相关对象）
    >>> tq_objs = TqObjs(_api=api, symbol="SHFE.cu2401")
    >>>
    >>> # 3. 获取实时行情
    >>> print(f"最新价: {tq_objs.Quote.last_price}")
    >>> print(f"买一价: {tq_objs.Quote.bid_price1}")
    >>> print(f"卖一价: {tq_objs.Quote.ask_price1}")
    >>>
    >>> # 4. 获取持仓信息
    >>> print(f"多头持仓: {tq_objs.Position.pos_long}")
    >>> print(f"空头持仓: {tq_objs.Position.pos_short}")
    >>> print(f"持仓成本: {tq_objs.Position.open_price_long}")
    >>>
    >>> # 5. 设置目标仓位（自动调仓到目标手数）
    >>> tq_objs.TargetPosTask.set_target_volume(5)  # 目标多头5手
    >>> # 或目标空头
    >>> # tq_objs.TargetPosTask.set_target_volume(-3)  # 目标空头3手
    >>>
    >>> # 6. 关闭API连接
    >>> api.close()
    """
    symbol: str
    #: 实盘账户（tqsdk ``TqAccount`` / ``TqKq``）。**多账户模式下必须指定**，
    #: 否则 ``get_position()`` / ``TargetPosTask`` 会落到默认账户（多账户时为空 ✗）
    account: Any = None
    Quote: Quote | None = None
    Position: Position | None = None
    TargetPosTask: TargetPosTask | Callable | None = None

    def __post_init__(self):
        assert self._api, '请先连接行情/交易 API'
        loop = getattr(self._api, '_loop', None)
        if loop is not None and hasattr(loop, 'is_closed'):
            assert not loop.is_closed(), 'API 连接已关闭'
        self.Quote = self._api.get_quote(self.symbol)
        # ★ 多账户（快期模拟 + 实盘）模式下，取持仓 / 建目标仓任务都要带账户，
        self.Quote = self._api.get_quote(self.symbol)
        #   否则 tqsdk 找不到默认账户（实测多账户时 ``_check_valid(None)`` → None）
        account_kwargs = ({'account': self.account}
                          if self.account is not None else {})
        self.Position = self._api.get_position(self.symbol, **account_kwargs)
        # ★ 股票（StockApi）自带股票版 TargetPosTask → 优先用 ✓
        factory = getattr(self._api, 'target_pos_task', None)
        if callable(factory):
            self.TargetPosTask = factory(self.symbol)
        else:
            try:
                from tqsdk import TargetPosTask
            except ImportError as error:
                raise ImportError(
                    "实盘交易功能需要依赖 tqsdk，请安装： pip install tqsdk"
                    "（或使用 minibt.StockApi 接富途股票）") from error
            self.TargetPosTask = TargetPosTask(self._api, self.symbol,
                                               **account_kwargs)

    @property
    def tradingtime(self) -> TradingTime:
        """ TradingTime 是一个交易时间对象

        (每个连续的交易时间段是一个列表，包含两个字符串元素，分别为这个时间段的起止点)
        #: 白盘
        self.day: list = []
        #: 夜盘（注意：本字段中过了 24：00 的时间则在其基础往上加，如凌晨1点为 '25:00:00' ）
        self.night: list = []
        """
        return self.Quote.trading_time
