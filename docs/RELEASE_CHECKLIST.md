# Release checklist (local, G10)

Manual release steps are **not automated/published** from this workspace
(no git push, PyPI upload, GitHub Release or image publishing here). Use this
checklist when cutting the next release.

## 1. Version & changelog
- [ ] Bump `minibt/pyproject.toml` `project.version` and `minibt/__init__.py`
      `__version__`; update `pylightcharts` dependency floor if needed.
- [ ] Update `minibt_docs/docs/changelog.md` / `changelog_simple.md`.
- [ ] Verify `python -m minibt.desk.mcp --config` prints the new server version.
- [ ] Run `cd minibt && python scripts/check_all.py` (docs links, assets audit,
      site rebuild). It also runs `scripts/check_plugin_templates.py` and
      `scripts/build_demo_storyboard.py --check`.

## 2. Build & test
- [ ] `pytest` targeted suites (desk onboarding / market sessions / trust /
      local cycle / stock disconnect / share report).
- [ ] `cd jslib && npx vitest run` (expect only documented pre-existing failures,
      or none after cleanup).
- [ ] Build affected frontend chunks (`desk.js`, `desk-chart-core.js`,
      `desk-chart.js`, `desk-local-chart.js`, `desk-settings.js`,
      `desk-strategy.js` as needed) + `node jslib/scripts/postbuild.mjs`.
- [ ] `python -m build --wheel` (and sdist) in `minibt/` **only when releasing**
      (do not repackage `MiniBtDeskFull` before 1.4.1 release).
- [ ] Frontend chunks rebuilt + `node jslib/scripts/postbuild.mjs`; package
      version / docs synced (see `RELEASING.md`).

## 3. Trust materials (local)
- [ ] `python minibt/scripts/sbom.py --installed --out dist-<ver>/sbom.json`
- [ ] `python minibt/scripts/hash_release.py dist-<ver> --out dist-<ver>/SHA256SUMS.txt`
- [ ] `python minibt/scripts/hash_release.py --verify dist-<ver>/SHA256SUMS.txt`
- [ ] Attach `sbom.json` + `SHA256SUMS.txt` to release assets.
- [ ] Optional: compare `sbom.json` with `pyproject.toml` dependencies.

## 4. Smoke checks
- [ ] `minibt desk --offline --check --json`
- [ ] `python -m minibt.desk.headless --port 8765 --offline --no-trading`
      and `curl http://127.0.0.1:8765/healthz`
- [ ] `python -m minibt bench --quick` / baseline comparison if perf-sensitive.
- [ ] Verify `docs/en/site/` rebuilt (`python scripts/build_en_docs.py`).

## 5. External release steps (manual, not in this workspace)
- [ ] Commit / tag / push; create GitHub Release; upload assets + checksums.
- [ ] Publish wheel/sdist to PyPI.
- [ ] Publish Docker image (if planned); update website / docs deployment.
- [ ] Post release notes / announcement.

## Notes
- Backtests are historical simulations, not financial advice.
- Do not commit credentials, API keys, private CSV data or local `~/.minibt/`
  user files into the repository.
