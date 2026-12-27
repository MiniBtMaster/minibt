# -*- coding: utf-8 -*-
"""研究可复现清单（P2-6 起步）：参数 + 数据指纹 + 结果指纹 + 可选 lookahead 报告。"""
from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np
import pandas as pd

__all__ = ['build_repro_manifest', 'verify_repro_manifest',
           'verify_repro_manifest_payload', 'verify_repro_artifacts',
           'format_repro_report', 'lookahead_report_markdown',
           'write_repro_manifest', 'load_repro_manifest',
           'verify_repro_manifest_file', 'run_lookahead_for_file',
           'result_fingerprint']


def _digest_json(payload: Any) -> str:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), default=str)
    return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()


def _series_digest(values) -> str:
    try:
        arr = np.asarray(values, dtype='float64').reshape(-1)
    except Exception:                                            # noqa: BLE001
        arr = np.asarray([], dtype='float64')
    arr = np.round(arr, 8)
    return 'sha256:' + hashlib.sha256(arr.tobytes()).hexdigest()


def _frame_digest(frame) -> str:
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return _digest_json([])
    try:
        text = frame.to_csv(index=False, float_format='%.8f',
                            date_format='%Y-%m-%d %H:%M:%S')
        return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()
    except Exception:                                            # noqa: BLE001
        return _digest_json(frame.astype(str).to_dict(orient='records'))


def result_fingerprint(result) -> str:
    """结果指纹：参数 + 数据指纹 + 交易/权益摘要（同输入同结果稳定）✓"""
    metrics = {str(key): round(float(value), 8)
               for key, value in sorted((result.metrics or {}).items())}
    payload = {
        'strategy': str(getattr(result, 'strategy_name', '') or ''),
        'bars': int(getattr(result, 'bars', 0) or 0),
        'params': dict(getattr(result, 'params', {}) or {}),
        'data_fingerprint': str(getattr(result, 'data_fingerprint', '') or ''),
        'metrics': metrics,
        'trade_count': int(getattr(result, 'trade_count', 0) or 0),
        'equity_digest': _series_digest(getattr(result, 'equity', [])),
        'trades_digest': _frame_digest(getattr(result, 'trades', None)),
    }
    return _digest_json(payload)


def build_repro_manifest(result, *, lookahead: dict | None = None,
                         data_meta: dict | None = None) -> dict:
    """从 BacktestResult 构建可序列化的复现清单 ✓"""
    import minibt
    metrics = {str(key): round(float(value), 8)
               for key, value in sorted((result.metrics or {}).items())}
    manifest = {
        'schema': 1,
        'minibt_version': str(getattr(minibt, '__version__', '?')),
        'strategy': str(getattr(result, 'strategy_name', '') or ''),
        'bars': int(getattr(result, 'bars', 0) or 0),
        'params': dict(getattr(result, 'params', {}) or {}),
        'data_fingerprint': str(getattr(result, 'data_fingerprint', '') or ''),
        'metrics': metrics,
        'timings': dict(getattr(result, 'timings', {}) or {}),
        'trade_count': int(getattr(result, 'trade_count', 0) or 0),
        'equity_digest': _series_digest(getattr(result, 'equity', [])),
        'trades_digest': _frame_digest(getattr(result, 'trades', None)),
        'result_fingerprint': result_fingerprint(result),
    }
    if lookahead is not None:
        manifest['lookahead'] = dict(lookahead)
    if data_meta is not None:
        manifest['data_meta'] = dict(data_meta)
    if isinstance(manifest.get('data_meta'), dict) and (
            manifest['data_meta'].get('as_of') is not None):
        manifest['as_of'] = manifest['data_meta']['as_of']
    return manifest


def verify_repro_manifest(manifest: dict, result) -> dict:
    """校验当前 result 是否与复现清单一致 ✓"""
    current = build_repro_manifest(result)
    mismatches = []
    for key in ('strategy', 'bars', 'params', 'data_fingerprint',
                'metrics', 'trade_count', 'equity_digest', 'trades_digest',
                'result_fingerprint'):
        if manifest.get(key) != current.get(key):
            mismatches.append(key)
    return {
        'ok': not mismatches,
        'mismatches': mismatches,
        'expected': manifest.get('result_fingerprint'),
        'actual': current.get('result_fingerprint'),
    }


def verify_repro_manifest_payload(manifest: dict,
                                  payload: dict) -> dict:
    """校验离线结果 JSON（`BacktestResult.to_dict()`）与复现清单一致 ✓"""
    data = dict(payload or {})
    metrics = {str(key): round(float(value), 8)
               for key, value in sorted((data.get('metrics') or {}).items())}
    current = {
        'strategy': str(data.get('strategy',
                                 data.get('strategy_name', '')) or ''),
        'bars': int(data.get('bars', 0) or 0),
        'params': dict(data.get('params') or {}),
        'data_fingerprint': str(data.get('data_fingerprint') or ''),
        'metrics': metrics,
        'trade_count': int(data.get('trade_count', 0) or 0),
        'result_fingerprint': str(data.get('result_fingerprint') or ''),
    }
    mismatches = []
    for key in ('strategy', 'bars', 'params', 'data_fingerprint',
                'metrics', 'trade_count', 'result_fingerprint'):
        if manifest.get(key) != current.get(key):
            mismatches.append(key)
    return {
        'ok': not mismatches,
        'mismatches': mismatches,
        'expected': manifest.get('result_fingerprint'),
        'actual': current.get('result_fingerprint'),
    }


def write_repro_manifest(manifest: dict, path) -> str:
    """把复现清单保存为 JSON 文件 ✓"""
    from pathlib import Path
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2,
                                 sort_keys=True, default=str) + '\n',
                      encoding='utf-8')
    return str(target)


def load_repro_manifest(path) -> dict:
    from pathlib import Path
    return json.loads(Path(path).read_text(encoding='utf-8'))


def verify_repro_manifest_file(path, result) -> dict:
    return verify_repro_manifest(load_repro_manifest(path), result)


def run_lookahead_for_file(file, frames: dict, params: dict | None = None,
                           *, as_of=None, **kwargs) -> dict:
    """按策略文件 + frames 运行 lookahead 检查（支持 as_of PIT 截断）✓"""
    from .desk.research import run_strategy_lookahead
    used = frames
    if as_of is not None and isinstance(frames, dict):
        from .data.pit import as_of_frame
        used = {}
        for name, frame in frames.items():
            try:
                used[name] = as_of_frame(frame, as_of)
            except Exception:                                    # noqa: BLE001
                used[name] = frame
    result = run_strategy_lookahead(file, used, params=params, **kwargs)
    if as_of is not None and isinstance(result, dict):
        result = dict(result)
        result['as_of'] = as_of
    return result


def verify_repro_artifacts(directory) -> dict:
    """批量校验目录下 ``*-repro.json`` + ``*-result.json`` 对 ✓"""
    from pathlib import Path
    base = Path(directory)
    entries: list[dict] = []
    if not base.is_dir():
        return {'ok': False, 'directory': str(base), 'count': 0,
                'entries': [], 'error': 'directory not found'}
    for manifest_path in sorted(base.glob('*-repro.json')):
        stem = manifest_path.name[:-len('-repro.json')]
        result_path = manifest_path.with_name(f'{stem}-result.json')
        item = {'manifest': str(manifest_path),
                'result': str(result_path), 'ok': False, 'mismatches': []}
        if not result_path.is_file():
            item['error'] = 'matching result json not found'
            entries.append(item)
            continue
        try:
            manifest = load_repro_manifest(manifest_path)
            payload = json.loads(result_path.read_text(encoding='utf-8'))
            check = verify_repro_manifest_payload(manifest, payload)
            item.update(check)
            item['ok'] = bool(check.get('ok'))
        except Exception as error:                               # noqa: BLE001
            item['error'] = f'{type(error).__name__}: {error}'
        entries.append(item)
    return {'ok': all(item.get('ok') for item in entries),
            'directory': str(base), 'count': len(entries),
            'entries': entries}


def format_repro_report(report: dict, *, markdown: bool = True) -> str:
    """格式化批量复现校验结果（纯文本 / Markdown）✓"""
    if not markdown:
        lines = [f"repro artifacts: {report.get('count', 0)} "
                 f"({'OK' if report.get('ok') else 'FAILED'})"]
        for item in report.get('entries', []):
            if not item.get('ok'):
                lines.append(f"  FAIL {item.get('manifest')}: "
                             f"{item.get('mismatches') or item.get('error')}")
        return '\n'.join(lines)
    lines = ['# Repro Verify Report', '',
             f"- ok: {report.get('ok')}",
             f"- count: {report.get('count', 0)}", '',
             '| manifest | result | ok | mismatches |', '|---|---|---|---|']
    for item in report.get('entries', []):
        lines.append(
            f"| `{item.get('manifest')}` | `{item.get('result')}` | "
            f"{item.get('ok')} | "
            f"{item.get('mismatches') or item.get('error') or ''} |")
    return '\n'.join(lines)


def lookahead_report_markdown(report: dict) -> str:
    """把 lookahead 检查结果格式化为轻量 Markdown 摘要 ✓"""
    data = dict(report or {})
    lines = ['# Lookahead Report', '']
    for key in ('status', 'scope', 'as_of', 'cut_fraction', 'mismatches'):
        if key in data:
            value = data.get(key)
            if key == 'mismatches' and isinstance(value, (list, tuple, dict)):
                value = len(value)
            lines.append(f'- {key}: {value}')
    findings = data.get('findings')
    if isinstance(findings, (list, tuple, dict)):
        lines.append(f'- findings: {len(findings)}')
    return '\n'.join(lines).rstrip() + '\n'
