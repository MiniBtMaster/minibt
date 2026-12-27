# -*- coding: utf-8 -*-
"""复现 test_minibt_desk_cell_switch 的第一步，看后端到底走了哪条路。"""
import sys
import tempfile
import traceback

from minibt.desk import app as appmod, user_prefs

tmp = tempfile.mkdtemp()
user_prefs.PREFS_FILE = tmp + r'\p.json'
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

orig = desk._switch_layout_cell


def traced(*args, **kwargs):
    print('>>> _switch_layout_cell', args, kwargs)
    try:
        out = orig(*args, **kwargs)
        print('<<< ok')
        return out
    except Exception:
        traceback.print_exc()
        raise


desk._switch_layout_cell = traced
desk._on_switch_symbol({'from': tab, 'to': 'DCE.c2701', 'name': '玉米', 'cell': 1})
print('layout symbols =', desk.tabs[tab]['layout']['symbols'])
print('tabs keys =', list(desk.tabs))
print('patches =', [str(x)[:120] for x in desk.sent][:6])
