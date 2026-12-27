"""策略实验室：因子分析报告 / 图表缺失与 Solarized 图表背景修复 ✓"""
import pathlib
import tempfile

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _frame(rows: int = 320) -> pd.DataFrame:
    close = np.linspace(100.0, 140.0, rows) + np.sin(np.arange(rows) / 9.0) * 2
    return pd.DataFrame({
        'datetime': pd.date_range('2026-01-01', periods=rows, freq='min'),
        'open': close - 0.2, 'high': close + 0.5,
        'low': close - 0.5, 'close': close,
        'volume': np.linspace(100, 900, rows),
    })


def test_alpha_bins_returns_discrete_bins_not_all_zero():
    from minibt.desk import indicator_catalog as cat
    frame = _frame()
    result = cat.raw(frame, 'alpha_bins', {'bins': 10})
    data = cat._pandas_of(result)                          # noqa: SLF001
    assert data is not None and len(data) == len(frame)
    values = pd.Series(data).dropna()
    assert values.nunique() > 1, 'alpha_bins 不能全为 0（py-alpha-lib BINS bug）'
    assert float(values.min()) >= 0.0
    assert float(values.max()) <= 9.0


def test_factor_analyze_with_alpha_bins_produces_reports_and_charts(
        tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    monkeypatch.setenv('MINIBT_AI_DIR', str(tmp_path / 'ai'))
    from minibt.desk import lab_api
    csv = tmp_path / 'data.csv'
    _frame().to_csv(csv, index=False)
    result = lab_api.dispatch('analyze', {
        'data': {'paths': {'I2609_60': str(csv)}},
        'price': 'close',
        'factors': [{'kind': 'indicator', 'key': 'alpha_bins',
                     'label': 'bins · Alpha', 'params': {'bins': 10}}],
        'horizons': [1], 'n_groups': 5, 'ic_window': 60,
        'lag': 0, 'method': 'spearman', 'threshold': 0.8,
        'theme': 'solarized-light', 'refresh': True,
    })
    reports = result['factors']
    assert reports and reports[0]['summary']['ic_mean'] is not None
    groups = result['charts']
    assert groups and groups[0]['charts'], groups
    assert not groups[0].get('note')
    html = pathlib.Path(groups[0]['charts'][0]['file']).read_text(
        encoding='utf-8', errors='ignore')
    assert 'background: #fdf6e3' in html


def test_summary_chart_follows_solarized_theme(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_LAB_CHARTS_DIR', str(tmp_path / 'charts'))
    monkeypatch.setenv('MINIBT_AI_DIR', str(tmp_path / 'ai'))
    from minibt.desk import lab_api
    csv = tmp_path / 'data.csv'
    _frame().to_csv(csv, index=False)
    result = lab_api.dispatch('lab_summary', {
        'data': {'paths': {'I2609_60': str(csv)}},
        'price': 'close',
        'factors': [{'kind': 'indicator', 'key': 'alpha_bins',
                     'label': 'bins · Alpha', 'params': {'bins': 10}}],
        'horizon': 1, 'n_groups': 5, 'theme': 'solarized-light',
        'refresh': True,
    })
    html = pathlib.Path(result['file']).read_text(
        encoding='utf-8', errors='ignore')
    assert 'background: #fdf6e3' in html
    assert 'color:#3b3a32' in html
    assert '#fdf6e3' in html and '#fffaf0' in html


def test_lab_page_renders_empty_chart_note():
    page = (ROOT / 'jslib/src/desk/lab-page.ts').read_text(encoding='utf-8')
    assert 'group.note' in page
    api = (ROOT / 'minibt/desk/lab_api.py').read_text(encoding='utf-8')
    assert '没有可绘制的图表' in api
