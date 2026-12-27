"""交易内核数据结构（从 account.py 拆出；`minibt._parts.account` 继续再导出）✓"""
from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING, Any, Iterable

from addict import Addict, Dict

from ..constant import *
from ..order import *

if TYPE_CHECKING:                       # 仅在注解里用到
    from ..strategy.strategy import Strategy

class _HistoryQueue:
    """轻量历史队列：兼容 ``Queue`` 的 ``put`` / ``queue`` / ``empty`` / ``qsize``。

    回测每根 bar 都会写一条账户历史；标准库 ``queue.Queue.put`` 每次都要
    加锁/通知条件变量（10k bars 空策略里占 update_history 的三成开销）。
    这里在单线程回测热路径用纯 list append，接口保持向后兼容 ✓
    """
    __slots__ = ('queue',)

    def __init__(self):
        self.queue: list = []

    def put(self, item, block: bool = True, timeout=None) -> None:  # noqa: ARG002
        self.queue.append(item)

    def put_nowait(self, item) -> None:
        self.queue.append(item)

    def get(self, block: bool = True, timeout=None):  # noqa: ARG002
        if not self.queue:
            raise IndexError('history queue is empty')
        return self.queue.pop(0)

    def get_nowait(self):
        return self.get()

    def empty(self) -> bool:
        return not self.queue

    def qsize(self) -> int:
        return len(self.queue)

    def __len__(self) -> int:
        return len(self.queue)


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
