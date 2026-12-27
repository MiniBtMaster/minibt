# -*- coding: utf-8 -*-
"""MT5 子进程 worker：把 `MetaTrader5` 的阻塞 C 扩展 IPC 关进独立进程 ✓

为什么单开进程（照 Talyx 的做法）：

* `MetaTrader5` 是 C 扩展，`initialize()` / `copy_rates_range()` 会**阻塞**，
  还可能卡好几秒 → 放 desk 主线程 / 行情线程会拖死界面 ✗
* 终端没开 / 断线时它抛的是普通 Exception，进程隔离后主程序不会被带崩 ✓

协议：**行分隔 JSON**（stdin 读请求，stdout 写回包）::

    → {"id": 1, "action": "info"}
    ← {"id": 1, "ok": true, "result": {"connected": true, "terminal": …}}
    → {"id": 2, "action": "rates", "symbol": "EURUSD",
       "timeframe": 1440, "start": 1704067200, "end": 1735689600}
    ← {"id": 2, "ok": true, "result": {"rows": [[ts, o, h, l, c, vol], …],
                                       "tz_offset": 2.0}}

动作：`info` / `symbols` / `rates` / `tick` / `shutdown`

★ `dispatch()` 接受一个「类 MetaTrader5 模块」对象 → **可以离线单测**（喂假模块）✓
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any

#: desk 周期（秒）→ MT5 的 timeframe（**就是分钟数**：M1=1、H1=60、D1=1440）✓
CYCLE_TO_TF: dict[int, int] = {
    60: 1, 300: 5, 900: 15, 1800: 30, 3600: 60, 14400: 240,
    86400: 1440, 604800: 10080, 2592000: 43200,
}


def timeframe_of(cycle: int) -> int:
    """desk 周期（秒）→ MT5 timeframe；不支持的 → 0（调用方报错）✓"""
    try:
        return int(CYCLE_TO_TF.get(int(cycle), 0))
    except (TypeError, ValueError):
        return 0


def _field(item, name: str, default=None):
    """从 numpy 结构化记录 / 对象里取字段（两种都认）✓"""
    try:
        value = item[name]
        return value
    except Exception:                                            # noqa: BLE001
        return getattr(item, name, default)


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _rows_from_rates(rates) -> list[list[float]]:
    """`copy_rates_range` 的 numpy 结构数组 → `[[ts, o, h, l, c, vol], …]` ✓"""
    out: list[list[float]] = []
    # ⚠ numpy 结构化数组不能用 `or []`（真值判断会抛 ValueError）✓
    items = rates if rates is not None else []
    for item in list(items):
        stamp = _num(_field(item, 'time'))
        o = _num(_field(item, 'open'))
        h = _num(_field(item, 'high'))
        l = _num(_field(item, 'low'))
        c = _num(_field(item, 'close'))
        if stamp is None or None in (o, h, l, c):
            continue
        volume = _num(_field(item, 'tick_volume'))
        if volume is None:
            volume = _num(_field(item, 'real_volume')) or 0.0
        out.append([int(stamp), o, h, l, c, float(volume)])
    return out


def server_tz_offset(api, symbol: str = '') -> float | None:
    """券商服务器时区相对 UTC 的小时数（靠 `symbol_info_tick().time` 猜）✓

    MT5 给的 tick / bar 时间是**券商服务器本地时间**（常见 UTC+2/+3，夏令时还会变）。
    拿「服务器时间 - 现在 UTC」四舍五入到 0.5 小时即得 ✓
    """
    try:
        tick = api.symbol_info_tick(symbol) if symbol else None
        stamp = int(getattr(tick, 'time', 0) or 0) if tick is not None else 0
        if not stamp:
            return None
        offset = (stamp - time.time()) / 3600.0
        return round(offset * 2) / 2.0
    except Exception:                                            # noqa: BLE001
        return None


def dispatch(action: str, params: dict[str, Any], api) -> dict[str, Any]:
    """处理一条请求（`api` = MetaTrader5 模块或测试假模块 ✓）"""
    name = str(action or '').strip().lower()
    if name == 'info':
        terminal = None
        try:
            info = api.terminal_info()
            terminal = {
                'company': str(getattr(info, 'company', '') or ''),
                'name': str(getattr(info, 'name', '') or ''),
                'path': str(getattr(info, 'path', '') or ''),
                'build': int(getattr(info, 'build', 0) or 0),
                'connected': bool(getattr(info, 'connected', False)),
            }
        except Exception as error:                               # noqa: BLE001
            return {'ok': True, 'result': {'connected': False,
                                           'terminal': terminal,
                                           'error': repr(error)}}
        account = None
        try:
            acc = api.account_info()
            account = {'login': int(getattr(acc, 'login', 0) or 0),
                       'server': str(getattr(acc, 'server', '') or ''),
                       'company': str(getattr(acc, 'company', '') or ''),
                       'currency': str(getattr(acc, 'currency', '') or ''),
                       'leverage': int(getattr(acc, 'leverage', 0) or 0)}
        except Exception:                                        # noqa: BLE001
            account = None
        return {'ok': True, 'result': {'connected': bool(
            (terminal or {}).get('connected')), 'terminal': terminal,
            'account': account}}
    if name == 'symbols':
        group = str(params.get('group') or '')
        out: list[dict[str, Any]] = []
        try:
            total = int(api.symbols_total() or 0)
            items = api.symbols_get(group) if group else api.symbols_get()
            if items is None:
                items = []
            for item in list(items)[:4000]:
                symbol = str(getattr(item, 'name', '') or '')
                if not symbol:
                    continue
                out.append({
                    'symbol': symbol,
                    'name': str(getattr(item, 'description', '') or symbol),
                    'path': str(getattr(item, 'path', '') or ''),
                    'digits': int(getattr(item, 'digits', 0) or 0),
                    'point': _num(getattr(item, 'point', None)) or 0.0,
                    'contract_size': _num(getattr(item, 'trade_contract_size',
                                                  None)) or 0.0,
                })
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': repr(error)}
        return {'ok': True, 'result': {'rows': out, 'total': len(out)}}
    if name == 'rates':
        symbol = str(params.get('symbol') or '')
        cycle = int(params.get('cycle') or 86400)
        tf = int(params.get('timeframe') or timeframe_of(cycle))
        if not symbol or not tf:
            return {'ok': False, 'error': f'参数不合法：{symbol!r} tf={tf}'}
        start = int(params.get('start') or 0)
        end = int(params.get('end') or 0)
        try:
            import datetime as _dt

            dt_from = _dt.datetime.fromtimestamp(start) if start else (
                _dt.datetime.now() - _dt.timedelta(days=365))
            dt_to = _dt.datetime.fromtimestamp(end) if end else (
                _dt.datetime.now() + _dt.timedelta(hours=6))
            rates = api.copy_rates_range(symbol, tf, dt_from, dt_to)
            rows = _rows_from_rates(rates)
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': repr(error)}
        return {'ok': True, 'result': {
            'rows': rows, 'count': len(rows),
            'tz_offset': server_tz_offset(api, symbol)}}
    if name == 'tick':
        symbol = str(params.get('symbol') or '')
        try:
            tick = api.symbol_info_tick(symbol) if symbol else None
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'error': repr(error)}
        if tick is None:
            return {'ok': True, 'result': {'symbol': symbol}}
        return {'ok': True, 'result': {
            'symbol': symbol,
            'time': int(getattr(tick, 'time', 0) or 0),
            'bid': _num(getattr(tick, 'bid', None)),
            'ask': _num(getattr(tick, 'ask', None)),
            'last': _num(getattr(tick, 'last', None)),
        }}
    if name == 'shutdown':
        return {'ok': True, 'result': {'bye': True}, 'stop': True}
    return {'ok': False, 'error': f'未知 action：{action}'}


def _load_api():
    """导入 MetaTrader5（没装 / 非 Windows → None）✓"""
    try:
        import MetaTrader5 as mt5  # type: ignore
        return mt5
    except Exception:                                            # noqa: BLE001
        return None


def main() -> int:
    api = _load_api()
    if api is None:
        print(json.dumps({'id': None, 'ok': False,
                          'error': 'MetaTrader5 未安装（pip install MetaTrader5）'},
                         ensure_ascii=False), flush=True)
        return 1
    try:
        # ★ 多终端 / 便携版：用 `MINIBT_DESK_MT5_PATH` 指定 terminal64.exe ✓
        import os as _os

        path = str(_os.environ.get('MINIBT_DESK_MT5_PATH') or '').strip()
        ok = api.initialize(path) if path else api.initialize()
        if not ok:
            print(json.dumps({'id': None, 'ok': False,
                              'error': f'initialize 失败：{api.last_error()}'
                                       + (f'（path={path}）' if path else '')},
                             ensure_ascii=False), flush=True)
            return 2
    except Exception as error:                                   # noqa: BLE001
        print(json.dumps({'id': None, 'ok': False,
                          'error': repr(error)}, ensure_ascii=False), flush=True)
        return 2
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except ValueError:
                print(json.dumps({'id': None, 'ok': False,
                                  'error': 'bad json'},
                                 ensure_ascii=False), flush=True)
                continue
            reply = dispatch(str(request.get('action') or ''),
                             request, api)
            reply['id'] = request.get('id')
            print(json.dumps(reply, ensure_ascii=False), flush=True)
            if reply.get('stop'):
                break
    finally:
        try:
            api.shutdown()
        except Exception:                                        # noqa: BLE001
            ...
    return 0


if __name__ == '__main__':                                       # pragma: no cover
    raise SystemExit(main())
