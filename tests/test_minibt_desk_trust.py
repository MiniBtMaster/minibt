# coding: utf-8
"""G10 本地信任材料：SBOM 生成 / SHA256 生成与校验 / release checklist。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str):
    path = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sbom_build_from_project_pyproject():
    sbom_mod = _load('minibt_sbom', 'minibt/scripts/sbom.py')
    data = sbom_mod.build_sbom(timestamp='2026-12-24T00:00:00Z')
    assert data['bomFormat'] == 'CycloneDX'
    assert data['metadata']['component']['name'] == 'minibt'
    assert data['metadata']['component']['version'] == '1.4.2'
    names = {row['name'] for row in data['components']}
    assert 'numpy' in names
    assert 'pylightcharts' in names
    assert 'tqdm' in names
    assert any(row['scope'].startswith('optional:')
               for row in data['components'])
    text = json.dumps(data)
    assert 'tqsdk' in text and 'minibt:requirement' in text


def test_sbom_installed_and_cli(tmp_path):
    sbom_mod = _load('minibt_sbom2', 'minibt/scripts/sbom.py')
    data = sbom_mod.build_sbom(installed=True,
                               timestamp='2026-12-24T00:00:00Z')
    assert isinstance(data['components'], list)
    out = tmp_path / 'sbom.json'
    assert sbom_mod.main(['--out', str(out)]) == 0
    loaded = json.loads(out.read_text(encoding='utf-8'))
    assert loaded['metadata']['component']['name'] == 'minibt'
    assert out.read_text(encoding='utf-8').endswith('\n')


def test_hash_release_generate_verify_and_tamper(tmp_path):
    mod = _load('minibt_hash_release', 'minibt/scripts/hash_release.py')
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'a.whl').write_bytes(b'wheel-one')
    (dist / 'b.tar.gz').write_bytes(b'tar-two')
    sums = dist / 'SHA256SUMS.txt'
    path = mod.write_sums([str(dist)], str(sums))
    assert Path(path) == sums
    text = sums.read_text(encoding='utf-8')
    assert 'a.whl' in text and 'b.tar.gz' in text
    assert 'SHA256SUMS.txt' not in text
    result = mod.verify_sums(str(sums))
    assert result['ok'] is True and result['checked'] == 2
    assert mod.main(['--verify', str(sums)]) == 0
    # 篡改 → 校验失败
    (dist / 'a.whl').write_bytes(b'changed')
    bad = mod.verify_sums(str(sums))
    assert bad['ok'] is False
    assert [row['name'] for row in bad['results'] if not row['ok']] == ['a.whl']
    assert mod.main(['--verify', str(sums)]) == 1
    # 缺失文件
    (dist / 'b.tar.gz').unlink()
    missing = mod.verify_sums(str(sums))
    assert missing['ok'] is False
    row = next(item for item in missing['results']
               if item['name'] == 'b.tar.gz')
    assert row['exists'] is False


def test_release_checklist_exists_and_mentions_commands():
    checklist = (ROOT / 'minibt' / 'docs' / 'RELEASE_CHECKLIST.md').read_text(
        encoding='utf-8')
    for token in ('scripts/sbom.py', 'scripts/hash_release.py',
                  'SHA256SUMS.txt', 'check_all.py', 'External release steps'):
        assert token in checklist
