"""notebook 教程化的元信息（`scripts/polish_notebooks.py` 读它 ✓）

每个 notebook 一条：标题 / 一句话简介 / 本次演示要点 / 对应文档 / 分节标签 /
小结要点。生成器会把这些填成 **markdown 单元格**，代码单元原样保留（含已有输出，
正好当"预期结果"看 ✓）。
"""

META = {
    # ---------------------------------------------------------------- basic/
    'basic/BtPlot.ipynb': dict(
        title='btplot 一图看懂：K 线 / 指标 / 信号',
        intro='`btplot()` 是 minibt 的"一行出图"入口：把 K 线、指标线、买卖信号'
              '画在同一张图上，支持三种引擎（原生窗口 / 浏览器 / Notebook）。'
              '本篇用最少的代码把**四种常见画法**各跑一次。',
        bullets=['`KLine.btplot()` 画裸 K 线（不带指标）',
                 '链式指标 + `btplot()` 一次显示多条线',
                 '`signal_only` / `overlap` 控制信号与副图',
                 '自定义 `BtIndicator`（class MA）也能直接 `btplot()`'],
        doc='../minibt_docs/docs/minibt_basic/1.17minibt_interactive_financial_charting_with_btplot.md',
        steps=['导入与内置数据', '① 裸 K 线：btplot()', '② 链式赋值：一次画多条指标',
               '③ 交易信号：long_signal / short_signal', '④ 副图指标（pmax3）',
               '⑤ 自定义 BtIndicator：class MA'],
        summary=['`btplot()` 既能在挂上指标后调用，也能直接 `kline.btplot()`；',
                 '信号只要写进 `long_signal` / `short_signal` 就会自动画箭头；',
                 '想换引擎只改 `gui=`：`"pylightcharts"` / `"bokeh"` / `"jupyter"`。'],
    ),
    'basic/EBSW_Multi_Threshold_Crossover_Strategy.ipynb': dict(
        title='多策略回测：EBSW 多阈值交叉',
        intro='一个 `Bt` 里挂**多个策略子类**跑同一份数据，对比各自的绩效表格。'
              '本篇演示 `addstrategy()` 的用法与"多策略一次回测"的输出长什么样。',
        bullets=['`Bt(auto=False)` → 只跑本文件 addstrategy 的策略',
                 '多个策略共享同一份 K 线，绩效表分开输出',
                 '`bt.run()` 结束后的账户 / 统计表怎么读'],
        doc='../minibt_docs/docs/minibt_basic/1.7minibt_bt_class_intro.md',
        steps=['导入与内置数据', '多策略回测 + 绩效表'],
        summary=['`auto=False` 时不会自动扫描导入的策略，便于对比实验；',
                 '每个策略的成交 / 权益是独立账户，互不影响。'],
    ),
    'basic/indframe_backtest.ipynb': dict(
        title='指标自带回测：`ind.signal_backtest()`',
        intro='指标不只是画线：在 `step()` 里写买卖逻辑，就能用 '
              '`signal_backtest()` **一行回测**，拿到收益曲线与统计表。',
        bullets=['`BtIndicator.step()` 里写信号（`self.long()` / `self.short()`）',
                 '`signal_backtest()` 返回统计 / 曲线对象',
                 '同一指标也能 `backtest()` 走完整回测引擎'],
        doc='../minibt_docs/docs/minibt_basic/1.27minibt_indicator_backtest.md',
        steps=['导入与内置数据', '① 自定义指标（含 step 逻辑）',
               '② signal_backtest()：一行回测'],
        summary=['`step()` 是"逐根决策"的地方，写法与策略 `next()` 一致；',
                 '`signal_backtest()` 用 Cython 加速，比完整回测快很多。'],
    ),
    'basic/kline_run.ipynb': dict(
        title='`kline.run()`：把指标 / 策略 / 回测一次跑完',
        intro='`run()` 是 K 线对象的"跑一批东西"入口：可以传指标名、'
              '`Modify(...)` 表达式、策略子类，顺序执行并出图。',
        bullets=['`run(["ma1", Multiply(PandasTa.sma, dict(length=20))])` 的写法',
                 '一次挂多个指标（列表）', '`run()` 之后 `btplot()` 看结果'],
        doc='../minibt_docs/docs/minibt_basic/1.11minibt_internal_data_btdata_guide.md',
        steps=['导入与内置数据', 'run() + btplot()'],
        summary=['`run()` 只负责"算"，画图仍交给 `btplot()`；',
                 '`Multiply(...)` 用来把库方法包成"可复用的指标工厂"。'],
    ),

    # ----------------------------------------------------------------- test/
    'test/kline.ipynb': dict(
        title='KLine 全功能速查：属性 / 重采样 / 回放 / 运行',
        intro='`KLine` 是整套框架的数据根节点：行情、账户、订单、回放、'
              '指标都挂在它上面。本篇把**常用能力**逐条跑一遍，当作速查表。',
        bullets=['`broker` / `TargetPosTask` 等交易接口', '`resample()` / `replay()`',
                 '`run()` 跑指标', '蜡烛图样式开关（`Heikin_Ashi_Candles` 等）'],
        doc='../minibt_docs/docs/minibt_data/9.3_kline.md',
        steps=['导入与内置数据', '① 账户 / 下单接口', '② 目标仓位',
               '③ 重采样 resample()', '④ 回放 replay()', '⑤ run() 跑指标',
               '⑥ Heikin-Ashi 蜡烛', '⑦ 线性回归蜡烛'],
        summary=['KLine 既能当"数据容器"，也能当"交易入口"；',
                 '`resample()` / `replay()` 都返回**新的 KLine**，原对象不变。'],
    ),
    'test/indframe.ipynb': dict(
        title='IndFrame 全功能速查：多线指标',
        intro='`IndFrame` 是"多条线组成的一个指标"（MACD、布林带…）。'
              '本篇演示取值、画图、改样式、信号、转 `Line`。',
        bullets=['`macd.macdx` / `macd["macdx"]` 取列', '`btplot()` 画图',
                 '`line_style` / `signal_style` 就地改样式',
                 '`to_lines()` 拆成 `Line` 列表'],
        doc='../minibt_docs/docs/minibt_data/9.4_indframe.md',
        steps=['导入与内置数据', '① 构造 MACD（含高度）', '② 画图', '③ 取单列',
               '④ 信号：交叉', '⑤ 覆盖式赋值', '⑥ 样式：signal_style',
               '⑦ 样式：line_style', '⑧ to_lines() 拆线', '⑨ tail() 与类型',
               '⑩ 单列 tail()', '⑪ 再画一次（看改动生效）'],
        summary=['`IndFrame` 的列名就是 `lines`；`signal` 列参与箭头绘制；',
                 '改样式后重新 `btplot()` 才看得到效果（Notebook 里很方便）。'],
    ),
    'test/indframe_assign_build.ipynb': dict(
        title='IndFrame 构造与赋值：从零拼一个指标',
        intro='不继承 `BtIndicator` 也能造指标：直接 `IndFrame(...)` + 赋值 + '
              '声明 `lines` / `overlap` / 样式，然后挂到 K 线上。',
        bullets=['`IndFrame()` / `IndFrame(dict(...))` 两种构造',
                 '`df.close = ...` 与 `df["open"] = ...` 两种赋值',
                 '`get_indicator_kwargs()` 看当前指标设置',
                 '`overlap` / `lines` 决定主图还是副图'],
        doc='../minibt_docs/docs/minibt_data/9.4_indframe.md',
        steps=['导入', '① 空 IndFrame', '② 属性赋值', '③ 下标赋值',
               '④ 从 KLine 派生', '⑤ 查指标设置', '⑥ source_object',
               '⑦ 改 overlap', '⑧ 挂到图上'],
        summary=['手工构造适合"一次性计算"，长期复用建议写成 `BtIndicator`；',
                 '`lines` 必须和数据列数对齐，否则画图会错位。'],
    ),
    'test/indseries.ipynb': dict(
        title='IndSeries 全功能速查：单线指标',
        intro='`IndSeries` 是"一条线"的指标（均线、RSI…）。本篇演示取值、'
              '画图、改线型。',
        bullets=['`kline.close.sma()` 得到 IndSeries', '`btplot("last")` 只画尾部',
                 '`line_style` 就地改线型 / 颜色', '改完再画一次看效果'],
        doc='../minibt_docs/docs/minibt_data/9.5_indseries.md',
        steps=['导入与内置数据', '① 画 SMA', '② 只画最后一段',
               '③ 查看 line_style', '④ 改成 LineStyle()', '⑤ 再画一次'],
        summary=['IndSeries 上几乎所有 pandas Series 方法都能用（见 '
                 '`pandasseries.ipynb`）；',
                 '`btplot("last")` 适合看最近的形态，`btplot()` 全量。'],
    ),
    'test/indseries_build.ipynb': dict(
        title='IndSeries 构造与赋值：手工造一条线',
        intro='从零构造 `IndSeries`：切片赋值、改元素、声明 `lines`，'
              '再挂到 K 线上画出来。',
        bullets=['`IndSeries()` 空对象 → `series[:] = ...` 赋值',
                 '`series.iloc[9] = 100` 改单点',
                 '`series.kline` / `source_object` 看它挂在哪',
                 '`lines=[...]` 决定图例名'],
        doc='../minibt_docs/docs/minibt_data/9.5_indseries.md',
        steps=['导入', '① 空 IndSeries', '② 切片赋值', '③ 查 kline / source',
               '④ 画图', '⑤ 改单点', '⑥ 重新赋值', '⑦ 改图例名'],
        summary=['手工构造的 IndSeries 没有 `kline`（除非显式挂上去），'
                 '画图时要传 K 线；',
                 '`lines` 长度必须为 1（单线指标）。'],
    ),
    'test/indicatorsbase.ipynb': dict(
        title='IndicatorsBase 速查：属性 / 方法 / 数据 / 绘图',
        intro='`BtIndicator` 家族的公共基类能力一览：设置、数据访问、'
              '第三方库桥接、画图。',
        bullets=['`get_indicator_kwargs()` 看指标设置', '`kline` / `source_object`',
                 '`multi_apply()` 批量算', '`ta.pta_sma(...)` 第三方库桥接',
                 '`btplot(height=...)` 画图'],
        doc='../minibt_docs/docs/minibt_basic/1.9minibt_indicatorsbase_class_guide.md',
        steps=['导入与内置数据', '① 造一个 RSI', '② 指标设置', '③ 所属 K 线 / 类型',
               '④ 属性', '⑤ 方法', '⑥ multi_apply()', '⑦ 数据访问',
               '⑧ 第三方指标集成', '⑨ CoreFunc 调用', '⑩ 画图', '⑪ 改高度'],
        summary=['基类把"数据 / 参数 / 样式 / 绘图"四件事都备好了，'
                 '写指标只需实现 `next()`；',
                 '`ta.*` 是统一的第三方库入口（pta / talib / tulip …）。'],
    ),
    'test/line.ipynb': dict(
        title='Line 速查：单条线的样式与信号',
        intro='`Line` 是"图上的**一条线**"，能单独改线型、单独挂信号、'
              '单独控制是否跟随价格轴。',
        bullets=['从指标里取线：`pmax.long` / `pmax.thrend`',
                 '`line_style` 改线型', '`signal_style` + `set_label()` 改箭头',
                 '`overlap` / `isplot` / `follow` 三个开关'],
        doc='../minibt_docs/docs/minibt_basic/1.13minibt_internal_data_line_guide.md',
        steps=['导入与内置数据', '① 造 pmax 指标', '② 取一条线', '③ 改线型',
               '④ 造信号（交叉）', '⑤ 看信号样式', '⑥ 改信号样式',
               '⑦ 改标签', '⑧ overlap 开关', '⑨ isplot 开关', '⑩ follow 开关'],
        summary=['`Line` 是"最小可绘制单位"：改它只影响这一条线；',
                 '信号是 `Line` 的布尔序列，`set_label()` 控制文字与字号。'],
    ),
    'test/pair.ipynb': dict(
        title='Pair 指标全量：配对 / 协整 / 卡尔曼',
        intro='配对交易要的统计量（z-score、协整、Hurst、卡尔曼…）都在 '
              '`kline.pairtrading` 里，一次跑完全部算子看结果。',
        bullets=['需要两条序列的算子怎么传（`kline1`）',
                 '哪些算子在 `NON_KLINE_INDICATORS`（不能直接画图）',
                 '`vecm_based` / `kalman_filter` 的额外依赖'],
        doc='../minibt_docs/docs/minibt_api_reference/pair.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['配对类指标一律"主序列 + `kline1`"，传错会报参数错误；',
                 '`vecm_based` 需要 statsmodels，`kalman_filter` 需要 numpy 稳定实现。'],
    ),
    'test/pandasta.ipynb': dict(
        title='PandasTa 全量：174 个指标逐个跑',
        intro='`kline.pta` 是默认指标库（pandas_ta 口径）。本篇用**默认参数**'
              '把全部指标跑一遍，顺便看哪些需要额外参数。',
        bullets=['`get_pandas_explicit_methods()` 取出显式方法清单',
                 '默认参数下能算 / 不能算的分开记',
                 '`other` 里是需要额外序列或特殊参数的算子',
                 '最后用 `cross()` 组合两条线'],
        doc='../minibt_docs/docs/minibt_api_reference/pandasta.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['pandas_ta 的口径是 `length`；和 `talib` 的 `timeperiod` 不同；',
                 '默认参数失败通常是因为需要第二条序列（`series=`）。'],
    ),
    'test/talib.ipynb': dict(
        title='TaLib 全量：99 个指标逐个跑',
        intro='`kline.talib` 是 TA-Lib 口径（**大写方法名** + `timeperiod`）。'
              '本篇跑完全部指标，并和 PandasTa 对照。',
        bullets=['大写方法名与 `timeperiod` 参数',
                 '哪些指标需要额外输入（`high` / `low` / `volume`）',
                 '`MaType` 之类的枚举参数'],
        doc='../minibt_docs/docs/minibt_api_reference/talib.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['TA-Lib 的命名风格和后两个库都不一样，迁移时注意大小写；',
                 '数值上 TaLib 与 PandasTa 基本一致（极少数均线口径不同）。'],
    ),
    'test/tulip.ipynb': dict(
        title='TuLip 全量：104 个指标逐个跑',
        intro='`kline.tulip` 是 tulipy 口径（小写 + `period`）。'
              '本篇跑完全部指标；顺带演示向量运算（`sub` / `add`）。',
        bullets=['`period=` 而不是 `length` / `timeperiod`',
                 '哪些指标需要第二条序列', '向量运算方法（`sub/add/mul/div`）'],
        doc='../minibt_docs/docs/minibt_api_reference/tulip.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['tulipy 与 tulip-rs 是**两家库**：前者 `kline.tulip`（小写），'
                 '后者 `kline.tulip_rs`（大写）；',
                 'tulipy 需要本机编译，装不上时用 `tulip_rs` 替代。'],
    ),
    'test/finta.ipynb': dict(
        title='FinTa 全量：85 个指标逐个跑',
        intro='`kline.finta` 是 FinTa 口径（**大写** + `period`）。'
              '本篇跑完全部指标，输出可直接对照官方文档。',
        bullets=['大写方法名', '`period` 参数', '需要额外列的指标'],
        doc='../minibt_docs/docs/minibt_api_reference/finta.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['FinTa 纯 Python，装起来最省事（不需要编译）；',
                 '同指标结果与 TA-Lib 可能有微小差异（窗口口径）。'],
    ),
    'test/tqta.ipynb': dict(
        title='TqTa 全量：63 个天勤口径指标',
        intro='`kline.tqta` 是天勤（TqSdk）口径：大写 + 短参数'
              '（`short` / `long` / `m`）。',
        bullets=['短参数名的含义', '哪些指标需要 `high/low/volume`',
                 '与 TA-Lib 同指标的对比'],
        doc='../minibt_docs/docs/minibt_api_reference/tqta.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['天勤口径适合和 TqSdk 的图表 / 回测对齐；',
                 '参数名短，写策略时容易和 pandas_ta 混，注意别写错。'],
    ),
    'test/tqfunc.ipynb': dict(
        title='TqFunc 全量：28 个天勤函数',
        intro='`kline.tqfunc` 是天勤的**函数式**接口（小写 + `length`），'
              '返回 `IndSeries`，适合链式组合。',
        bullets=['函数式与门面式的区别', '`crossup` / `crossdown` 组合用法',
                 '和指标库同名函数的对照'],
        doc='../minibt_docs/docs/minibt_api_reference/tqfunc.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['函数式接口更贴近 TqSdk 文档，策略里可读性好；',
                 '结果类型与门面式完全一致（都是 IndSeries）。'],
    ),
    'test/tradingview.ipynb': dict(
        title='TradingView 全量：114 个 Pine 指标',
        intro='`kline.tradingview` 把 98 个 TradingView（Pine）指标 + 策略移植进 '
              'minibt，支持信号与主副图自动归属。',
        bullets=['`KLine(df)` 从 DataFrame 重建 K 线（Notebook 里常用）',
                 '哪些是"策略"（会带信号）', '哪些需要额外参数'],
        doc='../minibt_docs/docs/minibt_api_reference/tradingview.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['一页文档对应一个指标（见「三、TradingView指标」98 篇）✓；',
                 '策略型（名字里带 Strategy）会输出 long/short 信号。'],
    ),
    'test/btind.ipynb': dict(
        title='BtInd 全量：38 个内置指标',
        intro='`kline.btind` 是框架自带的轻量指标集（纯 numpy 实现，无第三方依赖），'
              '模块里还有 `signal_returns_stats()` 这种统计工具。',
        bullets=['哪些方法是指标、哪些是统计工具', '`pmax` 之类多线指标的返回结构',
                 '`signal_returns_stats()` 的用法'],
        doc='../minibt_docs/docs/minibt_api_reference/btind.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['btind 不依赖任何第三方库 → 装完 minibt 就能用 ✓；',
                 '工具类方法（stats / 统计）不在 `NON_KLINE_INDICATORS` 里，'
                 '但也画不了线，按需调用即可。'],
    ),
    'test/factors.ipynb': dict(
        title='Factors 全量：高阶因子工具',
        intro='`kline.factors` 是"多因子建模"工具集：`adaptive_weight_trend` 等，'
              '输入可以是任意 `IndSeries` / `IndFrame`。',
        bullets=['方法清单与依赖（部分需要 sklearn / scipy）',
                 '在 `IndSeries` 上直接调用（`rsi.factors.xxx()`）',
                 '`overlap=True` 让结果叠在主图'],
        doc='../minibt_docs/docs/minibt_api_reference/factors.md',
        steps=['导入 minibt', '内置数据（前 1000 根）', '清单工具：get_pandas_explicit_methods()', '默认参数逐个跑一遍', '需要额外参数的算子', '组合用法示例'],
        summary=['Factors 返回 `IndFrame`（可能多列）；',
                 '自适应权重类因子需要足够长的历史（建议 ≥ 200 根）。'],
    ),
    'test/pandasseries.ipynb': dict(
        title='IndSeries 上的 pandas 全家桶（43 个方法）',
        intro='`IndSeries` 继承了 pandas 的绝大部分方法：清洗、排序、'
              '变换、累积量……本篇 43 个单元格逐个走一遍，当速查表用。',
        bullets=['缺失值：`fillna` / `ffill` / `bfill` / `interpolate`',
                 '变换：`clip` / `where` / `mask` / `rank` / `pct_change`',
                 '归约排序：`sort_values` / `argsort` / `cummax`',
                 '转换：`reset_index` / `to_frame` / `__neg__`'],
        doc='../minibt_docs/docs/minibt_basic/1.12minibt_internal_data_series_guide.md',
        steps=['导入', '① 取负', '② take()', '③ filter()', '④ 自定义函数管道',
               '⑤ astype 布尔', '⑥ copy()', '⑦ 切片置 NaN', '⑧ fillna',
               '⑨ 改单点', '⑩ ffill', '⑪ bfill', '⑫ 查看',
               '⑬ replace', '⑭ interpolate', '⑮ clip', '⑯ 置 100',
               '⑰ rank(pct)', '⑱ where', '⑲ mask', '⑳ pct_change',
               '㉑ reset_index', '㉒ to_frame', '㉓ duplicated', '㉔ round',
               '㉕ diff', '㉖ copy(True)', '㉗ update', '㉘ sort_values',
               '㉙ sort_index', '㉚ argsort', '㉛ map', '㉜ apply',
               '㉝ isin', '㉞ between', '㉟ case_when', '㊱ isna',
               '㊲ 置 NaN', '㊳ notna', '㊴ notnull', '㊵ 置 1', '㊶ cummax'],
        summary=['`IndSeries` 的原地修改（`inplace=True`）会**直接改 K 线上的线**，'
                 '画图前记得想清楚；',
                 '不确定某方法是否存在：`dir(ind)` 或看本篇对应小节。'],
    ),
    'test/pandasdataframe.ipynb': dict(
        title='IndFrame 上的 pandas 全家桶（78 个方法）',
        intro='`IndFrame` 是 DataFrame 的子类，pandas 的表格 API 几乎都能用。'
              '本篇 78 个单元格按"构造 / 增删列 / 清洗 / 排序 / 统计 / 转换"'
              '分组过一遍，当速查表用。',
        bullets=['构造：空 / dict / 形状 / 从 DataFrame',
                 '增删改：`assign` / `insert` / `drop` / `pop` / `eval`',
                 '清洗：`fillna` / `dropna` / `replace` / `clip` / `round`',
                 '统计：`mean` / `corr` / `rank` / `rolling` 等'],
        doc='../minibt_docs/docs/minibt_basic/1.10minibt_internal_data_dataframe_guide.md',
        steps=['导入与内置数据', '① 原始数据', '② 取前两行', '③ 整列赋 0',
               '④ 取列与均值', '⑤ iloc 选行列', '⑥ iloc 切片', '⑦ 取一行',
               '⑧ loc 取列', '⑨ eval 新增列', '⑩ dtypes', '⑪ insert',
               '⑫ assign', '⑬ drop 列', '⑭ 构造 IndFrame(dict)',
               '⑮ take()', '⑯ 两列构造', '⑰ pipe', '⑱ astype',
               '⑲ copy', '⑳ fillna（含切片）', '㉑ fillna 全表',
               '㉒ 填充指定位置', '㉓ replace', '㉔ ffill', '㉕ clip',
               '㉖ rank', '㉗ sort_values', '㉘ 其它统计', '㉙ 聚合',
               '㉚ 自定义函数', '㉛ 转换类型', '㉜ drop 多列', '㉝ pop',
               '㉞ shift', '㉟ 从 DataFrame 构造', '㊱ 缺失处理',
               '㊲~㊾ 缺失 / 排序 / 统计', '㊿ 小结前的若干示例'],
        summary=['`IndFrame` 与 pandas 的差别只有一处：**列名必须在 `lines` 里**，'
                 '否则画图会漏线；',
                 '大表建议 `IndFrame(df)` 一次构造，别逐列赋值（慢）。'],
    ),

    # ---------------------------------------------------------------- plots/
    'plots/01_backtest_bokeh.ipynb': dict(
        title='01 · Bokeh 回测 —— EMA 通道突破',
        intro='**模式：Bokeh 引擎 + 回测**。演示 `bandstyle` 色带、'
              '`linestyle` 价格线与信号箭头在 **bokeh** 引擎下的渲染。',
        bullets=['Bokeh 引擎的回测出图（`btplot(gui="bokeh")`）',
                 '`bandstyle` 两条均线之间填色', '信号箭头与交易连线'],
        doc='../minibt_docs/docs/minibt_basic/1.29minibt_plot_modes.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['换引擎只改 `gui`；样式配置（PlotInfo）在三种引擎里语义一致。'],
    ),
    'plots/02_replay_bokeh.ipynb': dict(
        title='02 · Bokeh 回放 —— RSI 均值回归',
        intro='**模式：Bokeh 引擎 + K 线回放**。回放把历史逐根播完后再出图，'
              '用来检查"策略在历史上每根 K 线的决策"。',
        bullets=['`Bt(replay=True)` 的用法', '回放与回测的差别',
                 'RSI 超买超卖的信号位置'],
        doc='../minibt_docs/docs/minibt_basic/1.15minibt_kline_replay.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['回放会逐根调用 `next()`，比回测慢但能看到过程；',
                 '配合 desk 的播放条可以人工拖动时间轴。'],
    ),
    'plots/03_live_bokeh.ipynb': dict(
        title='03 · Bokeh 实时 —— Donchian 突破',
        intro='**模式：Bokeh 引擎 + 实时（模拟）**。不连账号，用本地数据'
              '模拟"逐根行情 + 策略下单 + 图表刷新"。',
        bullets=['实时模式的数据循环怎么写', '策略在实时下的下单接口',
                 'bokeh 图表增量刷新'],
        doc='../minibt_docs/docs/minibt_realtime/11.1_modes.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['示例**不联网、不下单**：只演示循环与画图；',
                 '真要实盘请按 11 章的账号 / 权限写法。'],
    ),
    'plots/04_backtest_pylightcharts.ipynb': dict(
        title='04 · pylightcharts 回测 —— EMA 交叉',
        intro='**模式：pylightcharts 原生窗口 + 回测**。'
              '展示原生窗口（WebView）里回测图的交互（缩放 / 十字线）。',
        bullets=['`Gui.Pylightcharts` 的用法', '回测结果的自然窗口渲染',
                 '与 bokeh 版结果对照'],
        doc='../minibt_docs/docs/minibt_basic/1.19minibt_lightweight_charts.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['原生窗口最流畅；Web 版适合远程 / 容器环境。'],
    ),
    'plots/05_replay_pylightcharts.ipynb': dict(
        title='05 · pylightcharts 回放 —— MACD 柱状',
        intro='**模式：pylightcharts + 回放**。看 MACD 柱状（`vbar`）与'
              '信号在回放过程中的表现。',
        bullets=['MACD 柱状样式（`vbar` / `vbar_base=0`）', '回放逐根推进',
                 '原生窗口的播放交互'],
        doc='../minibt_docs/docs/minibt_basic/1.15minibt_kline_replay.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['柱状指标的零轴用 `vbar_base` 指定，正负会自动上色。'],
    ),
    'plots/06_live_pylightcharts.ipynb': dict(
        title='06 · pylightcharts 实时 —— Pine 趋势',
        intro='**模式：pylightcharts + 实时（模拟）**。演示 Pine 风格指标'
              '在实时刷新下的表现。',
        bullets=['Pine 指标接入实时循环', '图表增量刷新', '信号实时追加'],
        doc='../minibt_docs/docs/minibt_realtime/11.1_modes.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['示例不联网、不下单，只演示"数据 → 指标 → 画图"的循环。'],
    ),
    'plots/07_backtest_pylightcharts_web.ipynb': dict(
        title='07 · pylightcharts（Web）回测 —— 布林带信号',
        intro='**模式：浏览器 + 回测**。`Gui.PylightchartsWeb` 把图渲染到'
              '浏览器标签页，适合 Jupyter / 远程桌面。',
        bullets=['`Gui.PylightchartsWeb` 的用法', '布林带上下轨 + 信号',
                 'Web 模式与原生模式差异'],
        doc='../minibt_docs/docs/minibt_basic/1.29minibt_plot_modes.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['Web 模式在容器里也能看（端口映射即可）；',
                 '`gui="jupyter"` 则直接嵌入 Notebook 单元格 ✓。'],
    ),
    'plots/08_replay_pylightcharts_web.ipynb': dict(
        title='08 · pylightcharts（Web）回放 —— Heikin-Ashi + SuperTrend',
        intro='**模式：浏览器 + 回放**。两个指标叠加（HA 蜡烛 + SuperTrend），'
              '演示多指标在回放里的稳定刷新。',
        bullets=['HA 蜡烛与 SuperTrend 叠加', '回放多指标不抖动',
                 'Web 模式下的播放交互'],
        doc='../minibt_docs/docs/minibt_basic/1.15minibt_kline_replay.md',
        steps=['导入依赖', '指标一：Heikin-Ashi', '指标二：SuperTrend', '策略定义', '运行 + 出图'],
        summary=['回放时指标要**逐根重算**，注意别写全量重算的重指标（会卡）。'],
    ),
    'plots/09_live_pylightcharts_web.ipynb': dict(
        title='09 · pylightcharts（Web）实时 —— 突破回踩',
        intro='**模式：浏览器 + 实时（模拟）**。演示"突破后回踩"形态在'
              '实时刷新里的信号追加。',
        bullets=['突破 / 回踩的指标组合', '实时增量刷新', '信号只在最后一根变化'],
        doc='../minibt_docs/docs/minibt_realtime/11.1_modes.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['实时示例统一"不联网、不下单"，可放心跑。'],
    ),
    'plots/10_live_bokeh_mock.ipynb': dict(
        title='10 · Bokeh 实时（本地 mock 行情）',
        intro='**模式：Bokeh + 本地 mock 实时**。完全不依赖行情源，'
              '用内置 CSV 模拟逐根推送，适合离线演示。',
        bullets=['mock 行情循环怎么写', 'bokeh 图表的增量刷新',
                 '没有账号也能演示"实时"'],
        doc='../minibt_docs/docs/minibt_realtime/11.9_stock_live.md',
        steps=['导入依赖', '指标定义（含样式）', '策略定义', '运行 + 出图'],
        summary=['本地 mock 是最安全的演示方式（离线 / 无账号 / 不下单）。'],
    ),
    'plots/12_desk_btplot.ipynb': dict(
        title='12 · Gui.Desk 指标 —— `btplot` 一行画进 minibt desk',
        intro='**模式：desk 界面 + btplot（指标）**。`ind.btplot(gui=Gui.Desk)` '
              '会把指标直接加到 desk 的本地图表里，之后可以继续手动画。',
        bullets=['`Gui.Desk` 的用法与好处（指标在桌面端继续编辑）',
                 'desk 里能接着做什么（叠加指标 / 改参数 / 布局 / 回放）',
                 '换引擎只改 `gui`'],
        doc='../minibt_docs/docs/minibt_basic/1.33minibt_desk_gui.md',
        steps=['导入依赖', '导入 minibt 名称', '取数据 + btplot(gui=Gui.Desk)'],
        summary=['desk 是把"脚本验证"和"人工复盘"接起来的最短路径；',
                 '同一条命令也能指定 `Gui.Pylightcharts` / `Web` / `jupyter`。'],
    ),
    'plots/13_desk_backtest.ipynb': dict(
        title='13 · Gui.Desk 回测 —— 在 desk 里看完整回测',
        intro='**模式：desk 界面 + 回测**。`Gui.Desk` 下 `bt.run()` 会把结果'
              '推到 desk 的策略回测页（绩效表 / 成交 / 曲​线）。',
        bullets=['`Bt(auto=False, gui=Gui.Desk)` 的组合', '回测结果在 desk 里怎么看',
                 '多指标 + 信号的样式传递'],
        doc='../minibt_docs/docs/minibt_basic/1.33minibt_desk_gui.md',
        steps=['导入依赖', '指标 / 策略定义', '回测（结果进 desk）'],
        summary=['desk 的回测页支持导出与逐笔查看，比控制台表格直观。'],
    ),
    'plots/14_desk_replay.ipynb': dict(
        title='14 · Gui.Desk 回放 —— 在 desk 里逐根复盘',
        intro='**模式：desk 界面 + K 线回放**。`Bt(replay=True, gui=Gui.Desk)` '
              '把回放交给 desk：可以手动播放 / 拖动时间轴。',
        bullets=['`replay=True` 与 desk 播放条配合', '回放中的指标逐根更新',
                 '人工复盘与自动回测的差别'],
        doc='../minibt_docs/docs/minibt_basic/1.15minibt_kline_replay.md',
        steps=['导入依赖', '指标 / 策略定义', '回放（进 desk）'],
        summary=['回放适合"教"和"查"（为什么这里不开仓），回测适合"量"。'],
    ),
    'plots/15_desk_live.ipynb': dict(
        title='15 · Gui.Desk 实时 —— 策略在 desk 里跑',
        intro='**模式：desk 界面 + 实时**。示例代码**不连账号**，演示如何把'
              '实时策略挂到 desk 上（真要实盘按 11 章配账号）。',
        bullets=['实时策略的启动方式', '账号从环境变量取（不写进文件）',
                 'desk 里怎么看运行状态'],
        doc='../minibt_docs/docs/minibt_realtime/11.1_modes.md',
        steps=['导入依赖', '指标 / 策略定义', '实时（未连账号只出图）'],
        summary=['**不要把账号密码写进文件**：用 `TQ_USER` / `TQ_PASS` 环境变量；',
                 '没登录时示例会退化成"只画图"，不会下单 ✓。'],
    ),

    # ---------------------------------------------------------------- data/
    'data/13_futu.ipynb': dict(
        title='富途（Futu OpenAPI）取数入门',
        intro='用富途 OpenD 取港股 / 美股 / A 股行情并画图。需要本机启动'
              ' FutuOpenD 并登录（示例会先检查网关是否可达）。',
        bullets=['`Bt.addStockapi()` 的调用方式', '港股 / 美股代码格式',
                 'K 线与指标一起画', '取不到数据时的报错怎么看'],
        doc='../minibt_docs/docs/minibt_data/9.8_datasources.md',
        steps=['导入 + 环境检查', '建立策略 / 账户', '取 K 线 + 指标', '多市场多周期', '日线示例', '异常与额度用尽'],
        summary=['富途额度有限（正股订阅数），用完记得退订；',
                 'OpenD 没启动时会明确报"未检测到 FutuOpenD 网关"。'],
    ),
}
