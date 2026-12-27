"""本地 9 格布局：同数据集只读一次 + `local_kline` cells 合并护栏 ✓"""
from __future__ import annotations

import pytest

from minibt.desk import user_prefs
from minibt.desk.app import Desk
from minibt.desk.local_data import LocalStore
from minibt.desk.ws import _merge_local_kline_cell_patch


class _CountingStore:
    def __init__(self) -> None:
        self.real = LocalStore()
        self.bars_calls = 0
        self.frame_calls = 0

    def info(self, name):
        return self.real.info(name)

    def bars(self, name, adjust='none'):
        self.bars_calls += 1
        return self.real.bars(name, adjust=adjust)

    def frame(self, name, adjust='none'):
        self.frame_calls += 1
        return self.real.frame(name, adjust=adjust)

    def adjust_available(self, name):
        return self.real.adjust_available(name)


def test_local_layout_reuses_same_dataset_and_merges_cells(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    monkeypatch.delenv('MINIBT_DESK_SIM_DB', raising=False)
    desk = Desk(offline=True, browser=True)
    try:
        store = _CountingStore()
        desk.local_store = lambda: store  # type: ignore[method-assign]
        desk.sent = []
        desk.push = desk.sent.append

        desk._on_local_layout({
            'page': 'local:probe',
            'symbols': ['test'] * 9,
            'cols': 3, 'rows': 3,
        })

        klines = [item for item in desk.sent
                  if item.get('type') == 'local_kline']
        assert len(klines) == 9
        assert [item['cell'] for item in klines] == list(range(9))
        assert store.bars_calls == 1
        assert store.frame_calls == 1
        first = klines[0]
        assert all(item['bars'] is first['bars'] for item in klines)

        merged = first
        for item in klines[1:]:
            merged = _merge_local_kline_cell_patch(merged, item)
            assert merged is not None
        assert merged['cells'] == list(range(9))
        assert merged['cell'] == 0
        assert merged['bars'] is first['bars']
    finally:
        desk.close()
