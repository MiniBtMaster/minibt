# Plugin / adapter contribution templates

Copy-ready local templates for community contributions (G13). They are
**offline templates** — no network access, no credentials, no bundled market
data — and are validated by a local static checker.

## Template layout

| Kind | Path | Files |
|---|---|---|
| Feed adapter | `contrib/templates/adapter/` | `adapter.json` (spec), `minimal_feed.py` (`MinimalFeed(BaseFeed)`) |
| Strategy | `contrib/templates/strategy/` | `manifest.json` (`PluginManifest`), `ma_cross.py` (`TemplateMaCross(Strategy)`) |
| Indicator | `contrib/templates/indicator/` | `manifest.json` (`PluginManifest`), `sma.py` (`TemplateSma(BtIndicator)` + functional `template_sma`) |
| Fixtures | `contrib/fixtures/` | `sample_ohlcv.csv` (synthetic OHLCV), `adapter_spec.json` |

## Validate locally

```bash
python scripts/check_plugin_templates.py
python scripts/check_plugin_templates.py --json
```

From Python:

```python
from minibt.desk import plugin_templates as pt
result = pt.validate_all_templates()
assert result['ok'] is True
```

Checks performed:

- adapter spec passes `minibt.desk.adapter_template.validate_adapter_spec`
  (id, kind, markets, timezone, currency, capabilities, session overrides);
- `MinimalFeed` subclasses `BaseFeed` and implements the cache-only main-thread
  methods (`available`, `quotes`, `klines`, `spec`, `contracts`, `warm`);
- strategy / indicator manifests parse as `PluginManifest` with compatible
  `api_version` and expected `type`;
- strategy/indicator Python files parse via AST and contain the expected class
  bases and methods (`Strategy` + `next`, `BtIndicator` + `next`).

## Adapter rules

- `quotes()` / `klines()` / `spec()` / `contracts()` must **only read cache**
  and return quickly (the desk UI calls them on the main thread).
- Network I/O belongs in `warm()` or a background thread.
- Read-only adapters stay `supports_trade = False`; trading adapters must
  declare capabilities/permissions explicitly and never auto-trade.
- Put required environment variable **names** in `env`; never commit secrets.
- Optional `session_overrides` can register timezone / intervals / weekdays /
  unknown-market behavior with `minibt.desk.market_sessions`.

## Review checklist

Before submitting a PR, complete
[`contrib/REVIEW_CHECKLIST.md`](../../contrib/REVIEW_CHECKLIST.md):

- redistributable code/data only; no credentials, private paths or proprietary
  market data;
- manifest valid (`id`, `type`, `version`, `api_version`, `entry`);
- offline focused tests + synthetic fixtures;
- `python scripts/check_plugin_templates.py` passes;
- docs explain parameters, timeframes and data requirements.

Backtests and examples are historical/illustrative only and not financial
advice. See [Contributing](../../CONTRIBUTING.md) and
[DATA_SOURCES.md](../../DATA_SOURCES.md).
