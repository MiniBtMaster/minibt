# Plugin / adapter contribution review checklist

Use this checklist when reviewing a strategy, indicator, feed adapter or
feature-pack contribution. It is intentionally local/offline and does not
replace upstream review.

## Scope & license
- [ ] Purpose and supported markets/capabilities are clearly described.
- [ ] Code and fixtures are your own or redistributable; no proprietary market
      data, no copied third-party code without license compatibility.
- [ ] No credentials, account numbers, private paths or API keys in code,
      manifests, fixtures, screenshots or logs.

## Contract & safety
- [ ] Manifest has `id`, `type`, `version`, compatible `api_version`, `entry`.
- [ ] Feed adapters subclass `BaseFeed`; `quotes/klines/spec/contracts` only
      read cache and return immediately; network work happens in `warm()` or a
      background thread.
- [ ] Trading adapters explicitly declare capabilities/permissions; read-only
      templates stay `supports_trade = False`.
- [ ] No `eval`/`exec` of untrusted input; no hidden file/network/process
      side effects beyond documented capabilities.
- [ ] Live trading requires explicit confirmation and never runs automatically.

## Behavior & tests
- [ ] Focused tests cover happy path, invalid input and offline behavior.
- [ ] Synthetic fixture is small and committed only if redistributable.
- [ ] `python scripts/check_plugin_templates.py` passes.
- [ ] Existing tests still pass; no unrelated refactors in the same PR.

## Docs & UX
- [ ] README/manifest explains parameters, timeframes and data requirements.
- [ ] User-visible strings follow existing localization boundaries.
- [ ] Error messages are actionable (say what to check/install/configure).
