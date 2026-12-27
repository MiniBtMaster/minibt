"""``minibt.lab.expr``：表达式 / 算子 / minibt 指标 / 因子库 ✓"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from minibt.lab import expr
from minibt.lab.panel import Panel


@pytest.fixture()
def panel():
    rng = np.random.default_rng(1)
    dates = pd.date_range('2026-01-01', periods=80, freq='D')
    frames = {}
    for name in ('a', 'b', 'c'):
        close = 100.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.01, 80)))
        frames[name] = pd.DataFrame({
            'open': close, 'high': close * 1.01, 'low': close * 0.99,
            'close': close, 'volume': rng.integers(1000, 5000, 80).astype(float),
        }, index=dates)
    return Panel.from_frames(frames)


def test_ref_sign_matches_qlib(panel):
    """qlib 的 ``Ref(x, -1)`` = 未来一根 ✓"""
    out = expr.evaluate('Ref($close, -1)', panel, allow_future=True)
    assert out.iloc[0, 0] == pytest.approx(panel['close'].iloc[1, 0])
    past = expr.evaluate('Ref($close, 1)', panel)
    assert past.iloc[1, 0] == pytest.approx(panel['close'].iloc[0, 0])
    # 末尾：未来数据不存在 → NaN ✓
    assert np.isnan(out.iloc[-1, 0])


def test_future_guard(panel):
    with pytest.raises(ValueError, match='未来'):
        expr.evaluate('Ref($close, -1) / $close', panel)
    with pytest.raises(ValueError, match='未来'):
        expr.evaluate('Ref($close, periods=-2) / $close', panel)
    # label 场景显式放行
    assert expr.evaluate('Ref($close, -1) / $close', panel,
                         allow_future=True).shape == panel['close'].shape


def test_arithmetic_and_rolling(panel):
    out = expr.evaluate('($close - Mean($close, 5)) / Std($close, 5)', panel)
    close = panel['close']['a']
    expected = ((close - close.rolling(5).mean())
                / close.rolling(5).std(ddof=1))
    assert np.allclose(out['a'].dropna(), expected.dropna())


def test_cross_section_ops(panel):
    rank = expr.evaluate('CSRank($close)', panel)
    assert rank.max(axis=1).dropna().eq(1.0).all()
    assert np.allclose(rank.sum(axis=1).dropna(),
                       (1 + 2 + 3) / 3 * 1.0 * 1.0, atol=0.0)
    z = expr.evaluate('CSZScore($close)', panel)
    assert np.allclose(z.mean(axis=1).dropna(), 0.0, atol=1e-12)


def test_slope_rsquare_resi_match_polyfit(panel):
    close = panel['close']
    slope = expr.evaluate('Slope($close, 10)', panel)
    rsquare = expr.evaluate('Rsquare($close, 10)', panel)
    resi = expr.evaluate('Resi($close, 10)', panel)
    for column in close.columns:
        window = close[column].to_numpy()[-10:]
        x = np.arange(1, 11)
        coefficient = np.polyfit(x, window, 1)
        assert slope[column].iloc[-1] == pytest.approx(coefficient[0])
        assert rsquare[column].iloc[-1] == pytest.approx(
            np.corrcoef(x, window)[0, 1] ** 2)
        predicted = np.polyval(coefficient, 10)
        assert resi[column].iloc[-1] == pytest.approx(window[-1] - predicted)


def test_rank_and_corr(panel):
    rank = expr.evaluate('Rank($close, 20)', panel)
    assert rank['a'].dropna().between(0.0, 1.0).all()
    corr = expr.evaluate('Corr($close, $volume, 10)', panel)
    assert corr['a'].dropna().between(-1.0, 1.0).all()


def test_unknown_function_and_bad_syntax(panel):
    with pytest.raises(ValueError, match='未知函数'):
        expr.evaluate('NoSuch($close)', panel)
    with pytest.raises(ValueError, match='语法'):
        expr.evaluate('Ref($close', panel)
    with pytest.raises(KeyError, match='字段'):
        expr.evaluate('$open_interest', panel)


def test_minibt_catalog_indicator(panel):
    added = expr.register_catalog(only=('rsi',))
    # 其它用例可能已注册过 PTA:RSI / RSI（注册表全局共享，replace=False）→
    # 已存在时 added=0 也是正常的；关键是能正常求值且别名一致 ✓
    assert added >= 0
    assert any('RSI' in name.upper() for name in expr.registered())
    out = expr.evaluate('PTA:rsi($close, 14)', panel)
    assert out.shape == panel['close'].shape
    assert np.isfinite(out).sum().sum() > 0
    alias = expr.evaluate('RSI($close, 14)', panel)
    assert np.allclose(out.dropna(), alias.dropna())


def test_alpha_factor_registered(panel):
    try:
        import alpha  # noqa: F401
    except Exception:                                            # noqa: BLE001
        pytest.skip('没有 py-alpha-lib（alpha 包）')
    out = expr.evaluate('Alpha101(101)', panel)
    assert out.shape == panel['close'].shape
    assert np.isfinite(out).sum().sum() > 0
