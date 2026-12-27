"""功能包检测（`minibt.packs`）：缺 stats / rl 时给用户一句**能照做**的话 ✓

精简安装（壳只下核心包）时点「统计报告」→ 以前抛
`ModuleNotFoundError: No module named 'quantstats'`（用户看不懂 ✗）；
现在抛 `MissingPackError`：「统计报告」需要**统计包**（约 110 MB）→ 用 MiniBt
安装器勾选它；desk 会把它变成一条 toast ✓
"""
from __future__ import annotations

import json
import pathlib

import pytest

from minibt import packs

REPO = pathlib.Path(__file__).resolve().parents[1]


def _fake_has(present):
    """造一个"只有这些模块在"的检测器 ✓"""
    present = set(present)
    return lambda module: module in present


def test_pack_of_mapping():
    assert packs.pack_of('quantstats') == 'stats'
    assert packs.pack_of('sklearn') == 'stats'
    assert packs.pack_of('sklearn.preprocessing') == 'stats'
    assert packs.pack_of('torch') == 'rl'
    assert packs.pack_of('gymnasium') == 'rl'
    assert packs.pack_of('numpy') == ''          # 核心 → 空
    assert packs.pack_of('') == ''


def test_available_all_present(monkeypatch):
    monkeypatch.setattr(packs, '_has', lambda module: True)
    assert packs.available() == {'core': True, 'stats': True,
                                 'rl': True, 'terminal': True}
    assert packs.missing_packs() == []


def test_available_detects_missing_stats(monkeypatch):
    have = {m for p in packs.PACKS.values() for m in p.modules
            if m != 'quantstats'}
    monkeypatch.setattr(packs, '_has', _fake_has(have))
    monkeypatch.setattr(packs, '_CACHE', {})
    state = packs.available()
    assert state['stats'] is False and state['core'] is True
    assert 'quantstats' in packs.missing('stats')
    assert 'stats' in packs.missing_packs()


def test_require_raises_actionable_error(monkeypatch):
    monkeypatch.setattr(packs, '_has', _fake_has(set()))
    with pytest.raises(packs.MissingPackError) as info:
        packs.require('quantstats', feature='统计报告')
    error = info.value
    assert error.pack == 'stats'
    assert error.feature == '统计报告'
    text = str(error)
    assert '统计报告' in text and '统计包' in text
    assert '110 MB' in text                    # 体积（用户要知道多大 ✓）
    assert 'MiniBt 安装器' in text and 'pip install' in text
    assert 'Modules' not in text                # 不是 Python 报错的味道
    assert error.toast().startswith('「统计报告」需要统计包')


def test_require_passes_when_present(monkeypatch):
    monkeypatch.setattr(packs, '_has', lambda module: True)
    packs.require('quantstats', 'plotly', feature='统计报告')   # 不抛 ✓


def test_require_rl_pack(monkeypatch):
    monkeypatch.setattr(packs, '_has', _fake_has({'numpy'}))
    with pytest.raises(packs.MissingPackError) as info:
        packs.require('torch', feature='强化学习')
    assert info.value.pack == 'rl'
    assert '强化学习包' in str(info.value)


def test_hint_text(monkeypatch):
    text = packs.hint('stats', feature='因子分析')
    assert '「因子分析」' in text and '统计包' in text
    assert '安装器' in text
    assert packs.hint('nope').startswith('缺少依赖包')


def test_status_shape(monkeypatch):
    monkeypatch.setattr(packs, '_has', lambda module: True)
    data = packs.status()
    assert set(data) == {'available', 'missing', 'packs'}
    assert set(data['packs']) == {'core', 'stats', 'rl', 'terminal'}
    assert data['packs']['stats']['downloadMB'] == 110
    assert 'quantstats' in packs.PACKS['stats'].modules


def test_refresh_clears_cache(monkeypatch):
    monkeypatch.setattr(packs, '_CACHE', {'quantstats': True})
    packs.refresh()
    assert packs._CACHE == {}


def test_error_to_dict():
    error = packs.MissingPackError('stats', feature='统计报告',
                                   modules=('quantstats',))
    data = error.to_dict()
    assert data['pack'] == 'stats' and data['downloadMB'] == 110
    assert data['modules'] == ['quantstats']
    assert 'quantstats' in data['pip']


# ------------------------------------------------------------------ desk 集成
def test_desk_turns_missing_pack_into_toast(monkeypatch):
    """desk 的命令处理里缺包 → **一条 toast**（不是 traceback ✓）"""
    from minibt.desk import protocol
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True

    def boom(_payload):
        raise packs.MissingPackError('stats', feature='统计报告',
                                     modules=('quantstats',))

    desk.commands = lambda: {'boom': boom}          # 只注册这一条命令 ✓
    desk.handle(protocol.encode_command({'cmd': 'boom', 'payload': {}}))

    patches = []
    for script in desk.sent:
        if script.startswith('window.__desk.applyPatch('):
            patches.append(json.loads(script[len('window.__desk.applyPatch('):-2]))
    toast = [item for item in patches if item.get('type') == 'toast']
    assert toast, '缺包必须弹 toast'
    assert '统计包' in toast[-1]['text']
    assert '安装器' in toast[-1]['text']


def test_desk_status_reports_packs():
    from minibt.desk import tools
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    data = json.loads(tools.call('desk_status', {}, desk=desk))
    assert data['ok'] is True
    assert 'packs' in data and 'available' in data['packs']


# ------------------------------------------------------------------ 源码守卫
@pytest.mark.parametrize('relative,feature', [
    ('minibt/strategy/base.py', '统计报告'),
    ('minibt/strategy/factors_plot.py', '因子分析'),
    ('minibt/bt.py', '参数优化'),
    ('minibt/strategy/strategy.py', '强化学习'),
    ('minibt/indicators/core.py', '机器学习指标'),
])
def test_user_facing_features_guard_against_missing_pack(relative, feature):
    text = (REPO / relative).read_text(encoding='utf-8')
    assert '_require(' in text, f'{relative} 没有用 packs.require'
    assert feature in text, f'{relative} 的提示里没有「{feature}」'
