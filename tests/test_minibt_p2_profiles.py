# -*- coding: utf-8 -*-
"""P2-5 安装分档 / 文档一致性测试。"""
from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_install_profiles_declared_and_documented():
    data = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    extras = data['project']['optional-dependencies']
    for key in ('desk', 'plot', 'live', 'research', 'all',
                'qt', 'news', 'jupyter', 'test', 'e2e', 'docs',
                'terminal', 'dev'):
        assert key in extras
        assert extras[key], f'extra {key} 不应为空'
    doc = ROOT / 'minibt_docs/docs/minibt_basic/1.32minibt_install_profiles.md'
    text = doc.read_text(encoding='utf-8')
    for key in ('desk', 'plot', 'live', 'research', 'all'):
        assert f'[{key}]' in text
    result = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/check_install_profiles.py')],
        cwd=str(ROOT), capture_output=True, text=True)
    assert result.returncode == 0, result.stderr + result.stdout


def test_doctor_accepts_python_314_and_pyproject_classifier():
    import json
    import minibt.doctor as doctor
    report = doctor.collect_report()
    assert report['python']['supported'] is True
    text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    assert 'Python :: 3.14' in text
    assert 'Minimum core import smoke' not in text
