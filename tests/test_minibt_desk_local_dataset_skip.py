"""本地数据集名字不订阅在线行情（消除 `non-existent instrument` 行情泵告警）✓

用户 2026-12-23：首页「最近打开」里有本地数据集 `l2609_60` →
```
WARNING 行情泵异常（已移除无效订阅，稍后重试）：
Exception('查询合约服务报错 ... contains non-existent instrument: l2609_60')
```
根因：`l2609_60` 被当成天勤合约送去 `get_quote` / `get_kline_serial`。
三层修复：
1. `feeds.looks_like_contract()` + `FuturesFeed.valid_symbol()` 直接拒绝非合约代码
   → 不再产生订阅；
2. `BaseFeed.drop_symbol()` 连带退订 K 线 / 分笔序列（`set_chart` ins_list=''）
   → 已建好的序列不再每拍报错；
3. `Desk._pump_error()` 把本地数据集名当 noise（只打一条 info，不打 warning）+
   真告警按 `PUMP_WARN_GAP` 节流 ✓
"""
from __future__ import annotations

import pytest

from minibt.desk import app as appmod
from minibt.desk import feeds as feedsmod


def test_looks_like_contract_rejects_local_dataset_names():
    assert feedsmod.looks_like_contract('l2609_60') is False
    assert feedsmod.looks_like_contract('pp2609_60') is False
    assert feedsmod.looks_like_contract('test') is False
    assert feedsmod.looks_like_contract('') is False
    assert feedsmod.looks_like_contract(None) is False
    # 真合约照旧认
    assert feedsmod.looks_like_contract('DCE.l2609') is True
    assert feedsmod.looks_like_contract('SHFE.rb2601') is True
    assert feedsmod.looks_like_contract('KQ.m@DCE.i') is True
    assert feedsmod.looks_like_contract('rb2701') is True       # 裸代码兼容 ✓


def test_valid_symbol_blocks_local_dataset_name():
    feed = feedsmod.FuturesFeed(object(), 'futures')
    assert feed.valid_symbol('l2609_60') is False      # 本地数据集 → 不订阅 ✓
    assert feed.valid_symbol('DCE.l2609') is True


def test_drop_symbol_also_unsubscribes_klines():
    sent = []

    class Api:
        def __init__(self):
            self._requests = {
                'quotes': {'DCE.l2609', 'l2609_60'},
                'klines': {('l2609_60', 60): {'chart': {
                    'chart_id': 'PYSDK_realtime_x',
                    'duration': 60_000_000_000, 'view_width': 200}}},
                'ticks': {('DCE.pp2701', 200): {'chart': {
                    'chart_id': 'PYSDK_realtime_y', 'duration': 0,
                    'view_width': 200}}},
            }

        def _send_pack(self, pack):
            sent.append(pack)

    api = Api()
    feed = feedsmod.FuturesFeed(api, 'futures')
    feed.drop_symbol('l2609_60')
    charts = [pack for pack in sent if pack.get('aid') == 'set_chart']
    assert charts and charts[0]['ins_list'] == ''            # 退订 ✓
    assert charts[0]['chart_id'] == 'PYSDK_realtime_x'
    assert ('l2609_60', 60) not in api._requests['klines']
    assert ('DCE.pp2701', 200) in api._requests['ticks']     # 无关的不动 ✓
    assert 'l2609_60' in feed._bad_symbols


class _Feed:
    api = None

    def __init__(self):
        self.dropped = []

    def drop_symbol(self, symbol):
        self.dropped.append(symbol)


def _desk():
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.futures = _Feed()
    return desk


def _logs(desk):
    return [str(row) for row in desk.sent if '"type":"log"' in str(row)]


def test_pump_error_is_quiet_for_local_dataset():
    desk = _desk()
    desk._pump_error(Exception(
        '查询合约服务报错 failed to execute graphql operation, errors: '
        '[variable instrument_id: [l2609_60] contains non-existent '
        'instrument: l2609_60]'))
    logs = _logs(desk)
    assert not any('warning' in row for row in logs), logs     # 不再报 warning ✓
    assert any('本地数据集' in row for row in logs), logs
    assert 'l2609_60' in desk.futures.dropped                  # 仍然退订 + 拉黑 ✓


def test_pump_error_still_warns_for_real_bad_contract():
    desk = _desk()
    desk._contract_exists = lambda _symbol: False
    desk._pump_error(Exception(
        '查询合约服务报错 errors: [variable instrument_id: [rb2701] contains '
        'non-existent instrument: rb2701]'))
    logs = _logs(desk)
    assert any('已移除无效订阅' in row for row in logs), logs    # 老行为保留 ✓
    assert 'rb2701' in desk.futures.dropped


def test_pump_error_throttles_same_message():
    desk = _desk()
    desk._contract_exists = lambda _symbol: False
    error = Exception(
        '查询合约服务报错 errors: [variable instrument_id: [rb2701] contains '
        'non-existent instrument: rb2701]')
    desk._pump_error(error)
    count = len(_logs(desk))
    assert count >= 1
    desk._pump_error(error)                 # 60 秒内重复 → 不再刷 ✓
    assert len(_logs(desk)) == count


@pytest.mark.parametrize('symbol', ['l2609_60', 'pp2609_60', 'test'])
def test_no_quote_request_for_local_dataset(symbol):
    """`quotes()` / `klines()` / `spec()` 对本地数据集名一次都不碰 TqSdk ✓"""
    calls = []

    class Api:
        def get_quote(self, *args, **kwargs):
            calls.append(('quote', args))

        def get_quote_list(self, *args, **kwargs):
            calls.append(('quote_list', args))

        def get_kline_serial(self, *args, **kwargs):
            calls.append(('kline', args))

    feed = feedsmod.FuturesFeed(Api(), 'futures')
    assert feed.quotes([symbol]) == []
    assert feed.klines(symbol, 60, 100) is None
    assert feed.spec(symbol) is None
    assert calls == []


# ============================================ 首页「本地数据行」的 UI / 路由

def _read_desk(name: str) -> str:
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    return (root / 'jslib' / 'src' / 'desk' / name).read_text(encoding='utf-8')


def test_home_preview_badges_local_rows():
    """迷你图 + 「最近打开」列表里，本地行要明确标「本地」✓"""
    home = _read_desk('home-page.ts')
    # 迷你图标题旁 → 「本地」胶囊
    at = home.index('private renderPreview(')
    block = home[at:].split('private _previewMeta(', 1)[0]   # 整个方法体 ✓
    assert 'desk-home-local-tag' in block
    assert 'data-preview-local="1"' in block
    assert '不订阅在线行情' in block
    # 按钮对本地行改成「打开本地图表 ↗」+ 明确走 local 路由 ✓
    assert '打开本地图表 ↗' in block
    assert "data-open-group=\"${local ? 'local' : 'chart'}\"" in block
    # 「最近打开」面板已换成「布局」面板（2026-12-24）→ 自选表里本地行仍带胶囊 ✓
    assert 'desk-home-local-tag' in home
    assert 'data-layouts' in home


def test_home_preview_passes_local_flag_to_backend():
    """`_requestBars` 把「这是本地数据」带给后端 → 后端直连本地静态 ✓"""
    home = _read_desk('home-page.ts')
    assert 'onPreviewBars?: (symbol: string, cycle: number, local?: boolean)' \
        in home
    at = home.index('private _requestBars(')
    block = home[at:at + 1400]
    assert 'this._isLocalRow(String(symbol))' in block
    assert 'String(symbol), this.previewCycle, local)' in block
    app = _read_desk('app.ts')
    assert 'onPreviewBars: (symbol, cycle, local)' in app
    assert 'local: !!local,' in app


def test_backend_home_preview_local_never_touches_feed(monkeypatch):
    """`home_preview` 带 `local:true` → 只读本地 CSV，**不碰行情源** ✓"""
    calls = []

    class Feed:
        kind = 'futures'
        api = None

        def available(self):
            return True

        def klines(self, *args, **kwargs):
            calls.append(('klines', args))
            return None

        def quotes(self, *args, **kwargs):
            calls.append(('quotes', args))
            return []

        def spec(self, *args, **kwargs):
            calls.append(('spec', args))
            return None

    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk.futures = Feed()
    desk.feeds = [desk.futures]
    # ① 前端标了 local
    desk._on_home_preview({'symbol': 'l2609_60', 'cycle': 300, 'local': True})
    # ② 没标 local，但名字就是本地数据集（`_online_symbols` 也会挡 ✓）
    desk._on_home_preview({'symbol': 'l2609_60', 'cycle': 300})
    assert calls == []                       # 一次都没碰行情源 ✓
