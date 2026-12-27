"""数据集 / 信号样式基类（从 `minibt.utils` 拆出来的第 4 批 ✓，2.0 重构第 1 步）

**运行时自洽**：这 18 个名字之间的引用闭合（`scripts/arch_frontier.py` 验证过
"运行时闭包 = 自身"），所以可以整块搬出来，不需要再拉 utils 里的别的东西 ✓

| 内容 | 作用 |
| --- | --- |
| `DataSetBase` | 所有"数据集"的基类（自动收集 `Lines` / 属性） |
| `Quotes` / `SymbolInfo` / `DataFrameSet` / `IndSetting` / `BtID` | 行情快照 / 合约信息 / 数据帧容器 / 指标设置 / id |
| `SignalLabel` / `SignalText` / `SIGNAL_*` / `normalise_signal_text_style` / `signal_text_below` / `text_width_pt` | 信号文字标签与排版 |
| `SpanStyle` / `SpanList` / `span_add` / `span_sub` | 水平/垂直参考线与区间 |

> `from minibt.utils import DataSetBase, Quotes, …` **永远可用**（再导出，同一对象）✓
> 注意：类里的**类型注解**会引用 `Broker` / `Config` 等上层名字 —— 靠
> `from __future__ import annotations`（延迟求值）避开循环导入，不要改成运行时导入 ✗
"""
from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass, field, fields
from math import isfinite
from typing import TYPE_CHECKING, Any, Iterable, Literal, Optional, Union

import numpy as np
import pandas as pd
from addict import Addict, Dict

from ..constant import Colors, LineDash
from ..other import KeyMeta
from ..order import *

if TYPE_CHECKING:                       # 仅供类型检查（运行时不存在这些依赖 ✓）
    from ..core import CoreFunc, KLine, Line  # noqa: F401
    from ..indicators.base import IndFrame, IndSeries  # noqa: F401

    class corefunc:
        """核心函数（`utils` 里也有同名 TYPE_CHECKING 桩）"""

        def __getattr__(self, name: str) -> CoreFunc: ...

    from ..utils import Broker  # noqa: F401

__all__ = [
    'SIGNAL_Str',
    'DataSetBase',
    'BtID',
    'SignalLabel',
    'text_width_pt',
    'signal_text_below',
    'SpanStyle',
    'span_add',
    'span_sub',
    'SpanList',
    'SignalText',
    'SIGNAL_TEXT_STYLE_ALIASES',
    'SIGNAL_TEXT_STYLE_KEYS',
    'normalise_signal_text_style',
    'IndSetting',
    'Quotes',
    'SymbolInfo',
    'DataFrameSet',
]


SIGNAL_Str = np.array(['long_signal', 'exitlong_signal',
                      'short_signal', 'exitshort_signal'])


class DataSetBase:
    """## 数据基类"""

    def __getitem__(self, key: str):
        if hasattr(self, key):
            return getattr(self, key)
        raise KeyError(f"Key '{key}' not found")

    def __setitem__(self, key: str, value: Any) -> None:
        if not hasattr(self, key):
            raise KeyError(f"Cannot set unknown key '{key}'")
        setattr(self, key, value)

    def __delitem__(self, key: str) -> None:
        if hasattr(self, key):
            raise KeyError(f"Deleting key '{key}' is not allowed")
        raise KeyError(f"Key '{key}' not found")

    def __iter__(self):
        return (field.name for field in fields(self))

    def __len__(self) -> int:
        return len(fields(self))

    def __contains__(self, key: object) -> bool:
        return hasattr(self, key) if isinstance(key, str) else False

    def keys(self) -> list[str]:
        """## 键"""
        return [field.name for field in fields(self)]

    def values(self) -> list:
        """## 值"""
        return [getattr(self, field.name) for field in fields(self)]

    def items(self) -> tuple[str]:
        """## 键值"""
        return [(field.name, getattr(self, field.name)) for field in fields(self)]

    def get(self, key: str, default: Any = None):
        """## 获取数据"""
        return getattr(self, key, default)

    def update(self, other: dict) -> None:
        """## 更新数据"""
        for key, value in other.items():
            if hasattr(self, key) and value != getattr(self, key):
                setattr(self, key, value)
            else:
                raise KeyError(f"Key '{key}' not found")

    @property
    def copy_values(self) -> dict:
        """## 返回深复制的属性字典"""
        return {k: deepcopy(v) for k, v in self.items()}

    def filt_values(self, *args, **kwargs) -> dict:
        """## 返回已过滤的属性

        args :list[str]. 要过滤（删除）属性名称.

        kwargs :dic[str,Any]. 要替换属性的名称."""
        values = self.copy_values
        if args:
            for arg in args:
                if arg in values:
                    values.pop(arg)
        if kwargs:
            values = {**values, **kwargs}
        return values

    def copy(self, **kwargs) -> BtID | IndSetting | Quotes | Broker | SymbolInfo | DataFrameSet:
        """## 复制"""
        values = self.copy_values
        if kwargs:
            values = {**values, **kwargs}
        return self.__class__(**values)

    # @property
    # def vars(self) -> dict:
    #     """## 递归转换为字典，处理嵌套的DataSetBase对象"""
    #     result = {}
    #     for field in fields(self):
    #         key = field.name
    #         value = getattr(self, key)

    #         # 递归处理嵌套的DataSetBase对象
    #         if isinstance(value, DataSetBase):
    #             result[key] = value.vars
    #         # 处理DataSetBase对象列表
    #         elif isinstance(value, (list, SpanList)):
    #             result[key] = [item.vars if isinstance(
    #                 item, DataSetBase) else item for item in value]
    #         # 处理Addict字典中的DataSetBase对象
    #         elif isinstance(value, dict):
    #             result[key] = {
    #                 k: v.vars if isinstance(v, DataSetBase) else v
    #                 for k, v in value.items()
    #             }
    #         elif isinstance(value, str):  # CategoryString
    #             result[key] = str(value)
    #         else:
    #             result[key] = value
    #     return result
    @property
    def vars(self) -> dict:
        """## 递归转换为字典，处理嵌套的DataSetBase对象
        新增：将SignalLabel实例转换为其vars字典（而非保留原对象）
        """
        result = {}
        for field in fields(self):  # noqa
            key = field.name
            value = getattr(self, key)

            # ------------- 核心修改开始 -------------
            # 1. 优先处理SignalLabel实例：直接提取其vars属性（转为字典）
            if isinstance(value, SignalLabel):
                result[key] = value.vars
                continue
            # 1b. SignalText(dict子类)保留实例: 其携带 style 等实例属性,
            #     若落入下方 dict 分支会被重建为普通 dict 而丢失 style,
            #     前端(signal_texts)需经 .style 读取文本样式。
            if isinstance(value, SignalText):
                result[key] = value
                continue
            # ------------- 核心修改结束 -------------

            # 2. 递归处理嵌套的DataSetBase对象（保留原有逻辑）
            if isinstance(value, DataSetBase):
                result[key] = value.vars
            # 3. 处理DataSetBase对象列表（含SpanList）
            elif isinstance(value, (list, SpanList)):
                processed_list = []
                for item in value:
                    if isinstance(item, SignalLabel):
                        # 列表中的SignalLabel同样转为字典
                        processed_list.append(item.vars)
                    elif isinstance(item, DataSetBase):
                        processed_list.append(item.vars)
                    else:
                        processed_list.append(item)
                result[key] = processed_list
            # 4. 处理Addict/dict字典中的嵌套对象（重点处理signalstyle）
            elif isinstance(value, dict):
                processed_dict = {}
                for k, v in value.items():
                    if isinstance(v, SignalLabel):
                        # 字典（如signalstyle）中的SignalLabel转为字典
                        processed_dict[k] = v.vars
                    elif isinstance(v, DataSetBase):
                        processed_dict[k] = v.vars
                    else:
                        processed_dict[k] = v
                result[key] = processed_dict
            # 5. 处理CategoryString等字符串子类
            elif isinstance(value, str):
                result[key] = str(value)
            # 6. 其他类型直接保留
            else:
                result[key] = value
        return result

    def to_dict(self) -> Addict:
        return Addict({k: v for k, v in self.items()})


@dataclass
class BtID(DataSetBase):
    """## BtID
    >>> strategy_id:int 策略实例 ID.
        plot_id:int 画图 ID,改变ID可在跨周期显示指标.
        data_id:int 数据 ID,导入数据的顺序.
        resample_id:int resample ID,原始数据的序号,即resample的数据从哪个数据转换而来的序号.
        replay_id:int replay ID,原始数据的序号,即replay的数据从哪个数据转换而来的序号.
    """
    strategy_id: int = 0
    plot_id: int = 0
    data_id: int = 0
    resample_id: int | None = None
    replay_id: int | None = None


@dataclass
class SignalLabel(DataSetBase):
    """## 信号标签

    除了文本/字号/粗细/颜色，还承载**逐点文本的完整样式**（两个图表引擎共用同一套
    键名，见 :data:`SIGNAL_TEXT_STYLE_KEYS`）。新增字段全部默认 ``None`` =
    跟随主题预设，用 :meth:`set_text_style` 设置。
    """
    text: str = ""
    size: int = 10
    style: Literal["normal", "bold"] = "bold"
    color: str = "red"
    # ↓ 逐点文本样式（None = 继承主题预设 / 指标级 style）
    line_height: float | None = None
    text_align: str | None = None
    baseline: str | None = None
    offset_x: float | None = None
    offset_y: float | None = None
    font_family: str | None = None
    background_fill_color: str | None = None
    background_fill_alpha: float | None = None
    border_line_color: str | None = None
    border_line_alpha: float | None = None
    border_line_width: float | None = None
    padding: float | None = None

    def set_text_style(self, **kwargs) -> "SignalLabel":  # noqa
        """## 设置逐点文本样式（两个引擎同时生效）

        可用键：``font_size`` / ``line_height`` / ``text_color`` / ``text_align``
        / ``baseline`` / ``offset_x`` / ``offset_y`` / ``font_family`` /
        ``font_weight`` / ``font_style`` / ``background_fill_color`` /
        ``background_fill_alpha`` / ``border_line_color`` / ``border_line_alpha``
        / ``border_line_width`` / ``padding``（别名见
        :data:`SIGNAL_TEXT_STYLE_ALIASES`，``None`` = 保持继承）。
        """
        style = normalise_signal_text_style(kwargs)
        if 'font_size' in style:
            self.size = int(style.pop('font_size'))
        if 'text_color' in style:
            self.color = style.pop('text_color')
        if 'font_weight' in style:
            self.style = style.pop('font_weight')
        for key, value in style.items():
            if hasattr(self, key):
                setattr(self, key, value)
        return self

    def set_position(self, signal_name: str = "", signal_key: str = ""):
        """设置标签生成的位置与偏移量

        以价格锚点列(高/低)决定文字落在信号点的哪一侧:
        锚点在低点 → 文字在下方, 锚点在高点 → 文字在上方;
        锚点列无法判断时回退信号名(long/exitshort=下方, short/exitlong=上方)。
        """
        self.set_default_offset(signal_text_below(signal_key, signal_name))
        return self

    @property
    def vars(self) -> dict:
        vars = dict(text=self.text, x_offset=self.x_offset, y_offset=self.y_offset,  # noqa
                    text_font_size=f"{self.size}pt", text_font_style=self.style,
                    text_color=self.color)
        # 其它逐点文本样式：None 不写进去（渲染端靠"缺键"判断"跟随主题"）
        for key in SIGNAL_TEXT_STYLE_KEYS:
            if key in ('font_size', 'text_color', 'font_weight'):
                continue                       # 上面已经按老键名给了
            value = getattr(self, key, None)
            if value is not None:
                vars[key] = value
        return vars

    def copy(self) -> SignalLabel:
        return SignalLabel(**self.to_dict())

    def set_default_offset(self, islong):
        """
        ## 计算单个标签文字的偏移量

        ### 参数:
        - label: 要显示的文本
        - font_size: 字体大小（像素）
        - char_width_ratio_cn: 中文字符宽度比例
        - char_width_ratio_en: 英文字符宽度比例

        ### 返回:
        - (x_offset, y_offset): 水平和垂直偏移量
        """

        total_width = text_width_pt(self.text, self.size, islong)
        font_size = self.size

        # 计算偏移量（居中显示）
        x_offset = -total_width / 2  # 水平居中
        y_offset = -2.5*font_size if islong else 1.4*font_size    # 垂直居中

        self.x_offset, self.y_offset = x_offset, y_offset

    def is_chinese_char(self, char):
        """
        ## 判断字符是否为中文字符

        ### 参数:
        - char: 单个字符

        ### 返回:
        - bool: 是否为中文字符
        """
        if re.search(r'[\u4e00-\u9fff]', char):
            return True


def text_width_pt(text: str, font_size: float, islong: bool = True) -> float:
    """## 估算单个标签文字的总宽度 (像素, pt)

    ### 参数:
    - text: 要显示的文本
    - font_size: 字体大小 (pt)
    - islong: 是否为多头方向 (决定英文字符宽度比例)

    ### 返回:
    - float: 文本总宽度, 供逐点信号标签自适应水平居中偏移使用

    与 SignalLabel.set_default_offset 的字符宽度口径保持一致:
    中文字符宽度比例固定 1.32, 英文字符为 0.78(多头) / 0.57(空头)。
    多行文本(以 "\n" 分隔)按最长一行的宽度返回,
    避免整体换行文本按各行宽度累加导致水平居中偏移过大。
    """
    en_ratio = 0.78 if islong else 0.57
    lines = str(text).split("\n")
    widths = []
    for line in lines:
        width = 0.0
        for char in line:
            if re.search(r'[\u4e00-\u9fff]', char):
                width += font_size * 1.32
            else:
                width += font_size * en_ratio
        widths.append(width)
    return max(widths, default=0.0)


def signal_text_below(signal_key: str = "", signal_name: str = "") -> bool:
    """## 判断信号文字是否应放在信号点下方(远离 K 线的一侧)

    以价格锚点列(高/低)为准: 锚点在低点 → 文字放下方(多头文字在下方),
    锚点在高点 → 文字放上方(空头文字在上方);
    锚点列无法判断时回退信号名: long/exitshort 视为低点锚点,
    short/exitlong 视为高点锚点。

    ### 返回:
    - True: 文字放在信号点下方; False: 文字放在信号点上方
    """
    key = str(signal_key).lower()
    if "low" in key:
        return True
    if "high" in key:
        return False
    name = str(signal_name).lower()
    if "exitshort" in name:
        return True
    if "exitlong" in name or "short" in name:
        return False
    if "long" in name:  # noqa
        return True
    return False


@dataclass
class SpanStyle(DataSetBase):
    """## 水平线风格"""
    location: float = np.nan
    dimension: str = 'width'
    line_color: str | Colors = Colors.RGB666666  # '#666666'
    line_dash: str | LineDash = LineDash.dashed  # 'dashed'
    line_width: float = .8


def span_add(self: SpanList, other):
    if isinstance(other, (float, int)) and isfinite(other):
        other = SpanStyle(float(other))
    if isinstance(other, SpanStyle):
        if other.location not in self.locations:
            self.append(other)
    elif isinstance(other, Iterable) and not isinstance(
            other, (str, bytes, dict, DataSetBase)):
        # 支持 `spanstyle += [SpanStyle(0), SpanStyle(-100)]`；
        # 样式对象（SpanStyle/BandStyle 等 DataSetBase）不是可迭代容器
        for item in other:
            span_add(self, item)
    return self


def span_sub(self: SpanList, other):
    if isinstance(other, SpanStyle):
        other = other.location
    if isinstance(other, (float, int)) and isfinite(other):
        other = float(other)
        if other in self.locations:
            self.pop(self.locations.index(other))
    return self


class SpanList(list):
    __add__ = span_add
    __sub__ = span_sub
    __radd__ = span_add
    __rsub__ = span_sub
    __iadd__ = span_add
    __isub__ = span_sub

    @property
    def locations(self) -> list[float]:
        return [sapn.location for sapn in self]


class SignalText(dict):
    """## 信号文本字典"""
    black: dict = dict(  # noqa
        text_color="white",
        background_fill_color="#333333",
        background_fill_alpha=0.7,
        border_line_color="#888888",
        border_line_alpha=0.8)
    white: dict = dict(  # noqa
        text_color="black",
        background_fill_color="#EAEAEA",
        background_fill_alpha=0.8,
        border_line_color="#999999",
        border_line_alpha=0.8)

    size: int

    def __init__(self, size: int, **kwargs):
        super().__init__()
        self.size = size
        for k, v in kwargs.items():
            if k in SIGNAL_Str and isinstance(v, Iterable) and len(v) == size:
                self[k] = np.asarray(v, dtype=object)
        for k in SIGNAL_Str:
            if k not in self:
                self[k] = np.full(size, np.nan, dtype=object)
        self.style = self.black

    def set_text_style(self, text_color=None, background_fill_color=None,
                       background_fill_alpha=None, border_line_color=None,
                       border_line_alpha=None, **kwargs):
        """## 设置**指标级**逐点文本样式（bokeh 与 pylightcharts 同时生效）

        只覆盖**显式传入**的键，``None`` = 保持继承（主题预设 / 之前设过的值）：

        * 字号 / 行距 / 对齐：``font_size`` / ``line_height`` / ``text_align``；
        * 颜色 / 字体：``text_color`` / ``font_family`` / ``font_weight`` /
          ``font_style``（别名 ``text_font`` / ``text_font_style``）；
        * 位置：``offset_x`` / ``offset_y``（**像素**）、``baseline``；
        * 底色 / 边框：``background_fill_color`` / ``background_fill_alpha`` /
          ``border_line_color`` / ``border_line_alpha`` / ``border_line_width``
          / ``padding``（``padding`` 目前只有 pylightcharts 支持）。

        完整键名见 :data:`SIGNAL_TEXT_STYLE_KEYS`；想整体固定成深/浅色预设请用
        :meth:`set_default_style`。旧的 5 个位置参数顺序保持不变。
        """
        style = dict(self.style or {})
        style.update(normalise_signal_text_style({
            'text_color': text_color,
            'background_fill_color': background_fill_color,
            'background_fill_alpha': background_fill_alpha,
            'border_line_color': border_line_color,
            'border_line_alpha': border_line_alpha,
            **kwargs}))
        self.style = style
        return self

    def set_default_style(self, style: str = 'black'):
        """## 设置默认信号文本样式"""
        if style in ['black', 'white']:
            self.style = self.black if style == 'black' else self.white
        else:
            raise ValueError(f"信号文本样式 {style} 不存在")

    def set_signal(self, signal: str, value: np.ndarray | Iterable | None = None):
        """## 设置信号文本"""
        if signal in SIGNAL_Str:
            if value is not None:
                if isinstance(value, Iterable) and len(value) == self.size:
                    value = np.asarray(value, dtype=object)
                    self[signal] = value
                else:
                    raise ValueError(f"{signal} 必须是 {self.size} 个元素的 Iterable")
            else:
                self[signal] = np.full(self.size, np.nan)
        else:
            raise ValueError(f"信号文本 {signal} 不存在")

    @property
    def long_signal(self) -> np.ndarray:
        return self["long_signal"]

    @long_signal.setter
    def long_signal(self, value: np.ndarray | Iterable):
        if isinstance(value, Iterable) and len(value) == self.size:
            value = np.asarray(value, dtype=object)
            self["long_signal"] = value
        else:
            raise ValueError(f"long_signal 必须是 {self.size} 个元素的 Iterable")

    @property
    def short_signal(self) -> np.ndarray:
        return self["short_signal"]

    @short_signal.setter
    def short_signal(self, value: np.ndarray | Iterable):
        if isinstance(value, Iterable) and len(value) == self.size:
            value = np.asarray(value, dtype=object)
            self["short_signal"] = value
        else:
            raise ValueError(f"short_signal 必须是 {self.size} 个元素的 Iterable")

    @property
    def exitlong_signal(self) -> np.ndarray:
        return self["exitlong_signal"]

    @exitlong_signal.setter
    def exitlong_signal(self, value: np.ndarray | Iterable):
        if isinstance(value, Iterable) and len(value) == self.size:

            value = np.asarray(value, dtype=object)
            self["exitlong_signal"] = value
        else:
            raise ValueError(f"exitlong_signal 必须是 {self.size} 个元素的 Iterable")

    @property
    def exitshort_signal(self) -> np.ndarray:
        return self["exitshort_signal"]

    @exitshort_signal.setter
    def exitshort_signal(self, value: np.ndarray | Iterable):
        if isinstance(value, Iterable) and len(value) == self.size:
            value = np.asarray(value, dtype=object)
            self["exitshort_signal"] = value
        else:
            raise ValueError(f"exitshort_signal 必须是 {self.size} 个元素的 Iterable")

    @property
    def text(self) -> dict:
        """## 有效信号文本

        仅返回"有数据"的信号(数组不全为 NaN)构成的 {signal: np.ndarray};
        其它全为 NaN 的信号(无数据)自动排除。不修改自身。
        """
        return {k: v for k, v in self.items()
                if not bool(pd.isna(np.asarray(v, dtype=object)).all())}


#: 逐点文本样式：**规范键 → 兼容别名**（老的 bokeh 风格键名继续可用）
SIGNAL_TEXT_STYLE_ALIASES: dict = {
    'text_font_size': 'font_size',
    'size': 'font_size',
    'font_color': 'text_color',
    'text_font': 'font_family',
}


#: 逐点文本样式的规范键（bokeh / pylightcharts 两个引擎共用同一套键名）
#: ``padding`` 目前只有 pylightcharts 支持（bokeh 的 LabelSet 没有内边距概念）
SIGNAL_TEXT_STYLE_KEYS: tuple = (
    'font_size', 'line_height', 'text_color', 'text_align', 'baseline',
    'offset_x', 'offset_y', 'font_family', 'font_weight', 'font_style',
    'background_fill_color', 'background_fill_alpha',
    'border_line_color', 'border_line_alpha', 'border_line_width', 'padding',
)


def normalise_signal_text_style(style=None) -> dict:
    """## 把逐点文本样式归一成规范键

    * 别名转换（``text_font_size`` → ``font_size``，``text_font_style`` →
      ``font_weight`` / ``font_style`` …）；
    * 字号允许 ``12`` / ``'12pt'`` / ``'12px'``；
    * 丢掉 ``None`` 与未知键（``None`` 语义 = **跟随主题**，不进入结果）。
    """
    if not style:
        return {}
    out: dict = {}
    for raw_key, value in dict(style).items():
        key = str(raw_key)
        if value is None:
            continue
        if key == 'text_font_style':               # bokeh: 'bold' / 'italic' / 'bold italic'
            for word in str(value).split():
                if word in ('bold', 'normal'):
                    out['font_weight'] = word
                elif word in ('italic', 'normal'):
                    out['font_style'] = word
            continue
        key = SIGNAL_TEXT_STYLE_ALIASES.get(key, key)
        if key not in SIGNAL_TEXT_STYLE_KEYS:
            continue
        if key == 'font_size' and isinstance(value, str):
            try:
                value = float(value.lower().replace(
                    'pt', '').replace('px', '').strip())
            except ValueError:
                continue
        out[key] = value
    return out


@dataclass
class IndSetting(DataSetBase, metaclass=KeyMeta):
    """## 框架指标元数据配置类（继承 DataSetBase，使用元类 Meta 管理）
        - 核心定位：统一存储指标的基础属性、数据维度、状态标识等元信息，为指标的创建、计算、绘图、数据联动提供标准化配置支撑，是框架内指标生命周期管理的核心数据载体
        ### 核心作用：
        1. 指标身份标识：通过 `id` 实现指标唯一区分，避免多指标数据冲突
        2. 数据维度管理：记录指标的行/列数量（`v`/`h`）、列名映射（`line_filed`），确保数据结构一致性
        3. 状态标识控制：通过布尔属性标记指标的特殊类型（如是否为自定义数据 `iscustom`、是否为多维度 `isMDim`）
        4. 计算与联动配置：定义数据维度匹配规则（`dim_match`）、最新数据索引（`last_index`），支撑指标迭代计算
        ### 字段说明（按功能分类）：
        #### 一、指标唯一标识与基础状态
        1. id (BtID): 指标唯一标识对象（默认通过 `BtID` 工厂函数自动生成）
            - 作用：区分不同指标实例，尤其在多指标并行计算、数据缓存时避免混淆
            - 示例：两个相同参数的MA指标，通过不同 `id` 标记为独立实例
        2. is_mir (bool): MIR（多指标复用）标识（默认 False）
            - 作用：标记指标是否支持多场景复用（如同一指标同时用于信号生成与风险控制）
            - 说明：设为 True 时，指标会启用特殊的缓存与更新逻辑
        3. isha (bool): Heikin-Ashi（布林带K线）标识（默认 False）
            - 作用：标记指标是否为布林带K线衍生数据（如 `ha` 方法生成的K线）
            - 关联：与 `KLine` 的 `Heikin_Ashi_Candles` 属性联动，用于绘图样式适配
        4. islr (bool): Linear Regression（线性回归）标识（默认 False）
            - 作用：标记指标是否为线性回归衍生数据（如 `lrc` 方法生成的K线）
            - 关联：与 `KLine` 的 `Linear_Regression_Candles` 属性联动，用于计算逻辑适配
        #### 二、指标数据类型与场景标识
        5. ismain (bool): 主指标/主K线标识（默认 False）
            - 作用：
                - 对K线类数据：标记是否为主图K线（即显示在绘图区域的第一个图表）
                - 对技术指标：标记是否为核心主指标（如策略依赖的关键均线）
            - 影响：主指标会优先加载，且绘图时默认置于顶层
        6. isreplay (bool): 实时回放数据标识（默认 False）
            - 作用：标记指标数据是否来自周期回放（如 `replay` 方法转换的低频数据）
            - 影响：设为 True 时，指标计算会启用回放模式的时间戳同步逻辑
        7. isresample (bool): 重采样数据标识（默认 False）
            - 作用：标记指标数据是否来自周期重采样（如 `resample` 方法转换的高频转低频数据）
            - 影响：设为 True 时，指标会自动适配重采样后的时间粒度，避免计算偏差
        8. isindicator (bool): 技术指标标识（默认 True）
            - 作用：区分指标数据与基础数据（如K线原始数据 `KLine` 设为 False）
            - 影响：设为 False 时，会跳过指标专属的计算逻辑（如 `step` 方法调用）
        9. iscustom (bool): 自定义数据标识（默认 False）
            - 作用：标记指标是否为用户手动创建的自定义数据（如通过整数长度初始化的全NaN序列）
            - 影响：设为 True 时，数据会被存入 `_dataset.custom_object`，支持特殊的更新策略
        #### 三、数据维度与结构配置
        10. isMDim (bool): 多维度标识（默认 True）
            - 作用：标记指标是否为多维度数据（如 `IndFrame` 多列指标设为 True，`IndSeries` 单列指标设为 False）
            - 影响：多维度指标会启用列级独立配置（如每列单独设置线型）
        11. dim_match (bool): 维度匹配标识（默认 True）
            - 作用：控制指标计算时是否强制与源数据维度一致（如K线数据行数）
            - 场景：
                - True：指标长度必须与源数据相同，避免数据错位
                - False：允许指标长度小于源数据（如仅计算最新N期数据）
        12. line_filed (list[str]): 指标列名映射列表（默认空列表）
            - 作用：存储指标列名的下划线前缀形式（如列名 "ma5" 对应 "_ma5"）
            - 用途：用于动态绑定 `Line` 实例到 `IndFrame`/`IndSeries`，实现列级属性访问（如 `df._ma5`）
        ### 使用说明：
        - 1. 自动初始化：通常无需用户手动创建 `IndSetting` 实例，指标类（如 `IndFrame`/`IndSeries`/`KLine`）初始化时会自动生成
        - 2. 配置修改：可通过指标实例的 `_indsetting` 属性访问并修改配置（如 `df._indsetting.ismain = True` 设为主图指标）
        - 3. 关联逻辑：`IndSetting` 与 `PlotInfo`（绘图配置）联动，指标的 `isplot`/`overlap` 等可视化相关配置会同步到 `PlotInfo`
        ### 示例：
        >>> #1. 访问指标的 IndSetting 配置
        # 自动生成 IndSetting 实例
        >>> df = IndFrame(raw_data, lines=["ma5", "ma10"])
        >>> print(df._indsetting.v)  # 输出指标行数（如 100）
        >>> print(df._indsetting.line_filed)  # 输出列名映射（如 ["_ma5", "_ma10"]）
        >>>
        >>> #2. 修改配置
        >>> df._indsetting.ismain = True  # 将 IndFrame 设为主图指标
        >>> df._indsetting.dim_match = False  # 允许指标长度与源数据不匹配
    """
    id: BtID = field(default_factory=BtID)  # 使用 default_factory
    is_mir: bool = False
    isha: bool = False
    islr: bool = False
    ismain: bool = False
    isreplay: bool = False
    isresample: bool = False
    isindicator: bool = True
    iscustom: bool = False
    isMDim: bool = True
    dim_match: bool = True


@dataclass
class Quotes(DataSetBase):
    datetime: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    price_tick: float
    volume_multiple: float
    tick_value: float

    @property
    def last_price(self):
        return self.close


@dataclass
class SymbolInfo(DataSetBase):
    """## 合约信息"""
    symbol: str
    duration: int
    price_tick: float
    volume_multiple: float

    @property
    def cycle(self) -> int:
        return self.duration


@dataclass
class DataFrameSet(DataSetBase):
    """## 数据集
    >>> pandas_object: Union[pd.DataFrame, pd.Series, corefunc]
        kline_object: Optional[Union[pd.DataFrame, corefunc]] = None
        source_object: Optional[Union[IndFrame,
                                    IndSeries, corefunc]] = None
        conversion_object: Optional[Union[pd.DataFrame,
                                        pd.Series, corefunc]] = None
        custom_object: Optional[Union[pd.DataFrame, pd.Series, corefunc]] = None
        tq_object: Optional[Union[pd.DataFrame, pd.Series, corefunc]] = None
        upsample_object: Optional[Union[Line,
                                        IndSeries, IndFrame]] = None
        copy_object: Optional[Union[pd.DataFrame, pd.Series, corefunc]] = None"""
    pandas_object: pd.DataFrame | pd.Series | corefunc
    kline_object: KLine | pd.DataFrame | corefunc | None = None
    source_object: IndFrame | IndSeries | corefunc | None = None
    conversion_object: pd.DataFrame | pd.Series | corefunc | None = None
    custom_object: pd.DataFrame | pd.Series | corefunc | None = None
    tq_object: pd.DataFrame | pd.Series | corefunc | None = None
    tq_tick: pd.DataFrame | pd.Series | corefunc | None = None
    upsample_object: Line | IndSeries | IndFrame | None = None
    copy_object: pd.DataFrame | pd.Series | corefunc | None = None

    #: 生成这条数据集的**指标实例**（`signal_text()` 等回调要用 ✓）
    indicator_obj: Any = None

    def set_copy_obj(self, obj: pd.DataFrame | pd.Series | corefunc):
        # 指标实例（不是 DataFrame）→ 记下来，desk 之后能调 `signal_text()` ✓
        # （策略里 `self.trix = CMO(...)` 会被替换成 IndFrame，实例本来会丢 ✗）
        if not isinstance(obj, (pd.DataFrame, pd.Series)):
            try:
                self.indicator_obj = obj
            except Exception:                                    # noqa
                pass
        if self.copy_object is None or (isinstance(self.copy_object, (pd.DataFrame, pd.Series)) and self.copy_object.empty):
            self.copy_object = obj.copy()
        if self.pandas_object is None or (isinstance(self.pandas_object, (pd.DataFrame, pd.Series)) and self.copy_object.empty):
            self.pandas_object = obj.copy()
        return self

    def set_source_obj(self, obj: pd.DataFrame | pd.Series | corefunc):
        if self.source_object is None:
            self.source_object = obj
        return self
