"""9.5.2 性能：WS 二进制补丁延迟编码（DSP2 合帧不再重复编码）✓"""
from __future__ import annotations

import pathlib

from minibt.desk import binary as binary_mod
from desk_source import legacy_app_source

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _bars(count: int, base: float = 100.0):
    return [{'time': 1_700_000_000 + index * 60,
             'open': base + index, 'high': base + 1 + index,
             'low': base - 1 + index, 'close': base + 0.5 + index,
             'volume': 10.0}
            for index in range(count)]


class _Client:
    alive = True
    scope = None

    def __init__(self, client_id: int = 1):
        self.id = client_id
        self.texts = []
        self.binaries = []

    def send_text(self, text):
        self.texts.append(text)

    def send_binary(self, data):
        self.binaries.append(data)


class _StubDesk:
    pass


def test_can_encode_binary_patch_matches_encoder():
    big = {'type': 'kline', 'symbol': 'A', 'bars': _bars(200)}
    small = {'type': 'kline', 'symbol': 'A', 'bars': _bars(10)}
    assert binary_mod.can_encode_binary_patch(big) is True
    assert binary_mod.can_encode_binary_patch(small) is False
    assert binary_mod.can_encode_binary_patch(None) is False
    assert binary_mod.encode_binary_patch(big).startswith(b'DSP1')
    assert binary_mod.encode_binary_patch(small) is None
    indicator = {'type': 'indicator', 'items': [
        {'key': 'MA20', 'data': [[1_700_000_000 + i * 60, float(i)]
                                 for i in range(150)]}]}
    assert binary_mod.can_encode_binary_patch(indicator) is True


def _count_encoders(monkeypatch):
    calls = {'single': 0, 'batch': 0}
    real_single = binary_mod.encode_binary_patch
    real_batch = binary_mod.encode_binary_batch

    def single(patch, **kwargs):
        calls['single'] += 1
        return real_single(patch, **kwargs)

    def batch(patches, **kwargs):
        calls['batch'] += 1
        return real_batch(patches, **kwargs)

    monkeypatch.setattr(binary_mod, 'encode_binary_patch', single)
    monkeypatch.setattr(binary_mod, 'encode_binary_batch', batch)
    return calls


def test_ws_flush_multi_cell_kline_encodes_only_once(monkeypatch):
    from minibt.desk.binary import decode_binary_batch
    from minibt.desk.ws import DeskSocketHub

    calls = _count_encoders(monkeypatch)
    hub = DeskSocketHub(_StubDesk(), batch_interval=0.01)
    client = _Client()
    hub._clients[1] = client
    bars = _bars(200)
    for cell in range(1, 9):
        hub.publish({'type': 'kline', 'symbol': 'A', 'cell': cell,
                     'replace': True, 'bars': bars})
    assert hub.flush() == 8
    # 9 格同款 K 线：不再逐条 encode_binary_patch，只做 1 次 DSP2 批量编码
    assert calls == {'single': 0, 'batch': 1}
    assert len(client.binaries) == 1
    items = decode_binary_batch(client.binaries[0])
    assert len(items) == 8
    assert {item['cell'] for item in items} == set(range(1, 9))
    stats = hub.stats()
    assert stats['binary_frames'] == 1
    assert stats['binary_batched_frames'] == 1
    assert stats['binary_patches'] == 8


def test_merge_kline_cell_patch_rules():
    from minibt.desk.ws import _merge_kline_cell_patch

    bars = _bars(2)

    def patch(cell, **overrides):
        base = {'type': 'kline', 'symbol': 'A', 'page': 'chart:A',
                'cell': cell, 'cycle': 60, 'replace': False,
                'bars': bars}
        base.update(overrides)
        return base

    merged = _merge_kline_cell_patch(patch(1), patch(2))
    assert merged is not None
    assert merged['cells'] == [1, 2] and merged['cell'] == 1
    # 共享同一个 bars 引用才合并
    assert _merge_kline_cell_patch(
        patch(1), patch(2, bars=_bars(2))) is None
    assert _merge_kline_cell_patch(
        patch(1), patch(2, cycle=120)) is None
    assert _merge_kline_cell_patch(
        patch(1), patch(2, symbol='B')) is None
    assert _merge_kline_cell_patch(
        patch(1), patch(2, replace=True)) is None


def test_ws_kline_cells_merge_respects_client_capability():
    from minibt.desk.binary import decode_binary_batch, decode_binary_header
    from minibt.desk.ws import DeskSocketHub

    hub = DeskSocketHub(_StubDesk(), batch_interval=0.01)
    modern = _Client(1)
    modern.scope = {'page': 'chart:A', 'caps': ['kline.cells']}
    legacy = _Client(2)
    legacy.scope = {'page': 'chart:A'}
    hub._clients[1] = modern
    hub._clients[2] = legacy
    bars = _bars(200)
    for cell in range(1, 9):
        hub.publish({'type': 'kline', 'symbol': 'A', 'page': 'chart:A',
                     'cell': cell, 'cycle': 60, 'replace': True,
                     'bars': bars})
    assert hub.flush() == 8
    assert len(modern.binaries) == 1
    header = decode_binary_header(modern.binaries[0])
    assert header and header.get('type') == 'binary'
    modern_patches = decode_binary_batch(modern.binaries[0])
    assert len(modern_patches) == 1
    merged = modern_patches[0]
    assert merged['cells'] == list(range(1, 9))
    assert merged['cell'] == 1 and len(merged['bars']) == 200
    assert 'symbol' in merged and merged.get('page') == 'chart:A'
    # 旧客户端不受影响：仍是 8 条独立分格补丁
    assert len(legacy.binaries) == 1
    legacy_patches = decode_binary_batch(legacy.binaries[0])
    assert len(legacy_patches) == 8
    assert [item['cell'] for item in legacy_patches] == list(range(1, 9))
    assert all('cells' not in item for item in legacy_patches)


def test_ws_kline_cells_merge_text_incremental():
    import json

    from minibt.desk.ws import DeskSocketHub

    hub = DeskSocketHub(_StubDesk(), batch_interval=0.01)
    modern = _Client(1)
    modern.scope = {'page': 'chart:A', 'caps': ['kline.cells']}
    legacy = _Client(2)
    legacy.scope = {'page': 'chart:A'}
    hub._clients[1] = modern
    hub._clients[2] = legacy
    bars = _bars(2)                    # <128 行走 JSON 文本
    for cell in range(1, 5):
        hub.publish({'type': 'kline', 'symbol': 'A', 'page': 'chart:A',
                     'cell': cell, 'cycle': 60, 'replace': False,
                     'bars': bars})
    assert hub.flush() == 4
    assert len(modern.texts) == 1 and not modern.binaries
    modern_payload = json.loads(modern.texts[0])
    assert modern_payload['type'] == 'patch'
    merged = modern_payload['patch']
    assert merged['cells'] == [1, 2, 3, 4] and len(merged['bars']) == 2
    legacy_payload = json.loads(legacy.texts[0])
    assert legacy_payload['type'] == 'patch_batch'
    assert len(legacy_payload['patches']) == 4
    assert all('cells' not in item for item in legacy_payload['patches'])


def test_frontend_kline_cells_capability_wiring():
    app = (ROOT / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    assert "caps: ['kline.cells']" in app
    assert 'klinePatchCells' in app
    assert 'page.setCellBars(targetCell, bars' in app
    helper = (ROOT / 'jslib' / 'src' / 'desk' / 'kline-cells.ts').read_text(
        encoding='utf-8')
    assert 'export function klinePatchCells' in helper
    desk_app = legacy_app_source()
    assert "patch['bars'] = patch_bars" in desk_app


def test_ws_flush_single_binary_reuses_encoded_frame_across_clients(
        monkeypatch):
    from minibt.desk.ws import DeskSocketHub

    calls = _count_encoders(monkeypatch)
    hub = DeskSocketHub(_StubDesk(), batch_interval=0.01)
    first = _Client(1)
    second = _Client(2)
    hub._clients[1] = first
    hub._clients[2] = second
    hub.publish({'type': 'kline', 'symbol': 'A', 'cell': 0,
                 'replace': True, 'bars': _bars(200)})
    assert hub.flush() == 1
    assert calls == {'single': 1, 'batch': 0}
    assert len(first.binaries) == 1 and len(second.binaries) == 1
    assert first.binaries[0] == second.binaries[0]
    assert first.binaries[0].startswith(b'DSP1')
