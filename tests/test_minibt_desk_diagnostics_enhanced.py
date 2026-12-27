# coding: utf-8
"""诊断包增强：数据质量 / MCP / AI 模型脱敏 / 性能摘要 / 可读 summary ✓"""
from __future__ import annotations

import json
import os
import zipfile

import pandas as pd

from minibt.desk import diagnostics


def _frame(times, cycle=60):
    return pd.DataFrame({
        'datetime': [int(t * 1e9) for t in times],
        'duration': [cycle] * len(times),
        'open': [100.0] * len(times), 'high': [101.0] * len(times),
        'low': [99.0] * len(times), 'close': [100.0] * len(times),
        'volume': [10.0] * len(times),
    })


class _Recovery:
    def events(self):
        return [{
            'id': 'futures-1', 'kind': 'futures', 'label': '期货（天勤）',
            'status': 'recovered', 'attempts': 2, 'duration_seconds': 12.5,
            'reason': '网络断开', 'error': 'password=topsecret',
            'compensation': {'status': 'done', 'pages': 1,
                             'filled_bars': 3, 'gap_before': 1,
                             'gap_after': 0},
        }]

    def status(self):
        return {'events_count': 1, 'queue': 0, 'active': {},
                'compensation': [{'status': 'done', 'filled_bars': 3}]}


class _Desk:
    def __init__(self):
        self.feeds = []
        self.tabs = {
            'sample_btc_daily': {
                'cycle': 60, '_last_frame': (
                    'sample_btc_daily', 60,
                    _frame([1700000000, 1700000060])),
            },
        }
        self._log_lines = [
            '普通日志一行',
            '调用 MCP token=super-secret-value 失败，Authorization: Bearer abc.def',
        ]
        self._strat_jobs = {}
        self._feed_health = {}

    def market_map(self):
        return {'offline': True, 'futures': False}

    def _feed_health_snapshot(self):
        return [{'kind': 'futures', 'label': '期货（天勤）',
                 'state': 'live', 'available': True, 'reason': ''},
                {'kind': 'stocks', 'label': '股票（FutuOpenD）',
                 'state': 'failed', 'available': False,
                 'reason': 'OpenD 已关闭'}]

    def _feed_recovery_manager(self):
        return _Recovery()

    def perf_report(self):
        return {
            'uptime_s': 123.4,
            'stats': {
                'tick.total': {'count': 10, 'p50_ms': 20, 'p95_ms': 60,
                               'p99_ms': 90, 'max_ms': 120},
                'tick.klines': {'count': 10, 'p50_ms': 10, 'p95_ms': 40,
                                'p99_ms': 70, 'max_ms': 95},
            },
            'client': {
                'fcp_ms': 500,
                'chunks': [{'name': 'desk.js', 'avg_ms': 30,
                            'max_ms': 60}],
            },
        }


def test_mask_strings_and_env_proxy_preserved(tmp_path, monkeypatch):
    masked = diagnostics.mask({
        'password': 'p',
        'logs': ['password=abc token: xyz Bearer zzz'],
        'url': 'http://secret-proxy:1',
    })
    assert masked['password'] == '***'
    assert 'abc' not in masked['logs'][0]
    assert 'xyz' not in masked['logs'][0]
    assert 'zzz' not in masked['logs'][0]
    assert 'password=***' in masked['logs'][0]
    assert masked['url'] == 'http://secret-proxy:1'
    monkeypatch.setenv('MINIBT_DESK_CRYPTO_PROXY', 'http://secret-proxy:1')
    data = diagnostics.collect(None)
    assert data['env']['MINIBT_DESK_CRYPTO_PROXY'] == 'http://secret-proxy:1'


def test_collect_includes_quality_mcp_models_packages_perf(tmp_path, monkeypatch):
    mcp = tmp_path / 'mcp.json'
    mcp.write_text(json.dumps({
        'servers': {
            'minibt-desk': {
                'command': 'python', 'args': ['-m', 'minibt.desk.mcp'],
                'env': {'MINIBT_TOKEN': 'mcp-secret-token',
                        'API_KEY': 'key-secret'},
            },
        },
    }), encoding='utf-8')
    models = tmp_path / 'models.json'
    models.write_text(json.dumps({
        'providers': {
            'deepseek': {'apiKey': 'sk-secret-key',
                         'baseUrl': 'https://api.deepseek.com'},
        },
        'current': 'deepseek',
    }), encoding='utf-8')
    monkeypatch.setattr(diagnostics, 'MCP_CONFIG_FILE', str(mcp))
    monkeypatch.setattr(diagnostics, 'AI_MODELS_FILE', str(models))

    desk = _Desk()
    data = diagnostics.collect(desk)
    assert data['version']
    assert isinstance(data['packages'], dict) and data['packages']
    # MCP / AI 配置存在且密钥脱敏
    assert data['mcp_config']['servers']['minibt-desk']['env']['MINIBT_TOKEN'] == '***'
    assert data['mcp_config']['servers']['minibt-desk']['env']['API_KEY'] == '***'
    assert data['ai_models']['providers']['deepseek']['apiKey'] == '***'
    # 日志字符串也脱敏
    assert 'super-secret-value' not in ' '.join(data['logs'])
    assert 'abc.def' not in ' '.join(data['logs'])
    assert 'token=***' in ' '.join(data['logs'])
    # 数据质量
    rows = data['data_quality']
    assert rows and rows[0]['symbol'] == 'sample_btc_daily'
    assert rows[0]['quality']['kind'] == 'synthetic'
    assert rows[0]['quality']['synthetic'] is True
    # 性能摘要
    summary = data['perf_summary']
    assert summary['ok'] is True
    assert summary['tick']['total']['p99_ms'] == 90
    names = [row['name'] for row in summary['tick']['slowest']]
    assert 'tick.total' in names and 'tick.klines' in names
    assert names[0] == 'tick.total'
    # 断线事件
    assert data['feed_outages'][0]['compensation']['filled_bars'] == 3
    assert data['feed_recovery']['events_count'] == 1


def test_export_bundle_contains_enriched_files_and_no_secrets(
        tmp_path, monkeypatch):
    mcp = tmp_path / 'mcp.json'
    mcp.write_text(json.dumps({
        'servers': {'s': {'env': {'TOKEN': 'mcp-secret'}}},
    }), encoding='utf-8')
    models = tmp_path / 'models.json'
    models.write_text(json.dumps({
        'providers': {'p': {'apiKey': 'sk-secret'}},
    }), encoding='utf-8')
    monkeypatch.setattr(diagnostics, 'MCP_CONFIG_FILE', str(mcp))
    monkeypatch.setattr(diagnostics, 'AI_MODELS_FILE', str(models))
    monkeypatch.setattr(diagnostics, 'CRASH_DIR', str(tmp_path / 'crash'))
    monkeypatch.setattr(diagnostics, 'DIAG_DIR', str(tmp_path / 'diag'))
    os.makedirs(diagnostics.CRASH_DIR)
    (tmp_path / 'crash' / 'crash-1.log').write_text('boom', encoding='utf-8')
    desk = _Desk()
    target = diagnostics.export_bundle(desk)
    assert os.path.isfile(target)
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
        assert {
            'diagnostics.json', 'desk-log.txt', 'perf.json',
            'perf-summary.txt', 'summary.txt', 'feed-health.json',
            'feed-outages.json', 'data-quality.json', 'mcp-config.json',
            'ai-models.json', 'crash/crash-1.log',
        } <= names
        summary_text = archive.read('summary.txt').decode('utf-8')
        assert 'minibt desk 诊断包摘要' in summary_text
        assert '数据质量：' in summary_text
        assert '行情源状态：' in summary_text
        assert '最近断线事件' in summary_text
        assert '依赖版本：' in summary_text
        assert 'tick.klines' in archive.read('perf-summary.txt').decode('utf-8')
        payload = json.loads(archive.read('diagnostics.json'))
        assert payload['packages']
        assert payload['data_quality'][0]['quality']['kind'] == 'synthetic'
        # 整个 zip 内不出现明文密钥
        for name in names:
            raw = archive.read(name).decode('utf-8', errors='ignore')
            assert 'mcp-secret-token' not in raw
            assert 'super-secret-value' not in raw
            assert 'sk-secret-key' not in raw
            assert 'abc.def' not in raw


def test_diagnostics_export_command_has_open_file_and_folder_actions(
        tmp_path, monkeypatch):
    from minibt.desk.app import Desk

    target = tmp_path / 'diag.zip'

    def fake_export(desk, path=''):
        target.write_bytes(b'zip')
        return str(target)

    monkeypatch.setattr(diagnostics, 'export_bundle', fake_export)
    desk = Desk(offline=True, log_to_stdout=False)
    desk.log_to_ui = False
    sent = []
    desk.sender = sent.append
    desk._booted = True
    desk._on_diagnostics_export({})
    script = '\n'.join(str(item) for item in sent)
    assert '诊断包已导出' in script
    assert 'open_export' in script
    assert '打开文件夹' in script
    desk.close()
