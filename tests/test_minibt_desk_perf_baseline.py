"""固定性能基线脚本：WebView2 vs QtWebEngine 汇总、对照与红线。✓"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / '_ab_shell' / 'perf_baseline.py'


def _load_module():
    spec = importlib.util.spec_from_file_location(
        'perf_baseline', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_collect_baseline_structure_and_shell_diff():
    mod = _load_module()
    baseline = mod.collect_baseline()
    assert baseline['version'] == 1
    assert baseline['scenario'] == {'grids': 9, 'bars': 10000,
                                    'window_s': 5.0}
    qt = baseline['shells']['qtwebengine']
    wv = baseline['shells']['webview2']
    qt_metrics = qt['metrics']
    wv_metrics = wv['metrics']
    for key in ('fcp_ms', 'raf_p99_ms', 'transport_p99_ms', 'paint_p99_ms'):
        assert qt_metrics[key] > 0 and wv_metrics[key] > 0, key
    # WebView2 在当前稳态快照里各项延迟低于 QtWebEngine
    for key in ('fcp_ms', 'raf_p99_ms', 'transport_p99_ms', 'paint_p99_ms'):
        assert qt_metrics[key] > wv_metrics[key], key
    assert qt['pass'] is True and wv['pass'] is True
    assert baseline['server']['metrics']['tick_p99_ms'] > 0
    assert baseline['server']['metrics']['switch_tab_ms'] == 54.72
    assert baseline['server']['pass'] is True
    assert baseline['pass'] is True
    diff = {row['metric']: row for row in baseline['diff']}
    expected_delta = round(qt_metrics['fcp_ms'] - wv_metrics['fcp_ms'], 3)
    expected_ratio = round(qt_metrics['fcp_ms'] / wv_metrics['fcp_ms'], 3)
    assert diff['fcp_ms']['delta_qt_minus_webview2'] == expected_delta
    assert diff['fcp_ms']['ratio_qt_over_webview2'] == expected_ratio
    assert diff['fcp_ms']['winner'] == 'webview2'
    assert diff['raf_p99_ms']['winner'] == 'webview2'
    assert diff['longtask_p99_ms']['winner'] == 'tie'
    report = mod.format_report(baseline)
    assert 'shell diff' in report
    assert 'winner=webview2' in report
    assert 'overall pass: True' in report


def test_compare_baseline_reports_regression_and_improvement():
    mod = _load_module()
    previous = mod.collect_baseline()
    current = json.loads(json.dumps(previous))
    # fcp 变大 → regressed；qt raf p99 变小 → improved
    base_fcp = previous['shells']['webview2']['metrics']['fcp_ms']
    base_raf = previous['shells']['qtwebengine']['metrics']['raf_p99_ms']
    current['shells']['webview2']['metrics']['fcp_ms'] = base_fcp + 60
    current['shells']['qtwebengine']['metrics']['raf_p99_ms'] = base_raf - 5
    rows = {row['metric']: row
            for row in mod.compare_baseline(current, previous)}
    assert rows['webview2.fcp_ms']['status'] == 'regressed'
    assert rows['webview2.fcp_ms']['delta'] == 60.0
    assert rows['qtwebengine.raf_p99_ms']['status'] == 'improved'
    assert rows['qtwebengine.raf_p99_ms']['delta'] == -5.0
    assert rows['server.tick_p99_ms']['status'] == 'same'
    text = mod.format_report(current, list(rows.values()))
    assert 'diff vs previous baseline' in text
    assert 'regressed' in text and 'improved' in text


def _snap(fcp=150.0, paint=20.0, longtask=0.0, raf=5.0,
          transport=1.0):
    return {
        'shell': 'test-shell', 'window_s': 5.0,
        'fcp_ms': fcp,
        'longtask': {'p99_ms': longtask, 'max_ms': longtask},
        'raf': {'p99_ms': raf, 'max_ms': raf},
        'patch': {
            'transport': {'p99_ms': transport},
            'paint': {'p99_ms': paint, 'max_ms': paint},
        },
    }


def test_qt_probe_prefers_steady_state_after_layout():
    script = ROOT / '_ab_shell' / 'run_desktop_qt_probe.py'
    spec = importlib.util.spec_from_file_location('qt_probe', script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    layout = [
        {'at': 100.0, 'window_s': 5.0, 'tag': 'before'},
        {'at': 105.0, 'window_s': 5.0, 'tag': 'spike'},
        {'at': 112.0, 'window_s': 5.0, 'tag': 'steady-1'},
        {'at': 117.0, 'window_s': 5.0, 'tag': 'steady-2'},
    ]
    picked = module.pick_snapshots(layout, layout_start=104.0, layout_end=106.0)
    assert [row['tag'] for row in picked] == ['steady-1', 'steady-2']
    # 没有稳态窗口时回退到布局重叠窗口
    early = [layout[1]]
    assert [row['tag'] for row in module.pick_snapshots(
        early, layout_start=104.0, layout_end=106.0)] == ['spike']
    # 完全没有重叠数据时退回全部快照
    assert module.pick_snapshots(
        [layout[0]], layout_start=200.0, layout_end=201.0)[0]['tag'] == 'before'


def test_stable_probe_aggregates_median_and_requires_passes():
    script = ROOT / '_ab_shell' / 'run_client_probe_stable.py'
    spec = importlib.util.spec_from_file_location(
        'run_client_probe_stable', script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    aggregate = module.aggregate_runs([
        _snap(fcp=100.0, paint=10.0),
        _snap(fcp=300.0, paint=30.0),
        _snap(fcp=500.0, paint=50.0),
    ])
    assert aggregate['fcp_ms'] == 300.0
    assert aggregate['patch']['paint']['p99_ms'] == 30.0
    assert aggregate['aggregated_runs'] == 3

    # 三次里两次通过：满足 min_pass=2，中位数也通过
    ok_summary = module.select_summary([
        _snap(fcp=100.0),
        _snap(fcp=150.0, paint=250.0),
        _snap(fcp=200.0),
    ], min_pass=2)
    assert ok_summary['passing'] == 2
    assert ok_summary['ok'] is True
    assert ok_summary['aggregate']['fcp_ms'] == 150.0

    strict = module.select_summary([
        _snap(fcp=100.0),
        _snap(fcp=150.0, paint=250.0),
        _snap(fcp=200.0),
    ], min_pass=3)
    assert strict['passing'] == 2
    assert strict['ok'] is False

    # 中位数本身超红线 → 不可刷新
    over = module.select_summary([
        _snap(fcp=100.0, paint=250.0),
        _snap(fcp=100.0, paint=260.0),
        _snap(fcp=100.0, paint=240.0),
    ], min_pass=1)
    assert over['passing'] == 0
    assert over['aggregate_pass'] is False
    assert over['ok'] is False


def test_release_check_script_compares_fixed_baseline(tmp_path):
    script = ROOT / 'scripts' / 'check_perf_baseline.py'
    assert script.is_file()
    spec = importlib.util.spec_from_file_location(
        'check_perf_baseline', script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    fixed = ROOT / '_ab_shell' / 'perf_baseline.json'
    assert fixed.is_file()
    assert module.main(['--baseline', str(fixed), '--quiet']) == 0
    assert module.main(['--baseline', str(tmp_path / 'missing.json'),
                        '--quiet']) == 0
    previous = json.loads(fixed.read_text(encoding='utf-8'))
    previous['shells']['webview2']['metrics']['fcp_ms'] = 100.0
    stale = tmp_path / 'stale.json'
    stale.write_text(json.dumps(previous), encoding='utf-8')
    assert module.main(['--baseline', str(stale), '--quiet',
                        '--fail-on-regression']) == 1
    assert module.main(['--baseline', str(stale), '--quiet']) == 0


def test_cli_writes_baseline_and_strict_flags_missing_snapshots(tmp_path):
    mod = _load_module()
    out = tmp_path / 'perf_baseline.json'
    assert mod.main(['--out', str(out), '--quiet']) == 0
    data = json.loads(out.read_text(encoding='utf-8'))
    assert data['pass'] is True
    assert (data['sources'].get('qtwebengine_client')
            and data['sources'].get('webview2_client')
            and data['sources'].get('server'))
    empty = tmp_path / 'empty'
    empty.mkdir()
    empty_out = tmp_path / 'empty_baseline.json'
    code = mod.main(['--folder', str(empty), '--out', str(empty_out),
                     '--quiet', '--strict'])
    assert code == 1
    empty_data = json.loads(empty_out.read_text(encoding='utf-8'))
    assert empty_data['pass'] is False
    assert empty_data['shells']['qtwebengine']['measured'] is False
