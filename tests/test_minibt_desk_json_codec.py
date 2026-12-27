"""desk JSON 编解码：orjson 快路径与标准库 fallback 语义一致 ✓"""
from __future__ import annotations

import json

import pytest


def test_dumps_matches_stdlib_semantics_for_nan_and_keys():
    from minibt.desk import protocol

    payload = {
        'a': [1, 2.5, float('nan'), float('inf'), -float('inf')],
        'b': {'x': None, 2: 'two'},
        'c': (1, 2),
    }
    text = protocol._dumps(payload)
    assert 'NaN' not in text and 'Infinity' not in text
    data = json.loads(text)
    assert data['a'] == [1, 2.5, None, None, None]
    assert data['b'] == {'x': None, '2': 'two'}
    assert data['c'] == [1, 2]


def test_dumps_and_loads_fallback_without_orjson(monkeypatch):
    from minibt.desk import protocol

    monkeypatch.setattr(protocol, '_orjson', None)
    script = protocol.encode_patch({
        'type': 'rows_update',
        'rows': [{'last': float('nan'), 'name': '豆一'}],
    })
    assert 'NaN' not in script
    data = json.loads(script[len('window.__desk.applyPatch('):-2])
    assert data['rows'][0] == {'last': None, 'name': '豆一'}

    message = protocol.encode_command({'cmd': 'ready', 'payload': {'n': 1}})
    assert protocol.decode_command(message) == {
        'cmd': 'ready', 'payload': {'n': 1}}


def test_loads_uses_shared_codec_and_rejects_garbage():
    from minibt.desk import protocol

    raw = protocol._dumps({'cmd': 'ui_state', 'payload': {'page': 'chart:X'}})
    assert protocol._loads(raw) == {
        'cmd': 'ui_state', 'payload': {'page': 'chart:X'}}
    with pytest.raises((TypeError, ValueError)):
        protocol._loads('{not json')
    assert protocol.decode_command('desk_~_{bad') == {}


def test_orjson_env_disable_flag_falls_back(monkeypatch):
    from minibt.desk import protocol

    monkeypatch.setattr(protocol, '_ORJSON_DISABLED', True)
    text = protocol._dumps({'v': 1.5, 'bad': float('nan')})
    assert json.loads(text) == {'v': 1.5, 'bad': None}


def test_encode_patch_roundtrip_non_ascii():
    from minibt.desk import protocol

    script = protocol.encode_patch({'type': 'toast', 'text': '你好'})
    assert script.startswith('window.__desk.applyPatch(')
    assert json.loads(script[len('window.__desk.applyPatch('):-2]) == {
        'type': 'toast', 'text': '你好'}
