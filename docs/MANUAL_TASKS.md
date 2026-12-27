# Manual / out-of-band tasks for the global growth rollout

Items that cannot be fully done by local automation (no repo access, no real
accounts, or requiring human judgement). Keep this list updated as items are
completed.

## 1. Repository & GitHub setup (manual)

- [ ] Sync the local changes into the real `minibt` git repository and commit
      (`README.md`, `README.zh-CN.md`, `DATA_SOURCES.md`, `CONTRIBUTING.md`,
      `SECURITY.md`, `CODE_OF_CONDUCT.md`, `.github/`, `docs/`, `scripts/`,
      `data/test/*`, `data/utils.py`, `MANIFEST.in`, `pyproject.toml`).
- [ ] Enable **GitHub Discussions**.
- [ ] Enable **Security Advisories** (used by `SECURITY.md` and the issue
      template config link).
- [ ] Confirm Issue/PR templates and labels (`bug`, `enhancement`) render on
      GitHub and that the raw asset URLs in `README.md`
      (`raw.githubusercontent.com/.../main/docs/assets/...`) resolve after push.
- [ ] Check PyPI rendering of the English `README.md` (absolute links are used
      for images/LICENSE/CHANGELOG; verify the long description on the next
      release).

## 2. Real-market / live-account verification (manual)

- [ ] Verify desk connection flows with real accounts/gateways:
      TQSDK (Tianqin), CTP / XTP, Futu OpenD, Binance / Bybit / OKX.
- [ ] Confirm paper-trading and live-trading confirmation prompts in the
      desktop UI; screenshots here used offline/headless mode only.
- [ ] Check macOS/Linux `pip install minibt` + `minibt desk --offline` path
      manually (this workspace verified on Windows only).

## 3. Legal / compliance review (manual)

- [ ] Review `DATA_SOURCES.md` entries against current provider terms (TQSDK,
      CTP/XTP brokers, Futu, Binance, Bybit, OKX, Tongdaxin) or have counsel
      confirm the starting checklist.
- [ ] Confirm redistribution/commercial-use wording for bundled synthetic
      samples and for any future real-data sample pack.

## 4. Content & video judgement (manual)

- [x] **Local drafts prepared**: 75s demo storyboard + SRT captions + cue sheet
      (`docs/demo/60s-shotlist.json`, `docs/demo/60s-shotlist.md`,
      `docs/assets/desk-demo-60s.en.srt`, `scripts/build_demo_storyboard.py`)
      and three 5-minute tutorial storyboards/captions
      (`docs/en/demo-60s.md`, `tutorial-crypto.md`, `tutorial-us-stocks.md`,
      `tutorial-csv-desk.md`). Existing 15s/12s fixture capture scripts remain
      available; published page: `docs/en/global-preview.md`.
- [ ] Final screen recording, review, voice-over (if any) and upload of the
      60–90s demo and Crypto / US Stocks / CSV tutorials.
- [ ] Review English README/blog wording for positioning, tone and any
      unverified capability claims before public launch.
- [ ] Review English UI wording: Settings → language exposes the DOM i18n
      layer (`ui-i18n.ts`, major screens); source strings remain Chinese-first
      and rare legacy strings may fall back to Chinese.

## 5. Release / distribution (manual)

- [ ] Publish the Windows installer / release notes and confirm SmartScreen
      behaviour (installer currently unsigned).
- [ ] Create community channels that need external accounts (Discord, seed
      user list, directory submissions) — these are feedback/external-account
      dependent and intentionally excluded from the local automation scope.

## 6. Discovered engineering follow-ups (not manual-only)

- [x] **Desk "策略回测 → 回测结果" tab rendering** — FIXED: `_inject_driver`
      inserted the driver script before the first `</body>` literal, which also
      appears inside the inline JS bundle (HTML template strings), closing the
      script tag early and displaying raw JS in the iframe. Now inserts before
      the last `</body>`. Regression test:
      `tests/test_minibt_desk_backtest_chart_inject.py`. Screenshot:
      `docs/assets/desk-backtest-result.png`.
- [x] **Rebuild `desk-settings.js`** (single settings chunk) so the
      Settings → personalization "重新显示任务卡" onboarding reset row is in the
      packaged frontend. `desk.js` and `desk.css` for the onboarding card were
      rebuilt earlier; final `postbuild` token is `dd9562a9` (source + vitest
      coverage present).
- [x] **Engineering test cleanup (2026-12-24)** — full vitest 188 files / 1121
      tests passed; targeted pytest 429 passed + packaging 6 passed; outdated
      toolbar/drawing/lazy-chunk source assertions updated; added missing
      `minibt.execution` to `pyproject.toml` packages.
- [x] **Local website / docs / demo / template prep** — docs site rebuilt
      (`docs/en/site/`), 60s demo SRT/cue sheet generated, 5-minute tutorials
      drafted, contribution templates + validator added
      (`scripts/check_plugin_templates.py`), trust scripts added
      (`scripts/sbom.py`, `scripts/hash_release.py`) and
      `docs/RELEASE_CHECKLIST.md` created. `python scripts/check_all.py` passes.


## 7. Pending local changes to sync (no commit made yet)

Working tree additions/updates prepared locally and waiting for the next sync
into the real `minibt` git repository:

- Docs/metadata: `README.md`, `README.zh-CN.md`, `CHANGELOG.md`,
  `RELEASE_NOTES.md`, `RELEASING.md`, `DATA_SOURCES.md`, `CONTRIBUTING.md`,
  `SECURITY.md`, `CODE_OF_CONDUCT.md`, `MANIFEST.in`, `Dockerfile`,
  `docker-compose.yml`, `.dockerignore`, `pyproject.toml`,
  `docs/MANUAL_TASKS.md`, `docs/RELEASE_CHECKLIST.md`.
- English docs/site: `docs/en/README.md`, `docs/en/*.md` (incl. `benchmark.md`,
  `demo-60s.md`, `tutorial-crypto.md`, `tutorial-us-stocks.md`,
  `tutorial-csv-desk.md`, `plugin-templates.md`, `compare/*.md`, `llms.txt`),
  `docs/en/playground/`, `docs/en/site/`, `docs/en/report-example.html`,
  `docs/en/quickstart-*.md`, `docs/demo/60s-shotlist.*`,
  `docs/assets/desk-demo-60s.en.srt`.
- Assets: `docs/assets/*` (screenshots/GIF/MP4/SRT + README), including latest
  `desk-backtest-result.png`, `desk-optimize.png`, `desk-indicator-detail.png`,
  `desk-playground.png`, `desk-report.png`, `desk-lab-factor-demo.png`,
  `desk-demo-60s.en.srt` (`scripts/audit_assets.py` OK; audit now scans all
  docs markdown; `MANIFEST.in` includes `*.srt`).
- Code fix + tests: `desk/miniqt_backtest_chart.py` (`_inject_driver` last
  `</body>`), `tests/test_minibt_desk_backtest_chart_inject.py`,
  `tests/test_minibt_docs_consistency.py`, `tests/test_minibt_assets_audit.py`,
  `tests/test_minibt_docs_site.py`, `tests/test_minibt_desk_onboarding.py`,
  `tests/test_minibt_desk_g4.py`, `tests/test_minibt_desk_trust.py`,
  `tests/test_minibt_desk_plugin_templates.py`,
  `tests/test_minibt_demo_tutorials.py`.
- Desk growth code: `desk/onboarding.py`, `desk/currency.py`,
  `desk/adapter_template.py`, `desk/plugin_templates.py`,
  `desk/market_sessions.py`, `desk/user_prefs.py`, `desk/app.py`, `desk/mcp.py`,
  `data/onboarding_sample.py`, `contrib/` templates/fixtures/review checklist,
  `jslib/src/desk/{onboarding,share-report,ui-i18n}.ts` (all affected chunks
  rebuilt; `desk.html` token `dd9562a9`; see section 6).
- Sample data/scripts: `data/test/sample_*.csv`, `data/test/NOTICE.md`,
  `data/utils.py`, `scripts/gen_global_samples.py`, `scripts/build_playground.py`,
  `scripts/build_report_prototype.py`, `scripts/build_reports_batch.py`,
  `scripts/build_en_docs.py`, `scripts/capture_desk_screens.py`,
  `scripts/make_demo_gif.py`, `scripts/make_demo_video.py`,
  `scripts/build_demo_storyboard.py`, `scripts/check_plugin_templates.py`,
  `scripts/sbom.py`, `scripts/hash_release.py`, `scripts/check_docs.py`,
  `scripts/audit_assets.py`, `scripts/check_all.py`, `scripts/lab_factor_demo.py`.
- English docs/site additions since last checklist: `docs/en/lab-factor-demo.html`,
  `docs/en/site/search.html` (search with keyboard nav / empty-state links),
  per-page TOC, mobile CSS; `docs/en/README.md` Visual overview + Quick links.
- Optional/future: strategy-lab UI actual factor-run screenshot (currently using
  entry-page screenshot `desk-strategy-lab.png`; a reproducible data/factor-level
  demo is available at `docs/en/lab-factor-demo.html` via `scripts/lab_factor_demo.py`); hosted Playground/report/docs
  deployment; GitHub Discussions/Security settings; real-account verification.

## 8. Local growth-plan checkpoint

- Local executable items #1–#11 of the global growth plan are recorded in
  `MINIBT_DESK_GLOBAL_GROWTH_LOCAL_TASKS.md` (repo root). They still need the
  manual sync / external release steps in sections 1, 3, 4 and 5 above.
- Repeatable local checks: `cd minibt && python scripts/check_all.py` and
  `python scripts/check_all.py --pytest`; release trust commands are in
  [`RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md).
