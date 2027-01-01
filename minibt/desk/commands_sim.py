# -*- coding: utf-8 -*-
"""SimCommands（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

from typing import Any

from . import protocol as _protocol

__all__ = ['SimCommands']


class SimCommands:
    COMMANDS = {
        'record_start': '_on_record_start',
        'record_stop': '_on_record_stop',
        'record_status': '_on_record_status',
        'risk_status': '_on_risk_status',
        'risk_reset': '_on_risk_reset',
        'sim_analysis': '_on_sim_analysis',
        'sim_reset': '_on_sim_reset',
    }

    def _on_record_start(self, payload=None) -> None:
        """开始录制行情（默认录当前可见行 / 最近 200 个有报价的合约）✓"""
        payload = payload or {}
        symbols = payload.get('symbols') or []
        if isinstance(symbols, str):
            symbols = [item for item in symbols.replace('，', ',')
                       .split(',') if item.strip()]
        symbols = [str(item).strip() for item in symbols if str(item).strip()]
        if not symbols:
            symbols = list(self.visible or [])[:200]
        if not symbols:
            symbols = list(getattr(self, '_last_rows', {}) or {})[:200]
        try:
            status = self.recorder().start(
                str(payload.get('name') or 'live'), symbols)
        except Exception as error:                               # noqa: BLE001
            text = f'行情录制启动失败：{error!r}'
            self.push_log(text, 'error')
            self.push(_protocol.patch_toast(text, 'error'))
            return
        self.push({'type': 'record', **status})
        text = (f'开始录制 {status.get("symbols", 0)} 个合约 → '
                f'{status.get("path", "")}')
        self.push_log(text, 'success')
        self.push(_protocol.patch_toast('行情录制已开始', 'success',
                                        detail=str(status.get('path') or '')))


    def _on_record_stop(self, payload=None) -> None:
        del payload
        if getattr(self, '_recorder', None) is None:
            return
        status = self.recorder().stop()
        self.push({'type': 'record', **status})
        self.push_log(f'行情录制已停止：{status.get("rows", 0)} 行 → '
                      f'{status.get("path", "")}', 'info')
        self.push(_protocol.patch_toast('行情录制已停止', 'info',
                                        detail=str(status.get('path') or '')))


    def _on_record_status(self, payload=None) -> None:
        del payload
        self.push({'type': 'record', **self.recorder().status()})


    def _on_risk_status(self, payload=None) -> None:
        del payload
        self.push({'type': 'risk', **self.risk_manager().status()})


    def _on_risk_reset(self, payload=None) -> None:
        reason = str((payload or {}).get('reason') or '')
        status = self.risk_manager().reset(reason)
        self.push({'type': 'risk', **status})
        self.push(_protocol.patch_toast('交易风控已解除', 'success'))


    def _on_sim_analysis(self, payload=None) -> None:
        """设置页「模拟账户」：权益曲线 / 各品种累计盈亏 / 统计表 ✓"""
        self._push_sim_analysis()


    def _on_sim_reset(self, payload=None) -> None:
        """重置本地模拟账户（现金回到设置的初始现金 ✓）"""
        sim = self.local_sim()
        sim.configure(initial_cash=self._sim_settings()['initial_cash'])
        sim.reset()
        self._push_sim_analysis()
        self._push_sim_accounts()
        self._push_all_sim_positions()
        self.push_log(
            f"本地模拟账户已重置（初始现金 {sim.initial_cash:,.2f}）", 'info')

    def _apply_sim_setting(self, key: str, value: Any) -> None:
        """改一项模拟账户设置：配置 → 推账户 + 分析（各页面都刷 ✓）"""
        def number(raw: Any) -> float | None:
            try:
                return float(raw)
            except (TypeError, ValueError):
                return None

        sim = self.local_sim()
        if key == 'sim_initial_cash':
            amount = number(value)
            if amount is None or amount <= 0:
                self.push(_protocol.patch_toast('初始现金要大于 0', 'warning'))
                return
            sim.configure(initial_cash=amount)
            self.push_log(f'模拟账户初始现金 → {amount:,.2f}（账户已重置）',
                          'info')
        elif key == 'sim_fee_mode':
            sim.configure(fee_mode=str(value or 'fixed'))
        else:
            amount = number(value)
            if amount is None or amount < 0:
                self.push(_protocol.patch_toast('手续费不能小于 0', 'warning'))
                return
            sim.configure(fee_value=amount)
            fee_text = (f'成交额 {amount:g}%'
                        if sim.fee_mode == 'percent'
                        else f'每手 {amount:g} 元')
            self.push_log(f'模拟账户手续费 → {fee_text}', 'info')
        self._push_sim_analysis()
        self._push_sim_accounts()
        self._push_all_sim_positions()

    def _sim_settings(self) -> dict[str, Any]:
        """「设置 → 模拟账户」里的初始现金 / 手续费（落盘在 prefs ✓）"""
        from . import user_prefs as _prefs
        values = _prefs.settings()

        def number(key: str, fallback: float) -> float:
            try:
                return float(values.get(key, fallback))
            except (TypeError, ValueError):
                return fallback

        mode = str(values.get('sim_fee_mode') or 'fixed')
        if mode not in ('fixed', 'percent'):
            mode = 'fixed'
        cash = number('sim_initial_cash', 100000.0)
        return {'initial_cash': cash if cash > 0 else 100000.0,
                'fee_mode': mode,
                'fee_value': max(0.0, number('sim_fee_value', 0.0))}

    def _push_cycle_revert(self, tab: str, info: dict, cell: int,
                           page: str = '') -> None:
        """换周期失败 → 让前端把工具栏**退回原周期** ✓

        前端是"先改按钮、再等后端"（`setCellCycle()` 立刻更新 label）→ 后端
        拒绝时按钮就停在了切不过去的周期上（用户 2026-11-22 实测 ✗）。
        这里推一个 `cycle` 补丁，前端用 `adoptCellCycle()`（**不回传后端**）纠正 ✓
        """
        cycles = list((info.get('layout') or {}).get('cycles') or [])
        current = 0
        if 0 <= int(cell) < len(cycles):
            current = int(cycles[int(cell)] or 0)
        if not current:
            current = int(info.get('cycle') or 0) or 60
        patch = {'type': 'cycle', 'symbol': tab, 'cell': int(cell),
                 'cycle': current}
        if page:
            patch['page'] = str(page)
        self.push(patch)


    def _push_all_sim_positions(self) -> None:
        """本地图表 + 回放里的持仓线一起刷（重置 / 改设置后用 ✓）"""
        # ★ 多布局：每个已加载的本地 CSV 都推一次（不能只推当前格）
        seen = set()
        for cell_name in ((getattr(self, '_local_cell_names', {}) or {})
                          .values()):
            name = str(cell_name or '')
            if name and name not in seen:
                seen.add(name)
                self._push_sim_position(name, local=True)
        last = str(getattr(self, 'last_symbol', '') or '')
        if last and last not in seen:
            self._push_sim_position(last, local=True)
        for symbol in list(self.replay_symbols)[:4]:
            self._push_sim_position(symbol)

    def _push_sim_accounts(self) -> None:
        """把模拟账户余额 / 持仓推到「本地图表」和「回放」的账户页 ✓"""
        sim = self.local_sim()
        self.push(sim.payload(str(getattr(self, 'last_symbol', '') or '')))
        for symbol in list(self.replay_symbols)[:4]:
            try:
                self.push(self.replay_account_payload(symbol))
            except Exception:                                    # noqa: BLE001
                continue

