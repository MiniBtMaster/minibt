"""行情报价页「图表」视图：可见卡片迷你图数据通道 ✓

* 只服务当前视口内卡片（由前端虚拟滚动上报 keys），不预加载全市场；
* 单独一条 ``quote_chart`` 补丁通道，避免和图表页的 ``kline`` 补丁互相干扰；
* 指标全部走 ``pandas_ta``（pta）：SMA/EMA/MACD/RSI/EBSW，后端算完随 K 线下发；
* 后台线程拉取 + 短超时缓存源补水；同配置下只推尾部变化，换周期/长度/指标才全量；
* 更新率 0=手动 / 10=每10秒 / 60=每1分钟，隐藏页面 / 切走视图停止轮询。
"""
from __future__ import annotations

import math
import threading
import time
from typing import Any

from . import protocol as _protocol
from .feeds import pick_feed

#: 与图表底栏 9 个周期按钮一致（秒）✓
QUOTE_CHART_CYCLES: tuple[int, ...] = (
    60, 180, 300, 900, 1800, 3600, 7200, 14400, 86400)

#: 数据长度：100~1000，间隔 100（根）✓
QUOTE_CHART_LENGTHS: tuple[int, ...] = tuple(range(100, 1001, 100))

#: 均线叠加指标（主图）✓
OVERLAY_INDICATORS: tuple[str, ...] = (
    'sma20', 'sma60', 'sma120', 'ema20', 'ema60', 'ema120')

#: 副图指标（每个一个独立小窗格）✓
OSC_INDICATORS: tuple[str, ...] = ('macd', 'rsi', 'ebsw')

#: 需要 pandas_ta 计算的指标 key ✓
PTA_INDICATORS: tuple[str, ...] = OVERLAY_INDICATORS + OSC_INDICATORS

#: 前端只渲染、不需要后端计算的指标 ✓
RENDER_ONLY_INDICATORS: tuple[str, ...] = ('volume',)

#: 重试间隔 / 无数据宽限（天勤首帧占位表要等几秒）✓
RETRY_SECONDS = 1.0
EMPTY_GRACE_SECONDS = 12.0
ERROR_RETRY_SECONDS = 5.0


def normalize_config(payload: dict[str, Any] | None) -> dict[str, Any]:
    """把前端传来的配置夹紧到合法值 ✓"""
    raw = dict(payload or {})
    try:
        cycle = int(raw.get('cycle', 60) or 60)
    except (TypeError, ValueError):
        cycle = 60
    if cycle not in QUOTE_CHART_CYCLES:
        cycle = 60
    try:
        length = int(raw.get('length', 200) or 200)
    except (TypeError, ValueError):
        length = 200
    length = max(100, min(1000, int(round(length / 100.0) * 100)))
    try:
        update_rate = int(raw.get('update_rate', 0) or 0)
    except (TypeError, ValueError):
        update_rate = 0
    if update_rate not in (0, 10, 60):
        update_rate = 0
    indicators = raw.get('indicators')
    if isinstance(indicators, (list, tuple, set)):
        seen: set[str] = set()
        keys: list[str] = []
        for item in indicators:
            key = str(item or '').strip().lower()
            if key in PTA_INDICATORS and key not in seen:
                seen.add(key)
                keys.append(key)
    else:
        keys = []
    return {
        'cycle': int(cycle),
        'length': int(length),
        'update_rate': int(update_rate),
        'indicators': keys,
    }


def _clean_values(series, expected: int) -> list[float | None]:
    """pandas Series → JSON 安全数组（NaN/inf→None，保留 6 位）✓"""
    values: list[float | None] = []
    try:
        raw = list(series)
    except Exception:                                            # noqa: BLE001
        raw = []
    for item in raw:
        try:
            number = float(item)
        except (TypeError, ValueError):
            values.append(None)
            continue
        values.append(round(number, 6) if math.isfinite(number) else None)
    if len(values) < expected:
        values.extend([None] * (expected - len(values)))
    elif len(values) > expected:
        values = values[-expected:]
    return values


def quote_chart_indicators(frame, indicators) -> dict[str, Any]:
    """用 pandas_ta（pta）计算报价卡需要的指标 ✓

    返回数组长度与 frame 行数对齐（NaN → None）；MACD 返回
    ``{'macd': [], 'signal': [], 'hist': []}``。未选 / 未知 key 不计算。
    """
    keys = [str(key or '').strip().lower() for key in (indicators or [])]
    keys = [key for key in keys if key in PTA_INDICATORS]
    if not keys or frame is None:
        return {}
    try:
        if len(frame) == 0 or not hasattr(frame, 'columns'):
            return {}
    except Exception:                                            # noqa: BLE001
        return {}
    try:
        import pandas as pd
        import pandas_ta as pta
    except Exception:                                            # noqa: BLE001
        return {}
    try:
        clean = _protocol.drop_placeholder_bars(frame)
    except Exception:                                            # noqa: BLE001
        clean = frame
    if clean is None or not hasattr(clean, 'columns') or len(clean) == 0:
        return {}
    try:
        clean = clean.reset_index(drop=True)
        count = len(clean)
        close = pd.to_numeric(clean.get('close'), errors='coerce')
    except Exception:                                            # noqa: BLE001
        return {}
    out: dict[str, Any] = {}
    for key in keys:
        try:
            if key.startswith('sma') and key[3:].isdigit():
                result = pta.sma(close, length=int(key[3:]))
                out[key] = _clean_values(result, count)
            elif key.startswith('ema') and key[3:].isdigit():
                result = pta.ema(close, length=int(key[3:]))
                out[key] = _clean_values(result, count)
            elif key == 'rsi':
                result = pta.rsi(close, length=14)
                out[key] = _clean_values(result, count)
            elif key == 'ebsw':
                result = pta.ebsw(close, length=40, bars=10)
                out[key] = _clean_values(result, count)
            elif key == 'macd':
                result = pta.macd(close, fast=12, slow=26, signal=9)
                if result is None or len(result.columns) < 3:
                    out[key] = {
                        'macd': [None] * count, 'signal': [None] * count,
                        'hist': [None] * count,
                    }
                    continue
                cols = list(result.columns)
                macd_col = next((c for c in cols if str(c).startswith('MACD_')),
                                cols[0])
                hist_col = next((c for c in cols if str(c).startswith('MACDh_')),
                                cols[1])
                signal_col = next((c for c in cols if str(c).startswith('MACDs_')),
                                  cols[2])
                out[key] = {
                    'macd': _clean_values(result[macd_col], count),
                    'signal': _clean_values(result[signal_col], count),
                    'hist': _clean_values(result[hist_col], count),
                }
        except Exception:                                        # noqa: BLE001
            if key == 'macd':
                out[key] = {
                    'macd': [None] * count, 'signal': [None] * count,
                    'hist': [None] * count,
                }
            else:
                out[key] = [None] * count
    return out


def _tail_indicators(indicators: dict[str, Any], count: int) -> dict[str, Any]:
    """只保留最后 count 个点（尾部更新用）✓"""
    out: dict[str, Any] = {}
    for key, value in (indicators or {}).items():
        if isinstance(value, dict):
            out[key] = {
                name: (list(series or [])[-count:]
                       if isinstance(series, (list, tuple)) else series)
                for name, series in value.items()
            }
        elif isinstance(value, (list, tuple)):
            out[key] = list(value)[-count:]
    return out


def _quote_chart_patch(symbol: str, cycle: int, length: int, bars,
                       indicators: dict[str, Any], *, replace: bool,
                       indicator_tail: int = 0, decimals: int | None = None,
                       error: str = '') -> dict[str, Any]:
    """一条 ``quote_chart`` 补丁（只带当前合约，前端按 symbol 更新卡片）✓"""
    patch: dict[str, Any] = {
        'type': 'quote_chart',
        'symbol': str(symbol or ''),
        'cycle': int(cycle),
        'length': int(length),
        'replace': bool(replace),
        'bars': list(bars or []),
        'indicators': indicators or {},
        'indicator_tail': int(indicator_tail or 0),
        'updated_at': time.time(),
    }
    if decimals is not None:
        patch['decimals'] = int(decimals)
    if error:
        patch['error'] = str(error)
    return patch


class QuoteChartHub:
    """报价卡迷你图后台拉取器（按可见 keys / 配置 / 更新率工作）✓"""

    def __init__(self, desk: Any) -> None:
        self.desk = desk
        self.cond = threading.Condition(threading.RLock())
        self.thread: threading.Thread | None = None
        self.stop = False
        self.active = False
        self.keys: list[str] = []
        self.cycle = 60
        self.length = 200
        self.update_rate = 0
        self.indicators: list[str] = []
        self.generation = 0
        self.last_run_at = 0.0
        self.force_push = False
        self.last_keys: set[str] = set()
        self.cache: dict[str, dict[str, Any]] = {}

    # ---------------------------------------------------------------- commands
    def update(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        p = dict(payload or {})
        started = False
        with self.cond:
            old_keys = set(self.keys)
            if 'active' in p:
                self.active = bool(p.get('active'))
            if 'keys' in p and isinstance(p.get('keys'), (list, tuple)):
                seen: set[str] = set()
                keys: list[str] = []
                for item in p.get('keys') or []:
                    key = str(item or '').strip()
                    if key and key not in seen:
                        seen.add(key)
                        keys.append(key)
                    if len(keys) >= 64:
                        break
                self.keys = keys
                self.last_keys &= seen
            cfg = normalize_config({
                'cycle': p.get('cycle', self.cycle),
                'length': p.get('length', self.length),
                'update_rate': p.get('update_rate', self.update_rate),
                'indicators': p.get('indicators', self.indicators),
            })
            self.cycle = int(cfg['cycle'])
            self.length = int(cfg['length'])
            self.update_rate = int(cfg['update_rate'])
            self.indicators = list(cfg['indicators'])
            action = str(p.get('action') or '').strip().lower()
            if action == 'refresh' or p.get('refresh'):
                self.force_push = True
                self.last_run_at = 0.0
            self.generation += 1
            self.cond.notify_all()
            if (self.active and self.keys and self.thread is None):
                self.thread = threading.Thread(
                    target=self._loop, daemon=True,
                    name='desk-quote-chart')
                started = True
        if started and self.thread is not None:
            self.thread.start()
        return self.state()

    def stop_worker(self) -> None:
        with self.cond:
            self.stop = True
            self.cond.notify_all()

    def state(self) -> dict[str, Any]:
        with self.cond:
            return {
                'active': self.active,
                'keys': list(self.keys),
                'cycle': self.cycle,
                'length': self.length,
                'update_rate': self.update_rate,
                'indicators': list(self.indicators),
            }

    # ------------------------------------------------------------------ worker
    def _cfg_key(self) -> tuple:
        return (int(self.cycle), int(self.length), tuple(self.indicators))

    @staticmethod
    def _bar_sig(bar: dict[str, Any] | None) -> tuple | None:
        if not bar:
            return None
        try:
            return (
                int(bar.get('time') or 0),
                round(float(bar.get('open') or 0), 6),
                round(float(bar.get('high') or 0), 6),
                round(float(bar.get('low') or 0), 6),
                round(float(bar.get('close') or 0), 6),
                round(float(bar.get('volume') or 0), 6),
            )
        except (TypeError, ValueError):
            return None

    def _pending_keys(self, keys: list[str], cfg_key: tuple,
                      force_push: bool) -> list[str]:
        now = time.monotonic()
        periodic = bool(self.update_rate > 0
                        and now - self.last_run_at >= self.update_rate)
        full_run = force_push or periodic
        pending: list[str] = []
        for key in keys:
            meta = self.cache.get(key) or {}
            first_time = key not in self.last_keys
            cfg_changed = (meta.get('cfg') != cfg_key
                           or not meta.get('has_data'))
            if first_time or cfg_changed or full_run:
                # 报错后重试节流，避免 0.2s 空转把行情源打爆 ✓
                if not full_run and meta.get('error'):
                    if now - float(meta.get('attempt_at') or 0.0) < ERROR_RETRY_SECONDS:
                        continue
                elif not full_run and now - float(meta.get('attempt_at') or 0.0) < RETRY_SECONDS:
                    # 首次/换配置也一样：刚失败过就等 1 秒再试 ✓
                    if meta.get('attempted'):
                        continue
                pending.append(key)
        return pending

    def _loop(self) -> None:
        while not self.stop:
            try:
                with self.cond:
                    if not self.active or not self.keys:
                        self.cond.wait(0.25)
                        continue
                    self.last_keys &= set(self.keys)
                    cfg_key = self._cfg_key()
                    force = bool(self.force_push)
                    pending = self._pending_keys(
                        list(self.keys), cfg_key, force)
                    if not pending:
                        timeout = 0.25
                        if self.update_rate > 0:
                            remain = max(0.05, self.update_rate
                                         - (time.monotonic() - self.last_run_at))
                            timeout = min(timeout, remain)
                        self.cond.wait(timeout)
                        continue
                    gen = self.generation
                    keys_snapshot = list(self.keys)
                    cycle = int(self.cycle)
                    length = int(self.length)
                    indicators = list(self.indicators)
                    rstamp = self.last_run_at
                aborted = False
                for key in pending:
                    with self.cond:
                        if (self.stop or not self.active or self.generation != gen):
                            aborted = True
                            break
                        if key not in self.keys:
                            continue
                    self._fetch_symbol(
                        key, cycle, length, indicators,
                        full=force or key not in self.last_keys
                        or (self.cache.get(key, {}).get('cfg') != cfg_key),
                        max_length=length)
                    with self.cond:
                        if self.stop:
                            aborted = True
                            break
                        if self.generation != gen:
                            aborted = True
                            break
                        if self.active and key in self.keys:
                            self.last_keys.add(key)
                with self.cond:
                    if (not aborted and self.generation == gen
                            and self.active):
                        self.last_run_at = time.monotonic()
                        if force:
                            self.force_push = False
                        # 本轮缓存已满足的 key 也记入 last_keys ✓
                        for key in keys_snapshot:
                            meta = self.cache.get(key) or {}
                            if meta.get('cfg') == cfg_key and meta.get('has_data'):
                                self.last_keys.add(key)
                    _ = rstamp
            except Exception as error:                           # noqa: BLE001
                try:
                    fn = getattr(self.desk, 'push_log', None)
                    if callable(fn):
                        fn(f'[报价图表] 后台取数异常：{error!r}', 'warning')
                except Exception:                                # noqa: BLE001
                    pass
                time.sleep(0.2)

    def _fetch_symbol(self, symbol: str, cycle: int, length: int,
                      indicators: list[str], *, full: bool = False,
                      max_length: int = 100) -> dict[str, Any] | None:
        now = time.monotonic()
        feed = None
        try:
            feeds = getattr(self.desk, 'feeds', None) or []
            feed = pick_feed(feeds, symbol)
        except Exception:                                        # noqa: BLE001
            feed = None
        meta = self.cache.get(symbol) or {}
        cfg_key = (int(cycle), int(length), tuple(indicators))
        attempt_record = {
            **meta,
            'cfg': cfg_key,
            'attempted': True,
            'attempt_at': now,
            'attempts': int(meta.get('attempts') or 0) + 1,
        }
        if not meta.get('first_attempt_at') or meta.get('cfg') != cfg_key:
            attempt_record['first_attempt_at'] = now
        self.cache[symbol] = attempt_record
        bars: list[dict[str, Any]] = []
        clean = None
        if feed is not None:
            try:
                frame = feed.klines(symbol, int(cycle), int(length))
            except Exception:                                    # noqa: BLE001
                frame = None
            if frame is None or len(frame) == 0:
                ensure = getattr(feed, 'ensure_klines', None)
                if callable(ensure):
                    try:
                        frame = ensure(symbol, int(cycle), int(length), timeout=1.0)
                    except TypeError:
                        try:
                            frame = ensure(symbol, int(cycle), int(length))
                        except Exception:                        # noqa: BLE001
                            frame = None
                    except Exception:                            # noqa: BLE001
                        frame = None
            if frame is not None and len(frame) > 0:
                try:
                    if len(frame) > int(length):
                        frame = frame.tail(int(length))
                    clean = _protocol.drop_placeholder_bars(frame)
                    bars = _protocol.bars_from_frame(clean)
                except Exception:                                # noqa: BLE001
                    bars = []
        if not bars or clean is None:
            first_at = float(attempt_record.get('first_attempt_at') or now)
            reason = '暂无 K 线（行情源未连接或该周期无数据）'
            if feed is not None:
                try:
                    if not bool(feed.available()):
                        reason = '行情源未连接'
                except Exception:                                # noqa: BLE001
                    pass
            if now - first_at >= EMPTY_GRACE_SECONDS:
                attempt_record.update({
                    'has_data': False,
                    'error': reason,
                })
                self.cache[symbol] = attempt_record
                if meta.get('error') != reason:
                    patch = _quote_chart_patch(
                        symbol, cycle, length, [], {}, replace=True,
                        error=reason)
                    self.desk.push(patch)
                    return patch
            return None
        if len(bars) > int(length):
            bars = bars[-int(length):]
        # 指标数组对齐到 bars 长度 ✓
        try:
            if len(clean) > len(bars):
                clean = clean.tail(len(bars)).reset_index(drop=True)
        except Exception:                                        # noqa: BLE001
            pass
        ind_keys = [key for key in indicators if key in PTA_INDICATORS]
        ind_sig = tuple(ind_keys)
        last_bar = bars[-1]
        last_sig = self._bar_sig(last_bar)
        prev_cfg = meta.get('cfg')
        prev_has = bool(meta.get('has_data'))
        prev_count = int(meta.get('count') or 0)
        prev_first = int(meta.get('first_time') or 0)
        prev_last_sig = meta.get('last_bar')
        prev_ind_sig = meta.get('indicator_keys')
        same_cfg = (prev_cfg == cfg_key and prev_has
                    and prev_ind_sig == ind_sig)
        count = len(bars)
        first_time = int(bars[0].get('time') or 0)
        decimals = None
        try:
            rows = getattr(self.desk, '_last_rows', None) or {}
            row = rows.get(symbol) or {}
            if row.get('decimals') is not None:
                decimals = int(row.get('decimals'))
            elif callable(getattr(self.desk, 'decimals_of', None)):
                decimals = int(self.desk.decimals_of(symbol))
        except Exception:                                        # noqa: BLE001
            decimals = None
        # 相同配置且尾部没变 → 不重复算指标 / 不推补丁 ✓
        if (same_cfg and not full and last_sig == prev_last_sig
                and count == prev_count and first_time == prev_first):
            attempt_record.update({
                'cfg': cfg_key, 'has_data': True, 'indicator_keys': ind_sig,
                'count': count, 'first_time': first_time,
                'last_bar': last_sig, 'error': '',
            })
            self.cache[symbol] = attempt_record
            return None
        indicators_out = quote_chart_indicators(clean, ind_keys)
        full_replace = bool(
            full or not same_cfg or count != prev_count
            or first_time != prev_first)
        if full_replace:
            payload = _quote_chart_patch(
                symbol, cycle, length, bars, indicators_out,
                replace=True, decimals=decimals)
        else:
            payload = _quote_chart_patch(
                symbol, cycle, length, bars[-2:],
                _tail_indicators(indicators_out, 2),
                replace=False, indicator_tail=2, decimals=decimals)
        attempt_record.update({
            'cfg': cfg_key, 'has_data': True, 'indicator_keys': ind_sig,
            'count': count, 'first_time': first_time,
            'last_bar': last_sig, 'error': '',
        })
        self.cache[symbol] = attempt_record
        try:
            self.desk.push(payload)
        except Exception:                                        # noqa: BLE001
            pass
        return payload


def get_hub(desk: Any) -> QuoteChartHub:
    """每个 Desk 实例一个 hub（延迟创建，不占 __init__ 行数）✓"""
    hub = getattr(desk, '_quote_chart_hub', None)
    if hub is None:
        hub = QuoteChartHub(desk)
        try:
            desk._quote_chart_hub = hub
        except Exception:                                        # noqa: BLE001
            pass
    return hub
