# coding: utf-8
"""首次进入 3 步任务卡（G1）：后端示例信息 + onboarding 设置项持久化。"""
from __future__ import annotations

import ast
import json
from pathlib import Path

from minibt.desk import onboarding, user_prefs


def test_onboarding_info_payload_and_sample_strategy_exist(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    payload = onboarding.info_payload()
    assert payload['type'] == 'onboarding_info'
    assert payload['sample_data'] == 'sample_btc_daily'
    assert payload['github_url'].startswith('https://github.com/')
    strategy = Path(payload['sample_strategy'])
    assert strategy.is_file()
    text = strategy.read_text(encoding='utf-8')
    assert 'LocalDatas.sample_btc_daily' in text
    tree = ast.parse(text)
    classes = [node.name for node in ast.walk(tree)
               if isinstance(node, ast.ClassDef)]
    assert 'OnboardingMaCross' in classes


def test_onboarding_setting_whitelisted_and_persisted(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    state = {
        'version': 1,
        'steps': {'sample': True, 'backtest': False, 'ai': False},
        'skipped': False,
        'completed': False,
        'starHintShown': False,
        'starHintDismissed': False,
        'updated_at': 200,
    }
    assert 'onboarding' in user_prefs.SETTING_KEYS
    values = user_prefs.set_setting('onboarding', state)
    assert values['onboarding'] == state
    raw = json.loads((tmp_path / 'prefs.json').read_text(encoding='utf-8'))
    assert raw['settings']['onboarding'] == state
    assert user_prefs.settings()['onboarding'] == state
    assert onboarding.state_from_settings(values) == state
    assert onboarding.state_from_settings({'onboarding': 'bad'}) is None
    assert onboarding.state_from_settings(None) is None
