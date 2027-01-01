"""P18：目录缓存结构版本 + TradingView 信号箭头/配色 + 买卖盘点差盘 ✓"""
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK_TS = ROOT / 'jslib' / 'src' / 'desk'


def _read(path):
    return path.read_text(encoding='utf-8')


def _frame(rows=12):
    pd = pytest.importorskip('pandas')
    np = pytest.importorskip('numpy')
    close = 100 + np.arange(rows, dtype=float)
    return pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 1_000_000_000
                     for i in range(rows)],
        'open': close - 1, 'high': close + 2, 'low': close - 2,
        'close': close, 'volume': np.ones(rows),
        'symbol': 'SHFE.demo01', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


# ------------------------------------------------------- 目录缓存结构版本
def test_schema_stamp_covers_structure(tmp_path, monkeypatch):
    from minibt.desk import indicator_catalog as cat

    monkeypatch.setattr(cat, 'CACHE_FILE', str(tmp_path / 'ind.json'))
    stamp = cat.schema_stamp()
    assert f'schema{cat.CATALOG_SCHEMA}' in stamp
    # 分组 / 库定义变了 → 版本一定变（不然会用到旧缓存 ✗）
    assert 'TradingView' in stamp or cat.TRADINGVIEW_PREFIX in stamp
    # 旧缓存只写了 minibt 版本 → 视为过期 ✓
    (tmp_path / 'ind.json').write_text(json.dumps(
        {'version': cat.minibt_version(), 'items': [{'key': 'stale'}]}),
        encoding='utf-8')
    items = cat.catalog()
    assert items and items[0]['key'] != 'stale'


def test_cache_survives_patch_version_bump(tmp_path, monkeypatch):
    """只升级 patch 版本号（源码指纹不变）→ 旧目录缓存仍可用 ✓"""
    from minibt.desk import indicator_catalog as cat

    monkeypatch.setattr(cat, 'CACHE_FILE', str(tmp_path / 'ind.json'))
    items = cat.catalog(refresh=True)
    path = tmp_path / 'ind.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    _old, suffix = data['version'].split('|', 1)
    data['version'] = '0.0.1|' + suffix
    path.write_text(json.dumps(data), encoding='utf-8')
    assert cat._read_cache(cat.schema_stamp()), '版本号变了但指纹一致应复用缓存'
    # schema / 源码指纹变了仍必须失效 ✓
    data['version'] = '0.0.1|' + suffix.replace(
        suffix.split('|')[1], 'changed123456', 1)
    path.write_text(json.dumps(data), encoding='utf-8')
    assert cat._read_cache(cat.schema_stamp()) is None


def test_cache_roundtrip_uses_schema_stamp(tmp_path, monkeypatch):
    from minibt.desk import indicator_catalog as cat

    monkeypatch.setattr(cat, 'CACHE_FILE', str(tmp_path / 'ind.json'))
    items = cat.catalog(refresh=True)
    data = json.loads((tmp_path / 'ind.json').read_text(encoding='utf-8'))
    assert data['version'] == cat.schema_stamp()
    again = cat.catalog()
    assert len(again) == len(items)


# ------------------------------------------------------- 信号箭头 / 配色
def test_signal_columns_become_markers():
    from minibt.desk import indicator_catalog as cat
    pd = pytest.importorskip('pandas')
    np = pytest.importorskip('numpy')

    frame = _frame()
    result = pd.DataFrame({
        'long_signal': [0, 1, 0, 0, -1, 0, 1, 0, 0, 0, 0, 0],
        'value': np.arange(12, dtype=float),
    })
    items = cat._to_items('tv:Demo', {'name': 'Demo', 'overlap': True},
                          result, cat._stamps(frame), np, 600, frame)
    by_key = {item['key']: item for item in items}
    signal = by_key['tv:Demo:long_signal']
    assert signal['kind'] == 'marker'
    assert signal['overlay'] is True
    # 0 = 没有信号，不当箭头 ✓
    assert len(signal['markers']) == 3
    first = signal['markers'][0]
    assert first['position'] == 'belowBar' and first['shape'] == 'arrowUp'
    assert first['color'] == cat.SIGNAL_BUY_COLOR
    sell = [m for m in signal['markers'] if m['shape'] == 'arrowDown']
    assert sell and sell[0]['position'] == 'aboveBar'
    assert sell[0]['color'] == cat.SIGNAL_SELL_COLOR
    # 普通数值列还是线
    assert by_key['tv:Demo:value']['kind'] == 'line'


def test_signal_line_colors_by_name():
    from minibt.desk import indicator_catalog as cat

    colors = ('#111111', '#222222')
    assert cat._signal_color('long_signal', 0, colors) == cat.SIGNAL_BUY_COLOR
    assert cat._signal_color('short_signal', 1, colors) == cat.SIGNAL_SELL_COLOR
    assert cat._signal_color('k1', 1, colors) == '#222222'


def test_is_signal_line_needs_hint_and_discrete_values():
    from minibt.desk import indicator_catalog as cat

    assert cat._is_signal_line('buy_signal', [0, 0, 1])
    # 名字像信号但取值是连续量 → 不当箭头（避免把均线画成箭头 ✗）
    assert not cat._is_signal_line(
        'long_value', [float(i) / 100 for i in range(60)])
    # 名字没有提示词 → 不是信号
    assert not cat._is_signal_line('k1', [0, 1, 0])
    # 编码 / 文本标记 / 风控线：离散值也不能当信号（会和 long/short_signal 重复）✓
    assert not cat._is_signal_line('long_code', [0, 1, 2])
    assert not cat._is_signal_line('short_code', [0, 1, 2])
    assert not cat._is_signal_line('buy_label', [0, 1])
    assert not cat._is_signal_line('sell_label', [0, 1])
    assert not cat._is_signal_line('long_stop', [0, 1])
    assert not cat._is_signal_line('buyprice', [0, 1])


# ------------------------------------------------------- 买卖盘（点差盘）
def test_ticket_has_buy_spread_sell_layout():
    # 2026-11-03：买卖盘挪到 `ticket-bar.ts`（**每格一条** + 行尾 👁 ✓）
    bar = _read(DESK_TS / 'ticket-bar.ts')
    for key in ('desk-ticket-row', 'desk-ticket-side', 'desk-ticket-spread',
                '买入', '卖出', '平仓', 'desk-ticket-price'):
        assert key in bar, key
    # 两个图表页只负责路由 / 落盘 / 下单命令 ✓
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = _read(DESK_TS / name)
        assert 'setTicketBook' in page and 'setDecimals' in page
        assert ("'ticket_order'" if name == 'chart-page.ts'
                else "'local_order'") in page
    css = (_read(DESK_TS / 'desk.css') + _read(DESK_TS / 'desk-pages.css'))
    for key in ('.desk-ticket-side.buy', '.desk-ticket-side.sell',
                '.desk-ticket-side.flat', '.desk-ticket-spread'):
        assert key in css, key


def test_ticket_labels_follow_position():
    # 多仓 → 右侧平仓；空仓 → 左侧平仓（和 minibt 实时图一致 ✓）
    bar = _read(DESK_TS / 'ticket-bar.ts')
    assert 'const leftClose = this.net < 0' in bar
    assert 'const rightClose = this.net > 0' in bar
    # 点差 = |卖一 − 买一|
    assert 'Math.abs(this.ask - this.bid)' in bar


def test_marker_kind_supported_in_layer():
    layer = _read(DESK_TS / 'indicator.ts')
    for key in ("'line' | 'hist' | 'candles' | 'marker' | 'vp'", 'createSeriesMarkers',
                '_applyMarkers', 'markerSeries.delete'):
        assert key in layer, key
