"""交易风控（订单前统一拦截 + 连续拒单熔断）。

设计原则：

* **默认全关**（限额 0 = 不限制）→ 不打乱现有模拟盘 / 正常交易习惯；
* 只要在设置页填了值就生效；触发时**明确拒单**（返回原因），不静默吞掉；
* 连续拒单达到阈值 → 熔断（所有新单直接拒绝），直到 `risk_reset`；
* 不依赖任何券商 SDK，规则都是本地计算（账户盈亏从 `get_account()` 来）✓
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Any

from .i18n import LocalizedText, t

#: 设置项 → 默认值（0 = 关闭该规则）
DEFAULTS = {
    'risk_enabled': False,
    'risk_max_order_volume': 0.0,
    'risk_price_band_pct': 0.0,
    'risk_max_orders_per_min': 0.0,
    'risk_max_rejects': 0.0,
    'risk_max_daily_loss': 0.0,
}


def _num(value, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _plain(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class RiskManager:
    """订单前风控（一个 desk 一个实例 ✓）"""

    #: 下单频率的统计窗口（秒）
    WINDOW = 60.0

    def __init__(self, desk=None) -> None:
        self.desk = desk
        self._lock = threading.RLock()
        self._orders: deque = deque(maxlen=2000)
        self._rejects = 0
        self._halted = False
        self._reason = ''
        self._day = time.strftime('%Y-%m-%d')

    # ------------------------------------------------------------ 设置
    def settings(self) -> dict[str, Any]:
        values = dict(DEFAULTS)
        try:
            from . import user_prefs as _prefs
            raw = _prefs.settings()
            for key in DEFAULTS:
                if key in raw and raw[key] not in (None, ''):
                    values[key] = raw[key]
        except Exception:                                    # noqa: BLE001
            ...
        values['risk_enabled'] = bool(values.get('risk_enabled', False))
        return values

    def _log(self, text: Any, level: str = 'warning') -> None:
        if self.desk is None:
            return
        try:
            self.desk.push_log(str(text), level)
        except Exception:                                    # noqa: BLE001
            ...

    def _toast(self, text: Any, level: str = 'warning') -> None:
        if self.desk is None:
            return
        try:
            from . import protocol as _protocol
            self.desk.push(_protocol.patch_toast(text, level))
        except Exception:                                    # noqa: BLE001
            ...

    # ------------------------------------------------------------ 状态
    def _reset_day(self) -> None:
        today = time.strftime('%Y-%m-%d')
        if today != self._day:
            self._day = today
            self._orders.clear()
            # 熔断不自动解除（人工确认更安全）；只清当日计数 ✓
            self._rejects = 0

    def status(self) -> dict[str, Any]:
        with self._lock:
            self._reset_day()
            now = time.monotonic()
            recent = [item for item in self._orders
                      if now - item <= self.WINDOW]
            return {
                'halted': bool(self._halted),
                'reason': str(self._reason or ''),
                'rejects': int(self._rejects),
                'orders_1m': len(recent),
                'settings': self.settings(),
            }

    def reset(self, reason: str = '') -> dict[str, Any]:
        """解除熔断 + 清空计数（命令 `risk_reset` / 排障用 ✓）"""
        with self._lock:
            self._halted = False
            self._reason = ''
            self._rejects = 0
            self._orders.clear()
        suffix = f'（{reason}）' if reason else ''
        self._log(f'交易风控已解除{suffix}', 'info')
        return self.status()

    def record_order(self) -> None:
        with self._lock:
            self._reset_day()
            self._orders.append(time.monotonic())

    def record_reject(self, message: str = '') -> None:
        """券商 / 柜台拒单 → 累计；达到阈值立即熔断 ✓"""
        values = self.settings()
        if not values.get('risk_enabled'):
            return
        limit = _num(values.get('risk_max_rejects'))
        with self._lock:
            self._reset_day()
            self._rejects += 1
            rejects = self._rejects
            if limit > 0 and rejects >= limit:
                self._halted = True
                self._reason = t(
                    '连续拒单 {count} 次（阈值 {limit}）：{message}' if message
                    else '连续拒单 {count} 次（阈值 {limit}）',
                    count=rejects, limit=int(limit), message=message)
        if limit > 0 and rejects >= limit:
            text = t('交易风控熔断：{reason}。处理完问题后执行 `risk_reset` 解除。',
                     reason=self._reason)
            self._log(text, 'error')
            self._toast(text, 'error')

    # ------------------------------------------------------------ 检查
    def check(self, symbol: str, side: str, offset: str, volume: int,
              price: float | None = None, *,
              last_price: float | None = None,
              account: Any = None) -> str:
        """下单前检查：返回空串 = 通过，否则是**给人看的拒绝原因** ✓"""
        values = self.settings()
        if not values.get('risk_enabled'):
            return ''
        with self._lock:
            self._reset_day()
            if self._halted:
                return (f'{symbol} 风控熔断中：{self._reason or "连续异常"}'
                        '（执行 risk_reset 解除）')
        # ① 单笔手数
        max_volume = _num(values.get('risk_max_order_volume'))
        if max_volume > 0 and int(volume or 0) > max_volume:
            return (f'{symbol} 单笔 {int(volume)} 手超过风控上限 '
                    f'{int(max_volume)} 手')
        # ② 价格笼子（只在有最新价 + 填了比例时检查）
        band = _num(values.get('risk_price_band_pct'))
        if band > 0:
            price_value = _plain(price)
            last = _plain(last_price)
            if price_value and last and last > 0:
                deviation = abs(price_value - last) / last * 100.0
                if deviation > band:
                    return (f'{symbol} 委托价 {price_value:g} 偏离最新价 '
                            f'{last:g} 达 {deviation:.1f}%'
                            f'（上限 {band:g}%）')
        # ③ 下单频率
        max_orders = _num(values.get('risk_max_orders_per_min'))
        if max_orders > 0:
            now = time.monotonic()
            with self._lock:
                recent = [item for item in self._orders
                          if now - item <= self.WINDOW]
            if len(recent) >= max_orders:
                return (f'{symbol} 最近 1 分钟已下 {len(recent)} 笔'
                        f'（上限 {int(max_orders)} 笔）')
        # ④ 当日亏损熔断（账户盈亏来自 get_account；拿不到就跳过）
        max_loss = _num(values.get('risk_max_daily_loss'))
        if max_loss > 0 and account is not None:
            profit = _plain(getattr(account, 'position_profit', None))
            close = _plain(getattr(account, 'close_profit', None))
            if profit is not None or close is not None:
                pnl = (profit or 0.0) + (close or 0.0)
                if pnl <= -abs(max_loss):
                    with self._lock:
                        self._halted = True
                        self._reason = (f'当日亏损 {pnl:,.0f} 触及风控线 '
                                        f'-{abs(max_loss):,.0f}')
                    text = t('交易风控熔断：{reason}（risk_reset 解除）',
                             reason=self._reason)
                    self._log(text, 'error')
                    self._toast(text, 'error')
                    return str(text)
        return ''

    # ------------------------------------------------------------ P2-4 契约适配
    def evaluate(self, intent, *, account: Any = None,
                 last_price: float | None = None):
        """统一 ``RiskPolicy`` 接口：OrderIntent → RiskDecision（复用 check）✓"""
        from ..execution.contracts import RiskDecision
        try:
            intent.validate()
        except Exception as error:                            # noqa: BLE001
            return RiskDecision.deny(str(error), code='invalid_order')
        reason = self.check(
            intent.symbol, intent.side, intent.offset, int(intent.volume),
            intent.price, last_price=last_price, account=account)
        if reason:
            return RiskDecision.deny(reason, code='risk_rejected')
        return RiskDecision.allow()
