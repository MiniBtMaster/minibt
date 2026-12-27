# 60–90s demo video script (local draft)

A 75-second offline demo storyboard for **minibt desk**. Everything shown uses
the bundled synthetic sample data — no broker, market-data account or real
account is connected. Voiceover recording and upload are manual follow-ups.

## Storyboard (75s total)

| Time | Shot | What to show | Caption / voiceover |
|---|---|---|---|
| 0:00–0:08 | Offline home | Start `minibt desk --offline`; home cards + 3-step quick-start card | minibt desk: a local-first quant workbench. Start offline, with synthetic sample data and no broker account. |
| 0:08–0:22 | Sample local chart | Open sample data (`sample_btc_daily`) in Local chart; switch 1D / 4h | Open bundled synthetic sample data in one click. Charts, layouts and data stay on your machine. |
| 0:22–0:36 | Indicators & drawings | Add an indicator; draw a trend line / Fibonacci; change chart type | Add indicators and drawings from the built-in toolbox. No scripting needed to inspect a setup. |
| 0:36–0:52 | Strategy Lab backtest | Run the onboarding MA-cross backtest; show metrics, equity/drawdown, trades | Run a strategy backtest locally. Review metrics, equity curve, drawdown and every trade. |
| 0:52–1:04 | Share report HTML | Chart right-click → Export data → Share report HTML (or Strategy Lab → Export share report); open the saved HTML | Export a self-contained HTML report. Share metrics, charts and context without uploading your data. |
| 1:04–1:15 | PI assistant / end card | Open PI assistant, ask for drawdown explanation; end card with `pip install minibt` + GitHub/docs | Ask the PI assistant to explain your results with auditable tools. Install with pip install minibt — docs and templates are on GitHub. |

Raw local cue sheet: [`../demo/60s-shotlist.md`](../demo/60s-shotlist.md).
English subtitles draft: [`../assets/desk-demo-60s.en.srt`](../assets/desk-demo-60s.en.srt).
Short fixture clip: [`../assets/desk-demo.mp4`](../assets/desk-demo.mp4) (`12s`).
GIF fixture: [`../assets/desk-demo.gif`](../assets/desk-demo.gif).

## Recording checklist

1. Use a clean profile (`MINIBT_DESK_PREFS` temp path) and offline mode:
   `minibt desk --offline --browser --port 8765` or headless
   `python -m minibt.desk.headless --port 8765 --offline --no-trading --token-name demo`.
2. Record at **1280×720** (or 1000×625 for GIF fixtures) with no private paths,
   credentials, account numbers or third-party data in frames.
3. Existing local capture helpers (short fixture clips):
   - `python scripts/make_demo_video.py --duration 12`
   - `python scripts/make_demo_gif.py --frames 14`
   - `python scripts/capture_desk_screens.py`
4. Rebuild the cue sheet / SRT after editing `docs/demo/60s-shotlist.json`:
   `python scripts/build_demo_storyboard.py`
   then verify with `python scripts/build_demo_storyboard.py --check`.
5. Voiceover, final upload and hosting are intentionally **manual** steps.

## Notes for reviewers

- Keep claims factual: local-first, offline workspace, Python research/backtest
  toolkit, auditable PI/MCP tools. Avoid performance or profit claims.
- Show only bundled synthetic samples (`data/test/NOTICE.md`); if using your
  own CSV in a later cut, check redistribution rights first.
- Backtests are historical simulations and not financial advice.
