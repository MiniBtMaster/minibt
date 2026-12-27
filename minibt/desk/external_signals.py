"""M6：外部信号通道（本机回环 webhook / 命令入口）。

设计要点：
* 外部脚本 / 交易系统通过 ``POST /api/signal``（或 desk 命令
  ``external_signal``）推送一条信号；
* 鉴权支持 **token**（独立信号 token / 现有 web token / ops token）或
  **HMAC-SHA256 签名**（``X-Desk-Signature``，secret 在信号配置里设）；
* 落盘 ``external_signals.jsonl``（JSONL），保留 **90 天**；
* 同一 ``id`` 或短窗口内相同 ``(symbol, side, price, volume, source)``
  自动去重；按来源滑动窗口限流（默认 60 秒 120 条）；
* 收到信号后交给 desk 推补丁（图表 marker + 提示）并走告警规则
  ``external_signal``；无逐笔 / 无行情也不丢，仅展示信号本身。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
import uuid
from typing import Any, Callable

#: 历史保留天数
KEEP_DAYS = 90
#: 内存 / 文件最多保留条数（防止异常脚本刷爆）
MAX_ITEMS = 20000
#: 默认限流：每 window 秒最多 limit 条（按来源）
DEFAULT_RATE_LIMIT = 120
DEFAULT_RATE_WINDOW = 60.0
#: 默认去重窗口（秒）
DEFAULT_DEDUP_WINDOW = 2.0


def _now() -> float:
    return time.time()


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


def _default_root() -> str:
    path = os.environ.get('MINIBT_DESK_OPS_DIR', '').strip()
    if path:
        return path
    return os.path.join(os.path.expanduser('~'), '.minibt', 'desk', 'ops')


def _normalize_side(value: Any) -> str:
    text = str(value or '').strip().lower()
    if text in ('b', 'buy', 'long', '多', '多头', '买', '买入'):
        return 'buy'
    if text in ('s', 'sell', 'short', '空', '空头', '卖', '卖出'):
        return 'sell'
    return text[:20]


def _normalize_stamp(value: Any, default: float) -> int:
    number = _num(value)
    if number is None or number <= 0:
        return int(default)
    if number > 1e14:                 # 纳秒
        number /= 1_000_000_000
    elif number > 1e11:               # 毫秒
        number /= 1000.0
    return int(number)


# ------------------------------------------------------------------ 存储
class ExternalSignalStore:
    """外部信号历史（JSONL；90 天 / 最多 MAX_ITEMS 条）"""

    def __init__(self, path: str = ''):
        self.path = str(path or '') or os.path.join(
            _default_root(), 'external_signals.jsonl')
        self._lock = threading.RLock()
        self._items: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not self.path or not os.path.isfile(self.path):
            return
        loaded: list[dict[str, Any]] = []
        try:
            with open(self.path, encoding='utf-8') as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(item, dict) and item.get('symbol'):
                        loaded.append(item)
        except OSError:
            return
        with self._lock:
            self._items = loaded[-MAX_ITEMS:]

    def _rewrite(self) -> None:
        if not self.path:
            return
        try:
            os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
            tmp = f'{self.path}.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                for item in self._items:
                    handle.write(json.dumps(item, ensure_ascii=False) + '\n')
            os.replace(tmp, self.path)
        except OSError:
            ...

    def _prune(self, now: float) -> bool:
        cutoff = now - KEEP_DAYS * 86400
        before = len(self._items)
        self._items = [item for item in self._items
                       if float(item.get('time') or 0) >= cutoff]
        if len(self._items) > MAX_ITEMS:
            self._items = self._items[-MAX_ITEMS:]
        return len(self._items) != before

    def add(self, payload: Any, *, source: str = '',
            dedup_window: float = DEFAULT_DEDUP_WINDOW,
            now: float | None = None) -> dict[str, Any]:
        data = payload if isinstance(payload, dict) else {}
        symbol = str(data.get('symbol') or '').strip()
        if not symbol:
            return {'ok': False, 'status': 400, 'error': 'symbol required'}
        stamp = _now() if now is None else float(now)
        raw_id = str(data.get('id') or '').strip()
        explicit_id = bool(raw_id)
        signal_id = raw_id[:80] if raw_id else (
            'sig_' + uuid.uuid4().hex[:12])
        record = {
            'id': signal_id,
            'time': _normalize_stamp(
                data.get('time') or data.get('stamp'), stamp),
            'received': round(stamp, 3),
            'symbol': symbol[:60],
            'side': _normalize_side(data.get('side') or data.get('action')),
            'price': _num(data.get('price')),
            'volume': _num(data.get('volume') or data.get('qty')),
            'source': str(data.get('source') or source or 'external')[:80],
            'label': str(data.get('label') or data.get('text') or '')[:200],
            'payload': (dict(data.get('payload'))
                        if isinstance(data.get('payload'), dict) else {}),
        }
        with self._lock:
            # ① 同 id 去重（没 id 不按 id 判）
            if explicit_id:
                for item in reversed(self._items[-500:]):
                    if str(item.get('id') or '') == signal_id:
                        return {'ok': True, 'duplicate': True, 'item': item}
            # ② 短窗口内容去重（同合约 / 方向 / 价 / 量 / 来源）
            window = max(0.0, float(dedup_window or 0.0))
            if window > 0 and record['side'] and record['price'] is not None:
                for item in reversed(self._items[-200:]):
                    if (str(item.get('symbol') or '') != record['symbol']
                            or str(item.get('side') or '')
                            != record['side']
                            or item.get('price') != record['price']
                            or item.get('volume') != record['volume']
                            or str(item.get('source') or '')
                            != record['source']):
                        continue
                    if abs(float(item.get('time') or 0)
                           - float(record['time'] or 0)) <= window:
                        return {'ok': True, 'duplicate': True, 'item': item}
            self._items.append(record)
            pruned = self._prune(stamp)
            try:
                os.makedirs(os.path.dirname(self.path) or '.',
                            exist_ok=True)
                with open(self.path, 'a', encoding='utf-8') as handle:
                    handle.write(
                        json.dumps(record, ensure_ascii=False) + '\n')
            except OSError:
                ...
            if pruned:
                self._rewrite()
            return {'ok': True, 'duplicate': False, 'item': record}

    def list(self, *, limit: int = 100, offset: int = 0,
             symbol: str = '', source: str = '', since: int = 0
             ) -> dict[str, Any]:
        with self._lock:
            rows = list(self._items)
        if symbol:
            rows = [item for item in rows
                    if str(item.get('symbol') or '') == symbol]
        if source:
            rows = [item for item in rows
                    if str(item.get('source') or '') == source]
        if since:
            rows = [item for item in rows
                    if int(item.get('time') or 0) >= int(since)]
        rows.sort(key=lambda item: (float(item.get('time') or 0),
                                     float(item.get('received') or 0)),
                  reverse=True)
        total = len(rows)
        start = max(0, int(offset or 0))
        limit = max(1, min(1000, int(limit or 100)))
        return {'items': rows[start:start + limit], 'total': total,
                'limit': limit, 'offset': start}

    def clear(self) -> int:
        with self._lock:
            count = len(self._items)
            self._items = []
            try:
                if self.path and os.path.exists(self.path):
                    os.remove(self.path)
            except OSError:
                ...
            return count

    def stats(self) -> dict[str, Any]:
        with self._lock:
            rows = list(self._items)
        times = [int(item.get('time') or 0) for item in rows]
        return {
            'total': len(rows),
            'oldest': min(times) if times else 0,
            'newest': max(times) if times else 0,
            'keep_days': KEEP_DAYS,
            'path': self.path,
        }


# ------------------------------------------------------------------ 配置 / 鉴权
class SignalService:
    """外部信号配置 / 鉴权 / 限流 / 入库门面 ✓"""

    FIELDS = {
        'enabled': bool,
        'token': str,
        'secret': str,
        'rate_limit': int,
        'rate_window': float,
        'dedup_window': float,
    }

    def __init__(self, path: str = '', *, config_path: str = '',
                 desk: Any = None):
        self.store = ExternalSignalStore(path)
        self.config_path = str(config_path or '') or (
            os.path.splitext(self.store.path)[0] + '_config.json')
        self.desk = desk
        self.config: dict[str, Any] = {
            'enabled': True,
            'token': '',
            'secret': '',
            'rate_limit': DEFAULT_RATE_LIMIT,
            'rate_window': DEFAULT_RATE_WINDOW,
            'dedup_window': DEFAULT_DEDUP_WINDOW,
        }
        self._lock = threading.RLock()
        self._hits: dict[str, list[float]] = {}
        self._load_config()

    def _load_config(self) -> None:
        if not self.config_path or not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, encoding='utf-8') as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            with self._lock:
                for key, kind in self.FIELDS.items():
                    if key not in data:
                        continue
                    try:
                        value = kind(data[key])
                    except (TypeError, ValueError):
                        continue
                    if key in ('rate_limit',):
                        value = max(0, int(value))
                    elif key in ('rate_window', 'dedup_window'):
                        value = max(0.0, float(value))
                    self.config[key] = value

    def _save_config(self) -> None:
        if not self.config_path:
            return
        try:
            os.makedirs(os.path.dirname(self.config_path) or '.',
                        exist_ok=True)
            with open(self.config_path, 'w', encoding='utf-8') as handle:
                json.dump(self.config, handle, ensure_ascii=False, indent=2)
        except OSError:
            ...

    def configure(self, values: dict[str, Any] | None = None) -> dict[str, Any]:
        data = values or {}
        with self._lock:
            for key, kind in self.FIELDS.items():
                if key not in data:
                    continue
                raw = data[key]
                try:
                    value = kind(raw)
                except (TypeError, ValueError):
                    continue
                if key == 'rate_limit':
                    value = max(0, int(value))
                elif key in ('rate_window', 'dedup_window'):
                    value = max(0.0, float(value))
                elif key in ('token', 'secret'):
                    value = str(value or '').strip()
                self.config[key] = value
            self._save_config()
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            config = dict(self.config)
        return {
            'enabled': bool(config.get('enabled')),
            'rate_limit': int(config.get('rate_limit') or 0),
            'rate_window': float(config.get('rate_window') or 0),
            'dedup_window': float(config.get('dedup_window') or 0),
            'has_token': bool(config.get('token')),
            'has_secret': bool(config.get('secret')),
        }

    # ------------------------------------------------------------ 鉴权
    def verify(self, token: str = '', signature: str = '',
               raw_body: bytes = b'', *, extra_ok: bool = False) -> bool:
        """token / HMAC / 现有 web·ops token 任一通过 ✓"""
        with self._lock:
            config = dict(self.config)
        supplied = str(token or '')
        expected_token = str(config.get('token') or '')
        if expected_token and supplied and hmac.compare_digest(
                supplied, expected_token):
            return True
        if extra_ok:
            return True
        secret = str(config.get('secret') or '')
        if secret:
            text = str(signature or '').strip()
            if text.lower().startswith('sha256='):
                text = text[7:].strip()
            if text:
                digest = hmac.new(
                    secret.encode('utf-8'), bytes(raw_body or b''),
                    hashlib.sha256).hexdigest()
                if hmac.compare_digest(text.lower(), digest.lower()):
                    return True
        return False

    # ------------------------------------------------------------ 限流
    def allow(self, key: str = 'default', *, now: float | None = None
              ) -> bool:
        with self._lock:
            limit = int(self.config.get('rate_limit') or 0)
            window = float(self.config.get('rate_window') or 0)
        if limit <= 0:
            return True
        stamp = _now() if now is None else float(now)
        name = str(key or 'default')
        with self._lock:
            bucket = self._hits.setdefault(name, [])
            cutoff = stamp - max(1.0, window or 60.0)
            if bucket:
                bucket[:] = [item for item in bucket if item > cutoff]
            if len(bucket) >= limit:
                return False
            bucket.append(stamp)
            return True

    def reset_rate(self) -> None:
        with self._lock:
            self._hits.clear()

    # ------------------------------------------------------------ 入库
    def ingest(self, payload: Any, *, source: str = '',
               rate_key: str = '', now: float | None = None,
               dedup_window: float | None = None) -> dict[str, Any]:
        if not self.config.get('enabled'):
            return {'ok': False, 'status': 503, 'error': 'external signal disabled'}
        data = payload if isinstance(payload, dict) else {}
        key = str(rate_key or source or data.get('source')
                  or data.get('token') or 'external')
        if not self.allow(key, now=now):
            return {'ok': False, 'status': 429, 'error': 'rate limited'}
        window = (self.config.get('dedup_window')
                  if dedup_window is None else dedup_window)
        return self.store.add(data, source=source,
                              dedup_window=float(window or 0.0),
                              now=now)


def sign(secret: str, body: bytes | str) -> str:
    """给测试 / 外部脚本用：算 HMAC-SHA256 十六进制签名 ✓"""
    raw = body.encode('utf-8') if isinstance(body, str) else bytes(body or b'')
    return hmac.new(str(secret or '').encode('utf-8'), raw,
                    hashlib.sha256).hexdigest()
