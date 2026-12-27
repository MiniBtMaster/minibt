# Reproducible benchmark

Local, repeatable benchmark snapshot for **minibt 1.4.0** — generated from
`benchmarks/baseline.json` on **2026-12-24**. These are local desktop numbers,
not universal claims; always compare on the same machine / Python / data.

## Environment

| Item | Value |
|---|---|
| minibt | 1.4.0 |
| Python | 3.12.10 (Windows x64) |
| OS | Windows 11 (AMD64) |
| CPU logical cores | 12 |
| Baseline date (UTC) | 2026-12-24 |

## Commands

```bash
# Quick benchmark (~4s): imports, CSV hot read, 4 core indicators, empty backtest
python -m minibt bench --quick

# Full suite + JSON output
python -m minibt bench --json --out benchmarks/current.json

# Regression check against the baseline (>+15% AND >2ms fails)
python -m minibt bench --baseline benchmarks/baseline.json --fail-on-regression
```

Harness details: [`benchmarks/README.md`](../../../benchmarks/README.md).

## Selected baseline metrics (median, ms)

| Metric | Median (ms) |
|---|---:|
| import minibt | 5.1 |
| import Desk | 106.0 |
| CSV cold read (small sample) | 19.3 |
| CSV hot read (small sample) | 0.22 |
| CSV 100k cold read | 131.7 |
| CSV 100k hot read | 8.3 |
| SMA(20) | 1.34 |
| RSI(14) | 1.14 |
| ATR(14) | 1.48 |
| MACD | 3.17 |

Extended benchmark notes (million-row CSV, parallel speedup, backtest scale,
desk tick budget) are maintained in [`benchmarks/README.md`](../../../benchmarks/README.md).
Reproduce on your own machine and attach the environment/date when comparing.

## Interpreting results

- Cold import includes Python startup / pandas where noted by the harness;
  warm indicator timings exclude imports.
- Results vary by CPU, disk, Python version, and installed optional libraries.
- This page intentionally lists raw local measurements and commands rather
  than marketing claims.
