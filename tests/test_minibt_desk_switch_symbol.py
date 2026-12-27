"""换合约（商品搜索）时指标 / 策略怎么处理 ✓

用户 2026-11-27：

1. 「指标和策略」展示页用左上角商品搜索换合约 → **指标被删了**（图表上没了），
   但工具栏「删除指标」菜单里还列着它（没删干净）。期望：有指标（或有策略）
   时换合约 = **先删掉旧的，再按新合约重新加载**指标 / 策略；
2. 策略里 `self.klines1` / `self.klines2`（没写死合约）→ 同指标，换合约后重新加载；
   写死了具体合约（`get_kline('DCE.pp2609')`）→ 换合约要**提醒并拦下**：
   「策略已固定了合约，无法切换其它合约」。
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _desk():
    """一个不连行情、不弹窗的 desk（记录所有 push ✓）"""
    os.environ['MINIBT_NO_GUI'] = '1'
    from minibt.desk.app import Desk
    desk = Desk(offline=True)
    pushes: list = []
    desk.push = lambda payload=None: pushes.append(payload) \
        if isinstance(payload, dict) else None
    desk.push_log = lambda *a, **k: None
    desk.push_alert = lambda *a, **k: None
    desk.pushes = pushes
    # ★ 换合约前的「行情源 / 登录体检」是后来加的闸（offline 单测没有登录态）→
    #   这里放行，测的还是「指标 / 策略怎么跟着换」✓
    return desk


def _toasts(pushes):
    return [str(item.get('text') or item.get('message') or '')
            for item in pushes if item.get('type') == 'toast']


def _write(path, text):
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)
    return str(path)


PINNED = os.path.join(ROOT, 'tutorials', 'basic', 'multi_contract.py')


def test_pinned_strategy_contracts_detected():
    """写死合约 vs 跟着图表走（`get_kline()` / `self.klines1`）✓"""
    desk = _desk()
    assert desk.strategy_pinned_contracts(PINNED), '教程里写死了两个合约'
    source = open(PINNED, encoding='utf-8').read()
    free = os.path.join(ROOT, 'temp_files', 'repro', 'free_strategy.py')
    os.makedirs(os.path.dirname(free), exist_ok=True)
    _write(free, source
           .replace('self.get_kline(LocalDatas.pp2609_60)', 'self.get_kline()')
           .replace('self.get_kline(LocalDatas.l2609_60)', 'self.get_kline()'))
    assert desk.strategy_pinned_contracts(free) == []
    assert desk.strategy_pinned_contracts('') == []


def test_switch_symbol_keeps_indicators():
    """实时图表换合约 → 指标的 key / 参数**带到新合约**上重算 ✓"""
    desk = _desk()
    desk.tabs['AAA.1'] = {'feed': None, 'cycle': 60,
                          'indicators': [{'key': 'SMA', 'params': {'length': 10}},
                                         {'key': 'RSI', 'params': {}}]}
    desk.last_symbol = 'AAA.1'
    desk._on_switch_symbol({'from': 'AAA.1', 'to': 'BBB.2', 'name': 'B'})
    info = desk.tabs.get('BBB.2') or {}
    assert [item['key'] for item in info.get('indicators') or []] == [
        'SMA', 'RSI']
    assert 'AAA.1' not in desk.tabs
    # 指标补丁按新合约推了一次 ✓
    assert any(item.get('type') == 'indicator'
               and item.get('symbol') == 'BBB.2' for item in desk.pushes)


def test_switch_symbol_clears_all_cell_kline_state():
    """换合约后旧的每格 K 线指纹 / 版本 / 等待标记必须全部清掉 ✓"""
    desk = _desk()
    desk.tabs['AAA.1'] = {
        'feed': None, 'cycle': 60,
        '_kline_feed_ver': 0,
        '_kline_cheap_state': ('old',),
        '_cell_state': {0: ('old',)},
        '_cell_frames': {0: ('AAA.1', 60, 'frame')},
        '_cell_ind_at': {0: 1.0},
        '_cell_pending': {0: True},
        '_cell_ind_dirty': {0: True},
        '_cell_full_items': {0: []},
        '_cell_ind_key': {0: 'old'},
        '_cell_feed_ver': {0: ('AAA.1', 60, 0)},
        '_cell_cheap_state': {0: ('old',)},
        '_frame_incomplete_at': {0: 1.0},
        '_cell_items': {0: []},
    }
    desk.last_symbol = 'AAA.1'
    desk._on_switch_symbol({'from': 'AAA.1', 'to': 'BBB.2', 'name': 'B'})
    info = desk.tabs.get('BBB.2') or {}
    for key in ('_kline_feed_ver', '_kline_cheap_state',
                '_cell_state', '_cell_frames', '_cell_ind_at',
                '_cell_pending', '_cell_ind_dirty', '_cell_full_items',
                '_cell_ind_key', '_cell_feed_ver', '_cell_cheap_state',
                '_frame_incomplete_at', '_cell_items'):
        assert key not in info, key


def test_switch_symbol_blocked_by_pinned_strategy():
    """策略写死了合约 → 换合约**拦下**并提示（tab 保持原样 ✓）"""
    desk = _desk()
    desk.tabs['AAA.1'] = {'feed': None, 'cycle': 60,
                          'indicators': [{'key': 'SMA', 'params': {}}],
                          'strategy': {'name': 'MultiContract',
                                       'path': PINNED}}
    desk.last_symbol = 'AAA.1'
    desk._on_switch_symbol({'from': 'AAA.1', 'to': 'BBB.2', 'name': 'B'})
    assert 'AAA.1' in desk.tabs and 'BBB.2' not in desk.tabs
    assert desk.tabs['AAA.1'].get('strategy'), '策略不能被清掉'
    toasts = _toasts(desk.pushes)
    assert toasts and '已固定合约' in toasts[0]


def test_switch_symbol_reloads_free_strategy():
    """没写死合约的策略 → 换合约后**自动重新加载**（先撤旧的再挂新的 ✓）"""
    desk = _desk()
    calls: list = []
    desk._reload_strategy_after_switch = lambda *a, **k: calls.append((a, k))
    desk.tabs['AAA.1'] = {'feed': None, 'cycle': 60,
                          'strategy': {'name': 'Free',
                                       'path': 'C:/x/free.py'}}
    desk.last_symbol = 'AAA.1'
    desk._on_switch_symbol({'from': 'AAA.1', 'to': 'BBB.2', 'name': 'B'})
    assert 'BBB.2' in desk.tabs
    assert calls and calls[0][0][0] == 'BBB.2'
    # 旧策略的线 / runner 必须清掉（否则旧价位的线还留在图上 ✗）
    info = desk.tabs['BBB.2']
    assert not info.get('strategy_items')
    assert not info.get('strategy_runner')


def test_local_switch_keeps_indicators():
    """本地图表换 CSV → 指标跟着带过去（按新数据重算 ✓）"""
    desk = _desk()
    names = [item['name'] for item in desk.local_store().items()]
    assert len(names) >= 2
    first, second = names[0], names[1]
    desk._on_local_load({'name': first, 'cell': 0, 'page': 'local:1'})
    desk._local_set_items(first, 0, [{'key': 'SMA', 'params': {}},
                                     {'key': 'RSI', 'params': {}}], 'local:1')
    desk.pushes.clear()
    desk._on_local_load({'name': second, 'cell': 0, 'page': 'local:1'})
    assert [item['key'] for item in desk._local_items(second, 0, 'local:1')] == [
        'SMA', 'RSI']
    assert any(item.get('type') == 'local_indicator'
               and item.get('symbol') == second for item in desk.pushes)


def test_local_switch_blocked_by_pinned_strategy():
    """本地图表：这一页的策略写死了合约 → 换数据拦下 + 提示 ✓"""
    desk = _desk()
    names = [item['name'] for item in desk.local_store().items()]
    first, second = names[0], names[1]
    desk._on_local_load({'name': first, 'cell': 0, 'page': 'local:2'})
    desk._local_strategies['local:2'] = {
        'name': 'MultiContract', 'path': PINNED, 'symbol': first,
        'items': [], 'groups': {}, 'contracts': ['pp2609_60'],
    }
    desk.pushes.clear()
    desk._on_local_load({'name': second, 'cell': 0, 'page': 'local:2'})
    assert (desk._local_pages.get('local:2') or {}).get(0) == first
    toasts = _toasts(desk.pushes)
    assert toasts and '已固定合约' in toasts[0]


def test_tv_live_blocked_by_pinned_strategy():
    """「指标和策略」页（tv_live）：策略写死合约 → 换商品拦下 ✓"""
    desk = _desk()
    desk._local_strategies['tv_1'] = {
        'name': 'MultiContract', 'path': PINNED, 'symbol': 'pp2609_60',
        'items': [], 'groups': {}, 'contracts': ['pp2609_60'],
    }
    desk.pushes.clear()
    desk._on_tv_live({'page': 'tv_1', 'symbol': 'DCE.ag2612', 'cycle': 60})
    toasts = _toasts(desk.pushes)
    assert toasts and '已固定合约' in toasts[0]


def test_frontend_clears_menu_on_switch():
    """前端换合约时要把「删除指标」菜单的数据源一起清掉 ✓

    用户 2026-11-27：图上的指标没了，但工具栏「删除指标」里还列着旧指标 /
    旧策略 —— `resetIndicators()` 只清了图层和 `cellItems`，**页面级策略名**
    没清 ✗
    """
    desk_ts = os.path.join(ROOT, 'jslib', 'src', 'desk')
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        source = open(os.path.join(desk_ts, name), encoding='utf-8').read()
        start = source.index('resetIndicators(): void {')
        block = source[start:start + 700]
        assert "this.strategyName = '';" in block, name
        assert 'this.strategyCells = 0;' in block, name


@pytest.fixture(autouse=True)
def _use_no_login_gate(no_login_gate):
    """offline 单测统一放行换合约登录体检闸（见 conftest.no_login_gate）。"""
    yield
