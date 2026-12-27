"""路径工具：`BASE_DIR` / `user_dir()`（从 `minibt.utils` 拆出来的第一批 ✓）

**叶子模块**：只依赖标准库，不 import 任何 minibt 子模块 →
`utils → 本模块` 是向下依赖，方向正确 ✓
"""
from __future__ import annotations

import os
from pathlib import Path

__all__ = ['BASE_DIR', 'user_dir', 'ensure_user_dir']

#: minibt 包目录（`.../site-packages/minibt` 或仓库里的 `minibt/`）
#:
#: 计算方式与原来 `utils.py` 里完全一致（`minibt/utils.py` 的父目录 =
#: `minibt/_parts/paths.py` 的上两级）→ 值不变 ✓
BASE_DIR: str = str(Path(__file__).resolve().parents[1])

#: 默认用户目录名（`~/.minibt`）
USER_DIR_NAME = '.minibt'


def user_dir() -> str:
    """## 用户数据目录（与 setting.json 同目录）

    日志 / 优化参数 / 回测报告 / 回测图表 / 设置 等**运行时可写**的数据都放这里，
    不随包升级被覆盖。默认 `~/.minibt`（Windows 即 `C:/Users/<你>/.minibt`）；
    可用环境变量 `MINIBT_SETTINGS` 覆盖：指向**目录**时直接用它，指向**文件**
    （如 `.../x/setting.json`）时取其父目录。
    """
    env = os.environ.get('MINIBT_SETTINGS')
    if env:
        path = os.path.expanduser(env)
        if path and not os.path.splitext(path)[1]:
            return path
        return os.path.dirname(os.path.abspath(path))
    return os.path.join(os.path.expanduser('~'), USER_DIR_NAME)


def ensure_user_dir(*parts) -> str:
    """返回 `user_dir()/parts...` 并确保目录存在（不存在则创建）。

    例子：`ensure_user_dir('logs')` → `~/.minibt/logs`。
    """
    path = os.path.join(user_dir(), *parts)
    os.makedirs(path, exist_ok=True)
    return path
