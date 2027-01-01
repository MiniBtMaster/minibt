"""纯前端 PI 布局设置不回推整份 settings（切页不卡顿）✓"""
from __future__ import annotations

from minibt.desk import user_prefs
from minibt.desk.commands_misc import MiscCommands


class _Dummy(MiscCommands):
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.logs: list[str] = []

    def push(self, patch) -> None:
        self.sent.append(patch)

    def push_log(self, text, level='info') -> None:
        self.logs.append(f'{level}:{text}')


def test_pi_layout_settings_persist_without_settings_echo(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = _Dummy()
    for key, value in (
        ('pi_side_width', 280),
        ('pi_input_ratio', 0.34),
        ('pi_input_height', 180),
        ('pi_last_session', 'sess-1'),
        ('pi_last_file', 'a.py'),
    ):
        desk._on_set_setting({'key': key, 'value': value})
        assert desk.sent == [], key
    saved = user_prefs.settings()
    assert saved['pi_side_width'] == 280
    assert saved['pi_input_ratio'] == 0.34
    assert saved['pi_input_height'] == 180
    assert saved['pi_last_session'] == 'sess-1'
    assert saved['pi_last_file'] == 'a.py'


def test_normal_setting_still_echoes_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = _Dummy()
    desk._on_set_setting({'key': 'indicator_legend_style', 'value': 'classic'})
    assert desk.sent and desk.sent[-1]['type'] == 'settings'
    assert desk.sent[-1]['settings']['indicator_legend_style'] == 'classic'
