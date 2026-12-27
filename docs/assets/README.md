# minibt desk assets

Screenshots and demo GIFs used by README / release notes.

| File | What it shows |
|---|---|
| `desk-home.png` | Offline local chart workspace (`minibt desk --offline`) |
| `desk-demo.gif` | Switching timeframes on the offline local chart (15s) |
| `desk-demo.mp4` | 12s MP4 demo (5 fps, offline local chart switching timeframes) |
| `desk-indicators-strategies.png` | Indicator & strategy library page |
| `desk-indicator-detail.png` | Indicator detail tab: chart with signals + strategy code/outline in editor dock |
| `desk-pi-assistant.png` | PI assistant panel (personal paths redacted) |
| `desk-strategy-lab.png` | Strategy lab entry page (factor / signal / scan / WF tabs; running a factor needs data setup) |
| `desk-quote-board.png` | Quote board / watchlist page |
| `desk-code-panel.png` | Bottom dock: strategy editor with opened sample_ma.py, outline, LSP status, backtest & optimize toolbar |
| `desk-backtest-result.png` | Strategy backtest result page: K-line + signals + equity/PnL panes |
| `desk-optimize.png` | Parameter optimization result page (optimization targets, param grid, trial table) |
| `desk-playground.png` | Browser Playground prototype (local static HTML) |
| `desk-report.png` | Shareable HTML backtest report prototype |
| `desk-lab-factor-demo.png` | Static factor evaluation demo page (RSI(14) on sample_btc_daily) |
| `desk-quote1.png` | Quote board market list (multi-market quote table) |
| `desk-quote2.png` | Quote heatmap view |
| `desk-chart.png` | Chart workspace with indicators, drawings and right rail |
| `desk-lap.png` | Strategy Lab entry page |
| `desk-pi.png` | PI assistant page with quick prompts and model controls |
| `desk-chart-pi.png` | Chart page with PI side panel and trading/account dock |
| `desk-slideshow.gif` | 8-screenshot slideshow preview (GIF, 1280×794, 23.6s, looping, no audio) |
| `desk-slideshow.mp4` | Same 8-screenshot slideshow as MP4 (H.264, 1502×932, 23.6s, no audio) |

All captures use the offline/headless demo mode with an isolated temporary
profile and temporary `HOME`/`USERPROFILE`; no real data or credentials are
included.

## Regenerate

Driven by headless desk + Edge CDP (Windows path; pass `--edge` for another
Chromium-based browser):

```bash
pip install pillow websocket-client imageio-ffmpeg markdown
# web prototypes / docs site
python scripts/build_playground.py
python scripts/build_report_prototype.py
python scripts/lab_factor_demo.py --html-out docs/en/lab-factor-demo.html
python scripts/build_en_docs.py
# video / gif
python scripts/make_demo_gif.py
python scripts/make_demo_video.py
# audit asset sizes / doc references / MANIFEST coverage
python scripts/audit_assets.py
python scripts/check_all.py
python scripts/check_all.py --pytest
# desktop screenshots (all pages; requires Edge/Chrome)
python scripts/capture_desk_screens.py
# single page:
python scripts/capture_desk_screens.py --only desk-strategy-lab
python scripts/capture_desk_screens.py --only desk-backtest-result
python scripts/capture_desk_screens.py --only desk-indicator-detail
```

Generated web-prototype screenshots (`desk-playground.png`, `desk-report.png`)
are captured with headless Edge directly from the generated HTML files
(`--screenshot` + `--virtual-time-budget`), one command per file.
