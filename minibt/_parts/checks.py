"""零散的类型判断小工具（从 `minibt.utils` 拆出来的第 3 批附带 ✓）

**叶子模块**：只依赖 pandas / 标准库。

目前只有 `ispandasojb` —— 它被 `_parts/options.py`（`MinibtOptions` 的若干
setter）和 `indicators/*` 用到；`utils` 里保留再导出（同名同对象 ✓）。
"""
from __future__ import annotations

import pandas as pd

__all__ = ['ispandasojb']


def ispandasojb(data, check_iterable=False) -> bool:
    """## 是否为pandas对象

    ### 参数:
        data: 待检查的数据对象
        check_iterable: 是否检查可迭代对象（list/tuple）中的所有元素是否都是pandas对象，默认False

    ### 返回:
        bool: 检查结果
    """
    if check_iterable and isinstance(data, (list, tuple)):
        return all([isinstance(d, (pd.DataFrame, pd.Series)) for d in data])  # noqa
    return isinstance(data, (pd.DataFrame, pd.Series))
