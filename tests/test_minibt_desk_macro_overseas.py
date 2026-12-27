# coding: utf-8
"""海外宏观 / 央行数据扩容（区域 · 类别 · 接口回退链）✓

2026-12-26：
* 新增 加拿大 / 澳洲 / 瑞士 央行利率 + 各国 CPI / GDP / 失业率 / 核心 CPI；
* `m2` 的主接口 `macro_china_money_supply` 在 AkShare 1.20.70 **已被删** →
  改成候选链（`_em` / `_sina`），并盯住「候选链里至少有一个接口真的存在」；
* 长表接口（`date / item / value`，例 城镇调查失业率）用 `where` 精确挑一条 ✓
"""
from __future__ import annotations

import pytest

from minibt.desk import tools
from minibt.desk.info import cache, providers


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path, monkeypatch):
    """★ 每个用例用**自己的**缓存 DB（否则后台线程会把真实 cache 覆盖掉 ✗）"""
    from minibt.desk import user_prefs
    monkeypatch.setattr(cache, 'DB_FILE', str(tmp_path / 'info.db'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    yield


# ------------------------------------------------------------------ 序列目录
def test_every_series_has_region_and_kind():
    assert len(providers.MACRO_SERIES) >= 30
    for key, spec in providers.MACRO_SERIES.items():
        assert spec.get('region') in providers.MACRO_REGIONS, key
        assert spec.get('kind') in providers.MACRO_KINDS, key
        assert spec.get('name') and spec.get('api'), key


def test_overseas_central_banks_present():
    for key in ('jp_rate', 'uk_rate', 'ca_rate', 'au_rate', 'ch_rate'):
        assert key in providers.CB_RATE_KEYS, key
        assert providers.MACRO_SERIES[key]['kind'] == 'rate'
        assert providers.MACRO_SERIES[key]['region'] in (
            'jp', 'uk', 'ca', 'au', 'ch')
    # 海外 CPI / GDP / 失业率（新加的）
    for key in ('us_cpi', 'ch_cpi', 'au_cpi', 'ca_cpi', 'uk_core_cpi',
                'jp_core_cpi', 'uk_gdp_yoy', 'ch_gdp_yoy', 'ca_gdp_mom',
                'uk_unemp', 'jp_unemp', 'ca_unemp', 'au_unemp',
                'cn_unemp', 'cn_cb_balance'):
        assert key in providers.MACRO_SERIES, key
    assert providers.MACRO_SERIES['cn_unemp']['where'] == {
        'item': '全国城镇调查失业率'}


def test_macro_series_meta_rows():
    meta = {row['key']: row for row in providers.macro_series_meta()}
    assert meta['ca_rate']['region_label'] == '加拿大'
    assert meta['ca_rate']['kind_label'] == '央行利率'
    assert meta['cpi']['region_label'] == '中国'
    assert meta['gdp']['kind_label'] == 'GDP'


def test_candidate_chain_and_m2_fallback():
    chain = providers.macro_candidates(providers.MACRO_SERIES['m2'])
    apis = [item['api'] for item in chain]
    assert apis[0] == 'macro_china_money_supply'
    assert 'macro_china_money_supply_em' in apis
    # 主接口 / 备用接口的列名可以各自不同 ✓
    assert chain[1]['period'] == '月份'
    assert chain[1]['value'] == '货币和准货币(M2)-同比增长'
    # 只有主接口的序列 → 候选链长度 1
    assert len(providers.macro_candidates(
        providers.MACRO_SERIES['ca_rate'])) == 1


def test_akshare_has_at_least_one_api_per_series():
    """候选链里**至少一个**接口真的存在（AkShare 改名 / 删接口会直接红 ✓）"""
    ak = pytest.importorskip('akshare')
    missing = []
    for key, spec in providers.MACRO_SERIES.items():
        cands = providers.macro_candidates(spec)
        if not any(hasattr(ak, item['api']) for item in cands):
            missing.append((key, [item['api'] for item in cands]))
    assert missing == [], f'这些序列的接口都不存在了：{missing}'
    # 主接口确实没了的那些必须**有备用**（例 m2）
    for key, spec in providers.MACRO_SERIES.items():
        if hasattr(ak, str(spec['api'])):
            continue
        assert len(providers.macro_candidates(spec)) > 1, (
            f'{key} 主接口已不存在，但没有备用接口')


# ------------------------------------------------------------------ 解析
def test_fetch_macro_falls_back_to_alt(monkeypatch):
    calls: list[str] = []

    def fake_call(name, *args, **kwargs):
        calls.append(name)
        if name == 'macro_china_money_supply':
            raise providers.ProviderError('接口不存在')
        return _Frame([{'月份': '2026年10月份',
                        '货币和准货币(M2)-同比增长': 7.5},
                       {'月份': '2026年11月份',
                        '货币和准货币(M2)-同比增长': 7.1}])

    monkeypatch.setattr(providers, '_call', fake_call)
    rows = providers.fetch_macro(['m2'], limit=5)
    assert calls[:2] == ['macro_china_money_supply',
                         'macro_china_money_supply_em']
    row = rows[0]
    assert row['api'] == 'macro_china_money_supply_em'   # 用了备用接口 ✓
    assert row['region'] == 'cn' and row['kind'] == 'money'
    assert [item[1] for item in row['points']] == [7.5, 7.1]
    assert row['latest'] == ['2026年11月份', 7.1]


def test_fetch_macro_survives_all_candidates_failing(monkeypatch):
    def boom(name, *args, **kwargs):
        raise providers.ProviderError('网络不通')

    monkeypatch.setattr(providers, '_call', boom)
    row = providers.fetch_macro(['ca_rate'], limit=3)[0]
    assert row['points'] == [] and row['api'] == ''
    assert row['latest'] is None


def test_period_key_handles_compact_yyyymm():
    assert providers._period_key('201801') == (2018, 1)
    assert providers._period_key('202611') == (2026, 11)
    assert providers._period_key('2026年11月份') == (2026, 11)
    assert providers._period_key('2026-12-01') == (2026, 12)
    assert providers._period_key('不是日期') is None


def test_where_filter_for_long_tables():
    rows = [
        {'date': '202611', 'item': '全国城镇调查失业率 ', 'value': '5.1'},
        {'date': '202610', 'item': '全国城镇调查失业率 ', 'value': '5.0'},
        {'date': '202611', 'item': '全国城镇25—59岁劳动力失业率 ', 'value': '4.4'},
    ]
    points = providers._macro_points(
        rows, 'date', 'value', {'item': '全国城镇调查失业率'})
    assert [item[1] for item in points] == [['202610', 5.0], ['202611', 5.1]]
    # 不传 where → 三条都在（长表不去重，交给调用方挑 ✓）
    assert len(providers._macro_points(rows, 'date', 'value')) == 3


# ------------------------------------------------------------------ 工具
def test_desk_macro_tool_groups_and_filters():
    payload = tools.call('desk_macro', {'action': 'groups'}, desk=object())
    assert '"ok": true' in payload
    assert 'ca_rate' in payload and '央行利率' in payload
    # kind / region 过滤（不联网：只筛 names）
    filtered = tools.call('desk_macro', {'action': 'groups',
                                         'kind': 'rate'}, desk=object())
    assert 'jp_rate' in filtered
    # 不存在的 kind → 明确报错（不静默返回空）
    bad = tools.call('desk_macro', {'kind': 'nope'}, desk=object())
    assert 'nope' in bad and '没有匹配的序列' in bad


def _fake_cache(monkeypatch, rows, fresh=True, spawn=None, fetched=0.0):
    """把宏观快照换成给定 rows（不联网 ✓）

    ★ 2026-12-26：宏观改成**按需补齐**后，每行带 `at`（抓取时刻）→ 行新鲜
      就不用再抓；老缓存没有 `at` 时按快照的 `fetched` 算 ✓
    """
    from minibt.desk.info import cache, service
    monkeypatch.setattr(
        cache, 'load_snapshot',
        lambda key: {'payload': rows, 'fetched': fetched})
    monkeypatch.setattr(cache, 'snapshot_fresh', lambda key, kind: fresh)
    calls: list[tuple] = []
    monkeypatch.setattr(
        service, '_spawn',
        lambda key, work, done=None: calls.append((key, )) or (
            spawn(key, work, done) if spawn else None))
    monkeypatch.setattr(providers, 'akshare_info',
                        lambda: {'installed': True, 'version': 'test'})
    return service, calls


def test_service_macro_filters_by_names(monkeypatch):
    rows = [
        {'key': 'cpi', 'name': 'CPI', 'points': [], 'latest': None},
        {'key': 'm2', 'name': 'M2', 'points': [], 'latest': None},
        {'key': 'ca_rate', 'name': '加拿大央行利率', 'points': [],
         'latest': None},
    ]
    service, calls = _fake_cache(monkeypatch, rows)
    # 只要 cpi / ca_rate → 只回两条（以前是把整份快照都吐出来 ✗）
    data = service.macro(['cpi', 'ca_rate'])
    assert [row['key'] for row in data['items']] == ['cpi', 'ca_rate']
    assert data['count'] == 2
    assert data['filtered'] == ['ca_rate', 'cpi']
    # 32 条序列里只缓存了 3 条 → 判「不新鲜」，要后台补抓 ✓
    assert data['stale'] is True
    assert len(data['missing']) == len(providers.macro_names()) - 3
    assert calls and calls[0][0] == 'macro'


def test_service_macro_fresh_when_all_series_cached(monkeypatch):
    import time
    now = time.time()
    rows = [{'key': key, 'name': key, 'points': [], 'latest': None,
             'at': now} for key in providers.macro_names()]
    service, calls = _fake_cache(monkeypatch, rows)
    data = service.macro()
    assert data['stale'] is False and data['missing'] == []
    assert data['pending'] == []
    assert calls == []                       # 齐了且没过期 → 不再补抓 ✓
    assert data['count'] == len(rows)


def test_service_macro_only_fetches_missing_or_stale(monkeypatch):
    """★ 按需补齐：只抓「没有的 + 过期的」，不是每次全量 31 条 ✓"""
    import time
    now = time.time()
    stale = now - 48 * 3600                      # 过期（TTL 12h）
    rows = [{'key': 'cpi', 'name': 'CPI', 'points': [], 'latest': None,
             'at': now},
            {'key': 'm2', 'name': 'M2', 'points': [], 'latest': None,
             'at': stale}]
    seen: list = []
    service, calls = _fake_cache(monkeypatch, rows, fetched=now)

    def fake_fetch(names, limit):
        seen.append(list(names or []))
        return [{'key': name, 'name': name, 'points': [], 'latest': None}
                for name in (names or [])]

    monkeypatch.setattr(providers, 'fetch_macro', fake_fetch)

    def run(key, work, done=None):
        work()

    service, calls = _fake_cache(monkeypatch, rows, fetched=now, spawn=run)
    data = service.macro()                       # 全量请求
    # cpi 还新鲜 → 不抓；m2 过期 + 其余 29 条都没有 → 只抓这 30 条 ✓
    assert 'cpi' not in seen[0] and 'm2' in seen[0]
    assert len(seen[0]) == len(providers.macro_names()) - 1
    assert data['stale'] is True


def test_service_macro_refresh_only_wanted(monkeypatch):
    """只要 2 条 → 后台就只抓这 2 条（不是全量 31 条 ✓）"""
    seen: list = []

    def fake_fetch(names, limit):
        seen.append((list(names or []), limit))
        return [{'key': name, 'name': name, 'points': [], 'latest': None}
                for name in (names or [])]

    monkeypatch.setattr(providers, 'fetch_macro', fake_fetch)

    def run(key, work, done=None):
        work()

    service, calls = _fake_cache(monkeypatch, [], spawn=run)
    service.macro(['cpi', 'ca_rate'], limit=4)
    assert seen == [(['cpi', 'ca_rate'], 4)]


class _Frame:
    """最小 DataFrame 替身（`_rows()` 只用 `len()` + `to_dict('records')`）"""

    def __init__(self, rows: list[dict]):
        self._rows = rows

    def __len__(self) -> int:
        return len(self._rows)

    def to_dict(self, kind: str = 'records') -> list[dict]:
        return list(self._rows)
