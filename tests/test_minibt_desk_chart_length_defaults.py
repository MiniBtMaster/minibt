"""设置 → 图表配置：期货数据长度默认 1000、期货历史长度默认 2000。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_chart_lengths_defaults_are_1000_and_2000(monkeypatch):
    from minibt.desk import user_prefs
    from minibt.desk.commands_chart import ChartCommands

    monkeypatch.setattr(user_prefs, 'settings', lambda: {})
    dummy = object.__new__(ChartCommands)
    history, data_length = dummy.chart_lengths()
    assert (history, data_length) == (2000, 1000)

    # 用户显式保存的值仍优先 ✓
    monkeypatch.setattr(user_prefs, 'settings', lambda: {
        'chart_history': 6000, 'chart_data_length': 3000,
    })
    assert dummy.chart_lengths() == (6000, 3000)


def test_settings_panel_uses_new_defaults_and_default_labels():
    shared = _read('jslib/src/desk/settings-shared.ts')
    assert "{ value: 1000, label: '1000（默认）' }" in shared
    assert "{ value: 2000, label: '2000（默认）' }" in shared
    assert "3000（默认）" not in shared
    assert "6000（默认）" not in shared
    panel = _read('jslib/src/desk/settings-chart-panel.ts')
    assert 'Number(v.chart_history || 2000)' in panel
    assert 'Number(v.chart_data_length || 1000)' in panel
    assert 'Number(value) || 2000' in panel
    assert 'Number(value) || 1000' in panel
    # i18n 词典也改成新默认标签（英文界面不残留旧默认值）✓
    dict_src = _read('jslib/src/desk/i18n/settings-dict.ts')
    assert "'2000（默认）': '2000 (default)'" in dict_src
    assert "'1000（默认）': '1000 (default)'" in dict_src
    assert "'6000（默认）'" not in dict_src
    assert "'3000（默认）'" not in dict_src
