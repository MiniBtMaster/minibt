# -*- coding: utf-8 -*-
"""交易工作台命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import os
import time

from . import protocol as _protocol

__all__ = ['WorkbenchCommands']


class WorkbenchCommands:
    COMMANDS = {
        'workbench': '_on_workbench',
        'workbench_submit': '_on_workbench_submit',
        'workbench_cancel': '_on_workbench_cancel',
        'workbench_modify': '_on_workbench_modify',
        'workbench_close_partial': '_on_workbench_close_partial',
        'workbench_limits': '_on_workbench_limits',
        'workbench_conditional_cancel': '_on_workbench_conditional_cancel',
        'workbench_reconcile': '_on_workbench_reconcile',
        'workbench_export': '_on_workbench_export',
    }

    def _on_workbench(self, payload=None) -> None:
        """打开「交易工作台」：推一次完整快照 ✓"""
        self._push_workbench()


    def _on_workbench_submit(self, payload) -> None:
        """订单票下单（市价 / 限价 / 止损 / 条件单）✓"""
        bench = self.workbench_view()
        if bench is None:
            self.push(_protocol.patch_toast('交易工作台不可用', 'warning'))
            return
        result = bench.submit(payload or {})
        self.push(_protocol.patch_toast(
            str(result.get('text') or ''),
            'success' if result.get('ok') else 'warning'))
        self.push(bench.snapshot())
        symbol = str((payload or {}).get('symbol') or '')
        self.push(self._account_patch(symbol))
        if symbol:
            self._push_orders(symbol)


    def _on_workbench_cancel(self, payload) -> None:
        payload = payload or {}
        bench = self.workbench_view()
        if bench is None:
            return
        result = bench.cancel(str(payload.get('order_id') or ''),
                              str(payload.get('symbol') or ''),
                              all_orders=bool(payload.get('all')),
                              local_id=int(payload.get('id') or 0))
        self.push(_protocol.patch_toast(
            str(result.get('text') or ''),
            'success' if result.get('ok') else 'warning'))
        self.push(bench.snapshot())
        self._push_tab_orders(str(payload.get('symbol') or ''))


    def _on_workbench_modify(self, payload) -> None:
        bench = self.workbench_view()
        if bench is None:
            return
        result = bench.modify(payload or {})
        self.push(_protocol.patch_toast(
            str(result.get('text') or ''),
            'success' if result.get('ok') else 'warning'))
        self.push(bench.snapshot())


    def _on_workbench_close_partial(self, payload) -> None:
        bench = self.workbench_view()
        if bench is None:
            return
        result = bench.close_partial(payload or {})
        self.push(_protocol.patch_toast(
            str(result.get('text') or ''),
            'success' if result.get('ok') else 'warning'))
        self.push(bench.snapshot())
        self.push(self.account_payload(
            symbol=str((payload or {}).get('symbol') or '')))


    def _on_workbench_limits(self, payload) -> None:
        bench = self.workbench_view()
        if bench is None:
            return
        limits = bench.configure((payload or {}).get('limits') or payload)
        self.push(bench.snapshot())
        self.push(_protocol.patch_toast(
            '风控已更新（' + ('启用' if limits.get('enabled') else '未启用')
            + '）', 'success'))


    def _on_workbench_conditional_cancel(self, payload) -> None:
        bench = self.workbench_view()
        if bench is None:
            return
        cond_id = str((payload or {}).get('id') or '')
        removed = bench.cancel_conditional(cond_id)
        self.push(_protocol.patch_toast(
            '已撤销条件单' if removed else '找不到这个条件单',
            'info' if removed else 'warning'))
        self.push(bench.snapshot())


    def _on_workbench_reconcile(self, payload=None) -> None:
        bench = self.workbench_view()
        if bench is None:
            return
        result = bench.reconcile()
        self.push(bench.snapshot())
        self.push(_protocol.patch_toast(
            f"对账：本地 {result.get('local_open')} / 券商 "
            f"{result.get('broker_open')} / 差异 "
            f"{len(result.get('missing') or []) + len(result.get('extra') or [])}",
            'success' if result.get('ok') else 'warning'))


    def _on_workbench_export(self, payload=None) -> None:
        bench = self.workbench_view()
        if bench is None:
            return
        table = 'audit' if str((payload or {}).get('table')) == 'audit' \
            else 'orders'
        name = f'workbench_{table}_{time.strftime("%Y%m%d_%H%M%S")}.csv'
        path = bench.store.export_csv(os.path.join(self._export_dir(), name),
                                      table=table)
        self.push_log(f'工作台 {table} 已导出：{path}', 'success')
        self.push(_protocol.patch_toast(
            f'已导出 {table}：{os.path.basename(path)}', 'success',
            actions=[{'label': '打开文件', 'cmd': 'open_export',
                      'payload': {'path': path}},
                     {'label': '打开文件夹', 'cmd': 'open_export',
                      'payload': {'path': path, 'folder': True}}],
            detail=path))

    def workbench_view(self):
        """交易工作台（惰性；失败 → None ✓）"""
        if self._workbench is None:
            try:
                from .workbench import Workbench
                self._workbench = Workbench(self)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 交易工作台不可用: {error!r}')
                return None
        return self._workbench


    def research_view(self):
        """策略研究平台（惰性；失败 → None ✓）"""
        if self._research is None:
            try:
                from .research import ResearchLab
                self._research = ResearchLab(self)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 研究平台不可用: {error!r}')
                return None
        return self._research

