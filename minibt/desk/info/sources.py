"""资讯数据源注册表（9.7 N1）。

统一事件模型 + 可单独启停的数据源 + 跨源去重 + 来源健康度。

内置来源（AkShare 子源，均免费）：

| 来源 id | 标签 | 类型 | AkShare 接口 |
| --- | --- | --- | --- |
| `sina` | 新浪财经 | 快讯 | `stock_info_global_sina` |
| `cls` | 财联社 | 快讯 | `stock_info_global_cls` |
| `ths` | 同花顺 | 快讯 | `stock_info_global_ths` |
| `futu` | 富途 | 快讯 | `stock_info_global_futu` |
| `ws` | 华尔街见闻 | 日历 | `macro_calendar_ws` |
| `baidu` | 百度股市通 | 日历 | `news_economic_baidu` |
| `yahoo_news` | Yahoo Finance | 快讯（海外，英文）| RSS headline（免费，默认关闭）|
| `finnhub` | Finnhub | 快讯 / 日历 | REST API（需 `api_key`，默认关闭）|

配置保存在 `user_prefs` 的 `info_sources` 设置项（`{name: {enabled,
api_key}}`）；对外状态永远只返回脱敏后的 key 提示，不把原始 key 写进
日志 / 补丁。
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

SETTING_KEY = 'info_sources'

_SOURCES: dict[str, Any] = {}
_SOURCES_LOCK = threading.RLock()
_HEALTH: dict[str, dict[str, Any]] = {}
_HEALTH_LOCK = threading.Lock()


# ---------------------------------------------------------------- 归一化辅助
def _clean(value: Any, limit: int = 400) -> str:
    text = str(value if value is not None else '').strip()
    if text.lower() in ('nan', 'none', 'nat'):
        return ''
    return text[:limit]


def _stamp(value: Any) -> str:
    text = _clean(value, 40)
    if not text:
        return ''
    text = text.replace('/', '-').replace('T', ' ')
    if len(text) == 16 and text[4] == '-':
        return text
    if len(text) == 10:
        return text + ' 00:00'
    return text[:16]


def _event_hash(*parts: Any) -> str:
    raw = '|'.join(_clean(item, 200) for item in parts)
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:16]


def title_key(text: str) -> str:
    """标题归一化：去前缀标签 / 空格 / 标点 → 跨源同一事件合并 ✓"""
    import re as _re
    raw = str(text or '')
    raw = _re.sub(r'[【\[][^】\]]{0,12}[】\]]', '', raw)
    for token in ('【', '】', '[', ']', '（', '）', '(', ')', '：', ':',
                  '，', ',', '。', '.', '！', '!', '？', '?', '、', ' ',
                  '\u3000', '\n'):
        raw = raw.replace(token, '')
    return raw[:40]


def normalize_importance(value: Any) -> int:
    """重要度 → 0~3（兼容 low/medium/high 与中英文数字）✓"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        try:
            return max(0, min(3, int(value)))
        except (TypeError, ValueError):
            return 0
    text = _clean(value, 16).lower()
    if text in ('high', '高', '重要'):
        return 3
    if text in ('medium', 'mid', '中', '中等'):
        return 2
    if text in ('low', '低', '一般'):
        return 1
    try:
        return max(0, min(3, int(float(text))))
    except (TypeError, ValueError):
        return 0


def importance_level(value: Any) -> str:
    number = normalize_importance(value)
    if number >= 3:
        return 'high'
    if number >= 2:
        return 'medium'
    return 'low'


def _source_list(item: dict[str, Any], key: str) -> list[str]:
    values = item.get(key)
    out: list[str] = []
    if isinstance(values, (list, tuple, set)):
        for value in values:
            text = _clean(value, 60)
            if text and text not in out:
                out.append(text)
    return out


def _add_unique(target: list[str], values: list[str]) -> list[str]:
    for value in values:
        text = _clean(value, 60)
        if text and text not in target:
            target.append(text)
    return target


def make_news_event(*, kind: str = 'flash', symbol: str = '',
                    title: Any = '', summary: Any = '',
                    source: str = '', source_id: str = '',
                    url: Any = '', published: Any = '',
                    importance: Any = 0, category: str = 'news',
                    entry_id: str = '') -> dict[str, Any]:
    text = _clean(title, 120)
    brief = _clean(summary, 300)
    if not text:
        text = brief[:60]
    stamp = _stamp(published)
    event_id = _clean(entry_id, 40) or _event_hash(
        kind, symbol, text, stamp)
    number = normalize_importance(importance)
    return {
        'id': event_id,
        'kind': kind,
        'symbol': symbol,
        'symbols': [symbol] if symbol else [],
        'title': text,
        'summary': brief,
        'source': _clean(source, 40),
        'source_id': _clean(source_id, 40),
        'sources': [source] if _clean(source, 40) else [],
        'source_ids': [source_id] if _clean(source_id, 40) else [],
        'url': _clean(url, 400),
        'published': stamp,
        'time': stamp,
        'end_time': '',
        'country': '',
        'region': '',
        'market': '',
        'category': category,
        'importance': number,
        'importance_level': importance_level(number),
        'actual': '',
        'forecast': '',
        'previous': '',
        'period': '',
        'related': [],
        'received_at': int(time.time()),
        'payload': {},
    }


def make_event(*, kind: str = 'announcement', symbol: str = '',
               title: Any = '', summary: Any = '',
               source: str = '', source_id: str = '',
               url: Any = '', published: Any = '',
               day: str = '', time_text: str = '',
               importance: Any = 0, category: str = '',
               period: str = '', payload: dict[str, Any] | None = None,
               related: list[Any] | None = None,
               entry_id: str = '') -> dict[str, Any]:
    """标的披露类事件（公告 / 财报 / 公司行动）→ 统一 Event 字段 ✓"""
    event = make_news_event(
        kind=kind or 'announcement', symbol=symbol, title=title,
        summary=summary, source=source, source_id=source_id, url=url,
        published=published, importance=importance,
        category=category or kind or 'announcement', entry_id=entry_id)
    if day:
        event['day'] = _clean(day, 20)
        event['time'] = _clean(time_text, 12) or '--:--'
    if period:
        event['period'] = _clean(period, 32)
    if related:
        event['related'] = [str(item) for item in related
                            if _clean(item, 80)]
    if isinstance(payload, dict) and payload:
        event['payload'] = dict(payload)
    return event


def make_calendar_event(*, day: str = '', time_text: str = '--:--',
                        region: Any = '', title: Any = '',
                        actual: Any = '', forecast: Any = '',
                        previous: Any = '', importance: Any = 0,
                        source: str = '', source_id: str = '',
                        url: Any = '', category: str = 'macro',
                        market: str = '', period: str = '',
                        entry_id: str = '') -> dict[str, Any]:
    name = _clean(title, 120)
    area = _clean(region, 16)
    stamp = f'{day} {time_text}'.strip()
    event_id = _clean(entry_id, 40) or _event_hash(
        day, time_text, area, name)
    number = normalize_importance(importance)
    return {
        'id': event_id,
        'kind': 'calendar',
        'day': day,
        'time': time_text or '--:--',
        'title': name,
        'event': name,
        'summary': '',
        'region': area,
        'country': area,
        'market': market,
        'category': category,
        'importance': number,
        'importance_level': importance_level(number),
        'actual': _clean(actual, 24),
        'forecast': _clean(forecast, 24),
        'previous': _clean(previous, 24),
        'period': period,
        'source': _clean(source, 40),
        'source_id': _clean(source_id, 40),
        'sources': [source] if _clean(source, 40) else [],
        'source_ids': [source_id] if _clean(source_id, 40) else [],
        'url': _clean(url, 400),
        'published': stamp,
        'end_time': '',
        'symbols': [],
        'related': [],
        'received_at': int(time.time()),
        'payload': {},
    }


def _merge_event_into(kept: dict[str, Any], other: dict[str, Any]) -> None:
    for field in ('summary', 'url', 'published', 'forecast', 'actual',
                  'previous', 'region', 'period', 'category', 'market',
                  'source', 'source_id'):
        if not kept.get(field) and other.get(field):
            kept[field] = other[field]
    for field, key in (('title', 'title'), ('event', 'event')):
        if not kept.get(field) and other.get(key):
            kept[field] = other[key]
    if kept.get('kind') == 'calendar':
        kept.setdefault('title', kept.get('event') or '')
        kept.setdefault('event', kept.get('title') or '')
    number = max(normalize_importance(kept.get('importance')),
                 normalize_importance(other.get('importance')))
    kept['importance'] = number
    kept['importance_level'] = importance_level(number)
    kept['sources'] = _add_unique(
        _source_list(kept, 'sources'), _source_list(other, 'sources'))
    kept['source_ids'] = _add_unique(
        _source_list(kept, 'source_ids'),
        _source_list(other, 'source_ids'))
    for field in ('symbols', 'related'):
        merged = _add_unique(_source_list(kept, field),
                             _source_list(other, field))
        if merged or field in kept:
            kept[field] = merged


def _gram_set(text: str) -> set[str]:
    key = title_key(str(text or ''))
    if len(key) < 3:
        return set()
    return {key[index:index + 3] for index in range(len(key) - 2)}


def news_similarity(left: Any, right: Any) -> float:
    """标题 3-gram Jaccard 相似度（0~1；跨源快讯相似去重用）✓"""
    a = _gram_set(str(left or ''))
    b = _gram_set(str(right or ''))
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def dedupe_events(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """跨源去重：标题归一 + 3-gram 相似 + 来源列表合并 ✓"""
    seen: dict[tuple[str, ...], dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    similar: dict[str, list[dict[str, Any]]] = {}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get('kind') or '')
        title = (item.get('title') or item.get('event')
                 or item.get('summary') or '')
        key_title = title_key(str(title))
        if not key_title:
            continue
        if kind == 'calendar':
            key = (kind, str(item.get('day') or ''),
                   str(item.get('time') or '')[:5], key_title)
        elif kind in ('announcement', 'earnings', 'corporate_action',
                      'filing', 'notice'):
            day_text = str(item.get('day')
                           or item.get('published') or '')[:10]
            key = (kind, day_text, key_title)
        else:
            key = (kind, key_title)
        if key in seen:
            _merge_event_into(seen[key], item)
            continue
        matched: dict[str, Any] | None = None
        if kind in ('flash', 'news', 'market', 'symbol'):
            normalized = title_key(str(title))
            day_text = str(item.get('published')
                           or item.get('time') or '')[:10]
            if len(normalized) >= 10:
                for kept in similar.get(kind, []):
                    kept_title = str(kept.get('title')
                                     or kept.get('event') or '')
                    kept_day = str(kept.get('published')
                                   or kept.get('time') or '')[:10]
                    if day_text and kept_day and day_text != kept_day:
                        continue
                    if news_similarity(title, kept_title) >= 0.55:
                        matched = kept
                        break
        if matched is not None:
            _merge_event_into(matched, item)
            continue
        copy = dict(item)
        copy['sources'] = _add_unique(
            _source_list(item, 'sources'),
            [str(item.get('source') or '')])
        copy['source_ids'] = _add_unique(
            _source_list(item, 'source_ids'),
            [str(item.get('source_id') or '')])
        copy.setdefault('importance',
                        normalize_importance(item.get('importance')))
        copy['importance'] = normalize_importance(copy.get('importance'))
        copy['importance_level'] = importance_level(copy['importance'])
        seen[key] = copy
        out.append(copy)
        if kind in ('flash', 'news', 'market', 'symbol'):
            bucket = similar.setdefault(kind, [])
            bucket.append(copy)
            if len(bucket) > 200:
                del bucket[:-200]
    return out


def merge_events(*groups: list[dict[str, Any]], kind: str = '',
                 limit: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for group in groups:
        rows.extend(group or [])
    merged = dedupe_events(rows)
    is_calendar = kind == 'calendar' or (
        bool(merged) and all(str(item.get('kind')) == 'calendar'
                             for item in merged))
    if is_calendar:
        merged.sort(key=lambda item: (str(item.get('day') or ''),
                                      str(item.get('time') or '')))
    else:
        merged.sort(key=lambda item: str(
            item.get('published') or item.get('time') or ''), reverse=True)
    if limit:
        merged = merged[:max(1, int(limit))]
    return merged


# ---------------------------------------------------------------- 数据源接口
class InfoSource:
    """资讯数据源接口（子类按需实现 calendar / news / symbol events）。"""

    name = ''
    label = ''
    kinds: tuple[str, ...] = ()
    billing = 'free'
    requires_key = False
    enabled_by_default = True
    #: ★ 海外来源（英文）：`desk_news{action:'overseas'}` 只看这些源 ✓
    overseas = False
    description = ''

    def fetch_calendar(self, days: int = 3, **kwargs: Any
                       ) -> list[dict[str, Any]]:
        return []

    def fetch_news(self, kind: str = 'flash', symbol: str = '',
                   limit: int = 40, **kwargs: Any
                   ) -> list[dict[str, Any]]:
        return []

    def fetch_symbol_events(self, symbol: str, **kwargs: Any
                            ) -> list[dict[str, Any]]:
        return []

    def health(self) -> dict[str, Any]:
        return _health_snapshot(self.name)


class AkshareFlashSource(InfoSource):
    """AkShare 全球快讯子源（新浪 / 财联社 / 同花顺 / 富途）✓"""

    kinds = ('news',)

    def __init__(self, name: str, label: str, api_name: str,
                 description: str = ''):
        self.name = name
        self.label = label
        self.api_name = api_name
        self.description = description or f'AkShare {api_name}'

    def fetch_news(self, kind: str = 'flash', symbol: str = '',
                   limit: int = 40, **kwargs: Any
                   ) -> list[dict[str, Any]]:
        if str(kind or '').lower() != 'flash':
            return []
        from . import providers as _p
        size = max(1, min(int(limit or 40), 200))
        frame = _p._call(self.api_name)
        out: list[dict[str, Any]] = []
        for row in _p._rows(frame)[:size]:
            base = _p._news_item(
                'flash', '',
                title=(row.get('标题') or row.get('内容') or row.get('摘要')),
                summary=(row.get('摘要') or row.get('内容') or row.get('标题')),
                source=self.label,
                url=(row.get('链接') or row.get('url') or ''),
                published=(row.get('发布时间') or row.get('时间')
                           or row.get('日期') or ''))
            if not base.get('title'):
                continue
            event = make_news_event(
                kind='flash', symbol='',
                title=base.get('title'), summary=base.get('summary'),
                source=self.label, source_id=self.name,
                url=base.get('url'), published=base.get('published'),
                entry_id=str(base.get('id') or ''))
            out.append(event)
        return out


def _calendar_start(value: Any):
    """`start`（`YYYY-MM-DD`）→ date；空 / 认不出 → 今天 ✓"""
    import datetime as _dt
    text = str(value or '').strip()
    if text:
        try:
            return _dt.date.fromisoformat(text[:10])
        except ValueError:
            ...
    return _dt.date.today()  # noqa: DTZ011


# ---------------------------------------------------------------- RSS 小工具
def _strip_tags(text: str, limit: int = 300) -> str:
    """RSS 的 `description` 常常带 HTML 片段 → 去标签 + 压空白 ✓"""
    cleaned = re.sub(r'<[^>]+>', ' ', str(text or ''))
    cleaned = cleaned.replace('&nbsp;', ' ').replace('&amp;', '&')
    cleaned = cleaned.replace('&lt;', '<').replace('&gt;', '>')
    cleaned = cleaned.replace('&quot;', '"').replace('&#39;', "'")
    return _clean(' '.join(cleaned.split()), limit)


def _rss_time(text: str) -> str:
    """RSS `pubDate`（RFC 822）→ `YYYY-MM-DD HH:MM`（本机时区）✓"""
    raw = str(text or '').strip()
    if not raw:
        return ''
    def _loose(text: str) -> str:
        # 兜底：认得出日期就归一化，认不出 → 空串（别把随便的文字当时间 ✓）
        stamp = _stamp(text)
        return stamp if any(char.isdigit() for char in stamp) else ''

    try:
        import email.utils as _eu
        parsed = _eu.parsedate_to_datetime(raw)
    except Exception:                                            # noqa: BLE001
        return _loose(raw)
    if parsed is None:
        return _loose(raw)
    try:
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone()
    except Exception:                                            # noqa: BLE001
        pass
    return parsed.strftime('%Y-%m-%d %H:%M')


def _rss_items(xml: str, limit: int = 12) -> list[dict[str, str]]:
    """RSS → `[{title, summary, url, published}]`（解析失败 → 空表）✓"""
    import xml.etree.ElementTree as _et
    text = str(xml or '').strip()
    if not text:
        return []
    try:
        root = _et.fromstring(text)
    except Exception:                                            # noqa: BLE001
        return []
    out: list[dict[str, str]] = []
    for node in root.iter('item'):
        title = _clean(node.findtext('title') or '', 160)
        if not title:
            continue
        out.append({
            'title': title,
            'summary': _strip_tags(node.findtext('description') or ''),
            'url': _clean(node.findtext('link') or '', 400),
            'published': _rss_time(node.findtext('pubDate') or ''),
        })
        if len(out) >= max(1, int(limit or 12)):
            break
    return out


class YahooNewsSource(InfoSource):
    """Yahoo Finance 海外快讯（英文；免费、不用 key）✓

    Yahoo 的 JSON 搜索接口对无 cookie 请求回 403（实测 2026-12-26）→ 走
    **RSS headline**（`feeds.finance.yahoo.com/rss/2.0/headline?s=…`，200 ✓）。
    默认**不**混进国内快讯（`enabled_by_default=False`）；要看海外新闻用
    `desk_news{action:'overseas'}`（显式点名，不看 enabled 开关 ✓）。
    """

    name = 'yahoo_news'
    label = 'Yahoo Finance'
    kinds = ('news',)
    overseas = True
    billing = 'free'
    requires_key = False
    enabled_by_default = False
    description = 'Yahoo Finance 海外快讯（英文：标普 / 纳指 / 原油 / 黄金 / 美元）'

    #: `(feed symbol, 中文标签)` —— 五个基准，合并去重 ✓
    FEEDS: tuple[tuple[str, str], ...] = (
        ('^GSPC', '美股大盘'),
        ('^IXIC', '纳斯达克'),
        ('CL=F', 'WTI 原油'),
        ('GC=F', '黄金'),
        ('DX-Y.NYB', '美元指数'),
    )

    def fetch_news(self, kind: str = 'flash', symbol: str = '',
                   limit: int = 40, **kwargs: Any) -> list[dict[str, Any]]:
        kind_text = str(kind or 'flash').lower()
        if kind_text not in ('flash', 'overseas'):
            return []
        from . import providers as _p
        size = max(1, min(int(limit or 40), 200))
        per_feed = max(3, min(10, size))
        out: list[dict[str, Any]] = []
        errors: list[str] = []
        for feed, tag in self.FEEDS:
            url = ('https://feeds.finance.yahoo.com/rss/2.0/headline'
                   f'?s={re.sub(r"[^A-Za-z0-9.^=+-]", "", feed)}'
                   '&region=US&lang=en-US')
            try:
                xml = _p._http_text(url, timeout=10)
            except Exception as error:                           # noqa: BLE001
                errors.append(f'{feed}: {error}')
                continue
            for row in _rss_items(xml, limit=per_feed):
                base = _p._news_item(
                    kind_text, '', title=row['title'],
                    summary=row['summary'] or row['title'],
                    source=f'{self.label} · {tag}', url=row['url'],
                    published=row['published'])
                if not base.get('title'):
                    continue
                out.append(make_news_event(
                    kind=kind_text, symbol='', title=base['title'],
                    summary=base['summary'], source=base['source'],
                    source_id=self.name, url=base['url'],
                    published=base['published'],
                    entry_id=f'yh-{base["id"]}'))
        if not out and errors:
            raise _p.ProviderError(errors[0])
        merged = merge_events(out, kind=kind_text, limit=size)
        return merged[:size]


class FinnhubSource(InfoSource):
    """Finnhub 外部 Provider（快讯 + 经济日历；需 API key，默认关闭）✓

    免费额度只负责提供数据，缺失 key 时明确报错并记入健康度，不假装成 0 行。
    """

    name = 'finnhub'
    label = 'Finnhub'
    kinds = ('news', 'calendar')
    billing = 'free'
    requires_key = True
    enabled_by_default = False
    description = 'Finnhub 快讯 / 经济日历（需 API key，免费额度）'

    _REGIONS = {
        'US': '美国', 'CN': '中国', 'EU': '欧元区', 'DE': '德国',
        'FR': '法国', 'GB': '英国', 'UK': '英国', 'JP': '日本',
        'CA': '加拿大', 'AU': '澳大利亚', 'CH': '瑞士',
        'NZ': '新西兰', 'KR': '韩国', 'IN': '印度', 'BR': '巴西',
        'MX': '墨西哥', 'SG': '新加坡', 'HK': '中国香港',
    }

    @staticmethod
    def _key(api_key: Any) -> str:
        key = str(api_key or '').strip()
        if not key:
            raise ValueError(
                'Finnhub 需要 API key（设置 → 资讯数据源 → 保存 api_key）')
        return key

    def fetch_calendar(self, days: int = 3, api_key: Any = '',
                       start: Any = None,
                       **kwargs: Any) -> list[dict[str, Any]]:
        import datetime as _dt

        from . import providers as _p
        key = self._key(api_key or kwargs.get('token'))
        # ★ 2026-12-26：`start` = 从哪天起（默认今天）→ 查指定日期也能抓到 ✓
        today = _calendar_start(start)
        span = max(1, min(int(days or 3), 7))
        end = today + _dt.timedelta(days=span - 1)
        payload = _p._http_json(
            'https://finnhub.io/api/v1/calendar/economic',
            params={'from': today.isoformat(), 'to': end.isoformat(),
                    'token': key})
        rows = (payload.get('economicCalendar')
                if isinstance(payload, dict) else payload) or []
        out: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = _p._text(row.get('event') or row.get('name'), 120)
            if not title:
                continue
            raw_time = row.get('time')
            try:
                stamp = _dt.datetime.fromtimestamp(float(raw_time))  # noqa: DTZ006
            except (TypeError, ValueError, OSError, OverflowError):
                continue
            region_code = str(row.get('country') or '').strip().upper()
            region = self._REGIONS.get(region_code, region_code)
            unit = _p._text(row.get('unit'), 12)

            def _value(name: str) -> str:
                value = row.get(name)
                if value in (None, ''):
                    return ''
                text = _p._text(value, 24)
                if unit and text and unit not in text:
                    text = f'{text}{unit}'
                return text

            entry_id = _p._hash(
                stamp.strftime('%Y%m%d'), region_code, title)
            out.append(make_calendar_event(
                day=stamp.strftime('%Y-%m-%d'),
                time_text=stamp.strftime('%H:%M'),
                region=region, title=title,
                actual=_value('actual'),
                forecast=_value('estimate'),
                previous=_value('prev'),
                importance=row.get('impact'),
                source=self.label, source_id=self.name,
                url=row.get('url') or '',
                market=region_code, entry_id=entry_id))
        return out

    def fetch_news(self, kind: str = 'flash', symbol: str = '',
                   limit: int = 40, api_key: Any = '',
                   **kwargs: Any) -> list[dict[str, Any]]:
        import datetime as _dt

        from . import providers as _p
        if str(kind or 'flash').lower() != 'flash':
            return []
        key = self._key(api_key or kwargs.get('token'))
        payload = _p._http_json(
            'https://finnhub.io/api/v1/news',
            params={'category': 'general', 'token': key})
        rows = payload if isinstance(payload, list) else []
        out: list[dict[str, Any]] = []
        size = max(1, min(int(limit or 40), 200))
        for row in rows[:size]:
            if not isinstance(row, dict):
                continue
            title = _p._text(row.get('headline'), 120)
            if not title:
                continue
            raw_time = row.get('datetime')
            try:
                stamp = _dt.datetime.fromtimestamp(float(raw_time))  # noqa: DTZ006
                published = stamp.strftime('%Y-%m-%d %H:%M')
            except (TypeError, ValueError, OSError, OverflowError):
                published = ''
            publisher = _p._text(row.get('source'), 40)
            summary = _p._text(row.get('summary'), 300)
            if publisher and publisher not in summary:
                summary = f'{summary}（{publisher}）' if summary else publisher
            base = _p._news_item(
                'flash', '', title=title, summary=summary,
                source=self.label, url=row.get('url') or '',
                published=published)
            out.append(make_news_event(
                kind='flash', symbol='', title=base.get('title'),
                summary=base.get('summary'), source=self.label,
                source_id=self.name, url=base.get('url'),
                published=base.get('published'),
                entry_id=str(base.get('id') or '')))
        return out


class DisclosureSource(InfoSource):
    """标的披露类来源（公告 / 财报 / 公司行动；按 symbol 查询）✓"""

    kinds = ('events',)

    def __init__(self, name: str, label: str, event_kind: str,
                 description: str = ''):
        self.name = name
        self.label = label
        self.event_kind = event_kind
        self.description = description or f'{label}（按标的）'

    def fetch_symbol_events(self, symbol: str, limit: int = 40,
                            **kwargs: Any) -> list[dict[str, Any]]:
        from . import providers as _p
        if self.event_kind == 'earnings':
            payload = _p.fetch_earnings(symbol, limit=limit)
        elif self.event_kind == 'corporate_action':
            payload = _p.fetch_corporate_actions(symbol, limit=limit)
        else:
            payload = _p.fetch_announcements(symbol, limit=limit)
        rows = (payload.get('items')
                if isinstance(payload, dict) else payload) or []
        out: list[dict[str, Any]] = []
        default_importance = 2 if self.event_kind in (
            'earnings', 'corporate_action') else 1
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = _clean(row.get('title') or row.get('event'), 160)
            if not title:
                continue
            date = _clean(row.get('date') or row.get('published') or '', 40)
            day = date[:10]
            time_text = date[11:16] if len(date) >= 16 else ''
            importance = row.get('importance')
            if importance in (None, ''):
                importance = default_importance
            out.append(make_event(
                kind=self.event_kind, symbol=symbol, title=title,
                summary=row.get('summary') or row.get('type') or '',
                source=row.get('source') or self.label,
                source_id=row.get('source_id') or self.name,
                url=row.get('url') or '', published=date,
                day=day, time_text=time_text,
                importance=importance, category=self.event_kind,
                period=str(row.get('period') or ''),
                payload={key: row.get(key) for key in
                         ('type', 'status', 'period') if row.get(key)},
                entry_id=row.get('id') or ''))
        return out


class AkshareCalendarSource(InfoSource):
    """AkShare 财经日历子源（华尔街见闻 / 百度股市通）✓"""

    kinds = ('calendar',)

    def __init__(self, name: str, label: str, api_name: str,
                 description: str = ''):
        self.name = name
        self.label = label
        self.api_name = api_name
        self.description = description or f'AkShare {api_name}'

    def fetch_calendar(self, days: int = 3, start: Any = None,
                       **kwargs: Any) -> list[dict[str, Any]]:
        import datetime as _dt

        from . import providers as _p
        out: list[dict[str, Any]] = []
        errors: list[str] = []
        # ★ 2026-12-26：`start` = 从哪天起（默认今天）✓
        today = _calendar_start(start)
        for offset in range(max(1, min(int(days or 3), 7))):
            day = (today + _dt.timedelta(days=offset)).strftime('%Y%m%d')
            try:
                frame = _p._call(self.api_name, date=day)
            except Exception as error:                           # noqa: BLE001
                errors.append(f'{day} {self.api_name}: {error}')
                continue
            if frame is None or not len(frame):
                continue
            for row in _p._rows(frame):
                name = _p._text(row.get('事件'), 120)
                if not name:
                    continue
                actual = (row.get('公布')
                          if row.get('公布') not in (None, '')
                          else row.get('今值'))
                if actual in (None, ''):
                    actual = row.get('实际值')
                raw_time = row.get('时间')
                clock_text = _p._text(raw_time, 40)
                if ' ' in clock_text:
                    clock_text = clock_text.rsplit(' ', 1)[-1]
                if 'T' in clock_text:
                    clock_text = clock_text.rsplit('T', 1)[-1]
                clock_text = clock_text[:5] or '--:--'
                entry_day = f'{day[:4]}-{day[4:6]}-{day[6:]}'
                out.append(make_calendar_event(
                    day=entry_day, time_text=clock_text,
                    region=row.get('地区'), title=name,
                    actual=actual, forecast=row.get('预期'),
                    previous=row.get('前值'),
                    importance=row.get('重要性'),
                    source=self.label, source_id=self.name,
                    url=row.get('链接') or row.get('url') or '',
                    entry_id=_p._hash(day, raw_time, row.get('地区'), name)))
        if not out and errors:
            raise _p.ProviderError(errors[0])
        return out


# ---------------------------------------------------------------- 注册表
def register(source: InfoSource) -> InfoSource:
    with _SOURCES_LOCK:
        _SOURCES[source.name] = source
    return source


def all_sources() -> list[InfoSource]:
    with _SOURCES_LOCK:
        return list(_SOURCES.values())


def get_source(name: str) -> InfoSource | None:
    with _SOURCES_LOCK:
        return _SOURCES.get(str(name or '').strip())


def _raw_config() -> dict[str, Any]:
    try:
        from .. import user_prefs as _prefs
        raw = _prefs.settings().get(SETTING_KEY)
        return dict(raw) if isinstance(raw, dict) else {}
    except Exception:                                            # noqa: BLE001
        return {}


def _entry(config: dict[str, Any], name: str) -> dict[str, Any]:
    raw = config.get(name)
    return dict(raw) if isinstance(raw, dict) else {}


def _is_enabled(source: InfoSource, config: dict[str, Any]) -> bool:
    raw = _entry(config, source.name)
    # 显式开关优先；旧配置里已经存了 key 但没写 enabled 的外部来源
    # 视为启用（避免用户保存了 key 却仍显示灰色不可用）✓
    if 'enabled' in raw:
        return bool(raw.get('enabled'))
    if source.requires_key and str(raw.get('api_key') or '').strip():
        return True
    return bool(source.enabled_by_default)


def active_sources(kind: str) -> list[InfoSource]:
    config = _raw_config()
    return [source for source in all_sources()
            if kind in source.kinds and _is_enabled(source, config)]


def _mask_key(value: Any) -> dict[str, Any]:
    key = str(value or '')
    if not key:
        return {'api_key_set': False, 'api_key_hint': ''}
    hint = ('••••' + key[-4:]) if len(key) > 4 else '••••'
    return {'api_key_set': True, 'api_key_hint': hint}


def _health_snapshot(name: str) -> dict[str, Any]:
    with _HEALTH_LOCK:
        return dict(_HEALTH.get(str(name or '')) or {})


def _status_item(source: InfoSource, config: dict[str, Any]) -> dict[str, Any]:
    raw = _entry(config, source.name)
    health = _health_snapshot(source.name)
    last_ok = float(health.get('last_ok') or 0)
    last_error_at = float(health.get('last_error_at') or 0)
    last_error = str(health.get('last_error') or '')
    healthy = not last_error or last_ok >= last_error_at
    item: dict[str, Any] = {
        'name': source.name,
        'label': source.label,
        'kinds': list(source.kinds),
        'billing': source.billing,
        'requires_key': bool(source.requires_key),
        'description': source.description,
        'enabled': _is_enabled(source, config),
        'healthy': bool(healthy),
        'last_ok': last_ok,
        'last_error': last_error,
        'last_error_at': last_error_at,
        'last_at': float(health.get('last_at') or 0),
        'latency_ms': float(health.get('latency_ms') or 0),
        'count': int(health.get('count') or 0),
        'successes': int(health.get('successes') or 0),
        'failures': int(health.get('failures') or 0),
    }
    item.update(_mask_key(raw.get('api_key')))
    return item


def source_status(name: str) -> dict[str, Any]:
    source = get_source(name)
    if source is None:
        raise ValueError(f'未知资讯数据源：{name!r}')
    return _status_item(source, _raw_config())


def status_items() -> list[dict[str, Any]]:
    config = _raw_config()
    return [_status_item(source, config) for source in all_sources()]


def status() -> dict[str, Any]:
    items = status_items()
    return {'ok': True, 'count': len(items), 'items': items}


def set_source_config(name: str, *, enabled: bool | None = None,
                      api_key: str | None = None,
                      clear_key: bool = False) -> dict[str, Any]:
    """更新来源开关 / key（返回脱敏状态；key 不写日志 / 补丁）✓"""
    source = get_source(name)
    if source is None:
        raise ValueError(f'未知资讯数据源：{name!r}')
    with _SOURCES_LOCK:
        from .. import user_prefs as _prefs
        settings = _prefs.settings()
        config = dict(settings.get(SETTING_KEY) or {})
        entry = dict(config.get(source.name) or {})
        if enabled is not None:
            entry['enabled'] = bool(enabled)
        elif not clear_key and api_key is not None \
                and str(api_key).strip() and source.requires_key:
            # 保存外部来源的 API key 时默认启用（用户可为内置源另行显式关闭）
            entry['enabled'] = True
        if clear_key:
            entry['api_key'] = ''
        elif api_key is not None:
            entry['api_key'] = str(api_key).strip()
        config[source.name] = entry
        _prefs.set_setting(SETTING_KEY, config)
    return source_status(source.name)


# ---------------------------------------------------------------- 健康度 / 拉取
def _record(name: str, ok: bool, elapsed_ms: float, count: int = 0,
            error: str = '') -> None:
    now = time.time()
    with _HEALTH_LOCK:
        entry = _HEALTH.setdefault(str(name), {})
        entry['last_at'] = now
        entry['latency_ms'] = round(float(elapsed_ms), 2)
        if ok:
            entry['last_ok'] = now
            entry['count'] = int(count)
            entry['successes'] = int(entry.get('successes') or 0) + 1
            entry['last_error'] = ''
        else:
            entry['last_error'] = str(error)
            entry['last_error_at'] = now
            entry['failures'] = int(entry.get('failures') or 0) + 1


def _invoke(source: InfoSource, method: str, *args: Any,
            **kwargs: Any) -> tuple[list[dict[str, Any]], str]:
    started = time.monotonic()
    try:
        raw = getattr(source, method)(*args, **kwargs)
        items = [item for item in (raw or []) if isinstance(item, dict)]
        _record(source.name, True, (time.monotonic() - started) * 1000,
                len(items))
        return items, ''
    except Exception as error:                                   # noqa: BLE001
        message = f'{type(error).__name__}: {error}'
        _record(source.name, False, (time.monotonic() - started) * 1000,
                0, message)
        return [], message


def _source_key(source: InfoSource, config: dict[str, Any]) -> str:
    """读取来源配置里的 API key（仅 requires_key 来源需要；不写日志）✓"""
    if not source.requires_key:
        return ''
    return str(_entry(config, source.name).get('api_key') or '').strip()


def _selected(kind: str, source_names: list[str] | None,
              config: dict[str, Any]) -> list[InfoSource]:
    wanted = None
    if source_names:
        wanted = {str(item).strip().lower() for item in source_names
                  if str(item).strip()}
    out: list[InfoSource] = []
    for source in all_sources():
        if kind not in source.kinds:
            continue
        if not _is_enabled(source, config):
            continue
        if wanted and source.name.lower() not in wanted \
                and source.label.lower() not in wanted:
            continue
        out.append(source)
    return out


def fetch_calendar_events(days: int = 3,
                          source_names: list[str] | None = None,
                          start: Any = None
                          ) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """按注册顺序拉取已启用日历来源（失败只降级该源）✓"""
    config = _raw_config()
    sources_list = _selected('calendar', source_names, config)
    groups: list[list[dict[str, Any]]] = []
    errors: list[str] = []
    for source in sources_list:
        call_kwargs: dict[str, Any] = {'days': days}
        if start:
            # ★ 从指定日期起抓（查某一天 / 某段区间时不从今天算起 ✓）
            call_kwargs['start'] = str(start)[:10]
        if source.requires_key:
            call_kwargs['api_key'] = _source_key(source, config)
        items, error = _invoke(source, 'fetch_calendar', **call_kwargs)
        if items:
            groups.append(items)
        if error:
            errors.append(f'{source.name}: {error}')
    merged = merge_events(*groups, kind='calendar')
    return merged, errors, [source.name for source in sources_list]


def fetch_news_events(kind: str = 'flash', symbol: str = '',
                      limit: int = 40,
                      source_names: list[str] | None = None
                      ) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """并行拉取已启用快讯来源 → 合并去重 ✓"""
    config = _raw_config()
    sources_list = _selected('news', source_names, config)
    if not sources_list:
        return [], [], []
    results: dict[str, tuple[list[dict[str, Any]], str]] = {}

    def task(source: InfoSource
             ) -> tuple[str, tuple[list[dict[str, Any]], str]]:
        call_kwargs: dict[str, Any] = {
            'kind': kind, 'symbol': symbol, 'limit': limit}
        if source.requires_key:
            call_kwargs['api_key'] = _source_key(source, config)
        items, error = _invoke(source, 'fetch_news', **call_kwargs)
        return source.name, (items, error)

    workers = min(4, len(sources_list))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(task, source) for source in sources_list]
        for future in futures:
            name, payload = future.result()
            results[name] = payload
    groups: list[list[dict[str, Any]]] = []
    errors: list[str] = []
    for source in sources_list:
        items, error = results.get(source.name, ([], ''))
        if items:
            groups.append(items)
        if error:
            errors.append(f'{source.name}: {error}')
    merged = merge_events(*groups, kind=kind, limit=limit)
    return merged, errors, [source.name for source in sources_list]


def fetch_overseas_news(limit: int = 40
                        ) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """**海外新闻**（英文）：只看 `overseas=True` 的来源 ✓

    与 `fetch_news_events()` 的差别：**不看 enabled 开关** —— 用户显式要
    海外新闻，默认关闭的 Yahoo 源也要拉（否则永远空表 ✗）。
    """
    sources_list = [source for source in all_sources()
                    if getattr(source, 'overseas', False)
                    and 'news' in source.kinds]
    if not sources_list:
        return [], [], []
    groups: list[list[dict[str, Any]]] = []
    errors: list[str] = []
    for source in sources_list:
        items, error = _invoke(source, 'fetch_news', kind='overseas',
                               symbol='', limit=limit)
        if items:
            groups.append(items)
        if error:
            errors.append(f'{source.name}: {error}')
    merged = merge_events(*groups, kind='overseas', limit=limit)
    return merged, errors, [source.name for source in sources_list]


def fetch_symbol_events(symbol: str, limit: int = 40,
                        source_names: list[str] | None = None
                        ) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """按标的拉取公告 / 财报 / 公司行动（失败只降级该源）✓"""
    config = _raw_config()
    sources_list = _selected('events', source_names, config)
    groups: list[list[dict[str, Any]]] = []
    errors: list[str] = []
    for source in sources_list:
        call_kwargs: dict[str, Any] = {
            'symbol': symbol, 'limit': limit}
        if source.requires_key:
            call_kwargs['api_key'] = _source_key(source, config)
        items, error = _invoke(
            source, 'fetch_symbol_events', **call_kwargs)
        if items:
            groups.append(items)
        if error:
            errors.append(f'{source.name}: {error}')
    merged = merge_events(*groups, limit=limit)
    return merged, errors, [source.name for source in sources_list]


# ---------------------------------------------------------------- 内置来源
register(AkshareFlashSource(
    'sina', '新浪财经', 'stock_info_global_sina', '新浪财经 7×24 快讯'))
register(AkshareFlashSource(
    'cls', '财联社', 'stock_info_global_cls', '财联社电报'))
register(AkshareFlashSource(
    'ths', '同花顺', 'stock_info_global_ths', '同花顺快讯'))
register(AkshareFlashSource(
    'futu', '富途', 'stock_info_global_futu', '富途牛牛快讯'))
register(AkshareCalendarSource(
    'ws', '华尔街见闻', 'macro_calendar_ws', '华尔街见闻财经日历'))
register(AkshareCalendarSource(
    'baidu', '百度股市通', 'news_economic_baidu', '百度股市通财经日历'))
register(YahooNewsSource())
register(FinnhubSource())
register(DisclosureSource(
    'announcements', '公告（东财 / 巨潮 / 交易所）', 'announcement',
    '按标的聚合公告：东财 / 巨潮 / HKEX / SEC'))
register(DisclosureSource(
    'earnings', '财报披露', 'earnings', '按标的查询财报预约 / 实际披露日期'))
register(DisclosureSource(
    'corporate_actions', '公司行动', 'corporate_action',
    '分红 / 送转 / 停牌等公司行动'))
