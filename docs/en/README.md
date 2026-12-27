# minibt desk — English quick-start guides

New here? Start with the install command, then pick a guide:

```bash
pip install minibt
minibt desk --offline        # desktop window (Qt)
# or: minibt desk --offline --browser
```

No market-data account is required for the offline workspace. The bundled
sample CSVs (`sample_btc_daily`, `sample_eth_daily`, `sample_spy_daily`, plus
futures samples) are **100% synthetic** demo data — see
`data/test/NOTICE.md`.

## Visual overview

| Offline local chart | Strategy editor |
|---|---|
| ![offline local chart](../assets/desk-home.png) | ![strategy editor](../assets/desk-code-panel.png) |
| **Backtest result** | **Parameter optimization** |
| ![backtest result](../assets/desk-backtest-result.png) | ![optimization](../assets/desk-optimize.png) |
| **Browser Playground** | **Shareable report** |
| ![playground](../assets/desk-playground.png) | ![report](../assets/desk-report.png) |

## Guides

| Guide | What you will do | Time |
|---|---|---|
| [quickstart-backtest.md](quickstart-backtest.md) | Run your first backtest in the desk and from Python | ~5 min |
| [quickstart-csv.md](quickstart-csv.md) | Load your own CSV/Parquet in the desk or a strategy | ~5 min |
| [quickstart-mcp.md](quickstart-mcp.md) | Connect minibt desk to an AI agent (MCP) and script it with the CLI | ~5 min |
| [quickstart-docker.md](quickstart-docker.md) | Run minibt desk with Docker Compose / headless HTTP mode | ~5 min |
| [demo-60s.md](demo-60s.md) | 60–90s offline demo storyboard, captions draft and recording checklist | ~2 min |
| [tutorial-crypto.md](tutorial-crypto.md) | 5-minute crypto read-only market view tutorial storyboard (Binance/Bybit/OKX, offline fallback) | ~5 min |
| [tutorial-us-stocks.md](tutorial-us-stocks.md) | 5-minute US stocks tutorial storyboard via local Futu OpenD (offline SPY fallback) | ~5 min |
| [tutorial-csv-desk.md](tutorial-csv-desk.md) | 5-minute tutorial: bring your own CSV/Parquet into Local chart + backtest + share report | ~5 min |
| [benchmark.md](benchmark.md) | Reproducible local benchmark commands, environment and baseline metrics | ~2 min |
| [plugin-templates.md](plugin-templates.md) | Copy-ready adapter / strategy / indicator contribution templates, fixtures and validation checklist | ~2 min |
| [compare/](compare/minibt-desk-vs-talyxterminal.md) | Factual comparisons: TalyxTerminal / TradingView / Freqtrade / vectorbt | ~2 min |
| [playground/index.html](playground/index.html) | **Browser Playground (local static prototype)**: synthetic data or local CSV → MA crossover / Donchian breakout / RSI mean reversion / buy-&-hold benchmark + Default/Conservative/Aggressive presets + multiple named custom presets (Manage presets dialog: use/rename/reorder/delete/clear; standalone export/import) or via config JSON → strategy rule hint → RSI(14) + MACD(12,26,9) subcharts (toggleable) → parameter sweep → download report HTML + config JSON → copy config JSON to clipboard → load config JSON → URL hash share link (incl. indicator toggles); no install, no upload | ~1 min |
| [lab-factor-demo.html](lab-factor-demo.html) | **Factor evaluation demo (static)**: RSI(14) on `sample_btc_daily` via `minibt.lab.evaluate_factor`, IC/verdict summary | ~1 min |
| [report-example.html](report-example.html) | **Shareable HTML backtest report (static example)**: strategy summary, multi-strategy/dataset comparison table (MA / Donchian / RSI + samples) + normalized equity overlay, metrics, charts, trade list, reproduce snippet, config JSON (with Download JSON button). Desk chart pages and Strategy Lab also have an 「导出分享报告」 UI export button producing self-contained static HTML | ~1 min |

## Reproduce a report from a Playground config JSON

Export `config JSON` from the Playground, then generate a static report locally:

```bash
python scripts/build_report_prototype.py --config my-config.json --out report.html
```

Supported built-in datasets: `btc`, `eth`, `spy` (synthetic samples); strategies:
`ma`, `breakout`, `rsi`, `buyhold`. To use your own local CSV:

```bash
python scripts/build_report_prototype.py --config my-config.json --csv my_data.csv --out report.html
```

When `--csv` is used, the local CSV run is also inserted into the comparison table
(and normalized equity overlay) as the first row.

Batch-generate reports from a folder of exported config JSON files:

```bash
python scripts/build_reports_batch.py --config-dir my-configs --out-dir reports
```

Batch mode also writes `index.html` (summary by strategy & dataset, sortable + strategy/dataset/return-range/max-DD/search/date filters, reset button + visible count + filter chips + URL hash sync + download filtered CSV, return color bars, clickable equity sparkline column, with dataset/strategy/params + key metrics from per-report `*.meta.json`) and `summary.csv`.

## Static docs site

The generated site under `docs/en/site/` includes per-page **On this page** TOC and a
client-side **Search** page (`search.html`, match counts + highlighted snippets + ↑/↓/Enter keyboard navigation).
Build it with `python scripts/build_en_docs.py`. Local preflight: `python scripts/check_all.py` (docs links + assets audit + plugin templates + demo storyboard `--check` + site rebuild; add `--pytest` to run regression tests).
Search empty state offers quick links to Home / Playground / Global Preview.

Release preparation helpers (local, no publishing): `python scripts/build_demo_storyboard.py` (regenerate demo SRT/cue sheet), `python scripts/sbom.py --installed --out dist/sbom.json`, `python scripts/hash_release.py dist --out dist/SHA256SUMS.txt`, and the manual checklist in [`RELEASE_CHECKLIST.md`](../RELEASE_CHECKLIST.md).

## Other references

- Global Preview notes (platform matrix / known limits): [global-preview.md](global-preview.md)
- Machine-readable summary: [`llms.txt`](llms.txt)
- Contribution templates / review checklist: [plugin-templates.md](plugin-templates.md) · [contrib/REVIEW_CHECKLIST.md](../../contrib/REVIEW_CHECKLIST.md)
- Release checklist / local trust materials: [RELEASE_CHECKLIST.md](../RELEASE_CHECKLIST.md) · [RELEASING.md](../../RELEASING.md)
- Manual follow-ups: [docs/MANUAL_TASKS.md](../MANUAL_TASKS.md)

- [Data source compliance matrix](../../DATA_SOURCES.md)
- [Contributing](../../CONTRIBUTING.md) · [Security](../../SECURITY.md)
- Changelog: <https://github.com/MiniBtMaster/minibt/blob/main/CHANGELOG.md>
- Chinese documentation (most complete): <https://www.minibt.cn>
- Local static preview: `docs/en/site/index.html` (build with `python scripts/build_en_docs.py`)
- Screenshots & demo GIF: see [`docs/assets/`](../../docs/assets/README.md)
- Demo GIF: [`docs/assets/desk-demo.gif`](../../docs/assets/desk-demo.gif)
