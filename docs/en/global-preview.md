# minibt desk — Global Preview notes

> Version: **minibt 1.4.1** (preview documentation, 2026-12-25)
> This page states clearly what works today, on which platforms, and what is
> still planned. Use it as the release-preview reference until a public
> roadmap / docs site is published.

## What minibt desk is

A local-first quant workbench for crypto, futures and stocks: charts,
backtests, a strategy lab, and an auditable AI agent in one desktop app. Data,
strategies and layouts stay on your machine. Apache-2.0 licensed.

## Try it in 10 minutes (no market-data account)

```bash
pip install minibt          # Python 3.12 / 3.13
minibt desk --offline       # desktop window (Qt)
minibt desk --offline --browser   # browser shell
```

Bundled sample CSVs (`sample_btc_daily`, `sample_eth_daily`,
`sample_spy_daily`, plus futures samples) are **100% synthetic** demo data —
not real market data. See `data/test/NOTICE.md`.

Guides: [Backtest](quickstart-backtest.md) · [CSV data](quickstart-csv.md) ·
[MCP / Agent](quickstart-mcp.md).

## Platform support matrix (current)

| Platform / path | Status | Notes |
|---|---|---|
| Windows x64 desktop | Available | `pip install minibt` + `minibt desk`; an unsigned Windows installer is attached to GitHub Releases |
| Windows x64 browser shell | Available | `minibt desk --browser` |
| macOS / Linux via pip | Partially verified | `minibt desk --offline --browser` is the expected path; desktop Qt window depends on Qt/WebEngine availability. Not verified on this machine |
| Headless / REST + SSE | Available | `python -m minibt.desk.headless --port 8765 --offline --no-trading` |
| Docker / self-hosted | Local files ready | `Dockerfile` + `docker-compose.yml`; browser/headless at `http://localhost:8765/`; publishing not done yet |
| Browser Playground (no install) | Local static prototype | `docs/en/playground/index.html` (vanilla JS; synthetic data or local CSV, MA crossover / Donchian breakout / RSI mean reversion / buy-&-hold benchmark + presets (preset manager: use/rename/reorder/delete/clear, export/import JSON), RSI(14) + MACD subcharts (toggleable), parameter sweep, download HTML report + config JSON, copy config JSON, load config JSON, copy config JSON, share link via URL hash (incl. indicator toggles + preset name, bilingual (Auto/EN/中文) validation/status + retry); no upload); hosted version not published yet |
| Shareable HTML report | Desk UI export + local static example | Desk chart pages: right rail「导出分享报告 HTML」or chart right-click → 导出数据 → 分享报告 HTML (chart snapshot + indicators + drawings + reproducible config). Strategy Lab (backtest / optimize): header「导出分享报告」 (metrics + equity/drawdown + trades + reproducible config). Both generate self-contained static HTML download. Static example: `docs/en/report-example.html`; Playground config batch via `scripts/build_reports_batch.py` |
| Onboarding | 3-step task card | First-run skippable card: open sample data → run sample backtest → try PI / export report; localStorage + `settings.onboarding`; reset in Settings → personalization |
| English UI | Beta via Settings → language | DOM i18n layer covers major screens; source strings remain Chinese-first and rare legacy strings may fall back |
| Demo / tutorials | Local drafts ready | `docs/en/demo-60s.md` (75s storyboard + SRT draft), `tutorial-crypto.md`, `tutorial-us-stocks.md`, `tutorial-csv-desk.md`; final recording/voiceover/upload manual |
| Contribution templates | Local templates + validator | `contrib/templates/` (adapter/strategy/indicator) + fixtures + `scripts/check_plugin_templates.py`; review checklist in `contrib/REVIEW_CHECKLIST.md` |
| Release trust materials | Local scripts ready | `scripts/sbom.py` (CycloneDX-like JSON), `scripts/hash_release.py` (generate/verify SHA256SUMS), `docs/RELEASE_CHECKLIST.md`; publishing manual |
| Signed installer | Not yet | Windows Authenticode signing planned |
| Python version | 3.12 / 3.13 | 3.14 wheels not published (upstream wheels missing) |

## What is verified locally (2026-12-25, Windows 11, minibt 1.4.1)

- `minibt desk --help`, `minibt desk --offline --check --json`
- `python -m minibt.desk.mcp --config` (writes `~/.minibt/ai/mcp.json`)
- `echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python -m minibt.desk.mcp`
- Synthetic CSV backtest through `LocalDatas` (`sample_btc_daily`) with
  `Bt(MA).run(isplot=False)`
- Offline headless UI rendered in Edge for screenshots/GIF (no real broker
  accounts connected)

## Known limits

- Desktop installer is **Windows x64 only** and **unsigned** (SmartScreen may
  warn).
- UI text remains **Chinese-first** in source; English UI is available via
  Settings → language (DOM i18n layer covers major screens; some rare strings
  may still fall back to Chinese).
- Browser Playground and sample report remain **local static prototypes**; desk chart pages and Strategy Lab now export self-contained shareable HTML reports locally. Hosted report publishing is not implemented yet. Local Docker files are provided (`docs/en/quickstart-docker.md`); image publishing is not done yet.
- Demo video / 5-minute tutorial storyboards and caption drafts are local only (`docs/en/demo-60s.md`, `tutorial-*.md`); final screen recording, voiceover and video upload are manual steps.
- Local reproducible benchmark snapshot and commands: `benchmark.md` (`benchmarks/`). Data-source compliance re-review is still manual: `DATA_SOURCES.md` is a starting checklist, not legal advice.
- Live trading with real accounts (TQSDK, CTP/XTP, Futu, crypto exchanges) was
  not exercised by the offline preview verification.

## Data & compliance

- minibt desk does **not** bundle third-party market data.
- Supported integrations: TQSDK (futures paper/live), CTP/XTP (futures),
  Futu OpenD (stocks), Binance / Bybit / OKX (crypto market data), Tongdaxin
  local data, CSV/Parquet/local recordings.
- Per-adapter notes: [DATA_SOURCES.md](../../DATA_SOURCES.md).

## Risk disclaimer

Backtests are historical simulations and **do not guarantee future results**.
This project is not financial advice. Paper trading is the default; live
trading requires explicit confirmation. You are responsible for the rights to
any data you load, export or redistribute.

## Feedback

Use GitHub Issues (English welcome). Discussions / Discord are planned.
Local demo/tutorial drafts: [demo-60s.md](demo-60s.md) · [tutorial-crypto.md](tutorial-crypto.md) · [tutorial-us-stocks.md](tutorial-us-stocks.md) · [tutorial-csv-desk.md](tutorial-csv-desk.md). Release trust materials: [RELEASE_CHECKLIST.md](../RELEASE_CHECKLIST.md).

> Manual, non-automated follow-ups are tracked in
> [`docs/MANUAL_TASKS.md`](../MANUAL_TASKS.md).
