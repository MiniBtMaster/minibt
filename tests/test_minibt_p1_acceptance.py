"""P1 验收：四个契约与插件生命周期的端到端检查。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from minibt import (ChartModel, DataCatalog, PluginManifest,
                    PluginManifestError, PluginRegistry)


ROOT = Path(__file__).resolve().parents[1]


def test_p1_docs_and_examples_exist():
    docs = ROOT / 'minibt_docs' / 'docs' / 'architecture' / 'p1-contracts.md'
    assert docs.is_file()
    text = docs.read_text(encoding='utf-8')
    for keyword in ('BacktestResult', 'DataCatalog', 'ChartModel',
                    'PluginManifest', 'PerfMonitor'):
        assert keyword in text
    for name in ('indicator.json', 'feed.json', 'module.json',
                 'strategy.json', 'adapter.json'):
        path = ROOT / 'examples' / 'plugins' / name
        assert path.is_file()
        assert PluginManifest.from_dict(
            json.loads(path.read_text(encoding='utf-8'))).id


def test_p1_example_plugins_lifecycle_and_version_reject():
    registry = PluginRegistry()
    files = sorted((ROOT / 'examples' / 'plugins').glob('*.json'))
    assert len(files) == 5
    import sys
    example_dir = str(ROOT / 'examples' / 'plugins')
    sys.path.insert(0, example_dir)
    try:
        for path in files:
            manifest = PluginManifest.from_dict(
                json.loads(path.read_text(encoding='utf-8')))
            registry.register(manifest, entry=manifest.entry)
        assert registry.resolve('example.indicator.ema_cross').__name__ == 'Indicator'
        assert registry.resolve('feed.example').__name__ == 'Feed'
        assert registry.resolve('pack.example').__name__ == 'Module'
        assert registry.resolve('example.strategy.ma_cross').__name__ == 'Strategy'
        assert registry.resolve('example.executor.paper').__name__ == 'Adapter'
    finally:
        try:
            sys.path.remove(example_dir)
        except ValueError:
            pass
        sys.modules.pop('example_plugin', None)
    assert len(registry.list()) == 5
    assert {item.type for item in registry.list()} == {
        'indicator', 'data', 'module', 'strategy', 'executor'}
    manifests = list(registry.list())
    for manifest in manifests:
        assert registry.disable(manifest.id) is True
        assert registry.is_enabled(manifest.id) is False
    assert registry.list() == []
    for manifest in manifests:
        with pytest.raises(KeyError):
            registry.resolve(manifest.id)
        assert registry.enable(manifest.id) is True
    assert len(registry.list()) == 5
    for manifest in list(registry.list()):
        assert registry.uninstall(manifest.id) is True
    assert registry.list() == []
    with pytest.raises(PluginManifestError):
        registry.register(PluginManifest(
            id='example.bad', type='module', api_version='2.0'))


def test_p1_data_catalog_quality_and_contract_roundtrip(tmp_path):
    csv = tmp_path / 'quality.csv'
    csv.write_text(
        'datetime,open,high,low,close,volume\n'
        '2026-01-01 09:00:00,1,2,0.5,1.5,10\n'
        '2026-01-01 09:01:00,1.5,1.4,1.0,1.2,10\n'
        '2026-01-01 09:01:00,1.2,1.5,1.0,1.3,0\n',
        encoding='utf-8')
    report = DataCatalog().quality(str(csv))
    assert report['rows'] == 3
    assert report['duplicate_times'] == 1
    assert report['invalid_ohlc'] >= 1
    assert report['ok'] is False
    assert report['fingerprint'].startswith('sha256:')
    model = ChartModel(symbol='demo')
    assert ChartModel.from_dict(model.to_dict()).symbol == 'demo'


def test_p1_data_catalog_reads_tdx_file(tmp_path):
    import struct
    rec = struct.Struct('<iiiiifii')
    day = tmp_path / 'sh600000.day'
    day.write_bytes(
        rec.pack(20260102, 1000, 1050, 990, 1020, 100000.0, 200, 0)
        + rec.pack(20260103, 1020, 1080, 1010, 1070, 120000.0, 300, 0))
    report = DataCatalog().quality(str(day))
    assert report['rows'] == 2 and report['ok'] is True
    frame = DataCatalog().get_bars(str(day))
    assert list(frame.columns[:6]) == [
        'datetime', 'open', 'high', 'low', 'close', 'volume']
    assert float(frame['close'].iloc[-1]) == pytest.approx(10.7)


def test_p1_doctor_contracts_report():
    from minibt.doctor import collect_report
    report = collect_report()
    assert report['contracts']['py_typed'] is True
    assert report['contracts']['backtest_result'] is True
    assert report['contracts']['data_catalog'] is True
    assert report['contracts']['chart_model'] is True
    assert report['contracts']['plugins'] is True
    assert report['contracts']['logging'] is True
    json.dumps(report)


def test_p1_structured_logging_utility():
    import io
    import logging
    from minibt.logging_utils import (JsonFormatter, configure_logging,
                                      get_logger, log_event)

    stream = io.StringIO()
    logger = configure_logging(level='INFO', json_format=True, stream=stream,
                               name='minibt.p1_structured_logging_check')
    assert isinstance(logger.handlers[0].formatter, JsonFormatter)
    assert logger.handlers[0].stream is stream

    # log_event 自身：事件名 + 业务字段完整写入 LogRecord.extra
    captured = {}

    class _Capture:
        def log(self, level, message, extra=None):
            captured.update({'level': level, 'message': message,
                             'extra': extra or {}})

    log_event(_Capture(), 'p1_structured_logging_check', bars=100, loop_ms=1.5)
    assert captured['message'] == 'p1_structured_logging_check'
    assert captured['extra']['event'] == 'p1_structured_logging_check'
    assert captured['extra']['fields'] == {'bars': 100, 'loop_ms': 1.5}

    # JsonFormatter：事件名 + 字段序列化为单行 JSON
    record = logging.LogRecord(
        'minibt.test', logging.INFO, __file__, 1,
        'p1_structured_logging_check', (), None)
    record.event = 'p1_structured_logging_check'
    record.fields = {'bars': 100, 'loop_ms': 1.5}
    payload = json.loads(JsonFormatter().format(record))
    assert payload['event'] == 'p1_structured_logging_check'
    assert payload['bars'] == 100 and payload['loop_ms'] == 1.5
    # 配置出来的 logger 可正常返回（handler 绑定到传入 stream）
    assert get_logger('minibt.p1_structured_logging_check') is logger


def test_p1_optuna_process_cancel_event_subprocess(tmp_path):
    import subprocess
    import sys
    script = tmp_path / 'optuna_cancel_case.py'
    script.write_text(
        'import sys, contextlib, io\n'
        f'sys.path.insert(0, {str(ROOT)!r})\n'
        'from minibt import Bt, Config, LocalDatas, Strategy\n'
        'class _CancelAfterOne:\n'
        '    def __init__(self): self.calls = 0\n'
        '    def is_set(self):\n'
        '        self.calls += 1\n'
        '        return self.calls >= 3\n'
        'class S(Strategy):\n'
        '    config = Config(print_account=False, pprint=False, islog=False,\n'
        '                    islogorder=False, take_time=False)\n'
        '    params = dict(a=1)\n'
        '    def __init__(self):\n'
        '        self.data = self.get_kline(LocalDatas.l2609_60)\n'
        '    def next(self):\n'
        '        i = int(self.data.btindex)\n'
        '        if i == 100: self.data.buy()\n'
        '        elif i == 150: self.data.sell()\n'
        'if __name__ == "__main__":\n'
        '    event = _CancelAfterOne()\n'
        '    with contextlib.redirect_stdout(io.StringIO()):\n'
        '        bt = Bt(auto=False).addstrategy(S).optstrategy(\n'
        '            target="final_equity", weights=1.,\n'
        '            opconfig=({"n_trials": 4, "n_jobs": 2, "process": True,\n'
        '                       "show_progress_bar": False,\n'
        '                       "cancel_event": event},\n'
        '                      {"sampler": "TPESampler", "logging": False,\n'
        '                       "study_name": "pytest_cancel"}),\n'
        '            op_method="optuna", show_bar=False, a=[1, 2])\n'
        '        bt.run(isplot=False)\n'
        '    print("TRIALS", len(bt.op_study.trials),\n'
        '          "FINISHED", len(bt.op_study.best_trials))\n',
        encoding='utf-8')
    proc = subprocess.run([sys.executable, str(script)], cwd=str(ROOT),
                          capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=120)
    assert proc.returncode == 0, proc.stderr[-1200:]
    import re
    match = re.search(r'TRIALS (\d+) FINISHED (\d+)', proc.stdout)
    assert match is not None, (proc.stdout, proc.stderr)
    assert int(match.group(1)) < 4 and int(match.group(2)) >= 1
