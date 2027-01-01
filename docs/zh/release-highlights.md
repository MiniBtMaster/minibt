# minibt 版本更新亮点

> 本页为 minibt 版本更新亮点与核心优势中文说明。

## 🆕 v1.4.2 更新亮点

**1.4.2** 修复蜡烛指标副图空白 / OHLC 图例 `--`、新 K 线 MACD 消失（`Value is null`）、
策略重新加图 `TargetPosTask` 已结束、切换本地数据卡死、关窗后台线程 stdout 异常，
并完成策略 / 指标同拍合并推送、前端逐条异常隔离与继续拆包；配套前端
**`pylightcharts 0.2.6`**（`desk.js?v=afee3ef8`）。

- **图表稳定性**：内置 6 个常用指标（MA/EMA/BOLL/MACD/KDJ/RSI）新 K 线首拍改为完整重算 +
  统一差分；窗口滑动 `dropBefore` 裁旧点重建；压缩时间轴 `_mapRows()` 去除夹边产生的
  重复虚拟时间戳，修复生产版 LWC 折线 `Value is null`。
- **策略 / 指标推送**：带策略 + 指标的图表页同拍合并为 1 条指标补丁（每页每拍 ≤1），
  同合约多页 `chart:X~2` 策略线 / MACD 互不串页；策略删除后编辑重新加图不再报
  `TargetPosTask` 已结束。
- **前端异常隔离**：`apply()` / `applyLast()` / `_replaceSeriesData()` 逐条 `try/catch`，
  异常写入图例错误徽标 + 诊断包记录，不再一条坏序列拖垮整批指标。
- **蜡烛 / 本地数据 / VP**：WS 二进制帧新增 `candles` 形状；蜡烛副图按 pane 保留；
  本地切换数据先出 K 线后台算指标；VP 自绘层修复整图消失与样式。
- **拆包与性能**：键盘精灵 `desk-chart-sprite.js`、PI 模型/技能 `desk-editor-pi-dialogs.js`
  独立懒加载；`desk-chart-core.js` 152KB / 190KB、`desk-chart-dialogs.js` 25.6KB / 30KB、
  `desk-editor-panel.js` 84.2KB / 100KB，全部路由预算无 WARN。

## 🆕 v1.4.1 更新亮点

**1.4.1** 聚焦行情源稳定性、数据质量、安全边界与全球化体验（Python 公共 API 零破坏），配套前端 **`pylightcharts 0.2.5`**（`desk.js?v=062d280a`）。

- **行情源健康与停止加载**：Talyx 风格状态机（5/10/20/40s capped backoff、最多 4 次 / 300s）、状态条与右侧行情源面板、登录页联动、主线程禁阻塞 guard、取消加载 / 重试。
- **数据质量与断线补偿**：合成样例 / 本地 / 实时 / 延迟 / 历史标识、缺口与末根过旧检测、断线事件持久化与恢复后补偿刷新（K 线 + 盘口）。
- **全球化与分享**：English UI（DOM i18n 层）、首次进入 3 步任务卡、自包含 HTML 分享报告、插件模板、Docker / Benchmark / 对比页 / 5 分钟教程。
- **PI / MCP 安全与诊断**：危险工具确认卡、风险审计字段、本机桥 Host/Origin/请求体加固；诊断包含数据质量、性能摘要、脱敏配置与断线历史。
- **包体优化**：预警 / 指标选择器 / 模板 / 商品搜索拆分到 `desk-chart-dialogs.js` 按需加载，`desk-chart-core.js` 约 627KB。

## 🆕 v1.4.0 更新亮点

**1.4.0 正式版**把原 1.4.1 / 1.4.2 两轮未发布内容合并发布，**Python 公共 API
零破坏**，配套前端 **`pylightcharts 0.2.4`**（`desk.js?v=95328d00`）。

- **🔬 minibt.lab 研究流水线**：Sharpe / PSR / DSR / PBO / bootstrap、
  因子评估、walk-forward、参数扫描、实验台账、五阶段门槛；配套 `minibt lab` CLI。
- **🧪 策略实验室 / 因子 / 组合 / 工作流 / RL**：desk 七类实验室页面；
  因子图表对齐 qlib、多因子、组合回测 / 容量 / 连续合约、一条配置跑完的
  工作流、DQN 仓位训练与多 seed 评估。
- **📈 图表与回放**：多周期 K 线同页显示、多周期回放、TV 指标闪烁修复、
  马尔可夫 / HMM 指标、马丁配对教学策略。
- **💼 账户 / 下单 / 行情源**：下单 / 平仓 / 撤单 / 买卖盘按「页 + 格」取账户；
  CTP / XTP / 富途与天勤按合约隔离；实盘撤单与默认账户路由修复。
- **🤖 MCP / 安装 / Qt**：新增 `desk_chart_context` / `desk_analysis_pack`、
  `desk_local_account`、多页状态；`minibt.packs` 缺包提示、
  `minibt.qt`（PySide6 兼容）、可选 `minibt[xtp]`。
- **🖥 desk 体验**：同合约多页隔离、首页分组 / 事件日历、编辑器 LSP /
  临时文件另存 / 断点调试、播放条稳定滚动、三级菜单与 PI 页面重排。

### 依赖与打包

- Python **3.12 / 3.13** 各一份 wheel；3.14 等上游 `pandas-ta` 等 cp314 轮子。
- 必需依赖未新增；XTP 可选：`pip install "minibt[xtp]"`（`openctp-ctp==6.6.9.9`）。
- 前端下限：`pylightcharts>=0.2.4`。

## 🆕 v1.3.9 更新亮点

**1.3.9 / 1.3.10 合并发布**：Python 3.13 支持、指标库大扩充、
交易系统、通达信本地数据、desk 终端一整轮修复；**Python 公共 API 零破坏**，
配套 `pylightcharts 0.2.3`。

- **🐍 Python 3.12 / 3.13 各一份 wheel**（3.14 代码已适配，待上游依赖）；
  没编 Cython 时 `zigzag` / `signal_profit` 自动走纯 Python 兜底。
- **📊 指标库扩充**：ferro-ta / tulip-rs / vector-ta / wickra / kand / pta_rs
  6 个 Rust 库，Alpha101 / Alpha191 共 292 因子，ZigZag、交易系统 31 个。
- **📥 通达信本地数据**：`.day` / `.lc5` / `.lc1` 直接进策略与 desk 本地图表。
- **📈 图表与回放**：多周期、止损止盈线、成交量分布、布局悬停卡片、
  事件圆点、回放信号去重 / 平仓、指标参数持久化。
- **🖥 desk**：同合约多页隔离、自选分组管理、事件日历、最近打开按来源分流、
  编辑器 LSP / 源码 / 临时文件另存、本地账户市价交易。
- **🤖 MCP**：新增 `desk_local_account`、多页打开 / 关闭、`desk_status` 多页详情；
  命令 / 工具对照表持续校验。
- **⚙️ 工程**：指标运算改函数表（3.13 兼容）、扩展加载入口、依赖轮子就绪度脚本、
  文档与测试补齐。

## ✨ 核心优势

- **🚀 极简开发**：约 20 行代码即可完成一个完整策略，无需关心底层细节，精力聚焦策略思想。
- **📊 指标即插即用**：内置 10+ 指标库（Pandas-TA、TA-Lib、TradingView、Tulip、FinTA、BtInd、TqTa、TqFunc、Factors、Pair 等），数千个指标一行调用。
- **⚡ 高性能回测**：信号级 Cython 快速回测 + 完整策略回测双引擎，回测/实盘同一套策略代码，零改写切换。
- **🎯 内置优化器**：网格搜索 / Optuna 贝叶斯优化，单目标 / 多目标 / 加权，收益、胜率、夏普、回撤等指标一键寻优。
- **🖥️ 可视化 & 回放**：**三个引擎 × 三种场景 = 九种模式** —— 引擎为 **Bokeh**（浏览器，纯 bokeh server）、**纯 pylightcharts**（原生窗口）、**pylightcharts_web**（浏览器 + SSE）；场景为**回测 / 回放 / 实时**，支持逐 K 线回放，直观观察信号与交易过程。
- **🤖 智能交易**：集成 ElegantRL 强化学习，让策略具备自适应能力。
- **🏷️ 逐点信号文本**：信号点可就地标注**不同文本**（支持多行），样式（字号 / 颜色 /
  行距 / 偏移 / 字体 / 底色 / 边框）**一套参数**在 bokeh 与 pylightcharts 两个图表上同时生效。
- **🔗 实盘对接**：基于 TQSDK（天勤）无缝连接期货实盘，支持图表 / 后台串行 / 多进程并行三种部署模式。
