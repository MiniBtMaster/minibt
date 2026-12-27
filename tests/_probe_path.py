# -*- coding: utf-8 -*-
"""临时探针：确认 pytest 里 import 到的 minibt 是仓库版还是 site-packages 版。"""
import sys


def test_probe_paths():
    import minibt
    from minibt.desk import commands_layout

    print('minibt.__file__ =', getattr(minibt, '__file__', None))
    print('commands_layout =', commands_layout.__file__)
    print('sys.path[:4] =', sys.path[:4])
