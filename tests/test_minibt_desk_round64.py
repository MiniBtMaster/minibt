# coding: utf-8
"""第 64 轮回归：
指标全量基线 `_ind_full_items` 绑定 cell0 实际合约（`_ind_full_symbol`）：
切格后旧合约基线不参与差分 / 不垫底旧 custom，首次推送回退完整补丁并重建基线。
"""
from __future__ import annotations

import json
import pytest


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _patches(desk):
    out = []
    for item in desk.sent:
        if isinstance(item, dict):
            out.append(item)
            continue
        text = str(item or '')
        prefix = 'window.__desk.applyPatch('
        if text.startswith(prefix) and text.endswith(');'):
            try:
                out.append(json.loads(text[len(prefix):-2]))
            except ValueError:
                continue
    return out


def test_push_indicator_resets_full_baseline_when_cell0_symbol_changes(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    info = {
        'symbol': 'DCE.l2701',
        'layout': {
            'cols': 1, 'rows': 1,
            'symbols': ['DCE.l2701'],
            'cells': [{'symbol': 'DCE.l2701'}],
        },
        # 旧合约（切格前）留下的完整基线
        '_ind_full_symbol': 'DCE.l2705',
        '_ind_full_items': [{
            'key': 'MACD_DIF', 'kind': 'line',
            'data': [[1_700_000_000, 9158.0]],
        }],
    }
    payload = {
        'type': 'indicator', 'symbol': 'DCE.l2701', 'page': 'chart:DCE.l2701',
        'items': [{
            'key': 'MACD_DIF', 'kind': 'line',
            'data': [[1_700_000_000, 7893.0]],
        }],
    }
    desk._push_indicator(payload, info)
    patches = _patches(desk)
    assert len(patches) == 1
    assert patches[0].get('type') == 'indicator'
    assert patches[0].get('mode') != 'last'      # 旧基线不可用于差分 → 整推 ✓
    assert patches[0]['items'][0]['data'] == [[1_700_000_000, 7893.0]]
    assert info.get('_ind_full_symbol') == 'DCE.l2701'
    assert info.get('_ind_full_items')[0]['data'] == [
        [1_700_000_000, 7893.0]]

    # 同合约下一次只变尾部 → 正常回到 mode='last' 增量
    desk.sent.clear()
    payload2 = {
        'type': 'indicator', 'symbol': 'DCE.l2701', 'page': 'chart:DCE.l2701',
        'items': [{
            'key': 'MACD_DIF', 'kind': 'line',
            'data': [[1_700_000_000, 7893.0], [1_700_000_060, 7894.0]],
        }],
    }
    desk._push_indicator(payload2, info)
    patches = _patches(desk)
    assert len(patches) == 1
    assert patches[0].get('mode') == 'last'
    assert patches[0]['items'][0]['data'] == [[1_700_000_060, 7894.0]]
    assert info.get('_ind_full_symbol') == 'DCE.l2701'


def test_page2_cell0_overlay_uses_page_frame_not_canonical(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'DCE.l2701'
    page = f'chart:{tab}~2'
    cell0 = 'DCE.l2705'
    info = {
        'cycle': 60,
        'layout': {
            'cols': 1, 'rows': 1,
            'symbols': [tab], 'cells': [{'symbol': tab}],
        },
    }
    desk.tabs[tab] = info
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 300
    page_info['layout'] = {
        'cols': 1, 'rows': 1,
        'symbols': [cell0], 'cells': [{'symbol': cell0}],
    }
    pd = pytest.importorskip('pandas')
    canonical_frame = pd.DataFrame({
        'datetime': [1_700_000_000_000_000_000],
        'close': [8000.0],
    })
    page_frame = pd.DataFrame({
        'datetime': [1_700_000_300_000_000_000],
        'close': [7893.0],
    })
    calls = []

    class _Runner:
        _disposed = False

        def submit_live_update(self, frames, done):
            calls.append(frames)
            return 1

    record = {
        'name': 'Ov', 'key': 'x', 'symbol': cell0,
        'page_symbol': tab, 'page': page, 'cycle': 300,
        'runner': _Runner(), '_gen': 0, '_seq': 0,
        '_bar_key': None, '_at': 0.0,
    }
    desk._realtime_overlays = {page: [record]}
    monkeypatch.setattr(
        desk, '_strategy_frame',
        lambda sym, pinfo, cycle: (
            calls.append(('frame', sym, cycle)) or page_frame))
    monkeypatch.setattr(
        desk, '_strategy_update_frames',
        lambda runner, sym, pinfo, use_frame: use_frame)
    desk._update_realtime_overlays(
        tab, info, canonical_frame, main_symbol=tab)
    assert ('frame', cell0, 300) in calls
    assert any(item is page_frame for item in calls)
    assert all(item is not canonical_frame for item in calls)