# 5-minute quick start: bring your own CSV / Parquet

This tutorial uses **only local files** — no broker account, no market-data
subscription, no API key needed.

## 1. Prepare your data

The loader accepts K-line tables whose header contains at least:

```csv
datetime,open,high,low,close,volume
2026-01-02 09:30:00,42000.0,42650.0,41800.0,42530.0,125.4
2026-01-02 09:31:00,42530.0,42700.0,42350.0,42410.0,98.2
```

- Required columns: `datetime, open, high, low, close, volume`
  (aliases such as `date`/`time`, `o/h/l/c`, `vol`/`v` are accepted).
- Extra columns (e.g. `symbol`, `duration`, `price_tick`, `volume_multiple`)
  are optional.
- Make sure you have the right to use and redistribute the data you load.
  Do not commit private data or credentials to the repository.

## 2. Option A — open it in minibt desk

```bash
pip install minibt
minibt desk --offline
```

1. Open the **Local Charts** workspace tab (本地图表 in the Chinese UI).
2. Load your CSV / Parquet file.
3. Add indicators from the indicator toolbar, attach a strategy, or run a
   backtest on that chart.
4. Save / export the layout to reuse it next time.

`--offline` never connects to a broker or market gateway. If you want to test
without your own data, use the bundled sample files in `minibt/data/test/`
(`sample_btc_daily`, `sample_eth_daily`, `sample_spy_daily`, `l2609_60`, `test`).
All bundled samples are synthetic (see `data/test/NOTICE.md`).

## 3. Option B — use the data in a strategy script

Register a local file or a folder (one level of CSVs) once:

```python
from minibt import LocalDatas

LocalDatas.add(r"C:\data\my_btc_daily.csv")
# or a folder: LocalDatas.add(r"C:\data\crypto")
```

After that, the file name (`my_btc_daily`) appears under `LocalDatas`:

```python
from minibt import *


class MA(Strategy):
    params = dict(length1=10, length2=20)

    def __init__(self):
        self.kline = self.get_kline(LocalDatas.my_btc_daily)
        self.ma1 = self.kline.close.sma(self.params.length1)
        self.ma2 = self.kline.close.sma(self.params.length2)
        self.long_signal = self.ma1.cross_up(self.ma2)
        self.short_signal = self.ma1.cross_down(self.ma2)

    def next(self):
        if not self.kline.position:
            if self.long_signal.new:
                self.kline.buy()
            elif self.short_signal.new:
                self.kline.sell()
        elif self.kline.position > 0 and self.short_signal.new:
            self.kline.sell()
        elif self.kline.position < 0 and self.long_signal.new:
            self.kline.buy()


if __name__ == "__main__":
    Bt().run()          # backtest + chart
```

You can also pass an absolute path directly:
`self.get_kline(r"C:\data\my_btc_daily.csv")`.

## Notes

- If you rename/move/delete a registered external file, run `LocalDatas.add`
  again.
- Backtests are historical simulations and do not guarantee future results.
- Chinese docs cover more data sources: <https://www.minibt.cn>
