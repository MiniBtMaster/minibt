"""desk 多图布局（``DeskLayout`` / ``LayoutKey`` / 预设表 / 解析函数）✓

策略里写 ``desk_layout = 'grid4'``（或 ``LayoutKey.grid4`` / ``DeskLayout.grid4``）
就能指定它加到 desk 时的多图布局；不写（None）= 用 desk 默认布局。

!!! note "为什么单独一个文件"
    `minibt/utils.py` 有**行数上限**（`tests/test_arch_utils_ratchet.py`），
    新主题请放 `minibt/_parts/<主题>.py`，再由 utils 再导出 ✓

与前端 `jslib/src/desk/chart-page.ts` 的 `DESK_LAYOUTS` **一一对应**
（key 必须同名；前端认不出 key 时回退"按格数选默认"）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

__all__ = [
    'DESK_LAYOUT_ATTR', 'DESK_LAYOUTS', 'DeskLayout', 'LayoutKey',
    'balanced_cols', 'desk_layout', 'desk_layout_for_count', 'flow_layout',
    'resolve_desk_layout', 'strategy_desk_layout',
]


#: 策略属性名：在策略类里写 ``desk_layout = 'grid4'``（或 ``DeskLayout.grid4``）
#: 就能指定它加到 desk 时的**多图布局**；不写（None）= 用 desk 默认布局 ✓
DESK_LAYOUT_ATTR = 'desk_layout'


class LayoutKey:
    """desk 预设布局的 **key**（纯字符串常量，方便 IDE 自动补全 ✓）

    和前端 `DESK_LAYOUTS` 的 key 一一对应；三种写法等价::

        desk_layout = 'h2'              # 裸字符串
        desk_layout = LayoutKey.h2      # 有补全（就是 'h2'）
        desk_layout = DeskLayout.h2     # 直接给**布局对象**（带 cols/rows/cells ✓）

    ⚠ 为什么不把 `DeskLayout` 做成 `str` 的子类（"布局对象本身就是 key"）：
    `@dataclass` + `str.__new__` 会让 `DeskLayout('custom', …)` 的位置参数被
    `str.__new__` 吃掉（要么报错、要么必须再写 `__new__`），而且 `==` / hash /
    json 的语义会跟着变成"字符串语义"，容易在 `_layout_override()` 这类比较里
    出现难查的偏差。所以：**key 用常量类、布局对象保持纯 dataclass** ✓
    """

    single = 'single'
    h2 = 'h2'
    v2 = 'v2'
    t1b2 = 't1b2'
    t2b1 = 't2b1'
    h3 = 'h3'
    v3 = 'v3'
    v4 = 'v4'
    grid4 = 'grid4'
    grid6 = 'grid6'
    grid9 = 'grid9'
    h5 = 'h5'
    h6 = 'h6'

    #: 全部 key（顺序 = 常用程度 ✓）
    ALL: Tuple[str, ...] = ('single', 'h2', 'v2', 't1b2', 't2b1', 't2b1',
                            'h3', 'v3', 'v4', 'grid4', 'grid6', 'grid9',
                            'h5', 'h6')


@dataclass(frozen=True)
class DeskLayout:
    """desk 里"一屏多图"的布局（一格 = 一个合约 / 一个周期）✓

    与前端 `jslib/src/desk/chart-page.ts` 的 `DESK_LAYOUTS` **一一对应**
    （key 必须同名，前端按 key 找预设；找不到会回退"按格数选默认"）。

    ``cells`` 是 ``(col, row, col_span, row_span)``（0 基，比例见 `cols/rows`），
    空元组 = ``cols × rows`` 等分网格。

    用法（策略类里）::

        from minibt import DeskLayout, LayoutKey

        class MyStrategy(Strategy):
            desk_layout = 'grid4'                 # 预设 key（裸字符串）
            # desk_layout = LayoutKey.grid4       # 同上，只是 IDE 能补全 ✓
            # desk_layout = DeskLayout.grid4      # 直接给布局对象（带 cols/rows）
            # desk_layout = DeskLayout('custom', '自定义', 2, 2,
            #                          ((0, 0, 1, 1), (1, 0, 1, 1),
            #                           (0, 1, 2, 1)))     # 上 2 下 1

    查询现有布局：``DeskLayout.keys()`` / ``DeskLayout.presets()`` /
    ``DeskLayout.default_for(n)`` / ``DeskLayout.resolve(n, key)`` ✓

    格数必须和策略实际用到的合约数一致；不一致时 **自动回退** desk 默认布局
    （`resolve_desk_layout()` 负责这件事 ✓）。

    """

    key: str
    label: str
    cols: int = 1
    rows: int = 1
    cells: Tuple[Tuple[int, int, int, int], ...] = ()
    #: 流式布局的**逻辑列数**（`cols` 是 CSS 物理轨道数，最后一行的格子要
    #: 均分宽度时会把每列再细分 → 两者不同；0 = 预设布局，按 `cols` ✓）
    flow_cols: int = 0

    @property
    def count(self) -> int:
        """这个布局有几格 ✓"""
        if self.cells:
            return len(self.cells)
        return max(1, int(self.cols or 1)) * max(1, int(self.rows or 1))

    @property
    def tiles(self) -> Tuple[Tuple[float, float], ...]:
        """``[(宽, 高), …]``（0..1，pylightcharts / 自己算都方便 ✓）"""
        cols = max(1, int(self.cols or 1))
        rows = max(1, int(self.rows or 1))
        if not self.cells:
            return tuple((1.0 / cols, 1.0 / rows)
                         for _ in range(cols * rows))
        return tuple((span_w / cols, span_h / rows)
                     for _col, _row, span_w, span_h in self.cells)

    def as_payload(self) -> dict:
        """给前端 `layout` 补丁用 ✓

        ★ 带 `cells`：流式布局（7 / 8 / 10+ 格）的 `cols` 是 CSS 物理轨道数
        （可能比"逻辑列数"大），只给 `cols × rows` 前端会建出多余的格子 ✗
        → 一律把 `cells` 带上，前端按它逐格摆放 ✓
        """
        payload = {'key': self.key, 'label': self.label,
                   'cols': max(1, int(self.cols or 1)),
                   'rows': max(1, int(self.rows or 1)), 'count': self.count}
        if self.cells:
            payload['cells'] = [list(item) for item in self.cells]
        if self.flow_cols:
            payload['flowCols'] = int(self.flow_cols)
        return payload

    def __repr__(self) -> str:      # 打印 / 调试友好 ✓
        return (f'DeskLayout({self.key!r}, {self.label!r}, {self.cols}×'
                f'{self.rows}, {self.count} 格)')

    # ---------------------------------------------------------- 类级查询
    @classmethod
    def keys(cls) -> Tuple[str, ...]:
        """所有预设 key（= `LayoutKey.ALL` 里实际存在的那些 ✓）"""
        return tuple(DESK_LAYOUTS.keys())

    @classmethod
    def presets(cls) -> dict:
        """``{key: DeskLayout}``（只读副本 ✓）"""
        return dict(DESK_LAYOUTS)

    @classmethod
    def default_for(cls, count: int) -> 'DeskLayout':
        """N 个合约 → desk 默认布局（1/2/3/4 固定，5+ 网格 ✓）"""
        return desk_layout_for_count(count)

    @classmethod
    def resolve(cls, count: int, key=None) -> 'DeskLayout':
        """按策略指定的 key 取布局；**格数不符回退默认** ✓"""
        return resolve_desk_layout(count, key)

    @classmethod
    def for_strategy(cls, target) -> 'DeskLayout | None':
        """策略（类 / 实例）里声明的 `desk_layout` → 布局对象（没写 = None ✓）"""
        return strategy_desk_layout(target)


#: 预设布局（key 与前端 `DESK_LAYOUTS` 相同 ✓）
DESK_LAYOUTS: dict = {
    'single': DeskLayout('single', '单图', 1, 1, ((0, 0, 1, 1),)),
    'h2': DeskLayout('h2', '左右两图', 2, 1),
    'v2': DeskLayout('v2', '上下两图', 1, 2),
    't1b2': DeskLayout('t1b2', '上 1 下 2', 2, 2,
                       ((0, 0, 2, 1), (0, 1, 1, 1), (1, 1, 1, 1))),
    't2b1': DeskLayout('t2b1', '上 2 下 1', 2, 2,
                       ((0, 0, 1, 1), (1, 0, 1, 1), (0, 1, 2, 1))),
    'h3': DeskLayout('h3', '横排三个', 3, 1),
    'v3': DeskLayout('v3', '竖排三个', 1, 3),
    'v4': DeskLayout('v4', '竖排四个', 1, 4),
    'grid4': DeskLayout('grid4', '四图 2×2', 2, 2),
    # ★ 多于 4 个合约（用户 2026-11-26）：用网格排，一格一个合约 ✓
    'grid6': DeskLayout('grid6', '六图 2×3', 2, 3),
    'grid9': DeskLayout('grid9', '九图 3×3', 3, 3),
    'h5': DeskLayout('h5', '横排五个', 5, 1),
    'h6': DeskLayout('h6', '横排六个', 6, 1),
}

#: 便捷入口：`DeskLayout.grid4` / `DeskLayout.h2` / …（策略里直接写 ✓）
for _layout_key, _layout_value in list(DESK_LAYOUTS.items()):
    setattr(DeskLayout, _layout_key, _layout_value)
del _layout_key, _layout_value

#: 有**整格预设**的格数（其余格数走"流式网格" → 格数严格相等 ✓）
_DESK_COUNT_PRESETS: dict = {1: 'single', 2: 'h2', 3: 't1b2', 4: 'grid4',
                             5: 'h5', 6: 'grid6', 9: 'grid9'}


def balanced_cols(count: int, max_cols: int = 6) -> int:
    """均衡列数（≫ 网格的长宽比接近 4:3、尽量少留空格 ✓）

    只在 ``ceil(sqrt(n))`` 左右各试一个（否则"一列排开"永远空格最少，
    7 格会排成 1×7 ✗）：
    ``7 → 4×2``、``8 → 4×2``、``10 → 5×2``、``11 → 3×4``、``12 → 4×3`` ✓
    """
    import math

    n = max(1, int(count or 1))
    base = max(1, int(math.ceil(math.sqrt(n))))
    candidates = [c for c in (base - 1, base, base + 1)
                  if 1 <= c <= max(1, min(n, max_cols))]
    best, best_score = base, float('inf')
    for cols in candidates or [base]:
        rows = -(-n // cols)
        score = (rows * cols - n) * 10 + abs(cols / rows - 4 / 3)
        if score < best_score:
            best, best_score = cols, score
    return best


def flow_layout(count: int, prefer_cols: int = 0,
                key: str = '') -> DeskLayout:
    """``n`` 格的**流式网格**：最后一行的格子拉宽铺满 ✓

    和前端 `layoutSpecFlow()` 完全一致（`cols` 存的是 CSS **物理轨道数**：
    最后一行的 `k` 张要均分宽度时，把每列再切成 `k` 份 → `span` 全是整数 ✓）。

    用户 2026-11-27：3×3 关掉一格后以前会掉回 2×2（只剩 4 格）；
    现在按"**保持原来的列数**"重排 → 9 变 8 仍是 3 列（3+3+2）✓
    """
    n = max(1, int(count or 1))
    logical = max(1, min(n, int(prefer_cols or 0) or balanced_cols(n)))
    rows = -(-n // logical)
    last = n - (rows - 1) * logical
    scale = 1 if last >= logical else last
    tracks = logical * scale
    cells = []
    for index in range(n):
        row, col = divmod(index, logical)
        if row < rows - 1:
            cells.append((col * scale, row, scale, 1))
        else:
            span = tracks // max(1, last)
            cells.append((col * span, row, span, 1))
    return DeskLayout(key or f'flow{logical}x{rows}',
                      f'{n} 图 {logical}×{rows}', tracks, rows,
                      tuple(cells), logical)


def desk_layout(key) -> Optional[DeskLayout]:
    """key / `DeskLayout` → `DeskLayout`（认不出返回 None ✓）"""
    if isinstance(key, DeskLayout):
        return key
    if not key:
        return None
    text = str(key).strip()
    if not text:
        return None
    found = DESK_LAYOUTS.get(text)
    if found is not None:
        return found
    return DESK_LAYOUTS.get(text.lower())


def desk_layout_for_count(count: int) -> DeskLayout:
    """N 个合约 → 默认布局（有整格预设用预设，否则流式网格 → **格数严格相等**）✓

    ★ 以前 7 / 8 格借 9 格的 `grid9`（多出一格空位）、10+ 排成一行 ✗；
    现在 7 → 3 列（3+3+1，最后一张满宽）、8 → 3 列（3+3+2）、10 → 5×2 ✓
    """
    n = max(1, int(count or 1))
    key = _DESK_COUNT_PRESETS.get(n)
    if key is not None:
        return DESK_LAYOUTS[key]
    return flow_layout(n)


def resolve_desk_layout(count: int, key=None) -> DeskLayout:
    """策略指定的布局 → **格数不符就回退默认** ✓

    Args:
        count: 策略实际用到的合约 / 图表数
        key: 策略里的 `desk_layout`（预设 key / `DeskLayout` / None）

    Returns:
        可用的 `DeskLayout`（保证 ``count == 布局格数``）
    """
    wanted = desk_layout(key)
    if wanted is not None and wanted.count == max(1, int(count or 1)):
        return wanted
    if wanted is not None and wanted.count != max(1, int(count or 1)):
        # 只在"用户确实配过"时提示一次（回退是安全的 ✓）
        try:
            print(f'[minibt] desk 布局 {wanted.key!r} 有 {wanted.count} 格，'
                  f'但策略需要 {count} 格 → 用默认布局')
        except Exception:                                        # noqa: BLE001
            ...
    return desk_layout_for_count(count)


def strategy_desk_layout(target) -> Optional[DeskLayout]:
    """策略（类或实例）里声明的 `desk_layout` → `DeskLayout` | None ✓"""
    if target is None:
        return None
    try:
        raw = getattr(target, DESK_LAYOUT_ATTR, None)
    except Exception:                                            # noqa: BLE001
        raw = None
    return desk_layout(raw)
