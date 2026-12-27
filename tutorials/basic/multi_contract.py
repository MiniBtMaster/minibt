"""同一周期的多个合约（1 分钟 pp2609 + 1 分钟 l2609）+ 主图 / 副图指标。

和 ``multcyle.py``（**多周期**：1 分钟 + 5 分钟）正好是一对：

============================  ==============================================
文件                          演示什么
============================  ==============================================
``multcyle.py``               **多周期**：1 分钟主图 + 5 分钟多周期图
``multi_contract.py``（本文件）**多合约、同周期**：两个合约都是 1 分钟，
                              各自一套 K 线 + 均线 MA（主图）+ RSI（副图）
============================  ==============================================

两个合约都挂 ``ismain = True`` → 同一屏多格显示（不是叠加 ✗）：

* **第 1 格** = ``pp2609_60``：K 线 + MA（`overlap=True`，共用主图价格轴）+ RSI 副图；
* **第 2 格** = ``l2609_60``：K 线 + **它自己**的 MA / RSI（各算各的 ✓）；
* desk 布局 ``desk_layout = LayoutKey.v2`` → **上下两格**（``v2`` 也可换
  ``h2`` 左右 / ``grid4`` 四宫格 / 自定义 ``cells``）；
* 两格的**数据区间 / 价格区间完全不同**（pp 约 8800、l 约 8000）→ 用来验证
  「联动按时间对齐」而不是按"第几根"对齐 ✓。

三个引擎都能跑（默认 desk，另外两个注释掉了，取消注释即可）：

===========================  ===================================================
引擎                         效果
===========================  ===================================================
``Gui.Desk``（**默认**）      desk「本地图表」里挂上策略，**自动切成两格**
                              （`desk_layout`）：上格 pp2609_60、下格 l2609_60，
                              每格自己的 K 线 + MA + RSI ✓。
                              想要「策略回测」页用 `desk_mode='backtest'`；
                              想要逐根回放用 `Bt(replay=True)…desk_mode='replay'`。
``Gui.Bokeh``                 bokeh 网页：两个合约各自一格，X 轴联动。
``Gui.Pylightcharts``         原生 pylightcharts 窗口：`ismain` 的合约**各占一格**
                              （默认 `multi_period_layout='grid'`：**2 格上下**），
                              每格自己的 K 线 + MA/RSI；
                              `'overlay'` = 叠在主图，`'pane'` = 单独一块 pane。
===========================  ===================================================

数据来源
--------
本目录的 ``datas/`` 里是**从天勤下载的真实数据**::

    tutorials/basic/datas/pp2609_60.csv     # 10000 根 1 分钟
    tutorials/basic/datas/l2609_60.csv      # 10000 根 1 分钟（同一时间区间）

想更新成最新数据（天勤账号 / 密码换成自己的；**别把密码提交到仓库**）::

    import time

    from tqsdk import TqApi, TqAuth
    from minibt import Bt

    def download(symbol: str, cycle: int, length: int) -> None:
        api = TqApi(auth=TqAuth('你的天勤账号', '你的密码'))
        for _ in range(4):                   # 先把 api 跑起来（拿合约信息）
            api.wait_update(deadline=time.time() + 3)
        bt = Bt(auto=False)
        bt.addTqapi(api=api)                 # download() 结束会自动 close ✓
        bt.download(symbol, cycle, length,
                    path='tutorials/basic/datas')

    download('DCE.pp2609', 60, 10000)        # 1 分钟
    download('DCE.l2609', 60, 10000)         # 1 分钟（同一个时间区间 ✓）

（``Bt.download`` 用 tqsdk 原生的 ``datetime``（float 纳秒）；本目录里已经
 把它转成 **int64 纳秒**、并补上 ``price_tick`` / ``volume_multiple`` ✓）

小贴士
------
* ``ismain = True`` 只决定"和主图放在一起"；不加就是**独立页 / 独立一格**
  （desk 本地图表用多个 CSV 时默认多布局，不需要它）。
* 想**换成多周期**（1 分钟 + 5 分钟）请打开 ``multcyle.py``；
  两个概念别混：``ismain`` 只表示"同屏"，周期由数据自己的 ``duration`` 决定 ✓。
* 联动只按**时间区间**对齐（不同合约数据长度 / 价格区间都不一样，
  按"第几根"对齐必然错位 ✗ —— 这也是这个示例的主要用途）。
"""

from minibt import *
import os as _os
import sys as _sys
from typing import ClassVar

_ROOT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))
if _ROOT not in _sys.path:
    _sys.path.insert(0, _ROOT)


#: 本目录下的数据（`DCE_v2701_60.csv` / `DCE_v2701_300.csv`）
_DATA_DIR = _os.path.join(_os.path.dirname(
    _os.path.abspath(__file__)), 'datas')
#: 登记成**外部数据**（只记路径、不复制；`~/.minibt/datas_external.json` ✓）
#: 登记后 `LocalDatas` / `get_kline('DCE_v2701_60')` / desk 的静态分析
#: （`strategy_plan.analyze` 读 `get_kline` 的字面量）都能认出这两个名字 ✓
try:
    LocalDatas.add(_DATA_DIR, rewrite=False)
except Exception as _error:                                   # noqa: BLE001
    print(f'[multi_contract] 登记外部数据目录失败：{_error}')


class MultiContract(Strategy):
    #: 想交易就把 `next()` 里的代码放开（示例是"均线金叉多 1 手 / 死叉平仓"）
    TRADE = False

    config = Config(
        islog=False,
        # 多个 `ismain` 合约怎么摆（只影响 pylightcharts）：
        #   'grid'（默认）= 多格布局（2 上下 / 3 上 1 下 2 / 4 四宫格）
        #   'overlay'     = 叠在主图价格轴上
        #   'pane'        = 单独一块 pane，放在主图上方
        multi_period_layout='grid',
        # 回放时"正在合成"的 K 线按当前累加值重算指标（和实时图表一致）
        replay_indicator_recompute=True,
    )
    params: ClassVar[dict] = {
        'length': 20,        # 均线周期
        'rsi_length': 14,    # RSI 周期
    }
    #: desk 布局：`v2` = 上下两格（可换 `h2` 左右 / `grid4` 四宫格 / 自定义 cells）
    desk_layout = LayoutKey.v2

    def __init__(self):
        # ---------------- 第 1 格：pp2609（1 分钟）----------------
        # ⚠ 下面一行是**原来的取数方式**（本地 `LocalDatas` 里的 pp2609），
        #   保留作对照 —— 想用回就取消注释、把新的注释掉 ✓
        # self.kline = self.get_kline(LocalDatas.pp2609_60)
        # ★ 现在：用 `tutorials/basic/datas/` 里**从天勤下载的真实数据**
        self.kline = self.get_kline(LocalDatas.pp2609_60)
        # 主图指标：均线（`overlap=True` → 画在 K 线上，共用主图价格轴）
        self.ma = self.kline.close.sma(self.params.length, overlap=True)
        # 副图指标：RSI（默认 `overlap=False` → 自己一个副图 ✓）
        self.rsi = self.kline.close.rsi(self.params.rsi_length)

        # ---------------- 第 2 格：l2609（**同样** 1 分钟）----------------
        self.kline_b = self.get_kline(LocalDatas.l2609_60)
        # ★ 和主图**同屏显示**（不写就是独立页 / 独立一格）
        #   desk 本地图表里 = 自动多格（上格 pp2609、下格 l2609 ✓）
        self.kline_b.ismain = True
        # 这一格**自己**的指标：MA / RSI 都用它自己的收盘价算 ✓
        self.ma_b = self.kline_b.close.sma(self.params.length, overlap=True)
        self.rsi_b = self.kline_b.close.rsi(self.params.rsi_length)

        # 策略预热：均线 / RSI 都要先有足够的历史（默认 0 也行，这里写清楚）
        self.min_start_length = max(int(self.params.length),
                                    int(self.params.rsi_length)) + 5
        self.long_signal = self.kline.close.cross_up(self.ma)
        self.short_signal = self.kline.close.cross_down(self.ma)
        self.long_signal.isplot = self.short_signal.isplot = False

    def next(self):
        if not self.TRADE:
            return  # 只为看图：不交易（desk 回测页的成交数 = 0 是正常的 ✓）
        # ---- 最小可用的交易示例（均线金叉做多 1 手、死叉平仓）----
        position = float(getattr(self.kline.position, 'pos',
                                 self.kline.position) or 0.0)
        if self.long_signal.new and position <= 0:
            self.kline.set_target_size(1)
        elif self.short_signal.new and position > 0:
            self.kline.set_target_size(0)


if __name__ == '__main__':
    # ★ 默认：desk 本地图表 —— 只把策略「加到图表」（两格：pp2609 + l2609，
    #   每格自己的 MA / RSI），不额外打开回测页（`desk_mode='chart'`）
    # Bt().run(gui=Gui.Desk, desk_mode='chart')

    # desk 的其它两种用法（取消注释即可）：
    # 回测页：策略加到图表 + 打开「策略回测」页
    # Bt().run(gui=Gui.Desk, desk_mode='backtest')
    # 逐根回放：`Bt(replay=True)` 让策略按回放预算，再在 desk 里点 ▶
    # Bt(auto=False, replay=True).addstrategy(MultiContract).run(
    #     gui=Gui.Desk, desk_mode='replay')

    # bokeh（两个合约各一格，X 轴联动）
    # Bt().run(gui=Gui.Bokeh)

    # pylightcharts（默认多格布局：pp2609 一格 + l2609 一格，上下 / 左右）
    Bt().run()                                  # 原生窗口
    # Bt().run(gui=Gui.PylightchartsWeb)          # 浏览器版
    # Bt(auto=False, replay=True).run()           # 逐根回放（pylightcharts 回放窗口）
