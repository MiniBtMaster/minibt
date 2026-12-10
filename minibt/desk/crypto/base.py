"""交易所抽象：REST 适配器只需实现 4 个方法 + 一张端点表。

所有「所」共用的东西都在这里：

* **权重预算 + 429/418 退避**（`http.Budget`）
* **备用域名**（币安 451 地区限制 → 自动换 `data-api.binance.vision`）
* **合约清单磁盘缓存**（`~/.minibt/desk_crypto_<所>_<市场>.json`，默认 12 小时）

⚠ 这个类**只被 `CryptoFeed` 的后台线程调用**，不要在主线程里直接调 ✓
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from .http import Budget, HttpError, get_json

#: 合约清单多久更新一次（秒）——币安新上币不频繁，12 小时足够 ✓
INSTRUMENT_TTL = 12 * 3600

#: 默认周期映射（秒 → interval 字符串；币安风格，子类可覆盖 ✓）
DEFAULT_INTERVALS = {
    30: '1m', 60: '1m', 180: '3m', 300: '5m', 900: '15m', 1800: '30m',
    3600: '1h', 7200: '2h', 14400: '4h', 21600: '6h', 43200: '12h',
    86400: '1d', 604800: '1w',
}


#: 磁盘缓存目录（和 desk 其它数据放一起 ✓）
def cache_dir() -> str:
    path = os.environ.get('MINIBT_DESK_CRYPTO_CACHE', '').strip()
    if path:
        return path
    return os.path.join(os.path.expanduser('~'), '.minibt')


class CryptoExchange:
    """一个「所 × 市场」的行情适配器"""

    #: 适配器名（`binance`）
    name = 'base'
    #: 显示名（`币安`）
    label = '交易所'
    #: `SPOT` / `UM` / `CM`
    market = 'SPOT'
    #: desk 代码前缀（`BINANCE`）
    prefix = ''
    #: 单次 K 线最多请求多少根（币安 1000 / OKX 300 / Bybit 1000 ✓）
    max_klines = 1000

    def __init__(self, *, proxy: str = '', ttl: float = INSTRUMENT_TTL,
                 host: str = '') -> None:
        self.proxy = str(proxy or '')
        self.ttl = float(ttl or INSTRUMENT_TTL)
        self.budget = Budget()
        #: 候选域名（第一个失败 / 451 → 换下一个 ✓）
        self.hosts = [str(host)] if host else []
        #: 失效域名 → 冷却到期时间（60 秒内不再先试它 ✓）
        self._bad_hosts: dict[str, float] = {}
        self._instruments: list[dict] = []
        self._loaded_at = 0.0
        #: 上次联网尝试时间（失败后不要每 0.35 秒重试 ✗）
        self._attempt_at = 0.0
        self._error = ''

    # ------------------------------------------------------------ 工具
    def ready(self) -> bool:
        return bool(self.hosts)

    @property
    def error(self) -> str:
        return self._error

    def describe(self) -> str:
        return f'{self.label} · {self.market}'

    def interval_of(self, cycle: int) -> str:
        """desk 周期（秒）→ 交易所 interval 字符串 ✓"""
        return DEFAULT_INTERVALS.get(int(cycle or 60), '1m')

    def spot_symbol(self, base: str, quote: str = 'USDT') -> tuple[str, str]:
        """主流币 → ``(desk 代码, 名称)``（首页兜底清单用；各所可覆盖 ✓）"""
        base = str(base or '').upper()
        quote = str(quote or 'USDT').upper()
        native = f'{base}{quote}'
        return (f'{self.prefix}.{native}', f'{base}/{quote}')

    # ------------------------------------------------------------ WS
    def stream_names(self, tickers: set[str],
                     books: set[str]) -> set[str]:
        """把原生代码映射成 WS 订阅名（没有 WS 的所返回空 ✓）"""
        return set()

    def make_stream(self, on_event, *, proxy: str = ''):
        """建一条 WS 连接（没有 WS / 没装 websocket-client → 返回空 ✓）"""
        del on_event, proxy

    def _hosts_ordered(self) -> list[str]:
        """健康域名优先（连不上的域名冷却 60 秒，别每次都白等超时 ✗）"""
        now = time.time()
        good = [item for item in self.hosts
                if self._bad_hosts.get(item, 0.0) <= now]
        bad = [item for item in self.hosts
               if self._bad_hosts.get(item, 0.0) > now]
        return good + bad

    def request_json(self, path: str, params: dict | None = None, *,
                     weight: int = 1, timeout: float = 8.0) -> Any:
        """带预算 / 退避 / 备用域名的 GET（失败抛 :class:`HttpError`）"""
        last: HttpError | None = None
        for host in self._hosts_ordered():
            self.budget.acquire(weight)
            try:
                payload = get_json(host.rstrip('/') + path, params,
                                   timeout=timeout, proxy=self.proxy)
            except HttpError as error:
                last = error
                self._error = str(error)
                # 连不上 / 地区限制 → 这个域名先凉 60 秒 ✓
                if error.status in (0, 403, 451):
                    self._bad_hosts[host] = time.time() + 60.0
                    continue
                if error.status in (418, 429):
                    # IP 封禁 / 限频：按 Retry-After 退避后**再试一次同一域名**
                    wait = 60.0 if error.status == 418 else 5.0
                    self._error = (f'{self.describe()} 限频（HTTP {error.status}）'
                                   f'，暂停 {int(wait)} 秒')
                    self.budget.penalise(wait)
                    try:
                        self.budget.acquire(weight)
                        payload = get_json(host.rstrip('/') + path, params,
                                           timeout=timeout, proxy=self.proxy)
                    except HttpError as again:
                        last = again
                        self._bad_hosts[host] = time.time() + 30.0
                        continue
                else:
                    continue
            # 成功：把可用域名提到最前（下次首选）✓
            if host in self.hosts and self.hosts[0] != host:
                self.hosts.remove(host)
                self.hosts.insert(0, host)
            self._bad_hosts.pop(host, None)
            return payload
        if last is not None:
            raise last
        raise HttpError(0, path, '没有可用域名')

    # ------------------------------------------------------- 合约清单
    def cache_file(self) -> str:
        return os.path.join(cache_dir(),
                            f'desk_crypto_{self.name}_{self.market}.json')

    def load_instruments(self, *, force: bool = False) -> list[dict]:
        """读合约清单（内存 → 磁盘 → 空；**不联网** ✓）"""
        now = time.time()
        if self._instruments and not force and now - self._loaded_at < self.ttl:
            return list(self._instruments)
        path = self.cache_file()
        if not force:
            try:
                stat = os.stat(path)
                with open(path, encoding='utf-8') as handle:
                    payload = json.load(handle)
                items = payload.get('items') if isinstance(payload, dict) \
                    else payload
                if isinstance(items, list) and items:
                    self._instruments = [item for item in items
                                         if isinstance(item, dict)
                                         and item.get('symbol')]
                    # ★ 过期缓存也先用（exchangeInfo 可能 10~20 秒，
                    #   不能让它把合约 / K 线 / 报价全部卡住 ✓）
                    self._loaded_at = stat.st_mtime
                    return list(self._instruments)
            except (OSError, ValueError):
                ...
        return list(self._instruments)

    def save_instruments(self, items: list[dict]) -> None:
        self._instruments = list(items or [])
        self._loaded_at = time.time()
        path = self.cache_file()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump({'at': int(time.time()), 'items': self._instruments},
                          handle, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError as error:
            print(f'[desk] 加密合约缓存写入失败（{self.describe()}）：'
                  f'{error!r}', flush=True)

    def refresh_instruments(self) -> list[dict]:
        """联网刷新合约清单（**只在后台线程调用** ✓）"""
        self._attempt_at = time.time()
        items = self.fetch_instruments()
        if items:
            items.sort(key=lambda item: item.get('symbol') or '')
            self.save_instruments(items)
        return list(self._instruments)

    def stale(self) -> bool:
        """清单需不需要刷新（没有 / 过期；失败后 60 秒内不重试 ✓）"""
        now = time.time()
        if not self._instruments:
            return now - self._attempt_at > 60.0
        return now - self._loaded_at > self.ttl

    # ------------------------------------------------------- 子类实现
    def fetch_instruments(self) -> list[dict]:
        """联网拉合约清单 → ``[{symbol, name, base, quote, tick_size, …}]``"""
        raise NotImplementedError

    def fetch_tickers(self, natives: list[str]) -> dict[str, dict]:
        """批量 24h 行情 → ``{native: 原始 dict}``"""
        raise NotImplementedError

    def fetch_books(self, natives: list[str]) -> dict[str, dict]:
        """批量最优盘口 → ``{native: 原始 dict}``（拿不到返回空 ✓）"""
        return {}

    def fetch_klines(self, native: str, interval: str, limit: int,
                     end_ms: int = 0) -> list:
        """K 线原始数组（子类映射端点；`end_ms=0` → 最新 ✓）"""
        raise NotImplementedError

    def close(self) -> None:
        """释放连接（标准库 HTTP 无长连接，基类留空 ✓）"""
