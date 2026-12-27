"""Wave 7：派生数据 sidecar 生态（导入 / 生成 / 缺失提示 / provider 保护）✓"""
from __future__ import annotations

import os
import pathlib

from minibt.desk import datahub
from minibt.desk import derived
from minibt.desk import security
from minibt.desk.app import Desk

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK_TS = ROOT / 'jslib' / 'src' / 'desk'


def _write_main(path, stamps):
    lines = ['datetime,open,high,low,close,volume']
    for index, stamp in enumerate(stamps):
        lines.append(f'{stamp},{100 + index},{101 + index},{99 + index},'
                     f'{100.5 + index},{10 + index}')
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def test_scan_sidecars_reports_fields_and_missing(tmp_path):
    main = tmp_path / 'demo_60.csv'
    stamps = [1704067200 + index * 60 for index in range(4)]
    _write_main(main, stamps)
    (tmp_path / 'demo_60.open_interest.csv').write_text(
        'datetime,open_interest\n'
        + '\n'.join(f'{stamp}, {20 + index}'
                    for index, stamp in enumerate(stamps)) + '\n',
        encoding='utf-8')
    rows = derived.scan_sidecars([str(tmp_path)])
    assert len(rows) == 1
    row = rows[0]
    assert row['name'] == 'demo_60'
    assert 'open_interest' in row['sidecar_fields']
    assert 'funding_rate' in row['missing']
    assert row['sidecars']['open_interest'].endswith(
        'demo_60.open_interest.csv')
    # DataCatalog / Library 不应把 sidecar 当成独立数据集重复列出
    catalog = datahub.DataCatalog([str(tmp_path)], recursive=False)
    assert [os.path.basename(path) for path in catalog.files()] == [
        'demo_60.csv']
    # 表头缓存按 mtime / size 失效
    main.write_text(
        'datetime,open,high,low,close,volume,open_interest\n'
        '1704067200,1,2,3,4,5,99\n', encoding='utf-8')
    refreshed = derived.scan_sidecars([str(tmp_path)])[0]
    assert 'open_interest' in refreshed['sidecar_fields']
    assert 'open_interest' not in refreshed['missing']


def test_import_sidecar_writes_readable_derived_field(tmp_path):
    main = tmp_path / 'demo_60.csv'
    stamps = [1704067200 + index * 60 for index in range(3)]
    _write_main(main, stamps)
    source = tmp_path / 'oi_source.csv'
    source.write_text(
        'date,oi\n'
        '2024-01-01 09:00:00, 11\n'
        '2024-01-01 09:01:00, 12\n'
        '2024-01-01 09:02:00, 13\n',
        encoding='utf-8')
    result = derived.import_sidecar(str(main), 'open_interest',
                                    str(source))
    assert result['ok'] is True
    assert result['field'] == 'open_interest' and result['rows'] == 3
    sidecar = derived.existing_sidecar(str(main), 'open_interest')
    assert sidecar and pathlib.Path(sidecar).is_file()
    loaded = security._derived_sidecar(str(main), 'open_interest')
    assert loaded is not None
    assert loaded['values'] == [11.0, 12.0, 13.0]
    # 错误路径
    assert derived.import_sidecar(str(main), 'open_interest',
                                  str(tmp_path / 'missing.csv'))['ok'] is False
    assert derived.write_sidecar(str(main), 'unknown', [(1, 2)])['ok'] is False
    assert derived.write_sidecar(str(tmp_path / 'missing.csv'),
                                 'open_interest', [(1, 2)])['ok'] is False


def test_external_provider_requires_network_and_paid_confirmation(tmp_path):
    main = tmp_path / 'demo_60.csv'
    _write_main(main, [1704067200, 1704067260])
    calls = []

    def fetcher(symbol, field, start='', end=''):
        calls.append((symbol, field))
        return [(1704067200, 30.0), (1704067260, 31.0)]

    registered = derived.register_provider(
        'fake-paid', fetcher, billing='paid', requires_network=True)
    assert registered['ok'] is True
    try:
        denied = derived.generate_sidecar(
            str(main), 'open_interest', 'fake-paid')
        assert denied['ok'] is False and denied.get('need_network') is True
        assert calls == []
        need_paid = derived.generate_sidecar(
            str(main), 'open_interest', 'fake-paid', allow_network=True)
        assert need_paid['ok'] is False
        assert need_paid.get('need_confirm_paid') is True
        assert calls == []
        ok = derived.generate_sidecar(
            str(main), 'open_interest', 'fake-paid',
            allow_network=True, confirm_paid=True, symbol='DEMO')
        assert ok['ok'] is True and ok['rows'] == 2
        assert calls == [('DEMO', 'open_interest')]
        missing = derived.generate_sidecar(
            str(main), 'open_interest', 'not-registered')
        assert missing['ok'] is False
    finally:
        assert derived.unregister_provider('fake-paid') is True


def test_akshare_provider_is_optional_and_network_guarded(tmp_path):
    names = {item['name'] for item in derived.providers()}
    assert 'akshare' in names
    info = next(item for item in derived.providers()
                if item['name'] == 'akshare')
    assert info['requires_network'] is True
    main = tmp_path / 'demo.csv'
    _write_main(main, [1704067200])
    blocked = derived.generate_sidecar(
        str(main), 'open_interest', 'akshare')
    assert blocked['ok'] is False and blocked.get('need_network') is True


def test_desk_sidecar_status_and_frontend_wiring(tmp_path):
    main = tmp_path / 'demo_60.csv'
    _write_main(main, [1704067200, 1704067260])

    class _Hub:
        folders = [str(tmp_path)]

    desk = Desk.__new__(Desk)
    pushed = []
    desk.push = lambda patch: pushed.append(patch)
    desk.push_log = lambda *a, **k: None
    desk.datahub_view = lambda: _Hub()
    desk._on_datahub_sidecar({'action': 'status'})
    patches = [item for item in pushed
               if item.get('type') == 'datahub_sidecar']
    assert patches and patches[-1]['ok'] is True
    assert patches[-1]['items'][0]['name'] == 'demo_60'
    assert any(item['name'] == 'akshare'
               for item in patches[-1]['providers'])

    suite = (DESK_TS / 'suite-pages.ts').read_text(encoding='utf-8')
    assert '派生数据 Sidecar' in suite
    assert 'datahub_sidecar' in suite
    assert 'renderSidecars(' in suite
    assert 'dh-sidecar-network' in suite
    assert 'dh-sidecar-paid' in suite
    assert 'allow_network' in suite
    assert 'confirm_paid' in suite
