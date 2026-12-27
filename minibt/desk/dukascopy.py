# -*- coding: utf-8 -*-
"""Dukascopy 历史数据（`.bi5` = LZMA 压缩的二进制逐笔 / K 线）✓

⚠ **本机实测（2026-12-25）：HTTPS 数据接口不可用** —— `datafeed.dukascopy.com`
返回 `503 No server is available to handle this request`、`freeserv` 返 403、
之后连续 TLS 握手超时（TCP 却是通的 219ms）。所以：

* 本模块**默认关闭**（`MINIBT_DESK_DUKA=1` 才启用，且建议配代理）；
* 它的价值在 **解析 / 拼装**：`.bi5` 解码 + 逐笔聚合成任意周期 K 线 —— 这些
  逻辑离线可单测（合成 bi5），等网络/代理条件好了直接可用 ✓

格式（官方 / 社区一致）：

* URL：`https://datafeed.dukascopy.com/datafeed/{INSTRUMENT}/{YYYY}/{MM0}/{DD}/{HH}h_ticks.bi5`
  **月份是 0-based**（`00` = 1 月）；小时 `00..23`；`INSTRUMENT` 如 `EURUSD`、`XAUUSD`
* 内容：LZMA（`.bi5`）解压后是 **20 字节 / 条**的记录：
  `>3i2f` = `(time_ms, ask, bid, ask_volume, bid_volume)`，
  `time_ms` 是**该小时起点之后的毫秒偏移**；价格是整数点（要除 `10**digits`）
* 买卖价都有 → 聚合成 K 线时用 **中间价 (ask+bid)/2** ✓
"""
from __future__ import annotations

import datetime as _dt
import lzma
import os
import struct
import time
import urllib.error
import urllib.request
from typing import Any, Iterable

#: 数据源主机
DATAFEED_URL = ('https://datafeed.dukascopy.com/datafeed/'
                '{instrument}/{year:04d}/{month0:02d}/{day:02d}/{hour:02d}h_ticks.bi5')

#: 每根 tick 的记录长度 / 结构（大端）✓
TICK_SIZE = 20
TICK_FMT = '>3i2f'

#: 品种 → 小数位（点）= 价格除数 ✓
INSTRUMENT_DIGITS: dict[str, int] = {
    'EURUSD': 5, 'GBPUSD': 5, 'AUDUSD': 5, 'NZDUSD': 5, 'USDCHF': 5,
    'USDCAD': 5, 'USDJPY': 3, 'EURJPY': 3, 'GBPJPY': 3, 'AUDJPY': 3,
    'EURGBP': 5, 'EURCHF': 5, 'USDCNH': 5, 'USDHKD': 5,
    'XAUUSD': 3, 'XAGUSD': 4, 'XPTUSD': 3, 'XPDUSD': 3,
}

#: 默认多久的抓取上限（小时）——别一次抓十年 ✗
MAX_HOURS = 24 * 21
#: 单次 HTTP 超时（秒）
REQUEST_TIMEOUT = 12.0


def _proxy_hint() -> str:
    """代理提示（和全球源用同一句话 ✓）"""
    try:
        from .global_market import proxy_hint
        return proxy_hint()
    except Exception:                                            # noqa: BLE001
        return '设 MINIBT_DESK_GLOBAL_PROXY / HTTPS_PROXY 再试'


def enabled() -> bool:
    """是否启用 Dukascopy（**默认关**：本机实测 503/403 ✗）✓"""
    return str(os.environ.get('MINIBT_DESK_DUKA') or '').strip().lower() in (
        '1', 'true', 'yes', 'on')


def hour_url(instrument: str, moment: _dt.datetime) -> str:
    """某小时的 tick 文件 URL（**月份 0-based** ✓）✓"""
    name = str(instrument or '').strip().upper()
    return DATAFEED_URL.format(
        instrument=name, year=moment.year, month0=moment.month - 1,
        day=moment.day, hour=moment.hour)


def digits_of(instrument: str) -> int:
    name = str(instrument or '').strip().upper()
    return int(INSTRUMENT_DIGITS.get(name, 5))


def decode_ticks(raw: bytes, *, digits: int = 5,
                 hour_start: float | None = None
                 ) -> list[tuple[float, float, float, float, float]]:
    """`.bi5` → `[(ts, ask, bid, ask_vol, bid_vol), …]`（已转成真实价格）✓

    `hour_start` 给了就加到 `time_ms` 上变成绝对秒；没给就只给相对秒（测试用）。
    空文件 / 解压失败 → 空列表（不抛）✓
    """
    if not raw:
        return []
    try:
        payload = lzma.decompress(raw)
    except lzma.LZMAError:
        try:
            payload = raw                       # 有些镜像直接给未压缩
        except Exception:                                        # noqa: BLE001
            return []
    if not payload:
        return []
    scale = float(10 ** int(digits or 0))
    base = float(hour_start or 0.0)
    out: list[tuple[float, float, float, float, float]] = []
    for offset in range(0, len(payload) - TICK_SIZE + 1, TICK_SIZE):
        try:
            ms, ask, bid, ask_vol, bid_vol = struct.unpack(
                TICK_FMT, payload[offset:offset + TICK_SIZE])
        except struct.error:
            break
        out.append((base + ms / 1000.0, ask / scale, bid / scale,
                    float(ask_vol), float(bid_vol)))
    return out


def bars_from_ticks(ticks: Iterable[tuple], cycle: int,
                    symbol: str = '') -> list[list[float]]:
    """逐笔 → K 线（中间价 (ask+bid)/2；成交量 = 两个量之和）✓

    返回 `[[ts, o, h, l, c, vol], …]`（ts 是桶起点，秒）。
    """
    step = max(1, int(cycle or 60))
    buckets: dict[int, list[float]] = {}
    for item in ticks or []:
        try:
            stamp = float(item[0])
            ask = float(item[1])
            bid = float(item[2])
            volume = float(item[3]) + float(item[4])
        except (IndexError, TypeError, ValueError):
            continue
        price = (ask + bid) / 2.0 if (ask and bid) else (ask or bid)
        if not price:
            continue
        slot = int(stamp // step) * step
        bucket = buckets.get(slot)
        if bucket is None:
            buckets[slot] = [price, price, price, price, volume]
        else:
            bucket[1] = max(bucket[1], price)
            bucket[2] = min(bucket[2], price)
            bucket[3] = price
            bucket[4] += volume
    return [[slot, value[0], value[1], value[2], value[3], value[4]]
            for slot, value in sorted(buckets.items())]


def _http_raw(url: str, timeout: float = REQUEST_TIMEOUT,
              proxy: str = '') -> bytes:
    """GET → bytes（带浏览器 UA + 代理；`503/403` 给出人话异常）✓"""
    from .global_market import USER_AGENT, proxy_of

    address = proxy or proxy_of()
    opener = (urllib.request.build_opener(
        urllib.request.ProxyHandler({'http': address, 'https': address}))
        if address else urllib.request.build_opener())
    request = urllib.request.Request(
        url, headers={'User-Agent': USER_AGENT, 'Referer':
                      'https://www.dukascopy.com/', 'Accept': '*/*'})
    try:
        with opener.open(request, timeout=float(timeout)) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        hint = _proxy_hint()
        if error.code == 503:
            raise RuntimeError(
                'Dukascopy 503（CDN 无后端 / 地区限制）→ 本机不可用；'
                + hint) from None
        if error.code == 403:
            raise RuntimeError('Dukascopy 403（拒绝访问）→ 换主机 · '
                               + hint) from None
        raise RuntimeError(f'Dukascopy HTTP {error.code}') from None
    except Exception as error:                                   # noqa: BLE001
        raise RuntimeError(f'Dukascopy 请求失败：{error!r}') from None


def fetch_hour(instrument: str, moment: _dt.datetime, *,
               digits: int | None = None,
               timeout: float = REQUEST_TIMEOUT) -> list[tuple]:
    """拉某小时的 tick 并解析；失败抛 `RuntimeError`（消息是人话）✓"""
    url = hour_url(instrument, moment)
    raw = _http_raw(url, timeout=timeout)
    start = moment.replace(tzinfo=None).timestamp()
    return decode_ticks(raw, digits=digits or digits_of(instrument),
                        hour_start=start)


def klines(instrument: str, cycle: int = 60, *, hours: int = 24,
           end: _dt.datetime | None = None, timeout: float = REQUEST_TIMEOUT
           ) -> list[list[float]]:
    """抓最近 `hours` 小时的 tick → 聚合成 `cycle` 周期 K 线 ✓

    ⚠ 逐小时请求，`hours` 上限 `MAX_HOURS`（21 天）；本机 503 → 抛 RuntimeError
    """
    count = max(1, min(int(hours or 24), MAX_HOURS))
    now_utc = _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)
    cursor = (end or now_utc).replace(minute=0, second=0, microsecond=0)
    ticks: list[tuple] = []
    errors: list[str] = []
    for _ in range(count):
        try:
            ticks.extend(fetch_hour(instrument, cursor, timeout=timeout))
        except RuntimeError as error:
            errors.append(str(error))
            break
        cursor -= _dt.timedelta(hours=1)
    if not ticks and errors:
        raise RuntimeError(errors[0])
    return bars_from_ticks(ticks, cycle, symbol=instrument)


def status() -> dict[str, Any]:
    """诊断：开没开 / 有哪些品种 / 本机上次的错误（不联网）✓"""
    return {
        'source': 'dukascopy',
        'enabled': enabled(),
        'instruments': sorted(INSTRUMENT_DIGITS),
        'max_hours': MAX_HOURS,
        'proxy': _proxy_hint(),
        'note': '本机实测 HTTPS 503/403/TLS 超时 → 需代理；默认关闭'
                '（MINIBT_DESK_DUKA=1 才启用）',
    }


def _main(argv: list[str] | None = None) -> int:
    """`python -m minibt.desk.dukascopy` —— 一键探活（走代理）✓

    用法::

        python -m minibt.desk.dukascopy            # 抓 1 小时 tick
        python -m minibt.desk.dukascopy --bars 6   # 抓 6 小时并聚合成 1m K 线
    """
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    hours = 1
    if '--bars' in args:
        try:
            hours = max(1, int(args[args.index('--bars') + 1]))
        except (IndexError, ValueError):
            hours = 1
    info = status()
    print(f"[dukascopy] enabled={info['enabled']} max_hours={info['max_hours']}")
    try:
        from .global_market import proxy_of
        print(f"[dukascopy] proxy={proxy_of() or '（未设置）'}")
    except Exception:                                            # noqa: BLE001
        ...
    moment = _dt.datetime.now(_dt.timezone.utc).replace(
        tzinfo=None, minute=0, second=0, microsecond=0) - _dt.timedelta(hours=2)
    print(f'[dukascopy] 试抓 {moment:%Y-%m-%d %H:%M} UTC 的 EURUSD tick …')
    try:
        ticks = fetch_hour('EURUSD', moment, timeout=15.0)
        print(f'[dukascopy] OK tick={len(ticks)}'
              + (f' 首笔 {ticks[0][:3]}' if ticks else '（该小时无数据）'))
        if hours > 1 or not ticks:
            bars = klines('EURUSD', 60, hours=hours, timeout=15.0)
            print(f'[dukascopy] 聚合 1m K 线 {len(bars)} 根'
                  + (f'；首根 {bars[0]}' if bars else ''))
        return 0 if ticks else 3
    except Exception as error:                                   # noqa: BLE001
        print(f'[dukascopy] [!] {error}')
        print('   → 本机实测常见原因：CDN 503 / 403 / TLS 超时；'
              '设 MINIBT_DESK_GLOBAL_PROXY 走代理再试')
        return 2


__all__ = ['enabled', 'hour_url', 'digits_of', 'decode_ticks',
           'bars_from_ticks', 'fetch_hour', 'klines', 'status',
           'INSTRUMENT_DIGITS', 'MAX_HOURS', 'TICK_SIZE']


if __name__ == '__main__':                                       # pragma: no cover
    raise SystemExit(_main())
