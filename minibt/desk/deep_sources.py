# -*- coding: utf-8 -*-
"""付费 / 需密钥的**深度源**：Databento / Sharadar / Alpaca / Tardis / Fugle ✓

定位：Yahoo（`global_market.GlobalFeed`）是**免费 + 延迟**的广度源；
这里补的是**长历史 / 逐笔 / 含退市 / 台股**这些 Yahoo 给不了的深度数据。

四条硬规矩（都落在代码里）：

1. **密钥只读环境变量**（不落盘、不回显；`status()` 只给 `configured` 与 key 长度）；
2. **先估再取**：`estimate()` 走 `data_policy.estimate_fetch`（dry-run 估行数 / 费用）；
3. **付费源必须 `confirm_paid=True`** 才真的发请求（`data_policy.guarded_fetch`）；
4. 结果统一成 `global_market` 的 K 线 frame（`datetime/open/high/low/close/
   volume/symbol/duration`，`datetime` 是 ns int64）→ 可直接
   `global_market.export_csv()` 落成**本地数据集**给回测 / 回放用 ✓

典型用法::

    from minibt.desk import deep_sources as deep
    print(deep.status())                      # 哪些源配了 key
    plan = deep.plan('alpaca', 'GLOBAL.NVDA', cycle=86400, start='2024-01-01')
    print(deep.estimate(plan))                # 估费用（不联网）
    out = deep.fetch_bars('alpaca', 'GLOBAL.NVDA', cycle=86400,
                          start='2024-01-01', confirm_paid=True)
    if out.get('ok'):
        from minibt.desk.global_market import export_csv
        export_csv(out['frame'], 'NVDA_alpaca_1d')

未配置 key 时 `fetch_bars()` 返回 `{'ok': False, 'status': 'no_credentials'}`，
不会抛异常 ✓
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import os
import urllib.parse
import urllib.request
from typing import Any

from . import data_policy as _policy

#: 各源声明（`env` = 需要的环境变量，任一命中即可；**只在这里列名字，不存值**）
SOURCES: dict[str, dict[str, Any]] = {
    'alpaca': {
        'label': 'Alpaca（美股，免费 key）',
        'billing': 'paid',            # 与 `data_policy.DEFAULT_SOURCES` 一致（保守）
        'asset_classes': ['equity', 'etf'],
        'markets': ['US'],
        'kinds': ['bars'],
        'env': ['ALPACA_API_KEY', 'APCA_API_KEY_ID'],
        'env_secret': ['ALPACA_API_SECRET', 'APCA_API_SECRET_KEY'],
        'doc': 'https://docs.alpaca.markets/docs/historical-api',
        'note': '免费 key；美股 2016 起；`feed=iex` 免费档 / `sip` 需订阅',
    },
    'databento': {
        'label': 'Databento（付费，按量计费）',
        'billing': 'paid',
        'asset_classes': ['equity', 'future'],
        'markets': ['US', 'GLOBAL'],
        'kinds': ['bars', 'trades', 'order_book'],
        'env': ['DATABENTO_API_KEY'],
        'env_secret': [],
        'doc': 'https://databento.com/docs/api-reference-historical',
        'note': '按量计费：**先 estimate() 再 confirm_paid=True**；'
                'dataset 用 EQUS.MINI / XNAS.ITCH / GLBX.MDP3',
    },
    'sharadar': {
        'label': 'Sharadar（付费，美股含退市）',
        'billing': 'paid',
        'asset_classes': ['equity'],
        'markets': ['US'],
        'kinds': ['bars', 'fundamentals'],
        'env': ['NASDAQ_DATA_LINK_API_KEY', 'SHARADAR_API_KEY'],
        'env_secret': [],
        'doc': 'https://data.nasdaq.com/data/SHARADAR',
        'note': '日线含**退市股**（防幸存者偏差）；Nasdaq Data Link 按订阅计费',
    },
    'tardis': {
        'label': 'Tardis（付费，加密逐笔 / L2）',
        'billing': 'paid',
        'asset_classes': ['crypto'],
        'markets': ['CRYPTO'],
        'kinds': ['trades', 'order_book'],
        'env': ['TARDIS_API_KEY'],
        'env_secret': [],
        'doc': 'https://docs.tardis.dev/api',
        'note': '每月 1 号免费；逐笔 / 增量 L2 原始文件（本模块按需聚合成 K 线）',
    },
    'fugle': {
        'label': 'Fugle（台股 TWSE / TPEx）',
        'billing': 'paid',
        'asset_classes': ['equity', 'fund', 'index'],
        'markets': ['TW'],
        'kinds': ['bars'],
        'env': ['FUGLE_API_KEY'],
        'env_secret': [],
        'doc': 'https://developer.fugle.tw/',
        'note': '台股日 / 分 K；免费档够个人用，商用看 Fugle 条款',
    },
}

#: 周期（秒）→ 各家 timeframe 写法 ✓
_ALPACA_TF = {60: '1Min', 300: '5Min', 900: '15Min', 1800: '30Min',
              3600: '1Hour', 86400: '1Day', 604800: '1Week'}
_FUGLE_TF = {60: '1', 300: '5', 900: '15', 1800: '30', 3600: '60',
             86400: 'D', 604800: 'W'}


# --------------------------------------------------------------------- 密钥
def _env_value(names: list[str]) -> tuple[str, str]:
    """读环境变量 → (变量名, 值)；都没有 → ('', '') ✓"""
    for name in names or []:
        value = str(os.environ.get(name) or '').strip()
        if value:
            return name, value
    return '', ''


def credentials(source: str) -> dict[str, str]:
    """取某源的密钥（**只从环境变量读**；不落盘 ✓）"""
    info = SOURCES.get(str(source or '').strip().lower())
    if not info:
        return {}
    out: dict[str, str] = {}
    key_name, key = _env_value(info.get('env') or [])
    if key:
        out['key'] = key
        out['key_env'] = key_name
    secret_name, secret = _env_value(info.get('env_secret') or [])
    if secret:
        out['secret'] = secret
        out['secret_env'] = secret_name
    return out


def configured(source: str) -> bool:
    """这个源配了 key 吗（需要 secret 的源要两个都有 ✓）"""
    info = SOURCES.get(str(source or '').strip().lower())
    if not info:
        return False
    cred = credentials(source)
    if not cred.get('key'):
        return False
    if info.get('env_secret') and not cred.get('secret'):
        return False
    return True


def status() -> list[dict[str, Any]]:
    """所有深度源的状态（**不回显密钥**：只给是否配置 / key 长度 ✓）"""
    out: list[dict[str, Any]] = []
    for key, info in SOURCES.items():
        cred = credentials(key)
        out.append({
            'id': key,
            'label': info.get('label', key),
            'billing': info.get('billing', 'paid'),
            'kinds': list(info.get('kinds') or []),
            'markets': list(info.get('markets') or []),
            'configured': configured(key),
            'env': list(info.get('env') or []),
            'env_secret': list(info.get('env_secret') or []),
            'key_env': cred.get('key_env', ''),
            'key_length': len(cred.get('key') or ''),
            'doc': info.get('doc', ''),
            'note': info.get('note', ''),
        })
    return out


# ------------------------------------------------------------------ plan/估费
def plan(source: str, symbol: str, *, cycle: int = 86400,
         start: str = '', end: str = '', limit: int = 5000,
         confirm_paid: bool = False, **extra: Any) -> dict[str, Any]:
    """构造一次取数的 plan（给 `estimate()` / `guarded_fetch()` 用）✓"""
    key = str(source or '').strip().lower()
    info = SOURCES.get(key) or {}
    body = {
        'source': key,
        'kind': 'bars',
        'symbols': [str(symbol or '')],
        'cycle': int(cycle or 86400),
        'start': str(start or ''),
        'end': str(end or ''),
        'limit': int(limit or 5000),
        'confirm_paid': bool(confirm_paid),
    }
    if info.get('billing'):
        body['billing'] = info['billing']
    body.update(extra)
    return body


def estimate(plan_dict: dict[str, Any], *, governance=None) -> dict[str, Any]:
    """**不联网**估行数 / 体积 / 费用（走 `data_policy.estimate_fetch`）✓"""
    body = dict(plan_dict or {})
    if body.get('rows') is None:
        body['rows'] = max(1, int(body.get('limit') or 1))
    return _policy.estimate_fetch(body, governance=governance)


# ------------------------------------------------------------------ HTTP 工具
def _proxy() -> str:
    try:
        from .global_market import proxy_of
        return proxy_of()
    except Exception:                                            # noqa: BLE001
        return ''


def _opener(proxy: str = ''):
    address = proxy or _proxy()
    if address:
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({'http': address, 'https': address}))
    return urllib.request.build_opener()


def _request(url: str, *, params: dict[str, Any] | None = None,
             data: bytes | None = None,
             headers: dict[str, str] | None = None,
             timeout: float = 20.0, proxy: str = '',
             raw: bool = False) -> Any:
    """GET / POST（带代理 + 超时）；`raw=True` 返回 bytes ✓"""
    address = str(url or '')
    if params:
        query = urllib.parse.urlencode(params, doseq=True)
        address += ('&' if '?' in address else '?') + query
    request = urllib.request.Request(
        address, data=data, headers=dict(headers or {}),
        method='POST' if data is not None else 'GET')
    with _opener(proxy).open(request, timeout=float(timeout)) as response:
        payload = response.read()
    if raw:
        return payload
    return json.loads(payload.decode('utf-8', errors='ignore'))


# ------------------------------------------------------------------ 解析器
def _rows_to_frame(rows: list[tuple], symbol: str, cycle: int):
    """`[(ts_seconds, o, h, l, c, v), …]` → K 线 frame（ns int64 datetime ✓）"""
    try:
        import pandas as pd
    except ImportError:                                          # pragma: no cover
        return None
    clean = []
    for item in rows or []:
        try:
            ts = int(item[0])
            o, h, l, c = (float(item[1]), float(item[2]),
                          float(item[3]), float(item[4]))
            v = float(item[5]) if item[5] is not None else 0.0
        except (IndexError, TypeError, ValueError):
            continue
        clean.append((ts * 10 ** 9, o, h, l, c, v))
    if not clean:
        return None
    frame = pd.DataFrame(clean, columns=['datetime', 'open', 'high', 'low',
                                         'close', 'volume'])
    frame = frame.drop_duplicates(subset=['datetime'], keep='last')
    frame = frame.sort_values('datetime').reset_index(drop=True)
    frame['symbol'] = str(symbol)
    frame['duration'] = int(cycle)
    return frame


def parse_alpaca_bars(payload: Any, symbol: str, cycle: int):
    """Alpaca `/v2/stocks/bars` → frame ✓

    结构：`{"bars": {"AAPL": [{"t": "2024-01-02T05:00:00Z", "o":…, "c":…,
    "v":…}]}}`（时间是 ISO；日线是盘前 UTC 05:00）
    """
    import datetime as _dt

    block = (payload or {}).get('bars') if isinstance(payload, dict) else None
    items: list[dict] = []
    if isinstance(block, dict):
        items = list(block.get(symbol.split('.')[-1]) or [])
        if not items:
            for value in block.values():
                items = list(value or [])
                break
    rows = []
    for item in items:
        text = str(item.get('t') or '')
        try:
            stamp = _dt.datetime.fromisoformat(text.replace('Z', '+00:00'))
            rows.append((int(stamp.timestamp()), item.get('o'), item.get('h'),
                         item.get('l'), item.get('c'), item.get('v')))
        except ValueError:
            continue
    return _rows_to_frame(rows, symbol, cycle)


def parse_databento_jsonl(body: bytes, symbol: str, cycle: int):
    """Databento `timeseries.get_range`（encoding=json）→ frame ✓

    每行一条 JSON：`{"hd": {"ts_event": "2024-01-02T00:00:00Z"}, "open": …,
    "high": …, "low": …, "close": …, "volume": …}`（价格是十进制字符串）
    """
    import datetime as _dt

    rows = []
    text = (body or b'').decode('utf-8', errors='ignore')
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        stamp = str((item.get('hd') or {}).get('ts_event')
                    or item.get('ts_event') or '')
        try:
            moment = _dt.datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        except ValueError:
            continue
        try:
            rows.append((int(moment.timestamp()), float(item.get('open')),
                         float(item.get('high')), float(item.get('low')),
                         float(item.get('close')),
                         float(item.get('volume') or 0.0)))
        except (TypeError, ValueError):
            continue
    return _rows_to_frame(rows, symbol, cycle)


def parse_sharadar(payload: Any, symbol: str, cycle: int):
    """Sharadar `SHARADAR/SEP` → frame ✓

    结构：`{"datatable": {"columns": [{"name": "ticker"}, …], "data": [[…]]}}`
    （列含 ticker / date / open / high / low / close / volume）
    """
    import datetime as _dt

    table = (payload or {}).get('datatable') if isinstance(payload, dict) else None
    columns = [str(item.get('name') or '').lower()
               for item in ((table or {}).get('columns') or [])]
    index = {name: position for position, name in enumerate(columns)}
    rows = []
    for item in list((table or {}).get('data') or []):
        try:
            date_text = str(item[index['date']])
            moment = _dt.datetime.strptime(date_text[:10], '%Y-%m-%d')
            rows.append((int(moment.timestamp()), item[index['open']],
                         item[index['high']], item[index['low']],
                         item[index['close']], item[index.get('volume', 0)]))
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return _rows_to_frame(rows, symbol, cycle)


def parse_fugle_candles(payload: Any, symbol: str, cycle: int):
    """Fugle `/candles` → frame ✓

    结构：`{"candles": [{"date": "2024-01-02", "open": …, "close": …,
    "volume": …}]}`；分钟线 `date` 是 `2024-01-02T09:00:00`
    """
    import datetime as _dt

    items = (payload or {}).get('candles') if isinstance(payload, dict) else None
    rows = []
    for item in list(items or []):
        text = str(item.get('date') or '')
        try:
            moment = _dt.datetime.fromisoformat(text)
        except ValueError:
            try:
                moment = _dt.datetime.strptime(text[:10], '%Y-%m-%d')
            except ValueError:
                continue
        try:
            rows.append((int(moment.timestamp()), item.get('open'),
                         item.get('high'), item.get('low'),
                         item.get('close'), item.get('volume')))
        except (TypeError, ValueError):
            continue
    return _rows_to_frame(rows, symbol, cycle)


def parse_tardis_trades(csv_text: str, symbol: str, cycle: int):
    """Tardis 逐笔 CSV → **聚合**成 K 线 frame ✓

    CSV 头：`exchange,symbol,id,localTimestamp,Timestamp,Price,Amount,Side`
    （`Timestamp` 是纳秒；`Price` / `Amount` 是成交价 / 数量）
    """
    buckets: dict[int, list[float]] = {}
    lines = (csv_text or '').splitlines()
    if not lines:
        return None
    header = [item.strip().lower() for item in lines[0].split(',')]
    try:
        price_at = header.index('price')
        amount_at = header.index('amount')
        stamp_at = header.index('timestamp')
    except ValueError:
        return None
    step = max(1, int(cycle))
    for line in lines[1:]:
        parts = line.split(',')
        if len(parts) <= max(price_at, amount_at, stamp_at):
            continue
        try:
            stamp = int(parts[stamp_at]) / 1e9
            price = float(parts[price_at])
            amount = float(parts[amount_at])
        except ValueError:
            continue
        slot = int(stamp // step) * step
        bucket = buckets.get(slot)
        if bucket is None:
            buckets[slot] = [price, price, price, price, amount]
        else:
            bucket[1] = max(bucket[1], price)
            bucket[2] = min(bucket[2], price)
            bucket[3] = price
            bucket[4] += amount
    rows = [(slot, value[0], value[1], value[2], value[3], value[4])
            for slot, value in sorted(buckets.items())]
    return _rows_to_frame(rows, symbol, cycle)


# ------------------------------------------------------------------ 取数
def _ticker(symbol: str) -> str:
    """`GLOBAL.NVDA` → `NVDA`；`NVDA` 原样 ✓"""
    text = str(symbol or '').strip()
    head, _, tail = text.partition('.')
    if head.upper() in ('GLOBAL', 'US', 'TW', 'TWSE'):
        return tail
    return text or text


def _fetch_alpaca(plan_dict: dict[str, Any]):
    cred = credentials('alpaca')
    ticker = _ticker(plan_dict['symbols'][0])
    cycle = int(plan_dict.get('cycle') or 86400)
    params = {
        'symbols': ticker,
        'timeframe': _ALPACA_TF.get(cycle, '1Day'),
        'adjustment': str(plan_dict.get('adjustment') or 'raw'),
        'limit': int(plan_dict.get('limit') or 5000),
        'feed': str(plan_dict.get('feed') or 'iex'),
    }
    if plan_dict.get('start'):
        params['start'] = str(plan_dict['start'])
    if plan_dict.get('end'):
        params['end'] = str(plan_dict['end'])
    payload = _request(
        'https://data.alpaca.markets/v2/stocks/bars', params=params,
        headers={'APCA-API-KEY-ID': cred.get('key', ''),
                 'APCA-API-SECRET-KEY': cred.get('secret', ''),
                 'Accept': 'application/json'})
    return payload, parse_alpaca_bars


def _fetch_databento(plan_dict: dict[str, Any]):
    cred = credentials('databento')
    cycle = int(plan_dict.get('cycle') or 86400)
    body = urllib.parse.urlencode({
        'dataset': str(plan_dict.get('dataset') or 'EQUS.MINI'),
        'schema': 'ohlcv-1d' if cycle >= 86400 else 'ohlcv-1m',
        'symbols': _ticker(plan_dict['symbols'][0]),
        'stype_in': 'raw_symbol',
        'start': str(plan_dict.get('start') or '2024-01-01'),
        'end': str(plan_dict.get('end') or ''),
        'encoding': 'json',
    }).encode('utf-8')
    auth = base64.b64encode(
        f"{cred.get('key', '')}:".encode()).decode()
    payload = _request(
        'https://hist.databento.com/v0/timeseries.get_range', data=body,
        headers={'Authorization': f'Basic {auth}',
                 'Content-Type': 'application/x-www-form-urlencoded'},
        raw=True)
    return payload, parse_databento_jsonl


def _fetch_sharadar(plan_dict: dict[str, Any]):
    cred = credentials('sharadar')
    params = {
        'ticker': _ticker(plan_dict['symbols'][0]),
        'api_key': cred.get('key', ''),
        'qopts.per_page': int(plan_dict.get('limit') or 5000),
    }
    if plan_dict.get('start'):
        params['date.gte'] = str(plan_dict['start'])[:10]
    if plan_dict.get('end'):
        params['date.lte'] = str(plan_dict['end'])[:10]
    payload = _request('https://data.nasdaq.com/api/v3/datatables/'
                       'SHARADAR/SEP.json', params=params,
                       headers={'Accept': 'application/json'})
    return payload, parse_sharadar


def _fetch_fugle(plan_dict: dict[str, Any]):
    cred = credentials('fugle')
    cycle = int(plan_dict.get('cycle') or 86400)
    market = str(plan_dict.get('market') or 'TWSE')
    ticker = _ticker(plan_dict['symbols'][0])
    params = {'timeframe': _FUGLE_TF.get(cycle, 'D')}
    if plan_dict.get('start'):
        params['from'] = str(plan_dict['start'])[:10]
    if plan_dict.get('end'):
        params['to'] = str(plan_dict['end'])[:10]
    payload = _request(
        'https://api.fugle.tw/marketdata/v1.0/stock/'
        f'{market}/{ticker}/candles', params=params,
        headers={'X-API-KEY': cred.get('key', ''),
                 'Accept': 'application/json'})
    return payload, parse_fugle_candles


def _fetch_tardis(plan_dict: dict[str, Any]):
    """Tardis：按天拉逐笔 CSV.gz → 聚合成 K 线 ✓"""
    cred = credentials('tardis')
    exchange = str(plan_dict.get('exchange') or 'binance')
    day = str(plan_dict.get('start') or '')[:10] or '2024-01-01'
    ticker = _ticker(plan_dict['symbols'][0]).replace('/', '_')
    url = (f'https://datasets.tardis.dev/v1/{exchange}/trades/'
           f'{day}/{ticker}.csv.gz')
    raw = _request(url,
                   headers={'Authorization': f"Bearer {cred.get('key', '')}"},
                   raw=True, timeout=40.0)
    text = gzip.GzipFile(fileobj=io.BytesIO(raw or b'')).read().decode(
        'utf-8', errors='ignore')
    return text, parse_tardis_trades


_FETCHERS = {
    'alpaca': _fetch_alpaca,
    'databento': _fetch_databento,
    'sharadar': _fetch_sharadar,
    'fugle': _fetch_fugle,
    'tardis': _fetch_tardis,
}


def fetch_bars(source: str, symbol: str, *, cycle: int = 86400,
               start: str = '', end: str = '', limit: int = 5000,
               confirm_paid: bool = False,
               governance=None, **extra: Any) -> dict[str, Any]:
    """从某个深度源取 K 线（**付费源必须 `confirm_paid=True`**）✓

    返回 ``{'ok', 'status', 'frame', 'estimate'}``：

    * `status='no_credentials'` → 没配 key（不抛错）；
    * `status='confirm_required'` → 付费源还没确认（**没有发请求** ✓）；
    * `status='done'` → `frame` 是 K 线 DataFrame（可直接 `export_csv`）✓
    """
    key = str(source or '').strip().lower()
    if key not in SOURCES:
        return {'ok': False, 'status': 'unknown_source', 'source': key,
                'error': f'未知深度源：{key}（可选：{"/".join(SOURCES)}）'}
    if not configured(key):
        info = SOURCES[key]
        names = list(info.get('env') or []) + list(info.get('env_secret') or [])
        return {'ok': False, 'status': 'no_credentials', 'source': key,
                'error': f'{key} 缺少密钥：请设置环境变量 {names}',
                'doc': info.get('doc', '')}
    plan_dict = plan(key, symbol, cycle=cycle, start=start, end=end,
                     limit=limit, confirm_paid=confirm_paid, **extra)
    fetcher = _FETCHERS.get(key)
    if fetcher is None:                                          # pragma: no cover
        return {'ok': False, 'status': 'unsupported', 'source': key}

    def run(_plan: dict[str, Any]):
        payload, parser = fetcher(plan_dict)
        return parser(payload, symbol, int(cycle))

    result = _policy.guarded_fetch(plan_dict, run, governance=governance)
    estimate = result.get('estimate') or {}
    if not result.get('ok'):
        return {'ok': False, 'status': str(result.get('status') or 'error'),
                'source': key, 'estimate': estimate,
                'error': str(result.get('error') or result.get('reason') or '')}
    frame = result.get('result')
    if frame is None or not len(frame):
        return {'ok': False, 'status': 'empty', 'source': key,
                'estimate': estimate, 'error': '这个源没返回数据'}
    return {'ok': True, 'status': 'done', 'source': key, 'frame': frame,
            'rows': int(len(frame)), 'estimate': estimate}


__all__ = [
    'SOURCES', 'credentials', 'configured', 'status', 'plan', 'estimate',
    'fetch_bars', 'parse_alpaca_bars', 'parse_databento_jsonl',
    'parse_sharadar', 'parse_fugle_candles', 'parse_tardis_trades',
]
