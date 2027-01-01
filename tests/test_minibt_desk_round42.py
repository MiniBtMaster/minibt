"""第 42 轮：股票快照缓存后台刷新 / 叠加后台结果按页失效 ✓"""
from __future__ import annotations

import time

import pytest

pd = pytest.importorskip('pandas')


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, personal, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE', str(tmp_path / 'cfg.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_stock_quotes_use_cache_and_refresh_in_background():
    from minibt.desk.feeds import StockFeed

    class Ctx:
        def __init__(self):
            self.calls = 0
            self.price = 10.5
            self.delay = 0.0

        def get_market_snapshot(self, codes):
            self.calls += 1
            if self.delay:
                time.sleep(self.delay)
            rows = [{
                'code': code, 'name': '浦发银行', 'last_price': self.price,
                'prev_close_price': 10.0, 'bid_price': 10.49,
                'ask_price': 10.51, 'bid_vol': 100, 'ask_vol': 200,
                'volume': 1000, 'open_price': 10.1, 'high_price': 10.6,
                'low_price': 9.9, 'price_spread': 0.01,
                'update_time': '2026-10-18 09:31:00',
            } for code in codes]
            return 0, pd.DataFrame(rows)

    class Api:
        _RET_OK = 0

        def __init__(self):
            self._ctx = Ctx()

    api = Api()
    feed = StockFeed(api, 'stocks')
    feed.remember({'SSE.600000': '浦发银行'})
    first = feed.quotes(['SSE.600000'])
    assert first and first[0]['last'] == 10.5
    assert api._ctx.calls == 1

    # 缓存仍新鲜 → 不再请求
    assert feed.quotes(['SSE.600000'])[0]['last'] == 10.5
    assert api._ctx.calls == 1

    # 缓存过期 + 新价格：主线程立刻返回旧缓存，后台刷新后再读新价 ✓
    api._ctx.price = 11.2
    api._ctx.delay = 0.15
    symbol = 'SSE.600000'
    old_quote = feed._stock_quote_cache[symbol][1]
    feed._stock_quote_cache[symbol] = (0.0, old_quote)
    started = time.monotonic()
    cached = feed.quotes([symbol])
    assert time.monotonic() - started < 0.08
    assert cached and cached[0]['last'] == 10.5
    deadline = time.monotonic() + 3.0
    latest = cached
    while time.monotonic() < deadline:
        latest = feed.quotes([symbol])
        if latest and latest[0]['last'] == 11.2:
            break
        time.sleep(0.02)
    assert api._ctx.calls >= 2
    assert latest and latest[0]['last'] == 11.2


def test_removed_overlay_job_result_is_discarded(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    page = 'local:1'
    key = 'k'
    desk._local_overlays = {page: [{
        'key': key, 'name': 'Ov', 'class': 'Ov', 'path': '/tmp/ov.py',
        'items': [], 'groups': {}, 'symbol': 'l2609_60', 'page': page,
    }]}
    job_key = f'local:{page}:/tmp/ov.py|Ov'
    desk._overlay_jobs = {job_key: 1}
    assert desk._remove_local_overlay(key, page) is True
    assert page not in (desk._local_overlays or {})
    # 后台在删除后才返回：job token 已失效 → 不能把叠加重新加回来 ✓
    desk._overlay_results.append({
        'kind': 'local', 'job_key': job_key, 'job': 1, 'page': page,
        'symbol': 'l2609_60', 'cell': 0, 'path': '/tmp/ov.py',
        'cls': object, 'class_name': 'Ov', 'result': {
            'ok': True, 'items': [{'key': 'x'}],
            'groups': {'l2609_60': [{'key': 'x'}]},
        },
    })
    desk._drain_overlay_results()
    assert page not in (desk._local_overlays or {})
    desk.close()
