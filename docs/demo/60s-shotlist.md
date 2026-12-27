# minibt desk — 60-90s offline demo

- Target duration: **75s**
- Resolution: `1280x720`
- Notes: Synthetic samples only; no real broker/market account connected. Voiceover and upload are manual steps.

| # | Time | Shot | Screen | Action | Caption |
|---:|---|---|---|---|---|
| 1 | 0s–8s | Offline start & home workspace | Home page (offline) + docs quick links | Start `minibt desk --offline`; hover the home cards and the 3-step quick-start task card. | minibt desk: a local-first quant workbench. / Start offline, with synthetic sample data and no broker account. |
| 2 | 8s–22s | Open bundled sample data | Local chart with sample_btc_daily | Click the onboarding card's 'Open sample data' (or open Local chart → sample_btc_daily); switch to 1D/4h. | Open bundled synthetic sample data in one click. / Charts, layouts and data stay on your machine. |
| 3 | 22s–36s | Indicators & drawings | Chart with MA/BOLL/RSI + a trend line and measurement | Add an indicator from the toolbar, draw a trend line / Fibonacci, adjust chart type. | Add indicators and drawings from the built-in toolbox. / No scripting needed to inspect a setup. |
| 4 | 36s–52s | Strategy Lab backtest | Strategy Lab / backtest result + metrics and equity curve | Run the onboarding sample MA-cross backtest; show metrics, equity/drawdown and trade list. | Run a strategy backtest locally. / Review metrics, equity curve, drawdown and every trade. |
| 5 | 52s–64s | Export a shareable HTML report | Trend chart / backtest result → Share report HTML | Open chart right-click → Export data → Share report HTML (or Strategy Lab → Export share report); open the saved HTML. | Export a self-contained HTML report. / Share metrics, charts and context without uploading your data. |
| 6 | 64s–75s | PI assistant & next steps | PI assistant panel with an auditable tool card + end card | Open PI assistant and ask 'Explain the drawdown in this backtest'; show the tool card and final docs link. | Ask the PI assistant to explain your results with auditable tools. / Install with pip install minibt — docs and templates are on GitHub. |

## Recording / publishing steps (manual)

1. Run the offline desk in a clean profile and record at 1280×720:
   `minibt desk --offline` (or `python -m minibt.desk.headless --port 8765 --offline --no-trading --token-name demo`).
2. Existing local capture helpers:
   `python scripts/make_demo_video.py --duration 12` / `python scripts/make_demo_gif.py` (short fixture clips; replace with the full cue sheet for the final 60–90s recording).
3. Record voiceover/captions using `docs/assets/desk-demo-60s.en.srt`; upload and voiceover are manual.
4. Verify no credentials, private paths, real account numbers or proprietary market data appear in frames.
