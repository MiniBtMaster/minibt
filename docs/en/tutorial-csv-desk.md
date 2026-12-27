# 5-minute tutorial: bring your own CSV / Parquet

> Format: 5-minute screen-record storyboard + captions draft. Everything uses
> local files; no broker account, no API key, no cloud upload. Only use data
> you have the right to use and redistribute.

## Before you record

- Install: `pip install minibt`.
- Prepare a CSV with at least: `datetime,open,high,low,close,volume`
  (aliases such as `date`/`time`, `o/h/l/c`, `vol` are accepted; extra columns
  such as `symbol`, `duration`, `price_tick`, `volume_multiple` are optional).
- Use a clean profile and a demo folder (not your personal paths). For the
  tutorial, you can copy `data/test/sample_btc_daily.csv` to a temp folder and
  rename it to `demo_btc_daily.csv` (synthetic demo data; see
  `data/test/NOTICE.md`).
- Start: `minibt desk --offline`.

## Storyboard (5 × ~60s)

| Time | Segment | On screen | Caption / talking points |
|---|---|---|---|
| 0:00–1:00 | Prepare file | Show a small CSV header/rows in an editor (clean temp path); explain required columns | “Bring your own CSV or Parquet. The minimum columns are datetime, open, high, low, close and volume.” |
| 1:00–2:00 | Open locally | `minibt desk --offline` → Local chart → load `demo_btc_daily`; show candles and status | “Load the file into a local chart. Nothing is uploaded; all data, layouts and drawings stay on your machine.” |
| 2:00–3:00 | Indicators & chart tools | Add MA/RSI, draw a trend line, switch layout/cycle (local cycles can only resample upward from the base cycle) | “Add indicators and drawings, save layouts and keep multiple local charts in one layout.” |
| 3:00–4:00 | Strategy backtest | Open a strategy in the editor / run backtest; show metrics, equity, drawdown and trades | “Attach a strategy or run a backtest locally. Review metrics and trades, not just the headline return.” |
| 4:00–5:00 | Share report & caveats | Export share report HTML (`Share report HTML`) or CSV/JSON; open report; end card | “Export a self-contained HTML report or CSV for review. Check your data rights and remember: backtests are simulations, not financial advice.” |

## Reproduce from Python

```python
from minibt import *

class MA(Strategy):
    params = dict(length1=10, length2=20)

    def __init__(self):
        self.kline = self.get_kline(r"C:\data\demo_btc_daily.csv")
        self.ma1 = self.kline.close.sma(self.params.length1)
        self.ma2 = self.kline.close.sma(self.params.length2)
        self.long_signal = self.ma1.cross_up(self.ma2)
        self.short_signal = self.ma1.cross_down(self.ma2)

    def next(self):
        if not self.kline.position and self.long_signal.new:
            self.kline.buy()
        elif self.kline.position > 0 and self.short_signal.new:
            self.kline.sell()

Bt(MA).run(isplot=False)
```

## Captions / subtitle draft

1. `0:00–0:20` — Bring your own CSV or Parquet. Minimum columns: datetime,
   open, high, low, close, volume.
2. `0:20–1:00` — Start minibt desk offline and open the file in Local chart.
   No account or upload is needed.
3. `1:00–2:00` — Add indicators, draw lines, change layout and save it.
4. `2:00–3:00` — Run a local strategy backtest and inspect metrics, equity,
   drawdown and trades.
5. `3:00–4:30` — Export a shareable HTML report or CSV; review before sharing.
6. `4:30–5:00` — Use only redistributable data; backtests are historical
   simulations and not financial advice.

## Troubleshooting

- Missing columns / parse errors: confirm the header aliases and timestamp
  format; try a small 100-row slice first.
- Parquet requires `pyarrow` installed (`pip install pyarrow`).
- Local cycles: switching to a larger cycle resamples on demand; lower cycles
  are disabled for local data (use the base cycle).
- Data rights / third-party market data: [`DATA_SOURCES.md`](../../DATA_SOURCES.md).

## Recording checklist

- [ ] Clean profile + temp demo CSV path (no personal folder names).
- [ ] No credentials or private data visible.
- [ ] Mention offline/local-only behavior and the backtest disclaimer.
- [ ] End card: docs site, `pip install minibt`, GitHub Issues.
