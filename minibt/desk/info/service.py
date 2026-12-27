"""资讯服务：**缓存优先 + 后台抓取**（页面 / MCP 工具都走这里 ✓）。

调用约定：

* `news()` / `calendar()` 立刻返回**缓存**（可能为空），需要新数据时
  `refresh_*` 在**后台线程**抓取并回调 `on_done`（desk 收到后用补丁推给前端）；
* 抓取失败不影响界面：返回缓存 + `stale` 标记 + `error` 原因；
* 所有入口都容忍「没装 AkShare」→ `need_install` + 安装提示。
"""
from __future__ import annotations

import datetime as _dt
import re
import threading
import time
from collections.abc import Callable
from typing import Any

from . import cache, providers
from . import sources as _sources

#: 后台抓取去重（同一类同时只跑一个 ✓）
_RUNNING: dict[str, bool] = {}
_LOCK = threading.Lock()

#: 没数据时的兜底（保持首页不空白；和旧版静态一样 ✓）
FALLBACK_EVENTS = [
    {'time': '20:30', 'text': '美国初请失业金人数', 'tail': '宏观',
     'tone': 'amber'},
    {'time': '22:00', 'text': '欧洲央行利率决议', 'tail': '宏观',
     'tone': 'blue'},
]

#: 地区筛选别名（前端用 CN / US / EU / JP / UK，缓存里是中文 ✓）
REGION_ALIASES: dict[str, tuple[str, ...]] = {
    'cn': ('中国', '中华人民共和国', '香港', '台湾'),
    'us': ('美国',),
    'eu': ('欧元区', '欧盟', '欧洲', '德国', '法国', '意大利', '西班牙'),
    'jp': ('日本',),
    'uk': ('英国',),
}

CATEGORY_ALIASES: dict[str, str] = {
    '宏观': 'macro',
    '数据': 'data',
    '事件': 'event',
    'news': 'news',
}


def _key(kind: str, symbol: str = '', day: str = '') -> str:
    """缓存标记键：空的部分不拼（`flash` / `flash:600519` ✓）"""
    return ':'.join(part for part in (kind, symbol, day) if part)


def _row_source_hit(row: dict[str, Any], wanted: set[str]) -> bool:
    candidates = [row.get('source_id'), row.get('source')]
    for key in ('source_ids', 'sources'):
        value = row.get(key)
        if isinstance(value, (list, tuple)):
            candidates.extend(value)
    return any(str(item or '').strip().lower() in wanted
               for item in candidates)


def _wanted_set(values: Any) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, str):
        parts = values.replace('，', ',').split(',')
    elif isinstance(values, (list, tuple, set)):
        parts = [str(item) for item in values]
    else:
        parts = [str(values)]
    return {part.strip().lower() for part in parts if part.strip()}


def _row_region_hit(row: dict[str, Any], wanted: set[str]) -> bool:
    region = str(row.get('region') or row.get('country') or '').strip()
    if not region:
        return False
    for item in wanted:
        aliases = REGION_ALIASES.get(item) or (item,)
        if any(alias and (alias in region or region in alias)
               for alias in aliases):
            return True
    return False


def _row_importance_hit(row: dict[str, Any], wanted: set[str]) -> bool:
    if not wanted:
        return True
    level = str(row.get('importance_level') or '').strip().lower()
    if not level:
        level = _sources.importance_level(row.get('importance'))
    for item in wanted:
        if item in ('high', '高', '重要'):
            if level == 'high':
                return True
        elif item in ('medium', 'mid', '中', '中等'):
            if level == 'medium':
                return True
        elif item in ('low', '低', '一般'):
            if level == 'low':
                return True
        elif item == level:
            return True
        else:
            try:
                if _sources.importance_level(int(float(item))) == level:
                    return True
            except (TypeError, ValueError):
                continue
    return False


def _row_category_hit(row: dict[str, Any], wanted: set[str]) -> bool:
    if not wanted:
        return True
    category = str(row.get('category') or 'macro').strip().lower()
    category = CATEGORY_ALIASES.get(category, category)
    for item in wanted:
        mapped = CATEGORY_ALIASES.get(item, item)
        if category == mapped:
            return True
    return False


def _row_symbol_hit(row: dict[str, Any], wanted: set[str]) -> bool:
    if not wanted:
        return True
    candidates = [row.get('symbol')]
    values = row.get('symbols')
    if isinstance(values, (list, tuple)):
        candidates.extend(values)
    return any(str(item or '').strip().lower() in wanted
               for item in candidates)


def _enrich_event(row: dict[str, Any], kind: str) -> dict[str, Any]:
    """统一 Event 字段兼容补齐（旧缓存行也能拿到 importance_level 等 ✓）"""
    if kind == 'calendar':
        name = row.get('event') or row.get('title') or ''
        row['event'] = name
        row['title'] = name
        row.setdefault('country', row.get('region') or '')
        row.setdefault('source', '')
        row.setdefault('source_id', '')
    else:
        row.setdefault('time', row.get('published') or '')
        row.setdefault('source_id', '')
        row.setdefault('symbols', [row.get('symbol')]
                       if row.get('symbol') else [])
    row['importance'] = int(row.get('importance') or 0)
    if not row.get('importance_level'):
        row['importance_level'] = _sources.importance_level(
            row['importance'])
    if not isinstance(row.get('sources'), list):
        row['sources'] = []
    if not isinstance(row.get('source_ids'), list):
        row['source_ids'] = []
    return row


def _spawn(key: str, work: Callable[[], Any],
           on_done: Callable[[Any], None] | None = None) -> bool:
    """后台跑一次抓取（同一个 key 不并发 ✓）"""
    with _LOCK:
        if _RUNNING.get(key):
            return False
        _RUNNING[key] = True

    def runner() -> None:
        result: Any = None
        error = ''
        try:
            result = work()
        except Exception as exc:                             # noqa: BLE001
            error = f'{type(exc).__name__}: {exc}'
        finally:
            with _LOCK:
                _RUNNING[key] = False
            if on_done is not None:
                try:
                    on_done({'result': result, 'error': error})
                except Exception:                            # noqa: BLE001
                    ...

    threading.Thread(target=runner, daemon=True).start()
    return True


# ---------------------------------------------------------------- 日历
def calendar(days: int = 3, day: str | None = None,
             limit: int = 200, sources: list[str] | None = None,
             regions: Any = None, importance: Any = None,
             categories: Any = None, start: str = '',
             end: str = '') -> dict[str, Any]:
    """读缓存里的财经日历；支持地区 / 重要度 / 分类 / 日期范围筛选 ✓"""
    start_text = str(start or '').strip()
    end_text = str(end or '').strip()
    days_list: list[str]
    if day:
        days_list = [day]
    elif start_text or end_text:
        try:
            first = _dt.date.fromisoformat(start_text or end_text)
            last = _dt.date.fromisoformat(end_text or start_text)
            if last < first:
                first, last = last, first
            span = min(120, (last - first).days + 1)
            days_list = [(first + _dt.timedelta(days=offset)).isoformat()
                         for offset in range(span)]
        except ValueError:
            days_list = [
                (_dt.date.today() + _dt.timedelta(days=offset)).isoformat()  # noqa: DTZ011
                for offset in range(max(1, min(int(days or 3), 7)))]
    else:
        days_list = [
            (_dt.date.today() + _dt.timedelta(days=offset)).isoformat()  # noqa: DTZ011
            for offset in range(max(1, min(int(days or 3), 7)))]
    wanted_sources = _wanted_set(sources)
    wanted_regions = _wanted_set(regions)
    wanted_importance = _wanted_set(importance)
    wanted_categories = _wanted_set(categories)
    filtering = bool(wanted_sources or wanted_regions
                     or wanted_importance or wanted_categories)
    size = max(1, min(int(limit or 200), 1000))
    rows = cache.load_calendar(
        days_list, limit=min(1000, max(size, 400)) if filtering else limit)
    rows = [_enrich_event(row, 'calendar') for row in rows]
    if wanted_sources:
        rows = [row for row in rows
                if _row_source_hit(row, wanted_sources)]
    if wanted_regions:
        rows = [row for row in rows
                if _row_region_hit(row, wanted_regions)]
    if wanted_importance:
        rows = [row for row in rows
                if _row_importance_hit(row, wanted_importance)]
    if wanted_categories:
        rows = [row for row in rows
                if _row_category_hit(row, wanted_categories)]
    rows = rows[:size]
    return {'ok': True, 'day': day or '', 'days': days_list,
            'count': len(rows), 'items': rows,
            'stale': not cache.fresh(_key('calendar', '', days_list[0]),
                                     'calendar'),
            'sources': _sources.status_items(),
            'installed': providers.akshare_info()['installed']}


def refresh_calendar(days: int = 3,
                     on_done: Callable[[dict[str, Any]], None] | None = None,
                     start: str | None = None
                     ) -> bool:
    """后台抓日历 → 写缓存 → 回调（`{'items': [...]}`）

    ★ `start`：从哪天起抓（`YYYY-MM-DD`，默认今天）。以前**永远从今天起算**
      → 查「下周三」或某个历史日期时，那一格缓存永远空 ✗
    """
    days = max(1, min(int(days or 3), 7))
    start_text = str(start or '').strip()[:10]
    today = start_text or _dt.date.today().isoformat()  # noqa: DTZ011

    def work() -> dict[str, Any]:
        items = (providers.fetch_calendar(days, start_text) if start_text
                 else providers.fetch_calendar(days))
        saved = cache.save_calendar(items)
        cache.meta_set(_key('calendar', '', today), str(saved))
        cache._maybe_prune()
        return {'items': items, 'saved': saved, 'days': days,
                'start': today}

    def done(payload: dict[str, Any]) -> None:
        if on_done is not None:
            on_done(payload)

    return _spawn(_key('calendar', '', today), work, done)


def home_calendar(limit: int = 500) -> dict[str, Any]:
    """首页「事件日历」= **资讯中心 → 日历**的原始数据（不过滤 ✓）

    * 行 = ``时间 / 事件 / 前值``（`previous` 就是"前值"列 ✓）；
    * ★ 2026-11-21 用户要求：**不要过滤**（以前把"已经过去"的剔除 → 晚上
      一条都不剩，只能落回静态两条，数据看着不准确 ✗）→ 今天缓存里的
      **全部**事件按时间升序返回，前端滚动显示；
    * `day` = 数据所属日期（首页标题直接显示它，例如 `2026-11-23` ✓）。
    """
    day = _dt.date.today().isoformat()            # noqa: DTZ011
    try:
        rows = cache.load_calendar([day], limit=1000)
    except Exception:                                        # noqa: BLE001
        rows = []
    items: list[dict[str, Any]] = []
    for row in rows:
        time_text = str(row.get('time') or '').strip()
        importance = int(row.get('importance') or 0)
        items.append({
            'time': time_text[:5] or '--:--',
            'text': (f"{row.get('region') or ''} "
                     f"{row.get('event') or ''}").strip(),
            'previous': str(row.get('previous') or ''),
            'forecast': str(row.get('forecast') or ''),
            'actual': str(row.get('actual') or ''),
            'importance': importance,
            'tone': 'amber' if importance >= 2 else 'blue',
        })
    if not items:
        # 缓存空（没装 AkShare / 还没抓过）→ 静态兜底，别让首页空着 ✓
        for item in FALLBACK_EVENTS:
            items.append({
                'time': str(item.get('time') or ''),
                'text': str(item.get('text') or ''),
                'previous': '', 'forecast': '', 'actual': '',
                'importance': 1, 'tone': str(item.get('tone') or 'blue'),
            })
    items.sort(key=lambda item: item['time'])
    return {'ok': True, 'day': day,
            'items': items[:max(1, int(limit or 500))],
            'count': len(items),
            'stale': not cache.fresh(_key('calendar', '', day), 'calendar'),
            'installed': providers.akshare_info()['installed']}


def home_events(limit: int = 200) -> list[dict[str, Any]]:
    """首页「事件日历」的行（兼容旧调用：直接返回 items ✓）"""
    data = home_calendar(limit=limit)
    return list(data.get('items') or [])


# ---------------------------------------------------------------- 新闻
def news(kind: str = 'flash', symbol: str = '', limit: int = 40,
         query: str = '', sources: list[str] | None = None,
         since: str = '', until: str = '',
         symbols: Any = None) -> dict[str, Any]:
    """读缓存；`query` 非空时只搜索（不联网 ✓）"""
    kind = str(kind or 'flash').lower()
    wanted = _wanted_set(sources)
    wanted_symbols = _wanted_set(symbols)
    since_text = str(since or '').strip()
    until_text = str(until or '').strip()
    size = max(1, min(int(limit or 40), 500))
    filtering = bool(wanted or wanted_symbols or since_text or until_text)
    load_limit = min(500, max(size, 200)) if filtering else size
    if query:
        rows = cache.search_news(query, limit=load_limit)
    else:
        rows = cache.load_news(kind, symbol, limit=load_limit)
    rows = [_enrich_event(row, 'news') for row in rows]
    if wanted:
        rows = [row for row in rows if _row_source_hit(row, wanted)]
    if wanted_symbols:
        rows = [row for row in rows
                if _row_symbol_hit(row, wanted_symbols)]
    if since_text:
        rows = [row for row in rows
                if str(row.get('published') or '') >= since_text]
    if until_text:
        rows = [row for row in rows
                if str(row.get('published') or '') <= until_text]
    rows = rows[:size]
    return {'ok': True, 'kind': kind, 'symbol': symbol,
            'count': len(rows), 'items': rows,
            'query': query,
            'sources': _sources.status_items(),
            'stale': (not query) and (not cache.fresh(
                _key(kind, symbol), kind)),
            'installed': providers.akshare_info()['installed']}


def refresh_news(kind: str = 'flash', symbol: str = '', limit: int = 40,
                 on_done: Callable[[dict[str, Any]], None] | None = None
                 ) -> bool:
    kind = str(kind or 'flash').lower()

    def work() -> dict[str, Any]:
        items = providers.fetch_news(kind, symbol, limit)
        saved = cache.save_news(items)
        cache.meta_set(_key(kind, symbol), str(saved))
        cache._maybe_prune()
        return {'items': items, 'saved': saved, 'kind': kind,
                'symbol': symbol}

    return _spawn(_key(kind, symbol), work, on_done)


# ---------------------------------------------------------------- 状态
def status() -> dict[str, Any]:
    info = providers.akshare_info()
    data = cache.stats()
    return {
        'ok': True,
        'installed': info['installed'],
        'version': info.get('version', ''),
        'error': info.get('error', ''),
        'hint': info.get('hint', ''),
        'last_error': providers.last_error(),
        'cache': data,
        'ttl': dict(cache.TTL),
        'sources': _sources.status_items(),
        'running': [key for key, value in _RUNNING.items() if value],
    }


def sources_status() -> dict[str, Any]:
    """数据源列表 + 开关 + 健康度（`info_sources` 命令用 ✓）"""
    data = _sources.status()
    data['installed'] = bool(providers.akshare_info().get('installed'))
    return data


def prune_history(days: int | None = None) -> dict[str, Any]:
    """清理超过保留期的历史（30~90 天，默认 60 ✓）"""
    return cache.prune(days)


def clear() -> dict[str, Any]:
    cache.clear()
    return status()


# ---------------------------------------------------------------- 宏观
def _macro_ttl() -> float:
    """宏观序列的缓存时长（秒）✓"""
    return float(cache.TTL.get('macro', 12 * 3600))


def _macro_rows(cached: Any, fetched: float) -> dict[str, dict[str, Any]]:
    """快照行 → `{key: 行}`；没有 `at` 的老缓存按快照的 fetched 时间补上 ✓"""
    out: dict[str, dict[str, Any]] = {}
    for row in cached or []:
        if not isinstance(row, dict):
            continue
        key = str(row.get('key') or '')
        if not key:
            continue
        entry = dict(row)
        try:
            entry['at'] = float(entry.get('at') or fetched or 0)
        except (TypeError, ValueError):
            entry['at'] = float(fetched or 0)
        out[key] = entry
    return out


def _macro_merge(existing: dict[str, dict[str, Any]],
                 fresh: list[dict[str, Any]],
                 stamp: float) -> list[dict[str, Any]]:
    """新抓的并进快照（**按 `macro_names()` 的顺序**排好，旧行保留 ✓）"""
    merged = dict(existing)
    for row in fresh or []:
        if not isinstance(row, dict):
            continue
        key = str(row.get('key') or '')
        if not key:
            continue
        merged[key] = {**row, 'at': stamp}
    order = providers.macro_names()
    out = [merged[key] for key in order if key in merged]
    out += [row for key, row in merged.items() if key not in set(order)]
    return out


def _macro_need(rows: dict[str, dict[str, Any]], wanted: list[str],
                refresh: bool) -> list[str]:
    """要抓哪些：`refresh` → 全要；否则只抓「没有的 + 过期的」那几条 ✓"""
    now = time.time()
    ttl = _macro_ttl()
    need: list[str] = []
    for key in wanted:
        row = rows.get(key)
        if refresh or row is None:
            need.append(key)
            continue
        try:
            age = now - float(row.get('at') or 0)
        except (TypeError, ValueError):
            age = ttl + 1
        if age >= ttl:
            need.append(key)
    return need


def macro(names: list[str] | None = None, limit: int = 12,
          refresh: bool = False,
          on_done: Callable[[dict[str, Any]], None] | None = None,
          spawn: bool = True
          ) -> dict[str, Any]:
    """宏观指标：缓存优先；**按需补齐**（只抓缺的 / 过期的）✓

    2026-12-26：序列从 12 → 31 条后，「一次抓全量」要 23 秒（网络 + 0.6s
    限速）→ 现在每行记 `at`，只抓**这次要的那几条**里缺的 / 过期的
    （例：看「央行利率」= 5 条 ≈ 4 秒；新加序列后也只补新序列 ✓）。

    ★ `spawn=False`：**只读不抓**（调用方想先看看缺哪些再决定怎么抓，
      不然这一次调用就把后台抓取占住了，后面带 `on_done` 的调用会被
      「同一个 key 不并发」挡掉 → 永远等不到推送 ✗）。
    """
    key = _key('macro')
    snapshot = cache.load_snapshot(key) or {}
    fetched = float(snapshot.get('fetched') or 0)
    rows = _macro_rows(snapshot.get('payload') or [], fetched)
    all_names = providers.macro_names()
    requested = [str(item) for item in (names or []) if str(item)]
    wanted = [name for name in requested if name in set(all_names)]
    wanted = wanted or all_names
    need = _macro_need(rows, wanted, refresh)
    spawned = False
    if need and spawn:
        def work() -> list[dict[str, Any]]:
            # ★ 只抓 `need`（不再是全量 31 条）→ 并进快照 ✓
            fresh = providers.fetch_macro(need, limit=limit)
            stamp = time.time()
            merged = _macro_merge(_macro_rows(
                cache.load_snapshot(key).get('payload') or [],
                float(cache.load_snapshot(key).get('fetched') or 0)),
                fresh, stamp)
            cache.save_snapshot(key, merged)
            return merged

        def done(payload: dict[str, Any]) -> None:
            items = payload.get('result') or []
            if on_done is not None:
                on_done({'ok': bool(items), 'items': items,
                         'error': payload.get('error') or ''})

        spawned = _spawn(key, work, done)
    out_rows = [rows[name] for name in wanted if name in rows]
    return {'ok': True, 'names': all_names,
            'count': len(out_rows), 'items': out_rows,
            'filtered': sorted(set(requested)),
            'pending': need,
            'spawned': bool(spawned),
            'missing': [name for name in all_names if name not in rows],
            'stale': bool(need),
            'installed': providers.akshare_info()['installed']}


# ---------------------------------------------------------------- 标的（期货）
def _snapshot_info(symbol: str, kind: str, builder) -> dict[str, Any]:
    """通用：整块快照（合约 / 库存 / 基差）+ 失败不抛 ✓"""
    key = _key(kind, symbol)
    row = cache.load_snapshot(key)
    fresh = cache.snapshot_fresh(key, kind)
    if not row.get('payload'):
        try:
            payload = builder()
            cache.save_snapshot(key, payload)
            return payload
        except Exception as error:                            # noqa: BLE001
            return {'error': f'{type(error).__name__}: {error}',
                    'stale': True}
    return {**row['payload'], 'stale': not fresh}


def symbol_info(symbol: str, desk=None) -> dict[str, Any]:
    """标的资料：期货 = 合约规则 + 库存 + 基差；股票 = 富途快照 + 财务 + 公告 ✓"""
    text = str(symbol or '').strip()
    if not text:
        return {'ok': False, 'error': '需要 symbol'}
    # ★ 股票：富途优先，AkShare 兜底（用户 2026-11-08 ✓）
    if providers.is_stock(text):
        return stock_info(text, desk)
    variety = providers.variety_of(text)
    out: dict[str, Any] = {
        'ok': True, 'symbol': text, 'variety': variety,
        'exchange': providers.exchange_of(text),
        'installed': providers.akshare_info()['installed'],
    }
    if not providers.akshare_info()['installed']:
        out.update({'ok': False, 'need_install': True,
                    'hint': 'pip install "minibt[news]"（或 pip install akshare）'})
        return out
    out['profile'] = _snapshot_info(
        text, 'profile', lambda: providers.fetch_profile(text))
    if variety:
        out['contract'] = _snapshot_info(
            text, 'contract', lambda: providers.fetch_contract(variety))
        try:
            out['inventory'] = _snapshot_info(
                text, 'inventory', lambda: providers.fetch_inventory(variety))
        except Exception as error:                            # noqa: BLE001
            out['inventory'] = {'error': str(error)}
        out['basis'] = _snapshot_info(
            text, 'basis', lambda: providers.fetch_basis(variety))
    return out


def refresh_symbol(symbol: str,
                   on_done: Callable[[dict[str, Any]], None] | None = None
                   ) -> bool:
    """强制刷新一个标的的三块数据（合约 / 库存 / 基差）✓"""
    text = str(symbol or '')
    variety = providers.variety_of(text)
    for kind in (('contract', 'inventory', 'basis') if variety else ()):
        cache.save_snapshot(_key(kind, text), None)

    def work() -> dict[str, Any]:
        return symbol_info(text)
    return _spawn(_key('symbol', text), work,
                  (lambda payload: on_done(payload)) if on_done else None)


# ---------------------------------------------------------------- 股票（P2）
def _stock_piece(desk, symbol: str, kind: str, builder) -> dict[str, Any]:
    """股票数据块：快照缓存 + 失败降级 ✓"""
    key = _key(kind, symbol)
    row = cache.load_snapshot(key)
    fresh = cache.snapshot_fresh(key, kind)
    if not row.get('payload'):
        try:
            payload = builder()
            if payload:
                cache.save_snapshot(key, payload)
            return payload or {}
        except Exception as error:                            # noqa: BLE001
            return {'error': f'{type(error).__name__}: {error}', 'stale': True}
    return {**row['payload'], 'stale': not fresh}


def stock_info(symbol: str, desk=None) -> dict[str, Any]:
    """个股资料：**富途优先**（快照 / 资金流），AkShare 兜底（财务 / 公告）。

    用户 2026-11-08：「优先使用富途，没连富途再用 AkShare」✓
    """
    from . import futu_source
    text = str(symbol or '').strip()
    if not text:
        return {'ok': False, 'error': '需要 symbol'}
    out: dict[str, Any] = {'ok': True, 'symbol': text,
                           'kind': 'stock'}
    futu = futu_source.available(desk)
    out['futu'] = futu
    if futu:
        snap = _stock_piece(
            desk, text, 'profile',
            lambda: futu_source.snapshot(desk, text))
        out['profile'] = {'source': 'futu', 'items': snap.get('items') or [],
                          'name': snap.get('name'),
                          'stale': snap.get('stale')}
        capital = _stock_piece(
            desk, text, 'capital',
            lambda: futu_source.capital_flow(desk, text))
        out['capital'] = capital
    else:
        out['profile'] = _stock_piece(
            desk, text, 'profile', lambda: providers.fetch_profile(text))
        out['profile'].setdefault('source', 'akshare')
        out['profile_note'] = ('富途没连上 → 资料用 AkShare；'
                               '连上富途后会有资金流与实时 PE/PB')
    installed = providers.akshare_info()['installed']
    out['financials'] = (_stock_piece(
        desk, text, 'financials',
        lambda: providers.fetch_stock_financials(text))
        if installed else {'error': '没装 AkShare：pip install minibt[news]'})
    out['notices'] = (_stock_piece(
        desk, text, 'notices', lambda: providers.fetch_notices(text))
        if installed else {'error': '没装 AkShare'})
    return out


def financials(symbol: str, as_of: str = '', limit: int = 8
               ) -> dict[str, Any]:
    """财务摘要；`as_of` = **point-in-time**（只要那天已经披露的报告期 ✓）

    回测 / 复盘时最怕「用了当时还没公布的财报」：传 `as_of='2026-06-30'`
    → 只看披露日 <= 6/30 的期次，剔掉的期次写在 `pit.dropped` ✓
    """
    text = str(symbol or '').strip()
    if not text:
        return {'error': '需要 symbol'}
    payload = _stock_piece(
        None, text, 'financials',
        lambda: providers.fetch_stock_financials(text, limit=limit))
    if not str(as_of or '').strip():
        return payload
    try:
        payload = providers.attach_disclosure(payload)
    except Exception as error:                                # noqa: BLE001
        return {**payload, 'error': f'{type(error).__name__}: {error}'}
    return providers.apply_as_of(payload, as_of)


def stock_f10(symbol: str, extra: bool = False) -> dict[str, Any]:
    """股票 F10（独立后台补丁；不阻塞标的资讯首屏 ✓）

    ``extra=False`` = 第一批（股东 / 经营 / 同行 / 研报 / 分红 / 题材）；
    ``extra=True`` = 第二批（公司大事 / 龙虎榜 / 资金 / 智能点评）。
    """
    text = str(symbol or '').strip()
    if not text or not providers.is_stock(text):
        return {'symbol': text, 'groups': [], 'error': '不是股票'}
    if not providers.akshare_info()['installed']:
        return {'symbol': text, 'groups': [],
                'error': '没装 AkShare：pip install minibt[news]'}
    kind = 'f10_extra' if extra else 'f10'
    return _stock_piece(None, text, kind,
                        lambda: providers.fetch_stock_f10(
                            text, extra=extra))


# ---------------------------------------------------------------- 标的专属事件
def _providers_code(symbol: str) -> str:
    """`SH.600519` / `SZ.000001` / `600519` → **6 位股票代码**（拼东财链接用 ✓）"""
    text = str(symbol or '').strip()
    bare = text.split('.')[-1] if '.' in text else text
    digits = ''.join(ch for ch in bare if ch.isdigit())
    return digits[-6:] if len(digits) >= 6 else ''


def _symbol_event(symbol: str, *, kind: str, day: str, time_text: str,
                  title: str, source: str, source_id: str, url: str,
                  importance: Any = 0, category: str = '',
                  region: str = '', actual: Any = '', forecast: Any = '',
                  previous: Any = '', period: str = '') -> dict[str, Any]:
    """标的专属事件：兼容旧图表字段 + 统一 Event 字段 ✓"""
    text = str(title or '')[:40]
    stamp = f'{day} {time_text}'.strip()
    number = _sources.normalize_importance(importance)
    return {
        'id': _sources._event_hash(symbol, kind, day, time_text, text),
        'kind': kind,
        'title': str(title or ''),
        'summary': '',
        'published': stamp,
        'day': day,
        'time': time_text,
        'text': text,
        'symbol': symbol,
        'symbols': [symbol],
        'source': source,
        'source_id': source_id,
        'sources': [source] if source else [],
        'source_ids': [source_id] if source_id else [],
        'url': url,
        'country': str(region or ''),
        'region': str(region or ''),
        'market': '',
        'category': category or kind,
        'importance': number,
        'importance_level': _sources.importance_level(number),
        'actual': str(actual or ''), 'forecast': str(forecast or ''),
        'previous': str(previous or ''), 'period': str(period or ''),
        'end_time': '',
        'related': [],
        'received_at': int(time.time()),
        'payload': {},
    }


def symbol_events(symbol: str, desk=None,
                  all_events: bool = False) -> dict[str, Any]:
    """**只跟这个标的有关**的事件（图表圆点 / 标的资讯页用 ✓）

    用户 2026-11-08：宏观日历不再画在 K 线上 —— 只有：
    * 股票：**公告日期**（东财公告，缓存 30min）；
    * 期货：日历里**事件文本带品种名**（如「白银」）的条目。
    """
    text = str(symbol or '').strip()
    if not text:
        return {'ok': False, 'error': '需要 symbol', 'items': []}
    items: list[dict[str, Any]] = []
    if providers.is_stock(text):
        try:
            notices = symbol_info(text, desk).get('notices') or {}
        except Exception:                                    # noqa: BLE001
            notices = {}
        code = _providers_code(text)
        for row in (notices.get('items') or [])[:20]:
            row_symbol = str(row.get('symbol') or '').strip()
            if row_symbol and row_symbol not in (text, code,
                                                 text.split('.')[-1]):
                continue
            day = str(row.get('date') or '')[:10]
            title = str(row.get('title') or '').strip()
            if day and title:
                # ★ 2026-11-16：图上事件圆点要能**点开来源** → 带上 url / 来源名
                #   东财公告接口本身不给逐条链接，用「该股票的公告列表页」✓
                items.append(_symbol_event(
                    text, kind='notice', day=day, time_text='',
                    title=title, source='东方财富 · 公告',
                    source_id='eastmoney_notice',
                    url=(f'https://data.eastmoney.com/notices/stock/'
                         f'{code}.html' if code else ''),
                    importance=2, category='notice'))
    else:
        variety = providers.variety_of(text)
        names: set[str] = set()
        if variety:
            names.update({variety.upper(), variety.lower()})
            match = re.match(r'[A-Za-z]+', variety)
            if match:
                names.add(match.group(0).upper())
        tail = text.split('.')[-1] if '.' in text else text
        if tail:
            names.add(tail.upper())
            match = re.match(r'[A-Za-z]+', tail)
            if match:
                names.add(match.group(0).upper())
        try:
            snapshot = symbol_info(text, desk)
            contract = snapshot.get('contract') or {}
            first = (contract.get('items') or [{}])[0]
            name = str(first.get('variety') or '').strip()
            if name:
                names.add(name)
        except Exception:                                    # noqa: BLE001
            ...
        day_list = [(_dt.date.today()  # noqa: DTZ011
                     + _dt.timedelta(days=offset)).isoformat()
                    for offset in range(8)]
        for row in cache.load_calendar(day_list, limit=400):
            event = str(row.get('event') or '')
            if not event:
                continue
            low = event.lower()
            if not any(key and key.lower() in low for key in names):
                continue
            # ★ 默认只画中/高重要性；`chart_events_all` 打开后全画 ✓
            importance = int(row.get('importance') or 0)
            if not all_events and importance < 1:
                continue
            items.append(_symbol_event(
                text, kind='variety', day=str(row.get('day') or ''),
                time_text=str(row.get('time') or ''), title=event,
                source=str(row.get('source') or '财经日历（金十）'),
                source_id=str(row.get('source_id') or 'calendar'),
                url=(str(row.get('url') or '')
                     or 'https://rili.jin10.com/'),
                importance=importance,
                category=str(row.get('category') or 'macro'),
                region=str(row.get('region') or row.get('country') or ''),
                actual=str(row.get('actual') or ''),
                forecast=str(row.get('forecast') or ''),
                previous=str(row.get('previous') or ''),
                period=str(row.get('period') or '')))
    # ★ B4：已缓存的事件流（公告 / 财报 / 公司行动）也上图（不联网）✓
    existing = {(str(item.get('title') or ''), str(item.get('day') or ''))
                for item in items}
    try:
        for row in cache.load_news_kinds(
                ('announcement', 'earnings', 'corporate_action'),
                symbol=text, limit=30):
            day = str(row.get('published') or row.get('day') or '')[:10]
            title = str(row.get('title') or '').strip()
            if not (day and title):
                continue
            if (title, day) in existing:
                continue
            existing.add((title, day))
            kind = str(row.get('kind') or 'announcement')
            items.append(_symbol_event(
                text, kind=kind, day=day, time_text='', title=title,
                source=str(row.get('source') or ''),
                source_id=str(row.get('source_id') or kind),
                url=str(row.get('url') or ''),
                importance=(int(row.get('importance') or 0)
                            or (2 if kind in ('earnings',
                                              'corporate_action') else 1)),
                category=kind,
                region=str(row.get('region') or row.get('country') or ''),
                actual=str(row.get('actual') or ''),
                forecast=str(row.get('forecast') or ''),
                previous=str(row.get('previous') or ''),
                period=str(row.get('period') or '')))
    except Exception:                                            # noqa: BLE001
        ...
    items.sort(key=lambda row: (row.get('day') or '', row.get('time') or ''))
    return {'ok': True, 'symbol': text, 'count': len(items),
            'items': items[-20:]}


# ---------------------------------------------------------------- 标的资讯（v1.3.7-70）
def symbol_news(symbol: str, name: str = '', variety: str = '',
                kind: str = 'stock', limit: int = 20) -> dict[str, Any]:
    """单个标的的资讯：专属源 + 全市场关键词匹配（合并去重 ✓）"""
    key = _key('symbolnews', symbol)
    cached = cache.load_snapshot(key).get('payload') or []
    return {'ok': True, 'symbol': symbol, 'count': len(cached),
            'items': cached,
            'stale': not cache.snapshot_fresh(key, 'symbol'),
            'installed': providers.akshare_info()['installed']}


def refresh_symbol_news(symbol: str, name: str = '', variety: str = '',
                        kind: str = 'stock', limit: int = 20,
                        on_done: Callable[[dict[str, Any]], None] | None = None) -> bool:
    key = _key('symbolnews', symbol)

    def work() -> list[dict[str, Any]]:
        items = providers.fetch_symbol_news(symbol, name=name,
                                            variety=variety, kind=kind,
                                            limit=limit)
        cache.save_snapshot(key, items)
        return items

    def done(payload: dict[str, Any]) -> None:
        if on_done is not None:
            on_done({'ok': bool(payload.get('result')),
                     'items': payload.get('result') or [],
                     'error': payload.get('error') or ''})

    return _spawn(key, work, done)


# ---------------------------------------------------------------- 标的事件流 / 正文（B4）
def symbol_event_stream(symbol: str, limit: int = 80) -> dict[str, Any]:
    """标的公告 / 财报 / 公司行动事件流（缓存优先）✓"""
    text = str(symbol or '').strip()
    if not text:
        return {'ok': False, 'symbol': '', 'items': [], 'count': 0,
                'error': '需要 symbol', 'stale': True}
    rows = cache.load_news_kinds(
        ('announcement', 'earnings', 'corporate_action'), symbol=text,
        limit=max(1, min(int(limit or 80), 300)))
    items = [_enrich_event(dict(row), 'event') for row in rows]
    return {
        'ok': True, 'symbol': text, 'count': len(items),
        'items': items,
        'stale': not cache.fresh(_key('events', text), 'events'),
        'sources': _sources.status_items(),
        'installed': providers.akshare_info()['installed'],
    }


def refresh_symbol_event_stream(
        symbol: str, limit: int = 60,
        on_done: Callable[[dict[str, Any]], None] | None = None
        ) -> bool:
    """后台拉取标的事件流 → 写缓存 → 回调 ✓"""
    text = str(symbol or '').strip()
    if not text:
        return False
    key = _key('events', text)

    def work() -> dict[str, Any]:
        items, errors, active = _sources.fetch_symbol_events(
            text, limit=limit)
        if items:
            cache.save_news(items)
        cache.meta_set(key, '1')
        cache._maybe_prune()
        return {'items': items, 'errors': errors, 'sources': active}

    def done(payload: dict[str, Any]) -> None:
        if on_done is None:
            return
        result = (payload.get('result')
                  if isinstance(payload.get('result'), dict) else {})
        on_done({'ok': not payload.get('error'),
                 'items': result.get('items') or [],
                 'errors': result.get('errors') or [],
                 'error': payload.get('error') or ''})

    return _spawn(key, work, done)


def event_detail(event_id: str = '', url: str = '', *,
                 title: str = '', source: str = '',
                 refresh: bool = False,
                 limit: int | None = None) -> dict[str, Any]:
    """事件详情 / 正文：命中缓存直接返回，否则按需抓取并截断缓存 ✓"""
    key = str(event_id or url or '').strip()
    if not key:
        return {'ok': False, 'error': '需要事件 id 或链接', 'content': ''}
    row = cache.get_news(event_id) if event_id else {}
    if row:
        title = title or str(row.get('title') or '')
        source = source or str(row.get('source') or '')
        url = url or str(row.get('url') or '')
    cap = int(limit or cache.CONTENT_MAX_CHARS)
    cached = cache.load_content(key)
    if cached and cached.get('fresh') and not refresh:
        return {'ok': True, 'key': key, 'cached': True, 'stale': False,
                'url': cached.get('url') or url,
                'title': cached.get('title') or title,
                'source': cached.get('source') or source,
                'content': cached.get('content') or '',
                'length': int(cached.get('length') or 0),
                'truncated': bool(cached.get('truncated')),
                'fetched': float(cached.get('fetched') or 0)}
    if not str(url or '').strip():
        if cached:
            return {'ok': True, 'key': key, 'cached': True, 'stale': True,
                    'url': cached.get('url') or '',
                    'title': cached.get('title') or title,
                    'source': cached.get('source') or source,
                    'content': cached.get('content') or '',
                    'length': int(cached.get('length') or 0),
                    'truncated': bool(cached.get('truncated')),
                    'fetched': float(cached.get('fetched') or 0),
                    'warning': '缓存已过期且没有原文链接'}
        return {'ok': False, 'key': key, 'cached': False,
                'error': '这条事件没有原文链接', 'content': ''}
    try:
        article = providers.fetch_article(url, limit=cap)
    except Exception as error:                                # noqa: BLE001
        if cached:
            return {'ok': True, 'key': key, 'cached': True, 'stale': True,
                    'url': url,
                    'title': cached.get('title') or title,
                    'source': cached.get('source') or source,
                    'content': cached.get('content') or '',
                    'length': int(cached.get('length') or 0),
                    'truncated': bool(cached.get('truncated')),
                    'fetched': float(cached.get('fetched') or 0),
                    'error': f'{type(error).__name__}: {error}'}
        return {'ok': False, 'key': key, 'cached': False,
                'error': f'{type(error).__name__}: {error}',
                'content': ''}
    saved = cache.save_content(
        key, url=url, title=title or article.get('title') or '',
        content=article.get('content') or '', source=source, limit=cap)
    return {'ok': True, 'key': key, 'cached': False, 'stale': False,
            'url': url, 'title': title or saved.get('title') or '',
            'source': source, 'content': saved.get('content') or '',
            'length': int(saved.get('length') or 0),
            'truncated': bool(saved.get('truncated')
                              or article.get('truncated')),
            'fetched': float(saved.get('fetched') or 0)}
