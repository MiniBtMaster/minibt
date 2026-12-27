"""派生数据 sidecar：状态扫描 / 本地导入 / 可选外部 provider（Wave 7）✓

* sidecar 约定文件名：``<name>.<field>.csv`` / ``<name>.derived.csv`` /
  ``<name>_derived.csv``（与 ``security._derived_sidecar`` 一致）；
* 默认只读本地文件，**不发起任何网络请求**；
* 外部 provider 必须显式注册并显式允许网络；付费源还需 ``confirm_paid``；
* 生成 / 导入统一写 ``datetime,<field>`` 两列（unix 秒），原子写入。
"""
from __future__ import annotations

import csv
import os
import tempfile
from typing import Any, Callable

from . import security as _security

DERIVED_FIELDS = ('open_interest', 'funding_rate', 'mark_price',
                  'index_price')
_FIELD_LABELS = {
    'open_interest': '持仓量',
    'funding_rate': '资金费率',
    'mark_price': '标记价',
    'index_price': '指数价',
}
_SIDECAR_SUFFIXES = tuple(f'.{name}.csv' for name in DERIVED_FIELDS) + (
    '.derived.csv', '_derived.csv')


def sidecar_paths(main_path: str, field: str) -> list[str]:
    base = os.path.splitext(str(main_path or ''))[0]
    if not base:
        return []
    return [f'{base}.{field}.csv', f'{base}.derived.csv',
            f'{base}_derived.csv']


def existing_sidecar(main_path: str, field: str) -> str:
    for candidate in sidecar_paths(main_path, field):
        if os.path.isfile(candidate):
            return candidate
    return ''


def _is_sidecar_file(name: str) -> bool:
    lowered = str(name or '').lower()
    return any(lowered.endswith(suffix) for suffix in _SIDECAR_SUFFIXES)


def is_sidecar_file(name: Any) -> bool:
    """文件名是否为派生 sidecar（供 DataCatalog / Library 过滤）✓"""
    return _is_sidecar_file(str(name or ''))


_HEADER_CACHE: dict[str, tuple[int, int, list[str]]] = {}


def _csv_header(path: str) -> list[str]:
    try:
        stat = os.stat(path)
        cache_key = (int(stat.st_mtime_ns), int(stat.st_size))
        cached = _HEADER_CACHE.get(path)
        if cached is not None and (cached[0], cached[1]) == cache_key:
            return list(cached[2])
        with open(path, encoding='utf-8-sig', newline='') as handle:
            reader = csv.reader(handle)
            header = next(reader, [])
        result = [str(item).strip() for item in header if str(item).strip()]
        _HEADER_CACHE[path] = (cache_key[0], cache_key[1], list(result))
        while len(_HEADER_CACHE) > 512:
            _HEADER_CACHE.pop(next(iter(_HEADER_CACHE)), None)
        return result
    except (OSError, UnicodeDecodeError, csv.Error):
        return []


def scan_sidecars(folders: Any) -> list[dict[str, Any]]:
    """扫描目录里的主 CSV 与派生 sidecar，返回缺失提示 ✓（不读全表 / 不联网）"""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for folder in list(folders or []):
        folder = str(folder or '')
        if not folder or not os.path.isdir(folder):
            continue
        for current, _dirs, files in os.walk(folder):
            for filename in sorted(files):
                if not filename.lower().endswith('.csv'):
                    continue
                if _is_sidecar_file(filename):
                    continue
                path = os.path.normpath(os.path.join(current, filename))
                if path in seen:
                    continue
                seen.add(path)
                name = os.path.splitext(filename)[0]
                header = _csv_header(path)
                columns = {_security.canonical_field(item) for item in header}
                sidecars: dict[str, str] = {}
                sidecar_fields: list[str] = []
                missing: list[str] = []
                for field in DERIVED_FIELDS:
                    if field in columns:
                        sidecar_fields.append(field)
                        continue
                    sidecar = existing_sidecar(path, field)
                    if sidecar:
                        sidecars[field] = sidecar
                        sidecar_fields.append(field)
                    else:
                        missing.append(field)
                rows.append({
                    'name': name,
                    'path': path,
                    'rows': None,
                    'columns': header[:24],
                    'sidecar_fields': sidecar_fields,
                    'sidecars': sidecars,
                    'missing': missing,
                    'missing_labels': [_FIELD_LABELS.get(item, item)
                                       for item in missing],
                })
    rows.sort(key=lambda row: row['name'].lower())
    return rows


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:                                         # NaN
        return None
    return number


def _time_seconds(value: Any) -> int:
    """任意时间值（unix / 数字字符串 / 日期字符串）→ unix 秒 ✓"""
    if value is None or value == '':
        return 0
    if isinstance(value, (int, float)):
        try:
            return int(_security._seconds_list([value])[0])
        except Exception:                                        # noqa: BLE001
            return 0
    text = str(value).strip()
    if not text:
        return 0
    try:
        return int(_security._seconds_list([float(text)])[0])
    except (TypeError, ValueError):
        ...
    try:
        import pandas as pd
        stamp = pd.to_datetime(text, errors='coerce')
        if stamp is None or pd.isna(stamp):
            return 0
        return int(getattr(stamp, 'value', 0)) // 10 ** 9
    except Exception:                                            # noqa: BLE001
        return 0


def write_sidecar(main_path: str, field: str,
                  points: Any) -> dict[str, Any]:
    """把 ``[(time, value), ...]`` / DataFrame 写为 sidecar CSV ✓"""
    main_path = str(main_path or '')
    if not main_path or not os.path.isfile(main_path):
        return {'ok': False, 'error': f'主数据文件不存在：{main_path}'}
    field_name = _security.canonical_field(field)
    if field_name not in DERIVED_FIELDS:
        return {'ok': False,
                'error': f'不支持的派生字段：{field}（允许：'
                         f'{", ".join(DERIVED_FIELDS)}）'}
    rows: list[tuple[int, float]] = []
    if hasattr(points, 'columns'):
        try:
            time_col = _security._frame_time_column(points)
            value_col = _security._column_of(points, field_name)
            if not time_col or not value_col:
                return {'ok': False,
                        'error': f'数据缺少时间列或字段 {field_name}'}
            times = _security._seconds_list(points[time_col])
            values = points[value_col].tolist()
            pairs = list(zip(times, values))
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': f'解析数据失败：{error}'}
    else:
        pairs = list(points or [])
    for pair in pairs:
        if isinstance(pair, dict):
            stamp = pair.get('time', pair.get('datetime',
                                              pair.get('timestamp')))
            value = pair.get('value', pair.get(field_name))
        elif isinstance(pair, (list, tuple)) and len(pair) >= 2:
            stamp, value = pair[0], pair[1]
        else:
            continue
        times = [_time_seconds(stamp)]
        sec = times[0] if times else 0
        number = _number(value)
        if sec <= 0 or number is None:
            continue
        rows.append((int(sec), float(number)))
    if not rows:
        return {'ok': False, 'error': '没有可写入的有效数据'}
    # 同时间戳保留最后一条，按时间升序
    dedup: dict[int, float] = {}
    for sec, value in rows:
        dedup[sec] = value
    ordered = sorted(dedup.items())
    target = sidecar_paths(main_path, field_name)[0]
    directory = os.path.dirname(target) or '.'
    try:
        fd, temp_path = tempfile.mkstemp(prefix='.sidecar-', suffix='.csv',
                                         dir=directory)
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['datetime', field_name])
            for sec, value in ordered:
                writer.writerow([sec, f'{value:.10g}'])
        os.replace(temp_path, target)
    except OSError as error:
        try:
            if 'temp_path' in locals():
                os.unlink(temp_path)
        except OSError:
            ...
        return {'ok': False, 'error': f'写入 sidecar 失败：{error}'}
    return {'ok': True, 'path': target, 'field': field_name,
            'rows': len(ordered), 'first': ordered[0][0],
            'last': ordered[-1][0]}


def import_sidecar(main_path: str, field: str,
                   source_path: str) -> dict[str, Any]:
    """从另一个 CSV 导入时间序列并写为 sidecar ✓"""
    main_path = str(main_path or '')
    source_path = str(source_path or '')
    if not main_path or not os.path.isfile(main_path):
        return {'ok': False, 'error': f'主数据文件不存在：{main_path}'}
    if not source_path or not os.path.isfile(source_path):
        return {'ok': False, 'error': f'导入源 CSV 不存在：{source_path}'}
    field_name = _security.canonical_field(field)
    if field_name not in DERIVED_FIELDS:
        return {'ok': False,
                'error': f'不支持的派生字段：{field}'}
    try:
        with open(source_path, encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            headers = list(reader.fieldnames or [])
            rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        return {'ok': False, 'error': f'读取导入源失败：{error}'}
    if not headers:
        return {'ok': False, 'error': '导入源 CSV 没有表头'}
    lowered = {str(item): str(item).strip().lower() for item in headers}
    time_col = ''
    for key, low in lowered.items():
        if low in ('datetime', 'time', 'timestamp', 'date', 'index'):
            time_col = key
            break
    value_col = ''
    for key, low in lowered.items():
        if _security.canonical_field(low) == field_name \
                or low == field_name:
            value_col = key
            break
    if not time_col:
        time_col = headers[0]
    if not value_col:
        if len(headers) >= 2:
            value_col = headers[1] if headers[0] == time_col else headers[0]
        else:
            return {'ok': False,
                    'error': f'导入源缺少字段 {field_name}（列：{headers[:8]}）'}
    points = [(row.get(time_col), row.get(value_col)) for row in rows]
    result = write_sidecar(main_path, field_name, points)
    if result.get('ok'):
        result['source'] = source_path
    return result


# ---------------------------------------------------------------- provider
_PROVIDERS: dict[str, dict[str, Any]] = {}


def register_provider(name: str, fetcher: Callable[..., Any], *,
                      billing: str = 'free',
                      requires_network: bool = True,
                      note: str = '') -> dict[str, Any]:
    key = str(name or '').strip().lower()
    if not key or not callable(fetcher):
        return {'ok': False, 'error': 'provider 名称和函数不能为空'}
    info = {
        'name': key,
        'fetcher': fetcher,
        'billing': str(billing or 'free').lower(),
        'requires_network': bool(requires_network),
        'note': str(note or ''),
    }
    _PROVIDERS[key] = info
    return {'ok': True, 'provider': _public_provider(info)}


def unregister_provider(name: str) -> bool:
    return _PROVIDERS.pop(str(name or '').strip().lower(), None) is not None


def _public_provider(info: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in info.items() if key != 'fetcher'}


def providers() -> list[dict[str, Any]]:
    return [_public_provider(_PROVIDERS[key])
            for key in sorted(_PROVIDERS)]


def generate_sidecar(main_path: str, field: str, provider_name: str,
                     *, allow_network: bool = False,
                     confirm_paid: bool = False,
                     symbol: str = '', start: str = '',
                     end: str = '') -> dict[str, Any]:
    """用已注册外部 provider 生成 sidecar（网络 / 付费显式确认）✓"""
    key = str(provider_name or '').strip().lower()
    info = _PROVIDERS.get(key)
    if info is None:
        return {'ok': False,
                'error': f'未注册的派生数据 provider：{provider_name or "—"}'}
    if info.get('requires_network') and not allow_network:
        return {'ok': False, 'need_network': True,
                'error': '该 provider 需要网络：请显式勾选 allow_network'}
    if info.get('billing') == 'paid' and not confirm_paid:
        return {'ok': False, 'need_confirm_paid': True,
                'error': '该 provider 为付费源：请勾选 confirm_paid'}
    symbol = str(symbol or os.path.splitext(
        os.path.basename(str(main_path or '')))[0])
    try:
        points = info['fetcher'](symbol, _security.canonical_field(field),
                                 start=str(start or ''), end=str(end or ''))
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'provider 取数失败：{error}'}
    if not points:
        return {'ok': False, 'error': 'provider 没有返回数据'}
    result = write_sidecar(main_path, field, points)
    if result.get('ok'):
        result['provider'] = key
    return result


def _akshare_provider(symbol: str, field: str, start: str = '',
                      end: str = '') -> list[tuple[Any, Any]]:
    """AkShare 可选适配（需显式允许网络 + 已安装 akshare）✓"""
    try:
        import akshare as ak  # type: ignore
    except Exception as error:                                   # noqa: BLE001
        raise RuntimeError(
            '未安装 akshare（pip install "minibt[news]"）') from error
    if field != 'open_interest':
        raise RuntimeError(
            'AkShare 适配目前只支持 open_interest（持仓量）')
    frame = ak.futures_zh_daily_sina(symbol=str(symbol or ''))
    if frame is None or not hasattr(frame, 'columns'):
        return []
    columns = {str(name).lower(): str(name) for name in frame.columns}
    time_col = columns.get('date') or columns.get('datetime') \
        or list(frame.columns)[0]
    value_col = columns.get('hold') or columns.get('open_interest') \
        or columns.get('position')
    if not value_col:
        raise RuntimeError('AkShare 返回数据里没有持仓量列（hold）')
    points = []
    for time_value, value in zip(frame[time_col].tolist(),
                                 frame[value_col].tolist()):
        text = str(time_value)
        if start and text < str(start):
            continue
        if end and text > str(end):
            continue
        points.append((text, value))
    return points


register_provider(
    'akshare', _akshare_provider, billing='free', requires_network=True,
    note='AkShare 可选依赖（open_interest / hold），默认不联网')


__all__ = [
    'DERIVED_FIELDS', 'providers', 'register_provider',
    'unregister_provider', 'generate_sidecar', 'import_sidecar',
    'write_sidecar', 'scan_sidecars', 'sidecar_paths',
    'existing_sidecar', 'is_sidecar_file',
]
