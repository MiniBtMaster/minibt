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
        # ★ 行有 datetime 但 close 还是 NaN（部分占位表会这样）不算有效 K 线：
        #   否则会被误判“新周期数据到了” → 清掉等待标记 → 不推 fallback →
        #   图表永久停在旧数据上不更新 ✗
        try:
            if hasattr(frame, 'columns') and 'close' in frame.columns:
                closes = np.asarray(frame['close'], dtype='float64')
                if closes.shape == values.shape:
                    valid &= np.isfinite(closes)
        except Exception:                                        # noqa: BLE001
            pass
        count = int(valid.sum())
        if not count:
            return (0, 0, 0)
        stamps = values[valid].astype('int64') // 1_000_000_000
        return (count, int(stamps[0]), int(stamps[-1]))
    except Exception:                                            # noqa: BLE001
        return (0, 0, 0)


#: 兼容旧名字（`app.py` / 测试里一直叫 `_kline_signature`）✓
_kline_signature = kline_signature


def frame_looks_incomplete(frame, count: int | None = None) -> bool:
    """天勤刚订阅 / 换合约首拍：定长占位表里只有尾部少量有效 K 线 ✓

    表现：`len(frame)` 已经是请求宽度（如 1000），但有效行只有 2~几根，
    其余都是 datetime=0 / OHLC=NaN。此时若当全量推给前端，图表会从正常
    历史瞬间缩成「只有 2 根 K 线」，等历史下载完才恢复（用户 2026-12-16
    实测多布局格 4 切换 I2701 闪烁）。这种情况先等下一拍，别推部分数据。
    """
    if frame is None or not hasattr(frame, 'columns'):
        return False
    try:
        total = len(frame)
    except Exception:                                            # noqa: BLE001
        return False
    if total < 20:
        return False
    try:
        if count is None:
            count, _first, _last = kline_signature(frame)
        else:
            count = int(count)
    except Exception:                                            # noqa: BLE001
        return False
    if count <= 0:
        return False
    missing = total - count
    return (missing >= total // 2
            and count < max(30, min(100, total // 10)))
