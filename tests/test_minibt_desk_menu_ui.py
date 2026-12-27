"""图表右键菜单 / 二级报价交易 / 图例齿轮 / 画线按钮 / 合约概览 回归测试。"""
from __future__ import annotations

from desk_source import legacy_app_source

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

JSLIB = REPO / 'jslib' / 'src' / 'desk'
GENERAL = REPO / 'jslib' / 'src' / 'general'


def _read(path: pathlib.Path) -> str:
    return path.read_text(encoding='utf-8')


# ---------------------------------------------------------------- 右键菜单
def test_chart_context_menu_matches_miniqt():
    menu = _read(JSLIB / 'chart-context-menu.ts')
    for label in ('指标', '收藏指标', '收藏策略', '删除指标策略',
                  '周期', '布局', '收藏布局', '画线', '清除画线',
                  '价格预警', '清除预警', '截图'):
        assert f"label: '{label}'" in menu or f"'{label}'" in menu, label
    assert 'showMenu(x, y, items)' in menu


def test_chart_page_wires_context_menu_and_clear_alerts():
    page = _read(JSLIB / 'chart-page.ts')
    context = _read(JSLIB / 'chart-context-menu.ts')
    common = _read(JSLIB / 'chart-common.ts')
    assert "export { showChartContextMenu } from './chart-extras-api';" in common
    assert 'normalizePaneRatio' in common
    assert 'showChartContextMenu' in page
    assert 'showChartContextMenu({' in page
    assert 'export function showChartContextMenu' in context
    assert "this.host.addEventListener('contextmenu'" in page
    assert 'Drawing.hoveredObject' in page
    assert 'private _openChartContextMenu(' in page
    assert 'clearAlerts(): void' in page
    assert "onCommand?.('clear_alerts'" in page
    app = legacy_app_source()
    assert "'clear_alerts': self._on_clear_alerts" in app
    assert 'def _on_clear_alerts' in app


# ---------------------------------------------------- 二级报价 平/反/撤
def test_book_trading_flag_uses_symbol_feed_not_quote_filter():
    from minibt.desk.app import Desk

    class Api:
        def get_position(self, symbol, **kwargs):
            return None

    class Feed:
        kind = 'futures'

        def __init__(self):
            self.api = Api()

        def available(self):
            return True

    desk = Desk(offline=True, browser=True)
    feed = Feed()
    desk.futures = feed
    desk.feeds = [feed]
    desk.trading = True
    # 报价页停在「股票」时，期货合约的二级报价按钮仍应可用 ✓
    desk.filter = {'type': 'STOCK', 'exchange': '', 'text': ''}
    assert desk.book_payload('SHFE.rb2610', feed)['trading'] is True


def test_trading_close_reverse_cancel_use_symbol_api():
    from minibt.desk.app import Desk
    from minibt.desk.trading import Trading

    class Pos:
        pos_long = 2
        pos_short = 0

    class Task:
        def __init__(self):
            self.target = None

        def set_target_volume(self, value):
            self.target = value

    class Api:
        def __init__(self):
            self.task = Task()
            self.cancelled = []
            self.orders = []

        def insert_order(self, **kwargs):
            # ★ 2026-11-05：平 / 反 改成**限价单（对手价）**，不再走 TargetPosTask
            self.orders.append(kwargs)

        def get_position(self, symbol, **kwargs):
            return Pos()

        def target_pos_task(self, symbol):
            return self.task

        def get_order(self, **kwargs):
            return [{'order_id': 'o1', 'status': 'ALIVE',
                     'instrument_id': 'SHFE.rb2610'}]

        def cancel_order(self, order_id, **kwargs):
            self.cancelled.append(order_id)

    class Feed:
        kind = 'futures'

        def __init__(self):
            self.api = Api()

        def available(self):
            return True

    desk = Desk(offline=True, browser=True)
    feed = Feed()
    desk.futures = feed
    desk.feeds = [feed]
    desk.trading = True
    desk.filter = {'type': 'STOCK', 'exchange': '', 'text': ''}
    trader = Trading(desk)
    # 平仓：卖出平 2 手（多头 2 手）✓
    assert '卖平' in trader.action('close', 'SHFE.rb2610')
    close_call = feed.api.orders[-1]
    assert (close_call['direction'], close_call['offset']) == ('SELL', 'CLOSE')
    assert close_call['volume'] == 2
    # 反手：平 2 手 + 反向开 2 手（两笔限价）✓
    trader.action('reverse', 'SHFE.rb2610')
    close_leg, open_leg = feed.api.orders[-2], feed.api.orders[-1]
    assert (close_leg['offset'], open_leg['offset']) == ('CLOSE', 'OPEN')
    assert (close_leg['direction'], open_leg['direction']) == ('SELL', 'BUY')
    assert '已撤 1 笔' in trader.action('cancel', 'SHFE.rb2610')
    assert feed.api.cancelled == ['o1']


def test_desk_clear_alerts_command():
    from minibt.desk.app import Desk
    desk = Desk(offline=True, browser=True)
    patches = []
    desk.sender = lambda script: patches.append(script)
    desk._booted = True
    desk.alerts = [{'id': 1, 'symbol': 'X', 'price': 1}]
    desk.handle('desk_~_' + json.dumps({'cmd': 'clear_alerts'}))
    assert desk.alerts == []
    assert any('"type":"alerts"' in item and '"items":[]' in item
               for item in patches)


# ---------------------------------------------------- 齿轮 / 画线按钮
def test_gear_uses_same_stroke_as_eye():
    legend = _read(GENERAL / 'legend.ts')
    gear = legend.split('export const GEAR', 1)[1].split('export const EYE_OPEN', 1)[0]
    eye = legend.split('export const EYE_OPEN', 1)[1].split('export const EYE_CLOSED', 1)[0]
    assert 'stroke-width:2' in gear
    assert 'stroke-opacity:1' in gear
    assert 'stroke-miterlimit:4' in gear
    assert 'stroke-width:2' in eye


def test_toolbox_button_is_left_of_position_line_and_highlights():
    for name in ('chart-page.ts',):
        page = _read(JSLIB / name)
        append = page.split('toolbar.append(', 1)[1].split(');', 1)[0]
        assert append.index('lineButton') < append.index('ticketButton'), name
        assert 'this.lineButton = lineButton' in page
        assert "this.lineButton?.classList.toggle('on', this.toolBoxOn)" in page


# ---------------------------------------------------- 合约概览 / 迷你图
def test_symbol_preview_has_close_button_and_esc():
    preview = _read(JSLIB / 'symbol-preview.ts')
    assert 'desk-preview-close' in preview
    assert "event.key === 'Escape'" in preview
    assert 'pointerdown' in preview


def test_sparkline_uses_real_width_and_dpr():
    preview = _read(JSLIB / 'symbol-preview.ts')
    show = preview.split('show(data: PreviewData', 1)[1].split(
        'const box', 1)[0]
    # 先显示再画，避免隐藏时按 80px 画完再放大 ✓
    assert show.index("style.display = ''") < show.index('this.update(data)')
    assert "reSize('100%', 40)" in preview
    spark = _read(REPO / 'jslib' / 'src' / 'panels' / 'sparkline.ts')
    assert 'devicePixelRatio' in spark
    assert 'parentElement?.clientWidth' in spark


# ---------------------------------------------------- 本地图表：多布局/联动
def test_gear_css_inherits_legend_color():
    css = _read(GENERAL / 'styles.css')
    block = css.split('.legend-settings-switch {', 1)[1].split('}', 1)[0]
    assert 'color: inherit' in block


def test_local_toolbar_has_link_ticket_layout():
    page = _read(JSLIB / 'local-chart-page.ts')
    append = page.split('toolbar.append(', 1)[1].split(');', 1)[0]
    for name in ('linkButton', 'ticketButton', 'layoutButton'):
        assert name in append, name
    assert 'openLocalLayoutMenu' in page
    assert 'setLayoutSpec(' in page
    assert 'openLocalLayoutMenu' in page


def test_local_layout_starts_with_first_chart_data():
    page = _read(JSLIB / 'local-chart-page.ts')
    layout = page.split('setLayoutSpec(spec: DeskLayoutSpec', 1)[1].split(
        'private _buildCells', 1)[0]
    assert 'const currentBars = oldBars[activeOld]?.length ? oldBars[activeOld]' \
        in layout
    assert 'const bars = oldBars[index]?.length ? oldBars[index] : currentBars;' \
        in layout
    assert 'this.localIndicators[index] = oldIndicators[index] || null;' in layout


def test_local_link_aligns_by_time_not_index():
    """联动必须按**时间**对齐（多周期两格根数不同，按索引会错位 ✗）

    用户 2026-11-26：desk 本地图表 1 分钟 + 5 分钟联动后，两格鼠标标签的时间
    指向不同时刻 —— 以前同步 `subscribeVisibleLogicalRangeChange` /
    `param.logical`（第几根），根数不同就完全错位 ✗。
    现在：可视区间用 `subscribeVisibleTimeRangeChange` + `setVisibleRange`，
    十字线用 `param.time` + 在对方数据里找最近一根。
    """
    page = _read(JSLIB / 'local-chart-page.ts')
    link = page.split('private _bindLink()', 1)[1].split(
        'togglePositionLine', 1)[0]
    assert 'subscribeVisibleTimeRangeChange' in link
    assert 'this._linkApplying' in link
    assert 'LocalChartPage._barTime(' in link
    assert 'LocalChartPage._nearestBar(bars, time)' in link
    # 可视区间：**时间**为主线，再用 `_timeToLogical()` 换算成对方的逻辑坐标
    #   （`setVisibleRange` 会被 LWC 夹到数据范围 → 右端贴最后一根 ✗，
    #    逻辑坐标可以超出 → 留白一致 ✓；用户 2026-11-27）
    assert 'LocalChartPage._timeToLogical(' in link
    assert 'scale.setVisibleLogicalRange(' in link
    assert 'other.timeScale().setVisibleRange(' in link   # 兜底
    # 十字线不能按索引（第几根）对齐 ✗
    assert 'param.logical' not in link


def test_local_replay_builds_per_cell_bars_and_indicators():
    page = _read(JSLIB / 'local-chart-page.ts')
    start = page.split('startReplay(options', 1)[1].split(
        '/** 进入回放', 1)[0]
    # 每一格都带自己的 bars / 指标（以前只有主图那一格 ✗）
    assert 'const total = Math.max(this.cells.length, this.cellBars.length);' in start
    assert 'this.localIndicators[index]?.items' in start
    assert 'cells,' in start
    exit_block = page.split('exitReplay(): void', 1)[1].split(
        '// ------------------------------------------------------------- 删除', 1)[0]
    assert 'this.localBarsByCell[index]' in exit_block
    assert 'this.localIndicators[index]' in exit_block


def test_play_pause_icons_are_svg():
    icons = _read(JSLIB / 'icons.ts')
    assert 'export const ICON_PLAY' in icons
    assert 'export const ICON_PAUSE' in icons
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = _read(JSLIB / name)
        assert 'play.innerHTML = ICON_PLAY' in page
        assert 'ICON_PAUSE : ICON_PLAY' in page


def test_local_indicator_payload_has_full_history_and_cell():
    from minibt.desk.app import Desk
    desk = Desk(offline=True, browser=True)
    desk._local_set_items('test', 2, [{'key': 'MA',
                                      'params': {'length': 10}}])
    payload = desk._local_indicator_payload('test', 2)
    assert payload['cell'] == 2
    assert payload['items']
    # 全历史（> 600）—— 回放早期也能画指标 ✓
    assert len(payload['items'][0]['data']) > 600


def test_local_sprite_lists_local_data_first():
    from minibt.desk.app import Desk
    desk = Desk(offline=True, browser=True)
    patches = []
    desk.sender = lambda script: patches.append(script)
    desk._booted = True
    desk.handle('desk_~_' + json.dumps(
        {'cmd': 'sprite_search',
         'payload': {'text': '', 'limit': 5, 'local': True}}))
    # ⚠ 慢命令会在最后补一条 `[性能] 命令 … 耗时` 日志 → 取**搜索结果**那条 ✓
    text = [row for row in patches if '"type":"log"' not in row][-1]
    first = text.index('l2609_60')
    assert first < text.index('KDJ')


# ---------------------------------------------------- 回放视窗 / 指标裁剪
def test_replay_indicators_are_clipped_on_both_sides():
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = _read(JSLIB / name)
        block = page.split('private _applyReplayIndicators()', 1)[1].split(
            'exitReplay', 1)[0]
        assert 'Number(time) >= first' in block, name
        assert 'Number(time) <= last' in block, name


def test_replay_viewport_keeps_user_zoom_and_shifts_one_bar():
    """P60：播放中**不改视窗** —— LWC 自己按 rightOffset 跟随 ✓

    首次 / seek 才摆窗口（整段 + 右侧留白），用户拖动 / 缩放也不会被拉回。
    """
    page = _read(JSLIB / 'chart-page.ts')
    block = page.split('private _syncReplayViewport', 1)[1].split(
        'private _applyReplayIndicators', 1)[0]
    assert 'REPLAY_WINDOW' in block and 'REPLAY_PADDING' in block
    assert 'from: range.from + 1' not in block
    assert 'scrollToRealTime' not in block


def test_real_chart_ignores_full_indicator_patch_while_replaying():
    page = _read(JSLIB / 'chart-page.ts')
    block = page.split('setIndicators(payload', 1)[1].split(
        'setCellIndicators', 1)[0]
    assert 'if (this.replaying)' in block
    assert 'this.replayIndicators = payload.items' in block
    assert '_applyReplayIndicators()' in block
