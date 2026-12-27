# coding: utf-8
"""数据质量 / 来源标识：合成样例 / 缺口 / 延迟 / 恢复 / 状态载荷 ✓"""
from __future__ import annotations

import time

import pandas as pd

from minibt.desk.data_quality import (
    describe_quality, detect_gaps, is_synthetic_symbol, quality_for,
)


def _frame(times, cycle=60, close=100.0):
    return pd.DataFrame({
        'datetime': [int(t * 1e9) for t in times],
        'duration': [cycle] * len(times),
        'open': [close] * len(times), 'high': [close + 1] * len(times),
        'low': [close - 1] * len(times), 'close': [close] * len(times),
        'volume': [10] * len(times),
    })


def test_synthetic_sample_and_labels():
    assert is_synthetic_symbol('sample_btc_daily')
    assert is_synthetic_symbol('sample_spy_daily.csv')
    assert not is_synthetic_symbol('DCE.pp2701')
    q = quality_for('sample_btc_daily', frame=_frame([1000, 1060, 1120]),
                    local=True, source='local')
    assert q['kind'] == 'synthetic' and q['label'] == '合成样例'
    assert q['synthetic'] is True
    assert '合成演示数据' in q['note']
    assert q['bars'] == 3 and q['last_bar_time']
    assert '合成样例' in describe_quality(q)


def test_gap_detection_and_incomplete_state():
    gaps = detect_gaps([1000, 1060, 1120, 1360], cycle_seconds=60)
    assert gaps['gap_count'] == 1
    assert gaps['missing_bars'] == 3
    assert gaps['gaps'][0]['seconds'] == 240
    q = quality_for('LOCAL.csv', frame=_frame([1000, 1060, 1120, 1360]),
                    local=True, source='local')
    assert q['kind'] == 'local'
    assert q['gap_count'] == 1 and q['complete'] is False
    assert '缺口' in q['note']
    # 正常连续数据完整
    ok = quality_for('LOCAL.csv', frame=_frame([1000, 1060, 1120]),
                     local=True, source='local')
    assert ok['gap_count'] == 0 and ok['complete'] is True


def test_delayed_and_recovery_clears_quality_warning():
    times = [1000, 1060, 1120]
    delayed = quality_for('DCE.pp2701', info={'cycle': 60, '_market_stale': True},
                          frame=_frame(times), feed=type('F', (), {'kind': 'futures'})(),
                          delayed=True, now=1600)
    assert delayed['kind'] == 'delayed' and delayed['label'] == '延迟行情'
    assert delayed['stale'] is True
    assert '延迟' in delayed['note']
    # 恢复后（live + 清掉延迟标记）质量恢复实时行情
    live = quality_for('DCE.pp2701', info={'cycle': 60},
                       frame=_frame(times), feed=type('F', (), {'kind': 'futures'})(),
                       delayed=False, now=1600)
    assert live['kind'] == 'realtime' and live['label'] == '实时行情'
    assert live['delayed'] is False and live['stale'] is False


def test_market_status_includes_data_quality_and_clears_on_recovery():
    from minibt.desk.app import Desk

    class Feed:
        kind = 'futures'
        api = object()

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    desk.feeds = [Feed()]
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk._looks_like_session = lambda *a, **k: True
    now = time.time()
    info = {'cycle': 60, '_last_frame': ('DCE.pp2701', 60, _frame([now - 120, now - 60, now]))}
    live = desk.market_status_for('DCE.pp2701', info)
    assert live['data_quality']['kind'] == 'realtime'
    assert live['data_quality']['bars'] == 3
    assert live['data_quality']['source'] == 'futures'
    desk._maybe_push_market_status('DCE.pp2701', info)
    assert desk.pushed[-1]['data_quality']['kind'] == 'realtime'

    stale_info = dict(info, _market_stale=True, _market_stale_idle=120.0,
                      _kline_at=time.monotonic())
    delayed = desk.market_status_for('DCE.pp2701', stale_info)
    assert delayed['status'] == 'delayed'
    assert delayed['data_quality']['kind'] == 'delayed'
    desk._maybe_push_market_status('DCE.pp2701', stale_info)
    assert desk.pushed[-1]['status'] == 'delayed'
    assert desk.pushed[-1]['data_quality']['kind'] == 'delayed'

    # 恢复 live → 数据质量同步恢复实时行情（清除延迟提示）
    recovered = desk.market_status_for('DCE.pp2701', stale_info)
    assert recovered['status'] == 'delayed'
    live_again = desk.market_status_for('DCE.pp2701', dict(info))
    assert live_again['data_quality']['kind'] == 'realtime'
    # shutdown 状态（closed）即使 info 残留 stale 也不标记延迟
    desk._looks_like_session = lambda *a, **k: False
    closed = desk.market_status_for('DCE.pp2701', stale_info)
    assert closed['status'] == 'closed'
    assert closed['data_quality']['kind'] != 'delayed'


def test_local_live_status_and_patch_carry_quality(monkeypatch):
    from minibt.desk.app import Desk

    # 只验证本地化 quality_for 对 sample / 普通 CSV 的区分即可（不拉起真实 store）
    sample = quality_for('sample_btc_daily', frame=_frame([1000, 1060]),
                         local=True, source='local')
    csv = quality_for('my_data', frame=_frame([1000, 1060]),
                      local=True, source='local')
    assert sample['kind'] == 'synthetic'
    assert csv['kind'] == 'local'
    static = quality_for('DCE.pp2701', info={'history_only': True},
                         frame=_frame([1000, 1060]), source='futures',
                         feed=type('F', (), {'kind': 'futures'})())
    assert static['kind'] == 'history' and static['label'] == '历史数据'


def test_strategy_result_carries_data_quality(tmp_path):
    import time as _time
    from minibt.desk.strategy_lab import StrategyLab

    class _Desk:
        def __init__(self):
            self.patches = []

        def push(self, patch):
            self.patches.append(patch)

    source = tmp_path / 'sample_strategy.py'
    source.write_text(
        'from minibt import *\n\n'
        'class SampleQ(Strategy):\n'
        '    def __init__(self):\n'
        '        self.d = self.get_kline(LocalDatas.sample_btc_daily, height=200)\n'
        '    def next(self):\n'
        '        pass\n', encoding='utf-8')
    desk = _Desk()
    lab = StrategyLab(desk, 'test-quality')
    lab.start({'file': str(source), 'mode': 'backtest'})
    deadline = _time.time() + 60
    while _time.time() < deadline and lab.status in ('idle', 'running'):
        _time.sleep(0.15)
    assert lab.status == 'ready', lab.error
    result = next(p for p in desk.patches if p['type'] == 'strategy_result')
    assert result['data_quality'], result.get('data_qualities')
    assert result['contracts'][0]['data_quality']['kind'] == 'synthetic'
    assert result['data_quality']['synthetic'] is True
    assert '合成演示数据' in result['data_quality']['note']
