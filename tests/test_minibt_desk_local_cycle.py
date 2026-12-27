# coding: utf-8
"""本地图表周期切换：按需 KLine.resample、失败不改状态 ✓"""
from __future__ import annotations

import json

import pandas as pd
import pytest

from minibt.desk import local_data, user_prefs
from minibt.desk.app import Desk
from minibt.desk.local_data import LocalStore


def _rows(count: int = 240, step: int = 60, duration: int = 60):
    start = 1_760_000_000
    rows = []
    price = 100.0
    for index in range(count):
        price += 0.1
        rows.append({
            'datetime': pd.Timestamp(start + index * step, unit='s'),
            'open': price, 'high': price + 0.5,
            'low': price - 0.5, 'close': price + 0.2,
            'volume': 10.0 + index, 'symbol': 'TEST.local',
            'duration': duration, 'price_tick': 0.01,
            'volume_multiple': 10.0,
        })
    return rows


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 's.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'f.json'))
    monkeypatch.delenv('MINIBT_DESK_SIM_DB', raising=False)
    instance = Desk(offline=True, allow_trading=False)
    instance.sent = []
    instance.push = instance.sent.append
    instance.sender = instance.sent.append
    instance._booted = True
    instance.log_to_stdout = False
    instance.log_to_ui = False
    store = LocalStore()
    store.folders = [str(tmp_path)]
    instance.local_store = lambda: store  # type: ignore[method-assign]
    return instance


def _write_csv(path, rows):
    pd.DataFrame(rows).to_csv(path, index=False)


def _patches(desk):
    out = []
    for item in desk.sent:
        if isinstance(item, dict) and item.get('type'):
            out.append(item)
    return out


def _load_minute(desk, tmp_path, name='min1'):
    _write_csv(tmp_path / f'{name}.csv', _rows())
    desk._on_local_cells({'page': 'local:1', 'cells': [name]})
    desk._on_local_load({'name': name, 'page': 'local:1', 'cell': 0})
    return next(item for item in reversed(_patches(desk))
                if item.get('type') == 'local_kline')


def test_local_load_carries_base_duration(desk, tmp_path):
    patch = _load_minute(desk, tmp_path)
    assert patch['duration'] == 60
    assert patch['base_duration'] == 60
    assert len(patch['bars']) == 240


def test_local_cycle_resamples_lazily_and_switches_back(desk, tmp_path):
    _load_minute(desk, tmp_path)
    desk.sent.clear()
    ok = desk._on_set_cycle({
        'local': True, 'name': 'min1', 'symbol': 'min1',
        'page': 'local:1', 'cell': 0, 'cycle': 180,
    })
    assert ok is True
    patch = next(item for item in reversed(_patches(desk))
                 if item.get('type') == 'local_kline')
    assert patch['page'] == 'local:1'
    assert patch['name'] == 'min1'
    assert patch['duration'] == 180
    assert patch['base_duration'] == 60
    assert patch.get('cycle_changed') is True
    # 240 根 1 分钟 → 80 根 3 分钟，且只用切换时才算 ✓
    assert len(patch['bars']) == 80
    assert patch['bars'][1]['time'] - patch['bars'][0]['time'] == 180
    assert patch['bars'][0]['open'] == pytest.approx(100.1)
    assert patch['bars'][0]['close'] == pytest.approx(100.3 + 0.2)
    cache = desk._local_resampled_frames[('local:1', 0)]
    assert cache['name'] == 'min1' and cache['cycle'] == 180
    # 本地图表不碰实时 tab ✓
    assert desk.tabs == {}

    # 切回原始周期 → 恢复完整 1 分钟数据（不再重采样）✓
    desk.sent.clear()
    ok = desk._on_set_cycle({
        'local': True, 'name': 'min1', 'symbol': 'min1',
        'page': 'local:1', 'cell': 0, 'cycle': 60,
    })
    assert ok is True
    back = next(item for item in reversed(_patches(desk))
                if item.get('type') == 'local_kline')
    assert back.get('cycle_changed') is True
    assert back['duration'] == 60
    assert back['base_duration'] == 60
    assert len(back['bars']) == 240
    assert ('local:1', 0) not in desk._local_resampled_frames


def test_local_cycle_rejects_below_base_and_non_multiple(desk, tmp_path):
    _load_minute(desk, tmp_path)
    desk.sent.clear()
    ok = desk._on_set_cycle({
        'local': True, 'name': 'min1', 'symbol': 'min1',
        'page': 'local:1', 'cell': 0, 'cycle': 30,
    })
    assert ok is False
    assert '低于数据周期' in str(desk._cycle_error)
    assert not [item for item in _patches(desk)
                if item.get('type') == 'local_kline']
    toasts = [item for item in _patches(desk)
              if item.get('type') == 'toast']
    assert toasts and '失败' in str(toasts[-1])

    desk.sent.clear()
    ok = desk._on_set_cycle({
        'local': True, 'name': 'min1', 'symbol': 'min1',
        'page': 'local:1', 'cell': 0, 'cycle': 90,
    })
    assert ok is False
    assert '重采样' in str(desk._cycle_error)
    assert not [item for item in _patches(desk)
                if item.get('type') == 'local_kline']
    assert ('local:1', 0) not in desk._local_resampled_frames


def test_local_cycle_empty_resample_does_not_switch(desk, tmp_path,
                                                    monkeypatch):
    _load_minute(desk, tmp_path)
    desk.sent.clear()
    from minibt.indicators import core as _core

    class _Empty:
        kline_object = pd.DataFrame()

    def _empty(self, cycle, *args, **kwargs):
        return _Empty()

    monkeypatch.setattr(_core.KLine, 'resample', _empty)
    ok = desk._on_set_cycle({
        'local': True, 'name': 'min1', 'symbol': 'min1',
        'page': 'local:1', 'cell': 0, 'cycle': 300,
    })
    assert ok is False
    assert '重采样' in str(desk._cycle_error)
    assert not [item for item in _patches(desk)
                if item.get('type') == 'local_kline']
    assert ('local:1', 0) not in desk._local_resampled_frames


def test_local_cycle_indicator_recomputed_on_resampled_frame(desk, tmp_path):
    _load_minute(desk, tmp_path)
    desk._on_local_add_indicator({
        'symbol': 'min1', 'key': 'MA', 'cell': 0, 'page': 'local:1',
    })
    desk.sent.clear()
    ok = desk._on_set_cycle({
        'local': True, 'name': 'min1', 'symbol': 'min1',
        'page': 'local:1', 'cell': 0, 'cycle': 300,
    })
    assert ok is True
    indicators = [item for item in _patches(desk)
                  if item.get('type') == 'local_indicator']
    assert indicators and indicators[-1].get('items')
    data = indicators[-1]['items'][0].get('data') or []
    assert data
    times = [int(point[0]) for point in data]
    # 5 分钟重采样后 X 轴时间戳按 300 秒对齐（不是原始 60 秒）✓
    assert times[0] >= 1_760_000_000 + 19 * 300
    assert all((stamp % 300) == ((1_760_000_000) % 300) for stamp in times)
    assert times[1] - times[0] >= 300
    assert len(data) <= 48
