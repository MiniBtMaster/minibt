"""未来函数检查（lookahead）：截断数据重跑，对照截断点之前的输出 ✓

思路与 TalyxTerminal 的 ``run_lookahead_check`` 一致：

1. 用**完整数据**跑一次策略；
2. 把数据严格截断到前 ``cut`` 根（截断点之后的数据在内存里根本不存在），
   再跑一次；
3. 只比较截断点之前的结果（净值 / 持仓 / 累计盈亏 / 已平仓交易）；
4. 如果发现不一致，再重复跑一遍确认：两次都一致地复现不一致才判
   ``mismatch``，否则判 ``inconclusive``（避免随机策略误报）。

状态（与 Talyx 对齐）::

    clean        截断前后在 cut 之前完全一致
    mismatch     截断前后在 cut 之前有差异（且重复校验可复现）
    inconclusive 数据太短 / 没有可比输出 / 结果本身不确定

说明：本检查只审计**策略代码**是否读取截断点之后的数据，不审计策略调用的
外部数据源本身（例如自行联网抓取未来数据）。
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable, Optional

import pandas as pd

#: 默认截断位置：前 60% 的 K 线（与 Talyx 默认一致）
DEFAULT_CUT_FRACTION = 0.6
#: 最少需要的 K 线数量（太少无法切出有意义的截断点）
MIN_BARS = 6

_DESCRIPTION = (
    '截断一致性检查（仅审计策略代码是否读取截断点之后的数据；'
    '不审计外部数据源本身）')


def _num(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float('nan')
    return number


def _same_number(left: float, right: float, tol: float) -> bool:
    if math.isnan(left) and math.isnan(right):
        return True
    if math.isnan(left) or math.isnan(right):
        return False
    if math.isinf(left) or math.isinf(right):
        return left == right
    return abs(left - right) <= tol


def _safe_num(value: Any) -> Optional[float]:
    number = _num(value)
    if not math.isfinite(number):
        return None
    return round(number, 10)


def _floats(values: Any) -> list[float]:
    if values is None:
        return []
    try:
        return [_num(item) for item in values]
    except TypeError:
        return []


def _primary_name(frames: dict[str, Any]) -> str:
    for name, frame in (frames or {}).items():
        if frame is not None and not getattr(frame, 'empty', True):
            return str(name)
    for name in (frames or {}):
        return str(name)
    return ''


def truncate_frames(frames: dict[str, Any], cut_fraction: float = DEFAULT_CUT_FRACTION
                    ) -> tuple[dict[str, Any], int, Any]:
    """按主数据截断点切出前缀帧（返回 ``(truncated, cut_bar, cut_value)``）✓

    * 主数据取 ``frames`` 中第一个非空 DataFrame；
    * DatetimeIndex：取主数据第 ``cut`` 根的时间，所有含时间索引的帧保留
      ``index <= cut_time``（多合约也不会漏进截断点之后的数据）；
    * 普通索引：统一按行号取 ``iloc[:cut + 1]``。
    """
    primary_name = _primary_name(frames or {})
    primary = (frames or {}).get(primary_name) if primary_name else None
    if primary is None or getattr(primary, 'empty', True):
        return dict(frames or {}), 0, None
    n_bars = int(len(primary))
    cut = max(3, min(n_bars - 2, int(round(n_bars * float(cut_fraction)))))
    cut_value = (primary.index[cut]
                 if len(primary.index) > cut else cut)
    is_datetime = isinstance(primary.index, pd.DatetimeIndex)
    truncated: dict[str, Any] = {}
    for name, frame in (frames or {}).items():
        if frame is None or getattr(frame, 'empty', True):
            truncated[name] = frame
            continue
        try:
            if is_datetime and isinstance(frame.index, pd.DatetimeIndex):
                truncated[name] = frame.loc[frame.index <= cut_value]
            elif len(frame) > cut + 1:
                truncated[name] = frame.iloc[:cut + 1]
            else:
                truncated[name] = frame
        except Exception:                                        # noqa: BLE001
            truncated[name] = frame
    return truncated, int(cut), cut_value


def _normalize(result: Any) -> list[dict[str, Any]]:
    """把 runner 输出整理成统一结构（缺字段按空处理 ✓）"""
    if not isinstance(result, dict):
        return []
    rows = result.get('strategies')
    if not isinstance(rows, (list, tuple)):
        return []
    out: list[dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        diag = item.get('diagnostics')
        if not isinstance(diag, dict):
            diag = {}
        raw_positions = diag.get('positions') or []
        raw_cum = diag.get('cum_profits') or []
        raw_trades = diag.get('trades') or []
        out.append({
            'name': str(item.get('name') or ''),
            'equity': _floats(item.get('equity')),
            'positions': [_floats(rows_item) for rows_item in raw_positions]
            if isinstance(raw_positions, (list, tuple)) else [],
            'cum_profits': [_floats(rows_item) for rows_item in raw_cum]
            if isinstance(raw_cum, (list, tuple)) else [],
            'trades': [
                [dict(trade) for trade in item_trades
                 if isinstance(trade, dict)]
                for item_trades in raw_trades
            ] if isinstance(raw_trades, (list, tuple)) else [],
        })
    return out


def _array_diff(left: list[float], right: list[float], cut: int,
                tol: float) -> Optional[dict[str, Any]]:
    """比较两个数组的前 ``cut + 1`` 项；一致返回 None，否则返回差异描述 ✓"""
    limit = min(len(left), len(right), int(cut) + 1)
    max_diff = 0.0
    for index in range(limit):
        diff = 0.0 if math.isnan(left[index]) and math.isnan(right[index]) \
            else abs(left[index] - right[index]) if (
                not math.isnan(left[index]) and not math.isnan(right[index])) \
            else float('inf')
        if diff > max_diff:
            max_diff = diff
        if not _same_number(left[index], right[index], tol):
            return {
                'first_bar': int(index),
                'left': _safe_num(left[index]),
                'right': _safe_num(right[index]),
                'max_abs_diff': _safe_num(max_diff),
            }
    if len(left) != len(right) and limit < int(cut) + 1:
        # 截断点之前就少了结果（例如预热长度不同）→ 也算差异
        if min(len(left), len(right)) < int(cut) + 1:
            return {
                'first_bar': int(limit),
                'left': _safe_num(left[limit]) if limit < len(left) else None,
                'right': _safe_num(right[limit]) if limit < len(right) else None,
                'max_abs_diff': _safe_num(max_diff),
            }
    return None


def _trade_rows(trades: list[dict], cut: int) -> list[dict]:
    out = []
    for row in trades or []:
        try:
            exit_index = int(row.get('exit_index'))
        except (TypeError, ValueError):
            continue
        if exit_index <= int(cut):
            out.append(row)
    return out


def _trades_diff(left: list[dict], right: list[dict],
                 tol: float) -> Optional[dict[str, Any]]:
    if len(left) != len(right):
        return {
            'left_count': len(left),
            'right_count': len(right),
            'sample_left': left[:5],
            'sample_right': right[:5],
        }
    for index, (one, two) in enumerate(zip(left, right)):
        try:
            same = (
                int(one.get('entry_index')) == int(two.get('entry_index'))
                and int(one.get('exit_index')) == int(two.get('exit_index'))
                and str(one.get('side') or '') == str(two.get('side') or '')
                and _same_number(_num(one.get('entry_price')),
                                 _num(two.get('entry_price')), tol)
                and _same_number(_num(one.get('exit_price')),
                                 _num(two.get('exit_price')), tol)
                and _same_number(_num(one.get('profit')),
                                 _num(two.get('profit')), tol)
            )
        except (TypeError, ValueError):
            same = False
        if not same:
            return {
                'first_trade': int(index),
                'left': one,
                'right': two,
            }
    return None


def _compare(left: list[dict[str, Any]], right: list[dict[str, Any]],
             cut: int, tol: float, *, filter_trades: bool = True
             ) -> tuple[list[dict[str, Any]], float]:
    """比较两份归一化结果；返回 ``(mismatches, max_equity_diff)`` ✓"""
    mismatches: list[dict[str, Any]] = []
    max_equity_diff = 0.0
    if len(left) != len(right):
        mismatches.append({
            'kind': 'strategies',
            'left_count': len(left),
            'right_count': len(right),
        })
        return mismatches, max_equity_diff
    for strategy_index, (one, two) in enumerate(zip(left, right)):
        name = one.get('name') or two.get('name') or f'strategy[{strategy_index}]'
        eq_left = one.get('equity') or []
        eq_right = two.get('equity') or []
        if eq_left or eq_right:
            limit = min(len(eq_left), len(eq_right), int(cut) + 1)
            for index in range(limit):
                a, b = eq_left[index], eq_right[index]
                if math.isnan(a) and math.isnan(b):
                    continue
                if math.isnan(a) or math.isnan(b):
                    diff = float('inf')
                else:
                    diff = abs(a - b)
                if diff > max_equity_diff:
                    max_equity_diff = diff if math.isfinite(diff) else max_equity_diff
            diff = _array_diff(eq_left, eq_right, cut, tol)
            if diff is not None:
                mismatches.append({
                    'kind': 'equity', 'strategy': name, **diff})
        for field, kind in (('positions', 'positions'),
                            ('cum_profits', 'cum_profits')):
            rows_left = one.get(field) or []
            rows_right = two.get(field) or []
            if len(rows_left) != len(rows_right):
                mismatches.append({
                    'kind': kind, 'strategy': name,
                    'left_series': len(rows_left),
                    'right_series': len(rows_right),
                })
                continue
            for series_index, (a_rows, b_rows) in enumerate(
                    zip(rows_left, rows_right)):
                diff = _array_diff(a_rows, b_rows, cut, tol)
                if diff is not None:
                    mismatches.append({
                        'kind': kind, 'strategy': name,
                        'series': int(series_index), **diff})
        trades_left = one.get('trades') or []
        trades_right = two.get('trades') or []
        if len(trades_left) != len(trades_right):
            mismatches.append({
                'kind': 'trades', 'strategy': name,
                'left_series': len(trades_left),
                'right_series': len(trades_right),
            })
            continue
        for series_index, (a_trades, b_trades) in enumerate(
                zip(trades_left, trades_right)):
            if filter_trades:
                a_trades = _trade_rows(a_trades, cut)
                b_trades = _trade_rows(b_trades, cut)
            diff = _trades_diff(a_trades, b_trades, tol)
            if diff is not None:
                mismatches.append({
                    'kind': 'trades', 'strategy': name,
                    'series': int(series_index), **diff})
    return mismatches, max_equity_diff


def _has_output(rows: list[dict[str, Any]]) -> bool:
    for item in rows:
        if item.get('equity'):
            return True
        if any(item.get('positions') or []):
            return True
        if any(item.get('trades') or []):
            return True
    return False


def run_lookahead_check(
    runner: Callable[[dict[str, Any]], Any],
    frames: dict[str, Any],
    *,
    cut_fraction: float = DEFAULT_CUT_FRACTION,
    tol: float = 1e-9,
    repeat: bool = True,
) -> dict[str, Any]:
    """截断重跑对照（纯函数；``runner(frames)`` 返回 ``{'strategies': [...]}``）✓

    ``runner`` 必须能接受一份与 ``frames`` 同结构的 DataFrame 字典并返回
    归一化后的策略结果（至少包含 ``equity`` 或 diagnostics 中的
    ``positions`` / ``cum_profits`` / ``trades``）。
    """
    full_frames = dict(frames or {})
    primary_name = _primary_name(full_frames)
    primary = full_frames.get(primary_name)
    n_bars = int(len(primary)) if primary is not None else 0
    base = {
        'scope': 'code_only',
        'description': _DESCRIPTION,
        'n_bars': n_bars,
        'cut_fraction': float(cut_fraction),
        'cut_bar': None,
        'cut_date': None,
        'max_equity_diff': None,
        'mismatches': [],
        'checked_at': int(time.time() * 1000),
        'reproduced': None,
    }
    if primary is None or n_bars < MIN_BARS:
        return {
            **base,
            'status': 'inconclusive',
            'reason': 'too_few_bars',
            'description': _DESCRIPTION,
        }
    truncated, cut, cut_value = truncate_frames(full_frames, cut_fraction)
    base['cut_bar'] = int(cut)
    if isinstance(getattr(primary, 'index', None), pd.DatetimeIndex):
        base['cut_date'] = str(primary.index[cut])
    else:
        base['cut_date'] = str(cut_value)

    full_result = _normalize(runner(full_frames))
    trunc_result = _normalize(runner(truncated))
    if not full_result or not trunc_result or not _has_output(full_result):
        return {
            **base, 'status': 'inconclusive', 'reason': 'no_strategy_output'}
    mismatches, max_diff = _compare(full_result, trunc_result, cut, tol)
    base['max_equity_diff'] = _safe_num(max_diff)
    if not mismatches:
        return {**base, 'status': 'clean', 'mismatches': []}

    if not repeat:
        return {**base, 'status': 'mismatch', 'mismatches': mismatches[:20]}

    # 重复校验：确定性的策略应复现同样结果 / 同样差异 ✓
    full_again = _normalize(runner(full_frames))
    trunc_again = _normalize(runner(truncated))
    if not full_again or not trunc_again:
        return {
            **base, 'status': 'inconclusive', 'reason': 'rerun_no_output',
            'mismatches': mismatches[:20]}
    big_cut = max(n_bars, cut + 1)
    repeat_full, _ = _compare(full_result, full_again, big_cut, tol,
                              filter_trades=False)
    repeat_trunc, _ = _compare(trunc_result, trunc_again, big_cut, tol,
                               filter_trades=False)
    if repeat_full or repeat_trunc:
        return {
            **base, 'status': 'inconclusive', 'reason': 'rerun_not_deterministic',
            'reproduced': False, 'mismatches': mismatches[:20],
        }
    mismatch_again, _ = _compare(full_again, trunc_again, cut, tol)
    if not mismatch_again:
        return {
            **base, 'status': 'inconclusive', 'reason': 'mismatch_not_reproduced',
            'reproduced': False, 'mismatches': mismatches[:20],
        }
    return {
        **base, 'status': 'mismatch', 'reproduced': True,
        'mismatches': mismatches[:20],
    }
