"""工作区快照（本地 / 实时图表）落盘与读取 ✓

Qt 的 file:// localStorage 不可靠，用户 2026-12-12 重启后只剩后端会话
里的实时图表。这里锁住 Python 侧独立文件的读写。
"""
from __future__ import annotations

import json

from minibt.desk import user_prefs


def test_workspace_roundtrip(monkeypatch, tmp_path):
    path = tmp_path / 'desk_workspace.json'
    monkeypatch.setattr(user_prefs, 'WORKSPACE_FILE', str(path))
    assert user_prefs.workspace() == {'tabs': []}

    record = {
        'tabs': [
            {'kind': 'chart', 'symbol': 'DCE.l2701', 'cells': ['DCE.l2701']},
            {'kind': 'local', 'cells': ['pp2609_60']},
        ],
        'at': '2026-12-12 10:00:00',
    }
    assert user_prefs.save_workspace(record) is True
    with open(path, encoding='utf-8') as handle:
        saved = json.load(handle)
    assert saved['tabs'][1]['kind'] == 'local'
    assert user_prefs.workspace()['tabs'][0]['symbol'] == 'DCE.l2701'


def test_workspace_bad_file_is_empty(monkeypatch, tmp_path):
    path = tmp_path / 'desk_workspace.json'
    path.write_text('{not json', encoding='utf-8')
    monkeypatch.setattr(user_prefs, 'WORKSPACE_FILE', str(path))
    assert user_prefs.workspace() == {'tabs': []}


def test_alerts_roundtrip_and_local_are_separate(monkeypatch, tmp_path):
    from minibt.desk import user_prefs
    path = tmp_path / 'desk_alerts.json'
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(path))
    assert user_prefs.alerts() == {'realtime': [], 'local': []}
    assert user_prefs.save_alerts({
        'realtime': [{'id': 1, 'symbol': 'DCE.l2701', 'price': 100}],
        'local': [{'symbol': 'a_60', 'items': [{'id': 1, 'price': 9}]}],
    })
    assert user_prefs.alerts()['realtime'][0]['symbol'] == 'DCE.l2701'
    assert user_prefs.local_alerts('a_60')[0]['price'] == 9
    assert user_prefs.local_alerts('b_60') == []
    assert user_prefs.save_local_alerts('b_60', [{'id': 2, 'price': 11}])
    data = user_prefs.alerts()
    assert {item['symbol'] for item in data['local']} == {'a_60', 'b_60'}
    assert len(data['realtime']) == 1


def test_workspace_keeps_pi_open_and_active_tab(monkeypatch, tmp_path):
    """关闭时 PI 助手开着 / 激活页签 → 重启快照必须保留 ✓"""
    path = tmp_path / 'desk_workspace.json'
    monkeypatch.setattr(user_prefs, 'WORKSPACE_FILE', str(path))
    record = {
        'tabs': [{'id': 'pi:app', 'kind': 'pi', 'tabKind': 'pi'}],
        'active': 'pi:app',
        'piOpen': True,
        'at': '2026-12-17 10:00:00',
    }
    assert user_prefs.save_workspace(record) is True
    saved = user_prefs.workspace()
    assert saved['piOpen'] is True
    assert saved['active'] == 'pi:app'
    assert saved['tabs'][0]['kind'] == 'pi'

    # 没打开 PI / 没激活页签时不写这两个键（兼容旧快照测试 ✓）
    assert user_prefs.save_workspace({'tabs': []}) is True
    empty = user_prefs.workspace()
    assert 'piOpen' not in empty
    assert 'active' not in empty
