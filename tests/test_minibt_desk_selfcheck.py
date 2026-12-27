# -*- coding: utf-8 -*-
"""收尾自检：`selfcheck` / `cli.check` / `desk_status.market_sources` ✓"""
from __future__ import annotations

import json

import pytest

from minibt.desk import selfcheck as sc

DEEP_ENV = ('ALPACA_API_KEY', 'ALPACA_API_SECRET', 'APCA_API_KEY_ID',
            'APCA_API_SECRET_KEY', 'DATABENTO_API_KEY',
            'NASDAQ_DATA_LINK_API_KEY', 'SHARADAR_API_KEY',
            'TARDIS_API_KEY', 'FUGLE_API_KEY')


@pytest.fixture(autouse=True)
def _clean_deep_env(monkeypatch):
    for key in DEEP_ENV:
        monkeypatch.delenv(key, raising=False)
    yield


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    from minibt.desk.app import Desk
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    item = Desk(offline=True)
    item.sent = []
    item.sender = item.sent.append
    item._booted = True
    item.log_to_stdout = False
    item.log_to_ui = False
    return item


def test_run_reports_global_deep_calendar_currency(desk):
    report = sc.run(desk, probe=False)
    glob = report['global']
    # 2026-12-25：目录多了 GLOBAL.SOX（费半）→ 64 → 65 ✓
    assert glob['instruments'] == 65 and glob['panel'] == 39
    assert glob['source'] == 'yahoo'
    assert glob['live'] == 'delayed' and glob['publish_delay'] == 'PT30M'
    assert 'available' in glob and 'proxy' in glob
    assert report['deep_sources']['total'] == 5
    assert report['deep_sources']['configured'] == 0
    markets = report['calendar']['markets']
    for key in ('CN', 'HK', 'US', 'JP', 'UK', 'DE', 'FR'):
        assert key in markets, key
    assert report['calendar']['holidays']['JP'] >= 8
    assert report['currency']['currencies'] == 23


def test_text_lines_are_readable(desk):
    lines = sc.text(sc.run(desk, probe=False))
    joined = '\n'.join(lines)
    assert '[全球]' in joined and '[深度源]' in joined
    assert '[日历]' in joined and '[币种]' in joined
    assert '65' in joined


def test_probe_is_skipped_when_offline(monkeypatch, desk):
    def boom(*args, **kwargs):
        raise AssertionError('probe=False 不该联网')

    monkeypatch.setattr(sc, 'probe_global', boom)
    report = sc.run(desk, probe=False)
    assert 'probe' not in report['global']


def test_probe_global_returns_shape(monkeypatch):
    """`probe_global` 即使失败也只回 dict（不抛）✓"""

    class FakeFeed:
        http_timeout = 8.0

        def available(self):
            return True

        def ensure_klines(self, symbol, cycle, length=5, timeout=5.0):
            return None

        def status(self):
            return {'ok': False, 'error': 'HTTP 0 超时'}

        def close(self):
            ...

    out = sc.probe_global(FakeFeed(), timeout=2.0)
    assert out['ok'] is False
    assert out['error'] and 'ms' in out


def test_depth_sources_never_leak_keys(monkeypatch):
    monkeypatch.setenv('DATABENTO_API_KEY', 'SUPER-SECRET-KEY')
    summary = sc.deep_summary()
    assert summary['configured'] == 1
    assert summary['configured_ids'] == ['databento']
    blob = json.dumps(summary, ensure_ascii=False)
    assert 'SUPER-SECRET-KEY' not in blob
    assert 'DATABENTO_API_KEY' in blob          # 只给「变量名」✓


def test_desk_status_has_market_sources(desk):
    from minibt.desk import tools as toolsmod
    data = json.loads(toolsmod.call('desk_status', {}, desk))
    assert data['ok'] is True
    sources = data.get('market_sources')
    assert isinstance(sources, dict)
    assert sources['global']['instruments'] == 65
    assert sources['deep_sources']['total'] == 5
    assert sources['calendar']['markets']
    assert sources['currency']['currencies'] == 23


def test_cli_check_json_has_sources(desk, capsys):
    from minibt.cli import check
    code = check(desk, as_json=True)
    payload = json.loads(capsys.readouterr().out)
    assert code == 2                       # 离线：没合约 → 2（语义没变 ✓）
    sources = payload.get('sources') or {}
    assert sources['global']['instruments'] == 65
    assert sources['deep_sources']['total'] == 5
    # 离线 desk 不探活（不联网 / 不拖慢 --check ✓）
    assert 'probe' not in sources['global']
