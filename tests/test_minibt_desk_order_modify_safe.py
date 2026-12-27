"""改单安全流程：先预检、等撤单回执、被拒恢复旧挂单 ✓"""
from minibt.desk.trading import Trading


class _Order:
    order_id = 'o-1'
    instrument_id = 'ag2612'
    exchange_id = 'SHFE'
    direction = 'BUY'
    offset = 'OPEN'
    volume_orign = 2
    volume_left = 2
    limit_price = 12708.0
    status = 'ALIVE'
    trade_price = float('nan')
    last_msg = ''


class _Quote:
    ask_price1 = 12715.0
    bid_price1 = 12713.0
    last_price = 12714.0


class _Feed:
    kind = 'futures'

    def spec(self, symbol):
        return _Quote()


class _Desk:
    trading = True
    _last_rows = {}

    def __init__(self, trading=True):
        self.trading = trading
        self.logs = []
        self.pushes = []

    def feed_of(self, symbol):
        return _Feed()

    def push_log(self, text, level='info'):
        self.logs.append((level, text))

    def push(self, payload=None):
        self.pushes.append(payload)


class _Pos:
    pos_long = 2
    pos_short = 0
    pos_long_today = 2
    pos_long_his = 0


def _api(log):
    class Api:
        def __init__(self):
            self.cancel_flag = False
            self.calls = []
            self.cancelled = []
            self.new_status = 'ALIVE'
            self.new_error = False
            self.new_msg = ''

        def get_order(self, order_id=None, **kwargs):
            order = _Order()
            if order_id == 'o-1':
                order.status = 'DELETED' if self.cancel_flag else 'ALIVE'
            elif order_id == 'o-2':
                order.order_id = 'o-2'
                order.status = self.new_status
                order.is_error = self.new_error
                order.exchange_order_id = '' if self.new_error else 'ex-2'
                order.last_msg = self.new_msg
            order.volume_left = 0 if order.status != 'ALIVE' else 2
            return order

        def cancel_order(self, order_id=None, **kwargs):
            oid = order_id or kwargs.get('order_id')
            log.append(('cancel', oid))
            self.cancelled.append(oid)
            self.cancel_flag = True

        def insert_order(self, **kwargs):
            self.calls.append((kwargs['direction'], kwargs['offset'],
                               kwargs['volume'], kwargs['limit_price']))
            log.append(('insert', kwargs['direction'], kwargs['offset'],
                        kwargs['volume'], kwargs['limit_price']))

            class O:
                order_id = 'o-2'
                instrument_id = kwargs['symbol']
                status = 'ALIVE'

            return O()

    return Api()


def _trader(desk, api):
    trader = Trading.__new__(Trading)
    trader.desk = desk
    trader._tasks = {}
    trader._watch = {}
    trader.api = lambda symbol='': api            # type: ignore
    trader.account_kwargs = lambda symbol='': {}  # type: ignore
    trader.account_label = lambda symbol='': '快期模拟'  # type: ignore
    trader._position = lambda symbol: _Pos()      # type: ignore
    trader._replay_sim = lambda symbol: None      # type: ignore
    trader._decimals = lambda symbol: 2           # type: ignore
    return trader


def test_modify_precheck_failure_keeps_old_order():
    """新单校验不通过时**不撤旧单**（挂单线不能消失 ✓）"""
    log = []
    desk = _Desk(trading=False)
    api = _api(log)
    trader = _trader(desk, api)
    text = trader.modify_order('SHFE.ag2612', 'o-1', 3, 12720)
    assert '旧单未撤' in text
    assert api.cancelled == [] and api.calls == []
    assert log == []


def test_modify_waits_cancel_before_insert():
    """先撤旧单、等回执后再重下（否则平仓单会被拒 ✓）"""
    log = []
    desk = _Desk()
    api = _api(log)
    trader = _trader(desk, api)
    text = trader.modify_order('SHFE.ag2612', 'o-1', 3, 12720)
    assert '已改单' in text
    assert [entry[0] for entry in log] == ['cancel', 'insert']
    assert api.calls == [('BUY', 'OPEN', 3, 12720.0)]


def test_modify_rejected_new_order_restores_old():
    """新单异步被拒 → 自动按原价 / 原量恢复旧挂单 ✓"""
    log = []
    desk = _Desk()
    api = _api(log)
    trader = _trader(desk, api)
    text = trader.modify_order('SHFE.ag2612', 'o-1', 3, 12720)
    assert '已改单' in text
    assert len(api.calls) == 1
    # 新单被柜台拒绝（tqsdk 表现为 FINISHED + is_error + 空交易所单号 ✓）
    api.new_status = 'FINISHED'
    api.new_error = True
    api.new_msg = '平仓量不足'
    trader.poll_orders()
    assert api.calls[-1] == ('BUY', 'OPEN', 2, 12708.0)
    assert any('恢复原挂单' in str(entry[1])
               for entry in desk.logs)
    assert any('改单的新单被拒' in str(item.get('text') or '')
               for item in desk.pushes if isinstance(item, dict))
