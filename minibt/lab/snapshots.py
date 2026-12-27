"""不可变研究快照库（Snapshot Library）✓

每次发布生成一个带 ``version_id`` 的不可变 JSON 快照，记录：

* 身份：name / kind / version（v1, v2…）/ version_id；
* 血缘：parent_version / base_version / source_run_id / upstream_versions；
* 可复现信息：code sha256、params、data manifest（路径 + sha256 + 行数）、
  Python / 平台 / 关键包版本、artifacts sha256；
* 结果：metrics / validations（lookahead、verdict、DSR/PBO、walk-forward…）、
  checks 摘要、warnings、可选的 embedded payload（returns / equity / trades…）；
* 发布检查：默认只记录警告，``strict=True`` / ``block_on_fail=True`` 时拒绝
  已知失败项（lookahead=mismatch / verdict!=pass）。

落盘目录（都在 ``<root>/`` 下）::

    snapshots/<version_id>.json   # 不可变快照文件（只创建，不覆盖）
    snapshot_refs.json            # 引用表（pin / library / allocation …）

下游通过 ``version_id`` pin 版本；被引用 / 被 pin 的快照不能删除。
"""
from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import platform
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .ledger import Ledger, _json_safe, describe_data, sha256_file

__all__ = ['SnapshotStore', 'snapshot_summary', 'apply_plan', 'apply_run']

_SNAPSHOT_FIELDS = (
    'version_id', 'version', 'name', 'kind', 'status', 'created_at',
    'known_at', 'parent_version', 'base_version', 'source_run_id',
    'tags', 'notes', 'params', 'metrics', 'provenance', 'artifacts',
    'spec', 'validations', 'checks', 'warnings', 'strict',
)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec='seconds')


def _iso_time(value: Any = None) -> str:
    if value is None or value == '':
        return _now_iso()
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value)).isoformat(
                timespec='seconds')
        except (OverflowError, OSError, ValueError):
            return _now_iso()
    text = str(value).strip().replace('Z', '+00:00')
    try:
        return datetime.fromisoformat(text).isoformat(timespec='seconds')
    except ValueError:
        return _now_iso()


def _time_value(value: Any) -> Optional[float]:
    if value is None or value == '':
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace('Z', '+00:00')
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    try:
        return parsed.timestamp()
    except (OverflowError, OSError, ValueError):
        return None


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in ('1', 'true', 'yes', 'on')


def _json_safe_value(value: Any) -> Any:
    """复用 ledger 的 JSON 安全转换（numpy / NaN / Path 都处理 ✓）"""
    if isinstance(value, Path):
        return str(value)
    try:
        return _json_safe(value)
    except Exception:                                            # noqa: BLE001
        return str(value)


def _artifact_payload(record: Any) -> dict[str, Any]:
    """从台账记录的产物里提取可直接上图的权益 / 收益 / 交易数据 ✓

    生成策略回测会写 ``backtest.json`` + ``returns.csv`` + ``equity.csv``；
    这里只做纯读取，不触发任何策略重算；找不到时返回空 dict。
    """
    artifacts = [str(item) for item in
                 (getattr(record, 'artifacts', None) or [])]
    payload: dict[str, Any] = {}

    def _read_json(path_text: str) -> Any:
        path = Path(path_text)
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            return None

    # 1) backtest.json（生成策略回测的标准产物）
    for path_text in reversed(artifacts):
        if os.path.basename(path_text).lower() != 'backtest.json':
            continue
        raw = _read_json(path_text)
        if isinstance(raw, dict):
            for key in ('equity', 'returns', 'trades', 'signals', 'dates',
                        'times', 'timestamps', 'benchmark',
                        'benchmark_equity', 'benchmark_returns', 'drawdown'):
                if raw.get(key) is not None and payload.get(key) is None:
                    payload[key] = raw[key]
            for key in ('instrument', 'symbol', 'timeframe', 'period',
                        'adjustment'):
                if raw.get(key) not in (None, '') and payload.get(key) is None:
                    payload[key] = raw[key]
        break

    # 2) 没有 backtest.json 时，退回 returns.csv / equity.csv
    if not payload.get('returns') and not payload.get('equity'):
        try:
            import pandas as pd
        except Exception:                                        # noqa: BLE001
            pd = None
        if pd is not None:
            for path_text in reversed(artifacts):
                base = os.path.basename(path_text).lower()
                if base not in ('returns.csv', 'equity.csv') \
                        and not base.endswith(('_returns.csv',
                                               '_equity.csv')):
                    continue
                path = Path(path_text)
                if not path.is_file():
                    continue
                try:
                    frame = pd.read_csv(path)
                except Exception:                                # noqa: BLE001
                    continue
                lower = {
                    str(col).lstrip('\ufeff').strip().lower(): str(col)
                    for col in frame.columns}
                for key in ('returns', 'equity'):
                    column = lower.get(key)
                    if column and not payload.get(key):
                        values = pd.to_numeric(
                            frame[column], errors='coerce').dropna().tolist()
                        if values:
                            payload[key] = values
                if payload.get('returns') or payload.get('equity'):
                    break

    if not any(payload.get(key) for key in ('returns', 'equity', 'trades',
                                            'signals', 'curve')):
        return {}

    # 3) 合约名：优先数据清单里的 name / instrument
    if not payload.get('instrument') and not payload.get('symbol'):
        for item in (getattr(record, 'data', None) or []):
            if isinstance(item, dict):
                value = (item.get('instrument') or item.get('name')
                         or item.get('symbol') or '')
            else:
                value = item
            if value not in (None, ''):
                payload['instrument'] = str(value)
                break
    return _json_safe_value(payload)


def _environment() -> dict[str, Any]:
    """运行环境快照（不 import 重库；版本取不到就省略 ✓）"""
    packages: dict[str, str] = {}
    try:
        from importlib import metadata as _metadata
    except Exception:                                            # noqa: BLE001
        _metadata = None
    for name in ('minibt', 'numpy', 'pandas', 'orjson'):
        value = ''
        if _metadata is not None:
            try:
                value = str(_metadata.version(name))
            except Exception:                                    # noqa: BLE001
                value = ''
        if not value:
            try:
                module = __import__(name)
                value = str(getattr(module, '__version__', '') or '')
            except Exception:                                    # noqa: BLE001
                value = ''
        if value:
            packages[name] = value
    return {
        'python': sys.version.split()[0],
        'platform': platform.platform(),
        'packages': packages,
    }


def _code_entries(paths: list[Any], inline_code: str = '') -> tuple[list[dict], str]:
    entries: list[dict] = []
    seen: set[str] = set()
    for item in paths:
        text = str(item or '').strip()
        if not text:
            continue
        path = Path(text)
        if not path.is_file():
            continue
        try:
            resolved = str(path.resolve())
            if resolved in seen:
                continue
            seen.add(resolved)
            entries.append({
                'path': resolved,
                'sha256': sha256_file(resolved),
                'size': int(os.path.getsize(resolved)),
            })
        except OSError:
            continue
    if entries:
        digest = hashlib.sha256(
            '|'.join(f"{item['sha256']}:{item['path']}"
                     for item in entries).encode('utf-8')).hexdigest()
        return entries, digest
    if inline_code:
        return [], hashlib.sha256(str(inline_code).encode('utf-8')).hexdigest()
    return [], ''


def _manifest_entry(item: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {}
    if isinstance(item, dict):
        entry = dict(item)
    elif item is not None:
        entry = {'path': str(item)}
    raw_path = entry.get('path') or entry.get('source') or entry.get('file')
    if raw_path:
        path_text = str(raw_path)
        try:
            if os.path.isfile(path_text):
                resolved = str(Path(path_text).resolve())
                described = describe_data(resolved)
                entry.update({
                    'path': resolved,
                    'exists': True,
                    'sha256': described.get('sha256'),
                    'size': described.get('size'),
                    'rows': described.get('rows'),
                    'start': described.get('start'),
                    'end': described.get('end'),
                    'columns': described.get('columns'),
                })
            elif 'path' in entry:
                entry.setdefault('exists', False)
        except Exception:                                        # noqa: BLE001
            entry.setdefault('exists', False)
    return _json_safe_value(entry)


def _manifest_entries(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, dict):
        if any(key in raw for key in ('path', 'source', 'file', 'name')):
            items = [raw]
        else:
            items = [{'name': str(key), 'source': value}
                     for key, value in raw.items()]
    elif isinstance(raw, (list, tuple, set)):
        items = list(raw)
    else:
        items = [raw]
    out = []
    for item in items:
        entry = _manifest_entry(item)
        if entry:
            out.append(entry)
    return out


def _artifact_entries(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    items = list(raw) if isinstance(raw, (list, tuple, set)) else [raw]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, dict):
            entry = dict(item)
        else:
            entry = {'path': str(item)}
        path_text = str(entry.get('path') or '').strip()
        if not path_text:
            continue
        try:
            path = Path(path_text)
            if path.is_file():
                resolved = str(path.resolve())
                if resolved in seen:
                    continue
                seen.add(resolved)
                entry.update({
                    'path': resolved,
                    'exists': True,
                    'sha256': sha256_file(resolved),
                    'size': int(os.path.getsize(resolved)),
                })
            else:
                entry.setdefault('exists', False)
        except OSError:
            entry.setdefault('exists', False)
        out.append(_json_safe_value(entry))
    return out


def _find_spec(artifacts: list[dict], extra_paths: list[Any] | None = None
               ) -> Optional[dict[str, Any]]:
    """从产物 JSON / 策略文件旁路 JSON 找生成策略 spec ✓"""
    candidates: list[str] = []
    for entry in artifacts or []:
        path_text = str((entry or {}).get('path') or '')
        if path_text.lower().endswith('.json'):
            candidates.append(path_text)
        elif path_text.lower().endswith('.py'):
            sibling = str(Path(path_text).with_suffix('.json'))
            if os.path.isfile(sibling):
                candidates.append(sibling)
    for path_text in extra_paths or []:
        if str(path_text or '').strip():
            candidates.append(str(path_text))
    seen: set[str] = set()
    for path_text in candidates:
        if path_text in seen or not os.path.isfile(path_text):
            continue
        seen.add(path_text)
        try:
            raw = json.loads(Path(path_text).read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(raw, dict):
            candidate = raw.get('spec') if isinstance(raw.get('spec'), dict) \
                else raw
            if (isinstance(candidate, dict) and candidate.get('factor')
                    and candidate.get('instruments')):
                return _json_safe_value(candidate)
    return None


def _checks_summary(validations: dict[str, Any],
                    raw: dict[str, Any]) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    warnings: list[str] = []
    lookahead = validations.get('lookahead')
    if isinstance(lookahead, dict):
        state = str(lookahead.get('status') or '')
        passed = (True if state == 'clean' else
                  False if state in ('mismatch', 'inconclusive') else None)
        rows.append({'name': 'lookahead', 'status': state or 'unknown',
                     'passed': passed})
        if state != 'clean':
            warnings.append(f'lookahead={state or "unknown"}')
    verdict = validations.get('verdict')
    if isinstance(verdict, dict):
        state = str(verdict.get('verdict') or verdict.get('status') or '')
        passed = True if state == 'pass' else (False if state else None)
        rows.append({'name': 'verdict', 'status': state or 'unknown',
                     'passed': passed})
        if state != 'pass':
            warnings.append(f'verdict={state or "unknown"}')
    raw_checks = raw.get('checks')
    if isinstance(raw_checks, list):
        for item in raw_checks:
            if not isinstance(item, dict):
                continue
            name = str(item.get('name') or item.get('key') or 'check')
            passed_value = item.get('passed')
            passed = bool(passed_value) if isinstance(passed_value, bool) else None
            rows.append({'name': name,
                         'status': str(item.get('status') or
                                       ('' if passed is None else
                                        ('pass' if passed else 'fail'))),
                         'passed': passed})
            if passed is False:
                warnings.append(f'{name}=fail')
    return rows, warnings


def _strict_blockers(validations: dict[str, Any],
                     checks: list[dict]) -> list[str]:
    blockers: list[str] = []
    lookahead = validations.get('lookahead')
    if isinstance(lookahead, dict):
        state = str(lookahead.get('status') or '')
        if state != 'clean':
            blockers.append(f'lookahead={state or "unknown"}')
    verdict = validations.get('verdict')
    if isinstance(verdict, dict):
        state = str(verdict.get('verdict') or verdict.get('status') or '')
        if state != 'pass':
            blockers.append(f'verdict={state or "unknown"}')
    for row in checks:
        if row.get('name') in ('lookahead', 'verdict'):
            continue
        if row.get('passed') is False:
            blockers.append(f"{row.get('name')}=fail")
    return blockers


def _version_number(record: dict[str, Any]) -> int:
    text = str(record.get('version') or '').strip().lower()
    if text.startswith('v') and text[1:].isdigit():
        return int(text[1:])
    return 0


def snapshot_summary(record: dict[str, Any]) -> dict[str, Any]:
    """列表用的精简快照（去掉大 payload，保留版本 / 检查 / 血统 ✓）"""
    item = {key: record.get(key) for key in _SNAPSHOT_FIELDS
            if key in record}
    payload = record.get('payload')
    item['has_payload'] = isinstance(payload, dict) and bool(payload)
    item['payload_keys'] = sorted(payload.keys()) if isinstance(
        payload, dict) else []
    if isinstance(payload, dict):
        instrument = payload.get('instrument') or payload.get('symbol') or ''
        if instrument:
            item['instrument'] = str(instrument)
        for key in ('timeframe', 'period', 'adjustment'):
            if payload.get(key) not in (None, ''):
                item[key] = str(payload.get(key))
    if not item.get('instrument'):
        spec = record.get('spec') if isinstance(record.get('spec'),
                                                dict) else {}
        instruments = (spec.get('instruments')
                       if isinstance(spec.get('instruments'), dict) else {})
        if instruments:
            item['instrument'] = str(next(iter(instruments), ''))
    return _json_safe_value(item)


class SnapshotStore:
    """不可变研究快照库（一个根目录一个实例）✓"""

    def __init__(self, root: str | os.PathLike | None = None):
        self.root = Path(root or (Path.cwd() / 'strategy-lab'))
        self.folder = self.root / 'snapshots'
        self.refs_path = self.root / 'snapshot_refs.json'

    # ------------------------------------------------------------ 基础读写
    def _path_for(self, version_id: str) -> Path:
        key = str(version_id or '').strip()
        if (not key or key in ('.', '..') or '..' in key
                or any(ch in key for ch in ('/', '\\', ':'))):
            raise ValueError(f'非法快照版本号：{version_id!r}')
        return self.folder / f'{key}.json'

    def _read_record(self, path: Path) -> Optional[dict[str, Any]]:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) and data.get('version_id') else None

    def _iter_records(self) -> list[dict[str, Any]]:
        if not self.folder.is_dir():
            return []
        records = []
        for path in sorted(self.folder.glob('*.json')):
            record = self._read_record(path)
            if record is not None:
                records.append(record)
        return records

    def _load_refs(self) -> dict[str, list[dict[str, Any]]]:
        if not self.refs_path.is_file():
            return {}
        try:
            raw = json.loads(self.refs_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        refs: dict[str, list[dict[str, Any]]] = {}
        for key, rows in raw.items():
            if isinstance(rows, list):
                refs[str(key)] = [dict(row) for row in rows
                                  if isinstance(row, dict)]
        return refs

    def _save_refs(self, refs: dict[str, list[dict[str, Any]]]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        temp = self.refs_path.with_suffix('.json.tmp')
        temp.write_text(json.dumps(_json_safe_value(refs),
                                   ensure_ascii=False, indent=2,
                                   default=str), encoding='utf-8')
        os.replace(temp, self.refs_path)

    def _write_record(self, record: dict[str, Any]) -> Path:
        path = self._path_for(str(record.get('version_id') or ''))
        self.folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(_json_safe_value(record), ensure_ascii=False,
                          indent=2, default=str)
        # 不可变：只允许创建新文件，绝不覆盖已有版本 ✓
        with open(path, 'x', encoding='utf-8') as handle:
            handle.write(text)
        return path

    # ------------------------------------------------------------ 查询
    def get(self, version_id: str, *, as_of: Any = None
            ) -> Optional[dict[str, Any]]:
        try:
            path = self._path_for(version_id)
        except ValueError:
            return None
        if not path.is_file():
            return None
        record = self._read_record(path)
        if record is None:
            return None
        if as_of is not None:
            cutoff = _time_value(as_of)
            known = _time_value(record.get('known_at') or record.get('created_at'))
            if cutoff is not None and known is not None and known > cutoff:
                return None
        return record

    def list(self, *, limit: int = 100, name: str = '', kind: str = '',
             as_of: Any = None) -> list[dict[str, Any]]:
        cutoff = _time_value(as_of) if as_of is not None else None
        records = []
        for record in self._iter_records():
            if name and str(record.get('name') or '') != str(name):
                continue
            if kind and str(record.get('kind') or '') != str(kind):
                continue
            if cutoff is not None:
                known = _time_value(record.get('known_at') or
                                    record.get('created_at'))
                if known is not None and known > cutoff:
                    continue
            records.append(record)
        records.sort(key=lambda item: (
            _time_value(item.get('created_at')) or 0.0,
            _version_number(item),
            str(item.get('version_id') or '')), reverse=True)
        limit = max(1, int(limit or 100))
        return [snapshot_summary(item) for item in records[:limit]]

    # ------------------------------------------------------------ 引用 / pin
    def _library_refs(self, version_id: str) -> list[dict[str, Any]]:
        path = self.root / 'library.json'
        if not path.is_file():
            return []
        try:
            items = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(items, list):
            return []
        out = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if str(item.get('snapshot_id') or '') != version_id:
                continue
            out.append({
                'kind': 'library',
                'id': str(item.get('id') or ''),
                'name': str(item.get('name') or ''),
            })
        return out

    def references(self, version_id: str) -> list[dict[str, Any]]:
        refs = self._load_refs()
        rows = list(refs.get(version_id) or [])
        seen = {(str(row.get('kind') or ''), str(row.get('id') or ''))
                for row in rows}
        for row in self._library_refs(version_id):
            key = (row['kind'], row['id'])
            if key not in seen:
                rows.append(row)
                seen.add(key)
        return rows

    def register_reference(self, version_id: str, kind: str, ref_id: str,
                           name: str = '') -> None:
        if self.get(version_id) is None:
            raise ValueError(f'找不到快照 {version_id}')
        refs = self._load_refs()
        rows = list(refs.get(version_id) or [])
        rows = [row for row in rows
                if not (str(row.get('kind') or '') == str(kind)
                        and str(row.get('id') or '') == str(ref_id))]
        rows.append({
            'kind': str(kind), 'id': str(ref_id),
            'name': str(name or ''), 'at': _now_iso(),
        })
        refs[version_id] = rows
        self._save_refs(refs)

    def remove_reference(self, version_id: str, kind: str,
                         ref_id: str) -> None:
        refs = self._load_refs()
        rows = [row for row in (refs.get(version_id) or [])
                if not (str(row.get('kind') or '') == str(kind)
                        and str(row.get('id') or '') == str(ref_id))]
        if rows:
            refs[version_id] = rows
        else:
            refs.pop(version_id, None)
        self._save_refs(refs)

    def pin(self, version_id: str, pinned: bool = True,
            name: str = 'manual') -> dict[str, Any]:
        if self.get(version_id) is None:
            raise ValueError(f'找不到快照 {version_id}')
        refs = self._load_refs()
        rows = [row for row in (refs.get(version_id) or [])
                if not (str(row.get('kind') or '') == 'pin'
                        and str(row.get('id') or '') == 'manual')]
        if pinned:
            rows.append({'kind': 'pin', 'id': 'manual',
                         'name': str(name or 'manual'),
                         'at': _now_iso()})
        if rows:
            refs[version_id] = rows
        else:
            refs.pop(version_id, None)
        self._save_refs(refs)
        return self.delete_impact(version_id)

    def delete_impact(self, version_id: str) -> dict[str, Any]:
        if self.get(version_id) is None:
            raise ValueError(f'找不到快照 {version_id}')
        refs = self.references(version_id)
        pinned = any(str(row.get('kind') or '') == 'pin' for row in refs)
        reasons: list[str] = []
        if pinned:
            reasons.append('快照已 pin')
        for row in refs:
            if str(row.get('kind') or '') == 'pin':
                continue
            reasons.append(
                f"被引用：{row.get('kind') or '?'} {row.get('id') or ''}"
                f" {row.get('name') or ''}".strip())
        return {
            'version_id': version_id,
            'pinned': pinned,
            'references': refs,
            'deletable': not reasons,
            'reasons': reasons,
        }

    def delete(self, version_id: str, *, force: bool = False) -> dict[str, Any]:
        impact = self.delete_impact(version_id)
        if not impact.get('deletable') and not force:
            detail = '；'.join(impact.get('reasons') or [])
            raise ValueError(f'快照 {version_id} 不能删除：{detail}')
        try:
            self._path_for(version_id).unlink()
        except OSError as error:
            raise ValueError(f'删除快照失败：{error}') from error
        refs = self._load_refs()
        refs.pop(version_id, None)
        self._save_refs(refs)
        return impact

    # ------------------------------------------------------------ 发布
    def publish(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        raw = dict(payload or {})
        run_id = str(raw.get('run_id') or raw.get('source_run_id') or '')
        ledger_record = None
        if run_id:
            ledger_record = Ledger(self.root).get(run_id)
            if ledger_record is None:
                raise ValueError(f'找不到实验记录 {run_id}')
        name = str(raw.get('name') or
                   (ledger_record.strategy if ledger_record else '') or
                   'snapshot')
        kind = str(raw.get('kind') or
                   ('strategy' if ledger_record else 'snapshot'))
        created_at = _now_iso()
        known_at = _iso_time(raw.get('known_at'))
        params: dict[str, Any] = {}
        metrics: dict[str, Any] = {}
        record_artifacts: list[Any] = []
        record_data: Any = []
        if ledger_record is not None:
            params.update(ledger_record.params or {})
            metrics.update(ledger_record.metrics or {})
            record_artifacts.extend(ledger_record.artifacts or [])
            record_data = ledger_record.data or []
        if isinstance(raw.get('params'), dict):
            params.update(raw['params'])
        if isinstance(raw.get('metrics'), dict):
            metrics.update(raw['metrics'])
        raw_artifacts = raw.get('artifacts')
        if raw_artifacts is not None:
            if isinstance(raw_artifacts, (list, tuple, set)):
                record_artifacts.extend(raw_artifacts)
            else:
                record_artifacts.append(raw_artifacts)

        # 代码文件：显式 code_path(s) / code_files + 产物中的 .py
        code_paths: list[Any] = []
        for source in (raw.get('code_files'), raw.get('code_path')):
            if isinstance(source, (list, tuple, set)):
                code_paths.extend(source)
            elif source:
                code_paths.append(source)
        code_paths.extend(
            item for item in record_artifacts
            if str(item or '').lower().endswith('.py')
            and isinstance(item, str))
        code_entries, code_digest = _code_entries(
            code_paths, str(raw.get('code') or ''))

        data_input = raw.get('data')
        if data_input is None:
            data_input = record_data
        data_entries = _manifest_entries(data_input)
        artifact_entries = _artifact_entries(record_artifacts)

        spec = raw.get('spec') if isinstance(raw.get('spec'), dict) else None
        if spec is None:
            spec = _find_spec(artifact_entries)

        validations: dict[str, Any] = {}
        for key in ('lookahead', 'verdict', 'overfit', 'scan', 'walkforward',
                    'checks', 'report'):
            if raw.get(key) is not None:
                validations[key] = _json_safe_value(raw[key])
        check_rows, warnings = _checks_summary(validations, raw)
        strict = _truthy(raw.get('strict')) or _truthy(raw.get('block_on_fail'))
        blockers = _strict_blockers(validations, check_rows)
        if strict and blockers:
            raise ValueError('发布校验未通过：' + '；'.join(blockers))

        upstream_raw = (raw.get('upstream_versions') or
                        raw.get('upstream_ids') or
                        raw.get('upstream'))
        if upstream_raw is None:
            upstream: list[Any] = []
        elif isinstance(upstream_raw, (list, tuple, set)):
            upstream = [str(item) for item in upstream_raw if str(item or '')]
        else:
            upstream = [str(upstream_raw)]

        embedded: dict[str, Any] = {}
        if isinstance(raw.get('payload'), dict):
            embedded.update(_json_safe_value(raw['payload']))
        for key in ('returns', 'equity', 'trades', 'signals', 'dates',
                    'curve'):
            if raw.get(key) is not None:
                embedded[key] = _json_safe_value(raw[key])
        # 只传 run_id 发布快照：从台账产物自动带上权益 / 收益 / 交易 ✓
        if ledger_record is not None and not any(
                embedded.get(key) for key in
                ('returns', 'equity', 'trades', 'signals', 'curve')):
            for key, value in _artifact_payload(ledger_record).items():
                embedded.setdefault(key, value)

        existing = [item for item in self._iter_records()
                    if str(item.get('name') or '') == name]
        existing.sort(key=lambda item: (
            _time_value(item.get('created_at')) or 0.0,
            str(item.get('version_id') or '')))
        version_number = len(existing) + 1
        version = f'v{version_number}'
        parent = str(raw.get('parent_version') or
                     raw.get('base_version') or '')
        if not parent and existing:
            parent = str(existing[-1].get('version_id') or '')
        base_version = str(raw.get('base_version') or parent)
        version_id = (
            f"SNP-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}")
        while self._path_for(version_id).exists():
            version_id = (
                f"SNP-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}")

        record = {
            'version_id': version_id,
            'version': version,
            'name': name,
            'kind': kind,
            'status': 'published',
            'created_at': created_at,
            'known_at': known_at,
            'parent_version': parent,
            'base_version': base_version,
            'source_run_id': run_id,
            'tags': [str(item) for item in (raw.get('tags') or [])],
            'notes': str(raw.get('notes') or ''),
            'params': _json_safe_value(params),
            'metrics': _json_safe_value(metrics),
            'provenance': {
                'code': {'files': code_entries, 'digest': code_digest},
                'data': data_entries,
                'environment': _environment(),
                'upstream_versions': upstream,
            },
            'artifacts': artifact_entries,
            'spec': _json_safe_value(spec),
            'validations': validations,
            'checks': check_rows,
            'warnings': warnings,
            'strict': strict,
            'payload': embedded,
        }
        self._write_record(record)
        return _json_safe_value(record)

    # ------------------------------------------------------------ 校验
    def verify(self, version_id: str) -> dict[str, Any]:
        """校验快照里登记的 data / artifacts sha256 是否仍一致 ✓"""
        record = self.get(version_id)
        if record is None:
            raise ValueError(f'找不到快照 {version_id}')
        checked = 0
        mismatches: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        entries: list[Any] = []
        provenance = record.get('provenance')
        if isinstance(provenance, dict):
            entries.extend(provenance.get('data') or [])
        entries.extend(record.get('artifacts') or [])
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            path_text = str(entry.get('path') or '')
            expected = str(entry.get('sha256') or '')
            if not path_text or not expected:
                continue
            key = (path_text, expected)
            if key in seen:
                continue
            seen.add(key)
            checked += 1
            if not os.path.isfile(path_text):
                mismatches.append({
                    'path': path_text, 'kind': 'missing',
                    'expected': expected,
                })
                continue
            try:
                actual = sha256_file(path_text)
            except OSError as error:
                mismatches.append({
                    'path': path_text, 'kind': 'unreadable',
                    'expected': expected, 'error': str(error),
                })
                continue
            if actual != expected:
                mismatches.append({
                    'path': path_text, 'kind': 'changed',
                    'expected': expected, 'actual': actual,
                })
        return {'ok': not mismatches, 'checked': checked,
                'mismatches': mismatches}

    # ------------------------------------------------------------ 可读展示
    def __repr__(self) -> str:
        return f'SnapshotStore({os.fspath(self.root)!r})'


# ---------------------------------------------------------------------------
# Apply run：恢复可编辑参数与项目文件（diff / 冲突 / 额外文件不静默覆盖）
# ---------------------------------------------------------------------------
def _is_binary_bytes(data: bytes) -> bool:
    if not data:
        return False
    if b'\x00' in data[:4096]:
        return True
    try:
        data[:4096].decode('utf-8')
    except UnicodeDecodeError:
        return True
    return False


def _unified_diff_text(old_text: str, new_text: str, name: str,
                       max_lines: int = 400) -> str:
    try:
        lines = list(difflib.unified_diff(
            old_text.splitlines(), new_text.splitlines(),
            fromfile=f'workspace/{name}', tofile=f'source/{name}',
            lineterm=''))
    except Exception:                                            # noqa: BLE001
        return ''
    if len(lines) > max_lines:
        return '\n'.join(lines[:max_lines]) + (
            f'\n...（省略 {len(lines) - max_lines} 行）')
    return '\n'.join(lines)


def _record_paths(record: dict) -> list[str]:
    paths: list[str] = []
    seen: set[str] = set()

    def add(value: Any) -> None:
        text = str(value or '').strip()
        if not text or text in seen:
            return
        seen.add(text)
        paths.append(text)

    for item in record.get('artifacts') or []:
        if isinstance(item, dict):
            add(item.get('path') or item.get('file'))
        else:
            add(item)
    provenance = record.get('provenance')
    if isinstance(provenance, dict):
        code = provenance.get('code')
        if isinstance(code, dict):
            for item in code.get('files') or []:
                if isinstance(item, dict):
                    add(item.get('path') or item.get('file'))
                else:
                    add(item)
    return paths


def _record_spec_any(record: dict) -> dict | None:
    spec = record.get('spec')
    if isinstance(spec, dict) and (spec.get('factor')
                                   or spec.get('instruments')):
        return spec
    for path_text in _record_paths(record):
        candidates = []
        lower = path_text.lower()
        if lower.endswith('.json'):
            candidates.append(path_text)
        elif lower.endswith('.py'):
            sibling = Path(path_text).with_suffix('.json')
            if sibling.is_file():
                candidates.append(str(sibling))
        for candidate_path in candidates:
            try:
                raw = json.loads(Path(candidate_path).read_text(encoding='utf-8'))
            except (OSError, json.JSONDecodeError):
                continue
            candidate = raw.get('spec') if isinstance(raw, dict) else None
            if not isinstance(candidate, dict):
                candidate = raw if isinstance(raw, dict) else None
            if (isinstance(candidate, dict)
                    and (candidate.get('factor')
                         or candidate.get('instruments'))):
                return candidate
    return None


def _record_mode(record: dict, spec: dict | None) -> str:
    kind = str(record.get('kind') or '').strip().lower()
    if kind in ('allocation', 'signal', 'strategy', 'workflow'):
        return kind
    tags = {str(item).lower() for item in (record.get('tags') or [])}
    if 'allocation' in tags:
        return 'allocation'
    if 'signal' in tags:
        return 'signal'
    if 'workflow' in tags:
        return 'workflow'
    if 'generated' in tags or spec:
        return 'strategy'
    return str(record.get('stage') or 'run')


def _record_bindings(record: dict, spec: dict | None
                     ) -> tuple[dict[str, Any], list[str]]:
    bindings: dict[str, Any] = {}
    upstream: list[str] = []
    if spec and isinstance(spec.get('instruments'), dict):
        for name, source in spec['instruments'].items():
            bindings[str(name)] = source
    provenance = record.get('provenance')
    if isinstance(provenance, dict):
        upstream = [str(item) for item in
                    (provenance.get('upstream_versions') or [])
                    if str(item or '')]
        for entry in provenance.get('data') or []:
            if not isinstance(entry, dict):
                continue
            source = entry.get('source') or entry.get('path')
            name = (entry.get('name') or entry.get('instrument')
                    or (Path(str(source)).stem if source else ''))
            if name and source:
                bindings.setdefault(str(name), source)
    for entry in record.get('data') or []:
        if isinstance(entry, dict):
            source = entry.get('source') or entry.get('path')
            name = (entry.get('name') or entry.get('instrument')
                    or entry.get('symbol'))
            if name and source:
                bindings.setdefault(str(name), source)
        elif entry not in (None, ''):
            bindings.setdefault(str(entry), str(entry))
    return bindings, upstream


def _collect_sources(record: dict, spec: dict | None) -> list[dict]:
    entries: list[dict] = []
    seen_paths: set[str] = set()
    used_names: set[str] = set()

    def add_bytes(name: str, data: bytes, source_path: str,
                  regenerated: bool) -> None:
        base = Path(name).name or 'source.py'
        candidate = base
        suffix = 2
        while candidate in used_names:
            candidate = f'{Path(base).stem}_{suffix}{Path(base).suffix}'
            suffix += 1
        used_names.add(candidate)
        binary = _is_binary_bytes(data)
        entries.append({
            'name': candidate,
            'source_path': source_path,
            'bytes': data,
            'is_binary': binary,
            'text': (None if binary
                     else data.decode('utf-8', errors='replace')),
            'size': len(data),
            'sha256': hashlib.sha256(data).hexdigest(),
            'regenerated': bool(regenerated),
        })

    def add_path(value: Any) -> None:
        text = str(value or '').strip()
        if not text or not os.path.isfile(text):
            return
        try:
            resolved = str(Path(text).resolve())
            if resolved in seen_paths:
                return
            seen_paths.add(resolved)
            data = Path(resolved).read_bytes()
        except OSError:
            return
        add_bytes(Path(resolved).name, data, resolved, False)

    for path_text in _record_paths(record):
        if path_text.lower().endswith('.py'):
            add_path(path_text)
    provenance = record.get('provenance')
    if isinstance(provenance, dict):
        code = provenance.get('code')
        if isinstance(code, dict):
            for item in code.get('files') or []:
                add_path(item.get('path') if isinstance(item, dict)
                         else item)
    if spec and not any(item['name'].lower().endswith('.py')
                        for item in entries):
        try:
            from .strategy_gen import StrategySpec, generate_source
            strategy_spec = StrategySpec(spec)
            source = generate_source(strategy_spec)
            add_bytes(f'{strategy_spec.name}.py', source.encode('utf-8'),
                      '', True)
        except Exception:                                        # noqa: BLE001
            pass
    return entries


def _build_apply_plan(record: dict, workspace: Any, *,
                      include_content: bool = False
                      ) -> tuple[dict, dict[str, bytes]]:
    workspace_path = Path(workspace)
    spec = _record_spec_any(record)
    mode = _record_mode(record, spec)
    bindings, upstream = _record_bindings(record, spec)
    sources = _collect_sources(record, spec)
    files: list[dict] = []
    contents: dict[str, bytes] = {}
    expected = {item['name'] for item in sources}
    for item in sources:
        target = workspace_path / item['name']
        exists = target.exists()
        target_bytes = b''
        if target.is_file():
            try:
                target_bytes = target.read_bytes()
            except OSError:
                target_bytes = b''
        same = bool(exists and target.is_file()
                    and target_bytes == item['bytes'])
        status = 'same' if same else ('conflict' if exists else 'new')
        diff = ''
        if status == 'conflict' and not item['is_binary'] \
                and item.get('text') is not None:
            old_text = target_bytes.decode('utf-8', errors='replace')
            diff = _unified_diff_text(old_text, item.get('text') or '',
                                      item['name'])
        content = ''
        preview = ''
        if include_content and item.get('text') is not None:
            content = item.get('text') or ''
            preview = content[:8000]
        files.append({
            'name': item['name'],
            'source_path': item['source_path'],
            'target_path': str(target),
            'action': 'regenerate' if item['regenerated'] else 'copy',
            'is_binary': bool(item['is_binary']),
            'size': int(item['size']),
            'sha256': item['sha256'],
            'exists': bool(exists),
            'status': status,
            'diff': diff,
            'preview': preview,
            'content': content,
        })
        contents[item['name']] = item['bytes']
    extra_files: list[dict] = []
    if workspace_path.is_dir():
        for path in sorted(workspace_path.rglob('*')):
            if not path.is_file():
                continue
            rel = path.relative_to(workspace_path).as_posix()
            if rel in expected:
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            extra_files.append({
                'name': rel,
                'size': len(data),
                'is_binary': _is_binary_bytes(data[:4096]),
                'sha256': hashlib.sha256(data).hexdigest(),
            })
    conflicts = [item['name'] for item in files
                 if item['status'] == 'conflict']
    plan = {
        'mode': mode,
        'params': _json_safe_value(record.get('params') or {}),
        'spec': _json_safe_value(spec) if spec else None,
        'bindings': _json_safe_value(bindings),
        'upstream_versions': upstream,
        'workspace': str(workspace_path),
        'files': _json_safe_value(files),
        'extra_files': _json_safe_value(extra_files),
        'conflicts': conflicts,
        'needs_overwrite': bool(conflicts),
        'source': {
            'run_id': record.get('run_id') or record.get('source_run_id') or '',
            'version_id': record.get('version_id') or '',
            'name': record.get('name') or record.get('strategy') or '',
            'kind': record.get('kind') or record.get('stage') or '',
            'created_at': record.get('created_at') or '',
            'tags': list(record.get('tags') or []),
        },
    }
    return plan, contents


def apply_plan(record: dict, workspace: Any, *,
               include_content: bool = False) -> dict:
    """生成 Apply run 还原计划（纯读；不写任何文件）✓"""
    plan, _contents = _build_apply_plan(
        record, workspace, include_content=include_content)
    return plan


def apply_run(record: dict, workspace: Any, *,
              overwrite: bool = False,
              include_content: bool = False) -> dict:
    """按计划写入工作区；冲突默认跳过，``overwrite`` 时先备份再覆盖 ✓"""
    plan, contents = _build_apply_plan(
        record, workspace, include_content=include_content)
    root = Path(workspace)
    root.mkdir(parents=True, exist_ok=True)
    result = {
        'written': [], 'skipped_same': [],
        'conflicts_untouched': [], 'backups': [],
        'extra_untouched': [item['name'] for item in
                            (plan.get('extra_files') or [])],
        'errors': [],
    }
    for item in plan.get('files') or []:
        name = str(item.get('name') or '')
        target = root / name
        status = str(item.get('status') or '')
        if status == 'same':
            result['skipped_same'].append(name)
            continue
        if status == 'conflict' and not overwrite:
            result['conflicts_untouched'].append(name)
            continue
        if status == 'conflict' and target.is_file() and overwrite:
            stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
            backup = target.with_name(f'{target.name}.bak.{stamp}')
            suffix = 2
            while backup.exists():
                backup = target.with_name(
                    f'{target.name}.bak.{stamp}.{suffix}')
                suffix += 1
            try:
                target.rename(backup)
                result['backups'].append({
                    'name': name, 'path': str(backup)})
            except OSError as error:
                result['conflicts_untouched'].append(name)
                result['errors'].append({'name': name,
                                         'error': f'备份失败：{error}'})
                continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(contents.get(name, b''))
            result['written'].append(name)
        except OSError as error:
            result['errors'].append({'name': name, 'error': str(error)})
    plan['write'] = result
    return plan
