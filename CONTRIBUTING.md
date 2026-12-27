# Contributing to minibt / minibt desk

Thanks for helping improve minibt desk! Contributions of all sizes are welcome:
bug reports, docs, translations, data adapters, strategies, indicators, UI
fixes and tests.

## Ways to contribute

- **Bug reports**: open an issue with version, OS, Python version, steps to
  reproduce, expected/actual behavior and full error text.
- **Feature requests**: describe the user problem first (who, workflow, where
  you got blocked), then the proposed solution.
- **Code / docs**: open a pull request. For larger changes, open an issue first
  so we can agree on scope.
- **Data adapters / strategies / indicators**: include sample data or fixtures
  you have the right to redistribute, plus a short usage note.

## Templates for adapters / strategies / indicators (G13)

Copy-ready local templates live in [`contrib/templates/`](contrib/templates/)
(adapter manifest + `BaseFeed` skeleton, strategy + `PluginManifest`, indicator
+ `PluginManifest`) with synthetic fixtures in [`contrib/fixtures/`](contrib/fixtures/).
Validate them locally before submitting:

```bash
python scripts/check_plugin_templates.py
```

Review checklist: [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md).
English overview: [`docs/en/plugin-templates.md`](docs/en/plugin-templates.md).

## Development setup

```bash
git clone https://github.com/MiniBtMaster/minibt.git
cd minibt
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -e ".[dev]"
```

- Python **3.12 / 3.13** are supported.
- Run the relevant tests before submitting:

```bash
pytest -q
```

## Pull request checklist

- [ ] Focused change; no unrelated refactors in the same PR.
- [ ] Tests added/updated for behavior changes (or explain why not).
- [ ] Docs/README updated when user-visible behavior changes.
- [ ] No secrets, account credentials, private data paths or third-party market
      data committed. See [DATA_SOURCES.md](DATA_SOURCES.md).
- [ ] English or Chinese is fine for issues/PRs; English is preferred for
      user-facing docs so global users can follow.

## Code style

- Keep changes small and readable; prefer explicit code over clever code.
- Do not break the public Python API in 1.x; discuss breaking changes first.
- UI / user-facing strings: avoid hardcoded text where an i18n boundary already
  exists.

## Security

Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## Community

Be respectful and constructive. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
