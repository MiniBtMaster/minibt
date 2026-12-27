"""发布产物校验：wheel 内容 / 校验和 / RELEASE_NOTES 生成 ✓"""
from __future__ import annotations

import importlib.util
import io
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _make_wheel(path: Path, names: list[str]) -> None:
    with zipfile.ZipFile(path, 'w') as archive:
        for name in names:
            archive.writestr(name, b'x')


def _make_release_wheel(path: Path, version: str) -> None:
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr(
            f'pylightcharts-{version}.dist-info/METADATA',
            'Metadata-Version: 2.1\nName: pylightcharts\n'
            f'Version: {version}\n')


def _make_release_sdist(path: Path, version: str) -> None:
    content = (f'Metadata-Version: 2.1\nName: pylightcharts\n'
               f'Version: {version}\n').encode('utf-8')
    info = tarfile.TarInfo(f'pylightcharts-{version}/PKG-INFO')
    info.size = len(content)
    with tarfile.open(path, 'w:gz') as archive:
        archive.addfile(info, io.BytesIO(content))


def test_prepare_release_plans_steps_and_writes_checksums(tmp_path):
    module = _load('prepare_release')
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'pylightcharts-0.2.4-py3-none-any.whl').write_bytes(b'w')
    (dist / 'pylightcharts-0.2.4.tar.gz').write_bytes(b's')
    artifacts = module.write_checksums(dist, root=tmp_path)
    assert len(artifacts) == 2
    sums = (dist / 'SHA256SUMS.txt').read_text(encoding='utf-8')
    assert '*dist/pylightcharts-0.2.4-py3-none-any.whl' in sums
    assert '*dist/pylightcharts-0.2.4.tar.gz' in sums

    default_cmds = module.build_commands(dist)
    assert len(default_cmds) == 2
    assert '--no-isolation' in default_cmds[0]
    isolated_cmds = module.build_commands(dist, isolated=True)
    assert '--no-isolation' not in isolated_cmds[0]

    class Args:
        skip_build = False
        skip_checks = False
        skip_perf = False
        skip_fresh = False
        isolated = False

    steps = module.plan_steps(Args(), dist)
    labels = [step['label'] for step in steps]
    assert labels[:2] == ['build sdist', 'build wheel']
    assert 'write checksums' in labels
    assert 'check version consistency' in labels
    assert 'check sdist + wheel' in labels
    assert 'release notes + checksum verify' in labels
    assert 'perf baseline check' in labels
    assert 'check dist fresh' in labels

    code = module.run_steps([
        {'label': 'noop',
         'command': [sys.executable, '-c', 'print("ok")']},
        {'label': 'write checksums', 'action': 'checksums'},
    ], dist_dir=dist, root=tmp_path, quiet=True)
    assert code == 0


def test_prepare_release_version_consistency_and_optional_steps(tmp_path):
    module = _load('prepare_release')
    root = tmp_path
    (root / 'docs').mkdir()
    (root / 'pyproject.toml').write_text(
        '[project]\nname = "pylightcharts"\nversion = "1.2.3"\n',
        encoding='utf-8')
    (root / 'docs' / 'changelog.md').write_text(
        '# Changelog\n\n## [1.2.3] - 2026-01-01\n\n- x\n', encoding='utf-8')
    dist = root / 'dist'
    dist.mkdir()
    (dist / 'pylightcharts-1.2.3-py3-none-any.whl').write_bytes(b'w')
    (dist / 'pylightcharts-1.2.3.tar.gz').write_bytes(b's')
    checked = module.check_version_consistency(root, dist)
    assert checked['ok'] is True
    assert checked['pyproject'] == checked['changelog'] == '1.2.3'

    (root / 'docs' / 'changelog.md').write_text(
        '## [1.2.4] - x\n', encoding='utf-8')
    assert module.check_version_consistency(root, dist)['ok'] is False

    (root / 'docs' / 'changelog.md').write_text(
        '## [1.2.3] - x\n', encoding='utf-8')
    (dist / 'pylightcharts-1.2.3.tar.gz').unlink()
    (dist / 'pylightcharts-1.2.2.tar.gz').write_bytes(b's')
    mismatch = module.check_version_consistency(root, dist)
    assert mismatch['ok'] is False
    assert any('产物版本不一致' in item for item in mismatch['problems'])

    for path in dist.iterdir():
        path.unlink()
    missing = module.check_version_consistency(root, dist)
    assert missing['ok'] is False
    assert any('没有找到发布产物' in item for item in missing['problems'])

    class Args:
        skip_build = True
        skip_checks = False
        skip_perf = True
        skip_fresh = True
        isolated = False
        twine_check = True
        sign = True
        verify_sign = True
        gpg_key = 'KEY'

    steps = module.plan_steps(Args(), dist, root=root)
    labels = [step['label'] for step in steps]
    assert 'check version consistency' in labels
    assert 'twine check' in labels
    assert 'sign checksums' in labels
    assert 'verify checksum signature' in labels


def test_prepare_release_check_version_cli(tmp_path):
    module = _load('prepare_release')
    root = tmp_path
    (root / 'docs').mkdir()
    (root / 'pyproject.toml').write_text(
        '[project]\nversion = "1.0.0"\n', encoding='utf-8')
    (root / 'docs' / 'changelog.md').write_text(
        '## [1.0.0] - 2026-01-01\n', encoding='utf-8')
    dist = root / 'dist'
    dist.mkdir()
    (dist / 'pylightcharts-1.0.0-py3-none-any.whl').write_bytes(b'w')
    (dist / 'pylightcharts-1.0.0.tar.gz').write_bytes(b's')
    old_root = module.ROOT
    module.ROOT = root
    try:
        assert module.main(['--check-version', '--quiet']) == 0
        (root / 'docs' / 'changelog.md').write_text(
            '## [1.0.1] - 2026-01-02\n', encoding='utf-8')
        assert module.main(['--check-version', '--quiet']) == 1
    finally:
        module.ROOT = old_root


def test_check_wheel_accepts_clean_and_rejects_junk(tmp_path):
    module = _load('check_sdist')
    good = tmp_path / 'good.whl'
    names = list(module.REQUIRED_WHEEL) + [
        'pylightcharts-0.2.4.dist-info/METADATA',
        'pylightcharts/js/desk-suite.js',
    ]
    _make_wheel(good, names)
    assert module.check_wheel(good) == []

    bad = tmp_path / 'bad.whl'
    _make_wheel(bad, [
        'pylightcharts/__init__.py',
        'tests/test_foo.py',
        'examples/demo.py',
        'pylightcharts/__pycache__/x.pyc',
        'pylightcharts/panels/data_grid.py',
    ])
    problems = module.check_wheel(bad)
    assert any('missing from the wheel' in item for item in problems)
    assert any('forbidden in the wheel: tests/test_foo.py' in item
               for item in problems)
    assert any('forbidden in the wheel: examples/demo.py' in item
               for item in problems)
    assert any('__pycache__' in item for item in problems)


def test_release_notes_verifies_wheel_metadata_and_pyproject(tmp_path):
    module = _load('release_notes')
    root = tmp_path
    dist = root / 'dist'
    dist.mkdir()
    (root / 'pyproject.toml').write_text(
        '[project]\nversion = "0.2.4"\n', encoding='utf-8')
    _make_release_wheel(dist / 'pylightcharts-0.2.4-py3-none-any.whl',
                        '0.2.4')
    info = module.collect_artifacts(dist)
    assert info['problems'] == []
    assert info['pyproject_version'] == '0.2.4'
    assert info['signature'] is False

    (root / 'pyproject.toml').write_text(
        '[project]\nversion = "0.2.5"\n', encoding='utf-8')
    mismatch = module.collect_artifacts(dist)
    assert any('pyproject.toml' in item for item in mismatch['problems'])

    (root / 'pyproject.toml').write_text(
        '[project]\nversion = "0.2.4"\n', encoding='utf-8')
    _make_release_wheel(dist / 'pylightcharts-0.2.4-py3-none-any.whl',
                        '0.2.3')
    bad = module.collect_artifacts(dist)
    assert any('wheel METADATA' in item for item in bad['problems'])

    _make_release_wheel(dist / 'pylightcharts-0.2.4-py3-none-any.whl',
                        '0.2.4')
    _make_release_sdist(dist / 'pylightcharts-0.2.4.tar.gz', '0.2.3')
    bad_sdist = module.collect_artifacts(dist)
    assert any('sdist PKG-INFO' in item for item in bad_sdist['problems'])


def test_release_notes_generates_and_verifies_checksums(tmp_path):
    module = _load('release_notes')
    dist = tmp_path / 'dist'
    dist.mkdir()
    wheel = dist / 'pylightcharts-0.2.4-py3-none-any.whl'
    sdist = dist / 'pylightcharts-0.2.4.tar.gz'
    _make_release_wheel(wheel, '0.2.4')
    _make_release_sdist(sdist, '0.2.4')

    info = module.collect_artifacts(dist)
    assert info['version'] == '0.2.4'
    assert len(info['artifacts']) == 2
    assert info['problems'] == []
    wheel_hash = next(item['sha256'] for item in info['artifacts']
                      if item['name'] == wheel.name)

    module.collect_artifacts(dist, write_sums=True)
    sums = (dist / 'SHA256SUMS.txt').read_text(encoding='utf-8')
    assert f'{wheel_hash} *{wheel.name}' in sums
    assert module.collect_artifacts(dist)['problems'] == []

    out = dist / 'RELEASE_NOTES.md'
    assert module.main(['--dist', str(dist), '--out', str(out),
                        '--quiet']) == 0
    notes = out.read_text(encoding='utf-8')
    assert '# pylightcharts 0.2.4 release artifacts' in notes
    assert wheel_hash in notes
    assert 'pip install pylightcharts==0.2.4' in notes

    (dist / 'SHA256SUMS.txt').write_text(
        sums.replace(wheel_hash, '0' * 64), encoding='utf-8')
    stale = module.collect_artifacts(dist)
    assert any('hash mismatch' in item for item in stale['problems'])
    assert module.main(['--dist', str(dist), '--out', str(out),
                        '--quiet']) == 1

    # 恢复校验和并合并手写发布说明的 Highlights
    (dist / 'SHA256SUMS.txt').write_text(sums, encoding='utf-8')
    (dist / 'RELEASE_0.2.4.md').write_text(
        '# pylightcharts 0.2.4\n\n## Highlights\n\n- 新特性 A\n- 新特性 B\n\n## Install\n',
        encoding='utf-8')
    assert module.main(['--dist', str(dist), '--out', str(out),
                        '--quiet']) == 0
    merged = out.read_text(encoding='utf-8')
    assert '## Highlights' in merged
    assert '- 新特性 A' in merged and '- 新特性 B' in merged
    assert merged.count('## Install') == 1
    assert wheel_hash in merged

    # 没有 RELEASE_<ver>.md 时回退到 docs/changelog.md 对应版本段落
    (dist / 'RELEASE_0.2.4.md').unlink()
    docs = tmp_path / 'docs'
    docs.mkdir()
    (docs / 'changelog.md').write_text(
        '# Changelog\n\n## [0.2.4] - 2026-12-10\n\n### Added\n\n- 日志亮点\n\n'
        '## [0.2.3] - 2026-11-22\n\n- 旧版本\n',
        encoding='utf-8')
    assert module.main(['--dist', str(dist), '--out', str(out),
                        '--quiet']) == 0
    fallback = out.read_text(encoding='utf-8')
    assert '## Highlights' in fallback
    assert '- 日志亮点' in fallback
    assert '旧版本' not in fallback
    assert wheel_hash in fallback

    # gpg 签名附件
    (dist / 'SHA256SUMS.txt.asc').write_text('SIGNATURE', encoding='utf-8')
    signed = module.collect_artifacts(dist)
    assert signed['signature'] is True
    assert module.main(['--dist', str(dist), '--out', str(out),
                        '--quiet']) == 0
    signed_notes = out.read_text(encoding='utf-8')
    assert 'SHA256SUMS.txt.asc' in signed_notes
    assert 'gpg --verify SHA256SUMS.txt.asc SHA256SUMS.txt' in signed_notes
