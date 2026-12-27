from minibt.desk import user_prefs as up
from minibt.desk.app import Desk


def _desk(tmp_path, monkeypatch):
    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.trading = True
    return desk


def test_replay_account_locked_and_uses_local_sim_position(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    symbol = 'DCE.I2701'
    desk.replay_symbols.add(symbol)
    sim = desk.replay_sim(symbol)
    sim.set_price(symbol, 8666.0, 0)
    sim.order(symbol, 'buy', 1, 8692.0, force=True)
    # 回放账户目录只留「本地模拟」并 locked
    kind = desk.replay_account_kind_payload(symbol)
    assert kind['locked'] is True and kind['replay'] is True
    assert [item['label'] for item in kind['items']] == ['本地模拟']
    assert kind['active'] == 'local'
    # 账户补丁自带多/空持仓，前端据此同步四个按钮
    payload = desk.replay_account_payload(symbol)
    assert payload['kind'] == 'replay'
    assert payload['position'] == {'long': 1.0, 'short': 0.0}
    assert payload['page'] == f'chart:{symbol}'
    # 秒推的持仓线也不能再读快期模拟的 0 仓
    pos = desk.position_payload(symbol)
    assert pos['long']['volume'] == 1.0
    assert pos.get('replay') is True
    # 回放中切换账户被拒绝并恢复锁定目录
    desk.sent.clear()
    assert desk.set_account_kind('kq', f'chart:{symbol}') is False
    pushed = [item for item in desk.sent]
    assert any('account_kind' in item and '本地模拟' in item for item in pushed)


def test_replay_order_honors_offset_close(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    symbol = 'DCE.I2701'
    desk.replay_symbols.add(symbol)
    sim = desk.replay_sim(symbol)
    sim.set_price(symbol, 8666.0, 0)
    sim.order(symbol, 'buy', 1, 8692.0, force=True)
    desk._on_replay_order({
        'symbol': symbol, 'side': 'sell', 'offset': 'close',
        'qty': 1, 'volume': 1, 'price': 8666.0,
    })
    assert sim.book(symbol).get('long', 0.0) == 0.0
