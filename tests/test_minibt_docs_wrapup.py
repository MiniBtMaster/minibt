# coding: utf-8
"""#11 文档与校验收尾：预检步骤、README / Global Preview / MANUAL_TASKS 同步。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'minibt'


def test_check_all_includes_local_checks():
    text = (PKG / 'scripts' / 'check_all.py').read_text(encoding='utf-8')
    for token in ('check_plugin_templates.py',
                  'build_demo_storyboard.py',
                  '"--check"',
                  'audit_assets.py', 'build_en_docs.py', 'check_docs.py'):
        assert token in text, token


def test_readme_and_global_preview_link_new_local_assets():
    readme = (PKG / 'README.md').read_text(encoding='utf-8')
    for token in ('docs/en/demo-60s.html', 'docs/en/tutorial-csv-desk.md',
                  'docs/en/plugin-templates.md',
                  'docs/RELEASE_CHECKLIST.md',
                  'contrib/REVIEW_CHECKLIST.md',
                  'Settings → language',
                  'hosted report publishing is not implemented'):
        if token == 'docs/en/demo-60s.html':
            assert 'docs/en/demo-60s.md' in readme
            continue
        if token == 'hosted report publishing is not implemented':
            assert 'hosted\n  report publishing is not implemented' in readme \
                or 'hosted report publishing is not implemented' in readme
            continue
        assert token in readme, token
    preview = (PKG / 'docs' / 'en' / 'global-preview.md').read_text(
        encoding='utf-8')
    for token in ('3-step task card', 'Local drafts ready',
                  'Contribution templates', 'Release trust materials',
                  'final screen recording, voiceover and video upload are manual',
                  'demo-60s.md'):
        assert token in preview, token
    en_readme = (PKG / 'docs' / 'en' / 'README.md').read_text(encoding='utf-8')
    for token in ('tutorial-crypto.md', 'plugin-templates.md',
                  'build_demo_storyboard.py', 'sbom.py', 'hash_release.py',
                  'RELEASE_CHECKLIST.md'):
        assert token in en_readme, token


def test_manual_tasks_and_release_checklist_synced():
    manual = (PKG / 'docs' / 'MANUAL_TASKS.md').read_text(encoding='utf-8')
    for token in ('Local drafts prepared', 'Final screen recording',
                  'Rebuild `desk-settings.js`',
                  'scripts/build_demo_storyboard.py',
                  'scripts/sbom.py', 'scripts/hash_release.py',
                  'MINIBT_DESK_GLOBAL_GROWTH_LOCAL_TASKS.md'):
        assert token in manual, token
    checklist = (PKG / 'docs' / 'RELEASE_CHECKLIST.md').read_text(
        encoding='utf-8')
    for token in ('build_demo_storyboard.py', 'check_plugin_templates.py',
                  'RELEASING.md', 'SHA256SUMS.txt', 'sbom.json'):
        assert token in checklist, token
    releasing = (PKG / 'RELEASING.md').read_text(encoding='utf-8')
    for token in ('check_all.py', 'sbom.py', 'hash_release.py',
                  'RELEASE_CHECKLIST.md'):
        assert token in releasing
