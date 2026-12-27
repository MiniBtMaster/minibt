# -*- coding: utf-8 -*-
"""临时探针：pytest 环境下 `_on_switch_symbol` 为什么没换格子。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_probe(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    tab = 'DCE.a2701'
    desk.tabs[tab] = {
        'cycle': 60,
        'indicators': [{'key': 'ma'}],
        'layout': {
            'cols': 2, 'rows': 1,
            'symbols': [tab, 'DCE.m2701'],
            'cells': [
                {'symbol': tab, 'indicators': [{'key': 'ma'}]},
                {'symbol': 'DCE.m2701', 'indicators': [{'key': 'rsi'}]},
            ],
        },
    }
    print('offline=', desk.offline, 'feeds=', bool(desk.feeds))
    print('reason=', repr(desk._session_tab_reason('DCE.c2701')))
    desk._on_switch_symbol({'from': tab, 'to': 'DCE.c2701',
                            'name': '玉米', 'cell': 1})
    print('symbols=', desk.tabs[tab]['layout']['symbols'])
    print('sent=', [str(x)[:100] for x in desk.sent][:4])
