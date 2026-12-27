# coding: utf-8
"""首次进入 3 步任务卡的后端辅助（G1）。

前端 `OnboardingCard` 自行负责显示 / localStorage / 交互；后端只提供：
* `onboarding` 设置项白名单（见 `user_prefs.SETTING_KEYS`）；
* 示例数据名、示例策略文件路径、GitHub 地址（`info_payload()` 推给前端）；
* 状态解析（测试 / 兼容）。
"""
from __future__ import annotations

import os
from typing import Any

SAMPLE_DATA = 'sample_btc_daily'
SAMPLE_STRATEGY = 'onboarding_sample.py'
GITHUB_URL = 'https://github.com/MiniBtMaster/minibt'


def sample_strategy_path() -> str:
    """包内示例策略的绝对路径（不存在返回空串 ✓）"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, 'data', SAMPLE_STRATEGY)
    return path if os.path.isfile(path) else ''


def info_payload() -> dict[str, Any]:
    """启动时推给前端的引导信息补丁 ✓"""
    return {
        'type': 'onboarding_info',
        'sample_data': SAMPLE_DATA,
        'sample_strategy': sample_strategy_path(),
        'github_url': GITHUB_URL,
    }


def state_from_settings(values: Any) -> dict[str, Any] | None:
    """从 settings 中取 onboarding 状态（非字典忽略 ✓）"""
    if not isinstance(values, dict):
        return None
    raw = values.get('onboarding')
    return raw if isinstance(raw, dict) else None
