"""A9：图表导出增强（CSV / JSON / Parquet + 导出元数据）。"""
from __future__ import annotations

import json

import pytest


def _desk():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    return desk


def _prepare(tmp_path, monkeypatch):
    from minibt.desk import app as app_module
    from minibt.desk import user_prefs

    monkeypatch.setattr(app_module, 'EXPORTS_DIR', str(tmp_path / 'exports'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    return app_module, user_prefs


def test_export_csv_and_json_with_metadata(tmp_path, monkeypatch):
    app_module, prefs = _prepare(tmp_path, monkeypatch)
    desk = _desk()

    desk._on_export_csv({
        'name': 'chart.csv', 'format': 'csv', 'rows': 2,
        'text': 'time,close\n1700000000,101\n1700000060,102\n',
    })
    row = [item for item in desk.pushed
           if item.get('type') == 'exports'][-1]['items'][0]
    assert row['format'] == 'csv'
    assert row['rows'] == 2
    csv_path = row['path']
    assert csv_path.endswith('.csv')
    with open(csv_path, encoding='utf-8-sig') as handle:
        assert '101' in handle.read()

    desk._on_export_csv({
        'name': 'chart.json', 'format': 'json', 'rows': 1,
        'text': json.dumps({'columns': ['time'], 'rows': [{'time': 1}]}),
    })
    row = [item for item in desk.pushed
           if item.get('type') == 'exports'][-1]['items'][0]
    assert row['format'] == 'json'
    assert row['path'].endswith('.json')
    assert app_module.os.path.isfile(row['path'])
    with open(row['path'], encoding='utf-8') as handle:
        data = json.load(handle)
    assert data['rows'] == [{'time': 1}]
    # 导出历史里保留格式（设置页 / 导出历史菜单展示 ✓）
    saved = prefs.exports()
    assert any(item['format'] == 'json' for item in saved)


def test_export_parquet_roundtrip(tmp_path, monkeypatch):
    pytest.importorskip('pandas')
    pytest.importorskip('pyarrow')
    _prepare(tmp_path, monkeypatch)
    desk = _desk()
    desk._on_export_csv({
        'name': 'chart.parquet', 'format': 'parquet',
        'columns': ['time', 'close', 'MA5'],
        'rows': [[1700000000, 101.0, 100.5],
                 [1700000060, 102.0, None]],
    })
    row = [item for item in desk.pushed
           if item.get('type') == 'exports'][-1]['items'][0]
    assert row['format'] == 'parquet'
    assert row['rows'] == 2
    assert row['path'].endswith('.parquet')
    import pandas as pd
    frame = pd.read_parquet(row['path'])
    assert list(frame.columns) == ['time', 'close', 'MA5']
    assert len(frame) == 2
    assert float(frame.iloc[0]['close']) == 101.0


def test_export_parquet_rejects_empty_payload(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    desk = _desk()
    desk._on_export_csv({'name': 'empty.parquet', 'format': 'parquet',
                         'columns': ['time'], 'rows': []})
    toasts = [item for item in desk.pushed if item.get('type') == 'toast']
    assert toasts and '内容为空' in str(toasts[-1])
    assert not (tmp_path / 'exports').exists()
