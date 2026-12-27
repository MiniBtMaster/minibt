"""P0（续 18）：诊断包性能快照 / WS 快照补丁合帧 / 路由悬停预取。"""
from __future__ import annotations

import json
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'


def test_snapshot_patches_coalesce_last_wins():
    from minibt.desk.ws import coalesce_patches

    out = coalesce_patches([
        {'type': 'book', 'symbol': 'A', 'page': 'chart:A', 'bids': [1]},
        {'type': 'book', 'symbol': 'B', 'page': 'chart:B', 'bids': [2]},
        {'type': 'book', 'symbol': 'A', 'page': 'chart:A', 'bids': [3]},
        {'type': 'toast', 'text': 'x'},
        {'type': 'book', 'symbol': 'A', 'page': 'chart:A', 'bids': [4]},
    ])
    assert [item['type'] for item in out] == ['book', 'toast', 'book']
    books = {item['symbol']: item for item in out if item['type'] == 'book'}
    assert books['A']['bids'] == [4]
    assert books['B']['bids'] == [2]

    # 不同格 / 标的的挂单、持仓快照不能互相覆盖
    out = coalesce_patches([
        {'type': 'orders', 'symbol': 'P', 'cell': 0, 'items': [1]},
        {'type': 'orders', 'symbol': 'P', 'cell': 1, 'items': [2]},
        {'type': 'orders', 'symbol': 'P', 'cell': 0, 'items': [3]},
        {'type': 'position', 'symbol': 'P', 'cell': 0, 'long': {'volume': 1}},
        {'type': 'position', 'symbol': 'P', 'cell': 0, 'long': {'volume': 2}},
        {'type': 'risk', 'halted': False},
        {'type': 'risk', 'halted': True},
    ])
    orders = [p for p in out if p['type'] == 'orders']
    assert len(orders) == 2
    assert {p['cell']: p['items'] for p in orders} == {0: [3], 1: [2]}
    positions = [p for p in out if p['type'] == 'position']
    assert len(positions) == 1 and positions[0]['long']['volume'] == 2
    risks = [p for p in out if p['type'] == 'risk']
    assert len(risks) == 1 and risks[0]['halted'] is True


def test_client_perf_and_diagnostics_include_browser_waterfall(tmp_path):
    from minibt.desk import diagnostics
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    try:
        desk._on_client_perf({
            'longtask': {'p99_ms': 22.0, 'attributions': [
                {'source': 'ChartPage', 'ms': 40.0}]},
            'raf': {'p99_ms': 3.0},
            'patch': {'transport': {'p99_ms': 2.0},
                      'paint': {'p99_ms': 12.0}},
            'resources': [{'file': 'desk-chart-core.js',
                           'duration_ms': 18.5, 'decoded_kb': 361.0}],
            'chunks': [{'file': 'desk-chart-core.js (ordered)',
                        'count': 1, 'max_ms': 25.0, 'avg_ms': 25.0}],
            'fcp_ms': 180.0,
            'window_s': 5.0,
        })
        report = desk.perf_report()
        client = report['client']
        assert client['resources'][0]['file'] == 'desk-chart-core.js'
        assert client['chunks'][0]['avg_ms'] == 25.0
        assert client['longtask']['attributions'][0]['source'] == 'ChartPage'

        target = pathlib.Path(diagnostics.export_bundle(
            desk, str(tmp_path / 'diag.zip')))
        try:
            with zipfile.ZipFile(target) as archive:
                names = set(archive.namelist())
                assert 'diagnostics.json' in names
                assert 'perf.json' in names
                perf = json.loads(archive.read('perf.json').decode('utf-8'))
                assert perf['client']['chunks'][0]['file'].startswith(
                    'desk-chart-core.js')
                diag = json.loads(
                    archive.read('diagnostics.json').decode('utf-8'))
                assert diag['perf']['client']['resources'][0]['file'] == (
                    'desk-chart-core.js')
        finally:
            try:
                target.unlink()
            except OSError:
                pass
    finally:
        desk.close()


def test_diagnostics_export_flushes_client_perf_before_export():
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    assert "cmd === 'diagnostics_export'" in app
    assert "cmd: 'client_perf', payload: clientPerfSnapshot(false)" in app
    diag = (ROOT / 'minibt' / 'desk' / 'diagnostics.py').read_text(
        encoding='utf-8')
    assert "data['perf'] = mask(dict(report()))" in diag
    assert "archive.writestr('perf.json'" in diag


def test_perf_summary_extracts_bottlenecks(tmp_path):
    from minibt.desk import diagnostics

    payload = {
        'ok': True,
        'uptime_s': 12.3,
        'stats': {
            'tick.total': {'count': 10, 'p50_ms': 5.0, 'p95_ms': 18.0,
                           'p99_ms': 28.0, 'max_ms': 40.0, 'avg_ms': 7.0},
            'tick.book': {'count': 10, 'p50_ms': 2.0, 'p95_ms': 9.0,
                          'p99_ms': 15.0, 'max_ms': 20.0, 'avg_ms': 3.0},
            'tick.kline': {'count': 10, 'p50_ms': 1.0, 'p95_ms': 3.0,
                           'p99_ms': 4.0, 'max_ms': 5.0, 'avg_ms': 1.5},
            'event_loop.lag': {'count': 10, 'p99_ms': 8.0, 'max_ms': 12.0},
        },
        'market_pump': {'running': True, 'calls': 20, 'errors': 0},
        'workers': {'compute': {'alive': True}},
        'client': {
            'fcp_ms': 160.0,
            'window_s': 5.0,
            'longtask': {'p99_ms': 42.0, 'max_ms': 60.0,
                         'attributions': [{'source': 'ChartPage',
                                           'ms': 50.0}]},
            'raf': {'p99_ms': 3.0},
            'patch': {'paint': {'p99_ms': 10.0, 'max_ms': 20.0}},
            'chunks': [{'file': 'desk-chart-core.js', 'count': 1,
                        'max_ms': 30.0, 'avg_ms': 20.0}],
            'resources': [{'file': 'a.js', 'duration_ms': 12.0,
                           'decoded_kb': 3.0}],
        },
    }
    target = tmp_path / 'diag.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('perf.json', json.dumps(payload))
    summary = diagnostics.summarize_perf(str(target))
    assert summary['tick']['total']['p99_ms'] == 28.0
    assert [row['name'] for row in summary['tick']['slowest'][:2]] == [
        'tick.total', 'tick.book']
    assert summary['client']['slowest_chunks'][0]['file'] == (
        'desk-chart-core.js')
    assert summary['client']['longtask']['attributions'][0]['source'] == (
        'ChartPage')
    text = diagnostics.format_perf_summary(summary)
    assert 'tick.total' in text and 'desk-chart-core.js' in text
    assert 'ChartPage' in text and 'tick.book' in text
    script = (ROOT / '_ab_shell' / 'diagnose_perf.py').read_text(
        encoding='utf-8')
    assert 'summarize_perf' in script and 'latest_bundle' in script


def test_route_hover_prefetch_wiring():
    lazy = (DESK / 'lazy-page.ts').read_text(encoding='utf-8')
    assert 'prefetchPageStyle' in lazy
    assert 'prefetchPageAssets' in lazy
    assert 'data-desk-prefetch-style' in lazy
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    for chunk in ('desk-tv.js', 'desk-pi.js', 'desk-info.js', 'desk-lab.js',
                  'desk-settings.js'):
        assert f"prefetchPageAssets('{chunk}')" in app, chunk
    assert "page.element.addEventListener('pointerover'" in app
    assert "gear.addEventListener('pointerenter'" in app
    menu = (DESK / 'menu.ts').read_text(encoding='utf-8')
    assert 'prefetch?: () => void;' in menu
    assert 'item.prefetch?.()' in menu
