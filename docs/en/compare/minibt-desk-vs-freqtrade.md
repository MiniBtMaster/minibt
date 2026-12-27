# minibt desk vs Freqtrade

> Factual comparison as of **2026-12-24**; verify upstream documentation and
> license terms before choosing.

| Dimension | minibt desk | Freqtrade |
|---|---|---|
| Primary focus | Local-first quant workbench (charts + backtest + lab + AI agent) across crypto/futures/stocks | Crypto trading bot framework |
| UI | Desktop/browser/headless workbench | CLI + companion UI / Telegram |
| Markets | Crypto, China futures, HK/US stocks via local adapters | Crypto exchanges |
| Strategy language | Python | Python |
| Research tooling | Built-in strategy lab, factor evaluation, optimization, DSR/PBO/WF | Backtesting/hyperopt ecosystem |
| Live trading | Paper default; explicit confirmation; supported broker adapters | Crypto exchange execution |
| License | Apache-2.0 | GPL (see upstream) |
| Extensibility | Plugins, local data adapters, MCP/CLI | Exchange/strategy plugin ecosystem |

Choose **Freqtrade** for a specialized crypto bot workflow. Choose
**minibt desk** when you want a local multi-asset research/backtest workbench
with charts and an auditable agent.

Links: [benchmark.md](../benchmark.md) · [Back to docs](../README.md)
