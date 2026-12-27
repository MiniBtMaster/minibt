# -*- coding: utf-8 -*-
"""indicators/core.py 纯辅助函数（P2-1 拆分；旧 core 仍 re-export）。"""
from __future__ import annotations

import pandas as pd

from ..other import time_to_datetime


def _fast_time_to_datetime(series):
    """向量化版的 `time_to_datetime`（天勤 kline 的 datetime 列）。

    `time_to_datetime` 是逐元素 Python 调用（`datetime.fromtimestamp`），每 tick
    对一列调用一次只有几百行但开销明显。这里对**数值型**（天勤纳秒/秒时间戳）
    用 `pd.to_datetime` 向量化，并补上本地时区偏移以对齐 `fromtimestamp`。
    非数值、或本地时区有夏令时（`time.daylight`，偏移因日期而异）时回退逐元素。
    """
    import time as _time
    is_numeric = False
    try:
        # ★ 已经是 datetime64 的列不要再走 `time_to_datetime`：
        #   `time_to_datetime(naive Timestamp)` 会把它当 UTC 再转本地时区，
        #   整体 +8 小时（中国时区）→ 策略指标线比 K 线晚 8 小时，图上
        #   多出一片空白时间缺口（用户 2026-12-26 实测：AroonStrategy
        #   的 4 条线全部比 test K 线晚 8h → K 线 / 成交量 / 指标断成两截 ✗）。
        #   naive datetime64 已经是图表用的本地时间口径，原样返回即可。
        if pd.api.types.is_datetime64_any_dtype(series):
            tz = getattr(getattr(series, 'dt', None), 'tz', None)
            if tz is None:
                return series
            try:
                from datetime import datetime as _dt
                local = _dt.now().astimezone().tzinfo
                return (series.dt.tz_convert(local).dt.tz_localize(None))
            except Exception:
                return series.dt.tz_localize(None)
        is_numeric = pd.api.types.is_numeric_dtype(series)
    except Exception:
        is_numeric = False
    if not is_numeric or _time.daylight:
        return series.apply(time_to_datetime)
    try:
        values = series.astype('int64')
        last = abs(int(values.iloc[-1])) if len(values) else 0
        unit = 'ns' if last >= 10 ** 17 else 's'
        converted = pd.to_datetime(values, unit=unit)
        offset = -_time.timezone            # 秒，东八区为 +28800
        if offset:
            converted = converted + pd.Timedelta(seconds=offset)
        return converted
    except Exception:
        return series.apply(time_to_datetime)

def _show_equity_chart(sbr):
    """用 matplotlib 绘制权益曲线（CLI 环境最可靠的图表方案）。"""
    import matplotlib
    try:
        matplotlib.use('TkAgg')
    except Exception:
        pass  # 如果 pyplot 已导入，use() 会报错，用已有 backend
    import matplotlib.pyplot as plt
    try:
        eq = sbr._equity_curve
        if eq is None or len(eq) == 0:
            print("[plot] 无权益曲线数据")
            return
        print("[plot] 正在显示权益曲线（关闭图表窗口继续运行）...")
        plt.figure(figsize=(12, 5))
        plt.plot(eq.index if hasattr(eq, 'index') else range(len(eq)),
                 eq.values if hasattr(eq, 'values') else eq,
                 color='#1f77b4', linewidth=1)
        plt.title(f'Equity Curve — {sbr.__class__.__name__}')
        plt.xlabel('Bar Index')
        plt.ylabel('Equity')
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        plt.show()  # blocking — 用户关闭窗口后继续运行
    except Exception as e:
        print(f"[plot] matplotlib 显示失败: {e}")

def _line_signal_style(line):
    """``Line`` 的信号样式实体（**父级优先**）。

    指标的列（``macd.macdx`` / ``ind.long_signal``）在构造时只建了**自己的**
    ``PlotInfo``，真正的 ``signalstyle`` 挂在**父级指标**上 —— 于是
    ``line.signal_color`` / ``set_label()` 读自身那份永远是空的（以前返回 ``{}``、
    ``set_label`` 还会抛 ``'Dict' object is not callable`` ✗）。

    这里统一取"父级那份"，没有再补一个默认样式，保证可读可写 ✓
    """
    parent = getattr(line, '_Line__source', None)
    signals = getattr(getattr(parent, '_plotinfo', None), 'signalstyle', None)
    style = None
    if signals is not None:
        try:
            style = signals[line.sname]
        except Exception:                                        # noqa: BLE001
            style = None
    if style is not None and hasattr(style, 'set_label'):
        return style
    try:
        from ..utils import default_signal_style
        style = default_signal_style(line.sname)
        if signals is not None:
            signals[line.sname] = style
    except Exception:                                            # noqa: BLE001
        return None
    return style

