"""F10 第一版：分组归一化 + 后台补丁 + 缓存 ✓"""
from __future__ import annotations

from minibt.desk.info import cache, providers, service


class FakeFrame:
    def __init__(self, rows):
        self.rows = list(rows)

    def __len__(self):
        return len(self.rows)

    def to_dict(self, orient='records'):
        assert orient == 'records'
        return [dict(row) for row in self.rows]


def _fake_call(name, **kwargs):
    data = {
        'stock_gdfx_top_10_em': [
            {'名次': '1', '股东名称': '测试股东', '股份类型': 'A股',
             '持股数': '100', '占总股本持股比例': '10.0', '增减': '不变'}],
        'stock_gdfx_free_top_10_em': [
            {'名次': '1', '股东名称': '流通股东', '股东性质': '投资公司',
             '持股数': '80', '占总流通股本持股比例': '8.0', '增减': '不变'}],
        'stock_zh_a_gdhs_detail_em': [
            {'股东户数统计截止日': '2026-09-30',
             '股东户数-本次': '1000', '股东户数-增减': '-10',
             '股东户数-增减比例': '-1.0', '户均持股市值': '20',
             '户均持股数量': '30'}],
        'stock_fund_stock_holder': [
            {'基金名称': '测试基金', '持仓数量': '5',
             '占流通股比例': '1.0', '持股市值': '100',
             '截止日期': '2026-09-30'}],
        'stock_zygc_em': [
            {'股票代码': '600519', '报告日期': '2026-06-30',
             '分类类型': '按产品分类', '主营构成': '产品A',
             '主营收入': '100', '收入比例': '1.0',
             '主营利润': '20', '毛利率': '20%'}],
        'stock_zyjs_ths': [
            {'股票代码': '600519', '主营业务': '主营测试',
             '产品类型': '产品A', '产品名称': '产品A'}],
        'stock_zh_valuation_comparison_em': [
            {'排名': '1/2', '代码': '600519', '简称': '测试',
             '市盈率-TTM': '20', '市净率-MRQ': '5', 'PEG': '1',
             'EV/EBITDA-24A': '10'}],
        'stock_zh_scale_comparison_em': [
            {'代码': '600519', '简称': '测试', '总市值': '100',
             '总市值排名': '1', '营业收入': '50', '净利润': '10'}],
        'stock_zh_dupont_comparison_em': [
            {'代码': '600519', '简称': '测试', 'ROE-3年平均': '10',
             '净利率-3年平均': '5', '权益乘数-3年平均': '2'}],
        'stock_zh_growth_comparison_em': [
            {'代码': '600519', '简称': '测试',
             '基本每股收益增长率-3年复合': '1',
             '营业收入增长率-3年复合': '2',
             '净利润增长率-3年复合': '3'}],
        'stock_research_report_em': [
            {'日期': '2026-11-01', '报告名称': '研报',
             '机构': '机构A', '东财评级': '买入',
             '2026-盈利预测-收益': '1.0', '报告PDF链接': 'https://x'}],
        'stock_institute_recommend_detail': [
            {'评级日期': '2026-11-01', '评级机构': '机构A',
             '最新评级': '买入', '目标价': '10', '分析师': '张三'}],
        'stock_profit_forecast_ths': [
            {'年度': '2026', '预测机构数': '2', '最小值': '1',
             '均值': '1.2', '最大值': '1.5', '行业平均数': '1.1'}],
        'stock_fhps_detail_em': [
            {'报告期': '2025-12-31',
             '现金分红-现金分红比例描述': '10派1元',
             '现金分红-股息率': '0.01', '方案进度': '实施分配'}],
        'stock_dividend_cninfo': [
            {'实施方案公告日期': '2026-05-01', '分红类型': '年度分红',
             '派息比例': '1', '送股比例': '', '转增比例': '',
             '股权登记日': '2026-05-10', '除权日': '2026-05-11'}],
        'stock_zh_a_gbjg_em': [
            {'变更日期': '2026-06-30', '总股本': '100',
             '已流通股份': '80', '已上市流通A股': '80',
             '变动原因': '定期报告'}],
        'stock_hot_keyword_em': [
            {'时间': '2026-12-11', '概念名称': '测试概念',
             '概念代码': 'BK0001', '热度': '10'}],
        'stock_hot_rank_relate_em': [
            {'时间': '2026-12-11', '相关股票代码': 'SZ000001',
             '涨跌幅': '1.2'}],
        'stock_gsrl_gsdt_em': [
            {'代码': '600519', '交易日': '2026-12-11',
             '事件类型': '回购', '具体事项': '测试事项'}],
        'stock_restricted_release_queue_em': [
            {'解禁时间': '2026-12-20', '解禁股东数': '2',
             '解禁数量': '100', '实际解禁数量': '80',
             '占流通市值比例': '1.0', '限售股类型': '定增'}],
        'stock_lhb_stock_detail_date_em': [
            {'交易日': '2026-11-04'}],
        'stock_lhb_stock_detail_em': [
            {'交易营业部名称': '测试营业部', '买入金额': '100',
             '卖出金额': '20', '净额': '80', '类型': '涨幅榜'}],
        'stock_fund_flow_individual_hist_em': [
            {'日期': '2026-12-10', '收盘价': '10', '涨跌幅': '1',
             '主力净流入-净额': '100', '主力净流入-净占比': '1',
             '超大单净流入-净额': '50', '大单净流入-净额': '20',
             '中单净流入-净额': '10', '小单净流入-净额': '20'}],
        'stock_comment_detail_zhpj_lspf_em': [
            {'交易日': '2026-12-10', '评分': '80'}],
        'stock_comment_detail_scrd_focus_em': [
            {'交易日': '2026-12-10', '用户关注指数': '70'}],
        'stock_comment_detail_scrd_desire_em': [
            {'交易日期': '2026-12-10', '参与意愿': '60',
             '5日平均参与意愿': '58', '参与意愿变化': '2'}],
        'stock_comment_detail_zlkp_jgcyd_em': [
            {'交易日': '2026-12-10', '机构参与度': '50'}],
    }
    return FakeFrame(data.get(name, []))


def test_fetch_stock_f10_groups_and_tables(monkeypatch):
    monkeypatch.setattr(providers, '_call', _fake_call)
    data = providers.fetch_stock_f10('SSE.600519', limit=2, extra=True)
    groups = {item['key']: item for item in data['groups']}
    assert set(groups) == {'holders', 'business', 'peers',
                           'reports', 'dividends', 'themes',
                           'events', 'lhb', 'fundflow', 'sentiment'}
    assert groups['holders']['tables'][0]['rows'][0][1] == '测试股东'
    assert groups['business']['tables'][0]['rows'][0][2] == '产品A'
    assert groups['reports']['tables'][0]['rows'][0][1] == '研报'
    assert groups['themes']['tables'][0]['rows'][0][1] == '测试概念'
    assert groups['events']['tables'][0]['rows'][0][1] == '回购'
    assert groups['lhb']['tables'][0]['rows'][0][0] == '测试营业部'
    assert groups['fundflow']['tables'][0]['rows'][0][1] == '10'
    assert groups['sentiment']['tables'][0]['rows'][0][1] == '80'
    assert not any(item.get('error') for item in data['groups'])


def test_stock_f10_is_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, 'DB_FILE', str(tmp_path / 'info.db'))
    calls = []
    monkeypatch.setattr(providers, 'akshare_info',
                        lambda: {'installed': True, 'version': '1.20.76'})
    monkeypatch.setattr(providers, 'fetch_stock_f10',
                        lambda symbol, extra=False: calls.append(symbol) or {
                            'symbol': symbol, 'groups': []})
    assert service.stock_f10('SSE.600519')['groups'] == []
    assert service.stock_f10('SSE.600519')['groups'] == []
    assert calls == ['SSE.600519']
