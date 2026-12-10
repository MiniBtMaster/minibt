"""`minibt.utils` 的**拆分落点**（内部模块，不是公开 API ✓）

`minibt/utils.py` 有 1 万行、`from .utils import …` 约 100 处，直接 `git mv`
一定会破坏代码。所以按主题**逐步**搬到这里，`utils.py` 里保留
`from ._parts.xxx import *` 的再导出 —— `from minibt.utils import X` **永远可用** ✓

当前进度：

| 模块 | 内容 | 状态 |
| --- | --- | --- |
| `paths.py` | `BASE_DIR` / `user_dir()` / `ensure_user_dir()` | ✅ 已搬（2026-11-24） |
| `timing.py` | `PROGRAM_START` / `cyclestring()` / `get_cycle()` | ✅ 已搬（2026-11-24） |
| `options.py` | `Gui` / `MinibtOptions` / `options` / 主题 / y_margin / toolbox | ✅ 已搬（2026-11-24） |
| `styles.py` | `Config` / `TradeStyle` / `TradeMarkerStyle` | ✅ 已搬（2026-11-24，2.0 第 2 步） |
| `account.py` | `Base` / `Broker` / `BtAccount` / `Orders` / `TqObjs` / `BtPosition` / `PositionCreator` / `StrategyInstances` / `OrderedAddict` | ✅ 已搬（2026-11-24，2.0 第 3 步） |

> 新代码请优先 `from minibt._parts.paths import user_dir`；
> 老代码 `from minibt.utils import user_dir` 照样能用（同一对象）✓
"""
from __future__ import annotations

__all__: list[str] = []
