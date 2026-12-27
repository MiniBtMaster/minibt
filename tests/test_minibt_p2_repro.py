"""P2-6 起步：研究复现清单 / 结果指纹契约。"""
from __future__ import annotations

import pandas as pd

from minibt import build_repro_manifest, verify_repro_manifest
from minibt.contracts.backtest import BacktestResult


def _result(**overrides):
    base = dict(
        equity=pd.Series([1_000_000.0, 1_000_100.0]),
        trades=pd.DataFrame(columns=[
            'symbol', 'open_index', 'close_index', 'open_time', 'close_time',
            'side', 'size', 'pnl']),
        positions=pd.DataFrame(),
        metrics={'sharpe': 1.2},
        params={'fast': 5, 'slow': 20},
        data_fingerprint='sha256:abc',
        strategy_name='DemoStrategy',
        bars=2,
        timings={'loop_ms': 1.0},
    )
    base.update(overrides)
    return BacktestResult(**base)


def test_repro_manifest_is_deterministic_and_verifiable():
    result = _result()
    first = build_repro_manifest(result)
    second = build_repro_manifest(result)
    assert first == second
    assert first['result_fingerprint'].startswith('sha256:')
    assert verify_repro_manifest(first, result)['ok'] is True
    assert result.reproducibility() == first
    assert result.verify_repro(first)['ok'] is True


def test_repro_manifest_detects_parameter_or_data_change():
    result = _result()
    manifest = result.reproducibility()
    changed_params = _result(params={'fast': 9, 'slow': 20})
    check = verify_repro_manifest(manifest, changed_params)
    assert check['ok'] is False
    assert 'params' in check['mismatches']
    changed_data = _result(data_fingerprint='sha256:changed')
    assert verify_repro_manifest(manifest, changed_data)['ok'] is False
    assert '## Data' not in result.to_markdown()
    looked = _result(lookahead={'status': 'clean', 'scope': 'code_only',
                                'findings': [{'line': 1}]},
                     data_meta={'fingerprint': 'sha256:meta',
                                'contracts': [{'symbol': 'DCE.l2609',
                                               'rows': 10,
                                               'start': '2026-01-01',
                                               'end': '2026-01-02'}]})
    text = looked.to_markdown()
    assert '## Data' in text and 'rows: 10' in text
    assert 'fingerprint: `sha256:meta`' in text
    assert 'DCE.l2609' in text and '2026-01-01' in text
    assert '## Lookahead' in text and 'status: clean' in text
    assert 'scope: code_only' in text and 'findings: 1' in text
    with_lookahead = result.reproducibility(
        lookahead={'status': 'clean', 'scope': 'code_only'},
        data_meta={'fingerprint': 'sha256:data'})
    assert with_lookahead['lookahead']['status'] == 'clean'
    assert with_lookahead['data_meta']['fingerprint'] == 'sha256:data'
    looked = _result(lookahead={'status': 'clean'})
    assert 'lookahead: <code>clean</code>' in looked.to_html()
    with_meta = _result(data_meta={'source_path': '/tmp/a.csv'})
    assert with_meta.reproducibility()['data_meta']['source_path'] == '/tmp/a.csv'
    assert with_meta.to_dict()['data_meta']['source_path'] == '/tmp/a.csv'
    from minibt import run_backtest
    from tests.test_minibt_p1_contracts import _make_trade_strategy
    with_meta_cls = _make_trade_strategy('_P2AutoMeta')
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        real = run_backtest(with_meta_cls)
    assert real.data_meta and real.data_meta['contracts']
    assert real.data_meta['contracts'][0]['fingerprint'].startswith('sha256:')
    assert real.data_meta['contracts'][0]['rows'] > 0
    assert 'data_meta:' in real.to_html()
    from tempfile import TemporaryDirectory
    from minibt import write_repro_manifest, verify_repro_manifest_file
    with TemporaryDirectory() as folder:
        path = f'{folder}/manifest.json'
        write_repro_manifest(manifest, path)
        assert verify_repro_manifest_file(path, result)['ok'] is True
        saved = result.save_repro(f'{folder}/result-repro.json')
        assert verify_repro_manifest_file(saved, result)['ok'] is True
        assert result.verify_repro_file(saved)['ok'] is True


def test_repro_payload_verify_and_cli(tmp_path, capsys):
    import json
    from minibt.experiment import verify_repro_manifest_payload
    result = _result()
    manifest = result.reproducibility()
    payload = result.to_dict()
    assert verify_repro_manifest_payload(manifest, payload)['ok'] is True
    changed = dict(payload, params={'fast': 99, 'slow': 20})
    check = verify_repro_manifest_payload(manifest, changed)
    assert check['ok'] is False and 'params' in check['mismatches']
    from minibt.cli import main
    mpath = tmp_path / 'repro.json'
    rpath = tmp_path / 'result.json'
    mpath.write_text(json.dumps(manifest), encoding='utf-8')
    rpath.write_text(json.dumps(payload), encoding='utf-8')
    assert main(['repro', 'show', str(mpath), '--json']) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown['strategy'] == 'DemoStrategy'
    assert main(['repro', 'verify', str(mpath), str(rpath), '--json']) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified['ok'] is True
