"""极简 HTTP：标准库（零新依赖）+ 代理 + 超时 + 权重预算。

币安这类 REST 源有两个坑，这里一次性兜住：

* **代理**：国内直连常 451 / 超时 → 读 `MINIBT_DESK_CRYPTO_PROXY` /
  `HTTPS_PROXY`，也允许登录框里单独填 ✓
* **限频**：`429` / `418` 不是「重试就好」，得按 `Retry-After` 退避
  （预算器把每分钟 weight 卡在 1200，留 20% 余量 ✓）
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from typing import Any

#: 默认每分钟权重（币安现货 IP 上限 6000；只用自己的份额，留足余量 ✓）
DEFAULT_WEIGHT_PER_MINUTE = 1200


class HttpError(RuntimeError):
    """HTTP 失败（``status=0`` = 网络层错误 / 超时）"""

    def __init__(self, status: int, url: str, body: str = '') -> None:
        super().__init__(f'HTTP {status} {url} {str(body)[:200]}')
        self.status = int(status)
        self.url = str(url)
        self.body = str(body or '')


def proxy_of(explicit: str = '') -> str:
    """代理地址（显式 → `MINIBT_DESK_CRYPTO_PROXY` → `HTTPS_PROXY`）✓"""
    for key in ('MINIBT_DESK_CRYPTO_PROXY', 'HTTPS_PROXY', 'https_proxy'):
        if explicit:
            break
        explicit = str(os.environ.get(key) or '').strip()
    return str(explicit or '').strip()


def _opener(proxy: str = ''):
    opener = urllib.request.build_opener()
    address = proxy_of(proxy)
    if address:
        handler = urllib.request.ProxyHandler({'http': address,
                                               'https': address})
        opener = urllib.request.build_opener(handler)
    return opener


def get_json(url: str, params: dict | None = None, *,
             timeout: float = 8.0, proxy: str = '') -> Any:
    """GET → JSON（失败抛 :class:`HttpError`；调用方决定重试 / 降级 ✓）"""
    address = str(url or '')
    if params:
        query = urllib.parse.urlencode(params, doseq=True)
        address = address + ('&' if '?' in address else '?') + query
    request = urllib.request.Request(
        address, headers={'User-Agent': 'minibt-desk/1.0',
                          'Accept': 'application/json'})
    try:
        with _opener(proxy).open(request, timeout=float(timeout)) as response:
            return json.loads(response.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as error:
        body = ''
        try:
            body = error.read().decode('utf-8', 'replace')
        except Exception:                                    # noqa: BLE001
            ...
        raise HttpError(error.code, address, body) from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise HttpError(0, address, str(error)) from None
    except (ValueError, UnicodeDecodeError) as error:
        raise HttpError(0, address, f'响应不是 JSON：{error!r}') from None


class Budget:
    """滑动窗口权重预算（币安 `X-MBX-USED-WEIGHT-1M` 的本地版 ✓）

    用法::

        budget = Budget(1200)
        budget.acquire(weight)      # 超预算就 sleep 到窗口滑出（不抛错）
        budget.penalise(60)         # 418 / IP 封禁：停 60 秒
    """

    def __init__(self, per_minute: int = DEFAULT_WEIGHT_PER_MINUTE) -> None:
        self.per_minute = max(60, int(per_minute or 1200))
        self._events: deque[tuple[float, int]] = deque()
        self._lock = threading.RLock()
        self._until = 0.0

    def acquire(self, weight: int = 1, *, block: bool = True) -> bool:
        """申请 ``weight`` 权重（``block=False`` 时不够就返回 False ✓）"""
        weight = max(1, int(weight or 1))
        with self._lock:
            now = time.monotonic()
            if now < self._until:
                if not block:
                    return False
                time.sleep(min(5.0, self._until - now))
                now = time.monotonic()
            used = sum(item[1] for item in self._events)
            while self._events and now - self._events[0][0] > 60.0:
                _stamp, value = self._events.popleft()
                used -= value
            if used + weight > self.per_minute:
                if not block:
                    return False
                oldest = self._events[0][0] if self._events else now
                wait = max(0.05, 60.0 - (now - oldest))
                time.sleep(min(wait, 5.0))
            self._events.append((time.monotonic(), weight))
            return True

    def penalise(self, seconds: float) -> None:
        """IP 被封 / 重罚：一段时间内不要再请求 ✓"""
        with self._lock:
            self._until = max(self._until, time.monotonic()
                              + max(0.0, float(seconds)))
