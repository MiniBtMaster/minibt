# coding: utf-8
"""中国期货节假日表（避免休市日被行情僵死看门狗误判为断线重连）。

数据来源：天勤公开日历 ``shinny_chinese_holiday.json``（与 TqSdk 自带交易日历
同源）。首次联网抓取后缓存到 ``~/.minibt/cn_holidays.json``，后续直接读缓存；
抓取在后台线程进行，网络失败不影响交易 / 行情功能。
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

URL = os.getenv(
    'TQ_CHINESE_HOLIDAY_URL',
    'https://files.shinnytech.com/shinny_chinese_holiday.json')
CACHE = Path.home() / '.minibt' / 'cn_holidays.json'
_FRESH_SECONDS = 20 * 3600.0

_lock = threading.Lock()
_dates: set[str] = set()
_loaded_at = 0.0
_loading = False
_cache_checked = False
_last_attempt = 0.0


def _read_cache() -> tuple[set[str], float]:
    try:
        raw = json.loads(CACHE.read_text(encoding='utf-8'))
    except Exception:                                        # noqa: BLE001
        return set(), 0.0
    dates = raw.get('dates') if isinstance(raw, dict) else raw
    fetched_at = float(raw.get('fetched_at') or 0.0) if isinstance(raw, dict) else 0.0
    if not isinstance(dates, (list, tuple)):
        return set(), 0.0
    return {str(item) for item in dates if str(item or '').strip()}, fetched_at


def _write_cache(dates: set[str]) -> None:
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE.with_suffix('.json.tmp')
        tmp.write_text(json.dumps({
            'fetched_at': time.time(),
            'dates': sorted(dates),
        }, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, CACHE)
    except Exception:                                        # noqa: BLE001
        ...


def _fetch_worker() -> None:
    global _dates, _loaded_at, _loading
    dates: set[str] = set()
    try:
        request = urllib.request.Request(
            URL, headers={'User-Agent': 'minibt-desk/1.0'})
        with urllib.request.urlopen(request, timeout=8.0) as response:
            payload = json.loads(response.read().decode('utf-8'))
        if isinstance(payload, list):
            dates = {str(item).strip() for item in payload
                     if str(item or '').strip()}
    except Exception:                                        # noqa: BLE001
        dates = set()
    with _lock:
        _loading = False
        if dates:
            _dates = set(dates)
            _loaded_at = time.time()
            _write_cache(dates)


def ensure_loaded_async(force: bool = False) -> None:
    """后台加载节假日表；缓存 20 小时内不重复联网 ✓"""
    global _dates, _loaded_at, _loading, _cache_checked, _last_attempt
    with _lock:
        if not _cache_checked:
            _cache_checked = True
            dates, fetched_at = _read_cache()
            if dates:
                _dates = dates
                _loaded_at = fetched_at
        if _loading:
            return
        if not force and _loaded_at and time.time() - _loaded_at < _FRESH_SECONDS:
            return
        if not force and time.time() - _last_attempt < 600.0:
            return
        _loading = True
        _last_attempt = time.time()
    threading.Thread(
        target=_fetch_worker, daemon=True,
        name='desk-cn-holidays').start()


def holiday_dates() -> set[str]:
    ensure_loaded_async()
    with _lock:
        return set(_dates)


def is_holiday(day: _dt.date | str | None = None) -> bool:
    if isinstance(day, _dt.date):
        key = day.isoformat()
    elif day:
        key = str(day)[:10]
    else:
        key = _dt.date.today().isoformat()
    return key in holiday_dates()


def is_holiday_now(now: float | None = None) -> bool:
    if now is None:
        day = _dt.date.today()
    else:
        day = _dt.datetime.fromtimestamp(float(now)).date()
    return is_holiday(day)
