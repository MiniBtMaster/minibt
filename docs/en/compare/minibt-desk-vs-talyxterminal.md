# minibt desk vs TalyxTerminal

> Factual comparison as of **2026-12-24**, based on each project's public
> documentation/source available locally. Verify upstream before relying on a
> cell; no performance claim is made without a reproducible benchmark.

| Dimension | minibt desk | TalyxTerminal |
|---|---|---|
| Core positioning | Local-first quant workbench: charts + backtests + strategy lab + auditable AI agent | Modular charting workspace / terminal |
| License | Apache-2.0 | See upstream repository |
| Desktop / local use | Yes (Windows desktop, browser shell, headless HTTP) | Yes (local web/desktop workspace) |
| Charts | Lightweight Charts / pylightcharts with drawings, indicators, replay, multi-layout | Chart engine with modules / panels |
| Backtest & research | Built-in Python strategy engine, parameter optimization, factor lab, DSR/PBO/WF tooling | Module-based; see upstream |
| AI agent | PI assistant + stdio MCP server + CLI + command table; tool calls visible in audit cards | Agent / module integration; see upstream |
| Extensibility | Apache-2.0 Python ecosystem, local data adapters, strategy/indicator plugins | Module / plugin architecture |
| Offline samples | Bundled synthetic CSV samples + offline workspace | See upstream |
| Platform notes | `docs/en/global-preview.md` | See upstream repository |

## When minibt desk is a better fit

- You want **local-first** data, layouts, strategies and logs on your machine.
- You value a Python-native research path: the same strategy code can be
  backtested, replayed and (where supported) paper/live traded.
- You want an **auditable AI agent** operating through explicit commands/MCP
  instead of hidden automation.
- You want to bring your own CSV/Parquet or local data adapters.
- You prefer an Apache-2.0 licensed core with inspectable tools and reports.

## When TalyxTerminal may be a better fit

- You prefer its specific modular charting UX or module ecosystem.
- Your workflow depends on features/adapters unique to its repository.

## Verify for yourself

```bash
pip install minibt
minibt desk --offline
python -m minibt bench --quick
```

Reproducible benchmark: [benchmark.md](../benchmark.md) ·
Data sources: [DATA_SOURCES.md](../../../DATA_SOURCES.md) ·
[Back to docs](../README.md)
