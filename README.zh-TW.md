<p align="center">
  <img src=".github/assets/logo.png" width="120" alt="minibt desk logo">
</p>

<h1 align="center">minibt desk</h1>

<p align="center"><b>把行情、研究、策略和交易，都留在你自己的電腦裡。</b></p>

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
  <a href="README.zh-CN.md">简体中文</a> ·
  <b>繁體中文</b> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**一個運行在你自己的電腦上、從介面到工具鏈都開放可查的本地量化工作台。**

行情、圖表、回測、策略實驗室與可審計的 AI Agent，都在同一個桌面裡。你的資料、策略、版面與日誌留在本機，帳號與金鑰握在你自己手裡；開源免費，不連線也能完整開啟離線工作區。

<p align="center"><img src="docs/assets/desk-home.png" alt="minibt desk 離線工作區"></p>

> 截圖：`minibt desk --offline`（v1.4.1，Windows，內建 `l2609_60` 範例資料）。
> 內建 CSV（`sample_btc_daily`、`sample_eth_daily`、`sample_spy_daily` 與期貨範例）全部是**合成示範資料**，不是真實行情。

## 開放設計

minibt desk 不是一坨封閉的大應用，而是一套本地優先的平台 + 清晰分工的模組。

- **本地優先，不是雲端鎖定。** 行情快取、版面、策略、日誌和模擬帳戶都在你的機器上；`--offline` 不需要任何行情帳號，也能開啟本地圖表和範例資料。
- **同一套契約，內外一視同仁。** 資料源、指標、策略都透過公開契約和 `PluginManifest` 接入；內建能力與第三方擴充走同一套探索、啟用與檢查機制。
- **人和 AI 使用同一套動作。** 你在介面裡能做的事，PI 助手、MCP 和 CLI 也能透過同一條命令表 / 工具表完成；每一次工具呼叫都有卡片紀錄，危險操作與實盤下單需要按權限確認。
- **從研究到交易，共用同一套策略程式碼。** 指標、回測、回放、模擬和（已支援的）實盤共用 Python 策略；回測結果可匯出可重現清單與分享報告。
- **沒有魔法，全部可查。** 資料來自哪裡、是否延遲、缺口多少、行情源是否健康、AI 改了哪一步，都盡量在介面上給出來源與狀態。

<p align="center"><img src="docs/assets/desk-slideshow.gif" alt="minibt desk 功能輪播示範"></p>

## 核心模組

**行情與市場：報價、篩選、熱力圖和自選。** 多市場放在同一個報價頁裡。
- 市場分類涵蓋全部、期貨、股票、加密貨幣與全球；類型 / 交易所篩選、搜尋、虛擬滾動報價表、sparkline、底部跑馬燈
- 自選與分組、行情表、漲跌 / 異動 / 區間提醒、股票篩選器、熱力圖與下鑽、財經日曆與資訊、品種詳情
- 多路行情源：天勤（TQSDK）、CTP / XTP 櫃台、富途 OpenD、Binance / Bybit / OKX、Yahoo 延遲全球行情、Swissquote 即時外匯、MT5、IB
- 行情源健康狀態機：狀態面板、失敗退避、停止載入 / 重連、斷線暫停提示與恢復補償；資料品質（合成 / 本地 / 即時 / 延遲 / 歷史）、缺口與末根過舊提示
- 本地資料：CSV、Parquet、通達信本地資料、行情錄製；匯入的檔案可以掛指標、掛策略、跑回測

<p align="center"><img src="docs/assets/desk-quote1.png" alt="minibt desk 行情報價列表"></p>
<p align="center"><img src="docs/assets/desk-quote2.png" alt="minibt desk 行情熱力圖"></p>

**看盤圖表：TradingView 風格的 Python 原生圖表。**
- 多圖版面：單圖、雙圖、三圖、四圖、六圖、九圖等預設，每格獨立合約 / 週期 / 指標，版面可儲存、匯入、匯出
- 20 種圖表類型：美國線、K 線、空心 K 線、黑金 K 線、成交量蠟燭、線形、階梯線、面積、HLC 區域、基線、柱狀、高-低、平均 K 線、Renko 磚形圖、Kagi 卡吉圖、P&F 點數圖、Line Break、Range 與 Footprint 足跡圖
- 指標就是 Python：內建 Pandas-TA、TA-Lib、TradingView、Tulip、FinTA、BtInd、TqTa、TqFunc、Factors、Pair、Alpha101 / Alpha191 等指標庫；支援自訂 `BtIndicator`、參數持久化、主副圖與共享副圖
- 畫線與預警：趨勢線、水平線、通道、斐波那契、形態、箭頭、文字等畫線工具與工具箱；價格 / 指標線 / 指標訊號 / 畫線條件預警，支援多條件組合、冷卻重複觸發、聲音 / 桌面 / Ops 通知
- 看盤細節：二級報價、盤口 / DOM、成交量分佈、比較商品、時區切換、休市缺口壓縮、逐 K 線回放、多週期策略自動分格；右側欄整合自選、預警、物件樹、資料品質與 PI 會話

<p align="center"><img src="docs/assets/desk-chart.png" alt="minibt desk 看盤圖表頁"></p>

**量化研究與回測：從想法到可重現結果。**
- 策略 API 簡潔：約 20 行即可完成一個完整策略；`Bt().run()` 預設使用 pylightcharts 原生視窗，也支援 Bokeh 與瀏覽器模式
- 雙回測引擎：逐 K 線策略回測 + Cython 訊號級快速回測；權益曲線、回撤、交易明細、停損停利、多策略對比
- 參數最佳化：網格搜尋、Optuna 貝氏最佳化，單目標 / 多目標 / 加權；最佳化過程與試驗表在策略實驗室中查看
- 研究工作台：`minibt.lab` 提供因子評估、walk-forward、Sharpe / PSR / DSR / PBO、bootstrap、實驗台帳與准入門檻
- 策略編輯器：LSP（補全 / 懸停 / 跳轉 / 診斷）、斷點除錯、熱重載、草稿恢復、歷史快照、範本與程式碼片段、分割畫面與唯讀疊加
- 結果輸出：可重現 manifest（`minibt repro show / verify`）、自包含 HTML 分享報告、CSV / JSON 匯出

<p align="center"><img src="docs/assets/desk-lap.png" alt="minibt desk 策略實驗室"></p>

**AI Agent：PI 助手、MCP 與 CLI 共用可審計工具。**
- 應用內 PI 助手：獨立 PI 工作區、圖表右側欄 PI 會話頁、懸浮球；工具卡片顯示 Agent 呼叫了哪些 desk 命令，支援多會話、分支 / 重新生成、上下文壓縮、費用 / 用量顯示
- 對外連接：標準輸入輸出 MCP 伺服器（`python -m minibt.desk.mcp`）、HTTP / CLI 腳本入口（`python -m minibt.desk.cli`）與 VS Code 擴充 `minibt-charts`
- 權限與審計：危險工具確認卡、實盤下單二次確認、風險審計欄位、審計日誌 `~/.minibt/ai/audit.jsonl`；模型與 API Key 設定留在本機
- 模型設定：在 PI 中接入你選擇的模型供應商，Agent 透過顯式工具讀取目前圖表 / 回測上下文，而不是隱藏動作

<p align="center"><img src="docs/assets/desk-pi.png" alt="minibt desk PI 助手"></p>

**交易、帳戶與行情源：模擬預設，實盤顯式確認。**
- 帳戶與交易：帳戶概覽卡、持倉 / 委託 / 成交 / 未成委託、下單 / 平倉 / 撤單 / 反手 / 全撤、模擬帳戶與多帳戶切換（按頁面 / 圖格隔離）
- 接入通道：TQSDK 天勤期貨（快期模擬 / 實盤）、CTP / XTP 期貨櫃台、富途 OpenD 股票與模擬交易、本地模擬帳戶；加密貨幣目前為唯讀行情
- 回放與模擬：逐 K 線回放、本地模擬撮合與台帳、策略實盤多程序運行與停止
- 安全邊界：本地優先、預設只綁定 `127.0.0.1`；API Token、MCP 工具作用域和實盤確認均可設定；不把帳號憑證與第三方行情資料打進安裝包

<p align="center"><img src="docs/assets/desk-chart-pi.png" alt="minibt desk 圖表與 PI 助手"></p>

**開發者與擴充：把資料、指標、策略變成可重用外掛。**
- 外掛系統：`PluginManifest`、`PluginRegistry` 與桌面外掛管理頁；支援轉接器、策略、指標等類型，內建與第三方外掛走同一套索引匯出 / 驗證 / 認證流程
- 貢獻範本：`contrib/templates/` 提供資料轉接器、策略、指標範本與合成 fixtures；提交前執行 `python scripts/check_plugin_templates.py`
- 擴充入口：Python 指標 / 策略、MCP 工具、命令表、模組 SDK、VS Code 擴充；公開契約包括 `BacktestResult`、`DataCatalog`、`ChartModel`、`PluginManifest` 等
- 本地開發者工具：`minibt doctor` 環境體檢、`minibt bench` 效能基準、`minibt plugins` 外掛索引、`python -m minibt desk.headless` 無頭服務

## 社群與擴充

社群貢獻的資料轉接器、策略和指標使用與官方相同的公開契約，可直接透過外掛系統啟用與檢查。

- 貢獻範本與評審清單：[`contrib/README.md`](contrib/README.md) · [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md)
- 外掛範本說明：[`docs/en/plugin-templates.md`](docs/en/plugin-templates.md)
- 行為準則：[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · 安全性問題：[`SECURITY.md`](SECURITY.md)
- 貢獻指南：[`CONTRIBUTING.md`](CONTRIBUTING.md)

## 使用指南

新接觸 minibt desk？先跑一遍離線工作區，再按情境挑一篇 5 分鐘指南：

- 文件索引：[`docs/en/README.md`](docs/en/README.md) · 完整中文文件：[minibt.cn](https://www.minibt.cn)
- 中文指南：[minibt 回測框架使用指南](docs/zh/backtest-framework.md) · [版本更新亮點](docs/zh/release-highlights.md) · [VS Code 擴充 minibt-charts](docs/zh/minibt-charts.md)
- 5 分鐘上手：[回測](docs/en/quickstart-backtest.md) · [CSV / Parquet](docs/en/quickstart-csv.md) · [MCP / Agent](docs/en/quickstart-mcp.md) · [Docker / 無頭](docs/en/quickstart-docker.md)
- 專題教學：[本地 CSV 圖表與回測](docs/en/tutorial-csv-desk.md) · [加密貨幣唯讀行情](docs/en/tutorial-crypto.md) · [美股 / 港股](docs/en/tutorial-us-stocks.md)
- 示範與原型：[60 秒示範腳本](docs/en/demo-60s.md) · [瀏覽器 Playground](docs/en/playground/index.html) · [範例分享報告](docs/en/report-example.html)
- 發布與校驗：[全域預覽說明](docs/en/global-preview.md) · [效能基準](docs/en/benchmark.md) · [發布檢查清單](docs/RELEASE_CHECKLIST.md) · [機器可讀摘要](docs/en/llms.txt)

## 快速開始

從 [Releases](https://github.com/MiniBtMaster/minibt/releases) 下載 Windows 安裝包執行，或者從原始碼 / PyPI 啟動：

```bash
pip install minibt
minibt desk --offline          # 桌面視窗（Qt）
# 或：minibt desk --offline --browser   # 瀏覽器殼
```

接國內期貨（天勤 / 快期模擬）時可傳入帳號，或直接在登入框裡登入：

```bash
minibt desk --user 帳號 --password 密碼
minibt desk --user 帳號 --password 密碼 --no-stocks
minibt desk --futu-host 127.0.0.1 --futu-port 11111   # 股票：本機 FutuOpenD
```

**目前平台支援：**

| 路徑 | 狀態 |
|---|---|
| Windows x64 桌面安裝包 | 可用（**未簽章**，SmartScreen 可能提示） |
| `pip install minibt` + `minibt desk` | Windows 可用；macOS / Linux 的 Qt 視窗取決於 Qt / WebEngine 環境 |
| 瀏覽器殼 / 無頭服務 | `minibt desk --browser`、`python -m minibt.desk.headless` |
| Docker / 自架 | 本地 `Dockerfile` / `docker-compose.yml` 可用（映像發布尚未進行） |
| 瀏覽器 Playground | 本地靜態原型（`docs/en/playground/index.html`），託管版本尚未發布 |
| 英文介面 | Beta：`Settings → language`（設定裡的介面語言）；來源語言仍以中文優先 |

> 詳細平台矩陣與已知限制見 [`docs/en/global-preview.md`](docs/en/global-preview.md)。
> 開發與本地檢查：`python minibt/scripts/check_all.py`、`pytest -q`；完整打包與發布流程見 [`RELEASING.md`](RELEASING.md) 與 [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md)。

## 資料從哪裡來

minibt desk **不自帶第三方行情資料**。資料來自你本機設定的行情源、閘道與本地檔案，抓取到的資料保存在本機，之後的讀取優先走本地快取。

- **國內期貨：** 天勤 TQSDK（快期模擬 / 實盤）、CTP / XTP 期貨櫃台；需要天勤帳號或券商 / 模擬櫃台與對應執行環境。
- **股票：** 富途 OpenAPI（本機 FutuOpenD，預設 `127.0.0.1:11111`），支援港股 / 美股等富途覆蓋的市場。
- **加密貨幣：** Binance、Bybit、OKX 的公開行情介面（目前唯讀行情）。
- **全球與即時行情：** Yahoo 延遲行情（全球指數 / 外匯 / 商品 / 美債殖利率 / 加密）、Swissquote 即時外匯 / 貴金屬、MetaTrader 5、Interactive Brokers（依本機已設定的閘道 / 終端能力）。
- **本地與離線：** CSV、Parquet、通達信本地資料（`.day` / `.lc5` / `.lc1`）與行情錄製；範例 CSV 全部為合成資料。

每個上游都有自己的使用條款。連接、儲存、匯出或再散布任何資料前，請先確認你有相應權利。資料源合規清單與注意事項見 [`DATA_SOURCES.md`](DATA_SOURCES.md)。

## 已知邊界

- Python **3.12 / 3.13** 發佈 wheel；3.14 程式碼已適配，但上游相依的 cp314 輪子尚未齊備。
- 桌面安裝包目前僅 **Windows x64** 且**未簽章**；離線驗證不連接真實券商 / 交易所，實盤交易需要你在自己的環境裡按提示確認和測試。
- 內建範例資料是合成資料，不是真實行情；瀏覽器 Playground 與範例報告是本地靜態原型。桌面端圖表頁與策略實驗室已支援匯出**自包含靜態 HTML 分享報告**，但託管發布尚未實現（hosted report publishing is not implemented）。
- 英文 UI 為 Beta（`Settings → language`），來源字串仍以中文為主；示範影片 / 5 分鐘教學的分鏡與字幕草稿在本地的 [`docs/en/demo-60s.md`](docs/en/demo-60s.md) 等文件裡，最終錄影、配音與上傳是手動步驟。
- 回測是歷史模擬，**不保證未來收益**；本專案不是投資建議。交易預設使用模擬帳戶，實盤下單需要顯式確認。
- 第三方策略、腳本、外掛以你的使用者權限執行，執行前請自行審查程式碼。

## 路線圖

交易與實盤執行擴充 · 社群外掛與範本生態 · 託管分享報告 / 線上 Playground · 已簽章安裝包與更多平台驗證。

## 支持專案

如果 minibt desk 對你有幫助，歡迎：

- 點一個 Star，讓更多人找到這個本地量化工作台；
- 在 [GitHub Issues](https://github.com/MiniBtMaster/minibt/issues) 回報問題或提出需求（歡迎中英文）；
- 透過 [`CONTRIBUTING.md`](CONTRIBUTING.md) / [`contrib/README.md`](contrib/README.md) 提交資料源、指標、策略或文件貢獻；
- 參與 [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) 與 [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md) 的社群評審。

## 授權與致謝

minibt / minibt desk 採用 [Apache-2.0](LICENSE) 授權。它建立在許多開源專案之上，包括 TradingView Lightweight Charts™（Apache-2.0）、pylightcharts 與 lightweight-charts-python（MIT）；完整署名與歷史 MIT 授權聲明見 [NOTICE](NOTICE)。

minibt desk 不是投資建議。
