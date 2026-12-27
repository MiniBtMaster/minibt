"""新开实时图表跟随「默认账户」（用户 2026-11-24 要求 ✓）

* 首页账户概览 / 任一实时图表里**成功切换**的账户 → 记为默认账户；
* **新开**实时图表时用默认账户起步；
* 股票仍固定富途模拟；默认实盘不可用 / 没设过 → 期货退回快期模拟；
* 已打开 / 用户手选过的页不会被覆盖。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _desk():
    from minibt.desk.app import Desk  # noqa: PLC0415

    class Acc:
        def __init__(self, broker='', code='', balance=1.0):
            self.broker_id = broker
            self.account_id = code
            self.balance = balance

    class FuturesApi:
        class _account:
            _account_list = [Acc('', '', 861741.0),
                             Acc('H宏源期货', '123456', 999999.0)]

        def get_account(self, account=None):
            base = getattr(account, 'balance', 861741.0)
            return type('A', (), {
                'pre_balance': base, 'balance': base, 'position_profit': 0,
                'close_profit': 0, 'float_profit': 0, 'commission': 0,
                'margin': 0, 'frozen_margin': 0, 'frozen_commission': 0,
                'available': base, 'risk_ratio': 0})()

        def get_position_list(self):
            return []

        def get_position(self, *args, **kwargs):
            return None

        def get_order(self, **kwargs):
            return []

        def get_trade(self, **kwargs):
            return []

    class StockApi:
        _trade_enabled = True

    def feed(kind, api):
        return type('Feed', (), {
            'kind': kind, 'api': api,
            'available': lambda self: True,
            'klines': lambda self, *a, **k: None,
        })()

    desk = Desk(offline=True, browser=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.futures = feed('futures', FuturesApi())
    desk.stocks = feed('stocks', StockApi())
    desk.feeds = [desk.futures, desk.stocks]
    desk._real_account = True
    return desk


def test_switch_home_or_chart_remembers_default():
    """首页 / 图表里切到的账户都记为默认账户 ✓"""
    desk = _desk()
    assert desk.default_account_key() == ''
    assert desk.set_account_kind('real') is True
    assert desk.default_account_key() == 'real'
    assert desk.set_account_kind('kq', 'chart:SHFE.cu2612') is True
    assert desk.default_account_key() == 'kq'


def test_new_realtime_chart_starts_with_default_account():
    """新开实时图表 → 用默认账户；股票仍固定富途模拟 ✓"""
    desk = _desk()
    desk.set_account_kind('real')

    desk._on_open_chart({'symbol': 'SHFE.cu2612', 'name': '铜'})
    assert desk.account_key_for('chart:SHFE.cu2612#0') == 'real'

    # 另一页切回快期模拟 → 默认账户跟着变 → 再新开的是 kq
    desk.set_account_kind('kq', 'chart:SHFE.cu2612')
    desk._on_open_chart({'symbol': 'SHFE.ni2612', 'name': '镍'})
    assert desk.account_key_for('chart:SHFE.ni2612#0') == 'kq'

    # 股票没有 kq / real 可选，只能用富途模拟
    desk.set_account_kind('real', 'chart:SHFE.ni2612')
    desk._on_open_chart({'symbol': 'SH.600000', 'name': '浦发'})
    assert desk.account_key_for('chart:SH.600000#0') == 'futu'


def test_existing_page_account_is_not_overwritten():
    """已经打开 / 用户手选过的页 → 再打开不覆盖 ✓"""
    desk = _desk()
    desk._on_open_chart({'symbol': 'SHFE.cu2612', 'name': '铜'})
    assert desk.set_account_kind('real', 'chart:SHFE.cu2612') is True
    desk.set_account_kind('kq')                      # 默认改成 kq
    desk._on_open_chart({'symbol': 'SHFE.cu2612', 'name': '铜'})
    assert desk.account_key_for('chart:SHFE.cu2612#0') == 'real'


def test_switch_mirrors_page_key_and_prefers_cell_key():
    """单图切换账户：`page#0` 与 `page` 两个 key 必须一致 ✓

    用户实测 2026-12-23：带上 `cell=0` 切换后，`page` 还停在旧的 `kq`，
    `account_key_for(symbol)` / `trading_state` / 下单都读回快期模拟 ✗。
    """
    desk = _desk()
    desk._on_open_chart({'symbol': 'DCE.v2701', 'name': 'PVC'})
    # 模拟旧数据：页级与格级都曾经是 kq
    desk._account_keys['chart:DCE.v2701'] = 'kq'
    assert desk.set_account_kind('real', 'chart:DCE.v2701', 0) is True
    assert desk._account_keys['chart:DCE.v2701#0'] == 'real'
    assert desk._account_keys['chart:DCE.v2701'] == 'real'
    assert desk.account_key_for('DCE.v2701') == 'real'
    assert desk.account_key_for('chart:DCE.v2701') == 'real'
    assert desk.account_key_for('chart:DCE.v2701#0') == 'real'
    assert desk.trading_state('DCE.v2701')['key'] == 'real'
    # 反向切回快期模拟也要同步（不能残留旧 real）
    assert desk.set_account_kind('kq', 'chart:DCE.v2701', 0) is True
    assert desk._account_keys['chart:DCE.v2701'] == 'kq'
    assert desk.account_key_for('DCE.v2701') == 'kq'


def test_login_mode_sets_home_and_default_account():
    """登录不带实盘 → kq；带 TqAccount 实盘 → real（用户 2026-11-24）✓"""
    desk = _desk()

    desk._apply_futures_login_default_account(False)
    assert desk._home_key == 'kq'
    assert desk._account_kind == 'kq'
    assert desk.default_account_key() == 'kq'
    assert desk._preferred_account_index == 0
    assert desk._default_account_for('SHFE.cu2612') == 'kq'

    desk._apply_futures_login_default_account(True)
    assert desk._home_key == 'real'
    assert desk._account_kind == 'real'
    assert desk.default_account_key() == 'real'
    assert desk._preferred_account_index == 1
    assert desk._default_account_for('SHFE.cu2612') == 'real'

    # 新开实时图表也跟随这次登录的默认账户 ✓
    desk._on_open_chart({'symbol': 'SHFE.ni2612', 'name': '镍'})
    assert desk.account_key_for('chart:SHFE.ni2612#0') == 'real'


def test_login_default_syncs_pages_opened_before_login():
    """登录前恢复的图表页（默认写成 kq）→ 登录带实盘后跟着变 real ✓

    用户实测 2026-12-23：首页已经是 TqAccount（14,183.06），交易页
    却还停在快期模拟（10,195,284.62）。
    """
    desk = _desk()
    desk._account_keys['chart:SHFE.cu2612#0'] = 'kq'
    desk._account_keys['chart:SHFE.cu2612'] = 'kq'
    desk._account_keys['chart:SHFE.ni2612#0'] = 'kq'
    desk._account_user = {'chart:SHFE.ni2612'}
    desk._apply_futures_login_default_account(True)
    assert desk._account_keys['chart:SHFE.cu2612#0'] == 'real'
    assert desk._account_keys['chart:SHFE.cu2612'] == 'real'
    # 用户手选过的页不覆盖 ✓
    assert desk._account_keys['chart:SHFE.ni2612#0'] == 'kq'


def test_after_login_pushes_every_page_account():
    """连上后每个实时页都要推账户数据 + 目录（不能只推第一个 tab）✓"""
    desk = _desk()
    desk.tabs['SHFE.cu2612'] = {'cycle': 60}
    desk.tabs['SHFE.ni2612'] = {'cycle': 60}
    desk._account_keys = {
        'chart:SHFE.cu2612#0': 'real',
        'chart:SHFE.ni2612#0': 'kq',
    }
    desk.sent.clear()
    desk._push_all_account_panels()
    text = '\n'.join(str(item) for item in desk.sent)
    assert '"type":"account"' in text
    assert '"page":"chart:SHFE.cu2612"' in text
    assert '"page":"chart:SHFE.ni2612"' in text
    assert '"type":"account_kind"' in text
