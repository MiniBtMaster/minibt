"""S1 筛选器：报价字段条件 / 排序 / 范围 / 预设 / 导出 ✓"""
from __future__ import annotations

import json
from pathlib import Path

from minibt.desk import screener
from minibt.desk.app import Desk


def _row(symbol, name, last, chg_pct, volume, **extra):
    row = {
        'symbol': symbol, 'name': name, 'last': last, 'chg_pct': chg_pct,
        'volume': volume,
        'open': None if last is None else last - 1,
        'high': None if last is None else last + 2,
        'low': None if last is None else last - 3,
        'pre_close': None if last is None else last - 1,
        'pre_settlement': None if last is None else last - 1,
    }
    row.update(extra)
    return row


def test_run_screen_conditions_sort_and_amplitude():
    rows = [
        _row('SHFE.rb2610', '螺纹钢2610', 3500, 1.5, 200),
        _row('DCE.au2612', '沪金2612', 450, -2.0, 500),
        _row('SHFE.hc2610', '热卷2610', 3700, 2.5, 100),
        _row('DCE.i2701', '铁矿石2701', 800, 0.0, 50),
    ]
    result = screener.run_screen(rows, {
        'conditions': [
            {'field': 'chg_pct', 'op': 'gt', 'value': 0},
            {'field': 'volume', 'op': 'between', 'value': 100, 'value2': 300},
        ],
        'match': 'and',
        'sort': {'field': 'chg_pct', 'desc': True},
    })
    assert result['n_total'] == 4
    assert result['n_matched'] == 2
    assert [row['symbol'] for row in result['rows']] == [
        'SHFE.hc2610', 'SHFE.rb2610']
    first = result['rows'][0]
    # (high - low) / pre_settlement * 100 = (3702 - 3697) / 3699 * 100
    assert first['amplitude'] == screener._float(first['amplitude'])
    assert first['amplitude'] > 0
    assert result['spec']['match'] == 'and'


def test_run_screen_or_text_missing_and_limit():
    rows = [
        _row('SHFE.rb2610', '螺纹钢2610', 3500, 1.5, 200),
        _row('DCE.au2612', '沪金2612', 450, -2.0, 500),
        _row('SHFE.hc2610', '热卷2610', None, 2.5, 100),
    ]
    result = screener.run_screen(rows, {
        'conditions': [
            {'field': 'name', 'op': 'contains', 'value': '螺纹'},
            {'field': 'symbol', 'op': 'contains', 'value': 'au'},
        ],
        'match': 'or',
        'sort': {'field': 'last', 'desc': True},
        'limit': 1,
    })
    assert result['n_matched'] == 2
    assert result['n_returned'] == 1
    assert result['rows'][0]['symbol'] == 'SHFE.rb2610'
    # 缺失字段不参与匹配 ✓
    only_missing = screener.run_screen(rows, {
        'conditions': [
            {'field': 'last', 'op': 'gte', 'value': 0},
        ]})
    assert only_missing['n_matched'] == 2


def test_run_screen_rejects_unknown_field_and_operator():
    import pytest
    with pytest.raises(ValueError, match='未知筛选字段'):
        screener.normalize_spec({
            'conditions': [{'field': 'not_a_field', 'op': 'gt', 'value': 1}],
        })
    with pytest.raises(ValueError, match='未知运算符'):
        screener.normalize_spec({
            'conditions': [{'field': 'last', 'op': 'like', 'value': 1}],
        })
    with pytest.raises(ValueError, match='需要数字'):
        screener.normalize_spec({
            'conditions': [{'field': 'last', 'op': 'gt', 'value': 'abc'}],
        })


def _desk():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk._quote_cache = {}
    desk._last_rows = {
        'SHFE.rb2610': _row('SHFE.rb2610', '螺纹钢2610', 3500, 1.5, 200),
        'DCE.au2612': _row('DCE.au2612', '沪金2612', 450, -2.0, 500),
        'SSE.600000': _row('SSE.600000', '浦发银行', 10.0, 3.0, 1000),
        'BINANCE.BTCUSDT': _row(
            'BINANCE.BTCUSDT', 'BTC/USDT', 60000, 5.0, 100),
    }
    desk.filter = {'market': 'futures', 'type': 'FUT',
                   'exchange': 'SHFE', 'text': ''}
    desk._cached_rows = lambda allow_stale=True: []
    desk._screener_busy = False
    desk._screener_results = []
    desk._screener_progress = {}
    desk._screener_progress_at = 0.0
    desk._screener_job_id = 0
    desk._screener_cancel_event = None
    desk._screener_frame_cache = {}
    return desk


def test_screener_command_run_universe_and_export(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    desk = _desk()

    result = desk._on_screener({
        'action': 'run', 'universe': 'stocks',
        'conditions': [{'field': 'chg_pct', 'op': 'gt', 'value': 0}],
    })
    assert result['ok'] is True
    assert result['n_matched'] == 1
    assert result['rows'][0]['symbol'] == 'SSE.600000'
    patch = [item for item in desk.pushed
             if item.get('type') == 'screener'][-1]
    assert patch['cmd'] == 'screener_run'
    assert patch['result']['rows'][0]['symbol'] == 'SSE.600000'

    futures = desk._on_screener({
        'action': 'run', 'universe': 'futures',
        'conditions': [{'field': 'name', 'op': 'contains', 'value': '钢'}],
    })
    assert [row['symbol'] for row in futures['rows']] == ['SHFE.rb2610']

    export = desk._on_screener({
        'action': 'export', 'fields': ['symbol', 'chg_pct'],
    })
    assert export['ok'] is True
    lines = export['csv'].strip().splitlines()
    assert lines[0] == '代码,涨跌幅%'
    assert lines[1].startswith('SHFE.rb2610,')

    # 自选范围只保留 favorites / groups / pins 里的合约 ✓
    user_prefs.set_watch({'favorites': ['DCE.au2612']})
    watch = desk._on_screener({
        'action': 'run', 'universe': 'watch', 'conditions': [],
    })
    assert [row['symbol'] for row in watch['rows']] == ['DCE.au2612']


def test_screener_presets_roundtrip(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    desk = _desk()

    saved = desk._on_screener({
        'action': 'save', 'name': '强势',
        'spec': {'universe': 'futures', 'match': 'and',
                 'conditions': [{'field': 'chg_pct', 'op': 'gt',
                                 'value': 1}],
                 'sort': {'field': 'volume', 'desc': True}, 'limit': 50},
    })
    assert saved['ok'] is True
    preset_id = saved['item']['id']
    listed = desk._on_screener({'action': 'presets'})
    assert [item['name'] for item in listed['items']] == ['强势']
    assert listed['items'][0]['spec']['conditions'][0]['value'] == 1.0

    updated = desk._on_screener({
        'action': 'save', 'id': preset_id, 'name': '强势2',
        'spec': {'universe': 'all', 'conditions': []},
    })
    assert updated['item']['id'] == preset_id
    assert updated['item']['name'] == '强势2'
    assert len(updated['items']) == 1

    deleted = desk._on_screener({'action': 'delete', 'id': preset_id})
    assert deleted['deleted'] == preset_id
    assert desk._on_screener({'action': 'presets'})['items'] == []

    # 未运行前导出 → 明确报错且推 error 补丁 ✓
    bad = desk._on_screener({'action': 'export'})
    assert bad['ok'] is False
    assert '先运行筛选' in bad['error']


def test_screener_static_bundle_exported(tmp_path):
    desk = Desk(offline=True)
    target = Path(desk.export_static(str(tmp_path / 'static')))
    assert (target / 'desk-screener.js').is_file()
    assert (target / 'desk.html').is_file()


def test_formula_mode_aliases_and_history_fields():
    rows = [
        _row('SHFE.rb2610', '螺纹钢2610', 3500, 1.5, 2_000_000,
             ma5=12.0, ma20=10.0, rsi14=65.0),
        _row('DCE.au2612', '沪金2612', 450, -2.0, 500_000,
             ma5=9.0, ma20=10.0, rsi14=80.0),
    ]
    result = screener.run_screen(rows, {
        'mode': 'formula',
        'formula': 'pct > 0 and volume > 1e6',
    })
    assert result['n_matched'] == 1
    assert result['rows'][0]['symbol'] == 'SHFE.rb2610'

    # 历史字段参与公式 + 结果列按需带出 ✓
    hist = screener.run_screen(rows, {
        'mode': 'formula',
        'formula': 'ma5 > ma20 and rsi14 < 70',
    })
    assert hist['n_matched'] == 1
    assert hist['rows'][0]['symbol'] == 'SHFE.rb2610'
    assert {item['key'] for item in hist['fields']} >= {
        'ma5', 'ma20', 'rsi14'}
    assert hist['rows'][0]['ma5'] == 12.0

    # 条件模式也能用历史字段 + 排序字段触发历史依赖 ✓
    cond = screener.run_screen(rows, {
        'conditions': [{'field': 'ma5', 'op': 'gt', 'value': 10}],
        'sort': {'field': 'rsi14', 'desc': True},
    })
    assert cond['n_matched'] == 1
    assert screener.history_requirements(cond['spec']) == {
        'fields': ['ma5', 'rsi14'], 'lookback': 16}


def test_formula_rejects_dangerous_and_unknown_syntax():
    import pytest
    with pytest.raises(ValueError, match='公式不能为空'):
        screener.compile_formula('   ')
    with pytest.raises(ValueError, match='未知公式函数'):
        screener.compile_formula('open("/etc/passwd")')
    with pytest.raises(ValueError, match='公式无法解析'):
        screener.compile_formula('last.__class__')
    with pytest.raises(ValueError, match='未知公式变量'):
        screener.compile_formula('unknown_field > 1')
    with pytest.raises(ValueError, match='未知公式变量'):
        screener.normalize_spec({'mode': 'formula', 'formula': 'ma999 > 1'})
    with pytest.raises(ValueError, match='未知模式'):
        screener.normalize_spec({'mode': 'python'})
    with pytest.raises(ValueError, match='公式模式需要 formula'):
        screener.normalize_spec({'mode': 'formula'})

    # 函数白名单可用 ✓
    matcher = screener.compile_formula(
        'abs(pct) > 1 and round(volume / 1e6, 1) >= 1 '
        'and contains(name, "钢")')
    assert matcher({'chg_pct': -1.5, 'volume': 2_000_000,
                    'name': '螺纹钢'})
    assert not matcher({'chg_pct': 0.5, 'volume': 2_000_000,
                        'name': '螺纹钢'})
    # 缺失字段不当作 0 ✓
    assert not screener.compile_formula('last > 0')({'last': None})


def test_compute_history_fields_ma_ret_volume_rsi():
    import pytest
    pd = pytest.importorskip('pandas')
    closes = [float(value) for value in range(10, 32)]
    volumes = [100.0] * (len(closes) - 1) + [300.0]
    frame = pd.DataFrame({'close': closes, 'volume': volumes})
    out = screener.compute_history_fields(
        frame, ['ma5', 'ma20', 'ret5', 'vol_ratio5', 'rsi14'])
    assert out['ma5'] == round(sum(closes[-5:]) / 5, 6)
    assert out['ma20'] == round(sum(closes[-20:]) / 20, 6)
    assert out['ret5'] == round((closes[-1] / closes[-6] - 1) * 100, 6)
    assert out['vol_ratio5'] == 3.0
    assert out['rsi14'] == 100.0

    # 数据不足 / 缺失列 / 空输入 ✓
    short = screener.compute_history_fields(
        pd.DataFrame({'close': [1.0, 2.0]}), ['ma5'])
    assert short['ma5'] is None
    assert screener.compute_history_fields(None, ['ma5']) == {}
    assert screener.compute_history_fields(
        pd.DataFrame({'low': [1.0]}), ['ma5']) == {}

    # 行列表 / dict 也可接受 ✓
    rows = [{'close': value} for value in closes]
    assert screener.compute_history_fields(rows, ['ma5'])['ma5'] == round(
        sum(closes[-5:]) / 5, 6)
    assert screener.compute_history_fields(
        {'close': closes}, ['ma5'])['ma5'] == round(
            sum(closes[-5:]) / 5, 6)


def _desk_s2(tmp_path, monkeypatch):
    import pytest
    pd = pytest.importorskip('pandas')
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    desk = _desk()
    closes = [float(value) for value in range(10, 32)]
    frame = pd.DataFrame({'close': closes,
                          'volume': [100.0] * len(closes)})
    desk._screener_test_frames = {
        symbol: frame for symbol in desk._last_rows}
    return desk, closes


def test_screener_history_background_job_progress(tmp_path, monkeypatch):
    import time
    desk, closes = _desk_s2(tmp_path, monkeypatch)
    started = desk._on_screener({
        'action': 'run', 'mode': 'formula',
        'formula': 'ma5 > ma20 and rsi14 >= 100',
        'universe': 'all',
    })
    assert started['ok'] is True
    assert started['started'] is True
    assert started['n_total'] == 4
    job_id = started['job_id']
    assert {item['key'] for item in started['fields']} >= {
        'ma5', 'ma20', 'rsi14'}

    deadline = time.time() + 5.0
    while time.time() < deadline and (
            not desk._screener_results or desk._screener_busy):
        time.sleep(0.01)
    assert desk._screener_results
    desk._drain_screener_results()
    runs = [item for item in desk.pushed
            if item.get('type') == 'screener'
            and item.get('cmd') == 'screener_run']
    assert runs
    result = runs[-1]['result']
    assert result['ok'] is True
    assert result['n_matched'] == 4
    assert result['rows'][0]['ma5'] == round(sum(closes[-5:]) / 5, 6)
    assert result['rows'][0]['rsi14'] == 100.0

    desk._screener_progress_step()
    steps = [item for item in desk.pushed
             if item.get('type') == 'screener_progress']
    assert steps
    assert steps[-1]['finished'] is True
    assert steps[-1]['job_id'] == job_id
    assert steps[-1]['total'] == 4
    assert steps[-1]['done'] == 4
    assert desk._screener_busy is False


def test_screener_history_background_job_cancel(tmp_path, monkeypatch):
    import threading
    import time

    from minibt.desk import screener as _scr
    desk, _closes = _desk_s2(tmp_path, monkeypatch)
    entered = threading.Event()
    original = _scr.compute_history_fields

    def slow(frame_arg, fields):
        entered.set()
        time.sleep(0.2)
        return original(frame_arg, fields)

    monkeypatch.setattr(_scr, 'compute_history_fields', slow)
    started = desk._on_screener({
        'action': 'run', 'mode': 'formula',
        'formula': 'ma5 > ma20', 'universe': 'all',
    })
    assert started['started'] is True
    assert entered.wait(2.0), '后台历史扫描未开始'
    cancelled = desk._on_screener({'action': 'cancel'})
    assert cancelled['ok'] is True
    assert cancelled['cancelling'] is True
    assert cancelled['job_id'] == started['job_id']

    deadline = time.time() + 5.0
    while time.time() < deadline and (
            not desk._screener_results or desk._screener_busy):
        time.sleep(0.01)
    assert desk._screener_results
    desk._drain_screener_results()
    runs = [item for item in desk.pushed
            if item.get('type') == 'screener'
            and item.get('cmd') == 'screener_run']
    result = runs[-1]['result']
    assert result['ok'] is True
    assert result['cancelled'] is True
    assert result['n_scanned'] < started['n_total']
    assert any('已取消' in str(text) for text in result['warnings'])


def test_script_mode_sandbox_and_talyx_forms():
    rows = [
        _row('SHFE.rb2610', '螺纹钢2610', 3500, 1.5, 2_000_000),
        _row('DCE.au2612', '沪金2612', 450, -2.0, 500_000),
    ]
    result = screener.run_screen(rows, {
        'mode': 'script',
        'script': 'def screen(m):\n'
                  '    return (m.get("chg_pct") or 0) > 0 '
                  'and (m.get("volume") or 0) > 1e6',
    })
    assert result['n_matched'] == 1
    assert result['rows'][0]['symbol'] == 'SHFE.rb2610'

    # Talyx 风格 SCREEN = "..." 复用安全公式解析器 ✓
    formula_script = 'SCREEN = "pct > 0 and volume > 1e6"'
    info = screener.validate_script(formula_script)
    assert info['kind'] == 'formula'
    formula_result = screener.run_screen(rows, {
        'mode': 'script', 'script': formula_script,
    })
    assert [row['symbol'] for row in formula_result['rows']] == [
        'SHFE.rb2610']

    # 脚本引用的历史字段进入依赖声明 ✓
    history_script = (
        'def screen(m):\n'
        '    ma5 = m.get("ma5")\n'
        '    ma20 = m.get("ma20")\n'
        '    return ma5 is not None and ma20 is not None and ma5 > ma20')
    spec = screener.normalize_spec({
        'mode': 'script', 'script': history_script})
    assert screener.history_requirements(spec) == {
        'fields': ['ma20', 'ma5'], 'lookback': 20}


def test_script_rejects_dangerous_constructs():
    import pytest
    cases = [
        ('import os\ndef screen(m): return True', '禁止导入模块'),
        ('from os import path\ndef screen(m): return True', '禁止导入模块'),
        ('def screen(m):\n    return open("x")', '禁止使用名称'),
        ('def screen(m):\n    return m.__class__', '禁止访问属性'),
        ('def screen(m):\n    return "{}".format(m)', '禁止访问属性'),
        ('class X:\n    pass\ndef screen(m): return True', '禁止类'),
        ('def screen(m):\n    return eval("1")', '禁止使用名称'),
        ('def screen(m):\n    with open("x") as f: pass',
         '禁止文件'),
    ]
    for script, pattern in cases:
        with pytest.raises(ValueError, match=pattern):
            screener.validate_script(script)
    with pytest.raises(ValueError, match='脚本不能为空'):
        screener.validate_script('   ')
    with pytest.raises(ValueError, match='需要定义 screen'):
        screener.validate_script('x = 1')
    with pytest.raises(ValueError, match='脚本模式需要 script'):
        screener.normalize_spec({'mode': 'script'})


def test_script_timeout_killed():
    import time

    import pytest
    rows = [_row('SHFE.rb2610', '螺纹钢2610', 3500, 1.5, 200)]
    started = time.monotonic()
    with pytest.raises(ValueError, match='超时'):
        screener.run_screen(rows, {
            'mode': 'script',
            'script': 'def screen(m):\n    while True:\n        pass',
            'script_timeout': 0.3,
        })
    assert time.monotonic() - started < 5.0


def test_columns_config_and_field_catalog():
    import pytest
    rows = [
        _row('SHFE.rb2610', '螺纹钢2610', 3500, 1.5, 200),
        _row('DCE.au2612', '沪金2612', 450, 2.0, 500),
    ]
    result = screener.run_screen(rows, {
        'conditions': [{'field': 'chg_pct', 'op': 'gt', 'value': 0}],
        'columns': ['name', 'chg_pct', 'ma5'],
        'sort': {'field': 'chg_pct', 'desc': True},
    })
    assert [item['key'] for item in result['fields']] == [
        'symbol', 'name', 'chg_pct', 'ma5']
    assert set(result['rows'][0]) == {
        'symbol', 'name', 'chg_pct', 'ma5'}
    assert screener.history_requirements(result['spec'])['fields'] == ['ma5']
    with pytest.raises(ValueError, match='未知结果列字段'):
        screener.normalize_spec({
            'conditions': [], 'columns': ['not_a_field']})
    catalog = screener.catalog()
    assert {group['key'] for group in catalog['field_groups']} == {
        'quote', 'history'}
    assert 'ma5' in catalog['field_groups'][1]['fields']
    assert catalog['script_examples']['screen'].startswith('def screen')
    assert catalog['default_columns'][0] == 'symbol'


def test_screener_preset_keeps_script_and_columns(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    desk = _desk()
    saved = desk._on_screener({
        'action': 'save', 'name': '脚本列',
        'spec': {
            'mode': 'script',
            'script': 'SCREEN = "pct > 0"',
            'script_timeout': 2.5,
            'columns': ['name', 'chg_pct'],
        },
    })
    assert saved['ok'] is True
    spec = saved['item']['spec']
    assert spec['mode'] == 'script'
    assert spec['script_timeout'] == 2.5
    assert spec['columns'] == ['symbol', 'name', 'chg_pct']
    listed = desk._on_screener({'action': 'presets'})
    assert listed['items'][0]['spec']['script'] == 'SCREEN = "pct > 0"'


def test_screener_command_script_background(tmp_path, monkeypatch):
    import time

    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    desk = _desk()
    bad = desk._on_screener({
        'action': 'run', 'mode': 'script', 'script': 'import os',
    })
    assert bad['ok'] is False
    assert '禁止导入模块' in bad['error']

    started = desk._on_screener({
        'action': 'run', 'mode': 'script',
        'script': 'def screen(m):\n'
                  '    return (m.get("chg_pct") or 0) > 2',
        'universe': 'all',
    })
    assert started['ok'] is True
    assert started['started'] is True
    deadline = time.time() + 10.0
    while time.time() < deadline and (
            not desk._screener_results or desk._screener_busy):
        time.sleep(0.01)
    assert desk._screener_results
    desk._drain_screener_results()
    runs = [item for item in desk.pushed
            if item.get('type') == 'screener'
            and item.get('cmd') == 'screener_run']
    result = runs[-1]['result']
    assert result['ok'] is True
    assert {row['symbol'] for row in result['rows']} == {
        'SSE.600000', 'BINANCE.BTCUSDT'}
    desk._screener_progress_step()
    steps = [item for item in desk.pushed
             if item.get('type') == 'screener_progress']
    assert steps
    assert steps[-1]['phase'] == '脚本扫描'
    assert steps[-1]['finished'] is True


def test_desk_screener_tool_wrapper(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    from minibt.desk import tools
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    monkeypatch.setattr(tools, 'AUDIT_FILE',
                        str(tmp_path / 'audit.jsonl'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    desk = _desk()

    catalog = json.loads(tools.call('desk_screener', {}, desk))
    assert catalog['ok'] is True
    assert any(item['key'] == 'chg_pct' for item in catalog['fields'])

    # 条件也支持传 JSON 字符串（部分客户端只会发字符串）✓
    run = json.loads(tools.call('desk_screener', {
        'action': 'run', 'universe': 'stocks',
        'conditions': '[{"field":"chg_pct","op":"gt","value":0}]',
        'sort': 'chg_pct', 'desc': True,
        'columns': ['name', 'chg_pct'],
    }, desk))
    assert run['ok'] is True
    assert run['n_matched'] == 1
    assert run['rows'][0]['symbol'] == 'SSE.600000'
    assert set(run['rows'][0]) == {'symbol', 'name', 'chg_pct'}

    exported = json.loads(tools.call('desk_screener', {
        'action': 'export', 'fields': ['symbol', 'chg_pct'],
    }, desk))
    assert exported['ok'] is True
    assert exported['csv'].startswith('代码,涨跌幅%')

    saved = json.loads(tools.call('desk_screener', {
        'action': 'save', 'name': '强势',
        'mode': 'formula', 'formula': 'pct > 0',
        'universe': 'stocks',
    }, desk))
    assert saved['ok'] is True
    assert saved['item']['name'] == '强势'
    assert saved['item']['spec']['formula'] == 'pct > 0'
    presets = json.loads(tools.call(
        'desk_screener', {'action': 'presets'}, desk))
    assert [item['name'] for item in presets['items']] == ['强势']

    deleted = json.loads(tools.call('desk_screener', {
        'action': 'delete', 'id': saved['item']['id'],
    }, desk))
    assert deleted['ok'] is True
    assert deleted['deleted'] == saved['item']['id']

    bad = json.loads(tools.call('desk_screener', {
        'action': 'run', 'mode': 'bogus',
    }, desk))
    assert bad['ok'] is False
    assert '未知模式' in bad['error']
