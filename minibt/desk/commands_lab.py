# -*- coding: utf-8 -*-
"""策略实验室 / 研究平台命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from . import protocol as _protocol

__all__ = ['LabCommands']


class LabCommands:
    COMMANDS = {
        'lab': '_on_lab',
        'lab_factor': '_on_lab_factor',
        'lab_factor_corr': '_on_lab_factor_corr',
        'lab_factor_combine': '_on_lab_factor_combine',
        'lab_allocation': '_on_lab_allocation',
        'lab_signal_study': '_on_lab_signal_study',
        'lab_apply_run': '_on_lab_apply_run',
        'lab_notebook': '_on_lab_notebook',
        'lab_candidates': '_on_lab_candidates',
        'lab_templates': '_on_lab_templates',
        'lab_report': '_on_lab_report',
        'lab_gpg': '_on_lab_gpg',
        'lab_reproduce': '_on_lab_reproduce',
        'lab_batch': '_on_lab_batch',
        'lab_columns': '_on_lab_columns',
        'lab_indicator_catalog': '_on_lab_indicator_catalog',
        'lab_indicator_probe': '_on_lab_indicator_probe',
        'lab_local_data': '_on_lab_local_data',
        'lab_job_start': '_on_lab_job_start',
        'lab_job_status': '_on_lab_job_status',
        'lab_job_cancel': '_on_lab_job_cancel',
        'lab_job_queue': '_on_lab_job_queue',
        'lab_contract_info': '_on_lab_contract_info',
        'lab_local_tdx': '_on_lab_local_tdx',
        'lab_overfit': '_on_lab_overfit',
        'lab_scan': '_on_lab_scan',
        'lab_walkforward': '_on_lab_walkforward',
        'lab_lookahead': '_on_lab_lookahead',
        'lab_snapshot': '_on_lab_snapshot',
        'lab_gate': '_on_lab_gate',
        'lab_pipeline': '_on_lab_pipeline',
        'lab_ledger': '_on_lab_ledger',
        'lab_wizard': '_on_lab_wizard',
        'lab_charts': '_on_lab_charts',
        'lab_analyze': '_on_lab_analyze',
        'lab_summary': '_on_lab_summary',
        'lab_strategy_backtest': '_on_lab_strategy_backtest',
        'lab_strategy_optimize': '_on_lab_strategy_optimize',
        'lab_accounts': '_on_lab_accounts',
        'lab_account_capital': '_on_lab_account_capital',
        'lab_roll': '_on_lab_roll',
        'lab_library': '_on_lab_library',
        'lab_signal': '_on_lab_signal',
        'lab_optimize_options': '_on_lab_optimize_options',
        'lab_verdict': '_on_lab_verdict',
        'lab_portfolio': '_on_lab_portfolio',
        'lab_workflow': '_on_lab_workflow',
        'research': '_on_research',
        'research_start': '_on_research_start',
        'research_cancel': '_on_research_cancel',
        'research_report': '_on_research_report',
        'research_delete': '_on_research_delete',
    }

    def lab_endpoints(self) -> list[dict[str, Any]]:
        """策略实验室端点清单（`minibt desk --check` / REST 共用 ✓）

        只读 ``minibt.desk.lab_api`` 的端点表，**不加载数据、不跑回测**，
        所以可以在不启动窗口的情况下调用 ✓
        """
        from . import lab_api
        return lab_api.describe()


    def _lab_call(self, name: str, payload) -> dict[str, Any]:
        """统一桥接：``lab_api.dispatch`` → 推补丁 → 返回 ``{ok, ...}`` ✓

        返回 dict 而不是 None：REST / headless / 测试都能直接拿结果，
        前端则从 ``{'type': 'lab', 'cmd', 'result'}`` 补丁里取 ✓
        """
        from . import lab_api
        try:
            data = lab_api.dispatch(name, payload or {})
        except Exception as error:                               # noqa: BLE001
            message = f'{type(error).__name__}: {error}'
            self.push_log(f'[lab] {name} 失败：{message}', 'warning')
            try:
                self.push(_protocol.patch_toast(
                    f'策略实验室：{message}', 'warning'))
                # 让 LabPage 关掉等待遮罩（否则异常时进度框会一直卡住 ✗）
                self.push({'type': 'lab', 'cmd': name,
                           'result': {'error': message}})
            except Exception:                                    # noqa: BLE001
                ...
            return {'ok': False, 'cmd': name, 'error': message}
        self.push({'type': 'lab', 'cmd': name, 'result': data})
        return {'ok': True, 'cmd': name, 'data': data}


    def _on_lab(self, payload=None) -> dict[str, Any]:
        """实验室总览（端点 + 流水线状态 + 台账条数 ✓）"""
        from . import lab_api
        try:
            data = lab_api.overview(payload or {})
        except Exception as error:                               # noqa: BLE001
            message = f'{type(error).__name__}: {error}'
            self.push_log(f'[lab] 总览失败：{message}', 'warning')
            return {'ok': False, 'cmd': 'lab', 'error': message}
        self.push({'type': 'lab', 'cmd': 'lab', 'result': data})
        return {'ok': True, 'cmd': 'lab', 'data': data}


    def _on_lab_factor(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_factor', payload)


    def _on_lab_factor_corr(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_factor_corr', payload)


    def _on_lab_factor_combine(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_factor_combine', payload)


    def _on_lab_allocation(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_allocation', payload)


    def _on_lab_signal_study(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_signal_study', payload)


    def _on_lab_apply_run(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_apply_run', payload)


    def _on_lab_notebook(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_notebook', payload)


    def _on_lab_candidates(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_candidates', payload)


    def _on_lab_templates(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_templates', payload)


    def _on_lab_report(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_report', payload)


    def _on_lab_gpg(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_gpg', payload)


    def _on_lab_reproduce(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_reproduce', payload)


    def _on_lab_batch(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_batch', payload)


    def _on_lab_columns(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_columns', payload)


    def _on_lab_indicator_catalog(self, payload) -> dict[str, Any]:
        """因子页「更多指标和策略」：内置指标目录 ✓"""
        return self._lab_call('lab_indicator_catalog', payload)


    def _on_lab_indicator_probe(self, payload) -> dict[str, Any]:
        """先算一次指标：IndSeries / IndFrame + Line 列表 ✓"""
        return self._lab_call('lab_indicator_probe', payload)


    def _on_lab_local_data(self, payload) -> dict[str, Any]:
        """本地图表 CSV 列表（因子图表的多合约选择器 ✓）"""
        return self._lab_call('lab_local_data', payload)


    def _on_lab_job_start(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_job_start', payload)


    def _append_gpg_log(self, text: str) -> None:
        try:
            from .lab_api import default_root
            path = Path(default_root()) / 'gpg.log'
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('a', encoding='utf-8') as handle:
                handle.write(f'{datetime.now().isoformat(timespec="seconds")} '
                             f'{text}\n')
        except OSError:
            pass


    def _on_lab_job_status(self, payload) -> dict[str, Any]:
        response = self._lab_call('lab_job_status', payload)
        data = (response or {}).get('data') or {}
        if data.get('status') in ('failed', 'cancelled'):
            stage = str(data.get('stage') or '')
            logged = getattr(self, '_lab_job_logged', None)
            if logged is None:
                logged = self._lab_job_logged = set()
            marker = f"{data.get('name')}:{data.get('id')}:{data.get('status')}"
            if marker not in logged:
                logged.add(marker)
                lines = []
                for step in (data.get('stages') or []):
                    line = (f"[lab] stage {step.get('stage') or ''} "
                            f"{float(step.get('progress') or 0):.0f}%")
                    lines.append(line)
                    self.push_log(line, 'warning')
                if data.get('name') == 'lab_gpg':
                    for line in lines:
                        self._append_gpg_log('[WARN] ' + line)
            error = str(data.get('error') or '')
            if len(error) > 600:
                error = error[:600] + '…'
            final = (f"[lab] 后台任务 {data.get('name') or ''} "
                     f"{data.get('status')}: {stage} {error}")
            self.push_log(final, 'warning')
            if data.get('name') == 'lab_gpg':
                self._append_gpg_log('[ERROR] ' + final)
        return response


    def _on_lab_job_cancel(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_job_cancel', payload)


    def _on_lab_job_queue(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_job_queue', payload)


    def _on_lab_contract_info(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_contract_info', payload)


    def _on_lab_local_tdx(self, payload) -> dict[str, Any]:
        """通达信日线 / 5 分钟 / 1 分钟分页列表 ✓"""
        return self._lab_call('lab_local_tdx', payload)


    def _on_lab_overfit(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_overfit', payload)


    def _on_lab_scan(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_scan', payload)


    def _on_lab_walkforward(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_walkforward', payload)


    def _on_lab_lookahead(self, payload) -> dict[str, Any]:
        """截断重跑对照：检查策略代码未来函数 ✓"""
        return self._lab_call('lab_lookahead', payload)


    def _on_lab_snapshot(self, payload) -> dict[str, Any]:
        """不可变研究快照库：发布 / 查询 / pin / 删除影响 ✓"""
        return self._lab_call('lab_snapshot', payload)


    def _on_lab_gate(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_gate', payload)


    def _on_lab_pipeline(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_pipeline', payload)


    def _on_lab_ledger(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_ledger', payload)


    def _on_lab_wizard(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_wizard', payload)


    def _on_lab_charts(self, payload) -> dict[str, Any]:
        """面板因子图表（生成 HTML 文件，前端 iframe 装载 ✓）"""
        return self._lab_call('lab_charts', payload)


    def _on_lab_analyze(self, payload) -> dict[str, Any]:
        """合并因子分析：多合约 × 多因子 × 多持有期 ✓"""
        return self._lab_call('lab_analyze', payload)


    def _on_lab_summary(self, payload) -> dict[str, Any]:
        """合约 × 因子 × 分组累计收益汇总图 ✓"""
        return self._lab_call('lab_summary', payload)


    def _on_lab_strategy_backtest(self, payload) -> dict[str, Any]:
        """因子 → 生成 Strategy → Bt 回测 ✓"""
        return self._lab_call('lab_strategy_backtest', payload)


    def _on_lab_strategy_optimize(self, payload) -> dict[str, Any]:
        """生成指标信号 → signal_backtest 参数优化 ✓"""
        return self._lab_call('lab_strategy_optimize', payload)


    def _on_lab_accounts(self, payload) -> dict[str, Any]:
        result = {'items': self.account_catalog(),
                  'history': self._account_equity_history()}
        self.push({'type': 'lab', 'cmd': 'lab_accounts', 'result': result})
        return {'ok': True, 'data': result}


    def _account_equity_file(self):
        from .lab_api import default_root
        folder = Path(default_root())
        folder.mkdir(parents=True, exist_ok=True)
        return folder / 'account_equity.json'


    def _account_equity_history(self, limit: int = 2000) -> list[dict]:
        path = self._account_equity_file()
        if not path.is_file():
            return []
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            return list(data[-limit:]) if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []


    def _record_account_equity(self, rows: list[dict]) -> list[dict]:
        """账户资金采样写盘（同一时间戳只保留一份）✓"""
        clean = [{'key': str(row.get('key') or row.get('label') or ''),
                  'label': str(row.get('label') or row.get('key') or ''),
                  'balance': row.get('balance'),
                  'available': row.get('available')} for row in rows]
        if not clean:
            return self._account_equity_history()
        path = self._account_equity_file()
        history = self._account_equity_history(limit=5000)
        history.append({'time': datetime.now().isoformat(timespec='seconds'),
                        'accounts': clean})
        history = history[-2000:]
        try:
            path.write_text(json.dumps(history, ensure_ascii=False, indent=2,
                                       default=str), encoding='utf-8')
        except OSError:
            pass
        return history


    def _on_lab_account_capital(self, payload) -> dict[str, Any]:
        if (payload or {}).get('all'):
            rows = []
            balance = 0.0
            available = 0.0
            for item in self.account_catalog():
                key = str(item.get('key') or '')
                data = self.account_payload(limit=1, key=key)
                values = (data.get('values') or {}) if isinstance(
                    data, dict) else {}
                row = {
                    'key': key, 'label': item.get('label') or key,
                    'balance': values.get('balance'),
                    'available': values.get('available'),
                }
                rows.append(row)
                if isinstance(row['balance'], (int, float)):
                    balance += float(row['balance'])
                if isinstance(row['available'], (int, float)):
                    available += float(row['available'])
            result = {'balance': balance, 'available': available,
                      'label': '全部账户', 'accounts': rows,
                      'history': self._record_account_equity(rows)}
        else:
            data = self.account_payload(
                limit=1, key=str((payload or {}).get('key') or ''))
            values = (data.get('values') or {}) if isinstance(data, dict) else {}
            result = {
                'balance': values.get('balance'),
                'available': values.get('available'),
                'label': (data.get('label') if isinstance(data, dict) else '') or '',
                'empty': bool(data.get('empty')) if isinstance(data, dict) else True,
            }
            row = {'key': str((payload or {}).get('key') or ''),
                   'label': result['label'] or '账户',
                   'balance': result['balance'],
                   'available': result['available']}
            result['history'] = self._record_account_equity([row])
        self.push({'type': 'lab', 'cmd': 'lab_account_capital',
                   'result': result})
        return {'ok': True, 'data': result}


    def _on_lab_roll(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_roll', payload)


    def _on_lab_library(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_library', payload)


    def _on_lab_signal(self, payload) -> dict[str, Any]:
        return self._lab_call('lab_signal', payload)


    def _on_lab_optimize_options(self, payload) -> dict[str, Any]:
        """OPTTargetType / sampler / pruner 候选 ✓"""
        return self._lab_call('lab_optimize_options', payload)


    def _on_lab_verdict(self, payload) -> dict[str, Any]:
        """回测 / DSR / PBO / 扫描 / WF 的综合门槛判定 ✓"""
        return self._lab_call('lab_verdict', payload)


    def _on_lab_portfolio(self, payload) -> dict[str, Any]:
        """组合回测（TopkDropout → 指标 / 图 7 / 台账 ✓）"""
        return self._lab_call('lab_portfolio', payload)


    def _on_lab_workflow(self, payload) -> dict[str, Any]:
        """工作流（qrun-lite：配置 → 产物 / 图表 / 台账 ✓）"""
        return self._lab_call('lab_workflow', payload)


    def lab_chart_html(self, key: str, chart: str) -> str:
        """``/lab_chart?key=&chart=`` 用（浏览器壳 iframe ✓）"""
        from . import lab_api
        return lab_api.chart_html(key, chart)


    def _on_research(self, payload=None) -> None:
        lab = self.research_view()
        if lab is not None:
            self.push(lab.snapshot())


    def _on_research_start(self, payload) -> None:
        lab = self.research_view()
        if lab is None:
            self.push(_protocol.patch_toast('研究平台不可用', 'warning'))
            return
        lab.start(payload or {})
        self.push(_protocol.patch_toast('研究任务已开始', 'info'))


    def _on_research_cancel(self, payload=None) -> None:
        lab = self.research_view()
        if lab is not None:
            lab.cancel()
            self.push(_protocol.patch_toast('已请求取消（当前窗口结束后停止）',
                                            'info'))


    def _on_research_report(self, payload) -> None:
        lab = self.research_view()
        if lab is None:
            return
        try:
            path = lab.report(int((payload or {}).get('experiment') or 0),
                              str((payload or {}).get('path') or ''))
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'导出报告失败：{error}',
                                            'warning'))
            return
        self.push_log(f'研究报告已导出：{path}', 'success')
        self.push(_protocol.patch_toast(
            f'报告已导出：{os.path.basename(path)}', 'success',
            actions=[{'label': '打开文件', 'cmd': 'open_export',
                      'payload': {'path': path}},
                     {'label': '打开文件夹', 'cmd': 'open_export',
                      'payload': {'path': path, 'folder': True}}],
            detail=path))
        self.push(lab.snapshot())


    def _on_research_delete(self, payload) -> None:
        lab = self.research_view()
        if lab is None:
            return
        ok = lab.store.delete(int((payload or {}).get('experiment') or 0))
        self.push(_protocol.patch_toast('实验已删除' if ok else '实验不存在',
                                        'info' if ok else 'warning'))
        self.push(lab.snapshot())

