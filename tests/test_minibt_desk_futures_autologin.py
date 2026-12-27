"""天勤快期模拟「启动时自动登录」的持久化字段 ✓"""
from __future__ import annotations

from minibt.desk import user_prefs


def test_futures_auto_login_is_persisted_only_with_password(tmp_path,
                                                           monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs.save_login('futures', {
        'username': 'u', 'password': 'p', 'remember': True,
        'real': False, 'auto_login': True})
    saved = user_prefs.login()['futures']
    assert saved['auto_login'] is True
    assert saved['password'] == 'p'
    # 不记住密码 → 密码不落盘（自动登录也不能用）✓
    user_prefs.save_login('futures', {
        'username': 'u', 'password': 'p', 'remember': False,
        'real': False, 'auto_login': True})
    saved = user_prefs.login()['futures']
    assert 'password' not in saved
    # ★ 勾了实盘也可以勾「启动时自动登录」（只用于天勤行情）；
    #   实盘勾选在每次重启时由 reset_futures_real() 清掉 ✓
    user_prefs.save_login('futures', {
        'username': 'u', 'password': 'p', 'remember': True,
        'real': True, 'auto_login': True})
    saved = user_prefs.login()['futures']
    assert saved.get('auto_login') is True
    assert saved.get('real') is True
    user_prefs.reset_futures_real()
    saved = user_prefs.login()['futures']
    assert saved.get('real') is False
    assert saved.get('auto_login') is True
    assert saved.get('password') == 'p'


def test_boot_auto_login_uses_tianqin_market_only(tmp_path, monkeypatch):
    """上次勾了实盘+自动登录 → 重启先清实盘，再自动连天勤行情（快期模拟）✓"""
    from minibt import cli
    from minibt.desk.app import Desk
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    user_prefs.save_login('futures', {
        'username': 'u', 'password': 'p', 'remember': True,
        'real': True, 'auto_login': True,
        'broker': 'H宏源期货', 'account': 'A'})
    called = []
    monkeypatch.setattr(Desk, 'add_futures',
                        lambda self, *a, **kw: (called.append((a, kw)), self)[1])
    monkeypatch.setattr(Desk, 'add_stocks', lambda self, *a, **kw: self)
    args = cli.build_parser().parse_args(['desk', '--no-stocks'])
    desk, futures_ok, _stocks_ok = cli.build_desk(args, log=lambda *_: None)
    assert futures_ok and called, '应自动登录天勤行情'
    saved = user_prefs.login()['futures']
    assert saved.get('real') is False, '重启后实盘勾选必须重置为未勾选'
    assert saved.get('auto_login') is True
    desk.close()


def test_connect_futures_keeps_auto_login_with_real_checked(tmp_path,
                                                            monkeypatch):
    """登录框同时勾选「使用实盘账户 + 启动时自动登录」→ 落盘 auto_login 不丢 ✓"""
    from minibt.desk import user_prefs
    from minibt.desk.app import Desk

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = Desk(offline=True, allow_trading=False)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk._on_connect_futures({
        'username': 'u', 'password': 'p', 'remember': True,
        'real': True, 'auto_login': True,
        'broker': 'H宏源期货', 'account': 'A', 'trade_password': 't',
    })
    saved = user_prefs.login()['futures']
    assert saved.get('real') is True
    assert saved.get('auto_login') is True
    assert saved.get('password') == 'p'
    desk.close()
