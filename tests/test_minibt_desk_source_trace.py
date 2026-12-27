"""指标「更多 → 原始码」追踪 ✓"""
from __future__ import annotations

from minibt.desk import source_trace


def test_builtin_source_traces_implementation_and_decorator():
    data = source_trace.trace_indicator_source('pta_sma')
    assert data['source']
    assert 'tobtind' in data['source']
    titles = [item['title'] for item in data['sections']]
    assert any('指标函数' in title for title in titles)
    assert any('CoreFunc' in title for title in titles)
    assert any('底层实现' in title for title in titles)


def test_unknown_source_is_empty():
    assert source_trace.trace_indicator_source('not_a_real_key') == {}

