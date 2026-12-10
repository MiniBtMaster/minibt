"""K 线工具（从 `app.py` 拆出，app / commands_chart 共用）。"""
from __future__ import annotations


def kline_signature(frame) -> tuple:
    """``(有效根数, 首根时间秒, 末根时间秒)`` —— **占位行不算** ✓

    天勤的 ``get_kline_serial`` 在历史还没下载完时返回的是**定长占位表**
    （``datetime = 0``、OHLC 全 NaN，长度 = 请求宽度）。desk 为了不卡 UI
    用 ``_fast_call`` 不等初始化，所以首拍拿到的就是这个 →
    “根数变没变”只能数**真正有时间的行**，不能看 ``len(frame)``
    （否则永远不变 → 永不发全量补丁 → 图表只剩增量那 2 根 ✗）。
    """
    if frame is None or not hasattr(frame, 'columns'):
        return (0, 0, 0)
    try:
        column = frame['datetime']
    except Exception:                                            # noqa: BLE001
        return (0, 0, 0)
    try:
        import numpy as np
        values = np.asarray(column, dtype='float64')
    except Exception:                                            # noqa: BLE001
        return (0, 0, 0)
    try:
        valid = np.isfinite(values) & (values > 0)
        count = int(valid.sum())
        if not count:
            return (0, 0, 0)
        stamps = values[valid].astype('int64') // 1_000_000_000
        return (count, int(stamps[0]), int(stamps[-1]))
    except Exception:                                            # noqa: BLE001
        return (0, 0, 0)


#: 兼容旧名字（`app.py` / 测试里一直叫 `_kline_signature`）✓
_kline_signature = kline_signature
