# -*- coding: utf-8 -*-
"""test_minibt_pane_zorder.py：两条 miniqt 相关的用例加 importorskip（整包已移除）。"""
import io

P = r'C:\Users\86137\Desktop\pylightcharts\tests\test_minibt_pane_zorder.py'
t = io.open(P, 'r', encoding='utf-8').read()

if "importorskip('miniqt')" in t:
    raise SystemExit('already patched')

old1 = ('def test_miniqt_histogram_first_is_stable():\n'
        '    """miniqt 的建序列循环也要柱体优先，且**稳定**（同类保持原序 ✓）"""\n'
        '    from miniqt.app.windows.pylightcharts_window import _histogram_first\n')
new1 = ('def test_miniqt_histogram_first_is_stable():\n'
        '    """miniqt 的建序列循环也要柱体优先，且**稳定**（同类保持原序 ✓）"""\n'
        "    pytest.importorskip('miniqt')     # ★ miniqt 整包已移除 → 直接 skip ✓\n"
        '    from miniqt.app.windows.pylightcharts_window import _histogram_first\n')

old2 = ("def test_miniqt_uses_histogram_first_in_creation_loop():\n"
        "    src = _read('miniqt', 'app', 'windows', 'pylightcharts_window.py')\n")
new2 = ("def test_miniqt_uses_histogram_first_in_creation_loop():\n"
        "    pytest.importorskip('miniqt')     # ★ miniqt 整包已移除 → 直接 skip ✓\n"
        "    src = _read('miniqt', 'app', 'windows', 'pylightcharts_window.py')\n")

for old, new in ((old1, new1), (old2, new2)):
    if t.count(old) != 1:
        raise SystemExit('anchor %d: %r' % (t.count(old), old[:60]))
    t = t.replace(old, new, 1)

io.open(P, 'w', encoding='utf-8', newline='').write(t)
print('patched test_minibt_pane_zorder.py')
