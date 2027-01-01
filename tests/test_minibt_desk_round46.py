"""第 46 轮：公式求值缓存 + 后台指标结果页面有效性守卫 ✓"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_formula_eval_cached_for_same_values(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    from minibt.desk import alert_formula
    calls = []

    def fake_eval(expr, values, funcs):
        calls.append(expr)
        return values.get('close', 0) > 100, values.get('close')

    monkeypatch.setattr(alert_formula, 'eval_formula', fake_eval)
    monkeypatch.setattr(desk, '_alert_formula_context',
                        lambda alert: {'close': 105.0, 'open': 100.0})
    cond = {'expr': 'close > 100'}
    alert = {'symbol': 'X', 'cycle': 60, 'page': '', 'account': ''}
    assert desk._alert_formula_hit(cond, alert) == (True, 105.0)
    assert desk._alert_formula_hit(cond, alert) == (True, 105.0)
    assert len(calls) == 1
    monkeypatch.setattr(desk, '_alert_formula_context',
                        lambda alert: {'close': 95.0, 'open': 100.0})
    assert desk._alert_formula_hit(cond, alert) == (False, 95.0)
    assert len(calls) == 2
    desk.close()


def test_info_is_active_detects_closed_tab_and_page(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab_info = {'cycle': 60}
    page_info = {'cycle': 60}
    desk.tabs = {'SHFE.ag2612': tab_info}
    desk._page_infos = {'chart:SHFE.ag2612~2': page_info}
    assert desk._info_is_active(tab_info) is True
    assert desk._info_is_active(page_info) is True
    assert desk._info_is_active({}) is False
    desk.tabs = {}
    assert desk._info_is_active(tab_info) is False
    desk._page_infos = {}
    assert desk._info_is_active(page_info) is False
    desk.close()
