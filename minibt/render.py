"""渲染器注册表：**让底座模块不必 import 上层**（依赖倒置）✓

问题
----
`minibt/utils.py` 里的 `Base.BtPlot()` 要给 `IndSeries.btplot()` / 老代码提供
"画图入口"，原来直接 `from .btplot import btplot` —— 于是**底座依赖上层**，
`utils` 被动背上 bokeh（3 万行 btplot + bokeh 全家桶）的边 ✗

做法
----
上层（`btplot.py`）在**自己导入时**把自己注册进来：

```python
# minibt/btplot.py 末尾
from .render import register
register('btplot', btplot)
```

底座只问注册表（本模块是**叶子**，不 import 任何 minibt 子模块）：

```python
from .render import get
fn = get('btplot')
```

好处
----
* 静态依赖方向正确：`btplot → render ← utils`（`render` 谁都不依赖）；
* 换渲染后端（bokeh / matplotlib / 自定义）只需注册一个新名字，底座一行不改；
* 单测里可以 `register('btplot', fake)` **注入假渲染器**，不用真起 bokeh ✓

兼容
----
* `get()` 拿不到时返回 `None`（调用方决定报错方式）；
* `Base.BtPlot()` 在注册表为空时会尝试 `importlib.import_module('minibt.btplot')`
  （**字符串**导入，不产生静态依赖）→ 老代码行为不变 ✓
"""
from __future__ import annotations

from typing import Any, Callable, Optional

__all__ = ['register', 'unregister', 'get', 'available', 'clear']

#: 名称 → 渲染函数（`btplot` / 以后可能的 `matplotlib` 等 ✓）
_REGISTRY: dict[str, Callable[..., Any]] = {}


def register(name: str, renderer: Callable[..., Any]) -> Callable[..., Any]:
    """注册一个渲染函数（同名覆盖 → 方便测试注入 ✓）"""
    key = str(name or '').strip()
    if not key:
        raise ValueError('渲染器名字不能为空')
    if not callable(renderer):
        raise TypeError(f'{key} 必须是可调用对象')
    _REGISTRY[key] = renderer
    return renderer


def unregister(name: str) -> bool:
    """注销（返回是否真的删掉了 ✓）"""
    return _REGISTRY.pop(str(name or '').strip(), None) is not None


def get(name: str = 'btplot') -> Optional[Callable[..., Any]]:
    """取渲染函数；没注册 → `None`（不抛异常，方便调用方给自定义提示）✓"""
    return _REGISTRY.get(str(name or '').strip())


def available() -> list[str]:
    """已注册的名字（调试 / 文档用 ✓）"""
    return sorted(_REGISTRY)


def clear() -> None:
    """清空（**只给测试用**）✓"""
    _REGISTRY.clear()
