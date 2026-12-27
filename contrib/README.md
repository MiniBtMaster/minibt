# Contribution templates (G13)

Copy-ready, offline-safe templates and fixtures for community contributions:

| Template | Files | Use |
|---|---|---|
| Feed adapter | `templates/adapter/adapter.json`, `minimal_feed.py` | Read-only market-data adapter skeleton (BaseFeed contract, cache-only main-thread methods) |
| Strategy | `templates/strategy/manifest.json`, `ma_cross.py` | `Strategy` subclass with `params` / `next()` and PluginManifest |
| Indicator | `templates/indicator/manifest.json`, `sma.py` | `BtIndicator` class + functional indicator template |
| Fixtures | `fixtures/sample_ohlcv.csv`, `fixtures/adapter_spec.json` | Tiny synthetic OHLCV + adapter spec for local tests |

## Validate locally

```bash
python scripts/check_plugin_templates.py
python scripts/check_plugin_templates.py --json
```

Or from Python:

```python
from minibt.desk import plugin_templates as pt
assert pt.validate_all_templates()['ok'] is True
```

## Before submitting

Read [`REVIEW_CHECKLIST.md`](REVIEW_CHECKLIST.md). Key rules: no secrets or
private data, synthetic/redistributable fixtures only, no network calls in
main-thread `quotes/klines/spec/contracts`, declare `api_version` / permissions,
and include focused tests.

See also: [`docs/en/plugin-templates.md`](../docs/en/plugin-templates.md).
