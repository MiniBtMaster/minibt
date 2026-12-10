"""行情录制：把 desk 收到的报价快照写成 CSV（可直接进本地图表 / 回放）。

设计取舍：

* 数据来源是 **desk 的报价缓存**（0.5s 级快照），不是逐笔 —— 对复盘 /
  回归测试 / 画图足够，而且不需要改每个行情源；
* 同一合约**默认 1 秒最多写一行**（`min_interval`），避免文件暴涨；
* 按天滚动文件：``<datas>/live_<name>_<YYYYmmdd>.csv``；
* 文件格式 = `datetime` + `ROW_FIELDS`（本地图表 / 数据平台直接能读 ✓）。
"""
from __future__ import annotations

import csv
import os
import re
import threading
import time
from typing import Any

from .symbols import ROW_FIELDS


def _safe_name(name: str) -> str:
    text = re.sub(r'[^\w\u4e00-\u9fff-]+', '_', str(name or 'live'))
    return text.strip('_') or 'live'


class MarketRecorder:
    """报价录制器（一个 desk 一个实例 ✓）"""

    #: 同一合约最小写入间隔（秒）
    MIN_INTERVAL = 1.0

    def __init__(self, folder: str = '', *, min_interval: float = 0.0):
        self.folder = str(folder or '')
        self.min_interval = (self.MIN_INTERVAL if not min_interval
                             else max(0.0, float(min_interval)))
        self._lock = threading.RLock()
        self._handle = None
        self._writer = None
        self._path = ''
        self._date = ''
        self._name = ''
        self._symbols: set[str] = set()
        self._last: dict[str, float] = {}
        self._rows = 0
        self._started = 0.0
        self._error = ''

    # ------------------------------------------------------------ 状态
    @property
    def running(self) -> bool:
        return self._handle is not None

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                'running': self.running,
                'name': self._name,
                'path': self._path,
                'rows': int(self._rows),
                'symbols': len(self._symbols),
                'since': self._started,
                'error': self._error,
            }

    @staticmethod
    def default_folder() -> str:
        try:
            from .datahub import datas_dir
            folder = datas_dir()
        except Exception:                                    # noqa: BLE001
            folder = os.path.join(os.path.expanduser('~'), '.minibt', 'datas')
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            ...
        return folder

    # ------------------------------------------------------------ 开始/停止
    def start(self, name: str = 'live', symbols=None,
              folder: str = '') -> dict[str, Any]:
        with self._lock:
            if self.running:
                self._close()
            self.folder = str(folder or self.folder
                              or self.default_folder())
            os.makedirs(self.folder, exist_ok=True)
            self._name = _safe_name(name)
            self._symbols = {str(item) for item in (symbols or [])
                             if str(item)}
            self._last.clear()
            self._rows = 0
            self._started = time.time()
            self._error = ''
            self._open_for(time.strftime('%Y-%m-%d'))
            return self.status()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._close()
            return self.status()

    def _close(self) -> None:
        handle = self._handle
        self._handle = None
        self._writer = None
        if handle is None:
            return
        try:
            handle.flush()
            handle.close()
        except Exception:                                    # noqa: BLE001
            ...

    def _path_for(self, day: str) -> str:
        return os.path.join(self.folder,
                            f'live_{self._name}_{day.replace("-", "")}.csv')

    def _open_for(self, day: str) -> None:
        path = self._path_for(day)
        new = not os.path.isfile(path) or os.path.getsize(path) == 0
        handle = open(path, 'a', newline='', encoding='utf-8')  # noqa: SIM115
        writer = csv.writer(handle)
        if new:
            writer.writerow(['datetime', *ROW_FIELDS])
            handle.flush()
        self._handle = handle
        self._writer = writer
        self._path = path
        self._date = day

    # ------------------------------------------------------------ 写入
    def capture(self, rows) -> int:
        """把一批报价行写进文件（返回实际写入行数 ✓）"""
        with self._lock:
            if not self.running:
                return 0
            day = time.strftime('%Y-%m-%d')
            if day != self._date:
                self._close()
                try:
                    self._open_for(day)
                except OSError as error:
                    self._error = repr(error)
                    return 0
            now = time.monotonic()
            written = 0
            for item in rows or []:
                symbol = str((item or {}).get('symbol') or '')
                if not symbol:
                    continue
                if self._symbols and symbol not in self._symbols:
                    continue
                last = item.get('last')
                if last is None:
                    continue
                previous = self._last.get(symbol)
                if (previous is not None
                        and now - previous < self.min_interval):
                    continue
                self._last[symbol] = now
                record = {
                    'datetime': time.strftime('%Y-%m-%d %H:%M:%S'),
                    **{field: item.get(field) for field in ROW_FIELDS},
                }
                try:
                    self._writer.writerow(
                        [record.get(field) for field in
                         ('datetime', *ROW_FIELDS)])
                except Exception as error:                    # noqa: BLE001
                    self._error = repr(error)
                    continue
                written += 1
                self._rows += 1
            try:
                self._handle.flush()
            except Exception:                                # noqa: BLE001
                ...
            return written
