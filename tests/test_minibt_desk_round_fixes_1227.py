# -*- coding: utf-8 -*-
"""2026-12-27 小项修复回归（行为测试：固定登录接口 / 预警延后 / 热力图范围等）✓"""
import time
from pathlib import Path


def test_feed_health_snapshot_fixes_five_login_interfaces():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.feeds = []
    desk._feed_health = {}
    rows = desk._feed_health_snapshot()
    assert [row['kind'] for row in rows] == [
        'futures', 'stocks', 'crypto', 'ctp', 'xtp']
    assert all(row['login_entry'] is True for row in rows)
    assert all(row['state'] == 'unavailable' for row in rows)
    assert all(row['available'] is False for row in rows)
    assert [row['label'] for row in rows] == [
        '期货（天勤）', '股票（FutuOpenD）', '加密行情',
        '期货（CTP）', 'XTP 交易']

    class LiveFeed:
        kind = 'futures'

        def available(self):
            return True

    feed = LiveFeed()
    desk.feeds = [feed]
    rows = desk._feed_health_snapshot()
    assert rows[0]['kind'] == 'futures'
    assert rows[0]['state'] == 'live'
    assert rows[0]['available'] is True
    assert rows[0]['login_entry'] is True
    assert len(rows) == 5
    # XTP 只有交易通道（无 feed）：健康记录 live → 右侧行也变 live（刷新）✓
    desk.feeds = []
    desk._feed_health = {'xtp': {'state': 'live', 'reason': '已连接'}}
    rows = desk._feed_health_snapshot()
    xtp = [row for row in rows if row['kind'] == 'xtp'][0]
    assert xtp['state'] == 'live'
    assert xtp['available'] is True
    assert xtp['login_entry'] is True


def test_price_alert_tick_deferred_until_initial_ui_ready():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk._booted = False
    assert desk._alerts_tick_ready() is False
    desk._booted = True
    desk._alerts_defer_until = time.monotonic() + 5.0
    assert desk._alerts_tick_ready() is False
    desk._alerts_defer_until = 0.0
    desk._ui_ready_at = time.monotonic()
    assert desk._alerts_tick_ready() is False
    desk._ui_ready_at = time.monotonic() - 2.0
    assert desk._alerts_tick_ready() is True


def test_screener_heatmap_scope_ignores_quote_filter_and_uses_pool(monkeypatch):
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.filter = {'market': 'futures', 'type': 'CONT_MAIN',
                   'exchange': 'SHFE', 'text': ''}
    desk._heatmap_config = {
        'scope': 'screener',
        'symbols': ['CFFEX.IF2606', 'SSE.600519'],
    }
    rows = [
        {'symbol': 'CFFEX.IF2606', 'name': '沪深300', 'last': 3800},
        {'symbol': 'SSE.600519', 'name': '贵州茅台', 'last': 1500},
        {'symbol': 'SHFE.rb2610', 'name': '螺纹钢', 'last': 3600},
    ]
    out = desk._heatmap_filter_rows(rows)
    assert [row['symbol'] for row in out] == ['CFFEX.IF2606', 'SSE.600519']
    # 普通 all 范围仍按报价页筛选过滤 ✓
    desk._heatmap_config = {'scope': 'all'}
    out_all = desk._heatmap_filter_rows(rows)
    assert [row['symbol'] for row in out_all] == ['SHFE.rb2610']

    # 缺失的筛选结果从全市场池补齐，不依赖报价页当前列表 ✓
    desk._heatmap_config = {'scope': 'screener', 'symbols': ['CFFEX.IF2606']}
    desk._quote_cache = {}
    desk._last_rows = {}
    monkeypatch.setattr(desk, '_screener_merged_rows', lambda: [
        {'symbol': 'CFFEX.IF2606', 'name': '沪深300', 'last': 3800},
    ])
    extra = desk._heatmap_with_scope_extra([], fetch_missing=False)
    assert [row['symbol'] for row in extra] == ['CFFEX.IF2606']



def test_disconnected_chart_pauses_refresh_and_manual_reconnect_clears():
    from minibt.desk.app import Desk
    from minibt.desk.feed_health import FeedHealthManager

    class Feed:
        kind = 'futures'

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    desk._feed_health = {}
    desk.tabs = {'DCE.l2701': {'feed': feed, 'cycle': 60}}
    desk._page_infos = {}
    pushed = []
    logs = []
    desk.push = lambda patch: pushed.append(patch)
    desk.push_log = lambda text, level='info': logs.append((text, level))
    info = desk.tabs['DCE.l2701']
    desk._mark_market_disconnected('DCE.l2701', info, feed,
                                   '行情连接已断开（测试）')
    assert info['_market_disconnected'] is True
    assert info['_market_disconnected_reason'] == '行情连接已断开（测试）'
    status = [row for row in pushed if row.get('type') == 'market_status'][-1]
    assert status['status'] == 'failed'
    assert status['disconnected'] is True
    assert '重连' in status['remedy']
    # 自动重连被关闭（Talyx 式：不再后台反复重试）✓
    assert desk._feed_health['futures']['auto_retry'] is False
    # 再标记一次不重复写日志 / 推送
    count = len(pushed)
    desk._mark_market_disconnected('DCE.l2701', info, feed, 'again')
    assert len(pushed) == count
    # 用户点重连 → 清掉断线暂停标记，允许下一拍重新尝试 ✓
    cleared = desk._clear_market_disconnected_tabs('futures')
    assert cleared >= 1
    assert not info.get('_market_disconnected')
    assert desk._feed_health_snapshot()  # 仍可正常取快照


def test_language_switch_updates_global_default_timezone(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    from minibt.desk.app import Desk

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = Desk.__new__(Desk)
    pushed = []
    desk.push = lambda patch: pushed.append(patch)
    desk.push_log = lambda *a, **k: None
    desk._on_set_setting({'key': 'app_lang', 'value': 'en'})
    values = user_prefs.settings()
    assert values['chart_defaults']['timezone'] == 'UTC'
    desk._on_set_setting({'key': 'app_lang', 'value': 'zh'})
    values = user_prefs.settings()
    assert values['chart_defaults']['timezone'] == 'Asia/Shanghai'
    assert pushed and pushed[-1].get('type') == 'settings'



def test_local_csv_time_kind_numeric_utc_vs_string_wall(tmp_path):
    from minibt.desk.local_data import LocalStore

    folder = tmp_path / 'data'
    folder.mkdir()
    num_csv = folder / 'num_utc.csv'
    num_csv.write_text(
        'datetime,open,high,low,close,volume\n'
        '1795576200000000000,1,2,1,2,10\n', encoding='utf-8')
    str_csv = folder / 'str_wall.csv'
    str_csv.write_text(
        'datetime,open,high,low,close,volume\n'
        '2026-12-17 20:59:00,1,2,1,2,10\n', encoding='utf-8')
    store = LocalStore()
    assert store._header(str(num_csv)).get('time_numeric') is True
    assert store._header(str(str_csv)).get('time_numeric') is False



def test_chart_status_auto_hide_setting_key():
    from minibt.desk import user_prefs

    assert 'chart_status_auto_hide_seconds' in user_prefs.SETTING_KEYS
    assert 'chart_status_auto_hide_seconds' in user_prefs.CHART_CONFIG_KEYS


def test_editor_help_pushes_english_text():
    from minibt.desk.app import Desk
    from minibt.desk.commands_editor import EditorCommands
    from minibt.desk.help_text import EDITOR_HELP_EN

    assert 'Editor Help' in EDITOR_HELP_EN

    class Dummy:
        EDITOR_HELP = Desk.EDITOR_HELP

        def __init__(self):
            self.pushed = []

        def push(self, payload):
            self.pushed.append(payload)

    desk = Dummy()
    EditorCommands._on_editor_help(desk, {})
    assert desk.pushed and desk.pushed[0]['type'] == 'editor_help'
    assert desk.pushed[0]['text'] == Desk.EDITOR_HELP
    assert desk.pushed[0]['text_en'] == EDITOR_HELP_EN

