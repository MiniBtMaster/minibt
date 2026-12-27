# coding: utf-8
"""财经日历：刷新支持**从指定日期起**（`start`）✓

2026-12-26 修的问题：`_on_info_calendar` 以前一律
`refresh_calendar(days=max(days, 2))` —— **永远从今天起抓** →
用户查「下周三」或某个历史日期时，那一格缓存永远空 ✗
（实测：`start='2026-12-30'` 现在 2.8s 抓到当天 110 条）
"""
from __future__ import annotations

import datetime as dt
import time

import pytest

from minibt.desk import commands_info as cmds
from minibt.desk import info as info_pkg
from minibt.desk.info import cache, providers, service, sources


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(cache, 'DB_FILE', str(tmp_path / 'info.db'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    yield


def _frame(rows):
    class _F:
        def __len__(self):
            return len(rows)

        def to_dict(self, kind='records'):
            return list(rows)
    return _F()


# ------------------------------------------------------------------ sources
def test_calendar_start_helper():
    assert sources._calendar_start('') == dt.date.today()      # noqa: DTZ011
    assert sources._calendar_start('乱写') == dt.date.today()   # noqa: DTZ011
    assert sources._calendar_start('2026-12-30') == dt.date(2026, 12, 30)
    assert sources._calendar_start('2026-12-30 09:00') \
        == dt.date(2026, 12, 30)


def test_akshare_calendar_source_uses_start_day(monkeypatch):
    asked: list[str] = []

    def fake_call(api, *args, **kwargs):
        asked.append(str(kwargs.get('date') or ''))
        return _frame([{'事件': '初请失业金', '时间': '20:30', '地区': '美国',
                        '公布': '', '预期': '1', '前值': '0',
                        '重要性': 'high'}])

    monkeypatch.setattr(providers, '_call', fake_call)
    source = sources.get_source('ws')
    items = source.fetch_calendar(days=1, start='2026-12-30')
    assert asked == ['20261230']                     # ★ 抓的是那一天 ✓
    assert items and items[0]['day'] == '2026-12-30'
    # 不传 start → 还是从今天（行为不变 ✓）
    asked.clear()
    source.fetch_calendar(days=1)
    assert asked == [dt.date.today().strftime('%Y%m%d')]  # noqa: DTZ011


def test_fetch_calendar_events_forwards_start(monkeypatch):
    seen: list[dict] = []

    def fake_invoke(source, method, **kwargs):
        seen.append(dict(kwargs))
        return [], ''

    monkeypatch.setattr(sources, '_invoke', fake_invoke)
    sources.fetch_calendar_events(2, start='2026-12-30')
    assert seen and all(row.get('start') == '2026-12-30' for row in seen)
    seen.clear()
    sources.fetch_calendar_events(2)
    assert seen and all('start' not in row for row in seen)


# ------------------------------------------------------------------ service
def test_refresh_calendar_passes_start(monkeypatch):
    calls: list[tuple] = []

    def fake_fetch(*args):
        calls.append(args)
        return [{'id': 'c1', 'day': args[1], 'time': '20:30',
                 'region': '美国', 'event': '初请', 'actual': '',
                 'forecast': '1', 'previous': '0', 'importance': 2}]

    monkeypatch.setattr(providers, 'fetch_calendar', fake_fetch)
    done = {}
    service.refresh_calendar(days=1, start='2026-12-30',
                             on_done=lambda p: done.setdefault('p', p))
    for _ in range(500):
        if done:
            break
        time.sleep(0.01)
    assert calls == [(1, '2026-12-30')]            # ★ 起点传下去了 ✓
    assert done['p']['result']['start'] == '2026-12-30'
    rows = cache.load_calendar(['2026-12-30'])
    assert rows and rows[0]['event'] == '初请'
    # 那天记得是「刚抓过」→ 不算 stale ✓
    data = service.calendar(day='2026-12-30')
    assert data['count'] == 1 and data['stale'] is False
    # 今天没抓 → 还是不新鲜（不会把别的日期当已抓 ✓）
    assert service.calendar(day='2026-12-29')['stale'] is True


def test_refresh_calendar_without_start_unchanged(monkeypatch):
    calls: list[tuple] = []
    monkeypatch.setattr(providers, 'fetch_calendar',
                        lambda *args: calls.append(args) or [])
    service.refresh_calendar(days=2)
    assert calls == [(2,)]                          # 老行为：只传 days ✓


# ------------------------------------------------------------------ 命令
class _Stub:
    def __init__(self):
        self.sent: list[dict] = []
        self.logs: list[tuple] = []

    def push(self, payload) -> None:
        self.sent.append(dict(payload))

    def push_log(self, text, level='info') -> None:
        self.logs.append((level, str(text)))


def test_info_calendar_command_forwards_day_as_start(monkeypatch):
    calls: list[dict] = []

    def fake_calendar(**kwargs):
        return {'ok': True, 'items': [], 'day': kwargs.get('day') or '',
                'stale': True, 'count': 0}

    def fake_refresh(**kwargs):
        calls.append(dict(kwargs))
        return True

    monkeypatch.setattr(info_pkg, 'calendar', fake_calendar)
    monkeypatch.setattr(info_pkg, 'refresh_calendar', fake_refresh)
    monkeypatch.setattr(info_pkg, 'sources_status', lambda: {'items': []})
    stub = _Stub()
    cmds.InfoCommands._on_info_calendar(stub, {'day': '2026-12-30'})
    assert calls and calls[0]['start'] == '2026-12-30'
    assert calls[0]['days'] == 1                    # 只看那一天 ✓
    assert any(row.get('type') == 'info_calendar' for row in stub.sent)


def test_info_calendar_command_default_start_is_none(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(info_pkg, 'calendar',
                        lambda **kwargs: {'ok': True, 'items': [],
                                          'stale': False, 'count': 0})
    monkeypatch.setattr(info_pkg, 'refresh_calendar',
                        lambda **kwargs: calls.append(dict(kwargs)) or True)
    stub = _Stub()
    cmds.InfoCommands._on_info_calendar(stub, {'days': 3})
    # 没指定日期 → 不传 start（= 今天，行为不变）✓
    assert calls == []
