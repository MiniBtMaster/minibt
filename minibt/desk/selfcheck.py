# -*- coding: utf-8 -*-
"""收尾自检：**全球行情源（Yahoo）+ 付费深度源 + 日历 / 币种** ✓

给两个地方用：

* `minibt desk --check`（CLI）：`cli.check()` 里多打几行，`--check --json` 多几个键；
* `desk_status`（MCP 工具）：`market_sources` 键 —— 模型一眼知道
  「代理通不通 / 哪些深度源配了 key / 日历与币种覆盖」。

设计原则：

* **默认不联网**（`probe=False`）：只读当前状态（`feed.status()` / 盘上缓存），
  主线程 / MCP 调用都不会卡；
* `probe=True` 才真探一次 Yahoo（`--check` 用，最多等 `timeout` 秒）；
* 不打印/不返回任何密钥（深度源只给 `configured` / `key_env` / `key_length`）。
"""
from __future__ import annotations

import os
import time
from typing import Any


# ------------------------------------------------------------------ 全球行情
def _klines_cache_info() -> dict[str, Any]:
    """K 线落盘缓存：目录 / 文件数 / 体积 ✓"""
    try:
        from .global_market import KLINES_DIR
    except Exception:                                            # noqa: BLE001
        return {'dir': '', 'files': 0, 'mb': 0.0}
    files = 0
    size = 0
    try:
        for name in os.listdir(KLINES_DIR):
            if not name.endswith('.pkl'):
                continue
            files += 1
            try:
                size += os.path.getsize(os.path.join(KLINES_DIR, name))
            except OSError:
                ...
    except OSError:
        ...
    return {'dir': KLINES_DIR, 'files': files,
            'mb': round(size / (1024 * 1024), 2)}


def probe_global(feed=None, timeout: float = 6.0) -> dict[str, Any]:
    """**真联网**探一次 Yahoo（日线 5 根）；`feed` 为空就临时建一个 ✓"""
    own = False
    if feed is None or not getattr(feed, 'available', lambda: False)():
        try:
            from .global_market import GlobalFeed
            feed = GlobalFeed()
            try:
                # ★ 探活别等太久：单次请求最多 4 秒 ✓
                feed.http_timeout = max(1.0, min(4.0, float(timeout)))
            except Exception:                                    # noqa: BLE001
                ...
            own = True
        except Exception as error:                               # noqa: BLE001
            return {'ok': False, 'ms': 0.0, 'rows': 0,
                    'error': f'建 GlobalFeed 失败：{error!r}'}
    # ★ 不管是不是自有 feed：探活期间把单次 HTTP 超时压到 ≤3 秒（用完恢复）
    previous_timeout = None
    try:
        previous_timeout = float(getattr(feed, 'http_timeout', 0) or 0)
        feed.http_timeout = max(1.0, min(3.0, float(timeout)))
    except Exception:                                            # noqa: BLE001
        previous_timeout = None
    started = time.perf_counter()
    frame = None
    error = ''
    try:
        frame = feed.ensure_klines('GLOBAL.SPX', 86400, 5,
                                   timeout=max(1.0, min(float(timeout), 5.0)))
    except Exception as exc:                                     # noqa: BLE001
        error = repr(exc)
    finally:
        if previous_timeout:
            try:
                feed.http_timeout = previous_timeout
            except Exception:                                    # noqa: BLE001
                ...
    elapsed = (time.perf_counter() - started) * 1000.0
    rows = 0 if frame is None else int(len(frame))
    out: dict[str, Any] = {'ok': rows > 0, 'ms': round(elapsed, 1),
                           'rows': rows}
    if not out['ok']:
        detail = error
        try:
            status = feed.status() or {}
            detail = detail or str(status.get('error') or '')
        except Exception:                                        # noqa: BLE001
            ...
        out['error'] = detail or 'Yahoo 没有返回数据（代理 / 网络？）'
    # ★ 自有 feed：把单次 HTTP 超时压到 `timeout` 内（否则 8s + 8s = 16s ✗）
    if own:
        try:
            feed.http_timeout = max(1.0, min(4.0, float(timeout)))
        except Exception:                                        # noqa: BLE001
            ...
    if own:
        try:
            feed.close()
        except Exception:                                        # noqa: BLE001
            ...
    return out


def global_summary(desk=None, *, probe: bool = False,
                   timeout: float = 6.0) -> dict[str, Any]:
    """全球行情（Yahoo）现状：可用 / 代理 / 延迟 / 缓存 / 拉黑 / 拆股 ✓"""
    try:
        from . import global_market as gm
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 global_market 失败：{error!r}'}
    feed = getattr(desk, 'globals', None) if desk is not None else None
    out: dict[str, Any] = {
        'source': 'yahoo',
        'live': gm.LIVE_STATE,
        'publish_delay': gm.PUBLISH_DELAY,
        'delayed': gm.LIVE_STATE != 'realtime',
        'instruments': len(gm.INSTRUMENTS),
        'panel': sum(len(items) for _name, items in gm.GLOBAL_GROUPS),
        'proxy': gm.proxy_of(),
        'un_adjust': gm.unadjust_enabled(),
        'klines_cache': _klines_cache_info(),
        'available': False,
        'offline': True,
    }
    if feed is not None:
        try:
            out['available'] = bool(feed.available())
            out['offline'] = bool(getattr(feed, '_offline', False))
            status = dict(feed.status() or {})
            out['ok'] = bool(status.get('ok'))
            out['error'] = str(status.get('error') or '')
            out['updated'] = float(status.get('updated') or 0.0)
            out['bad'] = int(status.get('bad') or 0)
            out['rounds'] = int(status.get('rounds') or 0)
            out['splits'] = status.get('splits') or {}
            gate = status.get('gate') or {}
            out['cooling_down'] = bool(gate.get('cooling_down'))
        except Exception as error:                               # noqa: BLE001
            out['error'] = f'读 feed.status() 失败：{error!r}'
    if probe:
        out['probe'] = probe_global(feed, timeout=timeout)
    return out


def fx_summary(desk=None) -> dict[str, Any]:
    """实时外汇 / 贵金属（Swissquote BBO）现状 ✓"""
    try:
        from . import fx_feed as fx
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 fx_feed 失败：{error!r}'}
    feed = getattr(desk, 'fx', None) if desk is not None else None
    out: dict[str, Any] = {
        'source': 'swissquote',
        'live': 'realtime',
        'delayed': False,
        'instruments': len(fx.INSTRUMENTS),
        'panel': sum(len(items) for _name, items in fx.FX_GROUPS),
        'available': False,
        'offline': True,
    }
    if feed is not None:
        try:
            out['available'] = bool(feed.available())
            out['offline'] = bool(getattr(feed, '_offline', False))
            status = dict(feed.status() or {})
            out['ok'] = bool(status.get('ok'))
            out['error'] = str(status.get('error') or '')
            out['updated'] = float(status.get('updated') or 0.0)
            out['fails'] = int(status.get('fails') or 0)
        except Exception as error:                               # noqa: BLE001
            out['error'] = f'读 fx.status() 失败：{error!r}'
    return out


def dukascopy_summary() -> dict[str, Any]:
    """Dukascopy 历史源（**默认关**；本机实测 503/403）✓"""
    try:
        from . import dukascopy as duka
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 dukascopy 失败：{error!r}'}
    info = dict(duka.status())
    info['ok'] = True
    return info


def net_summary(desk=None) -> dict[str, Any]:
    """外盘网络 / 代理一览：代理生效没 + 各只读源的可用性 ✓

    用户 2026-12-25：外盘源（Yahoo / Swissquote / Dukascopy / MT5 / IB）都是
    「要么本机网关、要么得走代理」→ 自检里给一张统一的表，别再各处猜 ✓
    """
    from . import global_market as gm
    rows: dict[str, Any] = {'proxy': gm.proxy_of(),
                            'proxy_hint': gm.proxy_hint(),
                            'sources': {}}
    try:
        from . import dukascopy
        rows['sources']['dukascopy'] = dukascopy.status()
    except Exception as error:                                   # noqa: BLE001
        rows['sources']['dukascopy'] = {'ok': False, 'error': repr(error)}
    for kind, attr in (('global', 'globals'), ('fx', 'fx'),
                       ('mt5', 'mt5'), ('ib', 'ib')):
        feed = getattr(desk, attr, None) if desk is not None else None
        if feed is None:
            rows['sources'][kind] = {'available': False,
                                     'note': '未启用'}
            continue
        try:
            state = dict(feed.status() or {})
        except Exception as error:                               # noqa: BLE001
            state = {'error': repr(error)}
        state['available'] = bool(feed.available())
        rows['sources'][kind] = state
    return rows


def ib_summary(desk=None) -> dict[str, Any]:
    """IB（本机 Gateway / TWS）现状：连没连 / 端口 / 账号 ✓"""
    try:
        from . import ib_feed
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 ib_feed 失败：{error!r}'}
    feed = getattr(desk, 'ib', None) if desk is not None else None
    if feed is None:
        return {'ok': True, 'source': 'ib', 'connected': False,
                'error': 'IB 未启用（本机没有 IB Gateway / TWS）'}
    try:
        state = feed.status()
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'读 ib.status() 失败：{error!r}'}
    return {'ok': True, 'source': 'ib',
            'connected': bool(state.get('connected')),
            'error': str(state.get('error') or ''),
            'host': getattr(getattr(feed, 'client', None), 'host', ''),
            'port': getattr(getattr(feed, 'client', None), 'port', 0),
            'codes': sorted(ib_feed.__all__) if hasattr(ib_feed, '__all__')
            else []}


def mt5_summary(desk=None) -> dict[str, Any]:
    """MT5（本机 MetaTrader 5 终端）现状：连没连 / 多少品种 / 服务器时区 ✓"""
    try:
        from . import mt5_feed
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 mt5_feed 失败：{error!r}'}
    feed = getattr(desk, 'mt5', None) if desk is not None else None
    out: dict[str, Any] = {
        'source': 'mt5',
        'live': 'realtime',
        'delayed': False,
        'available': False,
        'connected': False,
        'offline': True,
        'catalog': 0,
    }
    if feed is not None:
        try:
            out['available'] = bool(feed.available())
            out['offline'] = bool(getattr(feed, '_offline', False))
            status = dict(feed.status() or {})
            out['connected'] = bool(status.get('connected'))
            out['catalog'] = int(status.get('catalog') or 0)
            out['ok'] = bool(status.get('ok'))
            out['error'] = str(status.get('error') or '')
            out['tz_offset'] = status.get('tz_offset')
            terminal = status.get('terminal') or {}
            account = status.get('account') or {}
            if terminal:
                out['terminal'] = {
                    'company': str(terminal.get('company') or ''),
                    'connected': bool(terminal.get('connected')),
                }
            if account:
                out['account'] = {
                    'login': account.get('login'),
                    'server': str(account.get('server') or ''),
                }
        except Exception as error:                               # noqa: BLE001
            out['error'] = f'读 mt5.status() 失败：{error!r}'
    else:
        out['error'] = '未安装 / 未启用'
    return out


# ------------------------------------------------------------------ 深度源
def deep_summary() -> dict[str, Any]:
    """付费 / 需密钥深度源：哪几家配了 key（**不回显密钥** ✓）"""
    try:
        from . import deep_sources as deep
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 deep_sources 失败：{error!r}',
                'items': [], 'configured': 0, 'total': 0}
    rows = deep.status()
    configured = [row['id'] for row in rows if row.get('configured')]
    return {
        'ok': True,
        'total': len(rows),
        'configured': len(configured),
        'configured_ids': configured,
        'items': [
            {'id': row['id'], 'configured': row['configured'],
             'key_env': row.get('key_env', ''),
             'env': row.get('env', []),
             'env_secret': row.get('env_secret', []),
             'billing': row.get('billing', 'paid'),
             'note': row.get('note', '')}
            for row in rows
        ],
    }


# ------------------------------------------------------------------ 日历/币种
def calendar_summary() -> dict[str, Any]:
    """交易日历覆盖：哪些市场、各多少天 ✓"""
    try:
        from . import market_calendar as cal
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 market_calendar 失败：{error!r}'}
    markets = list(getattr(cal, '_MARKETS', ()) or ())
    return {
        'ok': True,
        'markets': markets,
        'holidays': {key: len(cal.holiday_dates(key)) for key in markets},
        'half_days': {key: len(cal.half_day_dates(key)) for key in markets},
    }


def currency_summary() -> dict[str, Any]:
    """币种 / 汇率缓存现状（**只读缓存，不联网** ✓）"""
    try:
        from . import currency as cur
    except Exception as error:                                   # noqa: BLE001
        return {'ok': False, 'error': f'导入 currency 失败：{error!r}'}
    rates = cur.fx_rates()                       # 内存 / 磁盘，不联网
    return {
        'ok': True,
        'currencies': len(cur.DEFAULT_CURRENCIES),
        'codes': sorted(cur.DEFAULT_CURRENCIES),
        'fx_pairs': len(cur.FX_USD_PAIRS),
        'fx_cached': len(rates),
        'fx_has': bool(rates),
    }


# ------------------------------------------------------------------ 汇总
def run(desk=None, *, probe: bool = False,
        timeout: float = 6.0) -> dict[str, Any]:
    """一次性收齐四块自检结果（默认不联网）✓"""
    return {
        'global': global_summary(desk, probe=probe, timeout=timeout),
        'fx': fx_summary(desk),
        'mt5': mt5_summary(desk),
        'ib': ib_summary(desk),
        'net': net_summary(desk),
        'dukascopy': dukascopy_summary(),
        'deep_sources': deep_summary(),
        'calendar': calendar_summary(),
        'currency': currency_summary(),
    }


def text(report: dict[str, Any]) -> list[str]:
    """给 CLI 打印的几行（中文，短句 ✓）"""
    lines: list[str] = []
    glob = report.get('global') or {}
    proxy = glob.get('proxy') or '（未设置）'
    lines.append(
        f"[全球] Yahoo {glob.get('instruments', 0)} 品种"
        f"（首页面板 {glob.get('panel', 0)}）· 延迟 {glob.get('publish_delay', '?')}"
        f" · 代理 {proxy}")
    probe = glob.get('probe')
    if isinstance(probe, dict):
        if probe.get('ok'):
            lines.append(f"  探活：OK {probe.get('ms')}ms（{probe.get('rows')} 根日线）")
        else:
            lines.append(f"  探活：[!] {probe.get('error')}")
    elif glob.get('available'):
        updated = float(glob.get('updated') or 0.0)
        stamp = time.strftime('%H:%M:%S', time.localtime(updated)) if updated else '--'
        if glob.get('ok'):
            state_text = 'ok'
        elif str(glob.get('error') or ''):
            state_text = '[!] ' + str(glob.get('error'))
        else:
            state_text = '等待首轮数据'      # 刚启动 / 还没抓过 ✓
        lines.append(
            f"  状态：{state_text}"
            f" · 上次更新 {stamp} · 拉黑 {glob.get('bad', 0)}"
            + (' · 冷却中' if glob.get('cooling_down') else ''))
    else:
        lines.append('  状态：未启用（离线 / 已关闭）')
    cache = glob.get('klines_cache') or {}
    lines.append(f"  K 线缓存：{cache.get('files', 0)} 个文件 / {cache.get('mb', 0)} MB"
                 f"（{cache.get('dir', '')}）")

    fx_info = report.get('fx') or {}
    if fx_info and fx_info.get('instruments'):
        state = 'ok' if fx_info.get('ok') else (
            ('[!] ' + str(fx_info.get('error') or '')) if fx_info.get('error')
            else ('未启用（离线 / 已关闭）' if not fx_info.get('available')
                  else '等待首轮数据'))
        lines.append(
            f"[外汇] Swissquote 实时 BBO {fx_info.get('instruments', 0)} 品种"
            f"（面板 {fx_info.get('panel', 0)}）· 实时 · {state}")

    mt5 = report.get('mt5') or {}
    if mt5:
        if mt5.get('connected'):
            lines.append(
                f"[MT5] 已连接 · 品种 {mt5.get('catalog', 0)} 个"
                f" · 服务器时区 {mt5.get('tz_offset')}h")
        else:
            detail = str(mt5.get('error') or '').strip()
            lines.append(
                "[MT5] 未连接"
                + (f"：[!] {detail}" if detail else '')
                + '（装好 MetaTrader 5 终端并登录后自动可用；'
                  '可选，不影响其它行情）')

    duka = report.get('dukascopy') or {}
    if duka.get('ok'):
        lines.append(
            '[ Dukascopy ] ' + ('已启用（MINIBT_DESK_DUKA=1）'
                                if duka.get('enabled')
                                else '未启用（本机实测 503/403；'
                                     '配代理后可开 MINIBT_DESK_DUKA=1）'))

    deep = report.get('deep_sources') or {}
    if deep.get('ok'):
        rows = deep.get('items') or []
        ready = [row['id'] for row in rows if row.get('configured')]
        pending = [row['id'] for row in rows if not row.get('configured')]
        lines.append(f"[深度源] {deep.get('configured', 0)}/{deep.get('total', 0)} 已配 key"
                     + (f"：{', '.join(ready)}" if ready else ''))
        if pending:
            lines.append('  未配置：' + ', '.join(pending)
                         + '（设对应环境变量即可，见 13.40 文档 §9）')

    cal = report.get('calendar') or {}
    if cal.get('ok'):
        markets = cal.get('markets') or []
        total = sum((cal.get('holidays') or {}).values())
        lines.append(f"[日历] {len(markets)} 个市场（{'/'.join(markets)}）"
                     f"节假日 {total} 天")

    cur = report.get('currency') or {}
    if cur.get('ok'):
        lines.append(f"[币种] {cur.get('currencies', 0)} 个 · 汇率缓存 "
                     f"{cur.get('fx_cached', 0)} 条"
                     + ('' if cur.get('fx_has') else
                        '（还没刷新：currency.refresh_fx_rates()）'))
    return lines


__all__ = ['global_summary', 'probe_global', 'fx_summary', 'mt5_summary',
           'net_summary',
           'dukascopy_summary',
           'deep_summary',
           'calendar_summary', 'currency_summary', 'run', 'text']
