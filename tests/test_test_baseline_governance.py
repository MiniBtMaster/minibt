# coding: utf-8
"""全量测试失败分类基线：脚本分类 / 新旧失败 / baseline JSON 结构 ✓"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'classify_tests.py'
BASELINE = ROOT / 'benchmarks' / 'test_baseline.json'


def _module():
    spec = importlib.util.spec_from_file_location(
        '_classify_tests', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_classify_failure_categories():
    mod = _module()
    assert mod.classify_failure(
        "ModuleNotFoundError: No module named 'tqsdk'")[0] == 'optional-dependency'
    assert mod.classify_failure(
        'ConnectionError: HTTPSConnectionPool failed 403') [0] == 'network'
    assert mod.classify_failure(
        'Could not load the Qt platform plugin "xcb"') [0] == 'desktop-qt'
    assert mod.classify_failure(
        'PermissionError: [Errno 13] Permission denied') [0] == 'environment'
    assert mod.classify_failure(
        'AssertionError: assert 2.9 < 0.5 cost') [0] == 'timing'
    assert mod.classify_failure(
        'AssertionError: assert 3 == 1') [0] == 'behavior-contract'
    assert mod.classify_failure('something unexpected')[0] == 'unknown'


def test_parse_failures_and_build_payload_new_resolved_accept():
    mod = _module()
    failures = mod.parse_failures('\n'.join([
        'FAILED tests/test_a.py::test_one - AssertionError: assert 1 == 2',
        'ERROR tests/test_b.py::test_two - ModuleNotFoundError: No module named "x"',
        'FAILED tests/test_c.py::test_three - ConnectionError: timeout',
        'short test summary info',
    ]))
    assert [row['id'] for row in failures] == [
        'tests/test_a.py::test_one',
        'tests/test_b.py::test_two',
        'tests/test_c.py::test_three',
    ]
    assert [row['category'] for row in failures] == [
        'behavior-contract', 'optional-dependency', 'network']
    # 摘要行没有原因时从失败块 E 行提取
    block = mod.parse_failures('\n'.join([
        '____ test_slow ____',
        'E       AssertionError: assert 2.9 < 0.5 cost',
        'FAILED tests/test_x.py::test_slow',
    ]))
    assert block[0]['category'] == 'timing'
    assert '2.9' in block[0]['reason']
    before = {
        'collected_full_suite': 10,
        'known_failures': [
            'tests/test_a.py::test_one',
            'tests/test_removed.py::test_old',
        ],
        'known_failure_details': [{
            'id': 'tests/test_a.py::test_one', 'status': 'failed',
            'category': 'behavior-contract', 'reason': 'old',
        }],
    }
    payload = mod.build_payload(
        before, failures[:2], returncode=1, duration_seconds=1.0,
        command='pytest', now='2026-12-25T00:00:00Z')
    assert payload['known_failures'] == [
        'tests/test_a.py::test_one',
        'tests/test_removed.py::test_old',
    ]
    assert payload['new_failures'] == ['tests/test_b.py::test_two']
    assert payload['resolved_failures'] == ['tests/test_removed.py::test_old']
    assert payload['failure_categories'] == {
        'behavior-contract': 1, 'recorded': 1}
    # accept_new：把新失败写入 known_failures，不再报 new_failures
    accepted = mod.build_payload(
        before, failures[:2], returncode=1, accept_new=True,
        now='2026-12-25T00:00:00Z')
    assert accepted['new_failures'] == []
    assert 'tests/test_b.py::test_two' in accepted['known_failures']
    assert accepted['failure_categories']['optional-dependency'] == 1


def test_baseline_json_is_structured_and_sorted():
    data = json.loads(BASELINE.read_text(encoding='utf-8'))
    assert isinstance(data.get('collected_full_suite'), int)
    assert data['collected_full_suite'] > 1000
    known = data.get('known_failures') or []
    assert known == sorted(set(known))
    details = data.get('known_failure_details') or []
    assert [row['id'] for row in details] == known
    for row in details:
        assert row.get('category')
        assert row.get('reason')
        file_part = row['id'].split('::', 1)[0]
        assert (ROOT / file_part).is_file(), row['id']
    counts = data.get('failure_categories') or {}
    assert sum(int(value) for value in counts.values()) == len(known)
    assert 'new_failures' in data and 'resolved_failures' in data
