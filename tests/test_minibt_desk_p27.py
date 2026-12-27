# -*- coding: utf-8 -*-
"""第二十七期：懒加载减重（词典 / 选择器 / 主题模式）+ 恢复兜底 + 增量静态检查 ✓"""
from __future__ import annotations

import json
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'
JSLIB = ROOT / 'jslib'


def test_quote_en_dictionary_is_lazy_chunk():
    page = (DESK / 'quote-page.ts').read_text(encoding='utf-8')
    assert 'QUOTE_PAGE_EN' not in page, '词典本体不应再进 desk-quote.js'
    assert "from './i18n/quote-page-dict'" in page
    en_bundle = (DESK / 'quote-page-en-bundle.ts').read_text(encoding='utf-8')
    assert 'registerUiEnBundle(QUOTE_PAGE_EN)' in en_bundle
    assert 'setQuotePageEnDict(QUOTE_PAGE_EN)' in en_bundle
    loader = (DESK / 'quote-page-loader.ts').read_text(encoding='utf-8')
    assert 'ensureQuotePageEnDict' in loader
    assert "'desk-quote-en.js'" in loader
    assert "getAppLanguage() !== 'en'" in loader
    rollup = (JSLIB / 'rollup.config.mjs').read_text(encoding='utf-8')
    assert 'quote-page-en-bundle' in rollup
    assert "dist/desk-quote-en.js" in rollup
    postbuild = (JSLIB / 'scripts' / 'postbuild.mjs').read_text(encoding='utf-8')
    assert "desk-quote-en.js" in postbuild
    budget = (JSLIB / 'scripts' / 'check-route-budget.mjs').read_text(
        encoding='utf-8')
    assert "'desk-quote-en.js'" in budget
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    assert 'ensureQuotePageEnDict()' in app


def test_quote_dict_shared_global_helpers():
    text = (DESK / 'i18n' / 'quote-page-dict.ts').read_text(encoding='utf-8')
    assert '__deskQuotePageEn' in text
    assert 'export function setQuotePageEnDict' in text
    assert 'export function getQuotePageEnDict' in text
    # quotePageT 走共享全局（未加载时安全回退原文）
    assert 'const dict = getQuotePageEnDict();' in text
    assert 'dict[raw] ?? raw' in text


def test_theme_mode_split_and_consumers():
    mode = (DESK / 'theme-mode.ts').read_text(encoding='utf-8')
    assert 'export function themeMode' in mode
    assert 'LIGHT_THEMES' in mode
    theme = (DESK / 'theme.ts').read_text(encoding='utf-8')
    assert "from './theme-mode'" in theme
    for name in ('screener-page.ts', 'strategy-lab-page.ts', 'tv-page.ts',
                 'workspace-pages.ts', 'lab-page.ts'):
        source = (DESK / name).read_text(encoding='utf-8')
        assert "from './theme-mode'" in source, name
        assert "from './theme'" not in source, name


def test_lab_uses_lazy_pickers_and_ensures_loaded():
    lab = (DESK / 'lab-page.ts').read_text(encoding='utf-8')
    assert "from '../panels/indicator-picker'" not in lab
    assert 'openIndicatorParams(' not in lab
    assert 'from \'./chart-dialogs-lazy\'' in lab
    assert 'ensureChartDialogs()' in lab
    assert 'chartDialogsLoaded()' in lab
    assert 'prefetchChartDialogs()' in lab
    lazy = (DESK / 'chart-dialogs-lazy.ts').read_text(encoding='utf-8')
    assert 'export function ensureChartDialogs' in lazy
    assert 'export function chartDialogsLoaded' in lazy
    assert 'export function openIndicatorParamsLazy' in lazy
    bundle = (DESK / 'chart-dialogs-bundle.ts').read_text(encoding='utf-8')
    assert 'openIndicatorParams' in bundle


def test_restore_failure_toast_and_diagnostics(tmp_path):
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    assert '_notifyRestoreFailure' in app
    assert 'notifyRestoreFailure(kind, error' in app
    assert 'runToastAction(action,' in app
    assert 'onClick?: () => void' in app
    assert 'recordClientFailure' in app
    helper = (DESK / 'restore-failure.ts').read_text(encoding='utf-8')
    assert '重试恢复' in helper
    assert '以空白页打开' in helper
    assert '导出诊断包' in helper
    assert 'resetRestoreFailureDedupe' in helper
    lazy = (DESK / 'lazy-page.ts').read_text(encoding='utf-8')
    assert "recordClientFailure('chunk', file, '加载失败')" in lazy

    from minibt.desk import diagnostics
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    try:
        failures = [{'kind': 'restore:chart', 'name': '实时图表',
                     'error': 'boom', 'at': 1}] * 60
        desk._on_client_perf({
            'prefetch': {'requests': 4, 'hits': 3, 'misses': 1,
                         'hit_rate': 0.75, 'files': []},
            'failures': failures,
        })
        client = desk.perf_report()['client']
        assert client['prefetch']['hit_rate'] == 0.75
        assert len(client['failures']) == 40
        summary = diagnostics.summarize_perf(desk.perf_report())
        assert summary['client']['prefetch']['hits'] == 3
        assert summary['client']['failures'][0]['kind'] == 'restore:chart'
        text = diagnostics.format_perf_summary(summary)
        assert '懒加载预取' in text and '75.0%' in text
        assert '客户端失败记录' in text

        target = pathlib.Path(diagnostics.export_bundle(
            desk, str(tmp_path / 'diag27.zip')))
        try:
            with zipfile.ZipFile(target) as archive:
                perf = json.loads(archive.read('perf.json').decode('utf-8'))
                assert perf['client']['prefetch']['requests'] == 4
                assert perf['client']['failures']
        finally:
            try:
                target.unlink()
            except OSError:
                pass
    finally:
        desk.close()


def test_ci_full_repo_incremental_pyflakes_guard():
    workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(
        encoding='utf-8')
    assert 'fetch-depth: 0' in workflow
    assert 'scripts/check_py_flakes.py --base' in workflow
    assert '--select F401' in workflow
    assert '--all' in workflow
    script = (ROOT / 'scripts' / 'check_py_flakes.py').read_text(
        encoding='utf-8')
    assert 'F811,F821,F841' in script
    assert 'pylightcharts' in script and 'tests' in script
