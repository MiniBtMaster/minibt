from minibt.desk import user_prefs as up
from minibt.desk.app import Desk


def _desk(tmp_path, monkeypatch):
    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = Desk(offline=True)
    desk.pushes = []
    desk.push = lambda payload=None: desk.pushes.append(payload)         if isinstance(payload, dict) else None
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _patches(desk):
    return desk.pushes


def test_switch_to_stock_without_futu_is_blocked(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.tabs['SHFE.rb2610'] = {'cycle': 60, 'feed': None}
    desk.stocks = None
    desk._on_switch_symbol({'from': 'SHFE.rb2610', 'to': 'SH.600000', 'name': '浦发'}
                           )
    assert 'SHFE.rb2610' in desk.tabs
    assert 'SH.600000' not in desk.tabs
    patches = _patches(desk)
    assert any(p.get('type') == 'toast' and 'OpenD' in str(p.get('text') or '')
               and p.get('placement') == 'top' for p in patches)
    assert not any(p.get('type') == 'switch_symbol' for p in patches)


def test_switch_to_stock_is_blocked_when_probe_fails(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.tabs['DCE.l2701'] = {'cycle': 60, 'feed': None}

    class FakeStock:
        kind = 'stocks'
        api = object()
        last_slow_reason = 'timeout'

        def available(self):
            return True

        def probe(self, symbol):
            return False

        def klines(self, *args, **kwargs):
            return None

    desk.stocks = FakeStock()
    desk.feeds = [desk.stocks]
    desk._on_switch_symbol({'from': 'DCE.l2701', 'to': 'SSE.600000', 'name': '浦发'}
                           )
    assert 'DCE.l2701' in desk.tabs
    assert 'SSE.600000' not in desk.tabs
    patches = _patches(desk)
    assert any(p.get('type') == 'toast' and 'OpenD' in str(p.get('text') or '')
               and p.get('placement') == 'top' for p in patches)
    assert not any(p.get('type') == 'switch_symbol' for p in patches)



def test_switch_to_futures_without_login_is_blocked(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.offline = False
    desk.tabs['DCE.l2701'] = {'cycle': 60, 'feed': None}
    desk.feeds = []
    desk._on_switch_symbol({'from': 'DCE.l2701', 'to': 'SHFE.rb2610',
                            'name': '螺纹'})
    assert 'DCE.l2701' in desk.tabs
    assert 'SHFE.rb2610' not in desk.tabs
    assert any(p.get('type') == 'toast'
               and '天勤' in str(p.get('text') or '')
               and p.get('placement') == 'top'
               for p in _patches(desk))


def test_switch_to_crypto_without_login_is_blocked(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.offline = False
    desk.tabs['DCE.l2701'] = {'cycle': 60, 'feed': None}
    desk.cryptos = None
    desk._on_switch_symbol({'from': 'DCE.l2701', 'to': 'BINANCE.BTCUSDT',
                            'name': 'BTC'})
    assert 'DCE.l2701' in desk.tabs
    assert 'BINANCE.BTCUSDT' not in desk.tabs
    assert any(p.get('type') == 'toast'
               and '加密货币行情未登录' in str(p.get('text') or '')
               and p.get('placement') == 'top'
               for p in _patches(desk))
