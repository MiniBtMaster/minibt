"""A5：指标 / 策略脚本保存前预检 + 合成数据冒烟。"""
from __future__ import annotations

import pathlib
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _good_indicator() -> str:
    return (
        'def demo_indicator(frame, length: int = 5):\n'
        '    return frame["close"].rolling(int(length)).mean()\n'
    )


def _good_strategy() -> str:
    return (
        'from minibt import Strategy\n'
        '\n'
        'class DemoStrategy(Strategy):\n'
        '    params = dict(size=1)\n'
        '\n'
        '    def __init__(self):\n'
        '        self.kline = self.get_kline()\n'
        '        self.ma = self.kline.close.rolling(5).mean()\n'
        '\n'
        '    def next(self):\n'
        '        return None\n'
    )


def test_synthetic_frame_is_deterministic():
    pf = pytest.importorskip('minibt.desk.indicator_preflight')
    first = pf.synthetic_frame(60)
    second = pf.synthetic_frame(60)
    assert len(first) == 60
    for column in ('datetime', 'open', 'high', 'low', 'close', 'volume'):
        assert column in first.columns
    assert first['close'].tolist() == second['close'].tolist()
    assert (first['high'] >= first['low']).all()


def test_good_indicator_and_strategy_pass():
    pf = pytest.importorskip('minibt.desk.indicator_preflight')
    good = pf.preflight_source(_good_indicator(), 'demo_indicator.py',
                               kind='indicator')
    assert good['ok'] is True, good
    assert good['stage'] == 'smoke'
    assert good['smoke']['ran'] is True
    assert good['smoke']['items'] >= 1

    strategy = pf.preflight_source(_good_strategy(), 'demo_strategy.py',
                                   kind='strategy')
    assert strategy['ok'] is True, strategy
    assert strategy['smoke']['ran'] is True


def test_syntax_and_dangerous_calls_are_rejected():
    pf = pytest.importorskip('minibt.desk.indicator_preflight')
    bad_syntax = pf.preflight_source('def calc(df):\n    return (\n',
                                     'bad.py', kind='indicator')
    assert bad_syntax['ok'] is False
    assert bad_syntax['stage'] == 'syntax'
    assert bad_syntax['line'] >= 1

    for source, needle in (
        ('import subprocess\n\ndef calc(df):\n    return df["close"]\n',
         'subprocess'),
        ('import os\n\ndef calc(df):\n    os.system("echo x")\n'
         '    return df["close"]\n', 'os.system'),
        ('def calc(df):\n    eval("1+1")\n    return df["close"]\n', 'eval'),
    ):
        result = pf.preflight_source(source, 'evil.py', kind='indicator')
        assert result['ok'] is False, source
        assert result['stage'] == 'ast'
        assert needle in result['error']
        assert result['line'] >= 1


def test_runtime_error_reports_line_and_missing_entry():
    pf = pytest.importorskip('minibt.desk.indicator_preflight')
    bad = pf.preflight_source(
        'def calc(df):\n    raise RuntimeError("boom")\n', 'bad.py',
        kind='indicator')
    assert bad['ok'] is False
    assert bad['stage'] == 'smoke'
    assert bad['line'] == 2
    assert 'boom' in bad['error']

    missing = pf.preflight_source('x = 1\n', 'helper.py', kind='indicator',
                                  require_entry=True)
    assert missing['ok'] is False
    assert '入口' in missing['error']

    helper = pf.preflight_source('x = 1\n', 'helper.py', kind='indicator',
                                 require_entry=False)
    assert helper['ok'] is True
    assert any('入口' in text for text in helper['warnings'])


def test_timeout_protection():
    pf = pytest.importorskip('minibt.desk.indicator_preflight')
    started = time.perf_counter()
    result = pf.preflight_source(
        'import time\n'
        'time.sleep(1.5)\n'
        'def calc(df):\n'
        '    return df["close"]\n',
        'slow.py', kind='indicator', timeout=0.2)
    elapsed = time.perf_counter() - started
    assert result['ok'] is False
    assert result['stage'] == 'timeout'
    assert elapsed < 1.2


def test_write_file_rejects_bad_personal_script(tmp_path, monkeypatch):
    pi = pytest.importorskip('minibt.desk.personal')
    monkeypatch.setattr(pi, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(pi, 'CONFIG_FILE', str(tmp_path / 'cfg.json'))
    made = pi.create_file('indicator', 'demo_ma')
    assert made['ok']

    # 危险导入：保存被拒绝，原文件内容不变 ✓
    before = pathlib.Path(made['path']).read_text(encoding='utf-8')
    bad = pi.write_file(
        made['path'],
        'import subprocess\n\ndef demo_ma(frame):\n'
        '    return frame["close"]\n')
    assert bad['ok'] is False
    assert 'subprocess' in str(bad.get('error'))
    assert pathlib.Path(made['path']).read_text(encoding='utf-8') == before

    # 运行时报错：同样被拒绝并给出行号 ✓
    boom = pi.write_file(
        made['path'],
        'def demo_ma(frame):\n    raise ValueError("bad calc")\n')
    assert boom['ok'] is False
    assert boom.get('line') == 2
    assert 'bad calc' in str(boom.get('error'))

    # 合法脚本可以保存 ✓
    good = pi.write_file(made['path'], _good_indicator())
    assert good['ok'] is True, good


def test_package_install_preflights_entry(tmp_path, monkeypatch):
    pytest.importorskip('pandas')
    packages = pytest.importorskip('minibt.desk.packages')
    personal = pytest.importorskip('minibt.desk.personal')
    import hashlib
    import json
    import zipfile

    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'personal' / 'config.json'))
    bad_source = 'def broken(frame):\n    raise RuntimeError("nope")\n'
    manifest = {
        'type': 'indicator',
        'name': 'bad-pack',
        'version': '1.0.0',
        'entry': 'broken.py',
        'files': {'broken.py': hashlib.sha256(
            bad_source.encode('utf-8')).hexdigest()},
    }
    zip_path = tmp_path / 'bad.zip'
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('broken.py', bad_source)
        zf.writestr('manifest.json', json.dumps(manifest))
    result = packages.install_package(str(zip_path), root=str(tmp_path / 'pkgs'))
    assert result['ok'] is False
    assert '预检' in str(result.get('error'))
    assert not (tmp_path / 'pkgs' / 'bad-pack').exists()
