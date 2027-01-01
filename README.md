<p align="center">
  <img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/logo.png" width="180" alt="minibt desk logo">
</p>

<h1 align="center">minibt desk</h1>

<p align="center"><b>Keep your market data, research, strategies, and trading on your own computer.</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-1f1f1f?style=flat-square" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20x64-1f1f1f?style=flat-square" alt="Platform: Windows x64">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-1f1f1f?style=flat-square" alt="Python 3.12 | 3.13">
  <a href="https://github.com/MiniBtMaster/minibt/releases"><img src="https://img.shields.io/github/v/release/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Latest release"></a>
  <a href="https://github.com/MiniBtMaster/minibt/stargazers"><img src="https://img.shields.io/github/stars/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Stars"></a>
  <img src="https://img.shields.io/badge/free-open%20source-f36b21?style=flat-square" alt="Free and open source">
</p>

<p align="center">
  <b>English</b> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**A local quantitative workspace that runs on your own computer, open from the UI all the way down to the toolchain.**

Market data, charts, backtesting, Strategy Lab, and an auditable AI Agent in one desktop app. Your data, strategies, layouts, and logs stay on your machine; your accounts and keys stay in your hands. Free and open source — even offline, you can open the full local workspace.

<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-slideshow.gif" alt="minibt desk offline workspace"></p>
<img width="1280" height="794" alt="desk-slideshow" src="https://github.com/user-attachments/assets/b09b1b70-1be1-437d-9dbf-a39df3ac8f35" />

> Screenshot: `minibt desk --offline` (v1.4.2, Windows, bundled `l2609_60` sample data).
> Bundled CSVs (`sample_btc_daily`, `sample_eth_daily`, `sample_spy_daily`, and the futures samples) are **synthetic demo data**, not live market data.

## Open by design

minibt desk is not one big closed app; it is a local-first platform plus clearly separated modules.

- **Local-first, not cloud lock-in.** Market caches, layouts, strategies, logs, and paper accounts live on your machine; `--offline` needs no market-data account to open local charts and sample data.
- **One set of contracts for inside and outside.** Data sources, indicators, and strategies plug in through public contracts and `PluginManifest`; built-in features and third-party extensions share the same discovery, enablement, and validation flow.
- **People and AI use the same actions.** Whatever you can do in the UI, the PI assistant, MCP, and CLI can do through the same command / tool table; every tool call has a card record, and dangerous actions and live orders require permission confirmation.
- **One strategy codebase from research to trading.** Indicators, backtests, replay, paper trading, and (where supported) live trading share Python strategies; backtest results export a reproducibility manifest and a shareable report.
- **No magic — everything is inspectable.** Where data comes from, whether it is delayed, how many gaps it has, whether feeds are healthy, and what the AI changed are all surfaced in the UI with sources and status.

<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-home.png" alt="minibt desk feature slideshow"></p>

## Core modules

**Markets & quotes: quotes, screening, heatmaps, and watchlists.** Multiple markets live on one quote page.
- Market categories cover All, Futures, Stocks, Crypto, and Global; type / exchange filters, search, a virtualized quote table, sparkline, and bottom ticker
- Watchlists and groups, quote board, change / mover / range alerts, stock screener, heatmap and drill-down, economic calendar and news, instrument details
- Multiple market-data feeds: TQSDK (Tianqin), CTP / XTP counters, Futu OpenD, Binance / Bybit / OKX, Yahoo delayed global quotes, Swissquote real-time FX, MT5, IB
- Market-data health state machine: status panel, failure backoff, stop loading / reconnect, disconnect pause notice and catch-up after recovery; data quality (synthetic / local / real-time / delayed / historical), gap and stale-last-bar notices
- Local data: CSV, Parquet, TDX local data, market recording; imported files can be used with indicators, strategies, and backtests

<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-quote1.png" alt="minibt desk quote list"></p>
<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-quote2.png" alt="minibt desk market heatmap"></p>

**Charting: TradingView-style native Python charts.**
- Multi-chart layouts: presets for one, two, three, four, six, and nine charts; each cell has its own symbol / interval / indicators; layouts can be saved, imported, and exported
- 20 chart types: bars, candles, hollow candles, black-gold candles, volume candles, line, step line, area, HLC area, baseline, columns, high-low, Heikin Ashi, Renko, Kagi, P&F, Line Break, Range, and Footprint
- Indicators are Python: built-in libraries including Pandas-TA, TA-Lib, TradingView, Tulip, FinTA, BtInd, TqTa, TqFunc, Factors, Pair, Alpha101 / Alpha191; custom `BtIndicator`, parameter persistence, main / sub panes, and shared sub panes
- Drawings and alerts: trend line, horizontal line, channel, Fibonacci, pattern, arrow, and text tools plus toolbox; alerts on price / indicator line / indicator signal / drawing conditions, with multi-condition combinations, cooldown de-duplication, and sound / desktop / Ops notifications
- Chart details: Level 2 quotes, DOM, volume profile, compare symbols, timezone switching, session-gap compression, bar-by-bar replay, multi-timeframe strategy auto-split; the right sidebar integrates watchlists, alerts, object tree, data quality, and PI sessions

<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-chart.png" alt="minibt desk chart page"></p>

**Quant research & backtesting: from idea to reproducible results.**
- Concise strategy API: a complete strategy in ~20 lines; `Bt().run()` uses the native pylightcharts window by default and also supports Bokeh and browser modes
- Dual backtest engines: bar-by-bar strategy backtest + Cython signal-level fast backtest; equity curve, drawdown, trade details, stop-loss / take-profit, and multi-strategy comparison
- Parameter optimization: grid search, Optuna Bayesian optimization, single-objective / multi-objective / weighted; inspect optimization progress and the trial table in Strategy Lab
- Research workbench: `minibt.lab` provides factor evaluation, walk-forward, Sharpe / PSR / DSR / PBO, bootstrap, an experiment ledger, and acceptance gates
- Strategy editor: LSP (completion / hover / go-to / diagnostics), breakpoint debugging, hot reload, draft recovery, history snapshots, templates and snippets, split view, and read-only overlay
- Result outputs: reproducible manifest (`minibt repro show / verify`), self-contained HTML shareable report, CSV / JSON export

<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-lap.png" alt="minibt desk Strategy Lab"></p>

**AI Agent: the PI assistant, MCP, and CLI share auditable tools.**
- In-app PI assistant: standalone PI workspace, chart right-rail PI session page, floating button; tool cards show which desk commands the Agent called, with multi-session support, branch / regenerate, context compaction, and cost / usage display
- External connection: stdio MCP server (`python -m minibt.desk.mcp`), HTTP / CLI script entry (`python -m minibt.desk.cli`), and VS Code extension `minibt-charts`
- Permissions and audit: dangerous-tool confirmation cards, second confirmation for live orders, risk audit fields, and audit log `~/.minibt/ai/audit.jsonl`; model and API key config stay on your machine
- Model configuration: connect the model provider of your choice in PI; the Agent reads current chart / backtest context through explicit tools rather than hidden actions

<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-pi.png" alt="minibt desk PI assistant"></p>

**Trading, accounts & data feeds: paper by default, explicit confirmation for live.**
- Accounts and trading: account overview cards, positions / orders / fills / open orders, place / close / cancel / reverse / cancel-all, paper accounts, and multi-account switching (isolated per page / chart cell)
- Connected channels: TQSDK futures (Kuaiqi simulation / live), CTP / XTP futures counters, Futu OpenD stocks and paper trading, local paper accounts; crypto is currently read-only quotes
- Replay and simulation: bar-by-bar replay, local simulated matching and ledger, multi-process strategy live runner and stop
- Security boundaries: local-first, bound to `127.0.0.1` by default; API tokens, MCP tool scopes, and live-order confirmation are configurable; account credentials and third-party market data are not bundled in the installer

<p align="center"><img src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/desk-chart-pi.png" alt="minibt desk chart with PI assistant"></p>

**Developers & extensions: turn data, indicators, and strategies into reusable plugins.**
- Plugin system: `PluginManifest`, `PluginRegistry`, and the desktop plugin manager; supports adapters, strategies, indicators, and more; built-in and third-party plugins share one index export / validation / certification flow
- Contribution templates: `contrib/templates/` provides data adapter, strategy, and indicator templates with synthetic fixtures; run `python scripts/check_plugin_templates.py` before submitting
- Extension points: Python indicators / strategies, MCP tools, command table, module SDK, and VS Code extension; public contracts include `BacktestResult`, `DataCatalog`, `ChartModel`, `PluginManifest`, and more
- Local developer tools: `minibt doctor` environment check, `minibt bench` performance benchmark, `minibt plugins` plugin index, and `python -m minibt desk.headless` headless service

## Community & extensions

Community-contributed data adapters, strategies, and indicators use the same public contracts as official ones and can be enabled and validated through the plugin system.

- Contribution templates and review checklist: [`contrib/README.md`](contrib/README.md) · [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md)
- Plugin template guide: [`docs/en/plugin-templates.md`](docs/en/plugin-templates.md)
- Code of conduct: [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · Security: [`SECURITY.md`](SECURITY.md)
- Contributing guide: [`CONTRIBUTING.md`](CONTRIBUTING.md)

## Usage guides

New to minibt desk? Start with the offline workspace, then pick a 5-minute guide for your scenario:

- Docs index: [`docs/en/README.md`](docs/en/README.md) · Full Chinese docs: [minibt.cn](https://www.minibt.cn)
- Chinese guides: [minibt backtest framework guide](docs/zh/backtest-framework.md) · [Release highlights](docs/zh/release-highlights.md) · [VS Code extension minibt-charts](docs/zh/minibt-charts.md)
- 5-minute quick starts: [Backtesting](docs/en/quickstart-backtest.md) · [CSV / Parquet](docs/en/quickstart-csv.md) · [MCP / Agent](docs/en/quickstart-mcp.md) · [Docker / headless](docs/en/quickstart-docker.md)
- Tutorials: [Local CSV charts & backtests](docs/en/tutorial-csv-desk.md) · [Read-only crypto quotes](docs/en/tutorial-crypto.md) · [US / HK stocks](docs/en/tutorial-us-stocks.md)
- Demos & prototypes: [60-second demo script](docs/en/demo-60s.md) · [Browser Playground](docs/en/playground/index.html) · [Sample shareable report](docs/en/report-example.html)
- Release & validation: [Global preview notes](docs/en/global-preview.md) · [Benchmark](docs/en/benchmark.md) · [Release checklist](docs/RELEASE_CHECKLIST.md) · [Machine-readable summary](docs/en/llms.txt)

## Quick start

Download the Windows installer from [Releases](https://github.com/MiniBtMaster/minibt/releases), or run from source / PyPI:

```bash
pip install minibt
minibt desk --offline          # desktop window (Qt)
# or: minibt desk --offline --browser   # browser shell
```

For domestic futures (TQSDK / Kuaiqi simulation), pass credentials or log in from the login dialog:

```bash
minibt desk --user YOUR_ACCOUNT --password YOUR_PASSWORD
minibt desk --user YOUR_ACCOUNT --password YOUR_PASSWORD --no-stocks
minibt desk --futu-host 127.0.0.1 --futu-port 11111   # stocks: local FutuOpenD
```

**Current platform support:**

| Path | Status |
|---|---|
| Windows x64 desktop installer | Available (**unsigned**; SmartScreen may warn) |
| `pip install minibt` + `minibt desk` | Available on Windows; Qt windows on macOS / Linux depend on the Qt / WebEngine environment |
| Browser shell / headless service | `minibt desk --browser`, `python -m minibt.desk.headless` |
| Docker / self-hosting | Local `Dockerfile` / `docker-compose.yml` work (image publishing is not yet done) |
| Browser Playground | Local static prototype (`docs/en/playground/index.html`); hosted version not yet released |
| English UI | Beta: `Settings → language`; the source language is still Chinese-first |

> See [`docs/en/global-preview.md`](docs/en/global-preview.md) for the detailed platform matrix and known limits.
> Development and local checks: `python minibt/scripts/check_all.py`, `pytest -q`; see [`RELEASING.md`](RELEASING.md) and [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) for the full build and release process.

## Where data comes from

minibt desk **does not bundle third-party market data**. Data comes from the feeds, gateways, and local files you configure on your machine; fetched data is stored locally, and later reads prefer the local cache.

- **Domestic futures:** TQSDK (Tianqin; Kuaiqi simulation / live), CTP / XTP futures counters; requires a TQSDK account or broker / simulation counter and the corresponding runtime.
- **Stocks:** Futu OpenAPI (local FutuOpenD, default `127.0.0.1:11111`), supporting HK / US and other markets covered by Futu.
- **Crypto:** public market-data APIs from Binance, Bybit, and OKX (currently read-only quotes).
- **Global and real-time data:** Yahoo delayed quotes (global indices / FX / commodities / US Treasury yields / crypto), Swissquote real-time FX / precious metals, MetaTrader 5, Interactive Brokers (depending on locally configured gateways / terminals).
- **Local and offline:** CSV, Parquet, TDX local data (`.day` / `.lc5` / `.lc1`), and market recording; all sample CSVs are synthetic data.

Every upstream has its own terms of use. Before connecting, storing, exporting, or redistributing any data, make sure you have the appropriate rights. See [`DATA_SOURCES.md`](DATA_SOURCES.md) for the data-source compliance matrix and notes.

## Known limits

- Wheels are published for Python **3.12 / 3.13**; the code is ready for 3.14, but upstream dependencies do not have cp314 wheels yet.
- The desktop installer is currently **Windows x64** only and **unsigned**; offline validation does not connect to real brokers / exchanges, and live trading requires you to confirm and test in your own environment.
- Bundled sample data is synthetic, not live market data; the Browser Playground and sample report are local static prototypes. Desktop chart pages and Strategy Lab can export **self-contained static HTML shareable reports**, but hosted report publishing is not implemented.
- The English UI is Beta (`Settings → language`), and source strings are still mainly Chinese; storyboards and caption drafts for the demo video / 5-minute tutorials are in local docs such as [`docs/en/demo-60s.md`](docs/en/demo-60s.md), and final recording, voiceover, and upload are manual steps.
- Backtesting is historical simulation and **does not guarantee future returns**; this project is not investment advice. Trading uses paper accounts by default, and live orders require explicit confirmation.
- Third-party strategies, scripts, and plugins run with your user permissions; review their code before executing them.

## Roadmap

Trading and live-execution extensions · community plugins and template ecosystem · hosted shareable reports / online Playground · signed installers and broader platform validation.

## Support the project

If minibt desk helps you:

- Give it a Star so more people can find this local quantitative workspace;
- Report issues or request features on [GitHub Issues](https://github.com/MiniBtMaster/minibt/issues) (Chinese and English welcome);
- Submit data source, indicator, strategy, or documentation contributions via [`CONTRIBUTING.md`](CONTRIBUTING.md) / [`contrib/README.md`](contrib/README.md);
- Join community review of [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) and [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md).

## License & acknowledgements

minibt / minibt desk is licensed under [Apache-2.0](LICENSE). It builds on many open-source projects, including TradingView Lightweight Charts™ (Apache-2.0), pylightcharts, and lightweight-charts-python (MIT); see [NOTICE](NOTICE) for full attributions and the prior MIT license notice.

minibt desk is not investment advice.
