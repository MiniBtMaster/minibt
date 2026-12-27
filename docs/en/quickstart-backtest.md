# 5-minute quick start: run your first backtest

No market-data account is required — this uses the **synthetic** sample data
bundled with the package (`sample_btc_daily`, `sample_eth_daily`,
`sample_spy_daily`, futures samples; see `data/test/NOTICE.md`).

## 1. Install and start offline

```bash
pip install minibt
minibt desk --offline
```

`minibt desk --offline` opens the desktop workspace without connecting to any
broker or market gateway. Use `minibt desk --offline --browser` if you prefer a
browser shell instead of the Qt window.

## 2. Run a backtest in the desk

1. Open a chart from the bundled sample data, e.g. `sample_btc_daily` (or load
   your own CSV/Parquet — see [quickstart-csv.md](quickstart-csv.md)).
2. Attach a strategy or open a local chart and run the built-in backtest.
3. Inspect the equity curve, drawdown, trade list and key statistics.
4. Open the **PI assistant** panel and ask it to explain the result, for
   example: “Explain the main source of drawdown in this backtest.”
5. Save your layout to reuse it next time.

## 3. Run the same idea from Python

```python
from minibt import *


class MA(Strategy):
    params = dict(length1=10, length2=20)

    def __init__(self):
        self.kline = self.get_kline(LocalDatas.sample_btc_daily)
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

- On Windows/macOS, keep the `if __name__ == "__main__":` guard so the desktop
  window can start in a subprocess.
- Chart engine choices: `Bt().run()` (native pylightcharts window),
  `Bt().run(gui=Gui.Bokeh)` (browser/bokeh server),
  `Bt().run(gui=Gui.PylightchartsWeb)` (browser + SSE).
- Parameter optimization (grid / Optuna) and signal backtests are documented
  under [`tutorials/`](https://github.com/MiniBtMaster/minibt/tree/main/tutorials).

## Notes

- Backtests are historical simulations and **do not guarantee future results**.
  This project is not financial advice.
- Paper trading is the default; live trading requires explicit confirmation.
- More tutorials (Chinese, most complete): <https://www.minibt.cn>
