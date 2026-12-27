# -*- coding: utf-8 -*-
"""PI 自动压缩比例 `compress_at`（50%~100%，默认 60%）（用户 2026-12-25）

* `AgentRun.compress_at()`：读 `options['compress_at']`，夹到 0.5~1.0（0.6 / 60 都认）
* `maybe_compress()`：超过**设定比例**才压（以前写死 60%）
* `commands_pi._clamp_compress_at()`：写白名单时夹一下
"""
import pytest

from minibt.desk import agent
from minibt.desk.agent import COMPRESS_AT, AgentRun
from minibt.desk.commands_pi import _clamp_compress_at

MARK = [{'role': 'system', 'content': '摘要'}]


def make_run(options):
    run = AgentRun.__new__(AgentRun)
    run.options = dict(options)
    run.config = {'window': 100, 'model': 'm'}
    run.session = {'messages': [], 'usage': {}}
    run.pushed = []
    run.push = lambda patch: run.pushed.append(patch)
    run.context_overhead = lambda: 0
    run.drop_real_context = lambda: None
    run.save = lambda messages: None
    run.publish_context = lambda messages=None, final=False: {
        'context': 10, 'window': 100, 'percent': 10.0}
    return run


def test_compress_at_default_and_clamp():
    assert COMPRESS_AT == 0.90
    assert make_run({'compress': True}).compress_at() == pytest.approx(0.90)
    assert make_run({'compress_at': 0.5}).compress_at() == pytest.approx(0.5)
    assert make_run({'compress_at': 0.3}).compress_at() == pytest.approx(0.5)
    # 200（= 200%）→ 夹到 100% ✓
    assert make_run({'compress_at': 200}).compress_at() == pytest.approx(1.0)
    # 百分数写法也认 ✓
    assert make_run({'compress_at': 70}).compress_at() == pytest.approx(0.7)
    assert make_run({'compress_at': '80'}).compress_at() == pytest.approx(0.8)
    assert make_run({'compress_at': 'x'}).compress_at() == pytest.approx(0.90)


@pytest.fixture
def stub(monkeypatch):
    def fake_live(usage, messages, overhead):
        return 70, 'estimate'          # 70% 上下文

    monkeypatch.setattr(agent, 'live_context', fake_live)
    monkeypatch.setattr(agent, 'compress_messages',
                        lambda config, messages: MARK)
    return monkeypatch


def test_default_90_does_not_compress_at_70(stub):
    """默认 90%：70% 上下文**不**该压（用户 2026-12-25 把默认从 60% 改到 90%）✓"""
    run = make_run({'compress': True})
    messages = [{'role': 'user', 'content': 'x'}]
    assert run.maybe_compress(messages) is messages
    assert not run.pushed


def test_compress_when_over_threshold(stub):
    run = make_run({'compress': True, 'compress_at': 0.6})
    out = run.maybe_compress([{'role': 'user', 'content': 'x'}])
    assert out is MARK
    event = run.pushed[-1]
    assert event['event'] == 'compressed'
    assert event['at'] == pytest.approx(0.6)


def test_raise_threshold_blocks_compression(stub):
    """把比例调到 90% → 70% 上下文不该压 ✓"""
    run = make_run({'compress': True, 'compress_at': 0.9})
    messages = [{'role': 'user', 'content': 'x'}]
    assert run.maybe_compress(messages) is messages
    assert not run.pushed


def test_lower_threshold_triggers_earlier(stub):
    """调到 50% → 70% 上下文（本来 60% 也压，这里验证阈值生效）✓"""
    run = make_run({'compress': True, 'compress_at': 0.5})
    out = run.maybe_compress([{'role': 'user', 'content': 'x'}])
    assert out is MARK
    assert run.pushed[-1]['at'] == pytest.approx(0.5)


def test_compress_off_never_runs(stub):
    run = make_run({'compress': False, 'compress_at': 0.5})
    messages = [{'role': 'user', 'content': 'x'}]
    assert run.maybe_compress(messages) is messages


def test_legacy_default_migrated_to_90():
    """老会话存的是老默认 0.6 → 一次性迁到 0.9 ✓；自己选过的不动 ✓"""
    session = {'id': 's1', 'options': {'compress': True, 'compress_at': 0.6}}
    assert agent._migrate_compress_default(session) is True
    assert session['options']['compress_at'] == pytest.approx(0.90)
    assert session['compress_at_migrated'] is True
    # 第二次不再迁（用户之后自己设 60% 也能保住）✓
    session['options']['compress_at'] = 0.6
    assert agent._migrate_compress_default(session) is False
    assert session['options']['compress_at'] == pytest.approx(0.60)
    # 用户选过别的值（0.8）→ 不迁 ✓
    other = {'id': 's2', 'options': {'compress_at': 0.8}}
    assert agent._migrate_compress_default(other) is False
    assert other['options']['compress_at'] == pytest.approx(0.8)


def test_clamp_helper():
    assert _clamp_compress_at(0.6) == pytest.approx(0.6)
    assert _clamp_compress_at(70) == pytest.approx(0.7)
    assert _clamp_compress_at(20) == pytest.approx(0.5)
    assert _clamp_compress_at(300) == pytest.approx(1.0)
    assert _clamp_compress_at('x') is None
    assert _clamp_compress_at(0) is None


def test_option_whitelist_has_compress_at():
    import inspect

    from minibt.desk import commands_pi

    source = inspect.getsource(commands_pi)
    assert source.count("'compress_at')") >= 2
