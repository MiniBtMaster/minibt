# -*- coding: utf-8 -*-
"""左上角「策略」标签后端支撑：params 覆盖 / 策略归属 / 只读叠加元信息 ✓"""
from __future__ import annotations

import pathlib
import time

import numpy as np
import pandas as pd

from minibt.desk import personal
from minibt.desk import strategy_overlay as so


def _strategy_file(tmp_path, name: str = 'tagstrategy.py',
                   cls_name: str = 'TagStrategy') -> str:
    folder = tmp_path / 'personal' / 'strategies'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text('\n'.join([
        'from minibt import Strategy, LocalDatas',
        '',
        f'class {cls_name}(Strategy):',
        '    params = dict(length=20)',
        '    def __init__(self):',
        '        self.kline = self.get_kline(LocalDatas.l2609_60)',
        '        close = self.kline.close',
        "        self.fast = close.rolling(int(self.params.length)).mean(",
        "            lines=['sma_fast'])",
        '        self.fast.overlap = True',
        '',
        '    def next(self):',
        '        pass',
    ]), encoding='utf-8')
    return str(path)


def _frame(n: int = 120) -> pd.DataFrame:
    idx = pd.date_range('2026-12-28 09:00', periods=n, freq='1min',
                        tz='Asia/Shanghai')
    base = 100.0 + np.cumsum(np.sin(np.arange(n) / 8.0) * 0.3)
    return pd.DataFrame({
        'datetime': idx, 'open': base, 'high': base + 0.5,
        'low': base - 0.5, 'close': base, 'volume': 10.0,
        'open_interest': 1.0,
    })


def test_run_overlay_params_override_and_meta(tmp_path):
    path = _strategy_file(tmp_path)
    mod = personal._import_file(path)
    cls = so.classes_of(mod)['strategy'][0]
    result = so.run_overlay(_frame(), cls, 'l2609_60', 60,
                            params={'length': 7})
    assert result['ok'] is True
    assert result['params']['length'] == 7
    assert 'length' in result['paramMeta']
    assert result['paramMeta']['length']['type'] == 'number'
    assert [item['label'] for item in result['items']] == ['sma_fast']


def test_local_payload_tags_owner_and_overlay_params(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'cfg.json'))
    path = _strategy_file(tmp_path)
    personal.add_directory(str(pathlib.Path(path).parent), kind='strategy')
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    try:
        desk._on_local_cells({'page': 'local:1', 'cells': ['l2609_60']})
        desk._on_local_load({'name': 'l2609_60', 'cell': 0,
                             'page': 'local:1'})
        desk._on_local_add_overlay({
            'path': path, 'symbol': 'l2609_60', 'cell': 0,
            'local': True, 'page': 'local:1',
            'strategy_params': {'length': 7},
        })
        record = desk._local_overlays['local:1'][0]
        assert record['params']['length'] == 7
        assert record['path'] == path
        payload = desk._local_indicator_payload('l2609_60', 0,
                                                page='local:1')
        assert payload['overlays'][0]['name'] == 'TagStrategy'
        assert payload['overlays'][0]['path'] == path
        assert payload['overlays'][0]['params']['length'] == 7
        assert payload['overlays'][0]['paramMeta']['length']['type'] == 'number'
        items = [item for item in payload['items']
                 if str(item.get('source', '')).startswith('editor:')]
        assert items
        assert all(item['strategyOwner'] == 'TagStrategy' for item in items)
        assert all(item['strategyOverlayKey'] == record['key']
                   for item in items)

        # 再次只读叠加（参数更新）→ 替换记录并保存新参数 ✓
        desk._on_local_add_overlay({
            'path': path, 'symbol': 'l2609_60', 'cell': 0,
            'local': True, 'page': 'local:1',
            'strategy_params': {'length': 11},
        })
        assert len(desk._local_overlays['local:1']) == 1
        assert desk._local_overlays['local:1'][0]['params']['length'] == 11
    finally:
        desk.close()


def test_local_strategy_payload_has_params_and_owner(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, personal as pi
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    monkeypatch.setattr(pi, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(pi, 'CONFIG_FILE', str(tmp_path / 'cfg.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    try:
        desk._on_local_cells({'page': 'local:1', 'cells': ['l2609_60']})
        desk._on_local_load({'name': 'l2609_60', 'cell': 0,
                             'page': 'local:1'})
        desk._local_strategies['local:1'] = {
            'items': [{'key': 'editor:sma_fast:line:0',
                       'label': 'sma_fast', 'kind': 'line'}],
            'groups': {'l2609_60': [{'key': 'editor:sma_fast:line:0',
                                      'label': 'sma_fast', 'kind': 'line'}]},
            'name': 'S', 'path': 'C:/s.py', 'symbol': 'l2609_60',
            'page': 'local:1', 'contracts': ['l2609_60'],
            'params': {'length': 13},
            'paramMeta': {'length': {'type': 'number', 'step': 1}},
        }
        payload = desk._local_indicator_payload('l2609_60', 0,
                                                page='local:1')
        assert payload['strategy'] == {'name': 'S'}
        assert payload['strategyParams'] == {'length': 13}
        assert payload['strategyParamMeta']['length']['type'] == 'number'
        item = payload['items'][0]
        assert item['strategyOwner'] == 'S'
        assert item['source'] == 'editor:S'
    finally:
        desk.close()


def test_realtime_strategy_result_tags_owner_and_params(tmp_path):
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': None
    desk.tabs = {'DCE.pp2701': {}}
    desk._page_infos = {}
    desk._strat_lock = __import__('threading').RLock()
    desk._strategy_retries = []
    desk._heavy_jobs = 0
    desk._strategy_manage_rows = lambda: []
    desk._push_strategy_manage_rows = lambda: None
    desk._cell_strategy_group = lambda *a, **k: ([], '', [])
    desk._cell_indicator_payload = lambda *a, **k: {}
    desk._page_info = lambda page, symbol: desk.tabs['DCE.pp2701']
    desk.indicator_payload = lambda symbol, page='': {
        'type': 'indicator', 'symbol': symbol, 'page': page, 'items': []}
    item = {
        'symbol': 'DCE.pp2701', 'path': 'C:/s.py',
        'cls': type('S', (), {}),
        'prepared': {'symbol': 'DCE.pp2701', 'contracts': ['DCE.pp2701']},
        'result': {
            'ok': True, 'name': 'S',
            'items': [{'key': 'editor:sma_fast:line:0',
                       'label': 'sma_fast', 'kind': 'line'}],
            'groups': {'DCE.pp2701': [
                {'key': 'editor:sma_fast:line:0', 'label': 'sma_fast',
                 'kind': 'line'}]},
            'params': {'length': 9},
            'paramMeta': {'length': {'type': 'number', 'step': 1}},
            'runner': None,
        },
        'live': False,
        'payload': {'page': 'chart:DCE.pp2701',
                    'strategy_params': {'length': 9}},
    }
    desk._apply_realtime_strategy_result(item)
    info = desk.tabs['DCE.pp2701']
    assert info['strategy']['params'] == {'length': 9}
    assert info['strategy']['paramMeta']['length']['type'] == 'number'
    assert info['strategy_items'][0]['strategyOwner'] == 'S'
    assert info['strategy_items'][0]['source'] == 'editor:S'
