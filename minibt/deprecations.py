# -*- coding: utf-8 -*-
"""P4: 2.0 前弃用登记表与统一 DeprecationWarning 入口（不改变默认行为）。"""
from __future__ import annotations

import os
import warnings

__all__ = ['DEPRECATIONS', 'deprecation_registry', 'warn_deprecated']

DEPRECATIONS: dict[str, dict[str, str]] = {
    'desk.app._write_export_binary': {
        'since': '2.0', 'remove_in': '2.1',
        'replacement': 'minibt.desk.app_helpers._write_export_binary_impl',
    },
    'desk.app.imported_indicator_entries': {
        'since': '2.0', 'remove_in': '2.1',
        'replacement': 'minibt.desk.app_helpers.imported_indicator_entries_impl',
    },
    'desk.app.strategy_choices': {
        'since': '2.0', 'remove_in': '2.1',
        'replacement': 'minibt.desk.app_helpers.strategy_choices_impl',
    },
    'desk.app._attach_indicator_params': {
        'since': '2.0', 'remove_in': '2.1',
        'replacement': 'minibt.desk.app_helpers._attach_indicator_params_impl',
    },
    'desk.app._tk_choose_directory': {
        'since': '2.0', 'remove_in': '2.1',
        'replacement': 'minibt.desk.app_helpers._tk_choose_directory_impl',
    },
}


def deprecation_registry() -> dict[str, dict[str, str]]:
    return {key: dict(value) for key, value in DEPRECATIONS.items()}


def _warnings_enabled() -> bool:
    flag = os.environ.get('MINIBT_DEPRECATION_WARNINGS')
    if flag is None:
        return False
    return str(flag).strip().lower() in ('1', 'true', 'yes', 'on')


def warn_deprecated(name: str, *, stacklevel: int = 2,
                    only_if_enabled: bool = False) -> None:
    if only_if_enabled and not _warnings_enabled():
        return
    info = DEPRECATIONS.get(str(name))
    if info is None:
        return
    warnings.warn(
        f'{name} 将在 {info["remove_in"]} 移除；请改用 '
        f'{info["replacement"]}（since {info["since"]}）',
        DeprecationWarning, stacklevel=stacklevel)
