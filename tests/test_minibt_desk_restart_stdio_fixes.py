# -*- coding: utf-8 -*-
"""重启恢复：stdout 不再被脚本关掉 / 占位 K 线不误判断线 / 指标策略等待数据 ✓

用户 2026-12-28 实测：重启后 TqApi 重连报
``天勤登录失败：I/O operation on closed file.``，右侧栏 failed 而首页显示
已连接；同时上次的指标和策略像没恢复。根因与回归见下：

1. `personal.scan()` 会 import 教程目录里的全部脚本；`tutorials/basic/
   signal_stop.py` 顶层把 `sys.stdout` 重绑成 `io.TextIOWrapper(sys.stdout.buffer)`
   → 旧 wrapper 被回收时关闭共享 buffer → 之后所有 print（TqApi 通知 / 重连）
   都抛 `ValueError: I/O operation on closed file`。现在导入用户脚本期间有
   非拥有型 stdio 代理 + 目标脚本改在本脚本直接运行时才改流 ✓。
2. 启动恢复个人指标时不再同步 `scan()` 全部脚本；`entry_for_key()` 只导入
   目标文件 ✓。
3. TqSdk 首载历史是占位表（datetime=0 / NaN），以前 4 秒就标「行情无数据」
   并把整个行情源写成 failed（首页仍按 feed.available() 显示已连接）；现在
   有 15 秒宽限，且行情源本身可用时只标记这一页，不污染全局行情源状态 ✓。
4. 占位阶段加指标 / 策略先登记等待，数据到了自动补推，不再用空 frame
   推空线或把策略判失败 ✓。
"""
from __future__ import annotations

import io
import os
import sys
import time

import numpy as np
import pandas as pd
import pytest

from minibt.desk.app import Desk


def _placeholder_frame(n: int = 100) -> pd.DataFrame:
    stamps = pd.Series(np.zeros(n, dtype='int64')).astype('datetime64[ns]')
    return pd.DataFrame({
        'datetime': stamps, 'open': np.nan, 'high': np.nan, 'low': np.nan,
        'close': np.nan, 'volume': np.nan, 'open_interest': np.nan,
    })


def _valid_frame(n: int = 100) -> pd.DataFrame:
    end = pd.Timestamp.now(tz='Asia/Shanghai').floor('min')
    idx = pd.date_range(end=end, periods=n, freq='1min',
                        tz='Asia/Shanghai')
    base = 100.0 + np.arange(n) * 0.1
    return pd.DataFrame({
        'datetime': idx, 'open': base, 'high': base + 1.0,
        'low': base - 1.0, 'close': base + 0.5,
        'volume': np.full(n, 10.0), 'open_interest': np.ones(n),
    })


def _bars(frame: pd.DataFrame) -> list[dict]:
    return [{
        'time': int(pd.Timestamp(row.datetime).timestamp()),
        'open': float(row.open), 'high': float(row.high),
        'low': float(row.low), 'close': float(row.close),
        'volume': float(row.volume),
    } for row in frame.itertuples(index=False)]


class _FakeFeed:
    kind = 'futures'
    source_id = 'tqsdk'
    channel = 'futures'
    label = '期货（天勤）'
    api = None
    supports_trade = True
    time_shift_hours = 8

    def __init__(self, available: bool = True, frame=None):
        self._available = available
        self.frame = frame if frame is not None else _placeholder_frame()
        self.update_version = 1

    def available(self) -> bool:
        return self._available

    def klines(self, symbol, cycle, length):
        return self.frame

    def symbol_version(self, symbol):
        return self.update_version

    def spec(self, symbol):
        return None

    def contracts(self, ins_class, exchange):
        return ['DCE.pp2701']

    def contracts_local(self, ins_class, exchange):
        return ['DCE.pp2701']

    def name_of(self, symbol):
        return 'PP2701'

    def pump_update(self, span=0.05):
        return False

    def close(self):
        pass


def _desk(feed: _FakeFeed):
    desk = Desk(offline=False, log_to_stdout=False)
    desk.log_to_ui = False
    desk.offline = False
    desk.no_service = False
    desk.feeds = [feed]
    desk.futures = feed
    pushed: list = []
    logs: list = []
    desk.push = lambda patch: pushed.append(patch)
    desk.push_log = lambda text, level='info': logs.append((level, str(text)))
    desk.pushed = pushed
    desk.logs = logs
    return desk


def test_import_script_rebinding_stdout_keeps_host_stream_open(tmp_path,
                                                                monkeypatch):
    """脚本顶层重绑 sys.stdout（TextIOWrapper(sys.stdout.buffer)）不能把
    宿主进程的 stdout 关闭 ✓"""
    from minibt.desk import personal

    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'desk_personal.json'))
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    folder = tmp_path / 'inds'
    folder.mkdir()
    script = folder / 'rebinds.py'
    script.write_text(
        '# -*- coding: utf-8 -*-\n'
        'import io, sys\n'
        'if hasattr(sys.stdout, "buffer"):\n'
        '    sys.stdout = io.TextIOWrapper(\n'
        '        sys.stdout.buffer, encoding="utf-8", errors="replace")\n'
        'def Sample(df):\n'
        '    return df["close"]\n',
        encoding='utf-8')
    personal.add_directory(str(folder), kind='indicator')
    before = sys.stdout
    try:
        module = personal._import_file(str(script))
        assert module is not None
        assert sys.stdout is before, '导入用户脚本后 sys.stdout 被换掉了'
        assert not getattr(sys.stdout, 'closed', False)
        print('host stdout still usable')
    finally:
        personal.remove_directory(str(folder))


def test_entry_for_key_only_imports_target_script(tmp_path, monkeypatch):
    """按 key 找个人脚本只导入目标文件，不触发同目录其它脚本的顶层代码 ✓"""
    from minibt.desk import personal

    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'desk_personal.json'))
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    personal._SCAN_CACHE.clear()
    folder = tmp_path / 'inds'
    folder.mkdir()
    marker = tmp_path / 'other_imported.txt'
    (folder / 'target.py').write_text(
        'def Target(df):\n    return df["close"]\n', encoding='utf-8')
    (folder / 'other.py').write_text(
        'from pathlib import Path\n'
        f'Path({str(marker)!r}).write_text("imported", encoding="utf-8")\n',
        encoding='utf-8')
    personal.add_directory(str(folder), kind='indicator')
    try:
        entry = personal.entry_for_key('pi:inds/Target', 'indicator')
        assert entry and entry['path'].endswith('target.py')
        assert not marker.exists(), '定位单个 key 时不应 import 其它脚本'
    finally:
        personal.remove_directory(str(folder))


def test_placeholder_kline_grace_does_not_poison_feed_health(monkeypatch):
    """占位 K 线宽限期（15s）内不断连；超时但行情源可用时不写坏全局状态 ✓"""
    from minibt.desk import commands_chart as cc

    feed = _FakeFeed(available=True, frame=_placeholder_frame())
    desk = _desk(feed)
    clock = {'t': 1000.0}
    monkeypatch.setattr(cc.time, 'monotonic', lambda: clock['t'])
    try:
        desk.tabs['DCE.pp2701'] = {
            'feed': feed, 'cycle': 60,
            'layout': {'symbols': ['DCE.pp2701'], 'cells': [
                {'symbol': 'DCE.pp2701', 'indicators': []}]},
        }
        info = desk.tabs['DCE.pp2701']
        desk._refresh_tabs()
        clock['t'] = 1010.0           # 10s 仍 < 15s 宽限
        desk._refresh_tabs()
        assert not info.get('_market_disconnected')
        clock['t'] = 1020.0           # 超过 15s → 这一页标记断开
        desk._refresh_tabs()
        assert info.get('_market_disconnected') is True
        # 行情源本身可用 → 右侧栏全局状态不应变成 failed（首页仍是已连接）
        assert desk._feed_health.get('futures') is None
        status = [p for p in desk.pushed
                  if p.get('type') == 'market_status'][-1]
        assert status['status'] == 'failed'
    finally:
        desk.close()


def test_feed_unavailable_does_note_feed_health_failed(monkeypatch):
    """真正行情源不可用时仍记为 failed（保留全局告警）✓"""
    from minibt.desk import commands_chart as cc

    feed = _FakeFeed(available=False, frame=_placeholder_frame())
    desk = _desk(feed)
    clock = {'t': 1000.0}
    monkeypatch.setattr(cc.time, 'monotonic', lambda: clock['t'])
    try:
        desk.tabs['DCE.pp2701'] = {
            'feed': feed, 'cycle': 60,
            'layout': {'symbols': ['DCE.pp2701'], 'cells': [
                {'symbol': 'DCE.pp2701', 'indicators': []}]},
        }
        desk._refresh_tabs()
        assert desk._feed_health['futures']['state'] == 'failed'
    finally:
        desk.close()


def test_indicator_add_defers_on_placeholder_then_renders_when_ready():
    """K 线占位表时加 MACD：先保留配置，不推空补丁；有效 K 线到后自动出线 ✓"""
    feed = _FakeFeed(available=True, frame=_placeholder_frame())
    desk = _desk(feed)
    try:
        desk.tabs['DCE.pp2701'] = {
            'feed': feed, 'cycle': 60,
            'layout': {'symbols': ['DCE.pp2701'], 'cells': [
                {'symbol': 'DCE.pp2701', 'indicators': []}]},
        }
        page = 'chart:DCE.pp2701'
        desk._page_info(page, 'DCE.pp2701')
        info = desk.tabs['DCE.pp2701']
        ok = desk._on_add_indicator({
            'symbol': 'DCE.pp2701', 'key': 'MACD', 'params': {}, 'page': page})
        assert ok is True
        assert [item['key'] for item in info['indicators']] == ['MACD']
        # 占位阶段不推空 indicator（否则前端会把线清掉 / 看起来没恢复）✓
        assert not [p for p in desk.pushed if p.get('type') == 'indicator']
        assert '_ind_cache' not in info

        feed.frame = _valid_frame()
        frame = feed.frame
        bars = _bars(frame)
        desk._refresh_indicators('DCE.pp2701', info, bars, frame,
                                 frame_cycle=60)
        patches = [p for p in desk.pushed if p.get('type') == 'indicator']
        assert patches
        keys = [item['key'] for item in patches[-1]['items']]
        assert 'MACD_DIF' in keys and 'MACD_DEA' in keys
    finally:
        desk.close()


def test_strategy_waits_for_real_kline_and_retries(tmp_path):
    """占位表不算有效 K 线：策略暂不运行，调度自动重试等待历史 ✓"""
    feed = _FakeFeed(available=True, frame=_placeholder_frame())
    desk = _desk(feed)
    try:
        desk.tabs['DCE.pp2701'] = {'feed': feed, 'cycle': 60,
                                    'layout': {'symbols': ['DCE.pp2701'],
                                               'cells': []}}
        assert desk._strategy_frame('DCE.pp2701') is None
        script = tmp_path / 'wait_strategy.py'
        script.write_text(
            'from minibt import Strategy\n'
            'class WaitS(Strategy):\n'
            '    def __init__(self):\n'
            '        pass\n'
            '    def next(self):\n'
            '        pass\n',
            encoding='utf-8')
        desk._strategy_live_context = lambda cls, symbol: (False, None, None)
        desk._on_editor_add_indicator({
            'path': str(script), 'symbol': 'DCE.pp2701',
            'page': 'chart:DCE.pp2701', 'strategy': 'WaitS',
            '_preflight_done': True,
        })
        assert desk._strategy_retries, '占位阶段应登记重试而不是直接失败'
        retry = desk._strategy_retries[-1]
        assert retry['payload']['_retry'] == 1
        assert retry['payload']['page'] == 'chart:DCE.pp2701'
        assert any('等待 K 线历史加载' in text
                   for _level, text in desk.logs)

        feed.frame = _valid_frame()
        assert desk._strategy_frame('DCE.pp2701') is not None
    finally:
        desk.close()
