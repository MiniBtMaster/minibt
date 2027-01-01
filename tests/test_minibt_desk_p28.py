# -*- coding: utf-8 -*-
"""第二十八期：图表 / 设置英文词典懒加载 + 对话框预算 + 恢复兜底单测 + 基线护栏 ✓"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'
JSLIB = ROOT / 'jslib'


def test_chart_dictionary_is_lazy_chunk():
    common = (DESK / 'chart-common-bundle.ts').read_text(encoding='utf-8')
    assert "from './i18n/chart-dict'" not in common
    assert 'registerUiEnBundle(CHART_EN)' not in common
    en_bundle = (DESK / 'chart-en-bundle.ts').read_text(encoding='utf-8')
    assert 'registerUiEnBundle(CHART_EN)' in en_bundle
    assert "setLazyEnDict('chart', CHART_EN)" in en_bundle
    assert 'DeskChartEn' in en_bundle
    loader = (DESK / 'chart-en-loader.ts').read_text(encoding='utf-8')
    assert 'desk-chart-en.js' in loader
    assert 'getAppLanguage() !== \'en\'' in loader
    for name in ('chart-loader.ts', 'local-chart-loader.ts'):
        text = (DESK / name).read_text(encoding='utf-8')
        assert 'ensureChartEnDict()' in text, name
    chart_dict = (DESK / 'i18n' / 'chart-dict.ts').read_text(encoding='utf-8')
    assert "getLazyEnDict('chart')" in chart_dict
    assert 'dict[raw]' in chart_dict
    rollup = (JSLIB / 'rollup.config.mjs').read_text(encoding='utf-8')
    assert 'chart-en-bundle' in rollup and 'desk-chart-en.js' in rollup
    post = (JSLIB / 'scripts' / 'postbuild.mjs').read_text(encoding='utf-8')
    assert 'desk-chart-en.js' in post
    budget = (JSLIB / 'scripts' / 'check-route-budget.mjs').read_text(
        encoding='utf-8')
    assert "'desk-chart-en.js'" in budget


def test_settings_dictionary_is_lazy_chunk():
    page = (DESK / 'settings-page.ts').read_text(encoding='utf-8')
    assert 'SETTINGS_EN' not in page
    assert 'registerUiEnBundle(SETTINGS_EN)' not in page
    assert "from './i18n/settings-dict'" in page
    dict_src = (DESK / 'i18n' / 'settings-dict.ts').read_text(encoding='utf-8')
    assert "getLazyEnDict('settings')" in dict_src
    assert 'dict[filled] ?? dict[raw]' in dict_src
    en_bundle = (DESK / 'settings-en-bundle.ts').read_text(encoding='utf-8')
    assert 'registerUiEnBundle(SETTINGS_EN)' in en_bundle
    assert "setLazyEnDict('settings', SETTINGS_EN)" in en_bundle
    loader = (DESK / 'settings-en-loader.ts').read_text(encoding='utf-8')
    assert 'desk-settings-en.js' in loader
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    assert 'ensureSettingsEnDict' in app
    assert 'ensureChartEnDict' in app
    assert 'preload?: () => Promise<unknown>' in app
    assert '() => ensureSettingsEnDict()' in app
    rollup = (JSLIB / 'rollup.config.mjs').read_text(encoding='utf-8')
    assert 'settings-en-bundle' in rollup and 'desk-settings-en.js' in rollup
    post = (JSLIB / 'scripts' / 'postbuild.mjs').read_text(encoding='utf-8')
    assert 'desk-settings-en.js' in post
    budget = (JSLIB / 'scripts' / 'check-route-budget.mjs').read_text(
        encoding='utf-8')
    assert "'desk-settings-en.js'" in budget


def test_en_dict_global_helper():
    helper = (DESK / 'i18n' / 'en-dict-global.ts').read_text(encoding='utf-8')
    assert 'export function setLazyEnDict' in helper
    assert 'export function getLazyEnDict' in helper
    assert 'export function hasLazyEnDict' in helper
    assert '__deskLazyEnDicts' in helper


def test_chart_dialogs_in_route_budget():
    budget = (JSLIB / 'scripts' / 'check-route-budget.mjs').read_text(
        encoding='utf-8')
    assert "'desk-chart-dialogs.js': 30" in budget
    assert "'desk-chart-core.js': 190" in budget
    assert "'desk-chart-dialogs.js'" in budget
    assert "'desk-chart-en.js'" in budget


def test_settings_about_shows_recent_failures():
    page = (DESK / 'settings-page.ts').read_text(encoding='utf-8')
    assert 'clientFailures()' in page
    assert "from './client-perf'" in page
    assert "settingsT('最近失败记录')" in page
    assert "settingsT('暂无失败记录')" in page
    perf = (DESK / 'client-perf.ts').read_text(encoding='utf-8')
    assert '__deskClientFailures' in perf
    dict_src = (DESK / 'i18n' / 'settings-dict.ts').read_text(encoding='utf-8')
    assert "'最近失败记录': 'Recent failures'" in dict_src
    assert "'暂无失败记录': 'No failures recorded'" in dict_src


def test_restore_failure_delegates_and_bundle_summary(tmp_path):
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    assert "from './restore-failure'" in app
    assert "from './toast-action'" in app
    assert 'notifyRestoreFailure(kind, error, {' in app
    assert 'runToastAction(action,' in app
    helper = (DESK / 'restore-failure.ts').read_text(encoding='utf-8')
    assert 'export function notifyRestoreFailure' in helper
    assert 'resetRestoreFailureDedupe' in helper
    assert 'export function restoreFailureLabel' in helper
    action = (DESK / 'toast-action.ts').read_text(encoding='utf-8')
    assert 'export function runToastAction' in action

    from minibt.desk import diagnostics
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    try:
        desk._on_client_perf({
            'failures': [{'kind': 'restore:chart', 'name': '实时图表',
                          'error': 'boom', 'at': 1}],
        })
        data = diagnostics.collect(desk)
        summary = diagnostics._bundle_summary(data)
        assert '客户端失败：1 条' in summary
        assert 'restore:chart' in summary
        # perf_summary 仍带预取 / 失败明细 ✓
        perf_summary = diagnostics.summarize_perf(desk.perf_report())
        assert perf_summary['client']['failures'][0]['kind'] == 'restore:chart'
        text = diagnostics.format_perf_summary(perf_summary)
        assert '客户端失败记录' in text
        target = pathlib.Path(diagnostics.export_bundle(
            desk, str(tmp_path / 'diag28.zip')))
        try:
            import zipfile
            with zipfile.ZipFile(target) as archive:
                assert 'summary.txt' in archive.namelist()
                summary_txt = archive.read('summary.txt').decode('utf-8')
                assert '客户端失败：1 条' in summary_txt
        finally:
            try:
                target.unlink()
            except OSError:
                pass
    finally:
        desk.close()


def test_pyflakes_baseline_guard_wired():
    workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(
        encoding='utf-8')
    assert '--baseline tests/pyflakes_baseline.txt' in workflow
    assert '--baseline tests/pyflakes_f401_baseline.txt' in workflow
    baseline = (ROOT / 'tests' / 'pyflakes_baseline.txt').read_text(
        encoding='utf-8')
    assert baseline.startswith('# Python F')
    # 第二十九期已清理 scripts / pylightcharts / tests 三个目录
    assert 'scripts F841' not in baseline
    assert 'pylightcharts F821' not in baseline
    assert 'tests F841' not in baseline
    f401 = (ROOT / 'tests' / 'pyflakes_f401_baseline.txt').read_text(
        encoding='utf-8')
    assert 'minibt F401' in f401
    script = (ROOT / 'scripts' / 'check_py_flakes.py').read_text(
        encoding='utf-8')
    assert '--write-baseline' in script
    assert '_compare_baseline' in script
