"""共享交易日历 / 节假日配置（单一来源：``minibt/desk/market_holidays.json``）✓

每年底只需要更新 JSON（含半日市）；前端用
``jslib/scripts/sync-market-holidays.mjs`` 生成 ``market-holidays-data.ts``，
后端 ``notify`` / ``quote_heatmap`` 直接读 JSON。缺年份时回退到最近年度
同月日，避免忘更新时整年失效。
"""
from __future__ import annotations

import json
import os
import time
from datetime import date as _date
from datetime import timedelta
from typing import Any, Iterable

_PATH = os.path.join(os.path.dirname(__file__), 'market_holidays.json')
_CACHE: dict[str, Any] = {'mtime': -1.0, 'data': None}
_OVERRIDE_CACHE: dict[str, Any] = {'mtime': -1.0, 'data': None}
#: 支持维护节假日的市场（2026-12-25 扩到 JP / UK / DE / FR ✓）
_MARKETS = ('CN', 'HK', 'US', 'JP', 'UK', 'DE', 'FR')


def _override_path() -> str:
    override = str(os.environ.get('MINIBT_MARKET_CALENDAR_OVERRIDE') or '').strip()
    if override:
        return override
    return os.path.join(os.path.expanduser('~'), '.minibt',
                        'market_calendar_overrides.json')


def _read_override() -> dict[str, Any]:
    path = _override_path()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = -1.0
    data = _OVERRIDE_CACHE.get('data')
    if data is not None and _OVERRIDE_CACHE.get('mtime') == mtime:
        return data
    try:
        with open(path, encoding='utf-8') as handle:
            loaded = json.load(handle)
        data = loaded if isinstance(loaded, dict) else {}
    except Exception:                                            # noqa: BLE001
        data = {}
    _OVERRIDE_CACHE.update({'mtime': mtime, 'data': data})
    return data


def _write_override(data: dict[str, Any]) -> str:
    path = _override_path()
    try:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        _OVERRIDE_CACHE.update({'mtime': -1.0, 'data': None})
    except Exception:                                            # noqa: BLE001
        ...
    return path


def config_path() -> str:
    return _PATH


def _load() -> dict[str, Any]:
    try:
        mtime = os.path.getmtime(_PATH)
    except OSError:
        mtime = -1.0
    data = _CACHE.get('data')
    if data is not None and _CACHE.get('mtime') == mtime:
        return data
    try:
        with open(_PATH, encoding='utf-8') as handle:
            loaded = json.load(handle)
        data = loaded if isinstance(loaded, dict) else {}
    except Exception:                                            # noqa: BLE001
        data = {}
    _CACHE.update({'mtime': mtime, 'data': data})
    return data


def _dates(section: str, market: str) -> set[str]:
    raw = (_load().get(section) or {}).get(str(market or '').upper()) or []
    return {str(item)[:10] for item in raw if str(item or '').strip()}


def _override_dates(section: str, market: str) -> set[str]:
    raw = (_read_override().get(section) or {}).get(
        str(market or '').upper()) or []
    return {str(item)[:10] for item in raw if str(item or '').strip()}


def holiday_dates(market: str) -> set[str]:
    return _dates('holidays', market) | _override_dates('holidays', market)


def half_day_dates(market: str) -> set[str]:
    return _dates('half_days', market) | _override_dates('half_days', market)


def import_trade_calendar(dates: Iterable[Any]) -> dict[str, Any]:
    """把在线刷新的交易日历（交易日 ISO 日期）持久化为本地覆盖 ✓

    覆盖文件存的是「覆盖年份的工作日里非交易日 = 节假日」，重启后仍生效。
    """
    trade = {str(item)[:10] for item in dates if str(item or '').strip()}
    if not trade:
        return {'ok': False, 'reason': 'empty'}
    years = sorted({int(item[:4]) for item in trade
                    if len(item) >= 4 and item[:4].isdigit()})
    if not years:
        return {'ok': False, 'reason': 'no-year'}
    holidays: set[str] = set()
    cursor = _date(years[0], 1, 1)
    end = _date(years[-1], 12, 31)
    while cursor <= end:
        if cursor.weekday() < 5:
            text = cursor.isoformat()
            if text not in trade:
                holidays.add(text)
        cursor += timedelta(days=1)
    raw = dict(_read_override())
    raw.setdefault('holidays', {})['CN'] = sorted(holidays)
    raw['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
    raw['source'] = 'trade_calendar'
    out_path = _write_override(raw)
    return {'ok': True, 'years': years, 'holidays': len(holidays),
            'path': out_path}


def _clean_day_text(value: Any) -> str:
    text = _day_text(value)
    if len(text) != 10 or text[4] != '-' or text[7] != '-':
        return ''
    try:
        _date(int(text[:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        return ''
    return text


def import_holiday_days(market: str, days: Iterable[Any], *,
                        section: str = 'holidays',
                        source: str = 'manual') -> dict[str, Any]:
    """手工 / 导入 JSON 写入某市场本地覆盖（节假日或半日市）✓"""
    key = str(market or '').strip().upper()
    if key not in _MARKETS:
        return {'ok': False, 'reason': 'market', 'market': key}
    sec = 'half_days' if str(section or '').strip().lower() == 'half_days'         else 'holidays'
    raw_items = list(days) if isinstance(days, (list, tuple, set)) else []
    clean: list[str] = []
    bad: list[str] = []
    for item in raw_items:
        text = _clean_day_text(item)
        if text:
            clean.append(text)
        elif str(item or '').strip():
            bad.append(str(item)[:20])
    if bad:
        return {'ok': False, 'reason': 'bad-date', 'bad': bad[:5],
                'market': key}
    if not clean:
        return {'ok': False, 'reason': 'empty', 'market': key}
    unique = sorted(set(clean))
    raw = dict(_read_override())
    section_map = raw.get(sec)
    if not isinstance(section_map, dict):
        section_map = {}
    section_map[key] = unique
    raw[sec] = section_map
    raw['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
    raw['source'] = str(source or 'manual')
    out_path = _write_override(raw)
    _OVERRIDE_CACHE.update({'mtime': -1.0, 'data': None})
    return {'ok': True, 'market': key, 'section': sec,
            'count': len(unique), 'path': out_path}


def preview_holiday_days(market: str, days: Iterable[Any], *,
                         section: str = 'holidays') -> dict[str, Any]:
    """导入前预览：不落盘，只统计新增 / 覆盖 / 内置保留 ✓"""
    key = str(market or '').strip().upper()
    if key not in _MARKETS:
        return {'ok': False, 'reason': 'market', 'market': key}
    sec = 'half_days' if str(section or '').strip().lower() == 'half_days' \
        else 'holidays'
    raw_items = list(days) if isinstance(days, (list, tuple, set)) else []
    clean: list[str] = []
    bad: list[str] = []
    for item in raw_items:
        text = _clean_day_text(item)
        if text:
            clean.append(text)
        elif str(item or '').strip():
            bad.append(str(item)[:20])
    unique = sorted(set(clean))
    builtin = _dates(sec, key)
    unique_set = set(unique)
    conflicts = sorted(unique_set & builtin)
    new_days = sorted(unique_set - builtin)
    kept = sorted(builtin - unique_set)
    years = sorted({int(item[:4]) for item in unique
                    if len(item) >= 4 and item[:4].isdigit()})
    return {
        'ok': not bad and bool(unique),
        'reason': ('bad-date' if bad else ('' if unique else 'empty')),
        'dry_run': True,
        'market': key,
        'section': sec,
        'days': len(unique),
        'bad': bad[:5],
        'bad_count': len(bad),
        'years': years,
        'conflicts': conflicts[:50],
        'conflict_count': len(conflicts),
        'new_count': len(new_days),
        'kept_count': len(kept),
        'from': unique[0] if unique else '',
        'to': unique[-1] if unique else '',
    }


def clear_override(market: str = '') -> None:
    raw = dict(_read_override())
    key = str(market or '').upper()
    if key:
        for section in ('holidays', 'half_days'):
            values = raw.get(section)
            if isinstance(values, dict):
                values.pop(key, None)
    else:
        raw = {}
    _write_override(raw)


def override_info() -> dict[str, Any]:
    raw = _read_override()
    added = {market: sorted(_override_dates('holidays', market)
                            - _dates('holidays', market))
             for market in _MARKETS}
    replaced = {market: sorted(_override_dates('holidays', market)
                               & _dates('holidays', market))
                for market in _MARKETS}
    return {
        # ★ 哪些日期是**用户覆盖新增**的 / 与内置重复的（UI 区分显示用 ✓）
        'added': added,
        'duplicated': replaced,
        'path': _override_path(),
        'exists': os.path.isfile(_override_path()),
        'updated': str(raw.get('updated') or ''),
        'source': str(raw.get('source') or ''),
        'holidays': {market: len(_override_dates('holidays', market))
                     for market in _MARKETS},
        'half_days': {market: len(_override_dates('half_days', market))
                      for market in _MARKETS},
    }


def builtin_holidays() -> dict[str, set[str]]:
    return {market: holiday_dates(market) for market in _MARKETS}


def _day_text(day: Any) -> str:
    if isinstance(day, _date):
        return day.isoformat()
    return str(day or '').strip()[:10]


def _fallback_year(dates: set[str], year: str) -> str:
    years = sorted({item[:4] for item in dates if len(item) >= 4})
    chosen = ''
    for candidate in years:
        if candidate <= year:
            chosen = candidate
    if not chosen and years:
        chosen = years[0]
    return chosen


def _listed(dates: set[str], day: Any) -> bool:
    if not dates:
        return False
    text = _day_text(day)
    if not text:
        return False
    if any(len(item) >= 10 for item in dates):
        year = text[:4]
        if any(item.startswith(year + '-') for item in dates):
            return text in dates
        fallback = _fallback_year(dates, year)
        return bool(fallback) and any(
            item.startswith(fallback + '-') and item[5:] == text[5:]
            for item in dates)
    return text[5:] in dates


def is_holiday(market: str, day: Any) -> bool:
    return _listed(holiday_dates(market), day)


def is_half_day(market: str, day: Any) -> bool:
    return _listed(half_day_dates(market), day)


def _mmdd_for_year(dates: set[str], year: int | None) -> set[str]:
    if year is None:
        return {item[5:] for item in dates if len(item) >= 10}
    year_text = str(year)
    matched = {item[5:] for item in dates
               if item.startswith(year_text + '-')}
    if matched:
        return matched
    fallback = _fallback_year(dates, year_text)
    return {item[5:] for item in dates
            if fallback and item.startswith(fallback + '-')}


def mmdd_for_year(market: str, year: int | None = None) -> set[str]:
    return _mmdd_for_year(holiday_dates(market), year)


def half_days_for_year(market: str, year: int | None = None) -> set[str]:
    return _mmdd_for_year(half_day_dates(market), year)


def years(market: str) -> list[int]:
    return sorted({int(item[:4]) for item in holiday_dates(market)
                   if len(item) >= 4 and item[:4].isdigit()})

def reload() -> None:
    """清空内存缓存（下次读取重新按 mtime 加载 JSON）✓"""
    _CACHE.update({'mtime': -1.0, 'data': None})
    _OVERRIDE_CACHE.update({'mtime': -1.0, 'data': None})


def years_map(market: str) -> list[int]:
    return sorted({int(item[:4]) for item in holiday_dates(market)
                   if len(item) >= 4 and item[:4].isdigit()})


def snapshot() -> dict[str, Any]:
    """给前端的当前日历快照（节假日 + 半日市）✓

    ★ 2026-12-25：**分开给出内置 / 覆盖**两层（用户分不清「这几天是官方库里
      自带的，还是我自己导入的」→ 现在 `holidays` 仍是合并结果，另加
      `builtin` / `custom` 两组键 ✓）
    """
    return {
        'version': int(_load().get('version') or 0),
        'updated': str(_load().get('updated') or ''),
        'years': {market: years_map(market) for market in _MARKETS},
        'holidays': {market: sorted(holiday_dates(market))
                     for market in _MARKETS},
        'half_days': {market: sorted(half_day_dates(market))
                      for market in _MARKETS},
        # 内置（仓库里的 market_holidays.json）vs 覆盖（用户导入 / 手工改的）✓
        'builtin': {market: sorted(_dates('holidays', market))
                    for market in _MARKETS},
        'custom': {market: sorted(_override_dates('holidays', market))
                   for market in _MARKETS},
        'builtin_half_days': {market: sorted(_dates('half_days', market))
                              for market in _MARKETS},
        'custom_half_days': {market: sorted(_override_dates('half_days',
                                                            market))
                             for market in _MARKETS},
        'override': override_info(),
    }


def status() -> dict[str, Any]:
    """节假日配置检查结果（设置页「检查配置」用）✓"""
    payload = snapshot()
    years = payload['years']
    missing: list[str] = []
    for market in _MARKETS:
        if not years.get(market):
            missing.append(f'{market}:无数据')
            continue
        latest = max(years[market])
        if latest < 2027:
            missing.append(f'{market}:缺 2027+（最新 {latest}）')
    payload.update({
        'source': _PATH,
        'exists': os.path.isfile(_PATH),
        'missing': missing,
        'ok': not missing,
    })
    return payload
