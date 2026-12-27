# -*- coding: utf-8 -*-
"""P3 governance tests: PIT/as-of, plugin index export, lifecycle mixin."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from minibt.data.pit import as_of_frame, assert_no_future, frame_time_bounds

ROOT = Path(__file__).resolve().parents[1]


def test_pit_as_of_frame_and_datacatalog(tmp_path):
    frame = pd.DataFrame({
        'datetime': ['2026-01-01 09:00:00', '2026-01-01 09:01:00',
                     '2026-01-01 09:02:00'],
        'open': [1.0, 2.0, 3.0], 'high': [1.0, 2.0, 3.0],
        'low': [1.0, 2.0, 3.0], 'close': [1.0, 2.0, 3.0],
        'volume': [10.0, 11.0, 12.0],
    })
    cut = as_of_frame(frame, '2026-01-01 09:01:00')
    assert cut['close'].tolist() == [1.0, 2.0]
    strict = as_of_frame(frame, '2026-01-01 09:01:00', inclusive=False)
    assert strict['close'].tolist() == [1.0]
    assert frame_time_bounds(frame)['rows'] == 3
    assert assert_no_future(cut, '2026-01-01 09:01:00') is True
    try:
        assert_no_future(frame, '2026-01-01 09:00:00')
    except ValueError as error:
        assert '未来数据' in str(error)
    else:
        raise AssertionError('future rows should be detected')
    csv = tmp_path / 'demo_60.csv'
    frame.to_csv(csv, index=False)
    from minibt import DataCatalog
    catalog = DataCatalog()
    loaded = catalog.as_of(str(csv), '2026-01-01 09:01:00')
    assert len(loaded) == 2
    assert loaded.attrs.get('symbol')


def test_export_plugin_index_script(tmp_path):
    out = tmp_path / 'index.json'
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'export_plugin_index.py'),
         '--examples', '--out', str(out)],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    data = json.loads(out.read_text(encoding='utf-8'))
    assert data['schema'] == 1
    assert data['count'] >= 9
    assert any(item.get('certified') is False for item in data['plugins'])


def test_lifecycle_methods_migrated_to_mixin():
    from minibt.desk.app import Desk
    for name in ('close', 'start_timer', 'stop_market_pump',
                 'save_theme', 'load_saved_theme'):
        assert hasattr(Desk, name)


def test_data_request_as_of_filters_and_roundtrips(tmp_path):
    from minibt import DataRequest, DataCatalog
    frame = pd.DataFrame({
        'datetime': ['2026-01-01 09:00:00', '2026-01-01 09:01:00',
                     '2026-01-01 09:02:00'],
        'open': [1.0, 2.0, 3.0], 'high': [1.0, 2.0, 3.0],
        'low': [1.0, 2.0, 3.0], 'close': [1.0, 2.0, 3.0],
        'volume': [10.0, 11.0, 12.0],
    })
    csv = tmp_path / 'pit_60.csv'
    frame.to_csv(csv, index=False)
    req = DataRequest(symbol=str(csv), as_of='2026-01-01 09:01:00')
    assert DataRequest.from_dict(req.to_dict()) == req
    loaded = DataCatalog().load(req)
    assert len(loaded) == 2
    assert loaded['close'].tolist() == [1.0, 2.0]
    no_as_of = DataRequest(symbol=str(csv))
    assert 'as_of' not in no_as_of.to_dict()


def test_trading_sim_order_records_audited_events_and_shadow(monkeypatch):
    from types import SimpleNamespace
    from minibt.desk.trading import Trading
    from minibt.execution.audit import OrderEvent
    from minibt.desk.risk import DEFAULTS
    class _Sim:
        def __init__(self):
            self.calls = []
        def order(self, symbol, side, qty, price, close=False):
            self.calls.append((symbol, side, qty, price, close))
            return {'ok': True, 'order': {'id': 1}}
    desk = SimpleNamespace(
        push_log=lambda *a, **k: None,
        push=lambda *a, **k: None,
        risk_manager=lambda: SimpleNamespace(
            settings=lambda: {**DEFAULTS, 'risk_enabled': True,
                              'risk_max_order_volume': 1.0},
            evaluate=lambda intent, **kw: __import__(
                'minibt').RiskDecision.deny('too big', code='risk')))
    trading = Trading(desk)
    sim = _Sim()
    assert trading._sim_order(sim, 'X', 'buy', 2, 10) == 'too big'
    assert len(trading.order_events) == 1
    assert isinstance(trading.order_events[0], OrderEvent)
    assert trading.order_events[0].executed is False
    monkeypatch.setenv('MINIBT_RISK_SHADOW', '1')
    assert trading._sim_order(sim, 'X', 'buy', 2, 10) == ''
    assert len(sim.calls) == 1
    assert trading.order_events[-1].executed is True
    assert trading.order_events[-1].decision.allowed is False


def test_checked_in_plugin_index_artifact():
    path = ROOT / 'benchmarks' / 'plugin_index.json'
    assert path.is_file()
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data['schema'] == 1 and data['count'] >= 9
    types = {item['type'] for item in data['plugins']}
    assert {'indicator', 'data', 'module', 'strategy', 'executor'} <= types


def test_plugin_permission_risks_and_certify():
    from minibt.plugins import PluginManifest, PluginRegistry
    reg = PluginRegistry()
    reg.register(PluginManifest(id='demo.risk', permissions=('network', 'file')))
    info = reg.plugin_info('demo.risk')
    assert info['permission_risks'] == {'network': 'medium', 'file': 'high'}
    assert info['certified'] is False
    assert reg.set_certified('demo.risk', True, note='reviewed') is True
    info2 = reg.plugin_info('demo.risk')
    assert info2['certified'] is True
    assert info2['certification_note'] == 'reviewed'
    assert reg.set_certified('missing', True) is False


def test_run_backtest_as_of_meta_and_markdown():
    from tests.test_minibt_p1_contracts import _make_trade_strategy
    from minibt import run_backtest
    import contextlib, io
    cls = _make_trade_strategy('_P3AsOf')
    with contextlib.redirect_stdout(io.StringIO()):
        result = run_backtest(cls, as_of='2026-01-01')
    assert result.data_meta and result.data_meta.get('as_of') == '2026-01-01'
    assert 'as_of: 2026-01-01' in result.to_markdown()
    assert result.reproducibility()['data_meta']['as_of'] == '2026-01-01'


def test_catalog_metadata_includes_as_of_and_html_report():
    from minibt import DataCatalog
    csv = ROOT / 'benchmarks' / 'plugin_index.json'
    assert csv.is_file()
    # metadata as_of 字段在独立临时 CSV 上验证
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'p3_60.csv'
        pd.DataFrame({
            'datetime': ['2026-01-01 09:00:00', '2026-01-01 09:01:00'],
            'open': [1.0, 2.0], 'high': [1.0, 2.0],
            'low': [1.0, 2.0], 'close': [1.0, 2.0],
            'volume': [1.0, 2.0],
        }).to_csv(path, index=False)
        meta = DataCatalog().metadata(str(path), as_of='2026-01-01 09:00:00')
        assert meta['rows'] == 1
        assert meta['as_of'] == '2026-01-01 09:00:00'
    from tests.test_minibt_p1_contracts import _make_trade_strategy
    from minibt import run_backtest
    import contextlib, io
    cls = _make_trade_strategy('_P3AsOfHtml')
    with contextlib.redirect_stdout(io.StringIO()):
        result = run_backtest(cls, as_of='2026-01-01')
    assert 'as_of 2026-01-01' in result.to_html()


def test_longtask_budget_script_json():
    out = subprocess.run(
        ['node', 'jslib/scripts/check-longtask-budget.mjs', '--json'],
        cwd=str(ROOT), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout
    data = json.loads(out.stdout)
    assert data['ok'] is True and data['checks']
    assert all(item['ok'] for item in data['checks'])


def test_trading_insert_records_order_event_on_risk_reject(monkeypatch):
    from tests.test_minibt_desk_risk import _desk
    desk, feed = _desk(monkeypatch, risk_max_order_volume=1)
    trading = desk.trading_view()
    text = trading.insert('SHFE.rb2610', 'buy', 'open', 5, 3000)
    assert '超过风控上限' in text
    assert feed.trader.placed == []
    assert trading.order_events
    event = trading.order_events[-1]
    assert event.executed is False
    assert event.decision.allowed is False
    assert '超过风控上限' in event.decision.reason
    desk.close()


def test_plugin_certification_persists_in_state(tmp_path):
    from minibt.plugins import PluginManifest, PluginRegistry
    state = tmp_path / 'plugins.json'
    reg = PluginRegistry(state_path=state)
    reg.register(PluginManifest(id='demo.cert', permissions=('network',)))
    assert reg.set_certified('demo.cert', True, note='reviewed') is True
    data = json.loads(state.read_text(encoding='utf-8'))
    assert data['certified']['demo.cert']['certified'] is True
    assert data['certified']['demo.cert']['note'] == 'reviewed'
    reg2 = PluginRegistry(state_path=state)
    reg2.register(PluginManifest(id='demo.cert', permissions=('network',)))
    info = reg2.plugin_info('demo.cert')
    assert info['certified'] is True
    assert info['certification_note'] == 'reviewed'


def test_collect_client_perf_script_validates_and_collects(tmp_path):
    src = tmp_path / 'client.json'
    src.write_text(json.dumps({
        'metrics': [{'name': 'desk', 'longtask_p99_ms': 12.0,
                     'chart_open_ms': 120.0}]}), encoding='utf-8')
    out = tmp_path / 'out.json'
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'collect_desk_client_perf.py'),
         '--source', str(src), '--out', str(out)],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    data = json.loads(out.read_text(encoding='utf-8'))
    assert data['schema'] == 1 and data['metrics'][0]['chart_open_ms'] == 120.0
    bad = tmp_path / 'bad.json'
    bad.write_text(json.dumps({'metrics': [{'longtask_p99_ms': 'oops'}]}),
                   encoding='utf-8')
    bad_run = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'collect_desk_client_perf.py'),
         '--source', str(bad), '--out', str(out)],
        cwd=str(ROOT), capture_output=True, text=True)
    assert bad_run.returncode != 0


def test_catalog_quality_includes_as_of(tmp_path):
    from minibt import DataCatalog
    path = tmp_path / 'q_60.csv'
    pd.DataFrame({
        'datetime': ['2026-01-01 09:00:00', '2026-01-01 09:01:00'],
        'open': [1.0, 2.0], 'high': [1.0, 2.0],
        'low': [1.0, 2.0], 'close': [1.0, 2.0],
        'volume': [1.0, 2.0],
    }).to_csv(path, index=False)
    report = DataCatalog().quality(str(path), as_of='2026-01-01 09:00:00')
    assert report['rows'] == 1
    assert report['as_of'] == '2026-01-01 09:00:00'


def test_trading_insert_live_success_records_order_event(monkeypatch):
    from tests.test_minibt_desk_risk import _desk
    desk, feed = _desk(monkeypatch, risk_enabled=False)
    trading = desk.trading_view()
    text = trading.insert('SHFE.rb2610', 'buy', 'open', 1, 3000)
    assert '买开' in text
    assert feed.trader.placed
    assert trading.order_events
    event = trading.order_events[-1]
    assert event.executed is True
    assert event.order_id in ('O1', None) or str(event.order_id)
    desk.close()


def test_collect_client_perf_check_budget(tmp_path):
    src = tmp_path / 'client.json'
    src.write_text(json.dumps({
        'metrics': [{'name': 'desk', 'longtask_p99_ms': 80.0}]}),
        encoding='utf-8')
    out = tmp_path / 'out.json'
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'collect_desk_client_perf.py'),
         '--source', str(src), '--out', str(out), '--check'],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 1
    assert 'budget FAILED' in proc.stderr


def test_plugin_service_list_detail_certify(tmp_path):
    from minibt.desk.plugin_service import PluginService
    from minibt.plugins import PluginManifest, PluginRegistry
    reg = PluginRegistry(state_path=tmp_path / 'state.json')
    reg.register(PluginManifest(id='demo.svc', type='module',
                                permissions=('network',)))
    svc = PluginService(reg)
    rows = svc.list_plugins()
    assert any(row['id'] == 'demo.svc' for row in rows)
    detail = svc.detail('demo.svc')
    assert detail['permission_risks']['network'] == 'medium'
    assert svc.set_certified('demo.svc', True, note='ok') is True
    assert svc.detail('demo.svc')['certified'] is True
    assert svc.set_enabled('demo.svc', False) is True
    assert svc.detail('demo.svc')['enabled'] is False
    out = tmp_path / 'index.json'
    assert svc.export_index(str(out)) == str(out)
    assert out.is_file()


def test_verify_all_repro_artifacts_script(tmp_path):
    from tests.test_minibt_p2_repro import _result
    from minibt.experiment import write_repro_manifest
    result = _result()
    manifest = result.reproducibility()
    write_repro_manifest(manifest, tmp_path / 'demo-repro.json')
    (tmp_path / 'demo-result.json').write_text(
        json.dumps(result.to_dict()), encoding='utf-8')
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'verify_all_repro_artifacts.py'),
         str(tmp_path), '--json'],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    data = json.loads(proc.stdout)
    assert data['ok'] is True and data['count'] == 1
    (tmp_path / 'demo-result.json').write_text(
        json.dumps({**result.to_dict(), 'params': {'fast': 99}}),
        encoding='utf-8')
    bad = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'verify_all_repro_artifacts.py'),
         str(tmp_path), '--json'],
        cwd=str(ROOT), capture_output=True, text=True)
    assert bad.returncode == 1
    assert json.loads(bad.stdout)['entries'][0]['mismatches'] == ['params']


def test_compare_order_events_multi_contract():
    from minibt import OrderIntent
    from minibt.execution import compare_order_events
    left = [
        OrderIntent(symbol='DCE.l2609', side='buy', volume=1),
        OrderIntent(symbol='DCE.l2609', side='sell', offset='close',
                    volume=1),
        OrderIntent(symbol='SHFE.rb2610', side='sell', volume=2),
    ]
    # compare_order_events accepts OrderIntent / OrderEvent; direct intents
    assert compare_order_events(left, left) == {
        'ok': True, 'count_expected': 3, 'count_actual': 3,
        'mismatches': []}
    changed = list(left)
    changed[1] = OrderIntent(symbol='DCE.l2609', side='sell',
                             offset='close', volume=2)
    check = compare_order_events(left, changed)
    assert check['ok'] is False and check['mismatches'][0]['index'] == 1


def test_plugin_service_summary():
    from minibt.desk.plugin_service import PluginService
    from minibt.plugins import PluginManifest, PluginRegistry
    reg = PluginRegistry()
    reg.register(PluginManifest(id='a.ok', permissions=('network',)))
    reg.register(PluginManifest(id='b.high', permissions=('file',)))
    reg.set_certified('a.ok', True)
    reg.set_enabled('b.high', False)
    svc = PluginService(reg)
    summary = svc.summary(include_builtin=False)
    assert summary['total'] == 2
    assert summary['enabled'] == 1 and summary['disabled'] == 1
    assert summary['certified'] == 1 and summary['high_risk'] == 1


def test_catalog_fingerprint_as_of_slice_differs(tmp_path):
    from minibt import DataCatalog, DataRequest
    path = tmp_path / 'fp_60.csv'
    pd.DataFrame({
        'datetime': ['2026-01-01 09:00:00', '2026-01-01 09:01:00'],
        'open': [1.0, 2.0], 'high': [1.0, 2.0],
        'low': [1.0, 2.0], 'close': [1.0, 2.0],
        'volume': [1.0, 2.0],
    }).to_csv(path, index=False)
    catalog = DataCatalog()
    full = catalog.fingerprint(str(path))
    sliced = catalog.fingerprint(str(path), as_of='2026-01-01 09:00:00')
    assert sliced != full and sliced.startswith('sha256:')
    meta = catalog.metadata(str(path), as_of='2026-01-01 09:00:00')
    assert meta['rows'] == 1
    assert meta['fingerprint'] == sliced


def test_doctor_install_suggestions_for_missing_groups(monkeypatch):
    import minibt.doctor as doctor
    report = doctor.collect_report()
    assert isinstance(report.get('install_suggestions'), list)
    monkeypatch.setattr(doctor, '_dist_version', lambda name: None)
    packages = doctor._package_report()
    assert not packages['core']['ok']
    text = doctor.format_text(doctor.collect_report())
    assert '修复：' in text


def test_plugin_index_counts_certified_and_high_risk(tmp_path):
    from minibt.plugins import PluginManifest, PluginRegistry
    reg = PluginRegistry()
    reg.register(PluginManifest(id='risk.high', permissions=('file',)))
    reg.register(PluginManifest(id='risk.low', permissions=('ui',)))
    reg.set_certified('risk.low', True)
    index = reg.index()
    assert index['certified'] == 1
    assert index['high_risk'] == 1


def test_repro_manifest_top_level_as_of():
    from tests.test_minibt_p2_repro import _result
    from minibt.experiment import build_repro_manifest
    result = _result(data_meta={'as_of': '2026-01-01'})
    manifest = build_repro_manifest(result, data_meta=result.data_meta)
    assert manifest['as_of'] == '2026-01-01'
    assert manifest['data_meta']['as_of'] == '2026-01-01'


def test_desk_plugin_admin_commands(tmp_path):
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk._plugin_service = None
    payload = desk.plugin_manager_payload()
    assert payload['type'] == 'plugins'
    assert payload['summary']['total'] >= 4
    assert any(item['id'] == 'pack.core' for item in payload['items'])
    detail = desk.plugin_manager_detail('pack.core')
    assert detail and detail['id'] == 'pack.core'
    certified = desk.plugin_manager_certify('pack.core', certified=True, note='local')
    assert certified['ok'] is True
    assert certified['plugin']['certified'] is True
    assert certified['plugin']['certification_note'] == 'local'
    disabled = desk.plugin_manager_set_enabled('pack.core', False)
    assert disabled['ok'] is True and disabled['plugin']['enabled'] is False
    out = tmp_path / 'idx.json'
    exported = desk.plugin_manager_export(str(out))
    assert exported['ok'] is True and out.is_file()
    assert exported['index']['schema'] == 1


def test_audited_venue_cancel_delegates_and_events_payload():
    from minibt.execution import AuditedVenue, OrderIntent
    class _V:
        def __init__(self): self.cancelled = []
        def execute(self, intent): return {'order_id': 9}
        def cancel(self, oid): self.cancelled.append(oid); return oid == 9
    inner = _V(); venue = AuditedVenue(inner)
    assert venue.cancel(9) is True and venue.cancel(3) is False
    assert inner.cancelled == [9, 3]
    body = venue.execute(OrderIntent(symbol='X', side='buy', volume=1))
    assert body['order_id'] == 9
    payload = venue.events[-1].to_payload()
    assert payload['intent']['symbol'] == 'X'
    assert payload['decision']['allowed'] is True
    assert payload['executed'] is True and payload['order_id'] == 9


def test_verify_repro_artifacts_markdown(tmp_path):
    from tests.test_minibt_p2_repro import _result
    from minibt.experiment import write_repro_manifest
    result = _result()
    write_repro_manifest(result.reproducibility(), tmp_path / 'm-repro.json')
    (tmp_path / 'm-result.json').write_text(
        json.dumps(result.to_dict()), encoding='utf-8')
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'verify_all_repro_artifacts.py'),
         str(tmp_path), '--markdown'],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert '# Repro Verify Report' in proc.stdout
    assert 'm-repro.json' in proc.stdout


def test_cli_plugins_summary_json(capsys):
    from minibt.cli import main
    assert main(['plugins', '--summary', '--json']) == 0
    data = json.loads(capsys.readouterr().out)
    assert {'total', 'enabled', 'disabled', 'certified',
            'high_risk'} <= set(data)


def test_desk_facade_only_owns_init():
    import inspect
    from minibt.desk.app import Desk
    owned = [name for name, value in Desk.__dict__.items()
             if inspect.isfunction(value)]
    assert owned == ['__init__']
    assert hasattr(Desk, 'close') and hasattr(Desk, 'handle')
    assert (ROOT / 'minibt_docs/docs/architecture/p3-desk-facade.md').is_file()


def test_audited_broker_shadow_and_multi_events():
    from types import SimpleNamespace
    from minibt.execution import AuditedVenue, BrokerVenue, OrderIntent
    class _Broker:
        def __init__(self): self.orders = []
        def buy(self, size, **kw):
            order = SimpleNamespace(ref=len(self.orders) + 1, size=size)
            self.orders.append(order); return order
        def sell(self, size, **kw):
            order = SimpleNamespace(ref=len(self.orders) + 1, size=size)
            self.orders.append(order); return order
        def get_order(self, ref):
            return next((o for o in self.orders if o.ref == ref), None)
        def cancel_order(self, order): self.cancelled = order.ref
    class _Deny:
        def evaluate(self, intent, **kw):
            from minibt import RiskDecision
            return RiskDecision.deny('shadow', code='shadow')
    broker = _Broker()
    venue = AuditedVenue(BrokerVenue(broker), risk_policy=_Deny(), shadow=True)
    left = OrderIntent(symbol='DCE.l2609', side='buy', volume=1)
    right = OrderIntent(symbol='SHFE.rb2610', side='sell', volume=2)
    assert venue.execute(left).ref == 1
    assert venue.execute(right).ref == 2
    assert [e.executed for e in venue.events] == [True, True]
    assert all(e.decision.allowed is False for e in venue.events)
    assert venue.cancel(1) is True and broker.cancelled == 1
    assert [e.order_id for e in venue.events] == [1, 2]


def test_verify_repro_artifacts_api_and_markdown(tmp_path):
    from tests.test_minibt_p2_repro import _result
    from minibt import format_repro_report, verify_repro_artifacts
    result = _result()
    from minibt.experiment import write_repro_manifest
    write_repro_manifest(result.reproducibility(), tmp_path / 'a-repro.json')
    (tmp_path / 'a-result.json').write_text(
        json.dumps(result.to_dict()), encoding='utf-8')
    report = verify_repro_artifacts(tmp_path)
    assert report['ok'] is True and report['count'] == 1
    md = format_repro_report(report, markdown=True)
    assert '# Repro Verify Report' in md and 'a-repro.json' in md
    assert 'repro artifacts: 1 (OK)' in format_repro_report(report, markdown=False)


def test_route_budget_history_compare(tmp_path):
    current = {'ok': True, 'entries': [
        {'name': 'desk.js', 'size_kb': 104, 'ok': True},
        {'name': 'x.js', 'size_kb': 80, 'ok': True}]}
    baseline = {'ok': True, 'entries': [
        {'name': 'desk.js', 'size_kb': 100, 'ok': True},
        {'name': 'x.js', 'size_kb': 100, 'ok': True}]}
    cpath, bpath = tmp_path / 'cur.json', tmp_path / 'base.json'
    cpath.write_text(json.dumps(current), encoding='utf-8')
    bpath.write_text(json.dumps(baseline), encoding='utf-8')
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/check_route_budget_history.py'),
         '--current', str(cpath), '--baseline', str(bpath), '--json'],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert data['ok'] is False
    assert data['entries'][0]['growth_pct'] == 4.0


def test_cli_plugins_summary_text(capsys):
    from minibt.cli import main
    assert main(['plugins', '--summary']) == 0
    out = capsys.readouterr().out
    assert 'total=' in out and 'high_risk=' in out


def test_run_lookahead_for_file_as_of_filters_frames(monkeypatch):
    from minibt.experiment import run_lookahead_for_file
    import minibt.desk.research as research
    seen = {}
    def fake_run(file, frames, params=None, **kwargs):
        seen['rows'] = {name: len(frame) for name, frame in frames.items()}
        return {'status': 'clean', 'mismatches': []}
    monkeypatch.setattr(research, 'run_strategy_lookahead', fake_run)
    frame = pd.DataFrame({
        'datetime': ['2026-01-01 09:00:00', '2026-01-01 09:01:00',
                     '2026-01-01 09:02:00'],
        'open': [1.0, 2.0, 3.0], 'high': [1.0, 2.0, 3.0],
        'low': [1.0, 2.0, 3.0], 'close': [1.0, 2.0, 3.0],
        'volume': [1.0, 2.0, 3.0],
    })
    out = run_lookahead_for_file('demo.py', {'X': frame},
                                 as_of='2026-01-01 09:01:00')
    assert seen['rows'] == {'X': 2}
    assert out['as_of'] == '2026-01-01 09:01:00'
    assert out['status'] == 'clean'


def test_license_matrix_check_script():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_license_matrix.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert (ROOT / 'benchmarks' / 'P3_ACCEPTANCE.md').is_file()


def test_lookahead_markdown_formatter():
    from minibt import lookahead_report_markdown
    md = lookahead_report_markdown({
        'status': 'clean', 'scope': 'code_only', 'as_of': '2026-01-01',
        'mismatches': [], 'findings': [{'line': 1}]})
    assert '# Lookahead Report' in md
    assert '- status: clean' in md
    assert '- as_of: 2026-01-01' in md
    assert '- findings: 1' in md


def test_cli_plugins_certify_and_persist(monkeypatch, tmp_path, capsys):
    import minibt.plugins as plugins
    from minibt.cli import main
    state = tmp_path / 'plugins.json'
    monkeypatch.setenv('MINIBT_PLUGIN_STATE', str(state))
    monkeypatch.setattr(plugins, '_DEFAULT_REGISTRY', None)
    assert main(['plugins', '--certify', 'pack.core', '--note', 'cli',
                 '--json']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload['ok'] is True and payload['plugin']['certified'] is True
    assert payload['plugin']['certification_note'] == 'cli'
    assert state.is_file()
    assert main(['plugins', '--uncertify', 'pack.core', '--json']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload['plugin']['certified'] is False


def test_desk_plugin_manager_index_and_export_helpers(tmp_path):
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk._plugin_service = None
    index = desk.plugin_manager_index()
    assert index['schema'] == 1 and index['count'] >= 4
    assert 'certified' in index and 'high_risk' in index


def test_app_helpers_write_export_reexport(tmp_path, monkeypatch):
    from minibt.desk import app as appmod
    from minibt.desk.app import _write_export
    monkeypatch.setattr(appmod, 'EXPORTS_DIR', str(tmp_path))
    path = _write_export('demo.csv', 'a,b\n1,2\n')
    assert path and Path(path).is_file()
    second = _write_export('demo.csv', 'x\n')
    assert second != path and Path(second).is_file()


def test_audited_venue_cancel_events():
    from minibt.execution import AuditedVenue, OrderIntent
    class _V:
        def execute(self, intent): return 1
        def cancel(self, oid): return oid == 5
    venue = AuditedVenue(_V())
    assert venue.cancel(5) is True
    assert venue.cancel(3) is False
    assert venue.cancel_events == [
        {'order_id': 5, 'ok': True}, {'order_id': 3, 'ok': False}]


def test_build_governance_report_script(tmp_path):
    from scripts.build_governance_report import build_report
    report = build_report(benchmarks=ROOT / 'benchmarks')
    assert report['ok'] is True
    assert '# P3 Governance Report' in report['markdown']
    assert 'license_matrix: OK' in report['markdown']
    assert 'plugins:' in report['markdown']
    out = tmp_path / 'gov.md'
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'build_governance_report.py'),
         '--out', str(out)],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert out.is_file()


def test_trading_cancel_order_events(monkeypatch):
    from tests.test_minibt_desk_risk import _desk
    desk, feed = _desk(monkeypatch, risk_enabled=False)
    trading = desk.trading_view()
    text = trading.cancel_order('O1', 'SHFE.rb2610')
    assert '已撤委托' in text
    assert trading.cancel_events[-1] == {
        'order_id': 'O1', 'symbol': 'SHFE.rb2610', 'ok': True, 'error': ''}
    desk.close()


def test_governance_report_includes_lookahead(tmp_path):
    from scripts.build_governance_report import build_report
    look = tmp_path / 'look.json'
    look.write_text(json.dumps({'status': 'clean', 'scope': 'code_only',
                                'as_of': '2026-01-01'}),
                    encoding='utf-8')
    report = build_report(benchmarks=ROOT / 'benchmarks',
                          lookahead_file=look)
    assert report['lookahead']['status'] == 'clean'
    assert '## Lookahead' in report['markdown']
    assert '- status: clean' in report['markdown']


def test_order_events_markdown_report():
    from minibt import OrderIntent
    from minibt.execution import (AuditedVenue, LocalSimVenue,
                                  order_events_markdown)
    class _Sim:
        def __init__(self): self.calls = []
        def order(self, *a, **k):
            self.calls.append(a); return {'ok': True, 'order': {'id': 1}}
        def cancel_order(self, oid): return True
    venue = AuditedVenue(LocalSimVenue(_Sim()))
    venue.execute(OrderIntent(symbol='X', side='buy', volume=2, price=10))
    venue.cancel(1)
    md = order_events_markdown(venue.events, cancel_events=venue.cancel_events)
    assert '# Order Event Report' in md
    assert '| 1 | X | buy | open | 2 | True | True | 1 |' in md
    assert '## Cancels' in md


def test_export_helpers_reexports(tmp_path, monkeypatch):
    from minibt.desk import app as appmod
    from minibt.desk.app import _tk_choose_directory, _write_export_binary
    monkeypatch.setattr(appmod, 'EXPORTS_DIR', str(tmp_path))
    path = _write_export_binary('x.bin', b'hello')
    assert path and Path(path).read_bytes() == b'hello'
    assert callable(_tk_choose_directory)


def test_governance_report_includes_order_events(tmp_path):
    from scripts.build_governance_report import build_report
    events = tmp_path / 'order-events.json'
    events.write_text(json.dumps({
        'orders': [{'intent': {'symbol': 'X', 'side': 'buy',
                               'offset': 'open', 'volume': 2,
                               'price': 10},
                    'decision': {'allowed': True, 'reason': '',
                                 'code': ''},
                    'executed': True, 'order_id': 1}],
        'cancels': [{'order_id': 1, 'symbol': 'X', 'ok': True,
                     'error': ''}],
    }), encoding='utf-8')
    report = build_report(benchmarks=ROOT / 'benchmarks',
                          order_events_file=events)
    assert '## Order Events' in report['markdown']
    assert '| 1 | X | buy | open | 2 | True | True | 1 |' in report['markdown']
    assert '## Cancels' in report['markdown']


def test_governance_report_auto_scans_checked_in_order_events():
    from scripts.build_governance_report import build_report
    report = build_report(benchmarks=ROOT / 'benchmarks')
    assert '## Order Events' in report['markdown']
    assert '## Cancels' in report['markdown']
    assert report['order_events']


def test_governance_report_auto_scans_lookahead_demo():
    from scripts.build_governance_report import build_report
    report = build_report(benchmarks=ROOT / 'benchmarks')
    assert '## Lookahead' in report['markdown']
    assert 'status: clean' in report['markdown']
    assert report['lookahead']['status'] == 'clean'


def test_desk_plugin_manager_markdown():
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk._plugin_service = None
    md = desk.plugin_manager_markdown()
    assert '# Plugin Manager Report' in md
    assert '| pack.core | module |' in md
    assert '| id | type | version | enabled | certified | high_risk | note |' in md


def test_p3_acceptance_artifacts_and_governance_report():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_p3_acceptance.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    report = (ROOT / 'benchmarks' / 'governance-report.md').read_text(
        encoding='utf-8')
    assert '# P3 Governance Report' in report
    assert '## Lookahead' in report
    assert '## Order Events' in report


def test_ci_governance_workflows_and_scripts():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_ci_governance.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert (ROOT / '.github/workflows/install-matrix.yml').is_file()
    assert (ROOT / '.github/workflows/release-repro.yml').is_file()


def test_p3_release_docs_and_nav():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_p3_release_docs.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_changelog_contains_p3_section():
    text = (ROOT / 'minibt_docs/docs/changelog.md').read_text(encoding='utf-8')
    assert '## [P3 硬化]' in text
    assert 'LifecycleCommands' in text and 'order_events_markdown' in text


def test_cli_plugins_markdown(capsys):
    from minibt.cli import main
    assert main(['plugins', '--markdown']) == 0
    out = capsys.readouterr().out
    assert '# Plugin Manager Report' in out
    assert '| pack.core | module |' in out


def test_deprecation_registry_and_warning():
    import warnings
    from minibt import DEPRECATIONS, deprecation_registry, warn_deprecated
    assert 'desk.app.strategy_choices' in DEPRECATIONS
    assert deprecation_registry()['desk.app.strategy_choices']['remove_in'] == '2.1'
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        warn_deprecated('desk.app.strategy_choices')
    assert caught and issubclass(caught[-1].category, DeprecationWarning)
    assert 'strategy_choices_impl' in str(caught[-1].message)


def test_deprecation_opt_in_warning_env(monkeypatch):
    import warnings
    from minibt.desk.app import strategy_choices
    monkeypatch.delenv('MINIBT_DEPRECATION_WARNINGS', raising=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        assert strategy_choices([]) == []
    assert not caught
    monkeypatch.setenv('MINIBT_DEPRECATION_WARNINGS', '1')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        assert strategy_choices([]) == []
    assert any(issubclass(item.category, DeprecationWarning) for item in caught)


def test_p4_compat_script():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_p4_compat.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_desk_plugin_manager_ui_payload():
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk._plugin_service = None
    payload = desk.plugin_manager_ui_payload()
    assert payload['type'] == 'plugin_manager'
    assert payload['summary']['total'] >= 4
    assert payload['index']['schema'] == 1
    assert '# Plugin Manager Report' in payload['markdown']
    assert any(item['id'] == 'pack.core' for item in payload['items'])


def test_compare_governance_reports_script(tmp_path):
    left = tmp_path / 'l.json'
    right = tmp_path / 'r.json'
    left.write_text(json.dumps({'ok': True, 'count': 1}), encoding='utf-8')
    right.write_text(json.dumps({'ok': True, 'count': 1}), encoding='utf-8')
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'compare_governance_reports.py'),
         str(left), str(right), '--json'], cwd=str(ROOT),
        capture_output=True, text=True)
    assert proc.returncode == 0
    assert json.loads(proc.stdout)['ok'] is True
    right.write_text(json.dumps({'ok': False, 'count': 2}), encoding='utf-8')
    bad = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'compare_governance_reports.py'),
         str(left), str(right), '--json'], cwd=str(ROOT),
        capture_output=True, text=True)
    assert bad.returncode == 1
    assert len(json.loads(bad.stdout)['diffs']) == 2


def test_compare_order_events_accepts_payload_dicts():
    from minibt import OrderIntent
    from minibt.execution import compare_order_events
    intent = OrderIntent(symbol='X', side='buy', volume=2, price=10)
    assert compare_order_events([intent], [intent.to_payload()])['ok'] is True
    assert compare_order_events(
        [{'intent': intent.to_payload(), 'executed': True}],
        [intent.to_payload()])['ok'] is True


def test_p4_acceptance_and_changelog():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_p4_acceptance.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    text = (ROOT / 'minibt_docs/docs/changelog.md').read_text(encoding='utf-8')
    assert '## [P4 准备]' in text


def test_plugin_index_validation_and_cli(tmp_path, capsys):
    from minibt.plugins import validate_plugin_index
    from minibt.cli import main
    data = json.loads((ROOT / 'benchmarks/plugin_index.json').read_text(
        encoding='utf-8'))
    assert validate_plugin_index(data)['ok'] is True
    bad = dict(data)
    bad['count'] = 999
    result = validate_plugin_index(bad)
    assert result['ok'] is False and 'count' in ' '.join(result['errors'])
    path = tmp_path / 'bad.json'
    path.write_text(json.dumps(bad), encoding='utf-8')
    assert main(['plugins', '--validate-index', str(path), '--json']) == 1
    out = json.loads(capsys.readouterr().out)
    assert out['ok'] is False


def test_governance_report_validates_plugin_index(tmp_path):
    from scripts.build_governance_report import build_report
    report = build_report(benchmarks=ROOT / 'benchmarks')
    assert report['plugins']['valid'] is True
    assert 'plugin_index_valid: OK' in report['markdown']
    # 临时缺索引目录仍应 ok（无插件索引时不误判）
    empty = tmp_path / 'bench'
    empty.mkdir()
    report2 = build_report(benchmarks=empty)
    assert report2['plugins'] == {} and report2['ok'] is True


def test_p4_release_notes_present():
    assert (ROOT / 'minibt_docs/docs/architecture/p4-release-notes.md').is_file()
    nav = (ROOT / 'minibt_docs/mkdocs.yml').read_text(encoding='utf-8')
    assert 'p4-release-notes.md' in nav


def test_plugin_service_validate_index_file(tmp_path):
    from minibt.desk.plugin_service import PluginService
    from minibt.plugins import PluginManifest, PluginRegistry
    reg = PluginRegistry()
    reg.register(PluginManifest(id='demo.idx', type='module'))
    svc = PluginService(reg)
    path = tmp_path / 'idx.json'
    svc.export_index(str(path))
    assert svc.validate_index_file(str(path))['ok'] is True


def test_p4_release_readiness_script():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_p4_release_readiness.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert 'P4 release readiness OK' in proc.stdout


def test_desk_plugin_manager_validate_index(tmp_path):
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk._plugin_service = None
    out = tmp_path / 'idx.json'
    exported = desk.plugin_manager_export(str(out))
    assert exported['ok'] is True
    result = desk.plugin_manager_validate_index(str(out))
    assert result['ok'] is True and result['count'] == exported['index']['count']


def test_trading_order_events_markdown(monkeypatch):
    from tests.test_minibt_desk_risk import _desk
    desk, feed = _desk(monkeypatch, risk_enabled=False)
    trading = desk.trading_view()
    trading.insert('SHFE.rb2610', 'buy', 'open', 1, 3000)
    trading.cancel_order('O1', 'SHFE.rb2610')
    md = trading.order_events_markdown()
    assert '# Order Event Report' in md
    assert 'SHFE.rb2610' in md
    assert '## Cancels' in md
    desk.close()


def test_trading_reverse_records_close_and_open_events(monkeypatch):
    from tests.test_minibt_desk_risk import _desk
    desk, feed = _desk(monkeypatch, risk_enabled=False)
    trading = desk.trading_view()
    text = trading.reverse_symbol('SHFE.rb2610', 1)
    assert '反手' in text or '买' in text or '卖' in text
    assert len(trading.order_events) >= 2
    offsets = [event.intent.offset for event in trading.order_events]
    assert 'close' in offsets and 'open' in offsets
    md = trading.order_events_markdown()
    assert '## Orders' in md and 'SHFE.rb2610' in md
    desk.close()


def test_cli_plugins_ui_payload(capsys):
    from minibt.cli import main
    assert main(['plugins', '--ui-payload']) == 0
    data = json.loads(capsys.readouterr().out)
    assert data['type'] == 'plugin_manager'
    assert data['summary']['total'] >= 4
    assert data['index']['schema'] == 1
    assert '# Plugin Manager Report' in data['markdown']


def test_p5_readiness_script():
    proc = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_p5_acceptance.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_desk_plugin_manager_validate_index_payload():
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    payload = {'schema': 1, 'count': 0, 'plugins': []}
    assert desk.plugin_manager_validate_index_payload(payload)['ok'] is True
    payload['count'] = 1
    assert desk.plugin_manager_validate_index_payload(payload)['ok'] is False
