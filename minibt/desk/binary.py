"""P0-2：desk WebSocket 通道的大数组二进制帧。

K 线（``bars``）/ 指标序列（``items[*].data``）/ 回放帧（``replay`` 的
``bars / cells / indicators``）以前都塞进 JSON 字符串，10k 根 K 线约
888 KB → 前端 ``JSON.parse`` + 对象分配要 20 ms 左右。这里把数值数组抽成
``Float64Array`` 连续块（蜡烛型指标的 ``[time, [o,h,l,c]]`` 走 ``candles``
五元组，不能按普通 ``pairs`` 编码成 ``[time, null]``）：

帧格式（小端）::

    4B  magic ``DSP1`` | 4B header_len | header JSON（补空格 8B 对齐）
    | blobs（Float64 连续数组）

header::

    {"type": "binary",
     "patch": {...},          # 原 patch，去掉被编码的 bars / data
     "blobs": [
        {"path": ["bars"], "shape": "records", "count": N,
         "fields": ["time","open","high","low","close","volume"]},
        {"path": ["items", 0, "data"], "shape": "pairs", "count": M}
     ]}

前端 ``transport.ts`` 解码后还原成原来的 patch，直接交给
``window.__desk.applyPatch(patch)``，所以页面逻辑完全不用改 ✓。
"""
from __future__ import annotations

import array
import json
import struct
import sys
from typing import Any, Optional

from . import protocol as _protocol

#: 单补丁帧魔数（4 字节 ASCII：D S P 1）
BINARY_MAGIC = b'DSP1'
#: 多补丁合帧魔数（D S P 2：同一 50ms 窗口内多条大数组补丁合为一帧）
BINARY_BATCH_MAGIC = b'DSP2'
#: 小于这个行数 / 点数就继续走 JSON（小包不值得二进制）
BINARY_MIN_BARS = 128
BINARY_MIN_POINTS = 128
_BAR_FIELDS = ('time', 'open', 'high', 'low', 'close', 'volume')


def _number(value) -> float:
    if value is None:
        return float('nan')
    try:
        return float(value)
    except (TypeError, ValueError):
        return float('nan')


def _collect_specs(value, path: tuple, specs: list,
                   min_bars: int, min_points: int) -> None:
    """找出 patch 里值得二进制的数值数组（bars / .data 对 / vpMatrix）✓"""
    if isinstance(value, dict):
        for key, item in value.items():
            if (key == 'bars' and isinstance(item, list)
                    and len(item) >= min_bars
                    and isinstance(item[0], dict)):
                specs.append((path + (key,), 'records', item))
                continue
            if (key == 'data' and isinstance(item, list)
                    and len(item) >= min_points
                    and isinstance(item[0], (list, tuple))):
                # ★ 蜡烛型指标 data 是 `[time, [open, high, low, close]]`；
                #   按 pairs 写会把第二列 list 当数字 → NaN/null（用户实测
                #   StyleZoo_Candle 全是 `--` 且图上一根蜡烛都没有 ✗）。
                nested = any(
                    isinstance(row, (list, tuple)) and len(row) > 1
                    and isinstance(row[1], (list, tuple))
                    for row in item[:8])
                specs.append((path + (key,),
                              'candles' if nested else 'pairs', item))
                continue
            if (key == 'vpMatrix' and isinstance(item, list) and item
                    and isinstance(item[0], (list, tuple))):
                cols = max((len(row) for row in item
                            if isinstance(row, (list, tuple))), default=0)
                if cols and len(item) * cols >= min_points:
                    specs.append((path + (key,), 'matrix', (item, cols)))
                continue
            if (key in ('vpLo', 'vpHi', 'vpTimes')
                    and isinstance(item, list)
                    and len(item) >= min_points
                    and isinstance(item[0], (int, float))
                    and not isinstance(item[0], bool)):
                specs.append((path + (key,), 'series', item))
                continue
            if isinstance(item, (dict, list)):
                _collect_specs(item, path + (key,), specs,
                               min_bars, min_points)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            if isinstance(item, (dict, list)):
                _collect_specs(item, path + (index,), specs,
                               min_bars, min_points)


def _clone_without(value, path: tuple, spec_paths: set, prefix_paths: set):
    """浅拷贝容器，跳过被二进制替换的字段（大数组不深拷贝 ✓）"""
    if path in spec_paths:
        return None
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            child = path + (key,)
            if child in spec_paths:
                continue
            if child in prefix_paths:
                out[key] = _clone_without(item, child, spec_paths,
                                          prefix_paths)
            else:
                out[key] = item
        return out
    if isinstance(value, list):
        out = []
        for index, item in enumerate(value):
            child = path + (index,)
            if child in spec_paths:
                out.append(None)
            elif child in prefix_paths:
                out.append(_clone_without(item, child, spec_paths,
                                          prefix_paths))
            else:
                out.append(item)
        return out
    return value


def _encode_patch_data(patch: dict[str, Any], *, min_bars: int,
                       min_points: int):
    """把一个 patch 里的大数组抽成 header 片段 + 连续 Float64 字节 ✓"""
    if not isinstance(patch, dict):
        return None
    specs: list = []
    _collect_specs(patch, (), specs, int(min_bars), int(min_points))
    if not specs:
        return None
    spec_paths = {item[0] for item in specs}
    prefix_paths: set = set()
    for path, _shape, _rows in specs:
        for length in range(1, len(path)):
            prefix_paths.add(path[:length])
    header_patch = _clone_without(patch, (), spec_paths, prefix_paths)
    blobs: list[dict[str, Any]] = []
    payload = bytearray()
    for path, shape, rows in specs:
        if shape == 'records':
            fields = list(_BAR_FIELDS)
            values: list[float] = []
            for row in rows:
                for field in fields:
                    values.append(_number(
                        row.get(field) if isinstance(row, dict) else None))
            blob = {'path': list(path), 'shape': 'records',
                    'count': len(rows), 'fields': fields}
        elif shape == 'matrix':
            matrix, cols = rows
            values = []
            for row in matrix:
                row = row if isinstance(row, (list, tuple)) else []
                for index in range(cols):
                    values.append(_number(row[index]
                                          if index < len(row) else None))
            blob = {'path': list(path), 'shape': 'matrix',
                    'count': len(matrix), 'cols': int(cols),
                    'fields': None}
        elif shape == 'series':
            values = [_number(value) for value in rows]
            blob = {'path': list(path), 'shape': 'series',
                    'count': len(rows), 'fields': None}
        elif shape == 'candles':
            values = []
            for row in rows:
                try:
                    first = row[0]
                    ohlc = row[1] if isinstance(row[1], (list, tuple)) else ()
                except Exception:                                # noqa: BLE001
                    first, ohlc = None, ()
                values.append(_number(first))
                for index in range(4):
                    values.append(_number(
                        ohlc[index] if index < len(ohlc) else None))
            blob = {'path': list(path), 'shape': 'candles',
                    'count': len(rows), 'fields': None}
        else:
            values = []
            for row in rows:
                try:
                    first, second = row[0], row[1]
                except Exception:                                # noqa: BLE001
                    first, second = None, None
                values.append(_number(first))
                values.append(_number(second))
            blob = {'path': list(path), 'shape': 'pairs',
                    'count': len(rows), 'fields': None}
        buf = array.array('d', values)
        if sys.byteorder != 'little':
            buf.byteswap()
        payload.extend(buf.tobytes())
        blobs.append(blob)
    return {'patch': header_patch, 'blobs': blobs}, bytes(payload)


def _pack_binary(magic: bytes, header: dict[str, Any],
                 payload: bytes) -> bytes:
    text = _protocol._dumps(header).encode('utf-8')  # noqa: SLF001
    pad = (-len(text)) % 8
    if pad:
        text += b' ' * pad
    return magic + struct.pack('<I', len(text)) + text + payload


def can_encode_binary_patch(patch: dict[str, Any], *,
                            min_bars: int = BINARY_MIN_BARS,
                            min_points: int = BINARY_MIN_POINTS) -> bool:
    """是否含需要二进制编码的大数组（只扫描结构，不生成字节）✓"""
    if not isinstance(patch, dict):
        return False
    specs: list = []
    _collect_specs(patch, (), specs, int(min_bars), int(min_points))
    return bool(specs)


def encode_binary_patch(patch: dict[str, Any], *,
                        min_bars: int = BINARY_MIN_BARS,
                        min_points: int = BINARY_MIN_POINTS,
                        source_ms: Optional[float] = None,  # noqa: UP045
                        ) -> Optional[bytes]:  # noqa: UP045
    """patch 中的大数组 → WebSocket 二进制帧；没有可编码的返回 None ✓"""
    parts = _encode_patch_data(patch, min_bars=min_bars,
                               min_points=min_points)
    if parts is None:
        return None
    item, payload = parts
    header = {'type': 'binary', 'patch': item['patch'],
              'blobs': item['blobs']}
    if source_ms is not None:
        try:
            header['t'] = float(source_ms)
        except (TypeError, ValueError):
            ...
    return _pack_binary(BINARY_MAGIC, header, payload)


def encode_binary_batch(patches, *,
                        min_bars: int = BINARY_MIN_BARS,
                        min_points: int = BINARY_MIN_POINTS,
                        source_ms: Optional[float] = None,  # noqa: UP045
                        ) -> Optional[bytes]:  # noqa: UP045
    """同一窗口内多条可二进制化的 patch → 一个 DSP2 合帧 ✓"""
    items: list[dict[str, Any]] = []
    payload = bytearray()
    for patch in patches or []:
        parts = _encode_patch_data(patch, min_bars=min_bars,
                                   min_points=min_points)
        if parts is None:
            continue
        item, data = parts
        items.append(item)
        payload.extend(data)
    if not items:
        return None
    header = {'type': 'binary_batch', 'patches': items}
    if source_ms is not None:
        try:
            header['t'] = float(source_ms)
        except (TypeError, ValueError):
            ...
    return _pack_binary(BINARY_BATCH_MAGIC, header, bytes(payload))


def _set_path(root: Any, path: list, value: Any) -> None:
    if not path:
        return
    current = root
    for key in path[:-1]:
        if isinstance(current, list):
            current = current[int(key)]
        else:
            current = current[key]
    last = path[-1]
    if isinstance(current, list):
        while len(current) <= int(last):
            current.append(None)
        current[int(last)] = value
    else:
        current[last] = value


def decode_binary_header(frame: bytes) -> Optional[dict[str, Any]]:  # noqa: UP045
    """只解析二进制帧头（含 source timestamp `t`）✓"""
    if not isinstance(frame, (bytes, bytearray)) or len(frame) < 8:
        return None
    if bytes(frame[:4]) not in (BINARY_MAGIC, BINARY_BATCH_MAGIC):
        return None
    header_len = int(struct.unpack_from('<I', frame, 4)[0])
    if 8 + header_len > len(frame):
        return None
    try:
        header = json.loads(bytes(frame[8:8 + header_len]).decode('utf-8'))
    except Exception:                                            # noqa: BLE001
        return None
    return header if isinstance(header, dict) else None


def _restore_blobs(patch: dict[str, Any], blobs, frame: bytes,
                   offset: int) -> int:
    """按 blob 描述从 offset 起还原数组，返回新的 offset ✓"""
    for blob in blobs or []:
        if not isinstance(blob, dict):
            continue
        count = int(blob.get('count') or 0)
        shape = str(blob.get('shape') or '')
        if shape == 'records':
            fields = list(blob.get('fields') or [])
            total = count * len(fields)
            raw = bytes(frame[offset:offset + total * 8])
            values = (list(struct.unpack('<%dd' % total, raw))
                      if total else [])
            offset += total * 8
            rows = []
            for index in range(count):
                base = index * len(fields)
                rows.append({field: values[base + col]
                             for col, field in enumerate(fields)})
            _set_path(patch, list(blob.get('path') or []), rows)
        elif shape == 'pairs':
            total = count * 2
            raw = bytes(frame[offset:offset + total * 8])
            values = (list(struct.unpack('<%dd' % total, raw))
                      if total else [])
            offset += total * 8
            rows = [[values[index * 2], values[index * 2 + 1]]
                    for index in range(count)]
            _set_path(patch, list(blob.get('path') or []), rows)
        elif shape == 'matrix':
            cols = max(0, int(blob.get('cols') or 0))
            total = count * cols
            raw = bytes(frame[offset:offset + total * 8])
            values = (list(struct.unpack('<%dd' % total, raw))
                      if total else [])
            offset += total * 8
            rows = [[values[index * cols + col] for col in range(cols)]
                    for index in range(count)]
            _set_path(patch, list(blob.get('path') or []), rows)
        elif shape == 'series':
            total = count
            raw = bytes(frame[offset:offset + total * 8])
            values = (list(struct.unpack('<%dd' % total, raw))
                      if total else [])
            offset += total * 8
            _set_path(patch, list(blob.get('path') or []), values)
        elif shape == 'candles':
            total = count * 5
            raw = bytes(frame[offset:offset + total * 8])
            values = (list(struct.unpack('<%dd' % total, raw))
                      if total else [])
            offset += total * 8
            rows = [[values[index * 5],
                     [values[index * 5 + 1], values[index * 5 + 2],
                      values[index * 5 + 3], values[index * 5 + 4]]]
                    for index in range(count)]
            _set_path(patch, list(blob.get('path') or []), rows)
    return offset


def decode_binary_patch(frame: bytes) -> Optional[dict[str, Any]]:  # noqa: UP045
    """二进制帧 → 原 patch（测试 / 诊断用；前端 JS 同款解码 ✓）

    DSP2 合帧返回其中的第一项（旧测试/诊断助手照常可用；要全部请用
    `decode_binary_batch`）。
    """
    header = decode_binary_header(frame)
    if header is None:
        return None
    patches = decode_binary_batch(frame)
    return patches[0] if patches else None


def decode_binary_batch(frame: bytes) -> list[dict[str, Any]]:
    """DSP1 / DSP2 二进制帧 → 原 patch 列表 ✓"""
    header = decode_binary_header(frame)
    if header is None:
        return []
    header_len = int(struct.unpack_from('<I', frame, 4)[0])
    offset = 8 + header_len
    if header.get('type') == 'binary_batch':
        items = header.get('patches')
        if not isinstance(items, list):
            return []
        out: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            patch = item.get('patch')
            if not isinstance(patch, dict):
                continue
            offset = _restore_blobs(patch, item.get('blobs'), frame, offset)
            out.append(patch)
        return out
    patch = header.get('patch')
    if not isinstance(patch, dict):
        return []
    _restore_blobs(patch, header.get('blobs'), frame, offset)
    return [patch]
