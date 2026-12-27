# 5-minute tutorial: crypto market view (read-only, Binance/Bybit/OKX)

> Format: 5-minute screen-record storyboard + captions draft. Crypto support
> in the desk is **market-data / charting only (read-only)** — no exchange
> trading or API keys required. Network availability depends on your region;
> an offline synthetic fallback is included.

## Before you record

- Install: `pip install minibt` (or use the Windows installer).
- Start: `minibt desk` (desktop) or `minibt desk --browser`; a clean profile
  (`MINIBT_DESK_PREFS` temp path) avoids showing local layouts/credentials.
- Never show API keys, account balances or private paths. Use a synthetic
  fallback if Binance/Bybit/OKX is blocked in your network.
- Local fallback data: `data/test/sample_btc_daily.csv` (100% synthetic).
  See `data/test/NOTICE.md`.

## Storyboard (5 × ~60s)

| Time | Segment | On screen | Caption / talking points |
|---|---|---|---|
| 0:00–1:00 | What & setup | `pip install minibt`; `minibt desk` → Home; show data-source cards | “minibt desk is local-first. Crypto here is read-only market data for charting, replay and research — no exchange account or API key is needed.” |
| 1:00–2:00 | Connect public crypto data | Login/Connection → Crypto: select Binance (or Bybit/OKX) + market (spot/swap); click Connect; show connected state | “Choose an exchange and market. This connects to public market data only; no key, no trading permission, no order placement.” |
| 2:00–3:00 | Chart & indicators | Open a crypto symbol in Quote/Chart; switch 5m/1h; add MA/RSI/VWAP; show volume and status bar | “Browse symbols, open a chart, change timeframes, add indicators. The desk keeps charts responsive and shows market-status hints.” |
| 3:00–4:00 | Research / replay / alerts | Right-click → price alert (local); or replay a session; save a layout | “Set a local alert, replay bars, or save a layout. These tools are for analysis and paper/research workflows.” |
| 4:00–5:00 | Offline fallback & limits | If network is blocked, open Local chart → `sample_btc_daily`; show CSV workflow; end card with docs | “Network blocked? Use the bundled synthetic BTC sample locally. Crypto execution is intentionally out of scope for the desk; always verify data terms and risks.” |

## Captions / subtitle draft

1. `0:00–0:15` — minibt desk: local-first charts, backtests and research.
   Crypto support is read-only market data.
2. `0:15–0:45` — Open the connection panel and choose an exchange + market.
   No API key is required for public market data.
3. `0:45–1:30` — Open a symbol, switch timeframes and add indicators from the
   built-in toolbox.
4. `1:30–2:15` — Keep your workspace local: layouts, alerts and drawings stay
   on this machine.
5. `2:15–3:00` — If the exchange is unreachable, use the bundled synthetic
   sample CSV and the same local charting workflow.
6. `3:00–5:00` — Crypto trading is not enabled here. Backtests and charts are
   not financial advice; verify data-source terms.

## Reproduce / troubleshooting

- Offline fallback path: `minibt desk --offline` → Local chart →
  `sample_btc_daily` (or load your own CSV — see
  [tutorial-csv-desk.md](tutorial-csv-desk.md)).
- If the exchange cannot connect: check `数据源`/diagnostics page, network
  proxy/region, and logs; do not paste credentials into issues.
- Supported exchange integrations: Binance / Bybit / OKX public market data.
  No withdrawal/deposit/private-key handling is part of the tutorial.
- Data-source compliance checklist: [`DATA_SOURCES.md`](../../DATA_SOURCES.md).

## Recording checklist

- [ ] Clean profile + 1280×720 + no account identifiers visible.
- [ ] Use a synthetic fallback clip if network is blocked.
- [ ] Mention “read-only / no exchange trading” explicitly.
- [ ] End card: docs site, `pip install minibt`, GitHub Issues.
