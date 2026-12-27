"""B3 品种主数据 / 身份连续性：别名映射、查重、改名链、复权审计 ✓"""
from __future__ import annotations

import json
import pathlib

import pandas as pd
import pytest

from minibt.desk import user_prefs
from minibt.desk.adjust import adjust_audit, apply_adjust_audited
from minibt.desk.instruments import (
    InstrumentConflictError, InstrumentError, InstrumentRegistry,
)


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_INSTRUMENTS',
                       str(tmp_path / 'instruments.json'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    from minibt.desk import local_data
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE',
                        str(tmp_path / 'state.json'))
    from minibt.data import tools as _tools
    monkeypatch.setattr(_tools, 'external_paths', lambda: [])
    monkeypatch.setattr(_tools, 'add_external', lambda *a, **k: None)
    yield tmp_path
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None


def _write_csv(path, *, symbol='DCE.l2609', rows=3, factor=True):
    times = pd.date_range('2026-04-20 09:00', periods=rows, freq='1min')
    data = {
        'datetime': times,
        'open': [10.0] * rows, 'high': [11.0] * rows,
        'low': [9.0] * rows, 'close': [10.0] * rows,
        'volume': [1] * rows, 'symbol': [symbol] * rows,
        'duration': [60] * rows, 'price_tick': [1.0] * rows,
    }
    if factor:
        data['adj_factor'] = [1.0 + 0.5 * index for index in range(rows)]
    pd.DataFrame(data).to_csv(path, index=False)
    return path


# ------------------------------------------------------------ 主数据基础
def test_upsert_auto_id_and_persistence(isolated):
    registry = InstrumentRegistry()
    record = registry.upsert({
        'real_symbol': 'DCE.l2609', 'name': '塑料2609',
        'aliases': ['l2609'], 'local_names': 'l2609_60, l2609_300',
        'adjust': {'source': 'csv', 'mode': 'qfq'},
    })
    assert record['id'] == 'DCE.l2609'
    assert record['exchange'] == 'DCE'
    assert record['code'] == 'l2609'
    assert record['market'] == 'futures'
    assert record['local_names'] == ['l2609_60', 'l2609_300']
    assert record['status'] == 'active'

    fresh = InstrumentRegistry()
    resolved = fresh.resolve('L2609')
    assert resolved['ok'] is True
    assert resolved['id'] == 'DCE.l2609'
    assert resolved['record']['name'] == '塑料2609'
    assert resolved['record']['adjust']['mode'] == 'qfq'

    # 不带 id 用 real_symbol 更新同一条记录（别名保留）✓
    updated = fresh.upsert({'real_symbol': 'DCE.l2609', 'name': '塑料2609新'})
    assert updated['id'] == 'DCE.l2609'
    assert updated['name'] == '塑料2609新'
    assert updated['aliases'] == ['l2609']

    # 模板只保留稳定字段集合
    for key in ('id', 'real_symbol', 'aliases', 'local_names', 'status',
                'renamed_to', 'contracts', 'adjust', 'updated_at'):
        assert key in updated


def test_search_and_explicit_id(isolated):
    registry = InstrumentRegistry()
    registry.upsert({'id': 'SSE.600000', 'name': '浦发银行',
                     'aliases': ['pfyh', '600000']})
    registry.upsert({'id': 'DCE.l2609', 'name': '塑料2609',
                     'aliases': ['l2609'], 'local_names': ['l2609_60']})
    assert registry.resolve('pfyh')['id'] == 'SSE.600000'
    assert registry.resolve('600000')['id'] == 'SSE.600000'
    assert registry.resolve('600000')['matched_by'] == 'aliases'
    hits = registry.search('塑料')
    assert hits and hits[0]['record']['id'] == 'DCE.l2609'
    assert hits[0]['matched_by'] == 'name'
    assert registry.search('l2609_60')[0]['record']['id'] == 'DCE.l2609'
    assert registry.resolve('missing')['ok'] is False


def test_conflicts_and_audit(isolated):
    registry = InstrumentRegistry()
    registry.upsert({'real_symbol': 'DCE.l2609',
                     'aliases': ['l2609'], 'local_names': ['l2609_60']})
    with pytest.raises(InstrumentConflictError) as caught:
        registry.upsert({'id': 'DCE.l2701', 'real_symbol': 'DCE.l2701',
                         'aliases': ['l2609']})
    assert caught.value.conflicts
    registry.upsert({'id': 'DCE.l2701', 'real_symbol': 'DCE.l2701'})
    with pytest.raises(InstrumentConflictError):
        registry.link_local('l2609_60', 'DCE.l2701')
    record = registry.link_local('l2609_60', 'DCE.l2701', replace=True)
    assert 'l2609_60' in record['local_names']
    old = registry.resolve('DCE.l2609')['record']
    assert 'l2609_60' not in old['local_names']
    assert registry.unlink_local('l2609_60')['removed_from'] == ['DCE.l2701']

    # 手工写坏映射文件 → 查重 / 未绑定本地文件审计 ✓
    path = pathlib.Path(registry.path)
    data = json.loads(path.read_text(encoding='utf-8'))
    data['instruments']['DCE.l2701']['real_symbol'] = 'DCE.l2609'
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    audit = InstrumentRegistry().audit(local_names=['l2609_60'])
    assert audit['ok'] is False
    assert any(row['token'].lower() == 'dce.l2609'
               for row in audit['duplicates'])
    assert 'l2609_60' in audit['orphan_local_names']


def test_rename_continuity_and_cycle_guard(isolated):
    registry = InstrumentRegistry()
    registry.upsert({'id': 'OLD', 'name': '旧名',
                     'aliases': ['old_code'], 'local_names': ['old_60']})
    registry.upsert({'id': 'NEW', 'name': '新名', 'aliases': ['new_code']})
    result = registry.rename('OLD', 'NEW', effective_date='2026-01-01')
    assert result['old']['status'] == 'renamed'
    assert result['old']['renamed_to'] == 'NEW'
    assert result['old']['valid_to'] == '2026-01-01'

    for query in ('OLD', 'old_code', 'old_60', '旧名'):
        hit = registry.resolve(query)
        assert hit['ok'] is True
        assert hit['id'] == 'NEW'
        assert hit['renamed'] is True
        assert hit['chain'] == ['OLD', 'NEW']
    assert registry.local_names_for('OLD') == ['old_60']
    assert registry.local_names_for('NEW') == ['old_60']
    assert registry.resolve('NEW')['id'] == 'NEW'

    with pytest.raises(InstrumentError):
        registry.rename('NEW', 'NEW')
    with pytest.raises(InstrumentError):
        registry.rename('OLD', 'MISSING')

    registry.upsert({'id': 'C1', 'real_symbol': 'X.C1'})
    registry.upsert({'id': 'C2', 'real_symbol': 'X.C2'})
    registry.upsert({'id': 'C1', 'renamed_to': 'C2'})
    with pytest.raises(InstrumentError):
        registry.upsert({'id': 'C2', 'renamed_to': 'C1'})
    assert registry.audit()['rename_cycles'] == []


def test_adjust_audit_csv_and_sidecar(isolated):
    frame = pd.DataFrame({
        'datetime': pd.date_range('2024-01-01', periods=3, freq='D'),
        'open': [10.0, 10.0, 10.0], 'high': [10.0, 10.0, 10.0],
        'low': [10.0, 10.0, 10.0], 'close': [10.0, 10.0, 10.0],
        'volume': [1, 1, 1], 'adj_factor': [1.0, 1.5, 2.0],
    })
    adjusted, audit = apply_adjust_audited(frame, 'qfq')
    assert audit['mode'] == 'qfq'
    assert audit['available'] is True and audit['applied'] is True
    assert audit['source'] == 'csv'
    assert audit['factor_column'] == 'adj_factor'
    assert audit['first_factor'] == 1.0
    assert audit['last_factor'] == 2.0
    assert audit['base_factor'] == 2.0
    assert audit['ratio_first'] == 0.5
    assert audit['ratio_last'] == 1.0
    assert adjusted['close'].iloc[0] == 5.0
    assert adjusted['close'].iloc[-1] == 10.0
    assert frame['close'].iloc[0] == 10.0          # 原 frame 不变 ✓

    hfq, audit_hfq = apply_adjust_audited(frame, 'hfq')
    assert audit_hfq['ratio_last'] == 2.0
    assert hfq['close'].iloc[-1] == 20.0
    _none, audit_none = apply_adjust_audited(frame, 'none')
    assert audit_none['applied'] is False
    assert audit_none['ratio_first'] == 1.0

    csv_path = isolated / 'side.csv'
    frame.drop(columns=['adj_factor']).to_csv(csv_path, index=False)
    (isolated / 'side.adjust.json').write_text(json.dumps({
        'factors': [{'date': '2024-01-02', 'factor': 2.0}],
    }), encoding='utf-8')
    side_audit = adjust_audit(pd.read_csv(csv_path), path=str(csv_path),
                              mode='qfq')
    assert side_audit['available'] is True
    assert side_audit['source'] == 'sidecar'
    assert side_audit['sidecar_events'] == 1
    assert side_audit['first_date'] == '2024-01-02'
    assert side_audit['last_factor'] == 2.0


# ------------------------------------------------------------ LocalStore / 实验页
def test_local_store_instrument_link_alias_and_adjust_audit(isolated):
    from minibt.desk import local_data

    folder = isolated / 'csvs'
    folder.mkdir()
    _write_csv(folder / 'my_l60.csv', symbol='DCE.l2609')
    store = local_data.LocalStore()
    store.add_folder(str(folder))

    registry = store.instruments()
    registry.upsert({
        'real_symbol': 'DCE.l2609', 'name': '塑料2609',
        'aliases': ['l2609'], 'local_names': ['my_l60'],
    })
    registry.upsert({'id': 'DCE.l2701', 'real_symbol': 'DCE.l2701',
                     'name': '塑料2701'})
    registry.rename('DCE.l2609', 'DCE.l2701', effective_date='2026-01-01')

    item = next(row for row in store.items() if row['name'] == 'my_l60')
    assert item['instrument_id'] == 'DCE.l2701'
    assert item['real_symbol'] == 'DCE.l2701'
    assert item['instrument_name'] == '塑料2701'
    assert item['instrument_renamed_from'] == 'DCE.l2609'
    assert item['instrument_aliases'] == ['l2609']

    for query in ('l2609', 'DCE.l2609', 'DCE.l2701', 'my_l60'):
        assert store.resolve_name(query) == 'my_l60'
    assert store.path_of('l2609') == str(folder / 'my_l60.csv')
    assert len(store.frame('l2609')) == 3
    info = store.info('l2609')
    assert info['name'] == 'my_l60'
    assert info['resolved_from'] == 'l2609'
    assert info['instrument_id'] == 'DCE.l2701'

    audit = store.adjust_audit('my_l60', adjust='qfq')
    assert audit['available'] is True
    assert audit['source'] == 'csv'
    assert audit['applied'] is True
    assert audit['ratio_first'] == 0.5
    assert audit['ratio_last'] == 1.0


def test_research_alias_path_and_lab_local_data(isolated, monkeypatch):
    from minibt.desk import lab_api, local_data, research

    folder = isolated / 'csvs'
    folder.mkdir()
    csv_path = _write_csv(folder / 'my_l60.csv', symbol='DCE.l2609')
    store = local_data.LocalStore()
    store.add_folder(str(folder))
    registry = store.instruments()
    registry.upsert({'real_symbol': 'DCE.l2609', 'name': '塑料2609',
                     'aliases': ['l2609'], 'local_names': ['my_l60']})

    from minibt.data import tools as _tools
    monkeypatch.setattr(
        _tools, 'get_csv_path',
        lambda name: str(csv_path) if str(name) == 'my_l60' else '')
    assert research._local_data_path('l2609') == str(csv_path)

    payload = lab_api.local_data({})
    row = next(item for item in payload['items']
               if item['name'] == 'my_l60')
    assert row['instrument_id'] == 'DCE.l2609'
    assert row['real_symbol'] == 'DCE.l2609'
    assert row['instrument_name'] == '塑料2609'
    assert row['aliases'] == ['l2609']
    assert any(item['id'] == 'DCE.l2609'
               for item in payload['instruments'])
    assert 'duplicates' in payload['instrument_audit']


# ------------------------------------------------------------ Desk 命令
def _desk(tmp_path, monkeypatch):
    from minibt.desk.app import Desk
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path))
    desk = Desk(offline=True, log_to_stdout=False)
    desk.log_to_ui = True
    desk._booted = True
    desk._sent = []
    desk.sender = desk._sent.append
    return desk


def _patches(desk):
    out = []
    for script in getattr(desk, '_sent', []):
        try:
            out.append(json.loads(script[script.index('(') + 1:
                                        script.rindex(')')]))
        except Exception:                                    # noqa: BLE001 S112
            continue
    return out


def test_desk_instrument_commands(isolated, monkeypatch):
    desk = _desk(isolated, monkeypatch)
    try:
        desk._on_instruments({})
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'instruments']
        assert patches and patches[-1]['snapshot']['count'] == 0

        desk._on_instrument_save({
            'id': 'DCE.l2609', 'real_symbol': 'DCE.l2609',
            'name': '塑料2609', 'aliases': 'l2609',
            'local_names': 'l2609_60'})
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'instruments']
        assert patches[-1]['ok'] is True
        assert patches[-1]['result']['record']['id'] == 'DCE.l2609'
        assert patches[-1]['snapshot']['count'] == 1

        desk._on_instrument_save({'id': 'DCE.l2701',
                                  'real_symbol': 'DCE.l2701',
                                  'name': '塑料2701'})
        desk._on_instrument_link_local({
            'local_name': 'l2701_60', 'instrument_id': 'DCE.l2701'})
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'instruments']
        assert patches[-1]['ok'] is True
        assert patches[-1]['result']['record']['id'] == 'DCE.l2701'

        desk._on_instrument_rename({
            'old': 'DCE.l2609', 'new': 'DCE.l2701',
            'date': '2026-01-01'})
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'instruments']
        assert patches[-1]['ok'] is True
        assert patches[-1]['result']['old']['renamed_to'] == 'DCE.l2701'
        assert patches[-1]['snapshot']['audit']['ok'] is True

        desk._on_instrument_resolve({'query': 'l2609'})
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'instruments']
        result = patches[-1]['result']
        assert result['ok'] is True
        assert result['id'] == 'DCE.l2701'
        assert result['renamed'] is True
        assert 'l2609_60' in result['local_names']

        desk._on_instrument_save({
            'id': 'DCE.l2701', 'aliases': 'l2609'})
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'instruments']
        assert patches[-1]['ok'] is False
        assert patches[-1]['result']['conflicts']
    finally:
        desk.close()
