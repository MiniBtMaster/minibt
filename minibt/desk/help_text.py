"""English editor help text (kept out of app.py for line ratchet)."""

EDITOR_HELP_EN = """Editor Help (minibt desk code editor)

[Indicators]

1. An indicator is added to the chart cell last clicked by the mouse.
2. Indicators are distinguished by indicator name: adding an indicator with the same name replaces the previous one.
3. Multiple indicators with different names can be added to a chart.
4. Local charts recalculate from the current CSV; realtime charts recalculate from the current contract.
5. BtIndicator can set PlotInfo styles (linestyle / bandstyle / signalstyle / tablestyle / spanstyle / candlestyle / vpstyle / watermark); function-based indicators only get automatic colors and cannot set these styles.
6. Each local chart page is an independent copy: indicators / strategies are stored per page, so two pages loading the same CSV do not affect each other; loading data loads only K-lines (previously added indicators are not restored) — add indicators again or use an indicator template.
7. For indicators with `pair_klines = (leg_a, leg_b)`, backtest / optimization automatically uses pair_backtest and keeps the real K-lines of both contracts; single-leg indicators use signal_backtest.
8. Indicators can output lines in only two ways (do NOT return in __init__):
   a) Return a tuple from next(): `def next(self): ha = self.ha();
      return ha.open.values, ha.high.values, ha.low.values, ha.close.values`
      — each element corresponds to a line (recommended, same as built-in indicators);
   b) Assign to self.lines in __init__: `self.lines.open = ha.open` (no return).
   Writing `def __init__(self): ...; return a, b, c` raises
   "returned data format must be (pd.DataFrame, pd.Series, np.ndarray)" — returned values are not treated as indicator lines.
   Also `self.ha` is a method: call `self.ha()` (omitting parentheses raises
   cannot unpack non-iterable method object).

[Add to Chart]

1. Indicators
   1. Added to the last clicked chart cell; same name replaces, different names coexist.
   2. File parsing order: Strategy -> strategy; otherwise BtIndicator + trading signals -> indicator signals; otherwise a normal indicator.
   3. Adding to chart calculates once and does not place orders; replay play / step advances strategy next.
2. Strategies: smart add
   1. Form 1: get_kline(LocalDatas.xxx) / get_kline("SHFE.xxx")
      - Scans contracts in the strategy source and chooses a layout automatically:
        1 contract -> single chart; 2 -> left/right; 3 -> three in a row; 4 -> 2x2 grid.
      - Local chart: loads the local CSV / LocalDatas by name.
        Realtime chart: validates via Tianqin quotes first (exists, not delisted, tradable), then loads K-lines.
      - Missing data / invalid contract / delisted -> dialog, original layout unchanged.
      - Auto layout supports up to 4 contracts; open more charts manually first.
   2. Form 2: self.klines1 / klines2 / ...
      - No contract names: the system cannot know what to load automatically.
      - Select the layout manually and load at least up to the highest klinesN used.
      - Missing charts trigger a dialog; extra klinesN are None and .close raises an error.
   3. One chart holds one strategy; adding again replaces it; strategy lines take priority over indicators.
      In local / realtime charts one page supports only one strategy:
        - Adding to chart again (same or another strategy) clears the previous strategy from all layout cells, then loads the new one; layout / indicators / drawings are kept.
        - To watch / run multiple strategies at once, open multiple local chart pages:
          top bar + -> Local Chart, or Home -> Chart Workspace -> New Local Chart;
          each page can hold one strategy (the same CSV can be opened in several pages).
        - Or use "Live Strategy" (Bt(live=True)) which does not occupy a chart page and can run multiple strategies (editor "Live Strategy" button shows "Running xN").
   4. Pair strategies call get_kline twice for two legs; local charts use a left/right layout automatically.
   5. After editing a strategy file, click "Add to Chart" again; it does not hot reload.
   6. After a strategy starts, an error in next() does not affect the chart (does not close the page or clear lines): the first error shows a dialog, later errors appear in the terminal / Run Logs (at most one every 10 seconds). After fixing: remove the strategy (toolbar trash -> strategy manager) and add it to chart again.
   7. If an indicator cannot be computed (invalid params / insufficient data / script error), a dialog appears and the indicator is not added (automatically rolled back).

[Strategies]

1. Single-contract strategy
   1. When the strategy specifies a valid contract and interval, that contract/interval is used as the K-line data.
   2. When no contract is specified, the first chart's contract and interval are used; self.kline is available directly as the K-line data source.
   3. When the specified contract is invalid, the first chart's contract and interval are used.
2. Multi-contract strategy
   1. A multi-contract strategy must specify valid contracts and intervals, and can be used only after self.get_kline returns valid data.
   2. Pair strategies (two legs) are multi-contract strategies: call get_kline for both legs, then combine spread / signals with IndFrame.
   3. With multiple charts, self.klines1/2/... map to charts 1/2/...; the highest index used must not exceed the number of loaded charts.
3. Strategy replay / local simulated account
   1. Clicking "Add to Chart" does not place orders; entering replay (>>) does not place orders either; only during play / stepping does next() trade the local simulated account automatically.
   2. With a strategy, the local simulated account is reset using minibt built-in account parameters:
       initial capital = Strategy.config.value; margin rate / commission / slippage come from config and each KLine / Broker. Single-contract commission can be overridden in the strategy:
           self.data.fixed_commission = 1.
   3. Manual buy / sell without a strategy still uses Settings -> Simulated Account.
   4. P&L / commission are multiplied by contract multiplier; futures available funds are calculated from used margin.

[Strategy Backtest / Parameter Optimization]

The "Strategy Backtest" and "Parameter Optimization" buttons in the editor toolbar apply to the currently edited file.

1. Strategy backtest
   1. The file must contain one or more strategy classes inheriting minibt.Strategy; click "Strategy Backtest" to run a normal backtest in the background and show a chart + trade records.
   2. If the file has BtIndicator + trading signals but no Strategy, signal_backtest(...) is used (single contract).
   3. If an indicator has pair_klines = (leg_a, leg_b), pair_backtest(...) is used and both real contracts are kept.
   4. Backtests use minibt's own account, not the local chart's desk simulated account.

2. Parameter optimization (strategy)
   1. Set op_config in the strategy class, e.g.:

           class MyStrategy(Strategy):
               params = dict(length=10)
               op_config = OpConfig(
                   target=['sharpe'],
                   weights=(1.,),
                   opconfig=OptunaConfig(n_trials=100),
                   op_method='optuna',
                   params=dict(length=(5, 30, 1)))

   2. Click "Parameter Optimization": runs in the background, shows a progress bar, then automatically re-backtests with the best parameters.
   3. The "Parameter Optimization" tab in "Trade Records" shows the parameter list (filter / sort), save results, optimization charts (Optuna visualization), backtest selected solution, and write back best parameters.

3. Parameter optimization (indicator signals)
   1. The file must contain a class inheriting minibt.BtIndicator with complete trading signals:
       long_signal + exitlong_signal, or short_signal + exitshort_signal, or both directions (signal names listed in lines).
   2. Use class attribute data to specify data (LocalDatas supported), e.g.:

           class MyMA(BtIndicator):
               data = LocalDatas.test
               lines = ['ma1', 'ma2', 'long_signal', 'short_signal',
                        'exitlong_signal', 'exitshort_signal']
               params = dict(length1=10, length2=20)
               op_config = OptimizeConfig(
                   params=dict(length1=(5, 30, 2), length2=(30, 60, 2)),
                   target=['final_equity', 'sharpe'], method='optuna',
                   config={'n_trials': 100})

               def next(self):
                   ...

   3. If op_config is not defined, clicking "Parameter Optimization" opens a dialog to enter parameter ranges / target / method.
   4. The result UI is identical to strategy optimization (list / chart / write back / backtest selected).
   5. Signal backtest / optimization has no result target; use final_equity for equity.
   6. For paired indicators add pair_klines and pair_backtest_kwargs; optimization automatically uses pair_backtest and keeps both legs.
   7. Detection order: strategy with op_config first, then indicator with signals; if neither matches, a message is shown."""
