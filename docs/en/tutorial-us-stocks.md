# 5-minute tutorial: US stocks data with Futu OpenD

> Format: 5-minute screen-record storyboard + captions draft. Stock market
> data and trading in minibt desk go through **Futu OpenD** (local gateway).
> You need Futu OpenD installed/running and the required market-data
> permissions on your Futu account. Never show account numbers or passwords
> in recordings. An offline synthetic fallback (`sample_spy_daily.csv`) is
> provided.

## Before you record

- Install: `pip install minibt` (stocks extra dependencies are in the default
  install; FutuOpenD is a separate Futu app you start locally).
- Start FutuOpenD and log in; then `minibt desk`.
- Clean profile (`MINIBT_DESK_PREFS` temp path) and blurred/clean login screen.
- Offline fallback data: `data/test/sample_spy_daily.csv` (synthetic; see
  `data/test/NOTICE.md`).
- Trading notes: paper trading is the default; live orders require explicit
  confirmation. For a data-only tutorial, do not place orders.

## Storyboard (5 × ~60s)

| Time | Segment | On screen | Caption / talking points |
|---|---|---|---|
| 0:00–1:00 | Why OpenD | Home + Login → Stocks panel; show FutuOpenD status | “minibt desk connects to stocks through your local Futu OpenD gateway. No cloud relay is required; market permissions come from your Futu account.” |
| 1:00–2:00 | Connect | Enter host/port (default localhost), choose market/trade environment; click Connect; show connected state | “Start FutuOpenD first, then connect. If OpenD is closed or disconnected, the desk pauses stock updates without freezing futures or local charts.” |
| 2:00–3:00 | Search & chart | Search `US.AAPL` (or another US symbol); open chart; switch 1D/intraday; add indicators; show US market timezone/status hint | “Search US stocks, open charts and add indicators. Market status respects the New York timezone and daylight saving.” |
| 3:00–4:00 | Research & layout | Save layout, add an alert, show object tree; mention charts include US/SH/HK symbols | “Save layouts, set price alerts and keep drawings per symbol. Layouts and preferences stay local.” |
| 4:00–5:00 | Offline fallback & safety | If OpenD is unavailable, open Local chart → `sample_spy_daily`; end card with reconnect tip and disclaimer | “If OpenD is unavailable, use the synthetic SPY sample locally. Review data permissions and terms; backtests are not investment advice.” |

## Captions / subtitle draft

1. `0:00–0:20` — US stocks in minibt desk use your local Futu OpenD gateway.
2. `0:20–1:00` — Start FutuOpenD, log in, then connect from Login → Stocks.
3. `1:00–2:00` — If OpenD disconnects, stock quotes pause safely; reconnect
   from the login panel after reopening OpenD.
4. `2:00–3:15` — Open a US symbol, switch timeframes and add indicators.
   US session status uses New York time with DST.
5. `3:15–4:30` — Save layouts, alerts and drawings locally. No cloud account
   or API key is stored in the tutorial flow.
6. `4:30–5:00` — No OpenD? Use the bundled synthetic SPY sample. Trading
   requires explicit confirmation; simulations are not financial advice.

## Reproduce / troubleshooting

- OpenD disconnection behavior: stock feeds pause, cache is preserved, futures
  and local charts keep working; reopen FutuOpenD and reconnect in Login →
  Stocks.
- US session times are handled by `minibt.desk.market_sessions` with
  `America/New_York` (including EDT/EST); unknown markets use conservative
  hints instead of a false “closed”.
- Offline fallback: `minibt desk --offline` → Local chart →
  `sample_spy_daily`.
- Futu data/subscription terms: review your own agreement and
  [`DATA_SOURCES.md`](../../DATA_SOURCES.md).

## Recording checklist

- [ ] Clean profile + 1280×720 + no account numbers/passwords.
- [ ] Show OpenD running locally before clicking Connect.
- [ ] Do not place live orders in a public demo; if showing orders, use the
      paper/simulation environment and say so.
- [ ] End card: docs site, `pip install minibt`, GitHub Issues.
