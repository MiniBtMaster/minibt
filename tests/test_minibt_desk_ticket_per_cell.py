"""多布局买卖盘：每格独立盘口 + 点击按点击格合约下单 ✓

用户 2026-12-22 反馈：实时图表 9 格打开「买卖盘」后，9 格买卖价完全一样
（截图里全是 9448 / 9446），且点图上买卖盘需要确认下的是**该格合约**。
根因：
1. 两个图表页的 `ticketBook` 是单例，`setTicketBook` 无 cell 分支把同一份
   盘口刷到所有格；
2. 实时页 `_ticketClick` 只用 `this.options.symbol`，多格点击没有按格合约
   与 `page` / `cell` / `cell_symbol`；
3. 本地页共享 `localPrice` / `localNet`，`_ticketClick` 用 activeCell 且发
   `ticket_order` 而不是按点击格的 `local_order`。

现在：每格 `ticketBooks[cell]` 独立；`setTicketBook` 按 symbol 匹配格子，
没写 symbol 只刷当前焦点格；点击买卖盘按该格 `symbolForCell(index)` 下单。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


# ------------------------------------------------------------- 实时图表
def test_realtime_ticket_book_is_per_cell():
    page = _read('jslib/src/desk/chart-page.ts')
    assert 'private readonly ticketBooks: Array<' in page
    assert 'this.ticketBooks[index] = book;' in page
    assert 'this._applyTicketBook(index);' in page
    assert 'bar.setBook(this.ticketBooks[cell] || { bids: [], asks: [] });' \
        in page
    # 无 cell 的盘口按合约匹配格子，不再广播到所有格 ✓
    book = page.split('setTicketBook(data: {', 1)[1]
    book = book.split('private _applyTicketBook', 1)[0]
    assert 'if (symbol && name && name !== symbol) continue;' in book
    assert 'if (!symbol && index !== this._cellIndex(this.activeCell))' \
        in book
    # 切换某格合约时，该格旧盘口作废（新盘口到之前显示 --）✓
    symbol_fn = page.split('setCellSymbol(cell: number', 1)[1]
    symbol_fn = symbol_fn.split('private _', 1)[0]
    assert 'this.ticketBooks[index] = null;' in symbol_fn


def test_realtime_ticket_click_uses_cell_symbol():
    page = _read('jslib/src/desk/chart-page.ts')
    click = page.split('private _ticketClick(', 1)[1]
    click = click.split('/** 轻提示', 1)[0]
    assert 'this._cellIndex(cell)' in click
    assert 'this.symbolForCell?.(index)' in click
    assert "this.options.onCommand?.('ticket_order', {" in click
    for key in ('symbol', "page: this.options.pageId || ''", 'cell: index',
                'cell_symbol: symbol'):
        assert key in click, key
    # 每格买卖盘按钮绑定的是**那一格**的格子号 ✓
    assert 'onOrder: (side) => this._ticketClick(side, index)' in page


# ------------------------------------------------------------- 本地图表
def test_local_ticket_state_is_per_cell():
    page = _read('jslib/src/desk/local-chart-page.ts')
    assert 'private readonly ticketBooks: Array<' in page
    assert 'private readonly cellLocalPrices: number[] = [];' in page
    assert 'private readonly cellLocalNets: number[] = [];' in page
    # 重建格子时清掉旧格的盘口 / 价格 / 净仓 ✓
    build = page.split('private _beginCellsBuild(): BuildCellsState {', 1)[1]
    build = build.split('private _createCellFromBuild', 1)[0]
    for key in ('this.ticketBooks.length = 0;',
                'this.cellLocalPrices.length = 0;',
                'this.cellLocalNets.length = 0;'):
        assert key in build, key
    # 每格最后收盘价写入自己的买卖盘（含激活格；锁定交易标的时也不丢）✓
    bars = page.split('setLocalBars(payload: {', 1)[1]
    bars = bars.split('/** 本地账户补丁', 1)[0]
    assert 'const lastClose = Number(bars[bars.length - 1].close) || 0;' \
        in bars
    assert 'this._setLocalTicketPrice(cell, lastClose);' in bars
    assert 'this.tickets[cell]?.setNet(this._cellLocalNet(cell));' in bars
    # setCellBars 也更新该格买卖盘 ✓
    cell_bars = page.split('setCellBars(index: number, bars: ChartBar[]', 1)[1]
    cell_bars = cell_bars.split('/**', 1)[0]
    assert 'this._setLocalTicketPrice(cell, lastClose);' in cell_bars


def test_local_account_and_book_are_per_cell():
    page = _read('jslib/src/desk/local-chart-page.ts')
    account = page.split('setLocalAccount(payload: Record<string, unknown>)',
                         1)[1]
    account = account.split('private localNet = 0;', 1)[0]
    assert 'const netByName = new Map<string, number>();' in account
    assert 'const name = this._cellLocalName(index);' in account
    assert 'this.cellLocalNets[index] = value;' in account
    assert 'this.tickets[index]?.setNet(value);' in account
    # setBook 把 symbol 带上 → 只刷对应数据名的格子 ✓
    book = page.split('setBook(data: BookData, cell?: number): void {', 1)[1]
    book = book.split('/**', 1)[0]
    assert "this.setTicketBook({ ...book, symbol: String(data.symbol || '') });" \
        in book
    # setTicketBook 按 symbol 匹配 + 没写 symbol 只刷当前焦点格 ✓
    ticket_book = page.split('setTicketBook(data: {', 1)[1]
    ticket_book = ticket_book.split('private _applyTicketBook', 1)[0]
    assert 'if (symbol && name && name !== symbol) continue;' in ticket_book
    assert 'if (!symbol && index !== this._cellIndex(this.activeCell))' \
        in ticket_book


def test_local_ticket_click_sends_local_order_for_cell():
    page = _read('jslib/src/desk/local-chart-page.ts')
    click = page.split('private _ticketClick(', 1)[1]
    click = click.split('/** 轻提示', 1)[0]
    assert 'const index = this._cellIndex(cell);' in click
    assert 'const symbol = this.symbolForCell(index);' in click
    assert "this.options.onCommand?.('local_order', {" in click
    for key in ('side', 'qty', 'close',
                'price: this.cellLocalPrices[index] || 0',
                'cell: index', 'local: true', "page: this.pageId || ''"):
        assert key in click, key
    # 手数优先读本地交易面板输入框 ✓
    assert 'Number(this.localQtyInput?.value) || this.orderQty' in click
    assert 'ticket_order' not in click
    assert 'onOrder: (side) => this._ticketClick(side, index)' in page


def test_local_ticket_price_uses_that_cell():
    page = _read('jslib/src/desk/local-chart-page.ts')
    setter = page.split('private _setLocalTicketPrice(', 1)[1]
    setter = setter.split('setTicketBook(data: {', 1)[0]
    assert 'this.cellLocalPrices[index] = value;' in setter
    assert 'this.setTicketBook({' in setter
    assert '}, index);' in setter
