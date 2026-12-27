"""功能包（packs）检测：**缺什么、怎么装**

桌面安装包把依赖分成了三档（见 `desk_installer/profiles.py`）：

| 包 | 内容 | 下载 |
|---|---|---|
| 核心（core） | 看图 / 行情 / 交易 / 内置指标 | ~260 MB |
| 统计包（stats） | 统计报告 / 因子分析 / 参数优化 / 机器学习指标 | ~110 MB |
| 强化学习（rl） | torch 训练 | ~120 MB |

用户在"精简安装"下点了「统计报告」，PyPI 安装会报 `ModuleNotFoundError：
No module named 'quantstats'` —— 这句话对最终用户毫无意义 ✗。这里把
"哪个功能缺哪个包、大概多大、去哪儿装"变成一句能照做的话：

    >>> from minibt.packs import require
    >>> require('quantstats', feature='统计报告')
    MissingPackError: 「统计报告」需要**统计包**（约 110 MB）……

检测用 `importlib.util.find_spec`（**不真导入**，所以不会拖慢启动 ✓），
结果缓存；装完包后调 `refresh()` 即可（或重启进程）。
"""
from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Iterable

__all__ = ['PACKS', 'MissingPackError', 'available', 'pack_of', 'missing',
           'require', 'status', 'refresh', 'hint']


@dataclass(frozen=True)
class Pack:
    """一个可独立安装的功能包 ✓"""

    name: str
    label: str
    modules: tuple[str, ...]
    download_mb: int
    #: 终端里怎么装（安装器用户走图形界面，命令行用户照这个抄 ✓）
    pip: str = ''
    note: str = ''


PACKS: dict[str, Pack] = {
    'core': Pack(
        name='core', label='核心', modules=(), download_mb=260,
        note='看图 / 行情 / 交易 / 内置指标（安装包默认就装它 ✓）'),
    'stats': Pack(
        name='stats', label='统计包', download_mb=110,
        modules=('quantstats', 'plotly', 'bokeh', 'holoviews', 'panel',
                 'statsmodels', 'matplotlib', 'sklearn', 'optuna', 'deap',
                 'arch', 'pykalman', 'seaborn'),
        pip='pip install quantstats plotly bokeh holoviews statsmodels '
            'matplotlib scikit-learn optuna',
        note='统计报告 / 因子分析 / 参数优化 / 机器学习指标'),
    'rl': Pack(
        name='rl', label='强化学习包', download_mb=120,
        modules=('torch', 'gymnasium', 'torchcontrib'),
        pip='pip install torch gymnasium',
        note='强化学习智能体训练（CPU 版 torch）'),
    # ★ v1.3.10：真终端（PTY）—— 装了它，编辑器里的终端就是**真的**
    #   PowerShell / CMD（xterm.js 渲染：Tab 补全 / 颜色 / vim / top / TUI）
    #   没装 → 自动退回「管道 + 行输入」的兼容模式 ✓
    'terminal': Pack(
        name='terminal', label='真终端', download_mb=2,
        modules=('winpty',),
        pip='pip install pywinpty',
        note='终端用真 PTY（xterm.js）：Tab 补全 / 颜色 / vim 等 TUI'),
}

#: 模块名 → 包名（含 PyPI 名和 import 名不一致的几种 ✓）
MODULE_PACK: dict[str, str] = {}
for _pack in PACKS.values():
    for _module in _pack.modules:
        MODULE_PACK[_module] = _pack.name
MODULE_PACK.update({
    'sklearn': 'stats', 'skimage': 'stats',
    'matplotlib': 'stats', 'mpl_toolkits': 'stats',
    'statsmodels': 'stats', 'quantstats': 'stats', 'plotly': 'stats',
    'bokeh': 'stats', 'holoviews': 'stats', 'panel': 'stats',
    'optuna': 'stats', 'deap': 'stats', 'arch': 'stats',
    'pykalman': 'stats', 'seaborn': 'stats',
    'torch': 'rl', 'gymnasium': 'rl', 'gym': 'rl', 'torchcontrib': 'rl',
    'winpty': 'terminal', 'pywinpty': 'terminal',
})

#: `find_spec` 结果缓存（`refresh()` 清空 ✓）
_CACHE: dict[str, bool] = {}


class MissingPackError(ImportError):
    """缺功能包 → 带**可执行**的安装提示 ✓"""

    def __init__(self, pack: str, feature: str = '', modules: Iterable[str] = ()):
        self.pack = pack
        self.feature = feature
        self.modules = tuple(modules)
        info = PACKS.get(pack) or Pack(name=pack, label=pack, modules=(),
                                       download_mb=0)
        self.info = info
        text = (f'「{feature}」需要**{info.label}**'
                f'（约 {info.download_mb} MB）' if feature
                else f'这个功能需要**{info.label}**（约 {info.download_mb} MB）')
        text += f'：{info.note}。' if info.note else '。'
        text += '请用 **MiniBt 安装器**勾选它'
        if info.pip:
            text += f'；源码环境可以：`{info.pip}`'
        super().__init__(text)

    def to_dict(self) -> dict:
        return {'pack': self.pack, 'feature': self.feature,
                'label': self.info.label, 'downloadMB': self.info.download_mb,
                'modules': list(self.modules), 'message': str(self),
                'pip': self.info.pip}

    #: 桌面提示里最多露出多少字（toast 不要太长 ✓）
    def toast(self) -> str:
        head = f'「{self.feature}」需要{self.info.label}' if self.feature \
            else f'这个功能需要{self.info.label}'
        return f'{head}（约 {self.info.download_mb} MB）→ 用 MiniBt 安装器勾选它'


def _has(module: str) -> bool:
    if module in _CACHE:
        return _CACHE[module]
    try:
        found = importlib.util.find_spec(module) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        found = False
    _CACHE[module] = found
    return found


def refresh() -> None:
    """清空缓存（刚装完包 / 测试用 ✓）"""
    _CACHE.clear()


def pack_of(module: str) -> str:
    """模块属于哪个包（未知 → `''`，当作核心 ✓）"""
    return MODULE_PACK.get(str(module or '').split('.')[0], '')


def available() -> dict[str, bool]:
    """每个包是否**全套**可用（`{'core': True, 'stats': False, 'rl': False}` ✓）"""
    out: dict[str, bool] = {}
    for name, pack in PACKS.items():
        out[name] = all(_has(module) for module in pack.modules) if pack.modules \
            else True
    return out


def missing(pack: str) -> list[str]:
    """这个包里缺哪些模块（空 = 装全了 ✓）"""
    info = PACKS.get(pack)
    if info is None:
        return []
    return [module for module in info.modules if not _has(module)]


def missing_packs() -> list[str]:
    """当前缺哪些包（`['stats', 'rl']`）✓"""
    return [name for name, ok in available().items() if not ok]


def hint(pack: str, feature: str = '') -> str:
    """这个包要怎么装（人话 ✓）"""
    info = PACKS.get(pack)
    if info is None:
        return f'缺少依赖包 {pack}'
    text = (f'安装 **{info.label}**（约 {info.download_mb} MB，含 {info.note}）：'
            '用 MiniBt 安装器勾选它 ✓')
    if info.pip:
        text += f'；源码环境：`{info.pip}`'
    if feature:
        text = f'「{feature}」' + text
    return text


def require(*modules: str, feature: str = '') -> None:
    """确保这些模块在（缺 → 抛 `MissingPackError` ✓）

    用法（在惰性 import 前面加一行，用户看到的是人话）：

        from ..packs import require
        require('quantstats', feature='统计报告')
        import quantstats as qs
    """
    absent = [module for module in modules if not _has(module)]
    if not absent:
        return
    packs = {pack_of(module) for module in absent} - {''}
    pack = sorted(packs)[0] if packs else 'stats'
    raise MissingPackError(pack, feature=feature, modules=absent)


def status() -> dict:
    """给 `desk_status` / 设置页用的一览 ✓"""
    return {
        'available': available(),
        'missing': missing_packs(),
        'packs': {name: {'label': pack.label,
                         'downloadMB': pack.download_mb,
                         'note': pack.note,
                         'missing': missing(name)}
                  for name, pack in PACKS.items()},
    }
