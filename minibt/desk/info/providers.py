"""资讯 / 日历 / 宏观 **数据源适配层**

设计要点：

* **AkShare 是可选依赖**（`pip install minibt[news]`）：没装时页面 / 工具回
  `need_install`，desk 照常启动；
* **不要裸爬**：新闻 / 日历 / 宏观 / 财务全部走封装库（库自带会话与反爬）；
* 每个数据类有**主接口 + 备接口**，单接口失效只降级该模块；
* 全局限速（默认 0.6s 一次）+ 失败重试（2 次，指数退避）；
* 结果一律落到 :mod:`cache`（SQLite），页面优先用缓存，抓取在后台线程。

对外只暴露 :mod:`service` 里的函数；本模块只负责「抓 + 归一化」。
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import warnings
from typing import Any

# ★ v1.3.7-76：AkShare 内部实现会 `frame.insert` 几十次 →
#   pandas 抛 `PerformanceWarning`，Qt / 终端日志被刷屏 ✗
#   这里在**调用 AkShare 的线程**里统一静音（不影响其它代码 ✓）
try:                                                    # pragma: no cover
    from pandas.errors import PerformanceWarning as _PW
except Exception:                                       # noqa: BLE001
    class _PW(Warning):                                 # type: ignore
        pass

#: （动作, 警告类）—— AkShare 内部 pandas / numpy 噪声 ✓
_WARN_FILTERS = [('ignore', _PW), ('ignore', FutureWarning)]

#: AkShare 内部 tqdm 进度条（`0%| | 0/16 …`）→ 用环境变量关掉 ✓
os.environ.setdefault('TQDM_DISABLE', '1')

#: 两次抓取之间的最小间隔（秒）——库内部会发真实请求，别打太快 ✓
MIN_INTERVAL = 0.6

#: 失败重试次数 / 退避基数
RETRIES = 2
BACKOFF = 0.8

_LOCK = threading.Lock()
_LAST_CALL = [0.0]
_LAST_ERROR = ['']


class ProviderError(RuntimeError):
    """数据源不可用（未安装 / 网络 / 接口失效）"""


def _throttle() -> None:
    with _LOCK:
        wait = MIN_INTERVAL - (time.monotonic() - _LAST_CALL[0])
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL[0] = time.monotonic()


def last_error() -> str:
    return _LAST_ERROR[0]


def akshare_info() -> dict[str, Any]:
    """AkShare 装了没（version / import 错误）✓"""
    try:
        import akshare  # noqa: F401
        return {'installed': True,
                'version': str(getattr(akshare, '__version__', '') or ''),
                'error': ''}
    except Exception as error:                               # noqa: BLE001
        return {'installed': False, 'version': '',
                'error': f'{type(error).__name__}: {error}',
                'hint': 'pip install akshare（或 pip install "minibt[news]"）'}


def _ak():
    try:
        import akshare
    except Exception as error:                               # noqa: BLE001
        raise ProviderError('没装 AkShare：pip install minibt[news]') from error
    return akshare


#: AkShare 1.20.41+ 改名表：旧接口仍保留别名，新版删掉旧名后自动切到新名 ✓
_AK_ALIASES = {
    'stock_info_global_cls': 'stock_news_global_cls',
    'stock_info_global_em': 'stock_news_global_em',
    'stock_info_global_futu': 'stock_news_global_futu',
    'stock_info_global_sina': 'stock_news_global_sina',
    'stock_info_global_ths': 'stock_news_global_ths',
    'news_economic_baidu': 'macro_calendar_baidu',
    'news_report_time_baidu': 'stock_calendar_report_baidu',
    'news_trade_notify_dividend_baidu': 'stock_calendar_dividend_baidu',
    'news_trade_notify_suspend_baidu': 'stock_calendar_suspend_baidu',
}


def _http_json(url: str, params: dict[str, Any] | None = None,
               headers: dict[str, str] | None = None,
               timeout: float = 10.0) -> Any:
    """请求外部 JSON 接口（标准库 urllib；限速 + 重试 + 统一错误）✓

    可选 Provider（如 Finnhub）共用：不引入 requests 依赖，限制返回体积，
    错误只抛 ProviderError 由来源注册表降级该源。
    """
    import json as _json
    import urllib.parse as _parse
    import urllib.request as _request

    query = _parse.urlencode({
        str(key): value for key, value in (params or {}).items()
        if value is not None
    })
    target = f'{url}?{query}' if query else url
    error: Exception | None = None
    last = ''
    for attempt in range(RETRIES + 1):
        _throttle()
        try:
            request = _request.Request(
                target, headers=dict(headers or {}), method='GET')
            with _request.urlopen(request, timeout=timeout) as response:
                raw = response.read(2_000_000)
            data = _json.loads(raw.decode('utf-8', errors='replace'))
            _LAST_ERROR[0] = ''
            return data
        except Exception as exc:                             # noqa: BLE001
            error = exc
            last = f'{url}: {type(exc).__name__}: {exc}'
            _LAST_ERROR[0] = last
            if attempt < RETRIES:
                time.sleep(BACKOFF * (attempt + 1))
    raise ProviderError(last) from error


def _call(name: str, *args, **kwargs):
    """调用 AkShare 接口：限速 + 重试 + 统一错误（静音警告噪声 ✓）"""
    ak = _ak()
    fn = getattr(ak, name, None)
    if fn is None and name in _AK_ALIASES:
        # AkShare 1.20.41+：`stock_info_global_*` → `stock_news_global_*`，
        # `news_economic_baidu` → `macro_calendar_baidu`（旧版仍可用旧名 ✓）
        new_name = _AK_ALIASES[name]
        fn = getattr(ak, new_name, None)
        if fn is not None:
            name = new_name
    if fn is None:
        raise ProviderError(
            f'AkShare 当前版本没有接口 {name}'
            '（可能是旧版改名 / 新版移除，不一定是“版本太旧”）')
    error: Exception | None = None
    for attempt in range(RETRIES + 1):
        _throttle()
        try:
            with warnings.catch_warnings():
                for action, category in _WARN_FILTERS:
                    warnings.filterwarnings(action, category=category)
                frame = fn(*args, **kwargs)
            _LAST_ERROR[0] = ''
            return frame
        except Exception as exc:                             # noqa: BLE001
            error = exc
            _LAST_ERROR[0] = f'{name}: {type(exc).__name__}: {exc}'
            if attempt < RETRIES:
                time.sleep(BACKOFF * (attempt + 1))
    raise ProviderError(_LAST_ERROR[0]) from error


# ---------------------------------------------------------------- 归一化
def _text(value: Any, limit: int = 400) -> str:
    text = str(value if value is not None else '').strip()
    if text.lower() in ('nan', 'none', 'nat'):
        return ''
    return text[:limit]


def _stamp(value: Any) -> str:
    """各种时间写法 → `YYYY-MM-DD HH:MM`（排序 / 去重都用它 ✓）"""
    text = _text(value, 40)
    if not text:
        return ''
    text = text.replace('/', '-').replace('T', ' ')
    if len(text) == 16 and text[4] == '-':
        return text
    if len(text) == 10:
        return text + ' 00:00'
    return text[:16]


def _hash(*parts: Any) -> str:
    raw = '|'.join(_text(item, 200) for item in parts)
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:16]


def _news_item(kind: str, symbol: str, title: str, summary: str,
               source: str, url: str, published: str) -> dict[str, Any]:
    item = {
        'id': _hash(kind, symbol, title, published),
        'kind': kind, 'symbol': symbol,
        'title': _text(title, 120), 'summary': _text(summary, 300),
        'source': _text(source, 40), 'url': _text(url, 400),
        'published': _stamp(published),
    }
    if not item['title']:
        item['title'] = item['summary'][:60]
    return item


def _rows(frame) -> list[dict[str, Any]]:
    if frame is None:
        return []
    try:
        if not len(frame):
            return []
        return [dict(row) for row in frame.to_dict('records')]
    except Exception:                                        # noqa: BLE001
        return []


# ---------------------------------------------------------------- 日历
def fetch_calendar(days: int = 3, start: Any = None
                   ) -> list[dict[str, Any]]:
    """财经日历（多源注册表）：`start`（默认今天）+ 未来 N-1 天 ✓

    华尔街见闻 / 百度股市通拆成两个独立来源（可在设置里单独启停）；
    失败只降级该源，两个都失败才抛错 ✓
    """
    from . import sources as _sources
    items, errors, active = _sources.fetch_calendar_events(
        days, start=start)
    if items:
        return items
    if not active:
        raise ProviderError('没有启用的财经日历数据源')
    if errors:
        raise ProviderError(errors[0])
    return []


# ---------------------------------------------------------------- 新闻
def _global_news(source: str, limit: int) -> list[dict[str, Any]]:
    """全球快讯归一化（新浪 / 财联社 / 同花顺 / 东财字段兼容 ✓）"""
    source = str(source or '')
    order = {
        'sina': ('stock_info_global_sina', '新浪财经'),
        'cls': ('stock_info_global_cls', '财联社'),
        'ths': ('stock_info_global_ths', '同花顺'),
        'futu': ('stock_info_global_futu', '富途'),
        'em': ('stock_info_global_em', '东方财富'),
    }
    names = [order[source]] if source in order else list(order.values())
    last: Exception | None = None
    for api_name, label in names:
        try:
            frame = _call(api_name)
            out = []
            for row in _rows(frame)[:limit]:
                out.append(_news_item(
                    'flash', '',
                    title=(row.get('标题') or row.get('内容')
                           or row.get('摘要')),
                    summary=(row.get('摘要') or row.get('内容')
                             or row.get('标题')),
                    source=label,
                    url=(row.get('链接') or row.get('url') or ''),
                    published=(row.get('发布时间') or row.get('时间')
                               or row.get('日期') or '')))
            return [item for item in out if item.get('title')]
        except ProviderError as error:
            last = error
            continue
    if last is not None:
        raise last
    raise ProviderError('AkShare 没有可用的全球快讯接口')


def fetch_news(kind: str = 'flash', symbol: str = '',
               limit: int = 40) -> list[dict[str, Any]]:
    """快讯 / 要闻 / 个股 / 期货新闻（主接口 + 备接口 ✓）"""
    kind = str(kind or 'flash').lower()
    limit = max(1, min(int(limit or 40), 200))
    items: list[dict[str, Any]] = []
    if kind == 'symbol':
        code = str(symbol or '').strip()
        if not code:
            raise ProviderError('个股新闻需要 symbol（如 600519 / 000001）')
        for row in _rows(_call('stock_news_em', symbol=code))[:limit]:
            items.append(_news_item(
                'symbol', code,
                title=row.get('新闻标题') or row.get('关键词'),
                summary=row.get('新闻内容'),
                source=row.get('文章来源') or '东方财富',
                url=row.get('新闻链接'), published=row.get('发布时间')))
    elif kind == 'futures':
        for row in _rows(_call('futures_news_shmet'))[:limit]:
            items.append(_news_item(
                'futures', '', title=row.get('内容'),
                summary=row.get('内容'), source='上期能源',
                url='', published=row.get('发布时间')))
    elif kind == 'overseas':
        # ★ 2026-12-26：海外新闻（英文）—— 显式点名，不看 enabled 开关 ✓
        from . import sources as _sources
        items, errors, active = _sources.fetch_overseas_news(limit=limit)
        if not items and errors:
            raise ProviderError(errors[0])
        if not items and not active:
            raise ProviderError('没有可用的海外新闻源')
    elif kind == 'market':
        # ★ v1.3.7-70：财新 + 同花顺 **合并去重**（以前只有财新 ✓）
        items = fetch_market_news(limit=limit)
        if not items:                     # 备用：新浪 7×24
            items = fetch_news('flash', limit=limit)
    else:                                 # flash：多源注册表合并去重
        from . import sources as _sources
        items, errors, active = _sources.fetch_news_events(
            'flash', limit=limit)
        if not items and active and errors:
            raise ProviderError(errors[0])
        if not items and not active:
            raise ProviderError('没有启用的快讯数据源')
    return [item for item in items if item.get('title')]


# ---------------------------------------------------------------- 搜索
def search_news(query: str, limit: int = 40) -> list[dict[str, Any]]:
    """本地缓存里的关键词搜索（不联网；P2 再上 FTS5 ✓）"""
    from . import cache as _cache
    return _cache.search_news(str(query or ''), limit=limit)


# ---------------------------------------------------------------- 宏观
#: 宏观序列定义：`key -> (AkShare 接口, 名称, 周期列, 数值列, 单位)`
#:
#: 数据源一律是**新数据在前**（实测 tail 是 2008 年）→ 统一 reverse 成升序 ✓
#: 序列的 `region`（地区）/ `kind`（类别）取值 —— 工具与页面按这两维筛选 ✓
MACRO_REGIONS: dict[str, str] = {
    'cn': '中国', 'us': '美国', 'eu': '欧元区', 'de': '德国', 'uk': '英国',
    'jp': '日本', 'ca': '加拿大', 'au': '澳大利亚', 'ch': '瑞士',
}
MACRO_KINDS: dict[str, str] = {
    'rate': '央行利率', 'cpi': 'CPI 通胀', 'core_cpi': '核心 CPI',
    'gdp': 'GDP', 'pmi': 'PMI', 'ppi': 'PPI', 'money': '货币供应',
    'employment': '就业', 'balance': '央行资产负债表',
}


def _m(api: str, name: str, region: str, kind: str, period: str = '时间',
       value: str = '现值', unit: str = '%', alt: Any = None
       ) -> dict[str, Any]:
    """一条宏观序列（`alt` = 备用接口候选，主接口失效时按顺序跟）✓"""
    entry: dict[str, Any] = {'api': api, 'name': name, 'region': region,
                             'kind': kind, 'period': period, 'value': value,
                             'unit': unit}
    if alt:
        entry['alt'] = list(alt)
    return entry


#: 宏观序列定义：`key -> (AkShare 接口, 名称, 地区, 类别, 周期列, 数值列, 单位)`
#:
#: 老的中国口径接口（`macro_china_*`）是**新数据在前**；海外那批（
#: `时间 / 现值 / 前值 / 发布日期`）是**旧数据在前** → `fetch_macro()` 一律按
#: 期间排序成升序，不靠 reverse 猜 ✓
#:
#: ★ 2026-12-26：**海外央行 + 海外宏观扩容**（区域 / 类别两维 + 备用接口链）：
#:   * 新增 加拿大 / 澳洲 / 瑞士 三家央行利率、瑞士 / 澳洲 / 加拿大 CPI、
#:     英国 / 瑞士 GDP、英国 / 日本 / 加拿大 / 澳洲 / 中国 失业率、核心 CPI；
#:   * `m2` 的 `macro_china_money_supply` 在 AkShare 1.20.70 **已被删** →
#:     改成备用链（`_em` / `_sina`），并加了「序列接口存在性」回归测试 ✓
MACRO_SERIES: dict[str, dict[str, Any]] = {
    # ------------------------------------------------------------ 中国
    'gdp': _m('macro_china_gdp', 'GDP（绝对值）', 'cn', 'gdp',
              period='季度', value='国内生产总值-绝对值', unit='亿元'),
    'gdp_yoy': _m('macro_china_gdp', 'GDP 同比', 'cn', 'gdp',
                  period='季度', value='国内生产总值-同比增长'),
    'cpi': _m('macro_china_cpi', 'CPI 同比', 'cn', 'cpi',
              period='月份', value='全国-同比增长'),
    'pmi': _m('macro_china_pmi', '制造业 PMI', 'cn', 'pmi',
              period='月份', value='制造业-指数', unit=''),
    'ppi': _m('macro_china_ppi', 'PPI 同比', 'cn', 'ppi',
              period='月份', value='当月同比增长'),
    'm2': _m('macro_china_money_supply', 'M2 同比', 'cn', 'money',
             period='月份', value='货币和准货币(M2)-同比增长',
             # ★ 主接口在 AkShare 1.20.70 已删除 → 备用链（列名一致 ✓）
             alt=[{'api': 'macro_china_money_supply_em',
                   'period': '月份', 'value': '货币和准货币(M2)-同比增长'},
                  {'api': 'macro_china_money_supply_sina',
                   'period': '统计时间',
                   'value': '货币和准货币（广义货币M2）同比增长'}]),
    # ★ 长表（`date` / `item` / `value`）→ 用 `where` 挑「全国城镇调查失业率」
    'cn_unemp': {**_m('macro_china_urban_unemployment', '城镇调查失业率',
                      'cn', 'employment', period='date', value='value'),
                 'where': {'item': '全国城镇调查失业率'}},
    'cn_cb_balance': _m('macro_china_central_bank_balance',
                        '中国央行总资产', 'cn', 'balance',
                        period='统计时间', value='总资产', unit='亿元'),
    # ------------------------------------------------------------ 美国
    'us_cpi': _m('macro_usa_cpi_yoy', '美国 CPI 同比', 'us', 'cpi'),
    # ------------------------------------------------------------ 日本
    'jp_cpi': _m('macro_japan_cpi_yoy', '日本 CPI 同比', 'jp', 'cpi'),
    'jp_core_cpi': _m('macro_japan_core_cpi_yoy', '日本核心 CPI 同比',
                      'jp', 'core_cpi'),
    'jp_rate': _m('macro_japan_bank_rate', '日本央行利率', 'jp', 'rate'),
    'jp_unemp': _m('macro_japan_unemployment_rate', '日本失业率',
                   'jp', 'employment'),
    # ------------------------------------------------------------ 英国
    'uk_cpi': _m('macro_uk_cpi_yoy', '英国 CPI 同比', 'uk', 'cpi'),
    'uk_core_cpi': _m('macro_uk_core_cpi_yoy', '英国核心 CPI 同比',
                      'uk', 'core_cpi'),
    'uk_rate': _m('macro_uk_bank_rate', '英国央行利率', 'uk', 'rate'),
    'uk_gdp_yoy': _m('macro_uk_gdp_yoy', '英国 GDP 同比', 'uk', 'gdp'),
    'uk_unemp': _m('macro_uk_unemployment_rate', '英国失业率',
                   'uk', 'employment'),
    # ------------------------------------------------------------ 欧元区 / 德国
    'de_cpi': _m('macro_germany_cpi_yoy', '德国 CPI 同比', 'de', 'cpi'),
    'de_gdp': _m('macro_germany_gdp', '德国 GDP 同比', 'de', 'gdp'),
    # ------------------------------------------------------------ 加拿大
    'ca_rate': _m('macro_canada_bank_rate', '加拿大央行利率',
                  'ca', 'rate'),
    'ca_cpi': _m('macro_canada_cpi_yoy', '加拿大 CPI 同比', 'ca', 'cpi'),
    'ca_core_cpi': _m('macro_canada_core_cpi_yoy', '加拿大核心 CPI 同比',
                      'ca', 'core_cpi'),
    'ca_gdp_mom': _m('macro_canada_gdp_mom', '加拿大 GDP 环比', 'ca', 'gdp'),
    'ca_unemp': _m('macro_canada_unemployment_rate', '加拿大失业率',
                   'ca', 'employment'),
    # ------------------------------------------------------------ 澳大利亚
    'au_rate': _m('macro_australia_bank_rate', '澳洲联储利率',
                  'au', 'rate'),
    'au_cpi': _m('macro_australia_cpi_yoy', '澳大利亚 CPI 同比',
                 'au', 'cpi'),
    'au_unemp': _m('macro_australia_unemployment_rate', '澳大利亚失业率',
                   'au', 'employment'),
    # ------------------------------------------------------------ 瑞士
    'ch_rate': _m('macro_swiss_bank_rate', '瑞士央行利率', 'ch', 'rate'),
    'ch_cpi': _m('macro_swiss_cpi_yoy', '瑞士 CPI 同比', 'ch', 'cpi'),
    'ch_gdp_yoy': _m('macro_swiss_gdp_yoy', '瑞士 GDP 同比', 'ch', 'gdp'),
}

#: **冷启动先抓的那批**：中国 8 条 + 各国央行利率 5 条 = 13 条
#: （首屏先有内容，实测 ≈8s ✓）
CORE_MACRO_KEYS: tuple[str, ...] = tuple(
    key for key, spec in MACRO_SERIES.items()
    if spec.get('region') == 'cn' or spec.get('kind') == 'rate')

#: 央行利率那一组（`desk_macro` / 页面可以直接按这个挑 ✓）
CB_RATE_KEYS: tuple[str, ...] = tuple(
    key for key, spec in MACRO_SERIES.items() if spec.get('kind') == 'rate')


def macro_names() -> list[str]:
    return list(MACRO_SERIES)


def _period_key(text: Any) -> tuple[int, int] | None:
    """期间文本 → `(年, 月)` 排序键（`2026-12-01` / `2026年11月` / `2026-11`）✓

    ★ 各家 akshare 宏观接口的先后顺序**不一致**：`macro_china_cpi` 是新在前，
      `macro_usa_cpi_yoy` 是**旧在前** → 以前一律 `reverse()` 会把 2008 年
      当成「最新」（实测 `latest=['2008-01-01', 4.3]` ✗）→ 改成按期间排序 ✓
    """
    numbers = re.findall(r'\d+', str(text or ''))
    if not numbers or len(numbers[0]) < 4:
        return None
    year = int(numbers[0][:4])
    # ★ `YYYYMM` 紧凑写法（`201801` = 2018-01）→ 月份在同一个数字里 ✓
    if len(numbers[0]) >= 6:
        month_part = numbers[0][4:6]
        if month_part.isdigit() and 1 <= int(month_part) <= 12:
            return year, int(month_part)
    if not (1900 <= year <= 2200):
        return None
    month = 1
    if len(numbers) > 1:
        try:
            value = int(numbers[1])
        except ValueError:
            value = 1
        if 1 <= value <= 12:
            month = value
    return year, month


def macro_candidates(spec: dict[str, Any]) -> list[dict[str, str]]:
    """一条序列的接口候选链：主接口 + `alt`（备用接口，列名可各自不同）✓"""
    out: list[dict[str, Any]] = [{
        'api': str(spec.get('api') or ''),
        'period': str(spec.get('period') or '时间'),
        'value': str(spec.get('value') or '现值'),
        'where': dict(spec.get('where') or {}),
    }]
    for item in spec.get('alt') or []:
        if not isinstance(item, dict) or not item.get('api'):
            continue
        out.append({
            'api': str(item.get('api') or ''),
            'period': str(item.get('period') or spec.get('period') or '时间'),
            'value': str(item.get('value') or spec.get('value') or '现值'),
            'where': dict(item.get('where') or spec.get('where') or {}),
        })
    return out


def macro_series_meta() -> list[dict[str, Any]]:
    """序列清单（key / 名称 / 地区 / 类别 / 接口）：给工具和页面选序列用 ✓"""
    return [{
        'key': key, 'name': spec['name'], 'unit': spec.get('unit') or '',
        'region': spec.get('region') or '', 'region_label':
            MACRO_REGIONS.get(str(spec.get('region') or ''), ''),
        'kind': spec.get('kind') or '', 'kind_label':
            MACRO_KINDS.get(str(spec.get('kind') or ''), ''),
        'api': str(spec.get('api') or ''),
    } for key, spec in MACRO_SERIES.items()]


def _macro_points(rows: list[dict[str, Any]], period_key: str,
                  value_key: str,
                  where: dict[str, str] | None = None
                  ) -> list[tuple[Any, list[Any]]]:
    """长表接口（`date / item / value`）用 `where` 精确挑出要的那一条 ✓"""
    if where:
        # ★ 长表的 `item` 常带首尾空格（`'全国城镇调查失业率 '`）→ 两边都 strip ✓
        rows = [row for row in rows
                if all(str(row.get(key) or '').strip()
                       == str(value or '').strip()
                       for key, value in where.items())]
    keyed: list[tuple[Any, list[Any]]] = []
    for row in rows:
        period = _text(row.get(period_key), 24)
        try:
            value = float(row.get(value_key))
        except (TypeError, ValueError):
            continue
        if value != value:                                    # NaN
            continue
        keyed.append((_period_key(period), [period, round(value, 4)]))
    # ★ 按期间排成升序（新旧顺序各家不同 → 不能靠 reverse 猜）✓
    if keyed and all(item[0] is not None for item in keyed):
        keyed.sort(key=lambda item: item[0])
    else:
        keyed.reverse()
    return keyed


def fetch_macro(names: list[str] | None = None,
                limit: int = 12) -> list[dict[str, Any]]:
    """宏观 / 央行指标（中国 + 海外）：最近 N 期，升序 ✓

    每条序列按 `macro_candidates()` 的**候选链**依次试（主接口失效 →
    备用接口）；全失败就返回空 `points`（不猜、不编 ✓）
    """
    wanted = [str(item) for item in (names or macro_names())
              if str(item) in MACRO_SERIES]
    limit = max(1, min(int(limit or 12), 60))
    out: list[dict[str, Any]] = []
    cache_by_api: dict[str, Any] = {}
    for key in wanted:
        spec = MACRO_SERIES[key]
        keyed: list[tuple[Any, list[Any]]] = []
        used_api = ''
        for cand in macro_candidates(spec):
            api = cand['api']
            if api in cache_by_api:
                frame = cache_by_api[api]
            else:
                try:
                    frame = _call(api)
                except ProviderError:
                    frame = None
                cache_by_api[api] = frame
            if frame is None:
                continue
            keyed = _macro_points(_rows(frame), cand['period'],
                                  cand['value'], cand.get('where') or None)
            if keyed:
                used_api = api
                break
        points = [item[1] for item in keyed][-limit:]
        out.append({
            'key': key, 'name': spec['name'], 'unit': spec['unit'],
            'region': spec.get('region') or '',
            'kind': spec.get('kind') or '',
            'api': used_api,
            'points': points, 'count': len(points),
            'latest': points[-1] if points else None,
        })
    return out


# ---------------------------------------------------------------- 期货信息
def variety_of(symbol: str) -> str:
    """`SHFE.ag2612` → `ag`；`ag2612` / `AG` → `ag`（小写字母 ✓）"""
    text = str(symbol or '').strip()
    if not text:
        return ''
    if '.' in text:
        text = text.split('.', 1)[1]
    letters = ''
    for char in text:
        if char.isalpha():
            letters += char
        else:
            break
    return letters.lower()


def exchange_of(symbol: str) -> str:
    text = str(symbol or '')
    return text.split('.', 1)[0].upper() if '.' in text else ''


def _rule_rows() -> list[dict[str, Any]]:
    """合约规则（按今天查，取不到用昨天再试一次 ✓）"""
    import datetime as _dt
    today = _dt.date.today()
    for offset in (0, -1, -2):
        day = (today + _dt.timedelta(days=offset)).strftime('%Y%m%d')
        try:
            return _rows(_call('futures_rule', date=day))
        except ProviderError:
            continue
    return []


def fetch_contract(variety: str) -> dict[str, Any]:
    """合约规则：保证金 / 涨跌停 / 合约乘数 / 最小变动 ✓"""
    code = str(variety or '').upper()
    if not code:
        return {'code': '', 'items': []}
    rows = [row for row in _rule_rows()
            if str(row.get('代码') or '').upper() == code]
    items = []
    for row in rows:
        items.append({
            'exchange': _text(row.get('交易所'), 16),
            'variety': _text(row.get('品种'), 24),
            'code': _text(row.get('代码'), 12),
            'margin': _text(row.get('交易保证金比例'), 12),
            'limit': _text(row.get('涨跌停板幅度'), 12),
            'multiple': _text(row.get('合约乘数'), 12),
            'tick': _text(row.get('最小变动价位'), 12),
            'max_order': _text(row.get('限价单每笔最大下单手数'), 12),
            'note': _text(row.get('特殊合约参数调整'), 300),
        })
    return {'code': code, 'items': items}


def fetch_inventory(variety: str) -> dict[str, Any]:
    """期货库存（东方财富，按品种代码 ✓）"""
    code = str(variety or '').lower()
    if not code:
        return {'code': '', 'items': []}
    frame = _call('futures_inventory_em', symbol=code)
    items = []
    for row in _rows(frame)[:60]:
        items.append({
            'date': _stamp(row.get('日期')),
            'inventory': _text(row.get('库存'), 20),
            'change': _text(row.get('增减'), 20),
        })
    # 源数据时升时降 → 按日期**排序**成升序（最新在末尾 ✓）
    items.sort(key=lambda row: str(row.get('date') or ''))
    return {'code': code, 'items': items,
            'latest': items[-1] if items else None}


def fetch_basis(variety: str) -> dict[str, Any]:
    """现货基差（`futures_spot_price`，按品种代码大写匹配 ✓）"""
    code = str(variety or '').upper()
    import datetime as _dt
    today = _dt.date.today()
    rows: list[dict[str, Any]] = []
    for offset in (0, -1, -2, -3):
        day = (today + _dt.timedelta(days=offset)).strftime('%Y%m%d')
        try:
            rows = _rows(_call('futures_spot_price', date=day))
        except ProviderError:
            rows = []
        if rows:
            break
    for row in rows:
        if str(row.get('symbol') or '').upper() != code:
            continue
        return {
            'code': code, 'date': _stamp(row.get('date')),
            'spot_price': _text(row.get('spot_price'), 20),
            'near_contract': _text(row.get('near_contract'), 16),
            'near_price': _text(row.get('near_contract_price'), 20),
            'dominant_contract': _text(row.get('dominant_contract'), 16),
            'dominant_price': _text(row.get('dominant_contract_price'), 20),
            'near_basis': _text(row.get('near_basis'), 20),
            'dominant_basis': _text(row.get('dom_basis'), 20),
            'near_rate': _text(row.get('near_basis_rate'), 20),
            'dominant_rate': _text(row.get('dom_basis_rate'), 20),
        }
    return {'code': code, 'empty': True}


def fetch_profile(symbol: str) -> dict[str, Any]:
    """标的简介（股票走东财；期货用合约规则里的品种名 ✓）"""
    code = str(symbol or '')
    digits = ''.join(char for char in code if char.isdigit())
    if code and not variety_of(code) and len(digits) >= 6:
        # 主接口：东财个股资料（item/value 两列 ✓）
        try:
            rows = _rows(_call('stock_individual_info_em', symbol=digits))
            items = [{'label': _text(row.get('item'), 20),
                      'value': _text(row.get('value'), 60)}
                     for row in rows if row.get('item')]
            if items:
                return {'symbol': code, 'items': items}
        except ProviderError:
            pass                      # 主接口挂了 → 走备用 ✓
        # 备用接口：巨潮公司概况（★ v1.3.7-76：AkShare 1.18 把主接口改坏了，
        #          `stock_individual_info_em` 抛 Length mismatch ✗）
        try:
            rows = _rows(_call('stock_profile_cninfo', symbol=digits))
            row = rows[0] if rows else {}
            picks = [('公司名称', '公司名称'), ('英文名称', '英文名称'),
                     ('曾用简称', '曾用简称'), ('所属行业', '所属行业'),
                     ('所属市场', '所属市场'), ('入选指数', '入选指数'),
                     ('成立日期', '成立日期'), ('上市日期', '上市日期'),
                     ('主营业务', '主营业务'), ('经营范围', '经营范围'),
                     ('注册资金', '注册资金'), ('法人代表', '法人代表'),
                     ('官方网站', '官方网站'), ('电子邮箱', '电子邮箱'),
                     ('联系电话', '联系电话'), ('注册地址', '注册地址'),
                     ('办公地址', '办公地址'), ('邮政编码', '邮政编码')]
            items = [{'label': label, 'value': _text(row.get(key), 60)}
                     for key, label in picks if _text(row.get(key))]
            if items:
                return {'symbol': code, 'items': items,
                        'source': 'cninfo'}
        except ProviderError as error:
            return {'symbol': code, 'items': [],
                    'error': f'个股资料暂时取不到（{error}）'}
        return {'symbol': code, 'items': [], 'error': '个股资料暂时取不到'}
    variety = variety_of(code)
    if variety:
        contract = fetch_contract(variety)
        first = (contract.get('items') or [{}])[0]
        return {'symbol': code, 'variety': variety,
                'items': [{'label': '品种', 'value': first.get('variety') or ''},
                          {'label': '交易所', 'value': first.get(
                              'exchange') or ''},
                          {'label': '合约乘数', 'value': first.get(
                              'multiple') or ''},
                          {'label': '最小变动', 'value': first.get('tick') or ''}]}
    return {'symbol': code, 'items': []}


# ---------------------------------------------------------------- 股票（P2）
def is_stock(symbol: str) -> bool:
    """`SSE.600000` / `SZSE.000001` / `HK.00700` / `US.AAPL` 算股票 ✓"""
    head = str(symbol or '').split('.', 1)[0].upper()
    return head in ('SSE', 'SZSE', 'SH', 'SZ', 'HK', 'US', 'BSE')


def stock_code(symbol: str) -> str:
    """取纯数字代码（东财接口要 `600519`；港股 / 美股返回原尾巴 ✓）"""
    text = str(symbol or '')
    return text.split('.', 1)[1] if '.' in text else text


# ---------------------------------------------------------------- 股票 F10（第一版）
#: 东财 / 同花顺返回的“空值”写法（不能当成真实值 ✓）
_EMPTY_CELLS = ('-', '--', '…', '...', 'None', 'null', 'nan')


def _cell(value: Any, limit: int = 100) -> str:
    text = _text(value, limit)
    return '' if text in _EMPTY_CELLS else text


def _market_prefix(symbol: str) -> str:
    """`SSE.600000` / `SZSE.300489` / `SH.600000` → `SH` / `SZ` / `BJ` ✓"""
    head = str(symbol or '').split('.', 1)[0].upper()
    return {'SSE': 'SH', 'SH': 'SH', 'SZSE': 'SZ', 'SZ': 'SZ',
            'BSE': 'BJ', 'BJ': 'BJ', 'HK': 'HK', 'US': 'US'}.get(head, '')


def _em_symbol(symbol: str) -> str:
    """东财部分接口要 `sz300489`（小写市场前缀）✓"""
    prefix = _market_prefix(symbol)
    return f'{prefix}{stock_code(symbol)}'.lower() if prefix else stock_code(symbol)


def _market_code(symbol: str) -> str:
    """东财 F10 / 同花顺热榜要 `SZ300489`（大写）✓"""
    prefix = _market_prefix(symbol)
    return f'{prefix}{stock_code(symbol)}' if prefix else stock_code(symbol)


def _secu_code(symbol: str) -> str:
    """东财行情接口要 `300489.SZ` ✓"""
    prefix = _market_prefix(symbol)
    return f'{stock_code(symbol)}.{prefix}' if prefix else stock_code(symbol)


def _report_dates(limit: int = 6) -> list[str]:
    """最近几个报告期（`YYYYMMDD`，从新到旧）✓

    东财前十股东接口必须传日期；不同股票的披露进度不同，调用方会逐个尝试。
    """
    import datetime as _dt
    today = _dt.date.today()
    out: list[str] = []
    for year in (today.year, today.year - 1):
        for month, day in ((12, 31), (9, 30), (6, 30), (3, 31)):
            stamp = _dt.date(year, month, day)
            if stamp <= today:
                out.append(stamp.strftime('%Y%m%d'))
    return out[:limit]


def _table(title: str, rows: list[dict[str, Any]],
           columns: list[tuple[str, str]], limit: int = 12) -> dict[str, Any]:
    """统一表格结构：`columns` 是标题，`rows` 是二维字符串 ✓"""
    body: list[list[str]] = []
    for row in rows[:max(1, int(limit))]:
        body.append([_cell(row.get(key), 120) for key, _label in columns])
    return {'title': title,
            'columns': [label for _key, label in columns],
            'rows': body}


def _group(key: str, title: str, source: str, builder) -> dict[str, Any]:
    """F10 分组：单组失败只影响自己，不拖垮整个页面 ✓"""
    try:
        tables = builder() or []
        if not tables:
            return {'key': key, 'title': title, 'source': source,
                    'tables': [], 'note': '暂无可展示数据'}
        return {'key': key, 'title': title, 'source': source,
                'tables': tables}
    except Exception as error:                                # noqa: BLE001
        return {'key': key, 'title': title, 'source': source,
                'tables': [], 'error': _text(error, 180)}


def _try_rows(name: str, attempts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按参数逐个尝试（主要给“必须传报告期”的接口）✓"""
    for kwargs in attempts:
        try:
            rows = _rows(_call(name, **kwargs))
        except ProviderError:
            continue
        if rows:
            return rows
    return []


def fetch_stock_f10(symbol: str, limit: int = 12,
                    extra: bool = False) -> dict[str, Any]:
    """股票 F10 第一版：股东 / 经营 / 同行 / 研报 / 分红股本 / 题材关联 ✓

    返回结构只依赖标准库 + AkShare；每组单独降级，页面不会因为某个接口
    限流而整块空白。
    """
    code = stock_code(symbol)
    if not code:
        return {'symbol': symbol, 'groups': [],
                'error': '需要股票代码'}
    dates = _report_dates()
    em = _em_symbol(symbol)
    market = _market_code(symbol)
    secu = _secu_code(symbol)

    def holders() -> list[dict[str, Any]]:
        top = _try_rows('stock_gdfx_top_10_em',
                        [{'symbol': em, 'date': day} for day in dates[:3]])
        free = _try_rows('stock_gdfx_free_top_10_em',
                         [{'symbol': em, 'date': day} for day in dates[:3]])
        counts = _rows(_call('stock_zh_a_gdhs_detail_em', symbol=code))
        counts.sort(key=lambda row: str(row.get('股东户数统计截止日') or ''),
                    reverse=True)
        funds = _rows(_call('stock_fund_stock_holder', symbol=code))
        funds.sort(key=lambda row: str(row.get('截止日期') or ''), reverse=True)
        tables = []
        if top:
            tables.append(_table('前十大股东', top, [
                ('名次', '名次'), ('股东名称', '股东名称'),
                ('股份类型', '股份类型'), ('持股数', '持股数'),
                ('占总股本持股比例', '占总股本持股比例'),
                ('增减', '增减')], limit=limit))
        if free:
            tables.append(_table('前十大流通股东', free, [
                ('名次', '名次'), ('股东名称', '股东名称'),
                ('股东性质', '股东性质'), ('持股数', '持股数'),
                ('占总流通股本持股比例', '占总流通股本持股比例'),
                ('增减', '增减')], limit=limit))
        if counts:
            tables.append(_table('股东户数', counts, [
                ('股东户数统计截止日', '截止日'),
                ('股东户数-本次', '本次户数'),
                ('股东户数-增减', '增减'),
                ('股东户数-增减比例', '增减比例'),
                ('户均持股市值', '户均市值'),
                ('户均持股数量', '户均持股')], limit=min(limit, 10)))
        if funds:
            tables.append(_table('基金持仓（最新）', funds, [
                ('基金名称', '基金名称'), ('持仓数量', '持仓数量'),
                ('占流通股比例', '占流通股比例'),
                ('持股市值', '持股市值'), ('截止日期', '截止日期')],
                limit=min(limit, 10)))
        return tables

    def business() -> list[dict[str, Any]]:
        rows = _rows(_call('stock_zygc_em', symbol=market))
        if rows:
            latest = max(str(row.get('报告日期') or '') for row in rows)
            rows = [row for row in rows
                    if str(row.get('报告日期') or '') == latest]
        tables = []
        if rows:
            tables.append(_table('主营构成（最新报告期）', rows, [
                ('报告日期', '报告期'), ('分类类型', '分类'),
                ('主营构成', '主营构成'), ('主营收入', '主营收入'),
                ('收入比例', '收入比例'), ('主营利润', '主营利润'),
                ('毛利率', '毛利率')], limit=limit))
        intro = _rows(_call('stock_zyjs_ths', symbol=code))
        if intro:
            tables.append(_table('主营业务', intro, [
                ('主营业务', '主营业务'), ('产品类型', '产品类型'),
                ('产品名称', '产品名称')], limit=1))
        return tables

    def peers() -> list[dict[str, Any]]:
        out = []
        rows = _rows(_call('stock_zh_valuation_comparison_em', symbol=market))
        if rows:
            out.append(_table('估值对比', rows, [
                ('排名', '排名'), ('代码', '代码'), ('简称', '简称'),
                ('市盈率-TTM', 'PE-TTM'), ('市净率-MRQ', 'PB-MRQ'),
                ('PEG', 'PEG'), ('EV/EBITDA-24A', 'EV/EBITDA')],
                limit=min(limit, 10)))
        rows = _rows(_call('stock_zh_scale_comparison_em', symbol=market))
        if rows:
            out.append(_table('规模对比', rows, [
                ('代码', '代码'), ('简称', '简称'), ('总市值', '总市值'),
                ('总市值排名', '市值排名'), ('营业收入', '营业收入'),
                ('净利润', '净利润')], limit=min(limit, 10)))
        rows = _rows(_call('stock_zh_dupont_comparison_em', symbol=market))
        if rows:
            out.append(_table('杜邦分析', rows, [
                ('代码', '代码'), ('简称', '简称'),
                ('ROE-3年平均', 'ROE-3年'), ('净利率-3年平均', '净利率-3年'),
                ('权益乘数-3年平均', '权益乘数-3年')],
                limit=min(limit, 10)))
        rows = _rows(_call('stock_zh_growth_comparison_em', symbol=market))
        if rows:
            out.append(_table('成长性对比', rows, [
                ('代码', '代码'), ('简称', '简称'),
                ('基本每股收益增长率-3年复合', 'EPS-3年'),
                ('营业收入增长率-3年复合', '营收-3年'),
                ('净利润增长率-3年复合', '净利-3年')],
                limit=min(limit, 10)))
        return out

    def reports() -> list[dict[str, Any]]:
        out = []
        rows = _rows(_call('stock_research_report_em', symbol=code))
        if rows:
            out.append(_table('研究报告', rows, [
                ('日期', '日期'), ('报告名称', '报告名称'),
                ('机构', '机构'), ('东财评级', '评级'),
                ('2026-盈利预测-收益', '2026 EPS'),
                ('报告PDF链接', 'PDF')], limit=min(limit, 8)))
        rows = _rows(_call('stock_institute_recommend_detail', symbol=code))
        if rows:
            out.append(_table('机构评级', rows, [
                ('评级日期', '日期'), ('评级机构', '机构'),
                ('最新评级', '评级'), ('目标价', '目标价'),
                ('分析师', '分析师')], limit=min(limit, 10)))
        rows = _rows(_call('stock_profit_forecast_ths', symbol=code))
        if rows:
            out.append(_table('盈利预测（同花顺）', rows, [
                ('年度', '年度'), ('预测机构数', '机构数'),
                ('最小值', '最小'), ('均值', '均值'),
                ('最大值', '最大'), ('行业平均数', '行业平均')], limit=5))
        return out

    def dividends() -> list[dict[str, Any]]:
        out = []
        rows = _rows(_call('stock_fhps_detail_em', symbol=code))
        if rows:
            out.append(_table('分红送转', rows, [
                ('报告期', '报告期'),
                ('现金分红-现金分红比例描述', '分红方案'),
                ('现金分红-股息率', '股息率'),
                ('方案进度', '进度')], limit=min(limit, 10)))
        rows = _rows(_call('stock_dividend_cninfo', symbol=code))
        if rows:
            out.append(_table('历史分红', rows, [
                ('实施方案公告日期', '公告日'), ('分红类型', '类型'),
                ('派息比例', '派息'), ('送股比例', '送股'),
                ('转增比例', '转增'), ('股权登记日', '登记日'),
                ('除权日', '除权日')], limit=min(limit, 10)))
        rows = _rows(_call('stock_zh_a_gbjg_em', symbol=secu))
        if rows:
            out.append(_table('股本结构', rows, [
                ('变更日期', '变更日'), ('总股本', '总股本'),
                ('已流通股份', '已流通'), ('已上市流通A股', '流通A股'),
                ('变动原因', '变动原因')], limit=min(limit, 10)))
        return out

    def themes() -> list[dict[str, Any]]:
        out = []
        rows = _rows(_call('stock_hot_keyword_em', symbol=market))
        if rows:
            out.append(_table('核心题材 / 概念', rows, [
                ('时间', '时间'), ('概念名称', '概念'),
                ('概念代码', '代码'), ('热度', '热度')], limit=min(limit, 10)))
        rows = _rows(_call('stock_hot_rank_relate_em', symbol=market))
        if rows:
            out.append(_table('关联个股', rows, [
                ('时间', '时间'), ('相关股票代码', '股票代码'),
                ('涨跌幅', '涨跌幅')], limit=min(limit, 10)))
        return out

    def events() -> list[dict[str, Any]]:
        import datetime as _dt
        out = []
        # 公司大事：接口按日期返回全市场，取最近几天再按代码过滤 ✓
        today = _dt.date.today()
        hits: list[dict[str, Any]] = []
        for offset in range(0, 3):
            day = (today - _dt.timedelta(days=offset)).strftime('%Y%m%d')
            try:
                rows = _rows(_call('stock_gsrl_gsdt_em', date=day))
            except ProviderError:
                continue
            hits = [row for row in rows
                    if str(row.get('代码') or '').strip() == code]
            if hits:
                break
        if hits:
            out.append(_table('公司大事（最近）', hits, [
                ('交易日', '日期'), ('事件类型', '事件类型'),
                ('具体事项', '具体事项')], limit=min(limit, 10)))
        restricted = _rows(_call('stock_restricted_release_queue_em',
                                 symbol=code))
        if restricted:
            out.append(_table('限售解禁', restricted, [
                ('解禁时间', '解禁时间'), ('解禁股东数', '股东数'),
                ('解禁数量', '解禁数量'), ('实际解禁数量', '实际解禁'),
                ('占流通市值比例', '占流通市值'), ('限售股类型', '类型')],
                limit=min(limit, 10)))
        return out

    def lhb() -> list[dict[str, Any]]:
        dates = _rows(_call('stock_lhb_stock_detail_date_em', symbol=code))
        days = [str(row.get('交易日') or '').replace('-', '')
                for row in dates[:2]]
        out = []
        for day in days:
            for flag in ('买入', '卖出'):
                try:
                    rows = _rows(_call('stock_lhb_stock_detail_em',
                                       symbol=code, date=day, flag=flag))
                except ProviderError:
                    continue
                if not rows:
                    continue
                out.append(_table(f'{day} · {flag}席位', rows, [
                    ('交易营业部名称', '营业部'), ('买入金额', '买入金额'),
                    ('卖出金额', '卖出金额'), ('净额', '净额'),
                    ('类型', '上榜原因')], limit=min(limit, 8)))
        return out

    def fund_flow() -> list[dict[str, Any]]:
        market = _market_prefix(symbol).lower() or 'sz'
        try:
            rows = _rows(_call('stock_fund_flow_individual_hist_em',
                               symbol=code, market=market))
            if rows:
                return [_table('个股资金流向（历史）', rows, [
                    ('日期', '日期'), ('收盘价', '收盘'),
                    ('涨跌幅', '涨跌幅'),
                    ('主力净流入-净额', '主力净额'),
                    ('主力净流入-净占比', '主力占比'),
                    ('超大单净流入-净额', '超大单'),
                    ('大单净流入-净额', '大单'),
                    ('中单净流入-净额', '中单'),
                    ('小单净流入-净额', '小单')], limit=min(limit, 10))]
        except ProviderError:
            pass
        # 东财限流时退回同花顺全市场资金流（缓存后按代码筛）✓
        rows = _rows(_call('stock_fund_flow_individual_ths', symbol='即时'))
        hit = [row for row in rows
               if str(row.get('股票代码') or '') == code]
        if hit:
            return [_table('个股资金流向（同花顺）', hit, [
                ('股票简称', '简称'), ('最新价', '最新价'),
                ('涨跌幅', '涨跌幅'), ('换手率', '换手率'),
                ('流入资金', '流入'), ('流出资金', '流出'),
                ('净额', '净额'), ('成交额', '成交额')], limit=3)]
        return []

    def sentiment() -> list[dict[str, Any]]:
        out = []
        specs = [
            ('综合评分', 'stock_comment_detail_zhpj_lspf_em',
             [('交易日', '日期'), ('评分', '评分')]),
            ('用户关注指数', 'stock_comment_detail_scrd_focus_em',
             [('交易日', '日期'), ('用户关注指数', '关注指数')]),
            ('市场参与意愿', 'stock_comment_detail_scrd_desire_em',
             [('交易日期', '日期'), ('参与意愿', '参与意愿'),
              ('5日平均参与意愿', '5日均值'),
              ('参与意愿变化', '变化')]),
            ('机构参与度', 'stock_comment_detail_zlkp_jgcyd_em',
             [('交易日', '日期'), ('机构参与度', '机构参与度')]),
        ]
        for title, name, columns in specs:
            try:
                rows = _rows(_call(name, symbol=code))
            except ProviderError:
                continue
            if rows:
                out.append(_table(title, rows, columns,
                                  limit=min(limit, 10)))
        return out

    # 第一批（首屏较快）：股东 / 经营 / 同行 / 研报 / 分红 / 题材 ✓
    groups = [
        _group('holders', '股东研究', 'AkShare · 东方财富 / 巨潮', holders),
        _group('business', '经营分析', 'AkShare · 东方财富 / 同花顺', business),
        _group('peers', '同行比较', 'AkShare · 东方财富', peers),
        _group('reports', '研报 / 评级 / 盈利预测', 'AkShare · 东方财富 / 同花顺', reports),
        _group('dividends', '分红 / 股本', 'AkShare · 东方财富 / 巨潮', dividends),
        _group('themes', '题材 / 关联个股', 'AkShare · 东方财富', themes),
    ]
    # 第二批（事件 / 龙虎榜 / 资金 / 点评）：单独补丁，避免首屏等 30 秒 ✓
    if extra:
        groups += [
            _group('events', '公司大事 / 解禁', 'AkShare · 东方财富', events),
            _group('lhb', '龙虎榜单', 'AkShare · 东方财富', lhb),
            _group('fundflow', '资金流向', 'AkShare · 东方财富 / 同花顺', fund_flow),
            _group('sentiment', '智能点评', 'AkShare · 东方财富', sentiment),
        ]
    return {'symbol': symbol, 'source': 'akshare',
            'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
            'groups': groups}


def fetch_stock_financials(symbol: str, limit: int = 8) -> dict[str, Any]:
    """财务摘要（东财 `stock_financial_abstract`：指标 × 报告期 ✓）"""
    code = stock_code(symbol)
    if not code:
        return {'items': [], 'error': '需要股票代码'}
    frame = _call('stock_financial_abstract', symbol=code)
    rows = _rows(frame)
    if not rows:
        return {'items': [], 'periods': [], 'error': '该股票没有财务摘要'}
    periods: list[str] = [key for key in rows[0].keys()
                          if str(key)[:2].isdigit() or
                          str(key) in ('选项', '指标')]
    periods = [str(key) for key in periods if str(key) not in ('选项', '指标')]
    periods.sort(reverse=True)
    periods = periods[:max(1, min(int(limit or 8), 12))]
    items = []
    for row in rows:
        name = _text(row.get('指标'), 40)
        if not name:
            continue
        values = {period: _text(row.get(period), 24) for period in periods}
        # 东财用 `…` / `--` 表示缺失 → 统一成空串（别让模型当真值 ✓）
        values = {key: ('' if value in ('…', '...', '--', '-')
                        else value) for key, value in values.items()}
        if not any(values.values()):
            continue
        items.append({'name': name, 'values': values})
    return {'symbol': symbol, 'source': 'akshare',
            'periods': periods, 'items': items[:60]}


# ---------------------------------------------------------------- PIT 财务
#: 报告期 → 巨潮「预约披露」接口的期次名（`2026-09-30` → `2026三季`）✓
#: 接口的 `period` 只认这四个写法：`{年}一季` / `{年}半年报` / `{年}三季`
#: / `{年}年报`（见 akshare `stock_report_disclosure` 的 period_map）。
_PERIOD_LABEL: dict[int, str] = {
    3: '一季', 6: '半年报', 9: '三季', 12: '年报',
}

#: 法定披露截止日（推算兜底：`(月 → (当年最晚月, 日))`）✓
_PERIOD_DEADLINE: dict[int, tuple[int, int]] = {
    3: (4, 30), 6: (8, 31), 9: (10, 31), 12: (4, 30),   # 年报次年 4/30
}

#: 巨潮预约披露表（期次 → 全部股票行）：一次抓 5000 行，同一期次只抓一次 ✓
_DISCLOSURE_ROWS: dict[str, list[dict[str, Any]]] = {}


def report_period_label(period: Any) -> str:
    """`2026-09-30` / `2026/09/30` → `2026三季`；认不出 → 空串 ✓"""
    match = re.search(r'(\d{4})\D?(\d{2})\D?(\d{2})?', str(period or ''))
    if not match:
        return ''
    year, month = match.group(1), int(match.group(2))
    label = _PERIOD_LABEL.get(month)
    return f'{year}{label}' if label else ''


def report_deadline(period: Any) -> str:
    """法定披露截止日兜底（例 `2026-09-30` → `2026-10-31`）✓"""
    match = re.search(r'(\d{4})\D?(\d{2})\D?(\d{2})?', str(period or ''))
    if not match:
        return ''
    year, month = int(match.group(1)), int(match.group(2))
    deadline = _PERIOD_DEADLINE.get(month)
    if not deadline:
        return ''
    end_month, end_day = deadline
    if month == 12:
        year += 1                      # 年报 → 次年 4/30 ✓
    return f'{year:04d}-{end_month:02d}-{end_day:02d}'


def _disclosure_rows(label: str) -> list[dict[str, Any]]:
    """巨潮「预约披露」表（按期次缓存；失败 → 空表，不抛错 ✓）"""
    if label in _DISCLOSURE_ROWS:
        return _DISCLOSURE_ROWS[label]
    try:
        frame = _call('stock_report_disclosure', market='沪深京',
                      period=label)
    except ProviderError:
        frame = None
    rows = _rows(frame)
    if rows:                           # 失败不缓存（下次还能重试 ✓）
        _DISCLOSURE_ROWS[label] = rows
    return rows


def fetch_disclosure_dates(symbol: str, periods: list[Any]
                           ) -> dict[str, dict[str, Any]]:
    """每个报告期的**披露日**：`{期间: {'date', 'estimated', 'source'}}` ✓

    来源优先级：
      1. 巨潮「实际披露」日期（`source='cninfo'`，`estimated=False`）；
      2. 只有「首次预约」→ 用它（`source='schedule'`, `estimated=True`）；
      3. 都拿不到 → 法定截止日（`source='rule'`, `estimated=True`）。
    """
    code = stock_code(symbol)
    out: dict[str, dict[str, Any]] = {}
    for period in periods or []:
        key = str(period or '')
        if not key:
            continue
        label = report_period_label(key)
        hit: dict[str, Any] | None = None
        if code and label:
            for row in _disclosure_rows(label):
                # 只比代码列（`股票代码` = 600519）→ 不依赖后面的小工具 ✓
                if str(row.get('股票代码') or '').strip() == code:
                    hit = row
                    break
        actual = _stamp((hit or {}).get('实际披露'))
        schedule = _stamp((hit or {}).get('首次预约'))
        if actual:
            out[key] = {'date': actual[:10], 'estimated': False,
                        'source': 'cninfo'}
        elif schedule:
            out[key] = {'date': schedule[:10], 'estimated': True,
                        'source': 'schedule'}
        else:
            deadline = report_deadline(key)
            if deadline:
                out[key] = {'date': deadline, 'estimated': True,
                            'source': 'rule'}
    return out


def attach_disclosure(payload: dict[str, Any]) -> dict[str, Any]:
    """给财务摘要补上 `disclosure`（报告期 → 披露日）✓ 只读不改原 dict"""
    if not isinstance(payload, dict) or not payload.get('periods'):
        return dict(payload or {})
    if isinstance(payload.get('disclosure'), dict) and payload['disclosure']:
        return dict(payload)
    out = dict(payload)
    out['disclosure'] = fetch_disclosure_dates(
        str(payload.get('symbol') or ''), list(payload.get('periods') or []))
    return out


def apply_as_of(payload: dict[str, Any], as_of: Any) -> dict[str, Any]:
    """**point-in-time**：只留下 `as_of` 当天**已经披露**的报告期 ✓

    回测里最怕「用了当时还没公布的财报」；这里按披露日把未来的期次剔掉，
    并把剔掉的期次写进 `pit.dropped`（可审计）✓
    """
    out = dict(payload or {})
    day = _stamp(as_of)[:10]
    if not day:
        return out
    periods = [str(item) for item in (out.get('periods') or [])]
    disclosure = out.get('disclosure') if isinstance(
        out.get('disclosure'), dict) else {}
    kept: list[str] = []
    dropped: list[str] = []
    estimated: list[str] = []
    unknown: list[str] = []
    for period in periods:
        info = disclosure.get(period) if isinstance(disclosure, dict) else None
        date = _stamp((info or {}).get('date'))[:10]
        if not date:
            unknown.append(period)
            continue
        if date <= day:
            kept.append(period)
            if (info or {}).get('estimated'):
                estimated.append(period)
        else:
            dropped.append(period)
    items = []
    for item in out.get('items') or []:
        values = item.get('values') if isinstance(item, dict) else None
        if not isinstance(values, dict):
            continue
        trimmed = {period: values.get(period, '') for period in kept}
        items.append({**item, 'values': trimmed})
    out['periods'] = kept
    out['items'] = items
    out['pit'] = {'as_of': day, 'kept': kept, 'dropped': dropped,
                  'estimated': estimated, 'unknown': unknown,
                  'rule': '披露日 <= as_of 才保留（estimated=按预约/法定截止日推算）'}
    return out


def financials_as_of(symbol: str, as_of: Any = '', limit: int = 8
                     ) -> dict[str, Any]:
    """财务摘要 + 披露日 → 按 `as_of` 过滤（`as_of` 空 = 不过滤）✓"""
    payload = fetch_stock_financials(symbol, limit=limit)
    payload = attach_disclosure(payload)
    if str(as_of or '').strip():
        payload = apply_as_of(payload, as_of)
    return payload


def fetch_notices(symbol: str, limit: int = 40) -> dict[str, Any]:
    """公告（东财 `stock_notice_report`；接口较慢 → 由 service 缓存 ✓）"""
    import datetime as _dt
    code = stock_code(symbol)
    if not code:
        return {'items': [], 'error': '需要股票代码'}
    today = _dt.date.today()
    out: list[dict[str, Any]] = []
    for offset in range(0, 10):
        day = (today - _dt.timedelta(days=offset)).strftime('%Y%m%d')
        try:
            rows = _rows(_call('stock_notice_report', symbol='全部', date=day))
        except ProviderError:
            continue
        hit = [row for row in rows
               if str(row.get('代码') or '').strip() == code]
        if hit:
            for row in hit[:limit]:
                out.append({'date': _stamp(row.get('公告日期')),
                            'title': _text(row.get('公告标题'), 160),
                            'type': _text(row.get('公告类型'), 32),
                            'symbol': symbol})
            break
    return {'symbol': symbol, 'source': 'akshare', 'items': out}


# ---------------------------------------------------------------- 公告 / 财报 / 公司行动（B4）
def _row_value(row: dict[str, Any], *needles: str) -> str:
    """按列名包含关键词取第一个非空值（兼容接口列名变化）✓"""
    for needle in needles:
        target = str(needle).lower()
        for key, value in row.items():
            if target and target in str(key).lower():
                text = _cell(value, 160)
                if text:
                    return text
    return ''


def _row_has_code(row: dict[str, Any], code: str) -> bool:
    """行里带代码列时校验是否匹配；没代码列则放行（接口不提供代码）✓"""
    target = str(code or '').strip()
    if not target:
        return True
    tokens: list[str] = []
    for key, value in row.items():
        name = str(key).lower()
        if any(word in name for word in (
                '代码', 'code', 'symbol', '证券代码', '股票')):
            tokens.append(str(value if value is not None else '').strip())
    if not tokens:
        return True
    for token in tokens:
        if target == token or target in token or token.endswith(target):
            return True
    return False


def _try_endpoint(attempts: list[tuple[str, dict[str, Any]]]
                  ) -> tuple[list[dict[str, Any]], str]:
    """依次尝试 AkShare 接口 / 参数变体（失败 / 空行自动下一个）✓"""
    for api_name, kwargs in attempts:
        try:
            rows = _rows(_call(api_name, **kwargs))
        except (ProviderError, TypeError, ValueError):
            continue
        if rows:
            return rows, api_name
    return [], ''


def fetch_earnings(symbol: str, limit: int = 20) -> dict[str, Any]:
    """财报披露日期（预约 / 实际；A 股按代码过滤）✓"""
    text = str(symbol or '').strip()
    if not text or not is_stock(text):
        return {'symbol': text, 'source': 'earnings', 'items': []}
    head = text.split('.', 1)[0].upper()
    if head not in ('SSE', 'SZSE', 'SH', 'SZ', 'BSE'):
        return {'symbol': text, 'source': 'earnings', 'items': []}
    code = stock_code(text)
    periods = _report_dates(1)
    attempts: list[tuple[str, dict[str, Any]]] = [
        ('news_report_time_baidu', {}),
        ('news_report_time_baidu', {'symbol': code}),
    ]
    if periods:
        attempts.append(('stock_report_disclosure', {
            'market': '沪深京', 'period': periods[0]}))
    rows, api_name = _try_endpoint(attempts)
    out: list[dict[str, Any]] = []
    for row in rows:
        if not _row_has_code(row, code):
            continue
        actual = _row_value(row, '实际披露', '实际时间', '实际')
        planned = _row_value(row, '预约披露', '预约时间', '预约',
                             '披露时间', '披露日期')
        raw_date = actual or planned or _row_value(
            row, '日期', '时间', 'date')
        day = _stamp(raw_date)[:10]
        if not day:
            continue
        period = _row_value(row, '报告期', '财报类型', '类型', 'period')
        kind = _row_value(row, '财报类型', '类型')
        if kind and period and kind not in period:
            period = f'{period} {kind}'
        title = _row_value(row, '标题', '公告标题') or (
            f'{period or "财报"}{"已披露" if actual else "预约披露"}')
        out.append({
            'id': _hash('earnings', text, title, day),
            'date': day,
            'title': _text(title, 160),
            'summary': '实际披露' if actual else '预约披露',
            'type': '实际' if actual else '预约',
            'status': 'actual' if actual else 'plan',
            'period': _text(period, 32),
            'symbol': text,
            'source': ('百度股市通 · 财报日历'
                       if api_name == 'news_report_time_baidu'
                       else '交易所披露'),
            'source_id': 'earnings',
            'url': _row_value(row, '链接', 'url'),
        })
    out.sort(key=lambda item: item['date'], reverse=True)
    return {'symbol': text, 'source': 'earnings', 'items': out[:limit]}


def fetch_corporate_actions(symbol: str, limit: int = 20) -> dict[str, Any]:
    """公司行动：分红 / 送转 / 停牌（按标的）✓"""
    text = str(symbol or '').strip()
    if not text or not is_stock(text):
        return {'symbol': text, 'source': 'corporate_action', 'items': []}
    head = text.split('.', 1)[0].upper()
    code = stock_code(text)
    attempts: list[tuple[str, dict[str, Any]]] = []
    if head in ('SSE', 'SZSE', 'SH', 'SZ', 'BSE'):
        attempts.extend([
            ('stock_fhps_detail_em', {'symbol': code}),
            ('stock_dividend_cninfo', {'symbol': code}),
        ])
    elif head == 'HK':
        attempts.append(('stock_hk_fhpx_detail_ths', {'symbol': code}))
    attempts.append(('news_trade_notify_dividend_baidu', {}))
    rows, api_name = _try_endpoint(attempts)
    out: list[dict[str, Any]] = []

    def add_rows(items: list[dict[str, Any]], source: str) -> None:
        for row in items:
            if not _row_has_code(row, code):
                continue
            title = _row_value(row, '标题', '公告标题', '事件', '方案')
            if not title:
                parts = []
                cash = _row_value(row, '现金分红', '派息', '每股股利',
                                  '分红比例')
                bonus = _row_value(row, '送转', '送股', '转增')
                if cash:
                    parts.append(f'现金分红 {cash}')
                if bonus:
                    parts.append(f'送转 {bonus}')
                title = '；'.join(parts) or '公司行动'
            raw_type = _row_value(row, '类型', '类别', '方案进度')
            if '停牌' in raw_type or '停牌' in title:
                action_type = '停牌'
            elif any(word in title for word in ('送转', '送股', '转增')):
                action_type = '送转'
            else:
                action_type = '分红'
            date_text = _row_value(
                row, '除权除息日', '实施公告日', '公告日期', '日期',
                '时间', 'date')
            day = _stamp(date_text)[:10]
            if not day:
                continue
            out.append({
                'id': _hash('corporate_action', text, title, day,
                            action_type),
                'date': day,
                'title': _text(title, 160),
                'summary': raw_type,
                'type': action_type,
                'status': raw_type,
                'period': _row_value(row, '报告期', 'period'),
                'symbol': text,
                'source': source,
                'source_id': 'corporate_action',
                'url': _row_value(row, '链接', '网址', 'url'),
            })

    add_rows(rows, '东方财富 · 分红送配'
             if api_name in ('stock_fhps_detail_em', 'stock_dividend_cninfo')
             else '百度股市通 · 公司行动')
    if not out:
        try:
            suspend_rows = _rows(_call('news_trade_notify_suspend_baidu'))
        except (ProviderError, TypeError, ValueError):
            suspend_rows = []
        add_rows(suspend_rows, '百度股市通 · 停牌')
    # 同一标题 + 日期去重
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict[str, Any]] = []
    for item in out:
        key = (_title_key(item.get('title') or ''),
               str(item.get('date') or '')[:10],
               str(item.get('type') or ''))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    unique.sort(key=lambda item: item['date'], reverse=True)
    return {'symbol': text, 'source': 'corporate_action',
            'items': unique[:limit]}


_SEC_CIK_CACHE: dict[str, str] = {}


def _sec_headers() -> dict[str, str]:
    return {
        'User-Agent': os.environ.get(
            'MINIBT_SEC_USER_AGENT',
            'minibt-desk research contact@example.com'),
        'Accept-Encoding': 'gzip, deflate',
    }


def _sec_cik(ticker: str) -> str:
    key = str(ticker or '').strip().upper()
    if not key:
        return ''
    if key.isdigit():
        return key.zfill(10)
    if key in _SEC_CIK_CACHE:
        return _SEC_CIK_CACHE[key]
    payload = _http_json('https://www.sec.gov/files/company_tickers.json',
                         headers=_sec_headers())
    mapping: dict[str, str] = {}
    if isinstance(payload, dict):
        for row in payload.values():
            if not isinstance(row, dict):
                continue
            symbol = _text(row.get('ticker'), 16).upper()
            cik = row.get('cik_str') or row.get('cik')
            if symbol and cik not in (None, ''):
                try:
                    mapping[symbol] = str(int(cik)).zfill(10)
                except (TypeError, ValueError):
                    continue
    _SEC_CIK_CACHE.update(mapping)
    return _SEC_CIK_CACHE.get(key, '')


def fetch_sec_filings(symbol: str, limit: int = 20,
                      cik: str = '') -> dict[str, Any]:
    """SEC EDGAR 公告（US 股票；自动 ticker → CIK）✓"""
    text = str(symbol or '').strip()
    code = stock_code(text)
    resolved = str(cik or _sec_cik(code) or '').strip()
    if not resolved:
        raise ProviderError(f'SEC 找不到 {code} 的 CIK')
    resolved = resolved.zfill(10) if resolved.isdigit() else resolved
    payload = _http_json(
        f'https://data.sec.gov/submissions/CIK{resolved}.json',
        headers=_sec_headers())
    recent = (((payload.get('filings') or {}).get('recent') or {})
              if isinstance(payload, dict) else {})
    forms = recent.get('form') or []
    dates = recent.get('filingDate') or []
    accessions = recent.get('accessionNumber') or []
    docs = recent.get('primaryDocument') or []
    descriptions = recent.get('primaryDocDescription') or []
    cik_num = str(int(resolved)) if resolved.isdigit() else resolved
    out: list[dict[str, Any]] = []
    count = min(len(forms), len(dates), len(accessions),
                max(1, int(limit or 20)))
    for index in range(count):
        form = _text(forms[index], 24)
        day = _text(dates[index], 20)
        if not form or not day:
            continue
        accession = str(accessions[index] or '').replace('-', '')
        doc = str(docs[index] or '')
        description = _text(
            descriptions[index] if index < len(descriptions) else '', 120)
        url = (f'https://www.sec.gov/Archives/edgar/data/{cik_num}/'
               f'{accession}/{doc}' if accession and doc else '')
        out.append({
            'id': _hash('sec', text, form, day, accession),
            'date': _stamp(day),
            'title': _text(f'{form} · {description or "SEC filing"}', 160),
            'type': form,
            'summary': description,
            'symbol': text,
            'source': 'SEC EDGAR',
            'source_id': 'sec',
            'url': url,
        })
    return {'symbol': text, 'source': 'SEC EDGAR', 'items': out}


def fetch_announcements(symbol: str, limit: int = 40) -> dict[str, Any]:
    """按标的聚合公告：东财 + 巨潮 / HKEX / SEC ✓"""
    import datetime as _dt
    text = str(symbol or '').strip()
    if not text:
        return {'symbol': '', 'source': 'announcements', 'items': []}
    code = stock_code(text)
    head = text.split('.', 1)[0].upper()
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    if is_stock(text):
        try:
            base = fetch_notices(text, limit=limit)
            for row in base.get('items') or []:
                title = _text(row.get('title'), 160)
                if not title:
                    continue
                day = _stamp(row.get('date'))[:10]
                items.append({
                    'id': _hash('announcement', text, title, day),
                    'date': day,
                    'title': title,
                    'type': _text(row.get('type'), 32),
                    'summary': _text(row.get('type'), 32),
                    'symbol': text,
                    'source': '东方财富 · 公告',
                    'source_id': 'eastmoney_notice',
                    'url': '',
                })
        except Exception as error:                            # noqa: BLE001
            errors.append(f'eastmoney: {error}')
        if head in ('SSE', 'SZSE', 'SH', 'SZ', 'BSE'):
            today = _dt.date.today()
            start = (today - _dt.timedelta(days=30)).strftime('%Y%m%d')
            end = today.strftime('%Y%m%d')
            rows, api_name = _try_endpoint([
                ('stock_zh_a_disclosure_report_cninfo', {
                    'symbol': code, 'market': '沪深京',
                    'start_date': start, 'end_date': end}),
                ('stock_zh_a_disclosure_report_cninfo', {'symbol': code}),
            ])
            for row in rows[:limit]:
                if not _row_has_code(row, code):
                    continue
                title = _row_value(
                    row, '公告标题', '标题', '公告名称', 'title')
                if not title:
                    continue
                day = _stamp(_row_value(
                    row, '公告日期', '日期', 'date', '时间'))[:10]
                items.append({
                    'id': _hash('announcement', text, 'cninfo', title, day),
                    'date': day,
                    'title': _text(title, 160),
                    'type': _row_value(row, '公告类型', '类别', '类型'),
                    'summary': _row_value(row, '公告类型', '类别', '类型'),
                    'symbol': text,
                    'source': '巨潮资讯',
                    'source_id': 'cninfo',
                    'url': _row_value(row, '公告链接', '链接', '网址', 'url'),
                })
        elif head == 'HK':
            rows, _api = _try_endpoint([
                ('stock_hk_notice_em', {'symbol': code}),
                ('stock_hk_announcement_em', {'symbol': code}),
            ])
            for row in rows[:limit]:
                title = _row_value(row, '标题', '公告标题', '标题内容', 'title')
                if not title:
                    continue
                day = _stamp(_row_value(
                    row, '日期', '公告日期', '时间', 'date'))[:10]
                items.append({
                    'id': _hash('announcement', text, 'hkex', title, day),
                    'date': day,
                    'title': _text(title, 160),
                    'type': _row_value(row, '类型', '类别'),
                    'summary': _row_value(row, '类型', '类别'),
                    'symbol': text,
                    'source': 'HKEX 披露易',
                    'source_id': 'hkex',
                    'url': _row_value(row, '链接', '网址', 'url'),
                })
        elif head == 'US':
            try:
                sec = fetch_sec_filings(text, limit=limit)
                items.extend(sec.get('items') or [])
            except Exception as error:                        # noqa: BLE001
                errors.append(f'sec: {error}')
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict[str, Any]] = []
    for item in items:
        key = (_title_key(item.get('title') or ''),
               str(item.get('date') or '')[:10],
               str(item.get('type') or ''))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    unique.sort(key=lambda item: str(item.get('date') or ''), reverse=True)
    return {'symbol': text, 'source': 'announcements',
            'items': unique[:limit], 'errors': errors}


def _http_text(url: str, *, timeout: float = 10.0,
               max_bytes: int = 262144) -> str:
    """抓取网页 / JSON 文本（限速；max_bytes 保证有界）✓"""
    import urllib.request as _request
    target = str(url or '').strip()
    if not target:
        raise ProviderError('空链接')
    _throttle()
    request = _request.Request(target, headers={
        'User-Agent': 'Mozilla/5.0 (compatible; minibt-desk/1.0)',
        'Accept': 'text/html,application/xhtml+xml,application/json,'
                  'text/plain,*/*',
    })
    try:
        with _request.urlopen(request, timeout=timeout) as response:
            data = response.read(max_bytes)
            charset = response.headers.get_content_charset() or 'utf-8'
    except Exception as error:                               # noqa: BLE001
        raise ProviderError(
            f'正文抓取失败：{type(error).__name__}: {error}') from error
    try:
        return data.decode(charset, errors='ignore')
    except Exception:                                        # noqa: BLE001
        return data.decode('utf-8', errors='ignore')


def extract_article_text(raw: Any, *, limit: int = 4000) -> dict[str, Any]:
    """HTML / JSON / 纯文本 → 正文（去标签 / 截断 / 有界）✓"""
    import html as _html
    import json as _json
    import re as _re
    text = str(raw or '')
    title = ''
    body = text
    stripped = text.lstrip()
    if stripped.startswith('{') or stripped.startswith('['):
        try:
            payload = _json.loads(stripped)
            if isinstance(payload, dict):
                title = _text(payload.get('title')
                              or payload.get('headline'), 160)
                content = (payload.get('content') or payload.get('text')
                           or payload.get('body') or payload.get('summary'))
                if isinstance(content, list):
                    content = ' '.join(str(item) for item in content)
                body = str(content or '')
            elif isinstance(payload, list):
                parts = []
                for item in payload:
                    if isinstance(item, dict):
                        parts.append(str(item.get('content')
                                         or item.get('text') or ''))
                    else:
                        parts.append(str(item))
                body = ' '.join(parts)
        except Exception:                                    # noqa: BLE001
            body = text
    else:
        match = _re.search(r'<title[^>]*>(.*?)</title>', text,
                           _re.I | _re.S)
        if match:
            title = _html.unescape(_re.sub(r'<[^>]+>', '',
                                            match.group(1))).strip()[:160]
        body = _re.sub(r'<head[^>]*>.*?</head>', ' ', text,
                       flags=_re.I | _re.S)
        body = _re.sub(
            r'<(script|style|noscript)[^>]*>.*?</\1>', ' ', body,
            flags=_re.I | _re.S)
        body = _re.sub(
            r'<(br|/p|/div|/li|/h[1-6]|/tr)[^>]*>', '\n', body,
            flags=_re.I)
        body = _re.sub(r'<[^>]+>', ' ', body)
        body = _html.unescape(body)
        body = _re.sub(r'[ \t\r\f\v]+', ' ', body)
        body = _re.sub(r'\n\s*\n+', '\n', body).strip()
    body = str(body or '').strip()
    cap = max(1, int(limit or 4000))
    return {'title': title, 'content': body[:cap],
            'truncated': len(body) > cap, 'length': len(body)}


def fetch_article(url: str, *, limit: int = 4000) -> dict[str, Any]:
    """按需抓取原文正文（调用方负责缓存 / 截断）✓"""
    raw = _http_text(url)
    parsed = extract_article_text(raw, limit=limit)
    return {'url': str(url or ''), **parsed}


# ---------------------------------------------------------------- 多源合并 / 去重
def _title_key(text: str) -> str:
    """标题归一化 key（去括号标签 / 空格 / 标点 → 同一件事只留一条 ✓）"""
    raw = str(text or '')
    # ★ 「【重磅】央行降准」→「央行降准」：各家前缀标签不同，别因此重复 ✓
    import re as _re
    raw = _re.sub(r'[【\[][^】\]]{0,12}[】\]]', '', raw)
    for token in ('【', '】', '[', ']', '（', '）', '(', ')', '：', ':',
                  '，', ',', '。', '.', '！', '!', '？', '?', '、', ' ',
                  '\u3000', '\n'):
        raw = raw.replace(token, '')
    return raw[:40]


def dedupe_news(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按标题去重（保留**来源更权威 / 更早出现**的那条 ✓）"""
    seen: dict[str, dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for item in items:
        key = _title_key(item.get('title') or item.get('summary') or '')
        if not key:
            continue
        if key in seen:
            # 同一件事：补上缺的 url / 摘要（信息更全 ✓）
            kept = seen[key]
            for field in ('summary', 'url', 'published', 'source'):
                if not kept.get(field) and item.get(field):
                    kept[field] = item[field]
            continue
        seen[key] = item
        out.append(item)
    return out


def merge_news(*groups: list[dict[str, Any]],
               limit: int = 40) -> list[dict[str, Any]]:
    """合并多源 → 去重 → 按时间倒序（没时间的排在后 ✓）"""
    rows: list[dict[str, Any]] = []
    for group in groups:
        rows.extend(group or [])
    merged = dedupe_news(rows)
    merged.sort(key=lambda item: str(
        item.get('published') or ''), reverse=True)
    return merged[:max(1, int(limit or 40))]


def _keyword_hit(item: dict[str, Any], keywords: list[str]) -> bool:
    text = f"{item.get('title') or ''} {item.get('summary') or ''}"
    return any(word and word in text for word in keywords)


def fetch_market_news(limit: int = 60) -> list[dict[str, Any]]:
    """全市场要闻：**财新 + 同花顺**（合并去重 ✓ v1.3.7-70）"""
    groups: list[list[dict[str, Any]]] = []
    try:
        for row in _rows(_call('stock_news_main_cx'))[:limit]:
            url = str(row.get('url') or '')
            # 财新没有时间字段 → 从 URL 里取日期（`/2026-11-10/`）
            import re as _re
            match = _re.search(r'/(\d{4}-\d{2}-\d{2})/', url)
            groups.append([_news_item(
                'market', '', title=row.get('summary'),
                summary=row.get('summary'), source='财新', url=url,
                published=(match.group(1) + ' 00:00') if match else '')])
    except ProviderError:
        pass
    try:
        items = []
        for row in _rows(_call('stock_info_global_ths'))[:limit]:
            items.append(_news_item(
                'market', '', title=row.get('标题') or row.get('内容'),
                summary=row.get('内容'), source='同花顺',
                url=row.get('链接'), published=row.get('发布时间')))
        groups.append(items)
    except ProviderError:
        pass
    if not groups:
        return fetch_news('flash', limit=limit)
    return merge_news(*groups, limit=limit)


def fetch_symbol_news(symbol: str, name: str = '',
                      variety: str = '', kind: str = 'stock',
                      limit: int = 20) -> list[dict[str, Any]]:
    """**单个标的**的资讯：专属源 + 全市场按关键词匹配（合并去重 ✓）

    * 股票：东财个股新闻 + 全市场（财新/同花顺）里标题含**名称 / 代码**的；
    * 期货：上期能源新闻 + 全市场里含**品种名 / 合约代码**的。
    """
    code = stock_code(symbol) if kind == 'stock' else ''
    keywords = [word for word in (name, code, variety,
                                  symbol.split('.', 1)[-1]) if word]
    # ★ 期货常用「沪银 / 沪金」写法（白银→沪银、黄金→沪金、铜→沪铜）
    #   取品种名**最后一个字**加「沪」→ 扩大召回 ✓
    if variety:
        keywords.append('沪' + variety[-1])
    own: list[dict[str, Any]] = []
    if kind == 'stock' and code:
        try:
            for row in _rows(_call('stock_news_em', symbol=code))[:limit]:
                own.append(_news_item(
                    'symbol', code,
                    title=row.get('新闻标题') or row.get('关键词'),
                    summary=row.get('新闻内容'),
                    source=row.get('文章来源') or '东方财富',
                    url=row.get('新闻链接'), published=row.get('发布时间')))
        except ProviderError:
            pass
    elif kind == 'futures':
        try:
            for row in _rows(_call('futures_news_shmet'))[:limit]:
                own.append(_news_item(
                    'futures', '', title=row.get('内容'),
                    summary=row.get('内容'), source='上期能源',
                    url='', published=row.get('发布时间')))
        except ProviderError:
            pass
    market = [item for item in fetch_market_news(limit=80)
              if _keyword_hit(item, keywords)] if keywords else []
    flash = []
    if keywords:
        try:
            for item in _global_news('sina', 60):
                if _keyword_hit(item, keywords):
                    flash.append(item)
        except ProviderError:
            pass
    return merge_news(own, market, flash, limit=limit)
