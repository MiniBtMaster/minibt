"""第 69 轮：策略轻量补丁保留只读叠加线（同页策略 + 只读叠加不互相抹掉）✓"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs

    monkeypatch.setenv('MINIBT_DESK_INPROCESS', '1')
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_strategy_refresh_payload_keeps_readonly_overlay_items(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol = 'DCE.pp2701'
        page = f'chart:{symbol}~3'
        desk._realtime_overlays = {
            page: [{
                'name': 'ProbeOverlay',
                'key': '/tmp/probe_overlay.py|ProbeOverlay',
                'path': '/tmp/probe_overlay.py',
                'params': {},
                'paramMeta': {},
            }],
        }
        info = {
            'strategy': {'name': 'ProbePage2', 'path': '/tmp/p2.py'},
            'strategy_contracts': [symbol],
            '_ind_full_items': [
                {'key': 'editor:old', 'kind': 'line', 'data': [[1, 1]]},
                {'key': 'editor:ov_fast:line:0', 'kind': 'line',
                 'strategyOverlay': True,
                 'strategyOverlayKey': '/tmp/probe_overlay.py|ProbeOverlay',
                 'data': [[1, 2]]},
                {'key': 'editor:ov_slow:line:1', 'kind': 'line',
                 'strategyOverlay': True,
                 'strategyOverlayKey': '/tmp/probe_overlay.py|ProbeOverlay',
                 'data': [[1, 3]]},
                {'key': 'MACD_DIF', 'kind': 'line', 'data': [[1, 4]]},
            ],
        }
        tagged = [{'key': 'editor:p2_fast:line:0', 'kind': 'line',
                   'data': [[1, 5]]}]
        payload = desk._strategy_refresh_payload(
            symbol, info, tagged, page=page)
        assert payload is not None
        assert payload['page'] == page
        assert [item['key'] for item in payload['items']] == [
            'editor:p2_fast:line:0',
            'editor:ov_fast:line:0',
            'editor:ov_slow:line:1',
            'MACD_DIF',
        ]
        assert [entry['name'] for entry in payload['overlays']] == [
            'ProbeOverlay']
        assert payload['overlays'][0]['overlay'] is True
    finally:
        desk.close()


def test_strategy_refresh_payload_overlay_key_collision_dedupes(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol = 'DCE.pp2701'
        info = {
            'strategy': {'name': 'ProbePage2'},
            '_ind_full_items': [
                {'key': 'editor:p2_fast:line:0', 'strategyOverlay': True,
                 'data': [[1, 1]]},
                {'key': 'MA', 'data': [[1, 2]]},
            ],
        }
        tagged = [{'key': 'editor:p2_fast:line:0', 'data': [[1, 9]]}]
        payload = desk._strategy_refresh_payload(
            symbol, info, tagged, page=f'chart:{symbol}~3')
        assert payload is not None
        keys = [item['key'] for item in payload['items']]
        assert keys == ['editor:p2_fast:line:0', 'MA']
        assert payload['items'][0]['data'] == [[1, 9]]
    finally:
        desk.close()