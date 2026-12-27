"""资讯缓存（SQLite，`~/.minibt/data/info.db`）。

**只存标题 + 时间 + 来源 + 链接 + 短摘要**，
不落正文（体积小、无版权风险），可以离线看列表 / 搜索。
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sqlite3
import threading
import time
from typing import Any

#: 缓存库路径（测试可改 / `MINIBT_DESK_INFO_DB` 覆盖 ✓）
DB_FILE = os.environ.get(
    'MINIBT_DESK_INFO_DB',
    os.path.join(os.path.expanduser('~'), '.minibt', 'data', 'info.db'))

#: 缓存 TTL（秒）
TTL = {
    'flash': 60,          # 快讯：1 分钟
    'market': 600,        # 要闻：10 分钟
    'symbol': 900,        # 个股新闻：15 分钟
    'futures': 900,       # 期货新闻：15 分钟
    'overseas': 600,      # 海外新闻（英文）：10 分钟 ✓
    'calendar': 6 * 3600,  # 财经日历：6 小时
    'macro': 12 * 3600,    # 宏观：12 小时（月度 / 季度数据 ✓）
    'contract': 12 * 3600,  # 合约规则（保证金 / 涨跌停）：12 小时
    'inventory': 6 * 3600,  # 库存：6 小时
    'basis': 3600,          # 基差：1 小时（每天变 ✓）
    'profile': 12 * 3600,   # 个股资料：12 小时
    'capital': 300,         # 资金流：5 分钟
    'financials': 24 * 3600,  # 财务摘要：1 天（东财接口要拉十几页、30s+ ✗）
    'notices': 1800,        # 公告：30 分钟（按天翻页，较慢 ✓）
    'f10': 6 * 3600,         # F10 第一批：6 小时（股东 / 同行 / 研报较慢 ✓）
    'f10_extra': 6 * 3600,   # F10 第二批：公司大事 / 龙虎榜 / 资金 / 点评 ✓
    'events': 900,           # 标的事件流（公告 / 财报 / 公司行动）：15 分钟
}

#: 重要事件 / 财报长期保留（普通快讯仍按
#: `retention_days` 滚动，默认 30~90 天）✓
LONG_KINDS = ('announcement', 'earnings', 'corporate_action', 'filing')
LONG_RETENTION_DAYS = 365

#: 正文缓存（按需抓取，有界：每条截断 + 总条数上限）✓
CONTENT_TTL = 6 * 3600
CONTENT_MAX_CHARS = 4000
CONTENT_MAX_ROWS = 500

#: 本机资讯历史保留天数（30–90 天；默认 60；可在设置里改 ✓）
RETENTION_DAYS = 60
RETENTION_MIN_DAYS = 30
RETENTION_MAX_DAYS = 90
_PRUNE_INTERVAL = 6 * 3600
_PRUNE_LOCK = threading.Lock()
_PRUNE_AT: dict[str, float] = {}

_LOCK = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS news (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    symbol TEXT DEFAULT '',
    title TEXT, summary TEXT, source TEXT, url TEXT,
    published TEXT, fetched REAL,
    source_id TEXT DEFAULT '', source_ids TEXT DEFAULT '[]',
    sources TEXT DEFAULT '[]', importance INTEGER DEFAULT 0,
    importance_level TEXT DEFAULT '', category TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS news_kind ON news (kind, symbol, published);
CREATE TABLE IF NOT EXISTS calendar (
    id TEXT PRIMARY KEY,
    day TEXT NOT NULL, time TEXT, region TEXT, event TEXT,
    actual TEXT, forecast TEXT, previous TEXT,
    importance INTEGER DEFAULT 0, fetched REAL,
    source TEXT DEFAULT '', source_id TEXT DEFAULT '',
    source_ids TEXT DEFAULT '[]', sources TEXT DEFAULT '[]',
    category TEXT DEFAULT '', market TEXT DEFAULT '',
    url TEXT DEFAULT '', importance_level TEXT DEFAULT '',
    period TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS calendar_day ON calendar (day, time);
-- 全文搜索（FTS5 trigram：中文也能按字串搜；不支持时自动退回 LIKE ✓）
CREATE VIRTUAL TABLE IF NOT EXISTS news_fts USING fts5(
    title, summary, content='news', content_rowid='rowid',
    tokenize='trigram'
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY, value TEXT, fetched REAL
);
-- 宏观 / 合约规则 / 库存 / 基差这类「整块快照」：JSON 存一行 + TTL ✓
CREATE TABLE IF NOT EXISTS snapshots (
    key TEXT PRIMARY KEY, payload TEXT, fetched REAL
);
-- 事件正文缓存（按需抓取 + 截断；有界：总条数上限 ✓）
CREATE TABLE IF NOT EXISTS event_content (
    key TEXT PRIMARY KEY,
    url TEXT DEFAULT '', title TEXT DEFAULT '',
    content TEXT DEFAULT '', source TEXT DEFAULT '',
    fetched REAL, length INTEGER DEFAULT 0,
    truncated INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS event_content_fetched
    ON event_content (fetched);
"""


#: 旧版数据库补列（CREATE TABLE IF NOT EXISTS 不会加新列 ✓）
_EXTRA_COLUMNS: dict[str, dict[str, str]] = {
    'news': {
        'source_id': "TEXT DEFAULT ''",
        'source_ids': "TEXT DEFAULT '[]'",
        'sources': "TEXT DEFAULT '[]'",
        'importance': 'INTEGER DEFAULT 0',
        'importance_level': "TEXT DEFAULT ''",
        'category': "TEXT DEFAULT ''",
    },
    'calendar': {
        'source': "TEXT DEFAULT ''",
        'source_id': "TEXT DEFAULT ''",
        'source_ids': "TEXT DEFAULT '[]'",
        'sources': "TEXT DEFAULT '[]'",
        'category': "TEXT DEFAULT ''",
        'market': "TEXT DEFAULT ''",
        'url': "TEXT DEFAULT ''",
        'importance_level': "TEXT DEFAULT ''",
        'period': "TEXT DEFAULT ''",
    },
}


def _ensure_columns(conn: sqlite3.Connection) -> None:
    for table, columns in _EXTRA_COLUMNS.items():
        try:
            existing = {row[1] for row in
                        conn.execute(f'PRAGMA table_info({table})')}
        except Exception:                            # noqa: BLE001, S112
            continue
        for name, decl in columns.items():
            if name in existing:
                continue
            try:
                conn.execute(f'ALTER TABLE {table} ADD COLUMN {name} {decl}')
            except Exception:                                # noqa: BLE001
                ...
    conn.commit()


def _connect() -> sqlite3.Connection:
    folder = os.path.dirname(DB_FILE)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(DB_FILE, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _ensure_columns(conn)
    return conn


def _json_list(value: Any) -> str:
    if isinstance(value, (list, tuple, set)):
        return json.dumps(list(value), ensure_ascii=False)
    if value is None or value == '':
        return '[]'
    if isinstance(value, str):
        return value
    return json.dumps([value], ensure_ascii=False)


def _decode_row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    for key in ('sources', 'source_ids'):
        if key not in item:
            continue
        raw = item.get(key)
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except Exception:                                # noqa: BLE001
                parsed = [part.strip() for part in raw.split(',') if part.strip()]
            item[key] = parsed if isinstance(parsed, list) else []
        elif raw is None:
            item[key] = []
    return item


# ---------------------------------------------------------------- 新闻
def _fts_ok(conn) -> bool:
    try:
        conn.execute("SELECT count(*) FROM news_fts")
        return True
    except Exception:                                        # noqa: BLE001
        return False


def save_news(items: list[dict[str, Any]]) -> int:
    """写入 / 覆盖（`id` 天然去重 ✓），返回写入条数"""
    rows = [item for item in (items or []) if item.get('id')]
    if not rows:
        return 0
    now = time.time()
    with _LOCK:
        conn = _connect()
        try:
            conn.executemany(
                'INSERT OR REPLACE INTO news '
                '(id, kind, symbol, title, summary, source, url, published,'
                ' fetched, source_id, source_ids, sources, importance,'
                ' importance_level, category) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                [(item['id'], item.get('kind') or 'flash',
                  item.get('symbol') or '', item.get('title') or '',
                  item.get('summary') or '', item.get('source') or '',
                  item.get('url') or '', item.get('published') or '',
                  now, item.get('source_id') or '',
                  _json_list(item.get('source_ids')),
                  _json_list(item.get('sources')),
                  int(item.get('importance') or 0),
                  item.get('importance_level') or '',
                  item.get('category') or '') for item in rows])
            if _fts_ok(conn):
                try:
                    conn.execute("INSERT INTO news_fts (news_fts) "
                                 "VALUES ('rebuild')")
                except Exception:                            # noqa: BLE001
                    ...
            conn.commit()
        finally:
            conn.close()
    return len(rows)


def load_news(kind: str = '', symbol: str = '', limit: int = 40,
              query: str = '') -> list[dict[str, Any]]:
    """读缓存（最新在前）；`query` 走 LIKE（P2 换 FTS5 ✓）"""
    where = []
    args: list[Any] = []
    if kind:
        where.append('kind = ?')
        args.append(str(kind))
    if symbol:
        where.append('symbol = ?')
        args.append(str(symbol))
    if query:
        where.append('(title LIKE ? OR summary LIKE ?)')
        args.extend([f'%{query}%', f'%{query}%'])
    sql = 'SELECT * FROM news'
    if where:
        sql += ' WHERE ' + ' AND '.join(where)
    sql += ' ORDER BY published DESC, fetched DESC LIMIT ?'
    args.append(max(1, min(int(limit or 40), 500)))
    with _LOCK:
        conn = _connect()
        try:
            rows = [_decode_row(row)
                    for row in conn.execute(sql, args).fetchall()]
        finally:
            conn.close()
    return rows


def get_news(item_id: str) -> dict[str, Any]:
    """按 id 取一条资讯 / 事件（正文详情补标题 / 来源用）✓"""
    key = str(item_id or '').strip()
    if not key:
        return {}
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute('SELECT * FROM news WHERE id = ?',
                               (key,)).fetchone()
        finally:
            conn.close()
    return _decode_row(row) if row else {}


def load_news_kinds(kinds: Any, *, symbol: str = '',
                    limit: int = 200) -> list[dict[str, Any]]:
    """按多种 kind 读事件（公告 / 财报 / 公司行动事件流）✓"""
    kind_list = [str(item) for item in (kinds or []) if str(item)]
    where = []
    args: list[Any] = []
    if kind_list:
        marks = ','.join('?' for _ in kind_list)
        where.append(f'kind IN ({marks})')
        args.extend(kind_list)
    if symbol:
        where.append('symbol = ?')
        args.append(str(symbol))
    sql = 'SELECT * FROM news'
    if where:
        sql += ' WHERE ' + ' AND '.join(where)
    sql += ' ORDER BY published DESC, fetched DESC LIMIT ?'
    args.append(max(1, min(int(limit or 200), 1000)))
    with _LOCK:
        conn = _connect()
        try:
            rows = [_decode_row(row)
                    for row in conn.execute(sql, args).fetchall()]
        finally:
            conn.close()
    return rows


def search_news(query: str, limit: int = 40) -> list[dict[str, Any]]:
    """全文搜索：**FTS5 trigram 优先**，不支持时退回 LIKE（结果一致 ✓）"""
    text = str(query or '').strip()
    if not text:
        return []
    size = max(1, min(int(limit or 40), 500))
    # ★ trigram 索引至少要 3 个字；两个字的词（「降准」）直接走 LIKE ✓
    if len(text) < 3:
        return load_news(limit=size, query=text)
    with _LOCK:
        conn = _connect()
        try:
            if _fts_ok(conn):
                try:
                    rows = conn.execute(
                        'SELECT n.* FROM news_fts f '
                        'JOIN news n ON n.rowid = f.rowid '
                        'WHERE news_fts MATCH ? '
                        'ORDER BY n.published DESC LIMIT ?',
                        (f'"{text}"', size)).fetchall()
                    return [_decode_row(row) for row in rows]
                except Exception:                        # noqa: BLE001
                    ...
        finally:
            conn.close()
    return load_news(limit=size, query=text)


# ---------------------------------------------------------------- 日历
def save_calendar(items: list[dict[str, Any]]) -> int:
    rows = [item for item in (items or []) if item.get('id')]
    if not rows:
        return 0
    now = time.time()
    with _LOCK:
        conn = _connect()
        try:
            conn.executemany(
                'INSERT OR REPLACE INTO calendar '
                '(id, day, time, region, event, actual, forecast, previous,'
                ' importance, fetched, source, source_id, source_ids,'
                ' sources, category, market, url, importance_level,'
                ' period) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                [(item['id'], item.get('day') or '', item.get('time') or '',
                  item.get('region') or '', item.get('event') or '',
                  item.get('actual') or '', item.get('forecast') or '',
                  item.get('previous') or '',
                  int(item.get('importance') or 0), now,
                  item.get('source') or '', item.get('source_id') or '',
                  _json_list(item.get('source_ids')),
                  _json_list(item.get('sources')),
                  item.get('category') or '', item.get('market') or '',
                  item.get('url') or '',
                  item.get('importance_level') or '',
                  item.get('period') or '') for item in rows])
            conn.commit()
        finally:
            conn.close()
    return len(rows)


def load_calendar(days: list[str] | None = None,
                  limit: int = 200) -> list[dict[str, Any]]:
    sql = 'SELECT * FROM calendar'
    args: list[Any] = []
    if days:
        marks = ','.join('?' for _ in days)
        sql += f' WHERE day IN ({marks})'
        args.extend(days)
    sql += ' ORDER BY day ASC, time ASC LIMIT ?'
    args.append(max(1, min(int(limit or 200), 1000)))
    with _LOCK:
        conn = _connect()
        try:
            return [_decode_row(row)
                    for row in conn.execute(sql, args).fetchall()]
        finally:
            conn.close()


# ---------------------------------------------------------------- 快照
def save_content(key: str, *, url: str = '', title: str = '',
                 content: str = '', source: str = '',
                 limit: int = CONTENT_MAX_CHARS,
                 max_rows: int = CONTENT_MAX_ROWS) -> dict[str, Any]:
    """写入事件正文（截断 + 总条数上限，保证缓存有界）✓"""
    text = str(content or '')
    cap = max(100, int(limit or CONTENT_MAX_CHARS))
    clipped = text[:cap]
    item_key = str(key or url or title or '').strip()
    if not item_key:
        raise ValueError('save_content 需要 key / url 之一')
    now = time.time()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                'INSERT OR REPLACE INTO event_content '
                '(key, url, title, content, source, fetched, length, '
                'truncated) VALUES (?,?,?,?,?,?,?,?)',
                (item_key, str(url or ''), str(title or '')[:200],
                 clipped, str(source or '')[:80], now, len(text),
                 1 if len(text) > cap else 0))
            keep = max(1, int(max_rows or CONTENT_MAX_ROWS))
            conn.execute(
                'DELETE FROM event_content WHERE key NOT IN '
                '(SELECT key FROM event_content ORDER BY fetched DESC '
                'LIMIT ?)', (keep,))
            conn.commit()
        finally:
            conn.close()
    return {'key': item_key, 'url': str(url or ''),
            'title': str(title or '')[:200], 'content': clipped,
            'source': str(source or '')[:80], 'fetched': now,
            'length': len(text), 'truncated': len(text) > cap}


def load_content(key: str, *,
                 max_age: float | None = None) -> dict[str, Any]:
    """读取事件正文缓存；`fresh / stale` 根据 TTL 标出 ✓"""
    item_key = str(key or '').strip()
    if not item_key:
        return {}
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                'SELECT * FROM event_content WHERE key = ?',
                (item_key,)).fetchone()
        finally:
            conn.close()
    if not row:
        return {}
    item = dict(row)
    age = time.time() - float(item.get('fetched') or 0)
    ttl = float(max_age if max_age is not None else CONTENT_TTL)
    item['fresh'] = age < ttl
    item['stale'] = not item['fresh']
    item['truncated'] = bool(item.get('truncated'))
    return item


def save_snapshot(key: str, payload: Any) -> None:
    """宏观 / 合约规则 / 库存 / 基差的整块快照（JSON ✓）"""
    import json as _json
    with _LOCK:
        conn = _connect()
        try:
            conn.execute('INSERT OR REPLACE INTO snapshots '
                         '(key, payload, fetched) VALUES (?,?,?)',
                         (str(key), _json.dumps(payload, ensure_ascii=False),
                          time.time()))
            conn.commit()
        finally:
            conn.close()


def load_snapshot(key: str) -> dict[str, Any]:
    """读快照 → `{'payload': ..., 'fetched': ts}`；没有就空字典 ✓"""
    import json as _json
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute('SELECT * FROM snapshots WHERE key = ?',
                               (str(key),)).fetchone()
        finally:
            conn.close()
    if not row:
        return {}
    try:
        payload = _json.loads(row['payload'] or 'null')
    except Exception:                                         # noqa: BLE001
        payload = None
    return {'payload': payload, 'fetched': float(row['fetched'] or 0)}


def snapshot_fresh(key: str, kind: str) -> bool:
    row = load_snapshot(key)
    if not row:
        return False
    return (time.time() - float(row.get('fetched') or 0)) < float(
        TTL.get(kind, 3600))


# ---------------------------------------------------------------- meta / TTL
def meta_set(key: str, value: str = '') -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute('INSERT OR REPLACE INTO meta (key, value, fetched)'
                         ' VALUES (?,?,?)', (str(key), str(value), time.time()))
            conn.commit()
        finally:
            conn.close()


def meta_get(key: str) -> dict[str, Any]:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute('SELECT * FROM meta WHERE key = ?',
                               (str(key),)).fetchone()
        finally:
            conn.close()
    return dict(row) if row else {}


def fresh(key: str, kind: str) -> bool:
    """缓存还新鲜吗（`key` 由 service 拼好 ✓）"""
    row = meta_get(key)
    if not row:
        return False
    ttl = float(TTL.get(kind, 600))
    return (time.time() - float(row.get('fetched') or 0)) < ttl


def retention_days(days: int | None = None) -> int:
    """历史保留天数（30~90；优先传参，其次设置 info_history_days）✓"""
    if days is not None:
        try:
            value = int(days)
        except (TypeError, ValueError):
            value = RETENTION_DAYS
    else:
        value = RETENTION_DAYS
        try:
            from .. import user_prefs as _prefs
            raw = _prefs.settings().get('info_history_days')
            if raw not in (None, ''):
                value = int(raw)
        except Exception:                                        # noqa: BLE001
            value = RETENTION_DAYS
    return max(RETENTION_MIN_DAYS, min(RETENTION_MAX_DAYS, value))


def prune(days: int | None = None) -> dict[str, Any]:
    """删除超过保留期的讯息 / 日历 / 快照；重要事件 / 财报长期保留 ✓"""
    keep = retention_days(days)
    long_keep = max(int(keep), LONG_RETENTION_DAYS)
    today = _dt.date.today()  # noqa: DTZ011
    cutoff = (today - _dt.timedelta(days=keep)).isoformat()
    long_cutoff = (today - _dt.timedelta(days=long_keep)).isoformat()
    cutoff_ts = time.time() - keep * 86400
    long_ts = time.time() - long_keep * 86400
    marks = ','.join('?' for _ in LONG_KINDS)
    important = (f"(kind IN ({marks}) OR category IN ({marks}) "
                 f"OR importance >= 2)")
    long_args = list(LONG_KINDS) + list(LONG_KINDS)
    with _LOCK:
        conn = _connect()
        try:
            news_deleted = conn.execute(
                f"DELETE FROM news WHERE ({important} AND ("
                "(published IS NOT NULL AND published != '' "
                "AND substr(published, 1, 10) < ?) OR "
                "((published IS NULL OR published = '') AND fetched < ?))) "
                f"OR (NOT {important} AND ("
                "(published IS NOT NULL AND published != '' "
                "AND substr(published, 1, 10) < ?) OR "
                "((published IS NULL OR published = '') AND fetched < ?)))",
                (*long_args, long_cutoff, long_ts,
                 *long_args, cutoff, cutoff_ts)).rowcount
            cal_deleted = conn.execute(
                "DELETE FROM calendar WHERE day != '' AND day < ?",
                (cutoff,)).rowcount
            snap_deleted = conn.execute(
                'DELETE FROM snapshots WHERE fetched < ?',
                (cutoff_ts,)).rowcount
            content_deleted = conn.execute(
                'DELETE FROM event_content WHERE fetched < ?',
                (time.time() - 7 * 86400,)).rowcount
            if news_deleted and _fts_ok(conn):
                try:
                    conn.execute("INSERT INTO news_fts (news_fts) "
                                 "VALUES ('rebuild')")
                except Exception:                            # noqa: BLE001
                    ...
            conn.commit()
        finally:
            conn.close()
    return {'ok': True, 'days': keep, 'long_days': long_keep,
            'cutoff': cutoff,
            'news': int(news_deleted or 0),
            'calendar': int(cal_deleted or 0),
            'snapshots': int(snap_deleted or 0),
            'contents': int(content_deleted or 0)}


def _maybe_prune() -> None:
    """后台会自动调，最多每 6 小时一次（不阻塞正常写入 ✓）"""
    key = str(DB_FILE)
    now = time.time()
    with _PRUNE_LOCK:
        last = float(_PRUNE_AT.get(key, 0.0))
        if now - last < _PRUNE_INTERVAL:
            return
        _PRUNE_AT[key] = now
    try:
        prune()
    except Exception:                                            # noqa: BLE001
        ...


def stats() -> dict[str, Any]:
    """缓存统计（设置页「数据源体检」用 ✓）"""
    with _LOCK:
        conn = _connect()
        try:
            news = conn.execute('SELECT COUNT(*) AS n FROM news').fetchone()
            cal = conn.execute('SELECT COUNT(*) AS n FROM calendar').fetchone()
            last = conn.execute(
                'SELECT MAX(fetched) AS t FROM news').fetchone()
            oldest_news = conn.execute(
                "SELECT MIN(substr(published, 1, 10)) AS d FROM news "
                "WHERE published IS NOT NULL AND published != ''").fetchone()
            oldest_cal = conn.execute(
                "SELECT MIN(day) AS d FROM calendar "
                "WHERE day IS NOT NULL AND day != ''").fetchone()
            contents = conn.execute(
                'SELECT COUNT(*) AS n FROM event_content').fetchone()
        finally:
            conn.close()
    return {'file': DB_FILE, 'news': int(news['n'] if news else 0),
            'calendar': int(cal['n'] if cal else 0),
            'contents': int(contents['n'] if contents else 0),
            'last_fetch': float(last['t'] or 0) if last else 0.0,
            'retention_days': retention_days(),
            'oldest_news': str(oldest_news['d'] or '') if oldest_news else '',
            'oldest_calendar': str(oldest_cal['d'] or '') if oldest_cal else ''}


def clear() -> dict[str, Any]:
    """清空缓存（不动配置 ✓）"""
    with _LOCK:
        conn = _connect()
        try:
            conn.execute('DELETE FROM news')
            conn.execute('DELETE FROM calendar')
            conn.execute('DELETE FROM meta')
            conn.execute('DELETE FROM snapshots')
            conn.execute('DELETE FROM event_content')
            conn.commit()
        finally:
            conn.close()
    return stats()
