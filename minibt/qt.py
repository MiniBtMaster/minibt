"""Qt 绑定兼容层：**PyQt6 优先，缺失时自动用 PySide6**（LGPL）✓

为什么要这一层
------
minibt 的桌面代码（desk / miniqt / strategy 窗口）到处是

    from PyQt6.QtCore import QTimer, pyqtSignal

这在"自己用"的时候没问题，但**分发**有两个坑：

1. **许可证**：PyQt6 是 GPL 或商业双许可。闭源发行要么买 PyQt 商业授权，
   要么换 **PySide6（LGPL，动态链接即可闭源）**；
2. **体积**：闭源发行只该带一套 Qt（PySide6 的 `Qt6WebEngineCore.dll` 也是
   200 MB），带两套直接 +550 MB ✗。

所以打包版**只装 PySide6**，而源码里那 40 多处 `import PyQt6` 一行都不用改：
`ensure()` 会在 `sys.modules` 里装一层 **PyQt6 → PySide6 的映射**，
`from PyQt6.QtCore import pyqtSignal` 拿到的就是 PySide6 的 `Signal` ✓

    # 必须在**任何** PyQt6 导入之前（desk / strategy 窗口都在模块顶部调它）
    from minibt.qt import ensure
    ensure()

选择顺序（`MINIBT_QT_BINDING` 可强制）
------
1. 显式参数 / 环境变量（`pyqt6` 或 `pyside6`）；
2. 进程里**已经导入**的那个绑定（不能混用两套 Qt6 DLL ✗）；
3. `PyQt6` → `PySide6`（保持既有行为，PyQt6 优先 ✓）；
4. 都没有 → `None`（调用方自己给"装 GUI 依赖"的提示）。

和 pylightcharts 的关系
------
pylightcharts 自己有绑定选择（`$PYLIGHTCHARTS_QT`）。这里会把它**对齐**成同一个
绑定 —— 混用会让 Chromium / QtSvg 的 DLL 冲突（`ImportError: DLL load failed`）✓
"""
from __future__ import annotations

import importlib
import importlib.machinery
import importlib.util
import os
import sys
import types
from typing import Any, Optional

__all__ = ['BINDINGS', 'ENV', 'ensure', 'selected', 'is_pyside', 'modules',
           'prepare', 'install_pyside6_shim', 'reset']

#: 支持的绑定（按**优先级**排：PyQt6 优先 = 保持既有行为 ✓）
BINDINGS = ('PyQt6', 'PySide6')

#: 强制指定绑定的环境变量（`pyqt6` / `pyside6`；大小写随意）
ENV = 'MINIBT_QT_BINDING'

#: PyQt6 有、PySide6 没有的名字 → 映射到 PySide6 的等价物 ✓
_ALIASES = {
    'pyqtSignal': 'Signal',
    'pyqtSlot': 'Slot',
    'pyqtProperty': 'Property',
    'pyqtEnum': 'Enum',
}

#: PyQt6 的子模块 → PySide6 的对应模块（按需惰性导入 ✓）
_SUBMODULES = {
    'QtCore': 'QtCore',
    'QtGui': 'QtGui',
    'QtWidgets': 'QtWidgets',
    'QtNetwork': 'QtNetwork',
    'QtSvg': 'QtSvg',
    'QtPrintSupport': 'QtPrintSupport',
    'QtOpenGL': 'QtOpenGL',
    'QtOpenGLWidgets': 'QtOpenGLWidgets',
    'QtQml': 'QtQml',
    'QtQuick': 'QtQuick',
    'QtQuickWidgets': 'QtQuickWidgets',
    'QtWebChannel': 'QtWebChannel',
    'QtWebEngineCore': 'QtWebEngineCore',
    'QtWebEngineWidgets': 'QtWebEngineWidgets',
    'QtWebEngineQuick': 'QtWebEngineQuick',
}

_STATE: dict[str, Any] = {'binding': None, 'shim': False}


class _ShimModule(types.ModuleType):
    """把一个 PySide6 模块**伪装**成同名的 PyQt6 模块（惰性 ✓）"""

    def __init__(self, name: str, source: str,
                 aliases: Optional[dict[str, str]] = None,
                 path: Optional[list[str]] = None):
        super().__init__(name)
        self.__dict__['_shim_source'] = source
        self.__dict__['_shim_aliases'] = dict(aliases or {})
        self.__dict__['__spec__'] = importlib.machinery.ModuleSpec(name, None)
        if path is not None:
            self.__dict__['__path__'] = path
        self.__doc__ = f'PySide6 兼容层 → {source}（由 minibt.qt 生成）'

    # ---- 惰性转发
    def _source(self):
        return importlib.import_module(self.__dict__['_shim_source'])

    def __getattr__(self, item: str):
        aliases = self.__dict__['_shim_aliases']
        if item in aliases:
            return getattr(self._source(), aliases[item])
        try:
            return getattr(self._source(), item)
        except AttributeError:
            raise AttributeError(
                f'{self.__name__} 没有 {item!r}'
                f'（PySide6 里也没有；见 minibt.qt 的说明）') from None

    def __dir__(self):
        try:
            source = dir(self._source())
        except ImportError:
            source = []
        return sorted(set(source) | set(self.__dict__['_shim_aliases'])
                      | set(self.__dict__))


def _available(name: str) -> bool:
    if name in sys.modules:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):       # 坏安装 / 名字冲突
        return False


def _normalize(text: str) -> str:
    value = str(text or '').strip().lower().replace('-', '').replace('_', '')
    for name in BINDINGS:
        if value == name.lower():
            return name
    if value in ('pyside', 'pyside6'):
        return 'PySide6'
    if value in ('pyqt', 'pyqt6'):
        return 'PyQt6'
    return ''


def selected(force: Optional[str] = None) -> Optional[str]:
    """当前会用的绑定（`'PyQt6'` / `'PySide6'` / `None`）✓

    不导入 Qt（只 `find_spec` 探测），可以先调它做能力判断。
    """
    if force:
        name = _normalize(force)
        if not name:
            raise ValueError(f'未知的 Qt 绑定 {force!r}；可用：{", ".join(BINDINGS)}')
        return name
    wanted = _normalize(os.environ.get(ENV, ''))
    if wanted:
        return wanted
    # ★ 进程里已经导入的那个绑定最优先（两套 Qt6 不能共存 ✗）
    for name in BINDINGS:
        if name in sys.modules and not getattr(sys.modules[name],
                                              '_shim_source', None):
            return name
    for name in BINDINGS:
        if _available(name):
            return name
    return None


def is_pyside() -> bool:
    return (_STATE.get('binding') or selected()) == 'PySide6'


def _sip_shim() -> types.ModuleType:
    """`from PyQt6 import sip` → 用 `shiboken6` 顶上（很少用到，但要有 ✓）"""
    module = types.ModuleType('PyQt6.sip')
    module.__spec__ = importlib.machinery.ModuleSpec('PyQt6.sip', None)

    def _shiboken():
        return importlib.import_module('shiboken6')

    module.delete = lambda obj: _shiboken().delete(obj)
    module.isdeleted = lambda obj: not _shiboken().isValid(obj)
    module.isvalid = lambda obj: _shiboken().isValid(obj)
    module.ispyqt = False
    module.SIP_VERSION_STR = '6.0'
    return module


def install_pyside6_shim() -> str:
    """在 `sys.modules` 里把 `PyQt6*` 映射到 `PySide6*`（幂等 ✓）

    * 已经装过 → 直接返回；
    * 进程里**已经导入了真的 PyQt6** → 抛 `RuntimeError`
      （两套 Qt6 DLL 混用会 crash，必须在程序最开始就选绑定）。
    """
    if _STATE.get('shim'):
        return 'PySide6'
    existing = sys.modules.get('PyQt6')
    if existing is not None and not getattr(existing, '_shim_source', None):
        raise RuntimeError(
            '进程里已经导入了真的 PyQt6，无法切换到 PySide6'
            f'（两套 Qt6 不能共存）。请在程序最开始设置 {ENV}=PySide6，'
            '或删掉 `import PyQt6` 那几行 ✓')

    parent = _ShimModule('PyQt6', 'PySide6', path=[])
    sys.modules['PyQt6'] = parent
    for pyqt_name, pyside_name in _SUBMODULES.items():
        child = _ShimModule(f'PyQt6.{pyqt_name}', f'PySide6.{pyside_name}',
                            _ALIASES)
        sys.modules[f'PyQt6.{pyqt_name}'] = child
        setattr(parent, pyqt_name, child)
    sip_module = _sip_shim()
    sys.modules['PyQt6.sip'] = sip_module
    setattr(parent, 'sip', sip_module)
    _STATE['shim'] = True
    return 'PySide6'


def ensure(force: Optional[str] = None) -> Optional[str]:
    """选定绑定 + 装兼容层 + 对齐 pylightcharts（**幂等**，可到处调 ✓）"""
    name = selected(force)
    if name is None:
        return None
    _STATE['binding'] = name
    # ★ pylightcharts 必须用**同一个**绑定（混用 = DLL 冲突 ✗）
    current = os.environ.get('PYLIGHTCHARTS_QT', '')
    if _normalize(current) != name:
        os.environ['PYLIGHTCHARTS_QT'] = name
    if name == 'PySide6':
        install_pyside6_shim()
    return name


def modules() -> dict[str, Any]:
    """`{'QtCore': module, 'QtGui': …, 'QtWidgets': …}`（按选定绑定 ✓）

    新代码建议直接用这个，不必再 `import PyQt6.*`：既不依赖兼容层，
    也让"要换绑定时只改一处"成立。
    """
    name = ensure()
    if name is None:
        raise ImportError(
            '没有可用的 Qt 绑定：`pip install PyQt6`（GPL）或 '
            '`pip install PySide6`（LGPL）✓')
    out: dict[str, Any] = {}
    for key in ('QtCore', 'QtGui', 'QtWidgets', 'QtNetwork', 'QtSvg',
                'QtWebChannel', 'QtWebEngineCore', 'QtWebEngineWidgets'):
        try:
            out[key] = importlib.import_module(f'{name}.{key}')
        except ImportError:
            continue
    return out


def prepare(binding: Optional[str] = None, webengine: bool = True
            ) -> Optional[str]:
    """选定绑定 + 提前导入 QtWebEngineWidgets（Qt 要求早于 QApplication ✓）

    替代原来到处写的硬编码 `prepare_qt(...)`。返回**绑定名**
    （`'PyQt6'` / `'PySide6'` / `None`），调用方按需自己再 import 控件。
    """
    name = ensure(binding)
    if name is None:
        return None
    try:
        from pylightcharts.qt import prepare_qt        # noqa: PLC0415
    except ImportError:                                # pylightcharts 不在（极少数场景）
        if webengine:
            importlib.import_module(f'{name}.QtWebEngineWidgets')
        return name
    prepare_qt(name)                    # 副作用：导入 QtWebEngineWidgets ✓
    return name


def reset() -> None:
    """清掉状态（**只给测试用**）✓"""
    _STATE['binding'] = None
    if _STATE.get('shim'):
        for key in [key for key in sys.modules if key == 'PyQt6'
                    or key.startswith('PyQt6.')]:
            if getattr(sys.modules[key], '_shim_source', None):
                sys.modules.pop(key, None)
    _STATE['shim'] = False
