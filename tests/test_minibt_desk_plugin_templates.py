# coding: utf-8
"""G13：适配器 / 策略 / 指标贡献模板与夹具的本地校验。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from minibt import BtIndicator, Strategy
from minibt.desk import adapter_template as at
from minibt.desk import feeds as feeds_mod
from minibt.desk import plugin_templates as pt


ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_validate_all_templates_and_fixtures():
    result = pt.validate_all_templates()
    assert result['ok'] is True, result['errors']
    assert set(result['templates']) == {'adapter', 'strategy', 'indicator'}
    assert all(row['ok'] for row in result['templates'].values())
    assert 'sample_ohlcv.csv' in result['fixtures']
    assert 'adapter_spec.json' in result['fixtures']
    # 模板完整 + manifest 字段
    strategy = result['templates']['strategy']['manifest']
    assert strategy['id'] == 'strategy.template_ma_cross'
    assert strategy['type'] == 'strategy'
    indicator = result['templates']['indicator']['manifest']
    assert indicator['id'] == 'indicator.template_sma'
    assert indicator['type'] == 'indicator'
    adapter = result['templates']['adapter']['manifest']
    assert adapter['id'] == 'template_feed'
    assert adapter['read_only'] is True
    assert adapter['currency'] == 'CNY'


def test_template_adapter_loads_and_behaves_read_only():
    files = pt.template_files('adapter')
    module = _load_module('_template_minimal_feed',
                          Path(files['minimal_feed.py']))
    feed = module.MinimalFeed(None)
    assert isinstance(feed, feeds_mod.BaseFeed)
    assert feed.kind == 'template_feed'
    assert feed.supports_trade is False
    assert feed.available() is False
    assert feed.quotes(['DCE.v2701']) == {}
    assert feed.contracts('FUT') == []
    assert feed.spec('DCE.v2701') == {}
    assert feed.klines('DCE.v2701', 60, 100) is None
    assert feed.warm() is None
    feed.close()
    assert feed.api is None
    # manifest 可直接通过 adapter_template 校验 + 注册 session
    spec = json.loads(Path(files['adapter.json']).read_text(encoding='utf-8'))
    checked = at.validate_adapter_spec(spec)
    assert checked['ok'] is True
    registered = at.register_adapter_sessions(spec)
    assert registered['ok'] is True


def test_template_strategy_and_indicator_import_and_bases():
    strategy_files = pt.template_files('strategy')
    strategy_mod = _load_module('_template_ma_cross',
                                Path(strategy_files['ma_cross.py']))
    cls = strategy_mod.TemplateMaCross
    assert issubclass(cls, Strategy)
    assert 'length1' in cls.params and 'length2' in cls.params
    assert callable(getattr(cls, 'next'))
    indicator_files = pt.template_files('indicator')
    indicator_mod = _load_module('_template_sma',
                                 Path(indicator_files['sma.py']))
    icls = indicator_mod.TemplateSma
    assert issubclass(icls, BtIndicator)
    assert icls.lines == ('sma',)
    assert icls.params == {'length': 20}
    assert icls.overlap is True
    assert callable(indicator_mod.template_sma)
    import pandas as pd
    frame = pd.DataFrame({'close': [1.0, 2.0, 3.0, 4.0, 5.0]})
    out = indicator_mod.template_sma(frame, length=3)
    assert out.name == 'sma'
    assert bool(pd.isna(out.iloc[0])) and bool(pd.isna(out.iloc[1]))
    assert [round(float(value), 2) for value in out.iloc[2:]] == [2.0, 3.0, 4.0]


def test_template_fixture_csv_columns():
    fixtures = pt.fixture_files()
    text = Path(fixtures['sample_ohlcv.csv']).read_text(encoding='utf-8')
    header = text.splitlines()[0].split(',')
    assert header == ['datetime', 'open', 'high', 'low', 'close', 'volume']
    assert len(text.splitlines()) == 6
    spec = json.loads(Path(fixtures['adapter_spec.json']).read_text(
        encoding='utf-8'))
    assert at.validate_adapter_spec(spec)['ok'] is True


def test_validation_detects_broken_templates(tmp_path):
    base = tmp_path / 'templates'
    bad_adapter = base / 'adapter'
    bad_adapter.mkdir(parents=True)
    (bad_adapter / 'adapter.json').write_text(json.dumps({
        'id': 'Bad Id!', 'kind': 'nope', 'markets': [],
        'timezone': 'Bad/Zone', 'currency': '',
        'capabilities': [],
    }), encoding='utf-8')
    (bad_adapter / 'minimal_feed.py').write_text(
        'class MinimalFeed:\n    pass\n', encoding='utf-8')
    result = pt.validate_plugin_template('adapter', str(base))
    assert result['ok'] is False
    assert any('id' in item for item in result['errors'])
    bad_strategy = base / 'strategy'
    bad_strategy.mkdir(parents=True)
    (bad_strategy / 'manifest.json').write_text(json.dumps({
        'id': 'strategy.bad', 'type': 'indicator', 'api_version': '0.9',
    }), encoding='utf-8')
    (bad_strategy / 'ma_cross.py').write_text(
        'class TemplateMaCross:\n    pass\n', encoding='utf-8')
    bad = pt.validate_plugin_template('strategy', str(base))
    assert bad['ok'] is False
    assert any('不兼容' in item or 'type=' in item for item in bad['errors'])
    assert any('Strategy' in item for item in bad['errors'])


def test_check_plugin_templates_cli(tmp_path, capsys):
    script = ROOT / 'minibt' / 'scripts' / 'check_plugin_templates.py'
    module = _load_module('_check_plugin_templates', script)
    assert module.main([]) == 0
    out = capsys.readouterr().out
    assert 'OK   template/adapter' in out
    assert 'OK   fixture/sample_ohlcv.csv' in out
    assert module.main(['--json']) == 0
    data = json.loads(capsys.readouterr().out)
    assert data['ok'] is True
    assert module.main(['--base-dir', str(tmp_path / 'empty')]) == 1
    assert 'FAIL' in capsys.readouterr().out
    checklist = (ROOT / 'minibt' / 'contrib' / 'REVIEW_CHECKLIST.md').read_text(
        encoding='utf-8')
    for token in ('BaseFeed', 'api_version', 'check_plugin_templates.py',
                  'credentials'):
        assert token in checklist
