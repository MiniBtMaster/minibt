<p align="center">
  <img src=".github/assets/logo.png" width="120" alt="minibt desk logo">
</p>

<h1 align="center">minibt desk</h1>

<p align="center"><b>把行情、研究、策略和交易，都留在你自己的电脑里。</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-1f1f1f?style=flat-square" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20x64-1f1f1f?style=flat-square" alt="Platform: Windows x64">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-1f1f1f?style=flat-square" alt="Python 3.12 | 3.13">
  <a href="https://github.com/MiniBtMaster/minibt/releases"><img src="https://img.shields.io/github/v/release/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Latest release"></a>
  <a href="https://github.com/MiniBtMaster/minibt/stargazers"><img src="https://img.shields.io/github/stars/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Stars"></a>
  <img src="https://img.shields.io/badge/free-open%20source-f36b21?style=flat-square" alt="Free and open source">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <b>简体中文</b> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**一个运行在你自己的电脑上、从界面到工具链都开放可查的本地量化工作台。**

行情、图表、回测、策略实验室与可审计的 AI Agent，都在同一个桌面里。你的数据、策略、布局和日志留在本机，账号与密钥握在你自己手里；开源免费，不联网也能完整打开离线工作区。

<p align="center"><img src="docs/assets/desk-home.png" alt="minibt desk 离线工作区"></p>

> 截图：`minibt desk --offline`（v1.4.2，Windows，内置 `l2609_60` 示例数据）。
> 内置 CSV（`sample_btc_daily`、`sample_eth_daily`、`sample_spy_daily` 与期货样例）全部是**合成演示数据**，不是真实行情。

## 开放设计

minibt desk 不是一坨封闭的大应用，而是一套本地优先的平台 + 清晰分工的模块。

- **本地优先，不是云端锁定。** 行情缓存、布局、策略、日志和模拟账户都在你的机器上；`--offline` 不需要任何行情账号，也能打开本地图表和示例数据。
- **同一套契约，内外一视同仁。** 数据源、指标、策略都通过公开契约和 `PluginManifest` 接入；内置能力与第三方扩展走同一套发现、启用和检查机制。
- **人和 AI 使用同一套动作。** 你在界面里能做的事，PI 助手、MCP 和 CLI 也能通过同一条命令表 / 工具表完成；每一次工具调用都有卡片记录，危险操作与实盘下单需要按权限确认。
- **从研究到交易，共用同一套策略代码。** 指标、回测、回放、模拟和（已支持的）实盘共用 Python 策略；回测结果可导出复现清单与分享报告。
- **没有魔法，全部可查。** 数据来自哪里、是否延迟、缺口多少、行情源是否健康、AI 改了哪一步，都尽量在界面上给出出处与状态。

<p align="center"><img src="docs/assets/desk-slideshow.gif" alt="minibt desk 功能轮播演示"></p>

## 核心模块

**行情与市场：报价、筛选、热力图和自选。** 多市场放在同一个报价页里。
- 市场分类覆盖全部、期货、股票、加密货币与全球；类型 / 交易所筛选、搜索、虚拟滚动报价表、sparkline、底部跑马灯
- 自选与分组、行情表、涨跌 / 异动 / 区间提醒、股票筛选器、热力图与下钻、财经日历与资讯、品种详情
- 多路行情源：天勤（TQSDK）、CTP / XTP 柜台、富途 OpenD、Binance / Bybit / OKX、Yahoo 延迟全球行情、Swissquote 实时外汇、MT5、IB
- 行情源健康状态机：状态面板、失败退避、停止加载 / 重连、断线暂停提示与恢复补偿；数据质量（合成 / 本地 / 实时 / 延迟 / 历史）、缺口与末根过旧提示
- 本地数据：CSV、Parquet、通达信本地数据、行情录制；导入的文件可以挂指标、挂策略、跑回测

<p align="center"><img src="docs/assets/desk-quote1.png" alt="minibt desk 行情报价列表"></p>
<p align="center"><img src="docs/assets/desk-quote2.png" alt="minibt desk 行情热力图"></p>

**看盘图表：TradingView 风格的 Python 原生图表。**
- 多图布局：单图、双图、三图、四图、六图、九图等预设，每格独立合约 / 周期 / 指标，布局可保存、导入、导出
- 20 种图表类型：美国线、K 线、空心 K 线、黑金 K 线、成交量蜡烛、线形、阶梯线、面积、HLC 区域、基线、柱状、高-低、平均 K 线、Renko 砖形图、Kagi 卡吉图、P&F 点数图、Line Break、Range 与 Footprint 足迹图
- 指标就是 Python：内置 Pandas-TA、TA-Lib、TradingView、Tulip、FinTA、BtInd、TqTa、TqFunc、Factors、Pair、Alpha101 / Alpha191 等指标库；支持自定义 `BtIndicator`、参数持久化、主副图与共享副图
- 画线与预警：趋势线、水平线、通道、斐波那契、形态、箭头、文本等画线工具与工具箱；价格 / 指标线 / 指标信号 / 画线条件预警，支持多条件组合、冷却重复触发、声音 / 桌面 / Ops 通知
- 看盘细节：二级报价、盘口 / DOM、成交量分布、比较商品、时区切换、休市缺口压缩、逐 K 线回放、多周期策略自动分格；右侧栏集成自选、预警、对象树、数据质量与 PI 会话

<p align="center"><img src="docs/assets/desk-chart.png" alt="minibt desk 看盘图表页"></p>

**量化研究与回测：从想法到可复现结果。**
- 策略 API 简洁：约 20 行即可完成一个完整策略；`Bt().run()` 默认使用 pylightcharts 原生窗口，也支持 Bokeh 与浏览器模式
- 双回测引擎：逐 K 线策略回测 + Cython 信号级快速回测；权益曲线、回撤、交易明细、止损止盈、多策略对比
- 参数优化：网格搜索、Optuna 贝叶斯优化，单目标 / 多目标 / 加权；优化过程与试验表在策略实验室中查看
- 研究工作台：`minibt.lab` 提供因子评估、walk-forward、Sharpe / PSR / DSR / PBO、bootstrap、实验台账与准入门槛
- 策略编辑器：LSP（补全 / 悬停 / 跳转 / 诊断）、断点调试、热重载、草稿恢复、历史快照、模板与代码片段、分屏与只读叠加
- 结果输出：可复现 manifest（`minibt repro show / verify`）、自包含 HTML 分享报告、CSV / JSON 导出

<p align="center"><img src="docs/assets/desk-lap.png" alt="minibt desk 策略实验室"></p>

**AI Agent：PI 助手、MCP 与 CLI 共用可审计工具。**
- 应用内 PI 助手：独立 PI 工作区、图表右侧栏 PI 会话页、悬浮球；工具卡片显示 Agent 调用了哪些 desk 命令，支持多会话、分支 / 重新生成、上下文压缩、费用 / 用量显示
- 对外连接：标准输入输出 MCP 服务器（`python -m minibt.desk.mcp`）、HTTP / CLI 脚本入口（`python -m minibt.desk.cli`）与 VS Code 扩展 `minibt-charts`
- 权限与审计：危险工具确认卡、实盘下单二次确认、风险审计字段、审计日志 `~/.minibt/ai/audit.jsonl`；模型与 API Key 配置留在本机
- 模型配置：在 PI 中接入你选择的模型供应商，Agent 通过显式工具读取当前图表 / 回测上下文，而不是隐藏动作

<p align="center"><img src="docs/assets/desk-pi.png" alt="minibt desk PI 助手"></p>

**交易、账户与行情源：模拟默认，实盘显式确认。**
- 账户与交易：账户概览卡、持仓 / 委托 / 成交 / 未成委托、下单 / 平仓 / 撤单 / 反手 / 全撤、模拟账户与多账户切换（按页面 / 图格隔离）
- 接入通道：TQSDK 天勤期货（快期模拟 / 实盘）、CTP / XTP 期货柜台、富途 OpenD 股票与模拟交易、本地模拟账户；加密货币目前为只读行情
- 回放与模拟：逐 K 线回放、本地模拟撮合与台账、策略实盘多进程运行与停止
- 安全边界：本地优先、默认只绑定 `127.0.0.1`；API Token、MCP 工具作用域和实盘确认均可配置；不把账号凭据与第三方行情数据打进安装包

<p align="center"><img src="docs/assets/desk-chart-pi.png" alt="minibt desk 图表与 PI 助手"></p>

**开发者与扩展：把数据、指标、策略变成可复用插件。**
- 插件系统：`PluginManifest`、`PluginRegistry` 与桌面插件管理页；支持适配器、策略、指标等类型，内置与第三方插件走同一套索引导出 / 校验 / 认证流程
- 贡献模板：`contrib/templates/` 提供数据适配器、策略、指标模板与合成 fixtures；提交前运行 `python scripts/check_plugin_templates.py`
- 扩展入口：Python 指标 / 策略、MCP 工具、命令表、模块 SDK、VS Code 扩展；公开契约包括 `BacktestResult`、`DataCatalog`、`ChartModel`、`PluginManifest` 等
- 本地开发者工具：`minibt doctor` 环境体检、`minibt bench` 性能基准、`minibt plugins` 插件索引、`python -m minibt desk.headless` 无头服务

## 社区与扩展

社区贡献的数据适配器、策略和指标使用与官方相同的公开契约，可直接通过插件系统启用与检查。

- 贡献模板与评审清单：[`contrib/README.md`](contrib/README.md) · [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md)
- 插件模板说明：[`docs/en/plugin-templates.md`](docs/en/plugin-templates.md)
- 行为准则：[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · 安全问题：[`SECURITY.md`](SECURITY.md)
- 贡献指南：[`CONTRIBUTING.md`](CONTRIBUTING.md)

## 使用指南

新接触 minibt desk？先跑一遍离线工作区，再按场景挑一篇 5 分钟指南：

- 文档索引：[`docs/en/README.md`](docs/en/README.md) · 完整中文文档：[minibt.cn](https://www.minibt.cn)
- 中文指南：[minibt 回测框架使用指南](docs/zh/backtest-framework.md) · [版本更新亮点](docs/zh/release-highlights.md) · [VS Code 扩展 minibt-charts](docs/zh/minibt-charts.md)
- 5 分钟上手：[回测](docs/en/quickstart-backtest.md) · [CSV / Parquet](docs/en/quickstart-csv.md) · [MCP / Agent](docs/en/quickstart-mcp.md) · [Docker / 无头](docs/en/quickstart-docker.md)
- 专题教程：[本地 CSV 图表与回测](docs/en/tutorial-csv-desk.md) · [加密货币只读行情](docs/en/tutorial-crypto.md) · [美股 / 港股](docs/en/tutorial-us-stocks.md)
- 演示与原型：[60 秒演示脚本](docs/en/demo-60s.md) · [浏览器 Playground](docs/en/playground/index.html) · [示例分享报告](docs/en/report-example.html)
- 发布与校验：[全局预览说明](docs/en/global-preview.md) · [性能基准](docs/en/benchmark.md) · [发布检查清单](docs/RELEASE_CHECKLIST.md) · [机器可读摘要](docs/en/llms.txt)

## 快速开始

从 [Releases](https://github.com/MiniBtMaster/minibt/releases) 下载 Windows 安装包运行，或者从源码 / PyPI 启动：

```bash
pip install minibt
minibt desk --offline          # 桌面窗口（Qt）
# 或：minibt desk --offline --browser   # 浏览器壳
```

接国内期货（天勤 / 快期模拟）时可传入账号，或直接在登录框里登录：

```bash
minibt desk --user 账号 --password 密码
minibt desk --user 账号 --password 密码 --no-stocks
minibt desk --futu-host 127.0.0.1 --futu-port 11111   # 股票：本机 FutuOpenD
```

**当前平台支持：**

| 路径 | 状态 |
|---|---|
| Windows x64 桌面安装包 | 可用（**未签名**，SmartScreen 可能提示） |
| `pip install minibt` + `minibt desk` | Windows 可用；macOS / Linux 的 Qt 窗口取决于 Qt / WebEngine 环境 |
| 浏览器壳 / 无头服务 | `minibt desk --browser`、`python -m minibt.desk.headless` |
| Docker / 自托管 | 本地 `Dockerfile` / `docker-compose.yml` 可用（镜像发布尚未进行） |
| 浏览器 Playground | 本地静态原型（`docs/en/playground/index.html`），托管版本尚未发布 |
| 英文界面 | Beta：`Settings → language`（设置里的界面语言）；源语言仍以中文优先 |

> 详细平台矩阵与已知限制见 [`docs/en/global-preview.md`](docs/en/global-preview.md)。
> 开发与本地检查：`python minibt/scripts/check_all.py`、`pytest -q`；完整打包与发布流程见 [`RELEASING.md`](RELEASING.md) 与 [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md)。

## 数据从哪里来

minibt desk **不自带第三方行情数据**。数据来自你本机配置的行情源、网关与本地文件，抓取到的数据保存在本机，之后的读取优先走本地缓存。

- **国内期货：** 天勤 TQSDK（快期模拟 / 实盘）、CTP / XTP 期货柜台；需要天勤账号或券商 / 仿真柜台与对应运行时。
- **股票：** 富途 OpenAPI（本机 FutuOpenD，默认 `127.0.0.1:11111`），支持港股 / 美股等富途覆盖的市场。
- **加密货币：** Binance、Bybit、OKX 的公开行情接口（当前只读行情）。
- **全球与实时行情：** Yahoo 延迟行情（全球指数 / 外汇 / 商品 / 美债收益率 / 加密）、Swissquote 实时外汇 / 贵金属、MetaTrader 5、Interactive Brokers（按本机已配置的网关 / 终端能力）。
- **本地与离线：** CSV、Parquet、通达信本地数据（`.day` / `.lc5` / `.lc1`）与行情录制；示例 CSV 全部为合成数据。

每个上游都有自己的使用条款。连接、存储、导出或再分发任何数据前，请先确认你有相应权利。数据源合规清单与注意事项见 [`DATA_SOURCES.md`](DATA_SOURCES.md)。

## 已知边界

- Python **3.12 / 3.13** 发布 wheel；3.14 代码已适配，但上游依赖的 cp314 轮子尚未齐备。
- 桌面安装包目前仅 **Windows x64** 且**未签名**；离线验证不连接真实券商 / 交易所，实盘交易需要你在自己的环境里按提示确认和测试。
- 内置示例数据是合成数据，不是真实行情；浏览器 Playground 与示例报告是本地静态原型。桌面端图表页与策略实验室已支持导出**自包含静态 HTML 分享报告**，但托管发布尚未实现（hosted report publishing is not implemented）。
- 英文 UI 为 Beta（`Settings → language`），源字符串仍以中文为主；演示视频 / 5 分钟教程的分镜与字幕草稿在本地的 [`docs/en/demo-60s.md`](docs/en/demo-60s.md) 等文档里，最终录屏、配音与上传是手动步骤。
- 回测是历史模拟，**不保证未来收益**；本项目不是投资建议。交易默认使用模拟账户，实盘下单需要显式确认。
- 第三方策略、脚本、插件以你的用户权限运行，执行前请自行审查代码。

## 路线图

交易与实盘执行扩展 · 社区插件与模板生态 · 托管分享报告 / 在线 Playground · 已签名安装包与更多平台验证。

## 支持项目

如果 minibt desk 对你有帮助，欢迎：

- 点一个 Star，让更多人找到这个本地量化工作台；
- 在 [GitHub Issues](https://github.com/MiniBtMaster/minibt/issues) 报告问题或提出需求（欢迎中英文）；
- 通过 [`CONTRIBUTING.md`](CONTRIBUTING.md) / [`contrib/README.md`](contrib/README.md) 提交数据源、指标、策略或文档贡献；
- 参与 [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) 与 [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md) 的社区评审。

## 许可证与致谢

minibt / minibt desk 采用 [Apache-2.0](LICENSE) 许可证。它建立在许多开源项目之上，包括 TradingView Lightweight Charts™（Apache-2.0）、pylightcharts 与 lightweight-charts-python（MIT）；完整署名与历史 MIT 许可声明见 [NOTICE](NOTICE)。

minibt desk 不是投资建议。
