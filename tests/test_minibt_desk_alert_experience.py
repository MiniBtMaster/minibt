"""Wave 7：告警体验升级（公式 / 模板 / 复盘快照 / 静音确认 / 重启状态）✓"""
from __future__ import annotations

import pathlib
import time

import pandas as pd

from minibt.desk import alert_formula
from minibt.desk.app import Desk

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK_TS = ROOT / 'jslib' / 'src' / 'desk'


def test_formula_validation_and_safe_evaluation():
    assert alert_formula.validate_formula('price() > 100')['ok'] is True
    assert alert_formula.validate_formula(
        "price('A', 60) > price('B', 60) * 1.05")['ok'] is True
    assert alert_formula.validate_formula('__import__("os").system("x")')['ok'] \
        is False
    assert alert_formula.validate_formula('a.b > 1')['ok'] is False
    assert alert_formula.validate_formula('price() > 1; drop')['ok'] is False
    assert alert_formula.validate_formula('x' * 400)['ok'] is False
    calls = []
    hit, value = alert_formula.eval_formula(
        "price('A') > price('B') and ind('ma') >= 10",
        {},
        {
            'price': lambda symbol='', cycle=0, field='close': (
                calls.append((symbol, cycle, field))
                or (20.0 if symbol == 'A' else 10.0)),
            'ind': lambda key='': 12.0,
        })
    assert hit is True and value is True
    assert calls == [('A', 0, 'close'), ('B', 0, 'close')]


def _formula_frame(close=100.0, cycle=60):
    base = int(time.time()) // 60 * 60 - 300
    return pd.DataFrame({
        'datetime': [(base + offset) * 10 ** 9 for offset in (0, 60, 120)],
        'open': [close - 1, close - 1, close],
        'high': [close + 1, close + 1, close + 2],
        'low': [close - 2, close - 2, close - 1],
        'close': [close, close, close + 5],
        'volume': [10.0, 11.0, 12.0],
        'duration': [cycle, cycle, cycle],
    })


class _FormulaFeed:
    kind = 'futures'
    api = None

    def __init__(self, frames):
        self.frames = frames

    def available(self):
        return True

    def klines(self, symbol, cycle, length=500):
        return self.frames.get(symbol)

    def spec(self, symbol):
        return None


def test_formula_condition_cross_contract_and_period(monkeypatch):
    base = int(time.time()) // 60 * 60 - 300
    fake_now = [base + 170]
    monkeypatch.setattr('minibt.desk.app.time.time', lambda: fake_now[0])
    monkeypatch.setattr('minibt.desk.alert_series.time.time',
                        lambda: fake_now[0])
    desk = Desk.__new__(Desk)
    desk.feeds = [_FormulaFeed({
        'SHFE.rb2610': _formula_frame(100.0),
        'DCE.m2609': _formula_frame(80.0),
    })]
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk._indicator_last_values = {
        ('SHFE.rb2610', '', 'ma:line'): 12.5,
    }
    desk.push = lambda patch: None
    desk.push_log = lambda *a, **k: None
    desk.tabs = {}
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda *a, **k: None
    desk._alert_account_label = lambda symbol, account: ''
    desk.is_replaying = lambda symbol: False
    desk._alert_pref_bool = lambda *a, **k: False
    cond_ok = desk._normalize_alert_condition({
        'kind': 'formula',
        'expr': "price('SHFE.rb2610', 60) > price('DCE.m2609', 60) * 1.1 "
                "and ind('ma:line') > 10",
    }, {'symbol': 'SHFE.rb2610', 'page': '', 'account': '', 'cell': None})
    assert cond_ok is not None and cond_ok['kind'] == 'formula'
    hit, value = desk._alert_condition_hit(
        {'symbol': 'SHFE.rb2610', 'cycle': 60, 'page': '', 'account': ''},
        cond_ok)
    assert hit is True and value is True
    assert desk._alert_condition_text(cond_ok).startswith('公式 ')
    bad = desk._normalize_alert_condition(
        {'kind': 'formula', 'expr': 'a.b'}, {'symbol': 'X'})
    assert bad is None


def test_alert_template_save_apply_delete(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'ALERT_TEMPLATES_FILE',
                        str(tmp_path / 'alert_templates.json'))
    desk = Desk.__new__(Desk)
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk.tabs = {}
    pushed = []
    logs = []
    desk.push = lambda patch: pushed.append(patch)
    desk.push_log = lambda text, level='info': logs.append((level, text))
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda *a, **k: None
    desk._alert_account_of = lambda page, symbol, cell=None: ''
    desk._alert_account_label = lambda symbol, account: ''
    desk._alert_last_price = lambda symbol, alert: (
        100.0 if symbol == 'SHFE.rb2610' else None)
    desk._on_alert_template({
        'action': 'save', 'name': '突破模板',
        'rule': {'cycle': 300, 'cross': '上穿', 'offset_pct': 2,
                 'action': 'buy', 'qty': 2, 'message': '突破',
                 'notify_channels': ['desktop', 'ops']},
    })
    saved_template = up.alert_templates()[0]
    assert saved_template['name'] == '突破模板'
    assert saved_template['rule']['notify_channels'] == ['desktop', 'ops']
    desk._on_alert_template({
        'action': 'apply', 'name': '突破模板',
        'symbols': ['SHFE.rb2610', 'DCE.m2609'],
    })
    assert len(desk.alerts) == 1
    alert = desk.alerts[0]
    assert alert['symbol'] == 'SHFE.rb2610'
    assert abs(float(alert['price']) - 102.0) < 1e-9
    assert alert['cycle'] == 300 and alert['cross'] == '上穿'
    assert alert['action'] == 'buy' and alert['qty'] == 2
    assert alert['notify_channels'] == ['desktop', 'ops']
    assert any(row.get('type') == 'alert_templates' for row in pushed)
    desk._on_alert_template({'action': 'delete', 'name': '突破模板'})
    assert up.alert_templates() == []


def test_alert_template_default_and_import(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'ALERT_TEMPLATES_FILE',
                        str(tmp_path / 'alert_templates.json'))
    desk = Desk.__new__(Desk)
    desk.alerts = []
    desk.alert_log = []
    desk.tabs = {}
    pushed = []
    logs = []
    desk.push = lambda patch: pushed.append(patch)
    desk.push_log = lambda text, level='info': logs.append((level, text))
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda *a, **k: None
    desk._on_alert_template({
        'action': 'save', 'name': 'A', 'rule': {'cycle': 60},
        'default': True,
    })
    desk._on_alert_template({
        'action': 'save', 'name': 'B', 'rule': {'cycle': 300},
    })
    defaults = [row['name'] for row in up.alert_templates()
                if row.get('default')]
    assert defaults == ['A']
    desk._on_alert_template({'action': 'default', 'name': 'B'})
    defaults = [row['name'] for row in up.alert_templates()
                if row.get('default')]
    assert defaults == ['B']
    assert '默认批量预警模板' in logs[-1][1]
    desk._on_alert_template({
        'action': 'import',
        'items': [
            {'name': 'C', 'rule': {'cycle': 120}},
            {'name': 'B', 'rule': {'cycle': 600}, 'default': True},
        ],
    })
    rows = {row['name']: row for row in up.alert_templates()}
    assert set(rows) == {'A', 'B', 'C'}
    assert rows['B']['rule']['cycle'] == 600
    assert rows['B']['default'] is True
    assert not rows['A'].get('default')
    patch = pushed[-1]
    assert patch.get('type') == 'alert_templates'
    assert {row['name'] for row in patch['items']} == {'A', 'B', 'C'}
    desk._on_alert_template({'action': 'import', 'items': 'bad'})
    assert pushed[-1].get('level') == 'warning'
    desk._on_alert_template({'action': 'default', 'name': '不存在'})
    assert pushed[-1].get('level') == 'warning'


def test_alert_mute_ack_review_snapshot_and_channels(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'ALERTS_FILE', str(tmp_path / 'alerts.json'))
    desk = Desk.__new__(Desk)
    desk.alerts = [{
        'id': 7, 'symbol': 'SHFE.rb2610', 'price': 105.0, 'cross': '上穿',
        'cycle': 60, 'page': '', 'account': '', 'action': 'none', 'qty': 1,
        'fired': False, 'paused': False, 'repeat': False,
        'notify_channels': ['sound', 'ops'],
    }]
    desk.alert_log = []
    desk._indicator_last_values = {}
    desk.push = lambda patch: None
    desk.push_log = lambda *a, **k: None
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda *a, **k: None
    desk._prune_alert_series_cache = lambda: None
    desk.decimals_of = lambda symbol, default=2: 2
    desk._alert_account_label = lambda symbol, account: ''
    desk._on_alert_state({'id': 7, 'action': 'mute', 'minutes': 5})
    muted = desk.alerts[0]
    assert muted['muted_until'] > time.time() + 200
    view = desk._alert_view(muted)
    assert view['muted'] is True
    assert view['notify_channels'] == ['sound', 'ops']
    desk._on_alert_state({'id': 7, 'action': 'ack'})
    assert desk.alerts[0].get('acknowledged_at')
    desk._on_alert_state({'id': 7, 'action': 'unmute'})
    assert 'muted_until' not in desk.alerts[0]
    # 触发复盘快照：带周期 bar 与指标值
    base = int(time.time()) // 60 * 60 - 300
    desk.feeds = [_FormulaFeed({'SHFE.rb2610': _formula_frame(100.0)})]
    desk._alert_series_cache = None
    monkeypatch.setattr('minibt.desk.app.time.time', lambda: base + 230)
    monkeypatch.setattr('minibt.desk.alert_series.time.time',
                        lambda: base + 230)
    event = desk._record_alert_event(desk.alerts[0], 'fired', 105.0)
    assert event['cycle'] == 60
    assert event['snapshot']['bar']['close'] == 105.0
    assert 'notify_channels' in event
    assert desk.alert_log[-1] is event


def test_frontend_alert_experience_wiring():
    rail = (DESK_TS / 'chart-side-rail.ts').read_text(encoding='utf-8')
    assert 'setAlertTemplates(' in rail
    assert 'desk-batch-alert-template' in rail
    assert 'desk-batch-alert-template-default' in rail
    assert 'desk-batch-alert-template-import' in rail
    assert 'desk-batch-alert-template-export' in rail
    assert 'minibt_alert_templates.json' in rail
    assert "onAlertTemplate?.('default'" in rail
    assert "onAlertTemplate?.('import'" in rail
    assert '保存模板' in rail
    assert '取消静音' in rail
    assert '确认' in rail
    assert 'snapshot' in rail
    shared = (DESK_TS / 'chart-page-shared.ts').read_text(encoding='utf-8')
    assert "'alert_template'" in shared
    assert "action === 'mute'" in shared
    assert "action === 'ack'" in shared
    app = (DESK_TS / 'app.ts').read_text(encoding='utf-8')
    assert "case 'alert_templates':" in app
    local = (DESK_TS / 'local-chart-page.ts').read_text(encoding='utf-8')
    assert 'muted_until' in local
