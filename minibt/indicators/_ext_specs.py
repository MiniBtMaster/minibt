# -*- coding: utf-8 -*-
"""第三方指标库调用说明（``kand`` / ``wickra`` / ``vector_ta`` / ``ferro_ta`` /
``tulip_rs``）的**按库懒加载**读取器。

P0 优化（2026-12-24）：以前这 1 MB 的 ``_EXT_SPECS`` 字典以单行字面量写在
``minibt/core.py`` 里，任何 ``from minibt import KLine`` 都要解析它，且
Git diff / IDE / 代码审查都不可读。现在拆成
``minibt/indicators/_ext_specs_data/<lib>.json``，只有真正调用某个第三方库
指标时才加载对应 JSON；``core._EXT_SPECS`` 仍是 dict 兼容接口
（``core._EXT_SPECS['kand']`` / ``set(specs)`` 照旧可用）。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

__all__ = ['EXT_SPEC_LIBS', 'load_ext_specs', 'LazyExtSpecs']

#: 支持懒加载的第三方指标库
EXT_SPEC_LIBS = ('kand', 'wickra', 'vector_ta', 'ferro_ta', 'tulip_rs')

_DATA_DIR = Path(__file__).resolve().with_name('_ext_specs_data')
_CACHE: dict[str, dict] = {}
_LOCK = threading.Lock()


def load_ext_specs(lib: str) -> dict:
    """加载某个第三方库的指标调用说明（带缓存，线程安全）✓"""
    if lib not in EXT_SPEC_LIBS:
        raise KeyError(f'未知的扩展指标库：{lib!r}')
    with _LOCK:
        specs = _CACHE.get(lib)
        if specs is not None:
            return specs
        path = _DATA_DIR / f'{lib}.json'
        specs = json.loads(path.read_text(encoding='utf-8'))
        _CACHE[lib] = specs
        return specs


class LazyExtSpecs(dict):
    """``dict`` 兼容的懒加载容器：``specs[lib]`` 首次访问才读 JSON ✓"""

    def __init__(self, libs=EXT_SPEC_LIBS):
        super().__init__({name: None for name in libs})

    def __getitem__(self, lib):
        value = dict.__getitem__(self, lib)
        if value is None:
            value = load_ext_specs(lib)
            dict.__setitem__(self, lib, value)
        return value

    def get(self, lib, default=None):
        try:
            return self[lib]
        except KeyError:
            return default

    def values(self):
        return [self[lib] for lib in dict.keys(self)]

    def items(self):
        return [(lib, self[lib]) for lib in dict.keys(self)]

    def copy(self):
        return {lib: self[lib] for lib in dict.keys(self)}
