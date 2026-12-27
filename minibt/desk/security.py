# coding: utf-8
"""PI / MCP 工具安全策略（危险操作清单 + 确认文案 + 安全开关保护）。

集中定义哪些 `desk_*` 工具属于「危险动作」（下单 / 撤单 / 平仓 / 改账户 /
策略实盘 / 删除文件等），统一判断**是否需要用户确认**，并给出给模型 /
确认卡展示的摘要。

`tools.call()`、`desk_sequence`、内置 PI Agent 的确认卡都使用同一份策略，
避免某条入口漏掉确认或 `desk_cmd` 绕过。
"""
from __future__ import annotations

import re
from typing import Any

#: 危险工具详情（给模型转述 / 确认卡展示 ✓）
POLICY_DETAILS: dict[str, str] = {
    'desk_order': '这会**真实下单**（真金白银）。请把合约 / 方向 / 手数 / 价格'
                  '复述给用户，等用户明确说「确认」后再带 confirm=true 调一次。',
    'desk_strategy_live': '启动策略实盘会**持续真实下单**。请先说明会跑哪个策略、'
                          '哪个合约，等用户明确确认后再带 confirm=true 调一次。',
    'desk_position_action': '平仓 / 反手 / 全平都会**真实成交**。请把合约、方向、'
                            '数量复述给用户，等用户确认后再带 confirm=true 调一次。',
    'desk_order_action': '撤单会取消用户正在挂的委托。请复述是哪笔 / 哪个合约，'
                         '等用户确认后再带 confirm=true 调一次。',
    'desk_ticket_order': '买卖盘下单按**当前价立即成交**（可能市价）。请复述合约、'
                         '方向、手数，等用户确认后再带 confirm=true 调一次。',
    'desk_local_account': '平 / 反手 / 全平会改**本地模拟账户**的持仓（不动真钱）。'
                          '请复述合约与方向，等用户确认后再带 confirm=true 调一次。',
    'desk_replay_trade': '回放交易会改**本地回放模拟账户**的持仓。请复述合约 / '
                         '方向 / 手数 / 价格，等用户确认后再带 confirm=true 调一次。',
    'desk_account_kind': '切换交易账户会改变当前页面 / 后续下单使用的账户。'
                         '请先向用户确认要切换到的账户 key 后再带 confirm=true 调一次。',
    'desk_editor_delete': '删除个人指标 / 策略文件**不可恢复**。'
                          '请先确认文件路径，等用户确认后再带 confirm=true 调一次。',
    'desk_explorer_op': '删除 / 重命名文件或文件夹不可恢复。'
                        '请确认路径与目标名称后再带 confirm=true 调一次。',
    'desk_layouts': '删除布局不可恢复。请确认要删除的布局名称 / key，'
                    '等用户确认后再带 confirm=true 调一次。',
    'desk_personal_package': '安装 / 卸载个人指标 · 策略包会写入或删除本地代码文件。'
                             '请确认包名与来源后再带 confirm=true 调一次。',
}

#: 危险类别（审计 / 确认卡用）
POLICY_CATEGORIES: dict[str, str] = {
    'desk_order': 'trade',
    'desk_strategy_live': 'trade',
    'desk_position_action': 'trade',
    'desk_order_action': 'trade',
    'desk_ticket_order': 'trade',
    'desk_local_account': 'trade_local',
    'desk_replay_trade': 'trade_replay',
    'desk_account_kind': 'account',
    'desk_editor_delete': 'delete',
    'desk_explorer_op': 'file_op',
    'desk_layouts': 'delete_layout',
    'desk_personal_package': 'package',
}

DANGEROUS_NAMES: frozenset[str] = frozenset(POLICY_DETAILS)

#: 只能由用户本人在设置页修改的安全开关（PI / MCP 不能通过 desk_cmd 改 ✓）
SECURITY_SETTINGS: frozenset[str] = frozenset({
    'ai_desk_allow', 'ai_desk_order', 'ai_mcp_bridge', 'ai_mcp_tools',
    'ai_tools',
})

#: 文件/包操作里哪些 action 需要确认（其余只读 / 新建操作不拦）
_DESTRUCTIVE_EXPLORER_ACTIONS = frozenset({'delete', 'rename', 'cut'})
_DESTRUCTIVE_LAYOUT_ACTIONS = frozenset({'delete'})
_DESTRUCTIVE_PACKAGE_ACTIONS = frozenset({'install', 'uninstall'})
_LOCAL_ACCOUNT_READ_ACTIONS = frozenset({'', 'positions', 'status',
                                         'summary'})


def policy_for(name: str, args: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """返回该调用的危险策略信息；不需要确认返回 None ✓"""
    key = str(name or '')
    data = args if isinstance(args, dict) else {}
    detail = POLICY_DETAILS.get(key)
    if not detail:
        return None
    action = str(data.get('action') or '').strip().lower()
    if key == 'desk_strategy_live' and action == 'stop':
        return None
    if key == 'desk_local_account' and action in _LOCAL_ACCOUNT_READ_ACTIONS:
        return None
    if key == 'desk_account_kind' and not str(
            data.get('key') or '').strip():
        return None
    if key == 'desk_explorer_op' and action not in _DESTRUCTIVE_EXPLORER_ACTIONS:
        return None
    if key == 'desk_layouts' and action not in _DESTRUCTIVE_LAYOUT_ACTIONS:
        return None
    if key == 'desk_personal_package' and action not in _DESTRUCTIVE_PACKAGE_ACTIONS:
        return None
    return {
        'tool': key,
        'category': POLICY_CATEGORIES.get(key, 'dangerous'),
        'detail': detail,
        'summary': summarize_args(key, data),
        'title': '危险操作确认',
    }


def requires_confirm(name: str, args: dict[str, Any] | None = None) -> bool:
    return policy_for(name, args) is not None


def is_security_setting(key: Any) -> bool:
    return str(key or '').strip().lower() in SECURITY_SETTINGS


def _clip(value: Any, limit: int = 80) -> str:
    text = str(value if value is not None else '')
    text = re.sub(r'\s+', ' ', text).strip()
    return text if len(text) <= limit else text[:limit] + '…'


def summarize_args(name: str, args: dict[str, Any] | None = None) -> str:
    """给确认卡 / 审计用的一行参数摘要（不含密码等密钥 ✓）"""
    data = args if isinstance(args, dict) else {}
    key = str(name or '')
    parts: list[str] = []
    for field in ('action', 'symbol', 'side', 'volume', 'qty', 'price',
                  'offset', 'key', 'name', 'path'):
        if field not in data or data.get(field) in (None, ''):
            continue
        if field in ('password', 'passwd', 'token', 'secret', 'api_key',
                     'apikey', 'trade_password'):
            continue
        parts.append(f'{field}={_clip(data.get(field), 60)}')
    if key == 'desk_local_account' and not data.get('action'):
        parts.insert(0, 'action=positions')
    return ' · '.join(parts) or key


__all__ = [
    'POLICY_DETAILS', 'POLICY_CATEGORIES', 'DANGEROUS_NAMES',
    'SECURITY_SETTINGS', 'policy_for', 'requires_confirm',
    'is_security_setting', 'summarize_args',
]


# ---------------------------------------------------------------------------
# A7: request.security / 跨周期取数上下文与派生字段工具 ✓
import contextlib as _contextlib
import contextvars as _contextvars
import csv as _csv
import os as _os
from typing import Any as _Any

_SECURITY_CONTEXT: _contextvars.ContextVar = _contextvars.ContextVar(
    'minibt_desk_security_context', default=None)

_FIELD_ALIASES = {
    'datetime': 'datetime', 'time': 'datetime', 'timestamp': 'datetime',
    'date': 'datetime', 'index': 'datetime',
    'open': 'open', 'o': 'open',
    'high': 'high', 'h': 'high',
    'low': 'low', 'l': 'low',
    'close': 'close', 'c': 'close', 'price': 'close',
    'volume': 'volume', 'vol': 'volume', 'v': 'volume',
    'open_interest': 'open_interest', 'oi': 'open_interest',
    'openinterest': 'open_interest', 'open_int': 'open_interest',
    'funding_rate': 'funding_rate', 'funding': 'funding_rate',
    'fundingrate': 'funding_rate',
    'mark_price': 'mark_price', 'mark': 'mark_price',
    'markprice': 'mark_price',
    'index_price': 'index_price', 'indexprice': 'index_price',
}


def canonical_field(field: _Any) -> str:
    """字段名标准化（别名 / 大小写 → 统一名称）✓"""
    name = str(field or '').strip().lower()
    return _FIELD_ALIASES.get(name, name)


def _column_of(columns: _Any, style_name: str) -> str:
    wanted = canonical_field(style_name)
    try:
        items = list(getattr(columns, 'columns', columns) or [])
    except Exception:                                            # noqa: BLE001
        return ''
    for item in items:
        if canonical_field(item) == wanted or str(item) == str(style_name):
            return str(item)
    return ''


def _frame_time_column(frame: _Any) -> str:
    columns = getattr(frame, 'columns', None)
    if columns is None:
        return ''
    for item in list(columns):
        if canonical_field(item) == 'datetime':
            return str(item)
    return ''


def _seconds_list(values: _Any) -> list[int]:
    """任意时间序列 → unix 秒整数列表 ✓"""
    out: list[int] = []
    for value in list(values if values is not None else []):
        if value is None or value == '':
            out.append(0)
            continue
        try:
            if hasattr(value, 'value') and hasattr(value, 'tzinfo'):
                raw = int(getattr(value, 'value'))
                out.append(raw // 10 ** 9 if raw > 10 ** 17 else raw)
                continue
            raw = float(value)
            if raw != raw:
                out.append(0)
                continue
            if raw > 1e17:
                raw /= 1e9
            elif raw > 1e14:
                raw /= 1e6
            elif raw > 1e11:
                raw /= 1e3
            out.append(int(raw))
        except (TypeError, ValueError):
            try:
                import pandas as _pd
                stamp = _pd.to_datetime(str(value), errors='coerce')
                if stamp is None or _pd.isna(stamp):
                    out.append(0)
                else:
                    out.append(int(getattr(stamp, 'value', 0)) // 10 ** 9)
            except Exception:                                    # noqa: BLE001
                out.append(0)
    return out


def _derived_sidecar(main_path: str, field: str) -> dict[str, _Any] | None:
    """读取 ``<name>.<field>.csv`` / ``_derived.csv`` sidecar ✓"""
    base = _os.path.splitext(str(main_path or ''))[0]
    if not base:
        return None
    field_name = canonical_field(field)
    candidates = [
        f'{base}.{field_name}.csv', f'{base}.derived.csv',
        f'{base}_derived.csv',
    ]
    for path in candidates:
        if not _os.path.isfile(path):
            continue
        try:
            with open(path, encoding='utf-8-sig', newline='') as handle:
                rows = list(_csv.DictReader(handle))
            if not rows:
                continue
            headers = list(rows[0].keys())
            time_col = _frame_time_column(headers) or headers[0]
            value_col = _column_of(headers, field_name)
            if not value_col:
                for header in headers:
                    if header != time_col:
                        value_col = header
                        break
            if not value_col:
                continue
            times = _seconds_list([row.get(time_col) for row in rows])
            values = []
            for row in rows:
                try:
                    values.append(float(row.get(value_col)))
                except (TypeError, ValueError):
                    values.append(float('nan'))
            return {'field': field_name, 'path': path,
                    'times': times, 'values': values}
        except Exception:                                        # noqa: BLE001
            continue
    return None


def _default_local_provider(symbol: str, cycle: int = 60, length: int = 500,
                            field: str = 'close',
                            provider_key: str = '') -> _Any:
    """本地 CSV + 派生 sidecar 兜底 provider ✓"""
    name = str(symbol or '')
    if not name:
        return None
    try:
        from .local_data import LocalStore
        store = LocalStore()
        frame = None
        for candidate in (name, f'{name}_{int(cycle or 60)}'):
            try:
                frame = store.frame(candidate)
            except Exception:                                    # noqa: BLE001
                frame = None
            if frame is not None and len(frame):
                break
        if frame is None or len(frame) == 0:
            return None
        field_name = canonical_field(field)
        if field_name in ('open_interest', 'funding_rate',
                          'mark_price', 'index_price'):
            col = _column_of(frame, field_name)
            if not col:
                loaded = _derived_sidecar(
                    store.path_of(name) or store.path_of(
                        f'{name}_{int(cycle or 60)}') or '', field_name)
                if loaded:
                    times = loaded['times']
                    values = loaded['values']
                    mapping = dict(zip(times, values))
                    time_col = _frame_time_column(frame)
                    if time_col:
                        stamps = _seconds_list(frame[time_col].tolist())
                        frame = frame.copy()
                        frame[field_name] = [mapping.get(int(t), float('nan'))
                                             for t in stamps]
        try:
            if int(length or 0) > 0:
                frame = frame.tail(int(length))
        except Exception:                                        # noqa: BLE001
            ...
        return frame
    except Exception:                                            # noqa: BLE001
        return None


class SecurityContext:
    """request.security 运行上下文：当前 symbol / cycle / frame / provider ✓"""

    def __init__(self, symbol: str = '', cycle: int = 60, frame: _Any = None,
                 provider=None):
        self.symbol = str(symbol or '')
        try:
            self.cycle = int(cycle or 60)
        except (TypeError, ValueError):
            self.cycle = 60
        self.frame = frame
        self.provider = provider
        self._token = None

    def __enter__(self):
        self._token = _SECURITY_CONTEXT.set(self)
        return self

    def __exit__(self, exc_type=None, exc=None, tb=None):
        if self._token is not None:
            _SECURITY_CONTEXT.reset(self._token)
            self._token = None
        return False


def current_context() -> SecurityContext | None:
    return _SECURITY_CONTEXT.get()


def security_context(symbol: str = '', cycle: int = 60, frame: _Any = None,
                     provider=None) -> SecurityContext:
    return SecurityContext(symbol=symbol, cycle=cycle, frame=frame,
                           provider=provider)


def request_security(symbol: str = '', cycle: _Any = 60, field: str = 'close',
                     *, length: int = 500, provider_key: str = '',
                     **_kwargs):
    """策略 / 个人指标内 ``request_security`` 实现（使用当前上下文）✓"""
    ctx = current_context()
    if ctx is None:
        return None
    target = str(symbol or ctx.symbol or '')
    if str(cycle).strip().lower() in ('', 'same', 'sameas', 'current'):
        cycle_i = int(ctx.cycle or 60)
    else:
        try:
            cycle_i = int(float(str(cycle).replace('m', '').replace('s', '')))
        except (TypeError, ValueError):
            cycle_i = int(ctx.cycle or 60)
    field_name = canonical_field(field)
    frame = None
    if (ctx.frame is not None and target in ('', ctx.symbol)
            and cycle_i == int(ctx.cycle or 60)):
        frame = ctx.frame
    elif callable(ctx.provider):
        try:
            frame = ctx.provider(target, cycle_i, int(length or 500),
                                 field_name, provider_key)
        except TypeError:
            try:
                frame = ctx.provider(target, cycle_i, int(length or 500),
                                     field_name)
            except Exception:                                    # noqa: BLE001
                frame = None
        except Exception:                                        # noqa: BLE001
            frame = None
    if frame is None:
        return None
    if hasattr(frame, 'columns'):
        col = _column_of(frame, field_name)
        if col:
            return frame[col]
        return None
    return frame


def bind_module(module: _Any) -> None:
    """给个人指标 / 策略模块注入 ``request_security`` / ``security`` ✓"""
    if module is None:
        return
    try:
        if not hasattr(module, 'request_security'):
            setattr(module, 'request_security', request_security)
        if not hasattr(module, 'security'):
            setattr(module, 'security', request_security)
    except Exception:                                            # noqa: BLE001
        ...


__all__.extend([
    'canonical_field', '_column_of', '_frame_time_column', '_seconds_list',
    '_derived_sidecar', '_default_local_provider', 'SecurityContext',
    'current_context', 'security_context', 'request_security', 'bind_module',
])
