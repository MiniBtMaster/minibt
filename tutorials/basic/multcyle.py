"""多周期（1 分钟主图 + 5 分钟多周期图）+ 主图 / 副图指标。

一个策略里同时画：

* **主周期**（1 分钟，时钟）：K 线 + 主图指标（均线 MA）+ 副图指标（RSI）；
* **多周期**（5 分钟，`resample(5*60)` 得到，`ismain = True` 表示"和主图同页显示"）：
  它自己的 K 线 + 它**自己那个周期**的 MA / RSI（5 分钟的 MA 用 5 分钟收盘价算 ✓）。

三个引擎都能跑（默认开 desk，另外两个注释掉了，取消注释即可）：

===========================  ===================================================
引擎                         效果
===========================  ===================================================
``Gui.Desk``（**默认**）      desk「本地图表」里挂上策略（`desk_mode='chart'`）：
                              **自动切成左右两格**（多布局）——
                              左格 = 1 分钟 K 线 + MA + RSI 副图，
                              右格 = 5 分钟 K 线（策略 `resample()` 出来的，
                              desk 注册成虚拟数据 `<CSV>#300`）+ 它自己的 MA/RSI。
                              想要「策略回测」页用 `desk_mode='backtest'`；
                              想要逐根回放用 `Bt(replay=True)…desk_mode='replay'`，
                              点 desk 工具栏 ▶（1 分钟是时钟；右格按时间切到当前那根、
                              正在合成的那根会逐根更新，指标也跟着变 ✓）。
``Gui.Bokeh``                 bokeh 网页：多周期图在**上方**、主周期在下面，X 轴联动。
``Gui.Pylightcharts``         原生 pylightcharts 窗口：`ismain` 的多周期**各占一格**
                              （默认 `multi_period_layout='grid'`：**2 格上下**、
                              3 格上 1 下 2、4 格四宫格），
                              每格自己的 K 线 + 它自己周期的 MA/RSI ✓；
                              `'overlay'` = 叠在主图，`'pane'` = 单独一块 pane 在主图上方。
===========================  ===================================================

数据来源
--------
本目录的 ``datas/`` 里是**从天勤下载的真实数据**（1 分钟 + 5 分钟各一份）::

    tutorials/basic/datas/DCE_v2701_60.csv     # 10000 根 1 分钟
    tutorials/basic/datas/DCE_v2701_300.csv    #  2000 根 5 分钟（同一时间区间）

想更新成最新数据（天勤账号 / 密码换成自己的；**别把密码提交到仓库**）::

    import time

    from tqsdk import TqApi, TqAuth
    from minibt import Bt

    def download(cycle: int, length: int) -> None:
        api = TqApi(auth=TqAuth('你的天勤账号', '你的密码'))
        for _ in range(4):                   # 先把 api 跑起来（拿合约信息）
            api.wait_update(deadline=time.time() + 3)
        bt = Bt(auto=False)
        bt.addTqapi(api=api)                 # download() 结束会自动 close ✓
        bt.download('DCE.v2701', cycle, length,
                    path='tutorials/basic/datas')

    download(60, 10000)      # 1 分钟（10000 根 ≈ 7 个交易日）
    download(300, 2000)      # 5 分钟（同一个时间区间 ✓）

（``Bt.download`` 用 tqsdk 原生的 ``datetime``（float 纳秒）；本目录里已经
 把它转成 **int64 纳秒**、并补上 ``price_tick`` / ``volume_multiple`` ✓）

小贴士
------
* ``ismain = True`` 只决定"和主图放在一起"；不加就是**独立一页 / 独立一格**
  （desk 本地图表用多个 CSV 时默认多布局，不需要它）。
* 多周期也可以来自**外部导入的真实数据**（不用 resample）::

      self.kline5 = self.get_kline('DCE.v2701', 300, ismain=True)

  前提是本地有 ``~/.minibt/datas/DCE.v2701_300.csv``（`duration=300`）。
* 周期倍数 / 时间对齐 / 覆盖范围有问题时，策略初始化后会打印一行
  ``[minibt] 多周期检测：…`` 的提示（不阻断运行）。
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
    print(f'[multcyle] 登记外部数据目录失败：{_error}')


class Multicycle(Strategy):
    #: 想交易就把 `next()` 里的代码放开（示例是"均线金叉多 1 手 / 死叉平仓"）
    TRADE = False

    config = Config(
        islog=False,
        # 多周期怎么摆（只影响 pylightcharts）：
        #   'grid'（默认）= 多格布局（2 上下 / 3 上 1 下 2 / 4 四宫格）
        #   'overlay'     = 叠在主图价格轴上
        #   'pane'        = 单独一块 pane，放在主图上方
        multi_period_layout='grid',
        # 回放时"正在合成"的大周期 K 线按当前累加值重算指标（和实时图表一致）
        replay_indicator_recompute=True,
    )
    params: ClassVar[dict] = {
        'length': 20,        # 均线周期
        'rsi_length': 14,    # RSI 周期
        'period': 300,       # 多周期：5 分钟（秒）
    }
    desk_layout = LayoutKey.v2

    def __init__(self):
        # ---------------- 主周期：1 分钟 ----------------
        # ⚠ 下面两行是**原来的取数方式**（从 LocalDatas 取 1 分钟 + resample 出
        #   5 分钟），保留作对照 —— 想用回"重采样"就取消注释、把新的注释掉 ✓
        # self.kline = self.get_kline(LocalDatas.DCE_l2701_60)
        # self.kline5 = self.kline.resample(int(self.params.period))
        # ★ 现在：用 `tutorials/basic/datas/` 里**从天勤下载的真实数据**
        #   （都是独立数据集：`isresample=False`，5 分钟不是从 1 分钟合成的 ✓）
        self.kline = self.get_kline('DCE_v2701_60')
        # 主图指标：均线（`overlap=True` → 画在 K 线上，共用主图价格轴）
        self.ma = self.kline.close.sma(self.params.length, overlap=True)
        # 副图指标：RSI（默认 `overlap=False` → 自己一个副图 ✓）
        self.rsi = self.kline.close.rsi(self.params.rsi_length)

        # ---------------- 多周期：5 分钟（真实下载的那份）----------------
        self.kline5 = self.get_kline('DCE_v2701_300')
        # ★ 和主图**同页显示**（不写就是独立页 / 独立一格）
        #   desk 本地图表里 = 自动多格（1 分钟一格、5 分钟一格 ✓）
        self.kline5.ismain = True
        # 多周期**自己那个周期**的指标：5 分钟的 MA 用 5 分钟收盘价算 ✓
        self.ma5 = self.kline5.close.sma(self.params.length, overlap=True)
        self.rsi5 = self.kline5.close.rsi(self.params.rsi_length)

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
    # ★ 默认：desk 本地图表 —— 只把策略「加到图表」（主图 + 5 分钟多周期 + 指标），
    #   不额外打开回测页（`desk_mode='chart'`）
    Bt().run(gui=Gui.Desk, desk_mode='chart')

    # desk 的其它两种用法（取消注释即可）：
    # 回测页：策略加到图表 + 打开「策略回测」页
    # Bt().run(gui=Gui.Desk, desk_mode='backtest')
    # 逐根回放：`Bt(replay=True)` 让策略按回放预算，再在 desk 里点 ▶
    # Bt(auto=False, replay=True).addstrategy(Multicycle).run(
    #     gui=Gui.Desk, desk_mode='replay')

    # bokeh（多周期在上、主周期在下，X 轴联动）
    # Bt().run(gui=Gui.Bokeh)

    # pylightcharts（默认多格布局：1 分钟一格 + 5 分钟一格，左右并排）
    # Bt().run()                                  # 原生窗口
    # Bt().run(gui=Gui.PylightchartsWeb)          # 浏览器版
    # Bt(auto=False, replay=True).run()           # 逐根回放（pylightcharts 回放窗口）
