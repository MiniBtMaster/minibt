"""CTP 行情源（国内期货柜台，只读行情）。

* :mod:`minibt.desk.ctp.client` —— 行情客户端（`openctp-ctp` / `vnpy_ctp`）
* :mod:`minibt.desk.ctp.feed` —— :class:`CtpFeed`（`BaseFeed` 子类）

行情优先级：同属 ``futures`` 通道，由 `Desk.feeds` 的顺序决定，
**默认天勤在前**（用户要求）✓
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _runtime_dir() -> Path | None:
    """XTP 专用包副本目录（默认仓库根目录 ``.xtp_runtime``）✓"""
    raw = str(os.environ.get('MINIBT_DESK_XTP_RUNTIME_DIR') or '').strip()
    if raw:
        path = Path(raw).expanduser()
    else:
        path = Path(__file__).resolve().parents[3] / '.xtp_runtime'
    return path if (path / 'openctp_ctp').is_dir() else None


def runtime_mode() -> str:
    """当前进程的 CTP 动态库模式：``xtp`` / ``ctp`` ✓

    XTP 与标准 CTP 共用同一个 ``openctp-ctp`` 包，DLL 不能在一份进程里
    同时加载；启动时由 ``MINIBT_DESK_CTP_RUNTIME=xtp`` 选择包副本。
    """
    if str(os.environ.get('MINIBT_DESK_CTP_RUNTIME') or '').lower() == 'xtp':
        return 'xtp'
    try:
        import openctp_ctp
        if '.xtp_runtime' in str(openctp_ctp.__file__):
            return 'xtp'
    except Exception:                                        # noqa: BLE001
        ...
    return 'ctp'


# ★ 必须在 import openctp_ctp 之前把包副本放到 sys.path 最前面
if str(os.environ.get('MINIBT_DESK_CTP_RUNTIME') or '').lower() == 'xtp':
    _dir = _runtime_dir()
    if _dir is not None and str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))

from .client import CtpError, CtpMdClient, default_flow_dir, load_api
from .feed import CtpFeed
from .trader import CtpTraderClient

__all__ = [
    'CtpError',
    'CtpFeed',
    'CtpMdClient',
    'CtpTraderClient',
    'default_flow_dir',
    'load_api',
    'runtime_mode',
]
