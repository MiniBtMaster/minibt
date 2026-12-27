"""会话恢复：图表 tab 快照 / 落盘 / 启动恢复 / 关闭开关 ✓"""
from __future__ import annotations

import json

from minibt.desk import user_prefs as prefs


def test_session_roundtrip_and_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    tabs = [{'symbol': f'SHFE.rb{2600 + index}', 'name': 'x',
             'cycle': 60, 'layout': ['A.B']} for index in range(20)]
    saved = prefs.save_session({'tabs': tabs, 'at': 'now'})
    assert len(saved['tabs']) == prefs.SESSION_LIMIT
    assert prefs.session()['tabs'][0]['symbol'] == 'SHFE.rb2600'
    assert prefs.clear_session()['tabs'] == []
    assert prefs.session()['tabs'] == []


def test_session_ignores_empty_symbols(tmp_path, monkeypatch):
    monkeypatch.setattr(prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    prefs.save_session({'tabs': [{'symbol': ''}, {'symbol': 'SHFE.rb2610',
                                                  'cycle': 'x'}]})
    tabs = prefs.session()['tabs']
    assert len(tabs) == 1
    assert tabs[0]['symbol'] == 'SHFE.rb2610'
    assert tabs[0]['cycle'] == 60          # 非法周期 → 默认 1 分钟 ✓


def _desk(monkeypatch):
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    desk.log_to_ui = True
    desk._booted = True
    desk._sent = []
    desk.sender = desk._sent.append
    return desk


def _patches(desk):
    out = []
    for script in desk._sent:
        try:
            out.append(json.loads(script[script.index('(') + 1:
                                        script.rindex(')')]))
        except Exception:                                    # noqa: BLE001 S112
            continue
    return out


def test_session_record_only_realtime_charts(monkeypatch):
    desk = _desk(monkeypatch)
    desk.tabs = {
        'SHFE.rb2610': {'symbol': 'SHFE.rb2610', 'cycle': 300,
                        'name': '螺纹', 'layout': {'symbols': ['SHFE.rb2610',
                                                              'SHFE.ag2612']}},
        'local_csv': {'symbol': 'local_csv', 'cycle': 60},
        'KQ.m@SHFE.rb': {'symbol': 'KQ.m@SHFE.rb', 'cycle': 60},
    }
    record = desk._session_record()
    assert [item['symbol'] for item in record['tabs']] == [
        'SHFE.rb2610', 'KQ.m@SHFE.rb']
    assert record['tabs'][0]['cycle'] == 300
    assert record['tabs'][0]['layout'] == ['SHFE.rb2610', 'SHFE.ag2612']
    desk.close()


def test_session_step_saves_and_clears(monkeypatch):
    desk = _desk(monkeypatch)
    saved = {}
    cleared = []

    monkeypatch.setattr(prefs, 'save_session',
                        lambda record: saved.update(record) or record)
    monkeypatch.setattr(prefs, 'clear_session',
                        lambda: cleared.append(1) or {'tabs': []})
    desk.tabs = {'SHFE.rb2610': {'symbol': 'SHFE.rb2610', 'cycle': 60}}
    desk._session_at = 0.0
    desk._session_step()
    assert saved and saved['tabs'][0]['symbol'] == 'SHFE.rb2610'
    # 同一份指纹 → 3 秒内不重复写 ✓
    saved.clear()
    desk._session_at = 0.0
    desk._session_step()
    assert saved == {}
    # 关掉所有图 → 清空（曾经有过 tab）✓
    desk.tabs = {}
    desk._session_at = 0.0
    desk._session_step()
    assert cleared
    desk.close()


def _ready_futures(desk):
    """给离线 Desk 塞一个可用的期货源（会话恢复要过行情源检查 ✓）"""
    class Feed:
        channel = 'futures'
        kind = 'futures'

        @staticmethod
        def available():
            return True

    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    return feed


def test_flush_pushes_saved_session(monkeypatch):
    desk = _desk(monkeypatch)
    _ready_futures(desk)
    monkeypatch.setattr(prefs, 'settings', lambda: {'restore_session': True})
    monkeypatch.setattr(prefs, 'session', lambda: {
        'tabs': [{'symbol': 'SHFE.rb2610', 'name': '螺纹', 'cycle': 300,
                  'layout': ['SHFE.rb2610']}],
        'at': '2026-12-08 10:00:00'})
    monkeypatch.setattr(prefs, 'watch', lambda: {'groups': []})
    desk.sender = desk._sent.append
    desk._booted = False
    desk.flush()
    patches = _patches(desk)
    session = [item for item in patches if item.get('type') == 'session']
    assert session and session[0]['tabs'][0]['cycle'] == 300
    desk.close()


def test_flush_skips_tabs_without_ready_market(monkeypatch):
    """币安没登录 / OpenD 没开 → 不恢复对应页，避免一直空白卡住 ✓"""
    desk = _desk(monkeypatch)
    _ready_futures(desk)
    monkeypatch.setattr(prefs, 'settings', lambda: {'restore_session': True})
    monkeypatch.setattr(prefs, 'session', lambda: {
        'tabs': [
            {'symbol': 'SHFE.rb2610', 'cycle': 60},
            {'symbol': 'BINANCE.BTCUSDC', 'cycle': 60},
            {'symbol': 'SSE.601988', 'cycle': 60},
        ],
        'at': '2026-12-11 10:00:00'})
    monkeypatch.setattr(prefs, 'watch', lambda: {'groups': []})
    desk.sender = desk._sent.append
    desk._booted = False
    desk.flush()
    patches = _patches(desk)
    session = [item for item in patches if item.get('type') == 'session']
    assert session and [item['symbol'] for item in session[0]['tabs']] == [
        'SHFE.rb2610']
    toast = [item for item in patches
             if item.get('type') == 'toast'
             and '未登录行情源' in str(item.get('text') or '')]
    assert toast and 'BINANCE.BTCUSDC' in toast[0].get('detail', '')
    assert 'SSE.601988' in toast[0].get('detail', '')
    desk.close()


def test_open_chart_rejects_unready_crypto_page(monkeypatch):
    """直接搜索币安合约但没登录 → 不建 tab，并让前端关掉刚建的空页 ✓"""
    desk = _desk(monkeypatch)
    desk.sender = desk._sent.append
    page = 'chart:BINANCE.BTCUSDC'
    desk._on_open_chart({'symbol': 'BINANCE.BTCUSDC', 'page': page})
    assert 'BINANCE.BTCUSDC' not in desk.tabs
    patches = _patches(desk)
    toast = [item for item in patches if item.get('type') == 'toast']
    assert toast and '加密货币行情未登录' in toast[0].get('text', '')
    close = [item for item in patches if item.get('type') == 'close_tab']
    assert close and close[0].get('page') == page
    desk.close()


def test_flush_auto_crypto_keeps_pending_crypto_tab(monkeypatch):
    """勾了自动登录 → 启动恢复可以先保留加密 tab，连上后补数据 ✓"""
    desk = _desk(monkeypatch)
    desk.offline = False
    monkeypatch.setattr(prefs, 'settings', lambda: {'restore_session': True})
    monkeypatch.setattr(prefs, 'login', lambda: {'crypto': {
        'exchanges': 'binance', 'markets': 'SPOT',
        'auto_login': True}})
    monkeypatch.setattr(prefs, 'session', lambda: {
        'tabs': [{'symbol': 'BINANCE.BTCUSDC', 'cycle': 60}],
        'at': '2026-12-11 10:00:00'})
    monkeypatch.setattr(prefs, 'watch', lambda: {'groups': []})
    monkeypatch.setattr(desk, '_login_saved', lambda *args: None)
    desk.sender = desk._sent.append
    desk._booted = False
    desk.flush()
    assert desk._connect_pending and desk._connect_pending[0] == 'crypto'
    patches = _patches(desk)
    session = [item for item in patches if item.get('type') == 'session']
    assert session and [item['symbol'] for item in session[0]['tabs']] == [
        'BINANCE.BTCUSDC']
    desk.close()


def test_flush_respects_restore_off(monkeypatch):
    desk = _desk(monkeypatch)
    monkeypatch.setattr(prefs, 'settings',
                        lambda: {'restore_session': False})
    monkeypatch.setattr(prefs, 'session', lambda: {
        'tabs': [{'symbol': 'SHFE.rb2610', 'cycle': 60}], 'at': ''})
    monkeypatch.setattr(prefs, 'watch', lambda: {'groups': []})
    desk.sender = desk._sent.append
    desk._booted = False
    desk.flush()
    patches = _patches(desk)
    assert not any(item.get('type') == 'session' for item in patches)
    desk.close()
