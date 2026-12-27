# coding: utf-8
"""数据源 / 券商适配器最小模板与校验（G4 / G13 基础设施）。

提供一个可复制的 spec 形态与静态校验器（不联网、不加载外部代码）；
新适配器按这个结构声明市场 / 时区 / 货币 / 能力，并可通过
`register_adapter_sessions` 把 session_overrides 注册到 market_sessions。
"""
from __future__ import annotations

import copy
from typing import Any

from . import currency as _currency
from . import market_sessions as _sessions

ADAPTER_KINDS = ('feed', 'broker', 'data')
ADAPTER_CAPABILITIES = (
    'quote', 'kline', 'history', 'trade', 'account', 'events',
)
_NAME_RE = __import__('re').compile(r'^[a-z][a-z0-9_]{1,39}$')


def adapter_spec_template() -> dict[str, Any]:
    """最小模板（复制后改 id / markets / timezone / currency 即可）✓"""
    return {
        'id': 'example_feed',
        'name': 'Example Feed',
        'kind': 'feed',
        'markets': ['cn_futures'],
        'timezone': 'Asia/Shanghai',
        'currency': 'CNY',
        'capabilities': ['quote', 'kline', 'history'],
        'session_overrides': {},
        'description': 'Minimal adapter template (offline, no credentials).',
        'env': ['EXAMPLE_API_KEY'],
        'read_only': True,
    }


def validate_adapter_spec(spec: Any) -> dict[str, Any]:
    """校验适配器 spec；返回 {ok, errors, normalized} ✓"""
    errors: list[str] = []
    if not isinstance(spec, dict):
        return {'ok': False, 'errors': ['spec 必须是 dict'], 'normalized': None}
    out: dict[str, Any] = {}
    ident = str(spec.get('id') or '').strip()
    if not _NAME_RE.match(ident):
        errors.append('id 必须为 2..40 位小写字母/数字/下划线，且以字母开头')
    else:
        out['id'] = ident
    out['name'] = str(spec.get('name') or ident or '').strip()
    kind = str(spec.get('kind') or '').strip().lower()
    if kind not in ADAPTER_KINDS:
        errors.append(f'kind 必须是 {"/".join(ADAPTER_KINDS)} 之一')
    else:
        out['kind'] = kind
    markets = spec.get('markets')
    if not isinstance(markets, (list, tuple)) or not markets:
        errors.append('markets 必须是非空列表')
        clean_markets: list[str] = []
    else:
        clean_markets = []
        for item in markets:
            name = str(item or '').strip().lower()
            if not name:
                errors.append('markets 不能包含空项')
                continue
            clean_markets.append(name)
        if not clean_markets:
            errors.append('markets 必须是非空列表')
    out['markets'] = clean_markets
    tz = str(spec.get('timezone') or '').strip()
    if not tz:
        errors.append('timezone 不能为空')
    elif _sessions._tz_named(tz) is None:
        errors.append(f'未知时区：{tz}')
    else:
        out['timezone'] = tz
    code = str(spec.get('currency') or '').strip().upper()
    if not code or len(code) > 8:
        errors.append('currency 必须是非空货币代码（如 CNY / USD）')
    else:
        out['currency'] = code
    caps = spec.get('capabilities')
    if not isinstance(caps, (list, tuple)) or not caps:
        errors.append('capabilities 必须是非空列表')
        clean_caps: list[str] = []
    else:
        clean_caps = []
        for item in caps:
            cap = str(item or '').strip().lower()
            if cap not in ADAPTER_CAPABILITIES:
                errors.append(f'未知能力：{cap}（可选：{", ".join(ADAPTER_CAPABILITIES)}）')
                continue
            if cap not in clean_caps:
                clean_caps.append(cap)
        if not clean_caps:
            errors.append('capabilities 必须是非空列表')
    out['capabilities'] = clean_caps
    overrides = spec.get('session_overrides')
    normalized_overrides: dict[str, dict[str, Any]] = {}
    if overrides is not None:
        if not isinstance(overrides, dict):
            errors.append('session_overrides 必须是 dict')
        else:
            for key, config in overrides.items():
                if not isinstance(config, dict):
                    errors.append(f'session_overrides[{key}] 必须是 dict')
                    continue
                try:
                    # dry-run validation using a temporary key then remove
                    probe = f'__probe__.{key}'
                    normalized = _sessions.register_session_override(
                        probe, config)
                    _sessions.clear_session_overrides(probe)
                    normalized_overrides[str(key)] = normalized
                except ValueError as error:
                    errors.append(f'session_overrides[{key}]: {error}')
    out['session_overrides'] = normalized_overrides
    out['description'] = str(spec.get('description') or '')
    out['env'] = [str(item) for item in (spec.get('env') or [])
                  if str(item).strip()]
    out['read_only'] = spec.get('read_only') is not False
    return {'ok': not errors, 'errors': errors, 'normalized': out}


def register_adapter_sessions(spec: Any) -> dict[str, Any]:
    """校验并注册适配器声明的 session_overrides ✓"""
    result = validate_adapter_spec(spec)
    if not result['ok']:
        return result
    for key, config in (result['normalized'] or {}).get(
            'session_overrides', {}).items():
        _sessions.register_session_override(key, config)
    return result


# Re-export currency helper for convenience in templates / tests
format_money = _currency.format_money
