# -*- coding: utf-8 -*-
"""MACD 柱体 VP 副图指标回归。

覆盖：
1. 个人指标 `macd_hist_vp.py` 同时产出 MACD（dif/dea/hist）与 VP 项；
2. VP 与 MACD 共用同一个副图 pane（`overlay=False`, `pane='MACDHistVP'`）；
3. VP 纵轴（vpLo/vpHi）跟随 MACD 柱体 hist 的滚动区间，而不是 K 线价格；
4. VP 柱体按 hist 档位中心正负着色（`color_mode='sign'`）；
5. 混合列（普通线 + vp 列）拆分后普通线不再被 VP 吃掉（兼容 VolumeProfileMA）。
"""
from __future__ import annotations

import pathlib
import shutil

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'
VP_FILE = pathlib.Path.home() / '.minibt' / 'personal' / 'indicators' / 'macd_hist_vp.py'


def _frame(n: int = 320) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    close = 100.0 + np.cumsum(rng.normal(0, 0.6, n))
    return pd.DataFrame({
        'datetime': pd.date_range('2026-01-01', periods=n, freq='min'),
        'open': close + rng.normal(0, 0.1, n),
        'high': close + 0.5,
        'low': close - 0.5,
        'close': close,
        'volume': rng.uniform(1, 100, n),
    })


MIXED_FILE = '''# -*- coding: utf-8 -*-
import numpy as np
from minibt import BtIndicator
from minibt.utils import VPStyle

class MixedVP(BtIndicator):
    lines = ('ma',) + tuple(f'vp{j}' for j in range(40))
    params = dict(length=20, price_bars=20)
    overlap = True
    category = 'vp'
    vpstyle = VPStyle()
    def next(self):
        close = np.asarray(self.close.values, dtype=float)
        n = close.shape[0]
        ma = close * 0 + 1.0
        vp = np.zeros((n, 40), dtype=float)
        vp[:, 20] = 2.0
        return np.column_stack((ma, vp))
'''


@pytest.fixture
def personal_root(tmp_path, monkeypatch):
    from minibt.desk import personal

    if not VP_FILE.exists():
        pytest.skip('macd_hist_vp.py 未安装到个人指标目录')
    ind_dir = tmp_path / 'personal' / 'indicators'
    ind_dir.mkdir(parents=True)
    shutil.copy(VP_FILE, ind_dir / 'macd_hist_vp.py')
    (ind_dir / 'mixed_vp.py').write_text(MIXED_FILE, encoding='utf-8')
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, '_SCAN_CACHE', {})
    personal.ensure_directories()
    return personal


def test_macd_hist_vp_outputs_macd_and_subpane_vp(personal_root):
    personal = personal_root
    frame = _frame()
    key = next(str(entry['key']) for entry in personal.scan()
               if entry.get('name') == 'MACDHistVP')
    out = personal.compute(frame, key, limit=600)
    kinds = [(item.get('kind'), item.get('key')) for item in out]
    assert len(out) == 4
    assert [item.get('kind') for item in out[:3]] == ['line', 'line', 'hist']
    assert out[0]['key'].endswith(':dif')
    assert out[1]['key'].endswith(':dea')
    assert out[2]['key'].endswith(':hist')
    vp = out[3]
    assert vp['kind'] == 'vp'
    assert vp['key'].endswith(':vp')
    assert vp['source'] == key

    # 同副图 + 同一 pane
    for item in out:
        assert item['overlay'] is False
        assert item['pane'] == 'MACDHistVP'
    assert vp['label'] == 'MACDHistVP.vp'
    assert vp['vpStyle']['axis_column'] == 'hist'
    assert vp['vpStyle']['color_mode'] == 'sign'
    assert kinds  # keep variable used

    # 纵轴范围 = 最近 120 根 hist 的 min / max（不是 K 线 low/high）
    hist = [value for _t, value in out[2]['data'] if value is not None]
    window = 120
    assert vp['vpBars'] == window
    assert len(vp['vpLo']) == len(frame)
    np.testing.assert_allclose(
        vp['vpLo'][-1], min(hist[-window:]), rtol=0, atol=1e-9)
    np.testing.assert_allclose(
        vp['vpHi'][-1], max(hist[-window:]), rtol=0, atol=1e-9)
    # 明显不是价格区间（BTC/股价 100 左右 vs MACD 柱几个点）
    assert abs(vp['vpLo'][-1]) < 20 and abs(vp['vpHi'][-1]) < 20
    # 最后一根的 VP 总权重 = 最近 120 根 |hist| 之和
    expected_total = float(np.abs(np.asarray(hist[-120:], dtype=float)).sum())
    got_total = float(np.sum(vp['vpMatrix'][-1]))
    assert got_total == pytest.approx(expected_total, rel=1e-6)

    # 正负档位都有分布（MACD 柱围绕 0 轴）
    row = np.asarray(vp['vpMatrix'][-1], dtype=float)
    centers = np.linspace(vp['vpLo'][-1], vp['vpHi'][-1], 41)[:-1] + (
        (vp['vpHi'][-1] - vp['vpLo'][-1]) / 40 / 2)
    assert row[centers > 0].sum() > 0
    assert row[centers < 0].sum() > 0


def test_mixed_vp_columns_keep_other_lines(personal_root):
    """普通列 + vp 列混合时，普通线照常输出，VP 单独出一项。"""
    personal = personal_root
    frame = _frame(200)
    key = next(str(entry['key']) for entry in personal.scan()
               if entry.get('name') == 'MixedVP')
    out = personal.compute(frame, key, limit=600)
    assert any(item.get('key', '').endswith(':ma') for item in out)
    vp = next(item for item in out if item.get('kind') == 'vp')
    assert vp.get('overlay') is True
    assert vp.get('source') == key
    assert vp.get('label') == 'MixedVP.vp'


def test_frontend_supports_subpane_vp_and_sign_coloring():
    vp = (DESK / 'vp-overlay.ts').read_text(encoding='utf-8')
    assert 'setPane(paneIndex: number)' in vp
    assert "String(style.color_mode || '').toLowerCase() === 'sign'" in vp
    assert 'this._dropSeries();' in vp
    assert 'autoscaleInfoProvider' in vp
    assert 'paneIndex' in vp
    ind = (DESK / 'indicator.ts').read_text(encoding='utf-8')
    assert 'paneIndexForKey(paneKey: string): number' in ind
    assert "if (!item.overlay) {" in ind
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = (DESK / name).read_text(encoding='utf-8')
        assert 'overlay.setPane(paneIndex);' in page
        assert 'paneIndexForKey' in page
