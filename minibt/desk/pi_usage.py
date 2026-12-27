"""PI 用量 / 预算统计（Wave 4 / D2）✓

* 每次模型调用成功后记录：时间 / 会话 / run / 轮次 / 模型 / token / 估算费用；
* 按今日 / 本月 / 全部 / 会话 / run 汇总，并按模型、会话、run、日期分组；
* 月度预算（费用 USD / token）存在 `user_prefs.settings()`；
* 预算超限时返回明确原因，AgentRun 在发请求前拦截（不产生新的付费调用）✓

存储位置：`%MINIBT_DESK_PI_USAGE%`，否则 `~/.minibt/ai/usage.json`。
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from typing import Any

_LOCK = threading.RLock()
MAX_RECORDS = 5000
COST_SETTING = 'pi_budget_monthly_cost'
TOKEN_SETTING = 'pi_budget_monthly_tokens'


def usage_file() -> str:
    env = str(os.environ.get('MINIBT_DESK_PI_USAGE') or '').strip()
    if env:
        return os.path.abspath(env)
    prefs = str(os.environ.get('MINIBT_DESK_PREFS') or '').strip()
    if prefs:
        return os.path.join(os.path.dirname(os.path.abspath(prefs)),
                            'pi_usage.json')
    return os.path.join(os.path.expanduser('~'), '.minibt', 'ai', 'usage.json')


def _read() -> dict[str, Any]:
    try:
        with open(usage_file(), encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {'version': 1, 'records': []}
    if not isinstance(data, dict):
        return {'version': 1, 'records': []}
    rows = data.get('records')
    if not isinstance(rows, list):
        rows = []
    return {'version': 1, 'records': [row for row in rows
                                      if isinstance(row, dict)]}


def _write(data: dict[str, Any]) -> bool:
    target = usage_file()
    folder = os.path.dirname(target)
    try:
        with _LOCK:
            if folder:
                os.makedirs(folder, exist_ok=True)
            tmp = f'{target}.{secrets.token_hex(3)}.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump(data, handle, ensure_ascii=False)
            os.replace(tmp, target)
        return True
    except OSError:
        return False


def _number(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _int(value: Any) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def record_usage(*, session_id: str = '', run_id: str = '', turn: Any = None,
                 model: str = '', provider: str = '',
                 usage: dict[str, Any] | None = None,
                 config: dict[str, Any] | None = None) -> dict[str, Any]:
    """记录一次模型调用的用量（同时返回这条记录）✓"""
    data = dict(usage or {})
    config = dict(config or {})
    prompt = _int(data.get('prompt'))
    completion = _int(data.get('completion'))
    cached = _int(data.get('cached'))
    total = _int(data.get('total')) or prompt + completion
    cost = _number(data.get('cost'))
    record = {
        'ts': time.time(),
        'session': str(session_id or ''),
        'run': str(run_id or ''),
        'turn': (int(turn) if turn is not None else None),
        'model': str(model or config.get('model') or ''),
        'provider': str(provider or config.get('provider') or ''),
        'prompt': prompt,
        'completion': completion,
        'cached': cached,
        'total': total,
        'cost': round(cost, 8),
        'price_in': _number(config.get('price_in')),
        'price_out': _number(config.get('price_out')),
    }
    with _LOCK:
        book = _read()
        rows = list(book.get('records') or [])
        rows.append(record)
        if len(rows) > MAX_RECORDS:
            rows = rows[-MAX_RECORDS:]
        book['records'] = rows
        _write(book)
    return record


def _totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        'calls': len(rows),
        'prompt': sum(_int(row.get('prompt')) for row in rows),
        'completion': sum(_int(row.get('completion')) for row in rows),
        'cached': sum(_int(row.get('cached')) for row in rows),
        'total': sum(_int(row.get('total')) for row in rows),
        'cost': round(sum(_number(row.get('cost')) for row in rows), 8),
    }


def _period_filter(rows: list[dict[str, Any]],
                   period: str) -> list[dict[str, Any]]:
    key = str(period or 'month').strip().lower()
    now = time.localtime()
    if key in ('all', 'total'):
        return rows
    if key in ('today', 'day'):
        start = time.mktime((now.tm_year, now.tm_mon, now.tm_mday,
                             0, 0, 0, 0, 0, -1))
        return [row for row in rows if _number(row.get('ts')) >= start]
    if key in ('7d', 'week'):
        start = time.time() - 7 * 86400
        return [row for row in rows if _number(row.get('ts')) >= start]
    # 默认本月
    start = time.mktime((now.tm_year, now.tm_mon, 1,
                         0, 0, 0, 0, 0, -1))
    return [row for row in rows if _number(row.get('ts')) >= start]


def _group(rows: list[dict[str, Any]],
           key: str) -> dict[str, dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        name = str(row.get(key) or '')
        if not name:
            name = '(未知模型)' if key == 'model' else '(未指定)'
        buckets.setdefault(name, []).append(row)
    ordered = sorted(buckets.items(),
                     key=lambda pair: -_totals(pair[1])['cost'])
    return {name: _totals(items) for name, items in ordered}


def _group_day(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        stamp = _number(row.get('ts'))
        day = time.strftime('%Y-%m-%d', time.localtime(stamp)) if stamp else ''
        buckets.setdefault(day or '(未知)', []).append(row)
    ordered = sorted(buckets.items(), reverse=True)
    return {name: _totals(items) for name, items in ordered}


def _budget_settings() -> tuple[float, int]:
    try:
        from . import user_prefs
        values = user_prefs.settings() or {}
    except Exception:                                            # noqa: BLE001
        values = {}
    cost_limit = max(0.0, _number(values.get(COST_SETTING)))
    token_limit = max(0, _int(values.get(TOKEN_SETTING)))
    return cost_limit, token_limit


def budget_state(rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    all_rows = list(_read().get('records') or []) if rows is None else rows
    month_rows = _period_filter(all_rows, 'month')
    totals = _totals(month_rows)
    cost_limit, token_limit = _budget_settings()
    spent_cost = float(totals['cost'])
    spent_tokens = int(totals['total'])
    reasons: list[str] = []
    if cost_limit > 0 and spent_cost >= cost_limit:
        reasons.append(
            f'本月费用 ${spent_cost:.4f} 已达到预算上限 ${cost_limit:.2f}')
    if token_limit > 0 and spent_tokens >= token_limit:
        reasons.append(
            f'本月 token {spent_tokens} 已达到预算上限 {token_limit}')
    return {
        'cost_limit': cost_limit,
        'token_limit': token_limit,
        'spent_cost': round(spent_cost, 8),
        'spent_tokens': spent_tokens,
        'remaining_cost': (round(max(0.0, cost_limit - spent_cost), 8)
                           if cost_limit > 0 else None),
        'remaining_tokens': (max(0, token_limit - spent_tokens)
                             if token_limit > 0 else None),
        'exceeded': bool(reasons),
        'blocked': bool(reasons),
        'reason': '；'.join(reasons),
        'month_calls': int(totals['calls']),
    }


def check_budget() -> dict[str, Any]:
    """发付费请求前检查月度预算；`blocked=True` 时应拦截 ✓"""
    return budget_state()


def set_budget(*, cost: Any = None, tokens: Any = None) -> dict[str, Any]:
    """保存月度预算到 `user_prefs.settings()`（0 = 不限制）✓"""
    try:
        from . import user_prefs
        updates: dict[str, Any] = {}
        if cost is not None:
            updates[COST_SETTING] = max(0.0, _number(cost))
        if tokens is not None:
            updates[TOKEN_SETTING] = max(0, _int(tokens))
        for key, value in updates.items():
            try:
                user_prefs.set_setting(key, value)
            except Exception:                                    # noqa: BLE001
                values = user_prefs.load()
                values[key] = value
                user_prefs.save(values)
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': repr(error)}
    return {'ok': True, 'budget': budget_state()}


def summary(*, period: str = 'month', session_id: str = '',
            run_id: str = '') -> dict[str, Any]:
    rows = list(_read().get('records') or [])
    if session_id:
        rows = [row for row in rows
                if str(row.get('session') or '') == str(session_id)]
    if run_id:
        rows = [row for row in rows
                if str(row.get('run') or '') == str(run_id)]
    filtered = _period_filter(rows, period)
    return {
        'ok': True,
        'period': str(period or 'month'),
        'session_id': str(session_id or ''),
        'run_id': str(run_id or ''),
        'totals': _totals(filtered),
        'by_model': _group(filtered, 'model'),
        'by_session': _group(filtered, 'session'),
        'by_run': _group(filtered, 'run'),
        'by_day': _group_day(filtered),
        'budget': budget_state(),
        'records': len(filtered),
    }


def clear_usage(*, all_time: bool = True) -> dict[str, Any]:
    if all_time:
        _write({'version': 1, 'records': []})
        return {'ok': True, 'cleared': True}
    return {'ok': True, 'cleared': False}


def recent(limit: int = 20) -> list[dict[str, Any]]:
    rows = list(_read().get('records') or [])[-max(1, min(200, limit)):]
    return list(reversed(rows))


__all__ = [
    'usage_file', 'record_usage', 'summary', 'budget_state', 'check_budget',
    'set_budget', 'clear_usage', 'recent',
]
