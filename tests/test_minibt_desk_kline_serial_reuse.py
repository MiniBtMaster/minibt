# -*- coding: utf-8 -*-
"""K 线订阅按**固定档位**复用（用户 2026-12-23：9 格图一个都没加载出 K 线）

天勤 `get_kline_serial(symbol, duration, data_length)` 的订阅键里**带长度**：

    request = (tuple(symbol), duration_seconds, data_length, adj_type)
    serial = self._requests["klines"].get(request)
    pack = {..., "chart_id": uuid} if serial is None else {}

→ 长度换一个数就新建一条序列 + 一个新的 `chart_id`。桌面上「数据长度」设置、
「向左加载历史」（`loaded_len` 一直在涨）每变一次就再建一条 →
9 格布局就变成几十条订阅，很快耗光，后面全是占位行 ✗

修法：`data_length` **向上取整到固定档位**（200/500/1000/2000/4000/8000/10000），
一个 (合约, 周期) 只占一条序列；返回给调用方的还是他要的根数（`tail`）✓
"""
import pandas as pd
import pytest

from minibt.desk import feeds


class _Api:
    """假 api：只记下 `get_kline_serial` 的参数，返回占位表 ✓"""

    def __init__(self):
        self.calls: list[tuple] = []

    def get_kline_serial(self, symbol, duration, data_length=200,
                         adj_type=None):
        self.calls.append((symbol, duration, data_length))
        rows = int(data_length)
        return pd.DataFrame({
            'datetime': [1_700_000_000_000_000_000] * rows,
            'open': [float('nan')] * rows,
            'high': [float('nan')] * rows,
            'low': [float('nan')] * rows,
            'close': [float('nan')] * rows,
            'volume': [0.0] * rows,
        })


@pytest.fixture
def feed():
    api = _Api()
    item = feeds.FuturesFeed(api=api, name='futures')
    item.valid_symbol = lambda symbol: True          # 不查合约字典 ✓
    item.api = api
    return item


def test_serial_length_buckets():
    assert feeds.BaseFeed.serial_length(0) == 200
    assert feeds.BaseFeed.serial_length(50) == 200
    assert feeds.BaseFeed.serial_length(210) == 500
    assert feeds.BaseFeed.serial_length(500) == 500
    assert feeds.BaseFeed.serial_length(501) == 1000
    assert feeds.BaseFeed.serial_length(3000) == 4000
    assert feeds.BaseFeed.serial_length(999999) == 10000


def test_same_bucket_reuses_one_subscription(feed):
    feed.klines('DCE.i2701', 60, 210)
    feed.klines('DCE.i2701', 60, 480)
    feed.klines('DCE.i2701', 60, 500)
    lengths = [call[2] for call in feed.api.calls]
    assert lengths == [500, 500, 500], lengths
    # 天勤的订阅键只认 (symbol, duration, data_length) → 三次都命中同一条 ✓
    assert len({(call[0], call[1], call[2]) for call in feed.api.calls}) == 1


def test_different_loaded_len_does_not_create_new_serial(feed):
    """「向左加载历史」→ loaded_len 涨 → 以前每次都新建一条序列 ✗"""
    for length in (800, 899, 1000, 1000):
        feed.klines('DCE.i2701', 60, length)
    lengths = {call[2] for call in feed.api.calls}
    assert lengths == {1000}, lengths


def test_returns_requested_length(feed):
    frame = feed.klines('DCE.i2701', 60, 210)
    assert len(frame) == 210, '调用方拿到的根数要还是他要的 ✓'
    frame = feed.klines('DCE.i2701', 60, 1200)
    assert len(frame) == 1200


def test_raw_map_keyed_by_bucket(feed):
    feed.klines('DCE.i2701', 60, 210)
    feed.klines('DCE.i2701', 60, 3000)
    keys = sorted(key[2] for key in feed._kline_raw)
    assert keys == [500, 4000], keys


def test_short_series_not_padded(feed):
    """档位比要的短（要 8000 但只下到 200 根）→ 原样返回，不补行 ✓"""
    feed.api.calls.clear()
    frame = feed.klines('DCE.i2701', 60, 8000)
    assert feed.api.calls[-1][2] == 8000
    assert len(frame) == 8000
