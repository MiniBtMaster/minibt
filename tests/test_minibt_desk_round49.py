"""第 49 轮：键盘精灵「常用指标 MACD」来源确认 + 尾增量补丁带 page ✓"""
from __future__ import annotations


pd = __import__('pytest').importorskip('pandas')


def _frame(rows=120, symbol='DCE.pp2701'):
    close = [100.0 + index * 0.2 for index in range(rows)]
    start_ns = 1_700_200_000_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': symbol, 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 10.0,
    })


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_sprite_common_macd_comes_from_builtin_indicators(tmp_path, monkeypatch):
    """键盘精灵第一条 MACD（常用指标）= minibt/desk/indicators.py 内置 MACD ✓"""
    desk = _desk(tmp_path, monkeypatch)
    from minibt.desk import indicator_catalog, indicators

    desk._on_sprite_search({'text': 'macd', 'limit': 30})
    sprite = [p for p in desk.sent
              if isinstance(p, dict) and p.get('type') == 'sprite'][-1]
    first = sprite['items'][0]
    assert first['kind'] == 'indicator'
    assert first['key'] == 'MACD'
    assert first['label'] == 'MACD'
    assert first['group'] == '常用指标'
    # 其它 MACD 来自完整指标库 / 个人脚本，key 与常用指标不同 ✓
    others = [item for item in sprite['items']
              if item.get('kind') == 'indicator'
              and item.get('group') != '常用指标'
              and 'macd' in str(item.get('label') or '').lower()]
    assert others
    assert all(item.get('key') != 'MACD' for item in others)
    # 常用 MACD = desk/indicators.py `_build` 的 ewm 实现（3 条线 + source=MACD）
    assert any(entry['key'] == 'MACD' for entry in indicators.CATALOG)
    payload = indicators.compute(
        'DCE.pp2701', _frame(60), [{'key': 'MACD', 'params': {}}])
    keys = [item['key'] for item in payload['items']]
    assert keys == ['MACD_DIF', 'MACD_DEA', 'MACD_HIST']
    assert all(item.get('source') == 'MACD' for item in payload['items'])
    assert all(item.get('pane') == 'MACD' for item in payload['items'])
    desk.close()


def test_refresh_indicator_last_patch_carries_page(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    tab = 'DCE.pp2701'
    info = desk.tabs.setdefault(tab, {})
    info.update({
        'cycle': 60,
        'indicators': [{'key': 'MACD', 'params': {}}],
        'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                   'cells': [{'symbol': tab, 'indicators': []}]},
    })
    frame = _frame()
    from minibt.desk import protocol

    desk._refresh_indicators(tab, info, protocol.bars_from_frame(frame), frame)
    desk.sent.clear()
    changed = frame.copy()
    changed.loc[changed.index[-1], 'close'] = 101.0
    bars = [{'time': int(changed['datetime'].iloc[-1]) // 1_000_000_000,
             'close': 101.0}]
    info['_ind_at'] = 0
    page = 'chart:DCE.pp2701~2'
    desk._refresh_indicators(tab, info, bars, changed, _page=page)
    patches = [p for p in desk.sent
               if isinstance(p, dict) and p.get('type') == 'indicator']
    assert patches and patches[-1].get('mode') == 'last'
    assert patches[-1].get('page') == page
    desk.close()
