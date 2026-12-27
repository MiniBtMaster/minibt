"""图表闪烁（第二批）：**TV 指标里的色带 / 带信号的指标** 也不再每拍整推 ✓

用户 2026-11-23 实测：`G_Channels`（3 条线）和 `EnvelopeRSISignals`
（3 条线 + 2 个信号 + **1 个 band 色带**）在实时图上**一直闪**（带不带交易
信号图标都闪）。两个独立原因：

1. `_ind_last_patch()` 遇到 `kind='band'` 直接 `return None` → **整推** →
   前端 `apply()` 每秒重建图元/图例 → 闪 ✗
   → 现在：band / span / vp / table / watermark 只要**配置没变就略过**，
     它们跟着线自动更新 ✓
2. 有完整库（TV）时，同一拍里先推一份 `pending` 快照（**缺 TV 那几条线**），
   后台算完再推完整版；两者条数不同 → 和上一份对不上 → **永远压缩不成增量** →
   每拍至少一次全量 `apply()` → 闪 ✗
   → 现在：`pending` 只用来**启动后台线程**，不推给前端 ✓
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

SYMBOL = 'SHFE.rb2601'


def _line(key, rows):
    return {'key': key, 'label': key, 'kind': 'line', 'overlay': True,
            'pane': '', 'color': '#2196f3', 'lineWidth': 1, 'lineStyle': 0,
            'data': rows}


def _band(rows=()):
    return {'key': 'tv:EnvelopeRSISignals:band:lower:upper',
            'label': 'Envelope 色带', 'kind': 'band', 'overlay': True,
            'pane': '', 'color': 'rgba(70,130,180,0.15)',
            'lowerKey': 'tv:EnvelopeRSISignals:lower',
            'upperKey': 'tv:EnvelopeRSISignals:upper', 'data': []}


def _span():
    return {'key': 'tv:X:span:70', 'label': '70', 'kind': 'span',
            'overlay': False, 'pane': 'X', 'price': 70.0,
            'color': '#90a4ae', 'dash': 2}


def _desk():
    from minibt.desk.app import Desk  # noqa: PLC0415

    desk = Desk(offline=True, allow_trading=False)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    return desk


def _patches(desk):
    out = []
    for script in desk.sent:
        if script.startswith('window.__desk.applyPatch('):
            out.append(json.loads(script[len('window.__desk.applyPatch('):-2]))
    return out


def _rows(count=200, last=3500.0):
    return [[index * 60, last if index == count - 1 else 3500.0]
            for index in range(count)]


def _frame(count=200, close=3500.0):
    values = np.full(count, 3500.0)
    values[-1] = close
    return pd.DataFrame({
        'datetime': [(1_760_000_000 + i * 60) * 1_000_000_000
                     for i in range(count)],
        'open': values - 1, 'high': values + 1, 'low': values - 1,
        'close': values, 'volume': 10.0, 'symbol': SYMBOL, 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


# ------------------------------------------------------------------ band
def test_band_item_does_not_force_full_push():
    """band 配置没变 → 增量补丁里**不含** band（它跟着线走）✓"""
    desk = _desk()
    old = [_line('tv:G_Channels:a', _rows()), _band()]
    new = [_line('tv:G_Channels:a', _rows(last=3512.0)), _band()]
    patch = desk._ind_last_patch(
        old, {'type': 'indicator', 'symbol': SYMBOL, 'items': new})
    assert patch is not None and patch['mode'] == 'last'
    assert [item['key'] for item in patch['items']] == ['tv:G_Channels:a']
    assert patch['items'][0]['data'] == [[199 * 60, 3512.0]]


def test_span_item_does_not_force_full_push():
    desk = _desk()
    old = [_line('tv:X:a', _rows()), _span()]
    new = [_line('tv:X:a', _rows(last=3600.0)), _span()]
    patch = desk._ind_last_patch(
        old, {'type': 'indicator', 'symbol': SYMBOL, 'items': new})
    assert patch is not None and patch['mode'] == 'last'


def test_band_config_change_forces_full_push():
    """色带配置真的变了（颜色 / 上下轨）→ 必须整推（否则前端不会更新 ✓）"""
    desk = _desk()
    old = [_line('tv:X:a', _rows()), _band()]
    changed = dict(_band())
    changed['lowerKey'] = 'tv:X:other'
    new = [_line('tv:X:a', _rows(last=3512.0)), changed]
    assert desk._ind_last_patch(
        old, {'type': 'indicator', 'symbol': SYMBOL, 'items': new}) is None


def test_vp_and_table_items_are_skipped_when_unchanged():
    desk = _desk()
    vp = {'key': 'tv:X:vp', 'label': 'VP', 'kind': 'vp', 'overlay': True,
          'pane': 'main', 'data': [], 'bins': 24}
    old = [_line('tv:X:a', _rows()), dict(vp)]
    new = [_line('tv:X:a', _rows(last=3501.0)), dict(vp)]
    patch = desk._ind_last_patch(
        old, {'type': 'indicator', 'symbol': SYMBOL, 'items': new})
    assert patch is not None
    assert [item['key'] for item in patch['items']] == ['tv:X:a']

    changed_vp = dict(vp)
    changed_vp['bins'] = 48
    assert desk._ind_last_patch(
        old, {'type': 'indicator', 'symbol': SYMBOL,
              'items': [_line('tv:X:a', _rows(last=3501.0)), changed_vp]}
    ) is None, 'VP 配置变了必须整推 ✓'


# ------------------------------------------------------- pending 不再整推
def test_pending_snapshot_is_not_pushed(monkeypatch):
    """有完整库时**只**启动后台线程，不推缺项的 pending 快照 ✓"""
    desk = _desk()
    info = {'cycle': 60, 'indicators': [{'key': 'tv:G_Channels'}]}
    frame = _frame()
    bars = [{'time': int(stamp / 1_000_000_000), 'close': float(value)}
            for stamp, value in zip(frame['datetime'], frame['close'])]
    pending = {'type': 'indicator', 'symbol': SYMBOL,
               'items': [_line('tv:OTHER', _rows())], 'pending': True,
               'pending_keys': ['tv:G_Channels']}
    calls = []

    def fake_payload(symbol, frame=None, errors=None, page='', **kwargs):
        calls.append(page)
        return dict(pending)

    monkeypatch.setattr(desk, 'indicator_payload', fake_payload)

    # ① 缓存为空 → 走末尾兜底 → pending 不推
    desk._refresh_indicators(SYMBOL, info, bars, frame)
    assert calls, '应当调用 indicator_payload（启动后台计算）'
    assert [item for item in _patches(desk)
            if item.get('type') == 'indicator'] == []

    # ② 缓存命中、同一根 K 线 → 走 custom 分支 → 也不推
    info['_ind_cache'] = {
        'sig': desk._indicator_sig(info['indicators']),
        'time': desk._frame_stamp(frame), 'length': len(frame),
        'close': float(frame['close'].iloc[-1]), 'items': []}
    info['_ind_at'] = 0.0
    desk._refresh_indicators(SYMBOL, info, bars, frame)
    assert [item for item in _patches(desk)
            if item.get('type') == 'indicator'] == []


def test_push_indicator_keeps_baseline_for_pending():
    desk = _desk()
    info = {'cycle': 60, 'indicators': [{'key': 'tv:G_Channels'}]}
    full = [_line('tv:G_Channels:a', _rows())]
    desk._push_indicator({'type': 'indicator', 'symbol': SYMBOL,
                          'items': full}, info)
    assert info['_ind_full_items'] == full

    desk._push_indicator({'type': 'indicator', 'symbol': SYMBOL,
                          'items': [], 'pending': True}, info)
    assert info['_ind_full_items'] == full, 'pending 不能覆盖全量基线 ✗'


def test_refresh_indicators_source_guards():
    """源码守卫：这两处"不推 pending"的注释/分支不能被人删掉 ✓"""
    import pathlib as _path

    import sys
    sys.path.insert(0, str(_path.Path(__file__).resolve().parent))
    from desk_source import legacy_app_source
    text = legacy_app_source()
    assert '不推这份快照' in text
    assert "if payload.get('pending'):" in text
    assert "if not (payload or {}).get('pending'):" in text
    assert "'band', 'span', 'vp', 'table', 'watermark'" in text


def test_unchanged_items_are_not_pushed_at_all():
    """逐项都没变 → **一条都不推**（以前被当成"压不了"→ 整推 → 闪 ✗）

    真机复现：`ExhaustionLevels` 在同一根 K 线内重算，结果**完全一样**，
    但 `_ind_last_patch()` 返回 None → 调用方整推 → 每秒一次 `apply()` ✗
    """
    desk = _desk()
    info = {'cycle': 60, 'indicators': [{'key': 'tv:X'}]}
    items = [_line('tv:X:a', _rows()), _band()]
    payload = {'type': 'indicator', 'symbol': SYMBOL, 'items': items}

    desk._push_indicator(payload, info)          # 第一拍：整推（没有基线）
    assert len(_patches(desk)) == 1

    same = {'type': 'indicator', 'symbol': SYMBOL,
            'items': [_line('tv:X:a', _rows()), _band()]}
    desk._push_indicator(same, info)             # 第二拍：完全没变 → 不推
    assert len(_patches(desk)) == 1, '没变化就不该再推补丁 ✗'


def test_exhaustion_style_nochange_flags_incremental_patch():
    desk = _desk()
    items = [_line('tv:X:a', _rows()), _band()]
    patch = desk._ind_last_patch(
        items, {'type': 'indicator', 'symbol': SYMBOL,
                'items': [_line('tv:X:a', _rows()), _band()]})
    assert patch is not None
    assert patch['mode'] == 'last' and patch['items'] == []
    assert patch.get('nochange') is True
