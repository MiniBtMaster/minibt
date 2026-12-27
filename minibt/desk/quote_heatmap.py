"""行情报价热力图：数据获取 + 分组（供 QuoteCommands 调用）✓

股票热力图**不走富途订阅池**（正股额度只有 100 且退订受限）——
优先走东方财富批量 clist 一次拿全市场（涨跌幅 / 成交额 / 市值 /
行业 / 概念），东财限流时改用腾讯 / 新浪行情（**不能再用
`akshare.stock_*_spot_em`**：它内部也走东财 push2，会撞同一个限流）。
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, time as dtime
from typing import Any

from . import market_calendar as _market_calendar

#: 交易所 / 市场代码 → 中文标签
EXCHANGE_LABELS = {
    'CFFEX': '中金所', 'SHFE': '上期所', 'DCE': '大商所',
    'CZCE': '郑商所', 'INE': '能源交易中心', 'GFEX': '广期所',
    'SSE': '上交所', 'SZSE': '深交所', 'BSE': '北交所',
    'HK': '港股', 'US': '美股',
    'BINANCE': '币安', 'BINANCEUM': '币安U本位', 'BINANCECM': '币安币本位',
    'OKX': '欧易', 'OKXSWAP': '欧易U本位', 'BYBIT': 'Bybit',
    'BYBITLIN': 'Bybit U本位', 'GATE': 'Gate', 'KQD': '外盘主连',
}

MAX_GROUPS = 24
MAX_ITEMS_PER_GROUP = 35
#: 大写三连 / 五连常用阈值（亿元）
CAP_TIERS = ((5000.0, '超大盘'), (1000.0, '大盘'),
             (300.0, '中盘'), (100.0, '小盘'))
#: 股票只拉成交额前 N 名（东财一次全市场 pz=6000 又慢又容易触发限流）
MAX_STOCK_ROWS = 1000
#: 股票失败退避：10s → 20s → 40s → 60s
_BACKOFF_BASE = 10.0
_BACKOFF_MAX = 60.0
#: 东财 push2 被限流后的冷却时间（期间直接用备用源，不再撞东财）
_EM_COOLDOWN = 300.0
_EM_BLOCKED_UNTIL = 0.0          # 旧版全局冷却（测试 / 兼容）
_EM_BLOCKED_UNTIL_BY_MARKET: dict[str, float] = {}
_EM_PROBE_MARK: dict[str, float] = {}
_EM_PROBE_LEVEL: dict[str, int] = {}
_EM_PROBE_DELAYS = (300.0, 600.0, 1200.0)   # 探测失败退避 5 / 10 / 20 分钟
_HISTORY_LIMIT = 20
_SOURCE_HEALTH: dict[str, dict[str, Any]] = {
    name: {'status': 'idle', 'last_ok': '', 'last_error': '',
           'latency_ms': None, 'msg': '',
           'ok_count': 0, 'fail_count': 0, 'avg_latency_ms': None,
           'history': []}
    for name in ('eastmoney', 'tencent', 'sina')
}
#: 各市场可用的股票行情源（按兜底优先级）
_SOURCE_MARKETS = {
    'CN': ('eastmoney', 'tencent', 'sina'),
    'HK': ('eastmoney', 'sina'),
    'US': ('eastmoney',),
}


def _mark_source(name: str, ok: bool, started: float,
                 message: str = '') -> None:
    entry = _SOURCE_HEALTH.setdefault(name, {
        'status': 'idle', 'last_ok': '', 'last_error': '',
        'latency_ms': None, 'msg': '',
        'ok_count': 0, 'fail_count': 0, 'avg_latency_ms': None,
        'history': []})
    elapsed = max(0, int(round((time.monotonic() - started) * 1000)))
    entry['latency_ms'] = elapsed
    history = entry.get('history')
    if not isinstance(history, list):
        history = []
        entry['history'] = history
    history.append({'at': round(time.time(), 1), 'ok': bool(ok), 'ms': elapsed})
    if len(history) > _HISTORY_LIMIT:
        del history[:-_HISTORY_LIMIT]
    if ok:
        entry['status'] = 'ok'
        entry['last_ok'] = time.strftime('%H:%M:%S')
        entry['msg'] = ''
        count = int(entry.get('ok_count') or 0) + 1
        entry['ok_count'] = count
        total = float(entry.get('latency_sum_ms') or 0.0) + elapsed
        entry['latency_sum_ms'] = total
        entry['avg_latency_ms'] = round(total / count, 1)
    else:
        entry['status'] = 'error'
        entry['last_error'] = time.strftime('%H:%M:%S')
        entry['msg'] = str(message or '')[:200]
        entry['fail_count'] = int(entry.get('fail_count') or 0) + 1


def _em_blocked_until(market: str = '') -> float:
    key = str(market or '').upper()
    values = [float(_EM_BLOCKED_UNTIL or 0.0)]
    if key:
        values.append(float(_EM_BLOCKED_UNTIL_BY_MARKET.get(key) or 0.0))
    else:
        values.extend(float(value or 0.0)
                      for value in _EM_BLOCKED_UNTIL_BY_MARKET.values())
    return max(values) if values else 0.0


def _em_cooldown_remaining(market: str = '') -> float:
    return max(0.0, _em_blocked_until(market) - time.monotonic())


def _em_probe_due(market: str) -> bool:
    """冷却刚到期且尚未探测过 → 允许轻量探测一次 ✓"""
    key = str(market or '').upper()
    deadline = float(_EM_BLOCKED_UNTIL_BY_MARKET.get(key) or 0.0)
    if deadline <= 0.0 or time.monotonic() < deadline:
        return False
    marked = float(_EM_PROBE_MARK.get(key) or 0.0)
    return abs(marked - deadline) > 1e-6


def probe_eastmoney(market: str) -> bool:
    """冷却到期后轻量探测一次东财（pz=1）；成功则清冷却恢复元数据 ✓"""
    key = str(market or 'CN').upper()
    if key not in _SOURCE_MARKETS:
        key = 'CN'
    if not _em_probe_due(key):
        return False
    deadline = float(_EM_BLOCKED_UNTIL_BY_MARKET.get(key) or 0.0)
    _EM_PROBE_MARK[key] = deadline
    started = time.monotonic()
    try:
        rows = _fetch_em_rows(key, pz=1)
        if rows:
            _mark_source('eastmoney', True, started)
            _EM_BLOCKED_UNTIL_BY_MARKET.pop(key, None)
            _EM_PROBE_MARK.pop(key, None)
            _EM_PROBE_LEVEL.pop(key, None)
            return True
        _mark_source('eastmoney', False, started, '探测返回空数据')
    except Exception as exc:                                     # noqa: BLE001
        _mark_source('eastmoney', False, started, repr(exc))
    level = int(_EM_PROBE_LEVEL.get(key, 0) or 0)
    index = max(0, min(level, len(_EM_PROBE_DELAYS) - 1))
    delay = _EM_PROBE_DELAYS[index]
    _EM_BLOCKED_UNTIL_BY_MARKET[key] = time.monotonic() + delay
    _EM_PROBE_LEVEL[key] = min(level + 1, len(_EM_PROBE_DELAYS) - 1)
    _EM_PROBE_MARK.pop(key, None)
    return False


def force_probe_eastmoney(market: str = 'CN') -> bool:
    """手动立即探测东财（忽略冷却，但仍记录成功 / 失败与退避）✓"""
    key = str(market or 'CN').upper()
    if key not in _SOURCE_MARKETS:
        key = 'CN'
    _EM_BLOCKED_UNTIL_BY_MARKET[key] = time.monotonic() - 1.0
    _EM_PROBE_MARK.pop(key, None)
    return probe_eastmoney(key)


def source_health() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, item in _SOURCE_HEALTH.items():
        entry = dict(item)
        entry.pop('latency_sum_ms', None)
        history = entry.get('history')
        entry['history'] = ([dict(row) for row in history[-_HISTORY_LIMIT:]
                             if isinstance(row, dict)]
                            if isinstance(history, list) else [])
        if name == 'eastmoney':
            now = time.monotonic()
            by_market = {
                key: round(max(0.0, _em_blocked_until(key) - now), 1)
                for key in ('CN', 'HK', 'US')
            }
            entry['cooldown_by_market'] = by_market
            entry['cooldown_total'] = round(_EM_COOLDOWN, 1)
            entry['probe_levels'] = {
                key: int(_EM_PROBE_LEVEL.get(key, 0) or 0)
                for key in ('CN', 'HK', 'US')
            }
            probe_states: dict[str, str] = {}
            next_probe_in: dict[str, float] = {}
            for mk in ('CN', 'HK', 'US'):
                remain_mk = float(by_market.get(mk) or 0.0)
                if remain_mk > 0:
                    probe_states[mk] = 'cooldown'
                    next_probe_in[mk] = remain_mk
                elif _em_probe_due(mk):
                    probe_states[mk] = 'due'
                    next_probe_in[mk] = 0.0
                else:
                    probe_states[mk] = 'idle'
                    next_probe_in[mk] = 0.0
            entry['probe_states'] = probe_states
            entry['next_probe_in'] = next_probe_in
            probe_next_delay: dict[str, float] = {}
            probe_retry_left: dict[str, int] = {}
            for mk in ('CN', 'HK', 'US'):
                level = int(_EM_PROBE_LEVEL.get(mk, 0) or 0)
                index = max(0, min(level, len(_EM_PROBE_DELAYS) - 1))
                probe_next_delay[mk] = round(
                    float(_EM_PROBE_DELAYS[index]), 1)
                probe_retry_left[mk] = max(
                    0, len(_EM_PROBE_DELAYS) - level)
            entry['probe_next_delay'] = probe_next_delay
            entry['probe_retry_left'] = probe_retry_left
            remain = max(by_market.values()) if by_market else 0.0
            entry['cooldown'] = round(remain, 1)
            if remain > 0:
                entry['status'] = 'cooldown'
        out[name] = entry
    return out


def reset_source_cooldown(market: str = '') -> None:
    """手动重置东财冷却（可按市场；不传 = 全部）✓"""
    global _EM_BLOCKED_UNTIL
    key = str(market or '').upper()
    if key:
        _EM_BLOCKED_UNTIL_BY_MARKET.pop(key, None)
        _EM_PROBE_MARK.pop(key, None)
        _EM_PROBE_LEVEL.pop(key, None)
    else:
        _EM_BLOCKED_UNTIL = 0.0
        _EM_BLOCKED_UNTIL_BY_MARKET.clear()
        _EM_PROBE_MARK.clear()
        _EM_PROBE_LEVEL.clear()
    entry = _SOURCE_HEALTH.setdefault('eastmoney', {
        'status': 'idle', 'last_ok': '', 'last_error': '',
        'latency_ms': None, 'msg': '',
        'ok_count': 0, 'fail_count': 0, 'avg_latency_ms': None,
        'history': []})
    entry['status'] = 'idle'
    entry['msg'] = ''
    entry['last_error'] = ''
    entry['fail_count'] = 0
    entry['history'] = []


def recommended_source(market: str = 'CN') -> str:
    """按已观察的健康度推荐股票行情源 ✓

    - 东财有元数据加成（行业 / 概念 / 市值），正常时默认仍选东财；
    - 冷却 / 连续失败会显著降权，正常且平均延迟低的备用源胜出；
    - 用最近 20 次成功率 + 延迟，并加 30 分滞后阈值，避免单次波动频繁切源；
    - 只使用已有健康记录，不额外发探测请求。
    """
    key = str(market or 'CN').upper()
    if key not in _SOURCE_MARKETS:
        key = 'CN'
    available = _SOURCE_MARKETS[key]
    health = source_health()
    if 'eastmoney' in health:
        em = dict(health['eastmoney'])
        remain = _em_cooldown_remaining(key)
        raw_status = str((_SOURCE_HEALTH.get('eastmoney') or {}).get(
            'status') or 'idle')
        em['status'] = 'cooldown' if remain > 0 else raw_status
        em['cooldown'] = round(remain, 1)
        health['eastmoney'] = em

    def score(name: str) -> float:
        item = health.get(name) or {}
        status = str(item.get('status') or 'idle')
        history = [row for row in (item.get('history') or [])
                   if isinstance(row, dict)][-10:]
        if history:
            oks = sum(1 for row in history if row.get('ok'))
            fails = len(history) - oks
            latencies = [float(row.get('ms')) for row in history
                         if row.get('ok') and row.get('ms') is not None]
            latency = (sum(latencies) / len(latencies)
                       if latencies else None)
            streak = 0
            for row in reversed(history):
                if row.get('ok'):
                    break
                streak += 1
        else:
            oks = int(item.get('ok_count') or 0)
            fails = int(item.get('fail_count') or 0)
            latency = item.get('avg_latency_ms') or item.get('latency_ms')
            streak = fails if status == 'error' else 0
        value = oks * 6.0 - fails * 14.0
        if streak >= 2:
            value -= 40.0 * min(streak, 5)
        if status == 'cooldown':
            value -= 1000.0
        elif status == 'error':
            value -= 10.0 if streak < 2 else 40.0
        elif status == 'ok':
            value += 30.0
        if name == 'eastmoney':
            value += 120.0                                  # 保留元数据偏好
        if latency is not None:
            try:
                value -= min(float(latency), 5000.0) / 1000.0
            except (TypeError, ValueError):
                pass
        return value

    scores = {name: score(name) for name in available}
    top = max(scores.values()) if scores else 0.0
    # 按优先级（东财 → 腾讯 → 新浪）取首个与最高分相差 ≤ 30 的源：
    # 单次延迟波动不会立刻把推荐源切走 ✓
    for name in available:
        if scores[name] >= top - 30.0:
            return name
    return available[0] if available else 'auto'

#: 东方财富 clist 地址（TalyxTerminal 同款，单次请求拿全市场）
_EM_URLS = (
    'https://push2delay.eastmoney.com/api/qt/clist/get',
    'https://push2.eastmoney.com/api/qt/clist/get',
)
_EM_PRIMARY_FIELDS = 'f2,f3,f5,f6,f12,f13,f14,f20,f21,f100,f102,f103'
_EM_FS = {
    'CN': 'm:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048',
    'HK': 'm:128+t:3,m:128+t:4,m:128+t:1,m:128+t:2',
    'US': 'm:105,m:106,m:107',
}


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


def exchange_of(symbol: str) -> str:
    """`CFFEX.IF2606` → `CFFEX`；`KQ.m@CFFEX.IF` → `CFFEX` ✓"""
    text = str(symbol or '').strip().upper()
    if text.startswith('KQ.') and '@' in text:
        text = text.split('@', 1)[1]
    return text.split('.', 1)[0] if '.' in text else text


def exchange_label(code: str) -> str:
    key = str(code or '').upper()
    return EXCHANGE_LABELS.get(key, key or '其他')


def stock_source_market(exchange: str) -> str:
    """股票交易所 chip → 拉取来源市场（CN / HK / US）✓"""
    key = str(exchange or '').upper()
    if key in ('HK', 'HKEX'):
        return 'HK'
    if key in ('US', 'NASDAQ', 'NYSE', 'AMEX'):
        return 'US'
    return 'CN'


def _parse_em_rows(payload: dict, market: str) -> list[dict[str, Any]]:
    data = (payload or {}).get('data') or {}
    diff = data.get('diff')
    items = (list(diff.values()) if isinstance(diff, dict)
             else diff if isinstance(diff, list) else [])
    rows: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        raw_code = str(item.get('f12') or '').strip()
        name = str(item.get('f14') or '').strip()
        if not raw_code or not name:
            continue
        if market == 'CN':
            flag = item.get('f13')
            if flag == 1 or raw_code.startswith('6'):
                suffix = 'SSE'
            elif raw_code.startswith(('8', '4', '92')):
                suffix = 'BSE'
            else:
                suffix = 'SZSE'
            symbol = f'{suffix}.{raw_code}'
        elif market == 'HK':
            symbol = f'HK.{raw_code.zfill(5)}'
        else:
            symbol = f'US.{raw_code.upper()}'
        industry = str(item.get('f100') or '').strip()
        if industry in ('', '-', 'None'):
            industry = ''
        region = str(item.get('f102') or '').strip()
        if region in ('', '-', 'None'):
            region = ''
        concepts: list[str] = []
        raw_concepts = str(item.get('f103') or '').strip()
        if raw_concepts and raw_concepts not in ('-', 'None'):
            for part in raw_concepts.replace('，', ',').split(','):
                name_part = part.strip()
                if name_part and name_part not in concepts:
                    concepts.append(name_part)
        rows.append({
            'symbol': symbol,
            'name': name,
            'last': _num(item.get('f2')),
            'chg_pct': _num(item.get('f3')),
            'volume': _num(item.get('f5')),
            'amount': _num(item.get('f6')),
            'cap': _num(item.get('f20')),
            'float_cap': _num(item.get('f21')),
            'industry': industry,
            'region': region,
            'concepts': concepts,
        })
    return rows


def _fetch_em_rows(market: str, pz: int = MAX_STOCK_ROWS,
                   timeout: float = 12.0) -> list[dict[str, Any]]:
    params = {
        'pn': '1', 'pz': str(pz), 'po': '1', 'np': '1',
        'fltt': '2', 'invt': '2', 'fid': 'f6',
        'fs': _EM_FS.get(market, _EM_FS['CN']),
        'fields': _EM_PRIMARY_FIELDS,
    }
    query = urllib.parse.urlencode(params)
    last_error: Exception | None = None
    for base in _EM_URLS:
        try:
            req = urllib.request.Request(
                f'{base}?{query}',
                headers={'User-Agent': 'Mozilla/5.0',
                         'Referer': 'https://quote.eastmoney.com/'})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode('utf-8', 'ignore'))
            rows = _parse_em_rows(payload, market)
            if rows:
                return rows
        except Exception as error:                               # noqa: BLE001
            last_error = error
            text = repr(error)
            if ('RemoteDisconnected' in text
                    or 'Connection aborted' in text
                    or 'ConnectionReset' in text):
                break
            continue
    if last_error is not None:
        raise last_error
    return []


def _cn_symbol(code: Any) -> str:
    """`sh600519` / `600519` → `SSE.600519` ✓"""
    text = str(code or '').strip().lower()
    prefix = ''
    if text.startswith(('sh', 'sz', 'bj')):
        prefix = text[:2]
        ticker = text[2:]
    else:
        ticker = text
    if not ticker:
        return ''
    if ticker.isdigit() and len(ticker) < 6:
        ticker = ticker.zfill(6)
    if prefix == 'sh' or (not prefix and ticker.startswith('6')):
        suffix = 'SSE'
    elif prefix == 'bj' or (not prefix and ticker.startswith(('8', '4', '92'))):
        suffix = 'BSE'
    else:
        suffix = 'SZSE'
    return f'{suffix}.{ticker}'


# --------------------------------------------------------- 行业/概念元数据落盘
_META_MARKETS = ('CN', 'HK', 'US')
_META_CACHE: dict[str, tuple[float, dict[str, dict]]] = {}


def _meta_path() -> str:
    override = str(os.environ.get('MINIBT_HEATMAP_META') or '').strip()
    if override:
        return override
    return os.path.join(os.path.expanduser('~'), '.minibt',
                        'heatmap_meta.json')


def _meta_of_symbol(symbol: str) -> str:
    head = str(symbol or '').split('.', 1)[0].upper()
    if head in ('SSE', 'SZSE', 'BSE'):
        return 'CN'
    if head == 'HK':
        return 'HK'
    if head == 'US':
        return 'US'
    return ''


def _read_meta_file() -> dict[str, Any]:
    path = _meta_path()
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except Exception:                                            # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def _load_stock_meta(market: str) -> dict[str, dict[str, Any]]:
    key = str(market or 'CN').upper()
    path = _meta_path()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    cached = _META_CACHE.get(key)
    if isinstance(cached, tuple) and cached[0] == mtime:
        return dict(cached[1])
    data = _read_meta_file()
    items = ((data.get('markets') or {}).get(key) or {})
    if not isinstance(items, dict):
        items = {}
    out = {str(symbol): dict(values) for symbol, values in items.items()
           if isinstance(values, dict)}
    _META_CACHE[key] = (mtime, out)
    return dict(out)


def _save_stock_meta(market: str, rows: list[dict[str, Any]]) -> None:
    """把东财返回的行业/概念/地区/市值落盘，备用源期间也能分组 ✓"""
    key = str(market or 'CN').upper()
    fields = ('industry', 'region', 'concepts', 'cap', 'float_cap')
    added: dict[str, dict[str, Any]] = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get('symbol') or '').strip()
        if not symbol:
            continue
        item: dict[str, Any] = {}
        for field in fields:
            value = row.get(field)
            if value:
                item[field] = list(value) if isinstance(value, list) else value
        if item:
            added[symbol] = item
    if not added:
        return
    path = _meta_path()
    try:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        data = _read_meta_file()
        markets = data.get('markets')
        if not isinstance(markets, dict):
            markets = {}
        current = markets.get(key)
        if not isinstance(current, dict):
            current = {}
        changed = False
        for symbol, item in added.items():
            prev = current.get(symbol)
            if not isinstance(prev, dict) or prev != {**prev, **item}:
                current[symbol] = {**prev, **item} \
                    if isinstance(prev, dict) else item
                changed = True
        if not changed:
            return
        markets[key] = current
        data['markets'] = markets
        data['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False)
        os.replace(tmp, path)
        _META_CACHE.pop(key, None)
    except Exception:                                            # noqa: BLE001
        ...


def _apply_stock_meta(rows: list[dict[str, Any]], market: str) -> None:
    meta = _load_stock_meta(market)
    if not meta:
        return
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        prev = meta.get(str(row.get('symbol') or ''))
        if not isinstance(prev, dict):
            continue
        for field in ('industry', 'region', 'concepts',
                      'cap', 'float_cap'):
            if not row.get(field) and prev.get(field):
                value = prev[field]
                row[field] = list(value) if isinstance(value, list) else value


# --------------------------------------------------------- 单票补取（自选/持仓）
_EXTRA_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_EXTRA_TTL = 15.0


def _tencent_code(symbol: str) -> str:
    text = str(symbol or '').strip()
    if '.' not in text:
        return ''
    head, code = text.split('.', 1)
    head = head.upper()
    if head == 'SSE':
        return 'sh' + code
    if head == 'SZSE':
        return 'sz' + code
    if head == 'BSE':
        return 'bj' + code
    if head == 'HK':
        return 'hk' + code.zfill(5)
    if head == 'US':
        return 'us' + code.upper()
    return ''


def _parse_tencent_quote_line(line: str, symbol: str) -> dict[str, Any] | None:
    if '="' not in line:
        return None
    body = line.split('="', 1)[1].rsplit('"', 1)[0]
    parts = body.split('~')
    if len(parts) < 46:
        return None
    name = str(parts[1] or '').strip()
    last = _num(parts[3])
    if not name or last is None or last <= 0:
        return None
    market = _meta_of_symbol(symbol)
    volume = _num(parts[36])
    amount = _num(parts[37])
    if market == 'CN' and amount is not None:
        amount = amount * 10000.0
    cap = _num(parts[44])
    float_cap = _num(parts[45])
    if cap is not None:
        cap = cap * 1e8
    if float_cap is not None:
        float_cap = float_cap * 1e8
    row: dict[str, Any] = {
        'symbol': symbol,
        'name': name,
        'last': last,
        'chg_pct': _num(parts[32]),
        'volume': volume,
        'amount': amount,
        'cap': cap,
        'float_cap': float_cap,
        'industry': '',
        'region': '',
        'concepts': [],
        'source': 'tencent-quote',
    }
    if market == 'CN':
        flag = _limit_flag(row, 'CN')
        if flag:
            row['flags'] = [flag]
    return row


def fetch_extra_rows(symbols: list[str],
                    timeout: float = 8.0) -> list[dict[str, Any]]:
    """按代码补取少量行情（自选/持仓不在 Top1000 时 ✓；腾讯批量）"""
    now = time.monotonic()
    out: list[dict[str, Any]] = []
    pending: list[tuple[str, str]] = []
    for symbol in symbols or []:
        key = str(symbol or '').strip()
        if not key:
            continue
        cached = _EXTRA_CACHE.get(key)
        if isinstance(cached, tuple) and now - float(cached[0]) < _EXTRA_TTL:
            out.append(dict(cached[1]))
            continue
        code = _tencent_code(key)
        if code:
            pending.append((key, code))
    if pending:
        mapping = {code.lower(): symbol for symbol, code in pending}
        for start in range(0, len(pending), 60):
            chunk = pending[start:start + 60]
            query = ','.join(code for _symbol, code in chunk)
            req = urllib.request.Request(
                f'https://qt.gtimg.cn/q={query}',
                headers={'User-Agent': 'Mozilla/5.0',
                         'Referer': 'https://gu.qq.com/'})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    text = resp.read().decode('gbk', 'ignore')
            except Exception:                                    # noqa: BLE001
                continue
            for line in text.split(';'):
                line = line.strip()
                if not line.startswith('v_') or '="' not in line:
                    continue
                asset = line.split('=', 1)[0][2:].strip().lower()
                symbol = mapping.get(asset, '')
                if not symbol:
                    continue
                row = _parse_tencent_quote_line(line, symbol)
                if row is None:
                    continue
                _EXTRA_CACHE[symbol] = (now, row)
                out.append(row)
    for market in _META_MARKETS:
        subset = [row for row in out
                  if _meta_of_symbol(str(row.get('symbol') or '')) == market]
        if subset:
            _apply_stock_meta(subset, market)
    return out


def _parse_tencent_cn(frame: Any) -> list[dict[str, Any]]:
    """腾讯 `stock_zh_a_spot_tx` → 统一行（绕开东财限流 ✓）"""
    rows: list[dict[str, Any]] = []
    if frame is None or getattr(frame, 'empty', True):
        return rows
    for item in frame.to_dict('records'):
        code = str(item.get('code') or '').strip()
        name = str(item.get('name') or '').strip()
        if not code or not name:
            continue
        symbol = _cn_symbol(code)
        if not symbol:
            continue
        turnover = _num(item.get('turnover'))
        zsz = _num(item.get('zsz'))
        ltsz = _num(item.get('ltsz'))
        rows.append({
            'symbol': symbol,
            'name': name,
            'last': _num(item.get('zxj')),
            'chg_pct': _num(item.get('zdf')),
            'volume': _num(item.get('volume')),
            'amount': (turnover * 10000.0
                       if turnover is not None else None),
            'cap': zsz * 1e8 if zsz is not None else None,
            'float_cap': ltsz * 1e8 if ltsz is not None else None,
            'industry': '',
            'region': '',
            'concepts': [],
        })
    return rows


def _parse_sina_cn(frame: Any) -> list[dict[str, Any]]:
    """新浪 `stock_zh_a_spot_sina` → 统一行 ✓"""
    rows: list[dict[str, Any]] = []
    if frame is None or getattr(frame, 'empty', True):
        return rows
    for item in frame.to_dict('records'):
        code = str(item.get('代码') or '').strip()
        name = str(item.get('名称') or '').strip()
        if not code or not name:
            continue
        symbol = _cn_symbol(code)
        if not symbol:
            continue
        rows.append({
            'symbol': symbol,
            'name': name,
            'last': _num(item.get('最新价')),
            'chg_pct': _num(item.get('涨跌幅')),
            'volume': _num(item.get('成交量')),
            'amount': _num(item.get('成交额')),
            'cap': None,
            'float_cap': None,
            'industry': '',
            'region': '',
            'concepts': [],
        })
    return rows


def _parse_sina_hk(frame: Any) -> list[dict[str, Any]]:
    """新浪 `stock_hk_spot_sina` → 统一行 ✓"""
    rows: list[dict[str, Any]] = []
    if frame is None or getattr(frame, 'empty', True):
        return rows
    for item in frame.to_dict('records'):
        code = str(item.get('代码') or '').strip()
        name = str(item.get('中文名称') or item.get('英文名称')
                   or '').strip()
        if not code or not name:
            continue
        symbol = f'HK.{code.zfill(5)}' if code.isdigit() else f'HK.{code}'
        rows.append({
            'symbol': symbol,
            'name': name,
            'last': _num(item.get('最新价')),
            'chg_pct': _num(item.get('涨跌幅')),
            'volume': _num(item.get('成交量')),
            'amount': _num(item.get('成交额')),
            'cap': None,
            'float_cap': None,
            'industry': '',
            'region': '',
            'concepts': [],
        })
    return rows


def _fetch_akshare_rows(market: str, prefer: str = 'auto'
                        ) -> tuple[list[dict[str, Any]], str]:
    """非东财备用源（akshare 的 *_spot_em 也走东财 push2，不能当兜底 ✓）

    A 股：腾讯优先 → 新浪兜底；港股：新浪；美股：暂无快速备用源。
    ``prefer`` = auto / tencent / sina（手动指定数据源时只试该源）。
    Returns: ``(rows, source)``
    """
    import akshare as ak                              # 惰性导入
    prefer = str(prefer or 'auto').lower()
    if market == 'US':
        raise RuntimeError('美股东财接口受限时暂无快速备用行情源')
    errors: list[str] = []
    if market == 'HK':
        if prefer == 'tencent':
            raise RuntimeError('港股暂无腾讯备用源，请选自动/东财/新浪')
        fn = getattr(ak, 'stock_hk_spot_sina', None)
        if fn is None:
            raise RuntimeError('akshare 缺少 stock_hk_spot_sina')
        started = time.monotonic()
        try:
            rows = _parse_sina_hk(fn())
            if rows and any(row.get('last') for row in rows):
                _mark_source('sina', True, started)
                return rows, 'sina-HK'
            _mark_source('sina', False, started, '港股新浪返回空')
        except Exception as exc:                                 # noqa: BLE001
            _mark_source('sina', False, started, repr(exc))
            errors.append(repr(exc))
        raise RuntimeError(' / '.join(errors) or '港股备用源暂无数据')
    # A 股：腾讯 → 新浪（或手动指定的单一源）
    sources = [
        ('stock_zh_a_spot_tx', _parse_tencent_cn, 'tencent-CN', 'tencent'),
        ('stock_zh_a_spot_sina', _parse_sina_cn, 'sina-CN', 'sina'),
    ]
    if prefer in ('tencent', 'sina'):
        sources = [item for item in sources if item[3] == prefer]
    for name, parser, source, health_name in sources:
        fn = getattr(ak, name, None)
        if fn is None:
            continue
        started = time.monotonic()
        try:
            rows = parser(fn())
            if rows and any(row.get('last') for row in rows):
                _mark_source(health_name, True, started)
                return rows, source
            _mark_source(health_name, False, started, '返回空数据')
        except Exception as exc:                                 # noqa: BLE001
            _mark_source(health_name, False, started, repr(exc))
            errors.append(f'{name}: {exc!r}')
    raise RuntimeError(' / '.join(errors) or 'A股备用源暂无数据')


def _is_abnormal(row: dict[str, Any], market: str) -> bool:
    """无最新价 / 停牌 / ST / 退市 等异常标的 ✓"""
    last = _num(row.get('last'))
    if last is None or last <= 0:
        return True
    if str(market or '').upper() == 'CN':
        name = str(row.get('name') or '').strip()
        upper = name.upper()
        if upper.startswith(('ST', '*ST', 'SST')) or '退' in name:
            return True
    volume = _num(row.get('volume')) or 0.0
    amount = _num(row.get('amount')) or 0.0
    if volume <= 0 and amount <= 0:
        return True
    return False


def fetch_stock_rows(market: str, prefer: str = 'auto',
                     auto_switch: bool = False
                     ) -> tuple[list[dict[str, Any]], str]:
    """拉取股票行情：东方财富优先，东财限流时走腾讯/新浪备用源 ✓

    ``prefer`` = auto / eastmoney / tencent / sina（手动换源）
    ``auto_switch`` = 自动模式按推荐源优先尝试备用源（东财仍作最后兜底）
    只保留成交额前 ``MAX_STOCK_ROWS`` 名并过滤停牌 / ST / 退市。
    Returns: ``(rows, source)``；都失败 → ``([], error_text)``
    """
    source_market = str(market or 'CN').upper()
    if source_market not in ('CN', 'HK', 'US'):
        source_market = 'CN'
    prefer = str(prefer or 'auto').lower()
    if prefer not in ('auto', 'eastmoney', 'tencent', 'sina'):
        prefer = 'auto'
    preferred = prefer
    if prefer == 'auto' and auto_switch:
        recommended = recommended_source(source_market)
        if recommended in ('tencent', 'sina'):
            preferred = recommended
    error = ''
    rows: list[dict[str, Any]] = []
    source = ''
    can_em = prefer in ('auto', 'eastmoney')
    em_first = not (prefer == 'auto' and preferred in ('tencent', 'sina'))
    if (can_em and em_first
            and (prefer == 'eastmoney'
                 or time.monotonic() >= _em_blocked_until(source_market))):
        started = time.monotonic()
        try:
            rows = _fetch_em_rows(source_market)
            if rows:
                source = f'eastmoney-{source_market}'
                _mark_source('eastmoney', True, started)
            else:
                _mark_source('eastmoney', False, started, '返回空数据')
        except Exception as exc:                                 # noqa: BLE001
            error = repr(exc)
            _mark_source('eastmoney', False, started, error)
            # 东财被限流时按市场冷却 5 分钟，避免反复撞限流 ✓
            _EM_BLOCKED_UNTIL_BY_MARKET[source_market] = (
                time.monotonic() + _EM_COOLDOWN)
            _EM_PROBE_MARK.pop(source_market, None)
            _EM_PROBE_LEVEL.pop(source_market, None)
    can_fallback = prefer in ('auto', 'tencent', 'sina')
    if not rows and can_fallback:
        attempts = [preferred]
        if preferred != prefer and prefer == 'auto':
            attempts.append(prefer)
        for attempt in attempts:
            try:
                rows, source = _fetch_akshare_rows(source_market,
                                                   prefer=attempt)
                if rows:
                    break
            except Exception as exc:                             # noqa: BLE001
                error = (error + ' / ' if error else '') + repr(exc)
    if (not rows and can_em and not em_first
            and time.monotonic() >= _em_blocked_until(source_market)):
        # 推荐备用源也失败 → 东财未冷却时仍作最后兜底 ✓
        started = time.monotonic()
        try:
            rows = _fetch_em_rows(source_market)
            if rows:
                source = f'eastmoney-{source_market}'
                _mark_source('eastmoney', True, started)
            else:
                _mark_source('eastmoney', False, started, '返回空数据')
        except Exception as exc:                                 # noqa: BLE001
            error = (error + ' / ' if error else '') + repr(exc)
            _mark_source('eastmoney', False, started, error)
            _EM_BLOCKED_UNTIL_BY_MARKET[source_market] = (
                time.monotonic() + _EM_COOLDOWN)
            _EM_PROBE_MARK.pop(source_market, None)
            _EM_PROBE_LEVEL.pop(source_market, None)
    if rows:
        rows = [row for row in rows
                if not _is_abnormal(row, source_market)]
        for row in rows:
            flag = _limit_flag(row, source_market)
            if flag:
                row['flags'] = [flag]
        rows.sort(key=lambda row: -(_num(row.get('amount')) or 0.0))
        return rows[:MAX_STOCK_ROWS], source
    return [], error or '股票热力图暂无数据'


def _weight(row: dict[str, Any], metric: str) -> float:
    metric = str(metric or 'amount').lower()
    last = _num(row.get('last')) or 0.0
    volume = _num(row.get('volume')) or 0.0
    amount = _num(row.get('amount'))
    if amount is None and last > 0 and volume > 0:
        amount = last * volume
    cap = _num(row.get('cap')) or _num(row.get('float_cap'))
    if metric == 'volume':
        value = volume or amount or cap or 0.0
    elif metric == 'amount_delta':
        value = _num(row.get('interval_amount')) or 0.0
    elif metric == 'cap':
        value = cap or amount or volume or 0.0
    elif metric == 'equal':
        value = 1.0
    else:
        value = amount or cap or volume or 0.0
    return float(value) if value and value > 0 else 0.0


def _limit_flag(row: dict[str, Any], market: str) -> str:
    """涨跌停标记（仅 A 股；其它市场不标）✓"""
    if str(market or '').upper() != 'CN':
        return ''
    chg = _num(row.get('chg_pct'))
    if chg is None:
        return ''
    symbol = str(row.get('symbol') or '')
    code = symbol.split('.')[-1]
    name = str(row.get('name') or '').upper()
    if name.startswith(('ST', '*ST', 'SST')):
        threshold = 4.8
    elif code.startswith(('300', '301', '688', '689')):
        threshold = 19.5
    elif code.startswith(('8', '4', '92')):
        threshold = 29.5
    else:
        threshold = 9.5
    if chg >= threshold:
        return 'limit_up'
    if chg <= -threshold:
        return 'limit_down'
    return ''


def _cap_tier(row: dict[str, Any]) -> str:
    cap = _num(row.get('cap')) or _num(row.get('float_cap'))
    if not cap or cap <= 0:
        return '未知'
    yi = cap / 1e8
    for threshold, label in CAP_TIERS:
        if yi >= threshold:
            return label
    return '微盘'


def _variety_of(row: dict[str, Any]) -> str:
    """期货品种：`SHFE.rb2610` → `RB`；`KQ.m@CFFEX.IF` → `IF` ✓"""
    text = str(row.get('symbol') or '').strip()
    if text.startswith('KQ.') and '@' in text:
        text = text.split('@', 1)[1]
    code = text.split('.')[-1] if '.' in text else text
    match = re.match(r'([A-Za-z]+)', code)
    if match:
        return match.group(1).upper()
    return exchange_label(exchange_of(text))


def _is_stock(market: str, ins_type: str) -> bool:
    return (str(market or '').lower() == 'stocks'
            or str(ins_type or '').upper() == 'STOCK')


def _is_crypto(market: str, ins_type: str) -> bool:
    return (str(market or '').lower() == 'crypto'
            or str(ins_type or '').upper().startswith('CRYPTO'))


def levels_for(market: str, ins_type: str, group_mode: str) -> list[str]:
    """当前模式下可下钻的分组层级 ✓"""
    mode = str(group_mode or 'auto').lower()
    if mode == 'none':
        return []
    if _is_stock(market, ins_type):
        base = {'auto': 'industry', 'industry': 'industry',
                'exchange': 'exchange', 'cap': 'cap',
                'concept': 'concept', 'region': 'region'}.get(mode, 'industry')
        order = ['industry', 'concept', 'cap', 'exchange']
        return [base] + [item for item in order if item != base]
    if _is_crypto(market, ins_type):
        return ['exchange']
    # 期货：交易所 → 品种
    base = 'variety' if mode == 'variety' else 'exchange'
    return ['variety', 'exchange'] if base == 'variety' else ['exchange', 'variety']


def market_is_open(market: str, now: datetime | None = None) -> bool:
    """股票市场是否在交易时段（含午休 / 节假日；无时区库时保守返回 True）✓"""
    key = str(market or 'CN').upper()
    zones = {'CN': 'Asia/Shanghai', 'HK': 'Asia/Hong_Kong',
             'US': 'America/New_York'}
    zone_name = zones.get(key)
    if not zone_name:
        return True
    try:
        from zoneinfo import ZoneInfo
        current = (now.astimezone(ZoneInfo(zone_name)) if now is not None
                   else datetime.now(ZoneInfo(zone_name)))
    except Exception:                                            # noqa: BLE001
        return True
    if current.weekday() >= 5:
        return False
    day = current.date().isoformat()
    if key == 'CN':
        calendar = _load_trade_calendar()
        if calendar is not None:
            dates, first, last = calendar
            if first <= day <= last:
                if day not in dates:
                    return False
            elif day in _market_holidays(key):
                return False
        elif day in _market_holidays(key):
            return False
    elif day in _market_holidays(key):
        return False
    clock = current.time()
    half = _market_calendar.is_half_day(key, current.date())
    if key == 'CN':
        return (dtime(9, 15) <= clock <= dtime(11, 30)
                or dtime(13, 0) <= clock <= dtime(15, 5))
    if key == 'HK':
        if half:
            return dtime(9, 15) <= clock <= dtime(12, 5)
        return (dtime(9, 15) <= clock <= dtime(12, 0)
                or dtime(13, 0) <= clock <= dtime(16, 10))
    if half:
        return dtime(9, 0) <= clock <= dtime(13, 5)
    return dtime(9, 0) <= clock <= dtime(16, 5)


_MARKET_ZONES = {'CN': 'Asia/Shanghai', 'HK': 'Asia/Hong_Kong',
                 'US': 'America/New_York'}
_MARKET_SESSIONS = {
    'CN': ((dtime(9, 30), dtime(11, 30)), (dtime(13, 0), dtime(15, 0))),
    'HK': ((dtime(9, 30), dtime(12, 0)), (dtime(13, 0), dtime(16, 0))),
    'US': ((dtime(9, 30), dtime(16, 0)),),
}


def market_quiet_reason(market: str, quiet_minutes: float,
                        now: datetime | None = None) -> str:
    """开盘后 / 收盘前 N 分钟返回静默原因（区间预警风控）✓"""
    try:
        minutes = float(quiet_minutes or 0)
    except (TypeError, ValueError):
        minutes = 0.0
    if minutes <= 0:
        return ''
    key = str(market or 'CN').upper()
    sessions = _MARKET_SESSIONS.get(key)
    zone_name = _MARKET_ZONES.get(key)
    if not sessions or not zone_name:
        return ''
    try:
        from zoneinfo import ZoneInfo
        current = (now.astimezone(ZoneInfo(zone_name)) if now is not None
                   else datetime.now(ZoneInfo(zone_name)))
    except Exception:                                            # noqa: BLE001
        return ''
    if current.weekday() >= 5:
        return ''
    naive = current.replace(tzinfo=None)
    label = (str(int(minutes)) if float(minutes).is_integer()
             else f'{minutes:g}')
    for start, end in sessions:
        start_dt = datetime.combine(naive.date(), start)
        end_dt = datetime.combine(naive.date(), end)
        if start_dt <= naive <= end_dt:
            if (naive - start_dt).total_seconds() < minutes * 60.0:
                return f'开盘 {label} 分钟内'
            if (end_dt - naive).total_seconds() < minutes * 60.0:
                return f'收盘前 {label} 分钟'
            return ''
    return ''


#: 在线交易日历（新浪，每天后台刷新一次，覆盖 A 股节假日）
_CAL_CACHE: dict[str, Any] = {'mtime': -1.0, 'dates': None,
                              'first': '', 'last': ''}


def _calendar_path() -> str:
    override = str(os.environ.get('MINIBT_TRADE_CALENDAR') or '').strip()
    if override:
        return override
    return os.path.join(os.path.expanduser('~'), '.minibt',
                        'trade_calendar.json')


def _load_trade_calendar() -> tuple[set[str], str, str] | None:
    path = _calendar_path()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    if _CAL_CACHE.get('dates') is not None \
            and _CAL_CACHE.get('mtime') == mtime:
        return (_CAL_CACHE['dates'], _CAL_CACHE['first'],
                _CAL_CACHE['last'])
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
        dates = {str(item)[:10] for item in (data.get('CN') or [])
                 if str(item or '').strip()}
    except Exception:                                            # noqa: BLE001
        return None
    if not dates:
        return None
    ordered = sorted(dates)
    _CAL_CACHE.update({'mtime': mtime, 'dates': dates,
                       'first': ordered[0], 'last': ordered[-1]})
    return dates, ordered[0], ordered[-1]


def refresh_trade_calendar(force: bool = False) -> bool:
    """拉取新浪交易日历并写入本地缓存（失败静默，保留旧文件）✓"""
    path = _calendar_path()
    try:
        if not force and os.path.getmtime(path):
            if time.time() - os.path.getmtime(path) < 86400:
                return True
    except OSError:
        ...
    try:
        import akshare as ak
        fn = getattr(ak, 'calendar_trade_date_hist_sina', None)
        if fn is None:
            return False
        frame = fn()
        if frame is None or getattr(frame, 'empty', True):
            return False
        dates = [str(item)[:10] for item in
                 frame['trade_date'].tolist() if str(item or '').strip()]
        if not dates:
            return False
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump({'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
                       'CN': dates}, handle, ensure_ascii=False)
        os.replace(tmp, path)
        _CAL_CACHE.update({'mtime': -1.0, 'dates': None})
        return True
    except Exception:                                            # noqa: BLE001
        return False


def schedule_trade_calendar_refresh() -> None:
    """后台刷新交易日历（每日一次）✓"""
    import threading
    try:
        if os.path.getmtime(_calendar_path()):
            if time.time() - os.path.getmtime(_calendar_path()) < 86400:
                return
    except OSError:
        ...
    threading.Thread(target=refresh_trade_calendar, daemon=True,
                     name='desk-heatmap-calendar').start()


#: 内置节假日（单一来源 market_holidays.json；可被 设置 → 数据 → 节假日 覆盖 / 补充）
_BUILTIN_HOLIDAYS: dict[str, set[str]] = _market_calendar.builtin_holidays()


def _market_holidays(market: str) -> set[str]:
    days = set(_market_calendar.holiday_dates(market))
    try:
        from . import user_prefs as _prefs
        raw = _prefs.settings().get('data_holidays')
        if isinstance(raw, (list, tuple)):
            for item in raw:
                text = str(item or '').strip()
                if text:
                    days.add(text[:10])
    except Exception:                                            # noqa: BLE001
        ...
    return days


def _group_of(row: dict[str, Any], *, market: str, ins_type: str,
              group_mode: str) -> str:
    mode = str(group_mode or 'auto').lower()
    if mode == 'none':
        return '全部'
    exchange = exchange_of(str(row.get('symbol') or ''))
    industry = str(row.get('industry') or '').strip()
    if mode == 'industry':
        return industry or exchange_label(exchange)
    if mode == 'exchange':
        return exchange_label(exchange)
    if mode == 'cap':
        return _cap_tier(row)
    if mode == 'variety':
        return _variety_of(row)
    if mode == 'region':
        return str(row.get('region') or '').strip() or '未知'
    if mode == 'concept':
        concepts = row.get('concepts') or []
        return str(concepts[0]) if isinstance(concepts, (list, tuple)) \
            and concepts else '其他'
    if _is_stock(market, ins_type):
        return industry or exchange_label(exchange)
    return exchange_label(exchange)


def _group_keys(row: dict[str, Any], *, market: str, ins_type: str,
                group_mode: str) -> list[str]:
    """一行可能属于多个分组（概念板块）✓"""
    if str(group_mode or 'auto').lower() == 'concept':
        raw = row.get('concepts')
        if isinstance(raw, (list, tuple)):
            keys = []
            for item in raw:
                text = str(item or '').strip()
                if text and text not in keys:
                    keys.append(text)
            if keys:
                return keys
        return ['其他']
    return [_group_of(row, market=market, ins_type=ins_type,
                      group_mode=group_mode)]


def _round(value: Any, digits: int = 4) -> float:
    number = _num(value)
    if number is None:
        return 0.0
    return round(number, digits)


def build_groups(rows: list[dict[str, Any]], *, market: str = '',
                 ins_type: str = '', group_mode: str = 'auto',
                 metric: str = 'amount', drill: list[str] | None = None,
                 positions: dict[str, dict[str, Any]] | None = None
                 ) -> list[dict[str, Any]]:
    """把报价行聚合为 Heatmap 的 `groups`（每组最多 35 个、最多 24 组）✓

    ``drill`` = 已经下钻的分组名路径（按层级依次过滤）✓
    ``positions`` = 持仓信息（symbol → {qty, cost, side}），用于叠加显示 ✓
    """
    levels = levels_for(market, ins_type, group_mode)
    path = [str(item).strip() for item in (drill or [])
            if str(item).strip()]
    filtered: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if path:
            ok = True
            for index, wanted in enumerate(path):
                if index >= len(levels):
                    ok = False
                    break
                keys = _group_keys(row, market=market, ins_type=ins_type,
                                   group_mode=levels[index])
                if wanted not in keys:
                    ok = False
                    break
            if not ok:
                continue
        filtered.append(row)
    mode = levels[len(path)] if len(path) < len(levels) else 'none'
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in filtered:
        symbol = str(row.get('symbol') or '').strip()
        if not symbol:
            continue
        last = _num(row.get('last'))
        if last is None:
            continue
        weight = _weight(row, metric)
        if weight <= 0:
            weight = 1.0
        name = str(row.get('name') or symbol).strip() or symbol
        chg_pct = _num(row.get('chg_pct'))
        if chg_pct is None:
            chg = _num(row.get('chg'))
            pre = _num(row.get('pre_close')) or _num(row.get('pre_settlement'))
            if chg is not None and pre:
                chg_pct = chg / pre * 100.0
        item = {
            'symbol': symbol,
            'name': name,
            'value': _round(weight, 2),
            'chg_pct': _round(chg_pct or 0.0, 2),
            'last': _round(last, 4),
        }
        industry = str(row.get('industry') or '').strip()
        if industry:
            item['industry'] = industry
        flags = row.get('flags')
        if isinstance(flags, (list, tuple)) and flags:
            item['flags'] = [str(flag) for flag in flags]
        pos = (positions or {}).get(symbol) if positions else None
        if isinstance(pos, dict):
            cost = _num(pos.get('cost'))
            qty = _num(pos.get('qty'))
            side = str(pos.get('side') or '多')
            overlay = {
                'qty': _round(qty or 0.0, 4),
                'cost': _round(cost or 0.0, 4),
                'side': side,
            }
            if cost and cost > 0:
                pnl = (last - cost) / cost * 100.0
                if side == '空':
                    pnl = -pnl
                overlay['pnl_pct'] = _round(pnl, 2)
            profit = _num(pos.get('profit'))
            if profit is not None:
                overlay['profit'] = _round(profit, 2)
            item['pos'] = overlay
        for key in _group_keys(row, market=market, ins_type=ins_type,
                               group_mode=mode):
            buckets.setdefault(key, []).append(item)
    groups: list[dict[str, Any]] = []
    for name, items in buckets.items():
        items.sort(key=lambda item: -float(item.get('value') or 0.0))
        top = items[:MAX_ITEMS_PER_GROUP]
        total = sum(float(item.get('value') or 0.0) for item in top)
        if total <= 0:
            continue
        wsum = sum(float(item.get('chg_pct') or 0.0)
                   * float(item.get('value') or 0.0) for item in top)
        groups.append({
            'name': name,
            'items': top,
            'value': _round(total, 2),
            'chg_pct': _round(wsum / total, 2),
            'count': len(items),
        })
    groups.sort(key=lambda group: -float(group.get('value') or 0.0))
    if len(groups) <= MAX_GROUPS:
        return groups
    head = groups[:MAX_GROUPS - 1]
    tail_items: list[dict[str, Any]] = []
    tail_count = 0
    for group in groups[MAX_GROUPS - 1:]:
        tail_count += int(group.get('count') or 0)
        tail_items.extend(group.get('items') or [])
    tail_items.sort(key=lambda item: -float(item.get('value') or 0.0))
    tail_items = tail_items[:MAX_ITEMS_PER_GROUP]
    total = sum(float(item.get('value') or 0.0) for item in tail_items)
    if total > 0:
        wsum = sum(float(item.get('chg_pct') or 0.0)
                   * float(item.get('value') or 0.0) for item in tail_items)
        head.append({
            'name': '其他',
            'items': tail_items,
            'value': _round(total, 2),
            'chg_pct': _round(wsum / total, 2),
            'count': tail_count,
        })
    return head


# --------------------------------------------------------- 盘中快照（5/30 分钟变化）
_SNAPSHOTS: dict[str, list[tuple[float, dict[str, dict[str, float]]]]] = {}
_SNAP_INTERVAL = 20.0
_SNAP_KEEP = 40 * 60.0
_SNAP_RECENT = 10 * 60.0
_SNAP_MAX = 150
_SNAP_LIMIT_MB_DEFAULT = 8.0
_SNAP_POLICY_DEFAULTS: dict[str, dict[str, float]] = {
    'CN': {'keep_minutes': 60.0, 'max_mb': 4.0},
    'HK': {'keep_minutes': 30.0, 'max_mb': 2.0},
    'US': {'keep_minutes': 30.0, 'max_mb': 2.0},
}
_SNAPSHOT_LAST_CLEANUP: dict[str, Any] = {}
_SNAPSHOTS_LOADED = False
_SNAP_SAVE_AT: dict[str, float] = {}


def _snapshot_dir() -> str:
    return os.path.join(os.path.expanduser('~'), '.minibt')


def _snapshot_override() -> str:
    return str(os.environ.get('MINIBT_HEATMAP_SNAPSHOTS') or '').strip()


def _snapshot_path(market: str = '') -> str:
    override = _snapshot_override()
    if override:
        return override
    name = 'heatmap_snapshots.json'
    if market:
        name = f'heatmap_snapshots.{str(market).upper()}.json'
    return os.path.join(_snapshot_dir(), name)


def _last_save_at(key: str) -> float:
    value = _SNAP_SAVE_AT
    if isinstance(value, dict):
        return float(value.get(key) or 0.0)
    return float(value or 0.0)


def _mark_save_at(key: str, now: float) -> None:
    global _SNAP_SAVE_AT
    if not isinstance(_SNAP_SAVE_AT, dict):
        _SNAP_SAVE_AT = {}
    _SNAP_SAVE_AT[key] = now


def _parse_snapshot_entries(entries: Any, cutoff: float
                            ) -> list[tuple[float, dict[str, dict[str, float]]]]:
    if not isinstance(entries, list):
        return []
    history: list[tuple[float, dict[str, dict[str, float]]]] = []
    for entry in entries:
        try:
            ts = float(entry[0])
            snap = entry[1]
        except Exception:                                        # noqa: BLE001
            continue
        if ts < cutoff or not isinstance(snap, dict):
            continue
        clean: dict[str, dict[str, float]] = {}
        for symbol, item in snap.items():
            if isinstance(item, dict) and item.get('last'):
                clean[str(symbol)] = {
                    'last': float(item.get('last') or 0),
                    **({'amount': float(item['amount'])}
                       if item.get('amount') is not None else {}),
                }
        if clean:
            history.append((ts, clean))
    history.sort(key=lambda pair: pair[0])
    return history


def snapshot_policy(market: str = '') -> dict[str, Any]:
    """快照分市场保留策略（保留分钟 / 单市场上限 MB）✓"""
    key = str(market or '').upper()
    if key not in _SNAP_POLICY_DEFAULTS:
        return {name: snapshot_policy(name)
                for name in _SNAP_POLICY_DEFAULTS}
    base = dict(_SNAP_POLICY_DEFAULTS[key])
    raw: Any = None
    try:
        from . import user_prefs as _prefs
        raw = (_prefs.settings() or {}).get(
            'quote_heatmap_snapshot_policy')
    except Exception:                                        # noqa: BLE001
        raw = None
    if isinstance(raw, dict) and isinstance(raw.get(key), dict):
        item = raw.get(key) or {}
        try:
            keep = float(item.get('keep_minutes', base['keep_minutes']))
            if keep > 0:
                base['keep_minutes'] = max(1.0, min(240.0, keep))
        except (TypeError, ValueError):
            pass
        try:
            mb = float(item.get('max_mb', base['max_mb']))
            if mb > 0:
                base['max_mb'] = max(1.0, min(64.0, mb))
        except (TypeError, ValueError):
            pass
    return base


def _snap_keep_seconds(market: str = '') -> float:
    key = str(market or '').upper()
    if key in _SNAP_POLICY_DEFAULTS:
        return float(snapshot_policy(key).get('keep_minutes') or 60.0) * 60.0
    return _SNAP_KEEP


def _compress_history(history: list[tuple[float, dict[str, dict[str, float]]]],
                      now: float | None = None,
                      market: str = ''
                      ) -> list[tuple[float, dict[str, dict[str, float]]]]:
    """最近 10 分钟保留原频率，更旧的对齐到 1 分钟；保留时长按市场策略 ✓"""
    now = time.time() if now is None else now
    cutoff = now - _snap_keep_seconds(market)
    recent = now - _SNAP_RECENT
    fresh: list[tuple[float, dict[str, dict[str, float]]]] = []
    old: dict[int, tuple[float, dict[str, dict[str, float]]]] = {}
    for ts, snap in history or []:
        if ts < cutoff:
            continue
        if ts >= recent:
            fresh.append((ts, snap))
        else:
            bucket = int(ts // 60)
            old[bucket] = (float(bucket * 60), snap)
    out = fresh + list(old.values())
    out.sort(key=lambda pair: pair[0])
    if len(out) > _SNAP_MAX:
        out = out[-_SNAP_MAX:]
    return out


def _read_snapshot_file(path: str) -> dict[str, Any]:
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except Exception:                                            # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def _merge_snapshot_data(data: dict[str, Any], now: float,
                         targets: dict[str, list]) -> None:
    for market, entries in data.items():
        key = str(market).upper()
        cutoff = now - _snap_keep_seconds(key)
        history = _parse_snapshot_entries(entries, cutoff)
        if history:
            targets[key] = _compress_history(history, now, market=key)


def _load_snapshots() -> None:
    global _SNAPSHOTS_LOADED
    if _SNAPSHOTS_LOADED:
        return
    _SNAPSHOTS_LOADED = True
    now = time.time()
    override = _snapshot_override()
    targets: dict[str, list] = {}
    if override:
        _merge_snapshot_data(_read_snapshot_file(override), now, targets)
    else:
        base_dir = _snapshot_dir()
        # 旧版单文件迁移：只在对应市场没有分文件时使用 ✓
        _merge_snapshot_data(
            _read_snapshot_file(os.path.join(
                base_dir, 'heatmap_snapshots.json')), now, targets)
        try:
            names = os.listdir(base_dir)
        except Exception:                                        # noqa: BLE001
            names = []
        for name in sorted(names):
            if not (name.startswith('heatmap_snapshots.')
                    and name.endswith('.json')):
                continue
            market = name[len('heatmap_snapshots.'):-5].upper()
            if not market:
                continue
            _merge_snapshot_data(
                _read_snapshot_file(os.path.join(base_dir, name)),
                now, targets)
    for key, history in targets.items():
        _SNAPSHOTS[key] = _compress_history(history, now, market=key)


def _fit_history_to_limit(market: str,
                         history: list[tuple[float, dict[str, dict[str, float]]]],
                         max_bytes: int
                         ) -> list[tuple[float, dict[str, dict[str, float]]]]:
    """按单市场上限裁剪最旧快照（保留最新至少 1 条）✓"""
    if max_bytes <= 0 or not history or len(history) <= 1:
        return list(history)
    key = str(market or '').upper()

    def encode(start: int) -> bytes:
        payload = {key: [[round(ts, 1), snap]
                         for ts, snap in history[start:]]}
        return json.dumps(payload, ensure_ascii=False).encode('utf-8')

    try:
        if len(encode(0)) <= max_bytes:
            return list(history)
    except Exception:                                        # noqa: BLE001
        return list(history)
    low, high = 1, len(history) - 1
    best = len(history) - 1
    while low <= high:
        mid = (low + high) // 2
        try:
            size = len(encode(mid))
        except Exception:                                    # noqa: BLE001
            break
        if size <= max_bytes:
            best = mid
            high = mid - 1
        else:
            low = mid + 1
    return list(history[best:])


def _write_snapshot_payload(path: str, payload: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False)
    os.replace(tmp, path)


def _save_snapshots(force: bool = False, market: str = '',
                   enforce: bool = True) -> None:
    """按市场分别落盘（默认）；旧版环境变量仍兼容单文件 ✓"""
    override = _snapshot_override()
    if override:
        now = time.time()
        if not force and now - _last_save_at('*') < 60.0:
            return
        _mark_save_at('*', now)
        try:
            payload: dict[str, Any] = {}
            for key, history in _SNAPSHOTS.items():
                compressed = _compress_history(history, now, market=key)
                compressed = _fit_history_to_limit(
                    key, compressed,
                    int(snapshot_policy(key)['max_mb'] * 1024 * 1024))
                _SNAPSHOTS[key] = compressed
                payload[key] = [[round(ts, 1), snap]
                                for ts, snap in compressed]
            _write_snapshot_payload(override, payload)
        except Exception:                                        # noqa: BLE001
            ...
        if enforce:
            enforce_snapshot_limit(keep_market=str(market or '').upper())
        return
    now = time.time()
    keys = [str(market).upper()] if market else list(_SNAPSHOTS.keys())
    for key in keys:
        history = _SNAPSHOTS.get(key) or []
        if not history:
            continue
        if not force and now - _last_save_at(key) < 60.0:
            continue
        _mark_save_at(key, now)
        try:
            compressed = _compress_history(history, now, market=key)
            compressed = _fit_history_to_limit(
                key, compressed,
                int(snapshot_policy(key)['max_mb'] * 1024 * 1024))
            _SNAPSHOTS[key] = compressed
            payload = {key: [[round(ts, 1), snap]
                             for ts, snap in compressed]}
            _write_snapshot_payload(_snapshot_path(key), payload)
        except Exception:                                        # noqa: BLE001
            ...
    if enforce:
        enforce_snapshot_limit(keep_market=str(market or '').upper())


def _snapshot_files() -> list[tuple[str, str]]:
    """当前落盘存在的快照文件列表（market, path）✓"""
    override = _snapshot_override()
    if override:
        return [('ALL', override)] if os.path.exists(override) else []
    base_dir = _snapshot_dir()
    out: list[tuple[str, str]] = []
    legacy = os.path.join(base_dir, 'heatmap_snapshots.json')
    if os.path.exists(legacy):
        out.append(('ALL', legacy))
    try:
        names = os.listdir(base_dir)
    except Exception:                                            # noqa: BLE001
        names = []
    for name in sorted(names):
        if not (name.startswith('heatmap_snapshots.')
                and name.endswith('.json')):
            continue
        market = name[len('heatmap_snapshots.'):-5].upper()
        if not market:
            continue
        out.append((market, os.path.join(base_dir, name)))
    return out


def _format_bytes(size: float) -> str:
    value = float(size or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if value < 1024.0 or unit == 'GB':
            if unit == 'B':
                return f'{int(value)}B'
            return f'{value:.1f}{unit}'
        value /= 1024.0
    return f'{int(size or 0)}B'


def snapshot_limit_mb() -> float:
    """快照总容量上限（MB，设置项 / 环境变量 / 默认 8MB）✓"""
    raw: Any = os.environ.get('MINIBT_HEATMAP_SNAPSHOT_LIMIT_MB')
    if raw is None or str(raw).strip() == '':
        try:
            from . import user_prefs as _prefs
            raw = _prefs.settings().get('quote_heatmap_snapshot_limit_mb')
        except Exception:                                        # noqa: BLE001
            raw = None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = _SNAP_LIMIT_MB_DEFAULT
    if value <= 0:
        value = _SNAP_LIMIT_MB_DEFAULT
    return max(1.0, min(value, 512.0))


def snapshot_limit_bytes() -> int:
    return int(snapshot_limit_mb() * 1024 * 1024)


def snapshot_stats() -> dict[str, Any]:
    """快照文件大小 / 条数（源状态菜单展示 + 清理后回报 ✓）"""
    files: list[dict[str, Any]] = []
    total = 0
    for market, path in _snapshot_files():
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        total += size
        files.append({'market': market, 'file': os.path.basename(path),
                      'path': path, 'bytes': size})
    entries = {str(key).upper(): len(value or [])
               for key, value in _SNAPSHOTS.items()}
    limit_b = snapshot_limit_bytes()
    out: dict[str, Any] = {
        'total_bytes': total, 'total_text': _format_bytes(total),
        'files': files, 'entries': entries,
        'limit_mb': snapshot_limit_mb(),
        'limit_bytes': limit_b,
        'limit_text': _format_bytes(limit_b),
        'over_limit': total > limit_b,
        'policy': snapshot_policy(''),
    }
    if _SNAPSHOT_LAST_CLEANUP:
        cleanup = dict(_SNAPSHOT_LAST_CLEANUP)
        try:
            cleanup['age'] = round(
                max(0.0, time.time() - float(cleanup.get('at') or 0)), 1)
        except (TypeError, ValueError):
            cleanup['age'] = 0.0
        out['last_cleanup'] = cleanup
    return out


def _remove_market_snapshot_file(market: str) -> None:
    override = _snapshot_override()
    if override:
        if _SNAPSHOTS:
            _save_snapshots(force=True, enforce=False)
        else:
            try:
                os.remove(override)
            except OSError:
                ...
        return
    path = _snapshot_path(str(market or '').upper())
    try:
        os.remove(path)
    except OSError:
        ...


def enforce_snapshot_limit(keep_market: str = '') -> dict[str, Any]:
    """超过总容量上限时先裁剪旧条目，再按最旧市场整份清理 ✓"""
    global _SNAPSHOT_LAST_CLEANUP
    keep = str(keep_market or '').upper()
    limit = snapshot_limit_bytes()
    stats = snapshot_stats()
    removed_markets: list[str] = []
    trimmed = 0
    if stats['total_bytes'] <= limit:
        stats['removed_markets'] = removed_markets
        return stats
    cutoff = time.time() - _SNAP_RECENT
    for key in list(_SNAPSHOTS.keys()):
        history = _SNAPSHOTS.get(key) or []
        kept = [(ts, snap) for ts, snap in history if ts >= cutoff]
        if len(kept) < len(history):
            trimmed += len(history) - len(kept)
            if kept:
                _SNAPSHOTS[key] = kept
                _save_snapshots(force=True, market=key, enforce=False)
            else:
                _SNAPSHOTS.pop(key, None)
                _remove_market_snapshot_file(key)
                removed_markets.append(key)
    stats = snapshot_stats()
    guard = 0
    while stats['total_bytes'] > limit and guard < 16:
        guard += 1
        candidates: list[tuple[float, str]] = []
        for key, history in _SNAPSHOTS.items():
            if not history:
                continue
            newest = max(float(ts) for ts, _snap in history)
            candidates.append((newest, key))
        if candidates:
            candidates.sort()
            picked = None
            for _newest, key in candidates:
                if key != keep:
                    picked = key
                    break
            if picked is None:
                picked = candidates[0][1]
            _SNAPSHOTS.pop(picked, None)
            _remove_market_snapshot_file(picked)
            removed_markets.append(picked)
        else:
            files = stats.get('files') or []
            if not files:
                break
            files.sort(key=lambda item: float(item.get('bytes') or 0))
            target = files[-1]
            try:
                os.remove(str(target.get('path') or ''))
            except OSError:
                break
            removed_markets.append(str(target.get('market') or ''))
        stats = snapshot_stats()
    if removed_markets or trimmed:
        _SNAPSHOT_LAST_CLEANUP = {
            'at': time.time(),
            'markets': list(removed_markets),
            'trimmed': trimmed,
        }
    stats['removed_markets'] = removed_markets
    stats['trimmed'] = trimmed
    return stats


def clear_snapshots() -> dict[str, Any]:
    """清空全部热力图盘中快照（内存 + 磁盘）✓"""
    global _SNAPSHOTS_LOADED
    removed = 0
    for _market, path in _snapshot_files():
        try:
            os.remove(path)
            removed += 1
        except OSError:
            ...
    _SNAPSHOTS.clear()
    _SNAPSHOTS_LOADED = True
    if isinstance(_SNAP_SAVE_AT, dict):
        _SNAP_SAVE_AT.clear()
    stats = snapshot_stats()
    stats['removed'] = removed
    return stats


def prune_snapshots(keep_minutes: float = 10.0) -> dict[str, Any]:
    """只保留最近 N 分钟快照（默认 10 分钟），清理更旧的条目与空文件 ✓"""
    _load_snapshots()
    try:
        keep = max(0.0, float(keep_minutes or 0))
    except (TypeError, ValueError):
        keep = 10.0
    cutoff = time.time() - keep * 60.0
    removed = 0
    for key in list(_SNAPSHOTS.keys()):
        history = _SNAPSHOTS.get(key) or []
        kept = [(ts, snap) for ts, snap in history if ts >= cutoff]
        removed += len(history) - len(kept)
        if kept:
            _SNAPSHOTS[key] = kept
        else:
            _SNAPSHOTS.pop(key, None)
    override = _snapshot_override()
    if override:
        if _SNAPSHOTS:
            _save_snapshots(force=True, enforce=False)
        else:
            try:
                os.remove(override)
            except OSError:
                ...
    else:
        for key in list(_SNAPSHOTS.keys()):
            _save_snapshots(force=True, market=key, enforce=False)
        for market, path in _snapshot_files():
            if market not in _SNAPSHOTS:
                try:
                    os.remove(path)
                except OSError:
                    ...
    stats = snapshot_stats()
    stats['removed'] = removed
    return stats


def _record_snapshot(market: str, rows: list[dict[str, Any]]) -> None:
    _load_snapshots()
    key = str(market or 'CN').upper()
    now = time.time()
    history = _SNAPSHOTS.setdefault(key, [])
    if history and now - history[-1][0] < _SNAP_INTERVAL:
        return
    snap: dict[str, dict[str, float]] = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get('symbol') or '')
        last = _num(row.get('last'))
        if symbol and last and last > 0:
            item: dict[str, float] = {'last': float(last)}
            amount = _num(row.get('amount'))
            if amount is not None:
                item['amount'] = float(amount)
            snap[symbol] = item
    if not snap:
        return
    history.append((now, snap))
    history[:] = _compress_history(history, now, market=key)
    _save_snapshots(market=key)


def _base_snapshot(market: str, symbol: str, minutes: float,
                   now: float | None = None) -> dict[str, float] | None:
    _load_snapshots()
    history = _SNAPSHOTS.get(str(market or 'CN').upper()) or []
    now = time.time() if now is None else now
    target = now - float(minutes) * 60.0
    best: dict[str, float] | None = None
    for ts, snap in history:
        if ts > target:
            break
        item = snap.get(symbol)
        if isinstance(item, dict) and item.get('last'):
            best = item
    return best


def _base_snapshots(market: str, symbol: str, minutes: float,
                    now: float | None = None
                    ) -> tuple[dict[str, float] | None,
                               dict[str, float] | None]:
    """返回 `(N 分钟前, 2N 分钟前)` 两个基准快照 ✓"""
    _load_snapshots()
    history = _SNAPSHOTS.get(str(market or 'CN').upper()) or []
    now = time.time() if now is None else now
    target = now - float(minutes) * 60.0
    target_prev = now - float(minutes) * 120.0
    best: dict[str, float] | None = None
    prev_best: dict[str, float] | None = None
    for ts, snap in history:
        if ts > target:
            break
        item = snap.get(symbol)
        if not (isinstance(item, dict) and item.get('last')):
            continue
        if ts <= target_prev:
            prev_best = item
        else:
            best = item
    return best, prev_best


def _base_price(market: str, symbol: str, minutes: float,
                now: float | None = None) -> float | None:
    item = _base_snapshot(market, symbol, minutes, now)
    return float(item['last']) if item else None


def apply_intraday_delta(market: str, rows: list[dict[str, Any]],
                         minutes: float) -> list[dict[str, Any]]:
    """把 `chg_pct` 换成相对 N 分钟前快照的涨跌幅（快速拉升/跳水）✓"""
    out: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        item = dict(row)
        symbol = str(item.get('symbol') or '')
        last = _num(item.get('last'))
        base, prev_base = (_base_snapshots(market, symbol, minutes)
                           if symbol and last else (None, None))
        base_last = _num(base.get('last')) if isinstance(base, dict) else None
        if base_last and base_last > 0 and last:
            item['chg_pct'] = (last / base_last - 1.0) * 100.0
        else:
            item['chg_pct'] = 0.0
        amount = _num(item.get('amount'))
        base_amount = (_num(base.get('amount'))
                       if isinstance(base, dict) else None)
        if amount is not None and base_amount is not None:
            interval_amount = max(0.0, amount - base_amount)
            item['interval_amount'] = interval_amount
            prev_amount = (_num(prev_base.get('amount'))
                           if isinstance(prev_base, dict) else None)
            if prev_amount is not None and base_amount >= prev_amount:
                prev_interval = base_amount - prev_amount
                if prev_interval > 0:
                    item['interval_amount_ratio'] = (
                        interval_amount / prev_interval)
        item['delta_minutes'] = minutes
        item.pop('flags', None)
        out.append(item)
    return out


def stock_rows_cached(desk: Any, source_market: str,
                      ttl: float = 10.0, prefer: str = 'auto',
                      auto_switch: bool = False
                      ) -> tuple[list[dict], str, dict[str, Any]]:
    """Desk 实例上的股票热力图缓存；过期 / 失败退避后才重新拉 ✓

    Returns ``(rows, source, info)``；info: ``stale`` / ``age`` / ``backoff``。
    失败时 10s→20s→40s→60s 退避，避免持续请求触发东财 IP 限流。
    """
    import threading
    lock = getattr(desk, '_heatmap_stock_lock', None)
    if lock is None:
        lock = threading.Lock()
        desk._heatmap_stock_lock = lock
    cache = getattr(desk, '_heatmap_stock_cache', None)
    if not isinstance(cache, dict):
        cache = {}
        desk._heatmap_stock_cache = cache
    now = time.monotonic()
    prefer = str(prefer or 'auto').lower()
    cache_key = (source_market if prefer in ('', 'auto')
                 else f'{source_market}:{prefer}')
    with lock:
        entry = cache.get(cache_key)
    info: dict[str, Any] = {}
    if isinstance(entry, dict):
        at = float(entry.get('at') or 0.0)
        retry_at = float(entry.get('retry_at') or 0.0)
        rows = list(entry.get('rows') or [])
        source = str(entry.get('source') or '')
        if now < retry_at:
            info = {'stale': True, 'age': now - at,
                    'backoff': round(retry_at - now, 1)}
            _record_snapshot(source_market, rows)
            return rows, source, info
        if rows and now - at < (
                ttl if source.startswith('eastmoney')
                else max(ttl, 30.0)):
            force_refresh = False
            if (not source.startswith('eastmoney')
                    and _em_probe_due(source_market)):
                if probe_eastmoney(source_market):
                    force_refresh = True
                else:
                    _record_snapshot(source_market, rows)
                    return rows, source, {
                        'stale': False, 'age': now - at,
                        'backoff': round(
                            _em_cooldown_remaining(source_market), 1),
                        'probe_failed': True,
                    }
            if not force_refresh:
                info = {'stale': False, 'age': now - at, 'backoff': 0.0}
                _record_snapshot(source_market, rows)
                return rows, source, info
    if auto_switch:
        rows, source = fetch_stock_rows(source_market, prefer=prefer,
                                        auto_switch=True)
    else:
        rows, source = fetch_stock_rows(source_market, prefer=prefer)
    if rows:
        if source.startswith('eastmoney'):
            _save_stock_meta(source_market, rows)
        else:
            _apply_stock_meta(rows, source_market)
        # 备用源（腾讯/新浪）没有行业/概念/市值 → 尽量沿用旧东财快照里的字段 ✓
        if isinstance(entry, dict) and entry.get('rows'):
            old = {str(item.get('symbol')): item
                   for item in entry.get('rows') or []
                   if isinstance(item, dict)}
            for row in rows:
                prev = old.get(str(row.get('symbol')))
                if not isinstance(prev, dict):
                    continue
                for key in ('industry', 'region', 'concepts',
                            'cap', 'float_cap'):
                    if not row.get(key) and prev.get(key):
                        row[key] = prev[key]
        with lock:
            cache[cache_key] = {
                'at': now, 'rows': list(rows), 'source': source,
                'fails': 0, 'retry_at': 0.0}
        _record_snapshot(source_market, rows)
        return rows, source, {'stale': False, 'age': 0.0, 'backoff': 0.0}
    fails = int((entry or {}).get('fails') or 0) + 1
    delay = min(_BACKOFF_MAX, _BACKOFF_BASE * (2 ** (fails - 1)))
    with lock:
        base = dict(entry) if isinstance(entry, dict) else {}
        base.update({'fails': fails, 'retry_at': now + delay,
                     'source': base.get('source') or source})
        if 'at' not in base:
            base['at'] = now
            base['rows'] = []
        cache[cache_key] = base
    if isinstance(entry, dict) and entry.get('rows'):
        # 拉取失败 → 先沿用旧快照（标成 stale 由调用方提示）
        return (list(entry.get('rows') or []),
                str(entry.get('source') or source),
                {'stale': True, 'age': now - float(entry.get('at') or 0.0),
                 'backoff': round(delay, 1), 'error': source})
    return [], source, {'stale': True, 'age': 0.0,
                        'backoff': round(delay, 1), 'error': source}
