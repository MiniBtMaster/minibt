# coding: utf-8
"""PI 上下文窗口 = 模型真实窗口（对齐 pi CLI 的 `(auto)`）✓

用户 2026-12-25 截图反馈：
* PI 助手右上角「上下文 94%（120k/128k）」；
* 同一模型在 pi CLI（powershell）里显示 `30.8% / 1.0M (auto)`；
* 真值：`GET https://api.deepseek.com/models` →
  `deepseek-flash` 的 `context_window = 1048576`（1M）✓

三个原因一起修：
1. 内置表 `MODEL_WINDOWS['deepseek-flash']` 写的是 128k（过时）✗
2. 只有手点「探测模型真实窗口」才会问供应商 → 不点就一直是表里的旧值 ✗
3. 会话里存着旧的 `contextWindow=128000` → 按 128k 裁历史 ✗
"""
from __future__ import annotations

import time

import pytest

from minibt.desk import agent, pi


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    monkeypatch.setattr(pi, 'MODELS_FILE', str(tmp_path / 'models.json'))
    monkeypatch.setattr(pi, '_AUTO_PROBE_AT', {})
    agent.RUNS.clear()
    yield


# ------------------------------------------------- ① 内置表 = 真实窗口（1M）
def test_deepseek_flash_window_is_one_million():
    assert agent.MODEL_WINDOWS['deepseek-flash'] == 1048576
    assert pi.model_window({}, 'deepseek-flash') == 1048576
    config = pi.model_config({
        'providers': {'deepseek': {'base': 'https://api.deepseek.com',
                                   'apiKey': 'k',
                                   'models': ['deepseek-flash']}},
        'active': {'provider': 'deepseek', 'model': 'deepseek-flash'},
    })
    assert config['window'] == 1048576


def test_report_percent_uses_real_window():
    """120k 真值 / 1M 窗口 = 11.4%，不再是 94%（120k/128k）✓"""
    usage = {'last_prompt': 120000, 'last_completion': 0,
             'context_real': 120000}
    report = agent.context_report([{'role': 'user', 'content': 'x'}],
                                  {'window': 1048576}, 'deepseek-flash',
                                  usage, 0)
    assert report['window'] == 1048576
    assert report['context'] == 120000
    assert report['percent'] < 20


# ------------------------------------------------- ② 自动探测（对齐 auto）
def test_ensure_window_probes_once_and_calls_back(monkeypatch):
    calls = []

    def fake_probe(models, provider='', timeout=8.0):
        calls.append(provider)
        models.setdefault('modelWindows', {})['deepseek-flash'] = 1048576
        return {'deepseek-flash': 1048576}

    monkeypatch.setattr(pi, 'probe_windows', fake_probe)
    seen = []
    models = {'providers': {'deepseek': {'apiKey': 'k',
                                         'models': ['deepseek-flash']}},
              'active': {'provider': 'deepseek', 'model': 'deepseek-flash'}}
    assert pi.ensure_window(models, 'deepseek-flash', 'deepseek',
                            lambda window, found: seen.append(window))
    deadline = time.time() + 5
    while time.time() < deadline and not seen:
        time.sleep(0.05)
    assert seen == [1048576]
    assert calls == ['deepseek']
    # 已经探测过 → 不再联网 ✓
    assert pi.ensure_window(models, 'deepseek-flash', 'deepseek') is False


# -------------------------------------------- ③ 旧会话的 128k 不能继续裁历史
def test_session_window_prefers_larger_detected_window(monkeypatch):
    monkeypatch.setattr(agent, 'MODEL_WINDOWS', dict(agent.MODEL_WINDOWS))
    session = {
        'id': 's1', 'model': 'deepseek-flash',
        'contextWindow': 128000,                     # 旧会话存下来的 128k
        'options': {'model': 'deepseek-flash'},
        'usage': {'context_window': 128000},
    }
    assert agent._session_window(session) == 1048576


def test_session_window_keeps_manual_override():
    """用户手填的窗口永远优先（哪怕比模型表小）✓"""
    pi.save_models({'providers': {'deepseek': {'apiKey': 'k',
                                               'models': ['deepseek-flash']}},
                    'active': {'provider': 'deepseek',
                               'model': 'deepseek-flash'},
                    'limits': {'window': 200000}})
    session = {'id': 's1', 'model': 'deepseek-flash',
               'contextWindow': 128000,
               'options': {'model': 'deepseek-flash'}, 'usage': {}}
    assert agent._session_window(session) == 200000
