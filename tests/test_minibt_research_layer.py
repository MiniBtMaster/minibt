"""M4 研究结果 → 图表只读图层：快照生成 / 标的匹配 / 布局持久化 / 命令 ✓"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pandas as pd
import pytest

from minibt.desk import protocol, research_layer, user_prefs
from minibt.desk.app import Desk
from minibt.lab.ledger import Ledger
from minibt.lab.snapshots import SnapshotStore


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_STRATEGY_DIR', str(tmp_path / 'lab'))
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path / 'datas'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    return tmp_path


def _publish(root, *, name='Alpha', instrument='SHFE.rb2610', with_dates=True):
    dates = pd.date_range('2026-01-01 09:00', periods=5, freq='1h')
    payload = {
        'instrument': instrument,
        'timeframe': '1h',
        'period': 3600,
        'adjustment': 'none',
        'equity': [100.0, 110.0, 99.0, 99.0, 108.9],
        'benchmark_equity': [100.0, 102.0, 101.0, 103.0, 104.0],
        'trades': [
            {'time': dates[1].isoformat(), 'side': 'buy', 'price': 110.0,
             'volume': 2},
            {'time': dates[2].isoformat(), 'side': 'sell', 'price': 99.0},
        ],
    }
    if with_dates:
        payload['dates'] = [stamp.isoformat() for stamp in dates]
    store = SnapshotStore(str(root))
    record = store.publish({
        'name': name, 'kind': 'strategy', 'payload': payload,
        'metrics': {'sharpe': 1.5},
    })
    return store, record['version_id'], dates


def test_research_layer_build_from_snapshot(isolated):
    root = isolated / 'lab'
    _store, version_id, dates = _publish(root)
    layer = research_layer.load_snapshot_layer(
        str(root), version_id, chart_symbol='SHFE.rb2610')
    assert layer['snapshot_id'] == version_id
    assert layer['instrument'] == 'SHFE.rb2610'
    assert layer['timeframe'] == '1h'
    assert layer['period'] == '3600'
    assert layer['adjustment'] == 'none'
    assert layer['readonly'] is True
    assert layer['metrics']['sharpe'] == 1.5

    items = {item['key']: item for item in layer['items']}
    assert set(items) == {
        f'rl:{version_id}:equity', f'rl:{version_id}:benchmark',
        f'rl:{version_id}:drawdown', f'rl:{version_id}:trades'}
    equity = items[f'rl:{version_id}:equity']
    assert equity['overlay'] is False
    assert equity['pane'] == f'rl:{version_id}:equity'
    assert equity['source'] == f'research:{version_id}'
    assert equity['readonly'] is True
    stamps = [protocol.to_seconds(stamp) for stamp in dates]
    assert equity['data'][0] == [stamps[0], 100.0]
    assert equity['data'][-1] == [stamps[-1], 108.9]

    benchmark = items[f'rl:{version_id}:benchmark']
    assert benchmark['pane'] == equity['pane']
    assert benchmark['data'][0][1] == pytest.approx(100.0)

    drawdown = items[f'rl:{version_id}:drawdown']
    assert drawdown['pane'] == f'rl:{version_id}:drawdown'
    values = [point[1] for point in drawdown['data']]
    assert min(values) == pytest.approx(-10.0)
    assert values[-1] == pytest.approx(-1.0)

    trades = items[f'rl:{version_id}:trades']
    assert trades['kind'] == 'marker'
    assert trades['overlay'] is True
    assert trades['pane'] == 'main'
    assert len(trades['markers']) == 2
    assert trades['markers'][0]['up'] is True
    assert trades['markers'][0]['text'] == '2'
    assert trades['markers'][1]['up'] is False
    assert len(trades['shapeRows']) == 2

    assert research_layer.symbol_matches('SHFE.rb2610', 'rb2610_60')
    assert not research_layer.symbol_matches('SHFE.rb2610', 'DCE.au2612')
    assert research_layer.symbol_matches('', 'anything')


def test_research_layer_missing_dates_alignment(isolated):
    root = isolated / 'lab'
    store, version_id, _dates = _publish(root, with_dates=False)
    record = store.get(version_id)
    with pytest.raises(ValueError, match='时间轴'):
        research_layer.build_layer(record)
    frame_times = [1000, 2000, 3000, 4000, 5000, 6000]
    layer = research_layer.build_layer(record, frame_times=frame_times)
    equity = next(item for item in layer['items']
                  if item['key'].endswith(':equity'))
    assert [point[0] for point in equity['data']] == [2000, 3000, 4000,
                                                      5000, 6000]
    assert [point[1] for point in equity['data']] == [
        100.0, 110.0, 99.0, 99.0, 108.9]


def _desk():
    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.data_length = lambda: 500
    desk.feeds = []
    desk.futures = None
    desk._last_rows = {}
    desk._local_pages = {}
    desk._local_cell_names = {}
    desk._local_indicators = {}
    desk._local_overlays = {}
    desk._local_strategies = {}
    desk._local_runners = {}
    desk._local_strategy_of = {}
    desk._page_infos = {}
    desk._indicator_last_values = {}
    desk.local_store = lambda: SimpleNamespace(frame=lambda _name: None)
    desk.replay_symbols = set()
    return desk


def test_research_layer_command_apply_mismatch_and_layout(isolated):
    root = isolated / 'lab'
    _store, version_id, _dates = _publish(root)
    desk = _desk()
    desk.tabs['SHFE.rb2610'] = {
        'cycle': 60, 'indicators': [], 'feed': None,
        'layout': {'cols': 1, 'rows': 1, 'symbols': ['SHFE.rb2610'],
                   'cycles': [60],
                   'cells': [{'symbol': 'SHFE.rb2610', 'indicators': []}]},
    }
    desk._on_research_layer({
        'snapshot_id': version_id, 'symbol': 'SHFE.rb2610',
        'cell': 0, 'root': str(root)})
    info = desk.tabs['SHFE.rb2610']
    assert info['research_layers'][0]['snapshot_id'] == version_id
    patch = [p for p in desk.pushed
             if p.get('type') == 'indicator'][-1]
    keys = [item['key'] for item in patch['items']]
    assert f'rl:{version_id}:equity' in keys
    assert patch['researchLayers'][0]['snapshotId'] == version_id
    assert patch['researchLayers'][0]['visible'] is True

    # 保存布局：快照引用落盘；研究图层 key 不能混进指标列表 ✓
    desk._on_layout_save({
        'symbol': 'SHFE.rb2610', 'name': 'L1', 'cols': 1, 'rows': 1,
        'cycle': 60,
        'cells': [{'symbol': 'SHFE.rb2610', 'indicators': [
            {'key': f'rl:{version_id}:equity'}]}],
    })
    saved = user_prefs.find_layout('L1', scope='realtime')
    assert saved['cells'][0]['research']['snapshotId'] == version_id
    assert saved['cells'][0]['indicators'] == []

    # 清空内存态 → 应用布局按快照恢复（不重算）✓
    info.pop('research_layers', None)
    desk._push_cell0_bars = lambda symbol, info: True
    desk._push_cell_bars = lambda symbol, info: None
    desk._push_cell_indicators = lambda symbol, info: None
    desk._on_layout_apply({'key': 'L1', 'symbol': 'SHFE.rb2610'})
    info = desk.tabs['SHFE.rb2610']
    assert info['research_layers'][0]['snapshot_id'] == version_id
    patch = [p for p in desk.pushed
             if p.get('type') == 'indicator'][-1]
    assert any(item['key'] == f'rl:{version_id}:equity'
               for item in patch['items'])

    # 切标的 → 图层隐藏 + 提示 ✓
    desk._on_layout_sync({
        'symbol': 'SHFE.rb2610', 'cols': 1, 'rows': 1,
        'symbols': ['SHFE.au2612'], 'cycles': [60]})
    texts = [item.get('text', '') for item in desk.pushed
             if item.get('type') == 'toast']
    assert any('标的不匹配' in text and '研究图层已隐藏' in text
               for text in texts)
    payload = desk.indicator_payload('SHFE.rb2610')
    assert not any(str(item.get('key') or '').startswith('rl:')
                   for item in payload['items'])
    assert payload['researchLayers'][0]['visible'] is False
    assert '标的不匹配' in payload['researchLayers'][0]['reason']
    assert info['research_layers'][0]['snapshot_id'] == version_id


def test_research_layer_command_apply_from_run_id(isolated):
    root = isolated / 'lab'
    dates = pd.date_range('2026-01-01 09:00', periods=5, freq='1h')
    folder = root / 'generated' / 'Alpha'
    folder.mkdir(parents=True)
    artifact = folder / 'backtest.json'
    artifact.write_text(json.dumps({
        'dates': [int(stamp.timestamp()) for stamp in dates],
        'equity': [100.0, 110.0, 99.0, 99.0, 108.9],
        'returns': [0.0, 0.1, -0.1, 0.0, 0.1],
        'trades': [
            {'time': dates[1].isoformat(), 'side': 'buy', 'price': 110.0},
            {'time': dates[2].isoformat(), 'side': 'sell', 'price': 99.0},
        ],
    }), encoding='utf-8')
    record = Ledger(str(root)).record(
        'backtest', strategy='Alpha',
        data=[{'name': 'SHFE.rb2610', 'source': 'tests'}],
        artifacts=[str(artifact)], tags=['strategy-lab'])
    desk = _desk()
    desk.tabs['SHFE.rb2610'] = {
        'cycle': 60, 'indicators': [], 'feed': None,
        'layout': {'cols': 1, 'rows': 1, 'symbols': ['SHFE.rb2610'],
                   'cycles': [60],
                   'cells': [{'symbol': 'SHFE.rb2610', 'indicators': []}]},
    }
    desk._on_research_layer({
        'run_id': record.run_id, 'symbol': 'SHFE.rb2610',
        'cell': 0, 'root': str(root)})
    info = desk.tabs['SHFE.rb2610']
    version_id = info['research_layers'][0]['snapshot_id']
    assert version_id.startswith('SNP-')
    assert info['research_layers'][0]['instrument'] == 'SHFE.rb2610'
    keys = {item['key'] for item in info['research_layers'][0]['items']}
    assert keys == {f'rl:{version_id}:equity',
                    f'rl:{version_id}:drawdown',
                    f'rl:{version_id}:trades'}
    desc_patch = [p for p in desk.pushed
                  if p.get('type') == 'research_layers'][-1]
    assert desc_patch['items'][0]['snapshotId'] == version_id
    assert desc_patch['items'][0]['visible'] is True

    # 同一 run_id 再叠一次 → 复用快照，不重复写文件 ✓
    desk._on_research_layer({
        'run_id': record.run_id, 'symbol': 'SHFE.rb2610',
        'cell': 0, 'root': str(root)})
    assert info['research_layers'][0]['snapshot_id'] == version_id
    assert len(list((root / 'snapshots').glob('*.json'))) == 1

    # remove → 推送空图层列表 ✓
    desk._on_research_layer({
        'action': 'remove', 'snapshot_id': version_id,
        'symbol': 'SHFE.rb2610', 'cell': 0, 'root': str(root)})
    desc_patch = [p for p in desk.pushed
                  if p.get('type') == 'research_layers'][-1]
    assert desc_patch['items'] == []


def test_research_layer_local_apply_and_remove(isolated):
    root = isolated / 'lab'
    _store, version_id, _dates = _publish(
        root, instrument='DCE.pp2609')
    desk = _desk()
    page = 'local:1'
    desk._local_pages = {page: {0: 'pp2609_60'}}
    desk._local_cell_names = {0: 'pp2609_60'}
    desk._active_local_page = page
    desk._on_research_layer({
        'action': 'apply', 'local': True, 'page': page,
        'symbol': 'pp2609_60', 'cell': 0, 'root': str(root),
        'snapshot_id': version_id})
    bucket = desk._local_research_layers[page]
    assert bucket[0]['snapshot_id'] == version_id
    patch = [p for p in desk.pushed
             if p.get('type') == 'local_indicator'][-1]
    assert any(str(item.get('key') or '').startswith('rl:')
               for item in patch['items'])
    assert patch['researchLayers'][0]['visible'] is True

    desk._on_research_layer({
        'action': 'remove', 'local': True, 'page': page,
        'symbol': 'pp2609_60', 'cell': 0})
    assert page not in desk._local_research_layers
    patch = [p for p in desk.pushed
             if p.get('type') == 'local_indicator'][-1]
    assert not any(str(item.get('key') or '').startswith('rl:')
                   for item in patch['items'])
    assert patch['researchLayers'] == []


def test_local_layout_save_and_apply_restores_research(isolated):
    root = isolated / 'lab'
    _store, version_id, _dates = _publish(root, instrument='DCE.pp2609')
    desk = _desk()
    page = 'local:1'
    desk._local_pages = {page: {0: 'pp2609_60'}}
    desk._local_cell_names = {0: 'pp2609_60'}
    desk._active_local_page = page
    desk._on_research_layer({
        'action': 'apply', 'local': True, 'page': page,
        'symbol': 'pp2609_60', 'cell': 0, 'root': str(root),
        'snapshot_id': version_id})
    desk._on_layouts = lambda *args, **kwargs: None
    desk._on_local_layout = lambda *args, **kwargs: None
    desk._on_local_load = lambda payload: None
    desk.local_store = lambda: SimpleNamespace(
        items=lambda: [{'name': 'pp2609_60'}], frame=lambda _name: None)
    desk._on_layout_save({
        'local': True, 'page': page, 'symbol': 'pp2609_60',
        'name': 'LL1', 'cols': 1, 'rows': 1, 'cycle': 60,
        'cells': [{'symbol': 'pp2609_60', 'indicators': []}],
    })
    record = user_prefs.find_layout('LL1', scope='local')
    assert record['cells'][0]['research']['snapshotId'] == version_id

    desk._local_research_layers = {}
    desk._on_layout_apply({'local': True, 'key': 'LL1', 'page': page})
    assert desk._local_research_layers[page][0]['snapshot_id'] == version_id
    patch = [p for p in desk.pushed
             if p.get('type') == 'local_indicator'][-1]
    assert any(str(item.get('key') or '').startswith('rl:')
               for item in patch['items'])


def test_save_layout_takes_research_reference(isolated):
    record = user_prefs.save_layout(
        'ResearchLayout', 1, 1, 60,
        [{'symbol': 'SHFE.rb2610', 'indicators': [
            {'key': 'rl:SNP-x:equity'},
            {'key': 'pta_ma', 'params': {'length': 20}}],
          'research': {'snapshotId': 'SNP-x', 'instrument': 'SHFE.rb2610',
                       'timeframe': '1h', 'period': '3600'}}],
        scope='realtime')
    cell = record['cells'][0]
    assert cell['research']['snapshotId'] == 'SNP-x'
    assert [item['key'] for item in cell['indicators']] == ['pta_ma']
