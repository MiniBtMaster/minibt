# -*- coding: utf-8 -*-
"""``BacktestResult``：稳定的回测结果对象（P1-1）。

旧接口（``Bt().run()``、``strategy.profits/results/stats``）保持不变；
本模块只提供新入口，内部从现有 Strategy / BtAccount 结果提取。
"""
from __future__ import annotations

import hashlib
import html as _html
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

__all__ = ['BacktestResult', 'build_backtest_result']

_EMPTY_TRADES_COLUMNS = [
    'symbol', 'open_index', 'close_index', 'open_time', 'close_time',
    'side', 'size', 'pnl',
]


def _as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (list, tuple)):
        return list(value)
    try:
        return list(value)
    except TypeError:
        return []


def _state_machine_trades(positions, cum_profits, sizes,
                          index=None, symbol: str = '') -> list[dict]:
    """按仓位方向状态机还原开/平/反手交易（与报告交易次数口径一致）✓"""
    positions = _as_list(positions)
    cum_profits = _as_list(cum_profits)
    sizes = _as_list(sizes)
    count = min(len(positions), len(cum_profits))
    trades: list[dict] = []
    prev_pos = 0
    entry_idx = None
    entry_cum = 0.0
    prev_cum = 0.0
    entry_size = 0.0

    def _time_at(i):
        if index is None or i is None or i >= len(index):
            return None
        try:
            return str(index[i])
        except Exception:                                        # noqa: BLE001
            return None

    def _close(at_idx, size_value):
        pnl = float(cum_profits[at_idx] - entry_cum)
        trades.append({
            'symbol': symbol,
            'open_index': entry_idx,
            'close_index': at_idx,
            'open_time': _time_at(entry_idx),
            'close_time': _time_at(at_idx),
            'side': 'long' if prev_pos > 0 else 'short',
            'size': abs(float(size_value)),
            'pnl': pnl,
        })

    for i in range(count):
        pos = int(positions[i] or 0)
        pos_sign = 1 if pos > 0 else (-1 if pos < 0 else 0)
        size_i = sizes[i] if i < len(sizes) else 0
        cum_i = float(cum_profits[i] or 0.0)
        if prev_pos == 0 and pos_sign != 0:
            entry_idx = i
            entry_cum = prev_cum
            entry_size = abs(float(size_i or 0.0))
        elif prev_pos != 0 and pos_sign == 0:
            if entry_idx is not None:
                _close(i, size_i if abs(float(size_i or 0.0)) > 0 else entry_size)
        elif prev_pos != 0 and pos_sign != 0 and pos_sign != prev_pos:
            if entry_idx is not None:
                _close(i, entry_size)
            entry_idx = i
            entry_cum = prev_cum
            entry_size = abs(float(size_i or 0.0))
        prev_pos = pos_sign
        prev_cum = cum_i
    return trades


def _extract_history_frames(strategy) -> list[tuple[str, pd.DataFrame]]:
    """从 Broker history 或 strategy._results 提取每个合约的历史表 ✓"""
    frames: list[tuple[str, pd.DataFrame]] = []
    account = getattr(strategy, '_account', None)
    brokers = list(getattr(account, 'brokers', None) or [])
    for position, broker in enumerate(brokers):
        queue = getattr(getattr(broker, 'history_queue', None), 'queue', None)
        cols = list(getattr(broker, 'cols', None) or [
            'total_profit', 'positions', 'sizes', 'float_profits',
            'cum_profits', 'total_fee'])
        if queue:
            try:
                frame = pd.DataFrame(list(queue), columns=cols)
            except Exception:                                    # noqa: BLE001
                frame = pd.DataFrame()
        else:
            frame = pd.DataFrame(columns=cols)
        symbol = str(getattr(broker, 'symbol', '') or position)
        frames.append((symbol, frame))
    if frames and any(len(frame) for _name, frame in frames):
        return frames
    # from_signals（Cython）模式不经过 Broker → 使用 strategy._results
    results = list(getattr(strategy, '_results', None) or [])
    out: list[tuple[str, pd.DataFrame]] = []
    for position, result in enumerate(results):
        if isinstance(result, pd.DataFrame):
            out.append((str(position), result.copy()))
    return out


def _extract_trades(strategy, history_frames) -> pd.DataFrame:
    equity = getattr(strategy, 'profits', None)
    index = equity.index if isinstance(equity, pd.Series) else None
    rows: list[dict] = []
    for symbol, frame in history_frames:
        if frame is None or not len(frame):
            continue
        positions = frame['positions'] if 'positions' in frame.columns else []
        cum = frame['cum_profits'] if 'cum_profits' in frame.columns else []
        sizes = frame['sizes'] if 'sizes' in frame.columns else []
        rows.extend(_state_machine_trades(positions, cum, sizes,
                                          index=index, symbol=symbol))
    if not rows:
        return pd.DataFrame(columns=_EMPTY_TRADES_COLUMNS)
    return pd.DataFrame(rows, columns=_EMPTY_TRADES_COLUMNS)


def _extract_positions(history_frames) -> pd.DataFrame:
    frames = [(name, frame) for name, frame in history_frames
              if frame is not None and len(frame)]
    if not frames:
        return pd.DataFrame()
    if len(frames) == 1:
        return frames[0][1].copy()
    out = []
    for name, frame in frames:
        item = frame.copy()
        item.insert(0, 'contract', name)
        out.append(item)
    return pd.concat(out, ignore_index=True)


def _data_fingerprint(strategy) -> str:
    try:
        from ..data.catalog import fingerprint_dataframe
    except Exception:                                            # noqa: BLE001
        return ''
    datasets = getattr(strategy, '_btklinedataset', None) or {}
    digest = hashlib.sha256()
    try:
        items = list(datasets.items())
    except Exception:                                            # noqa: BLE001
        return ''
    for key, kline in items:
        try:
            frame = getattr(kline, 'pandas_object', None)
            if frame is None:
                frame = getattr(kline, '_df', None)
            if frame is None:
                continue
            digest.update(str(key).encode('utf-8'))
            digest.update(fingerprint_dataframe(frame).encode('utf-8'))
        except Exception:                                        # noqa: BLE001
            continue
    return ('sha256:' + digest.hexdigest()) if items else ''


@dataclass
class BacktestResult:
    """稳定的回测结果数据对象（``Bt().run()`` 仍返回 ``Bt``）。"""
    equity: pd.Series
    trades: pd.DataFrame
    positions: pd.DataFrame
    metrics: dict[str, float] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    data_fingerprint: str = ''
    strategy_name: str = ''
    bars: int = 0
    timings: dict[str, float] = field(default_factory=dict)
    lookahead: dict | None = None
    data_meta: dict | None = None
    strategy: Any = field(default=None, repr=False, compare=False)

    @property
    def final_equity(self) -> float:
        try:
            return float(self.equity.iloc[-1])
        except Exception:                                        # noqa: BLE001
            return 0.0

    @property
    def profit(self) -> float:
        try:
            return float(self.equity.iloc[-1] - self.equity.iloc[0])
        except Exception:                                        # noqa: BLE001
            return 0.0

    @property
    def trade_count(self) -> int:
        return int(len(self.trades))

    def to_json(self, path: str | None = None, indent: int | None = 2) -> str:
        import json
        from pathlib import Path as _Path
        text = json.dumps(self.to_dict(), ensure_ascii=False,
                          allow_nan=False, indent=indent)
        if path:
            _Path(path).write_text(text, encoding='utf-8')
        return text

    def summary(self) -> dict:
        return {
            'strategy': self.strategy_name,
            'bars': self.bars,
            'final_equity': round(self.final_equity, 6),
            'profit': round(self.profit, 6),
            'trade_count': self.trade_count,
            'metrics': {key: round(float(value), 8)
                        for key, value in self.metrics.items()},
            'params': dict(self.params),
            'data_fingerprint': self.data_fingerprint,
            'timings': dict(self.timings),
            'result_fingerprint': self.reproducibility()['result_fingerprint'],
        }

    def to_dict(self) -> dict:
        return {
            'strategy_name': self.strategy_name,
            'bars': self.bars,
            'final_equity': self.final_equity,
            'profit': self.profit,
            'trade_count': self.trade_count,
            'metrics': dict(self.metrics),
            'params': dict(self.params),
            'data_fingerprint': self.data_fingerprint,
            'timings': dict(self.timings),
            'result_fingerprint': self.reproducibility()['result_fingerprint'],
            **({'lookahead': dict(self.lookahead)}
               if self.lookahead is not None else {}),
            **({'data_meta': dict(self.data_meta)}
               if self.data_meta is not None else {}),
        }

    @classmethod
    def from_strategy(cls, strategy, **kwargs):
        """从已完成回测的策略实例构建结果对象 ✓"""
        return build_backtest_result(strategy, **kwargs)

    def reproducibility(self, *, lookahead: dict | None = None,
                        data_meta: dict | None = None) -> dict:
        """构建可复现清单（参数 / 数据指纹 / 结果指纹 / 可选 lookahead/data_meta）✓"""
        from ..experiment import build_repro_manifest
        return build_repro_manifest(
            self, lookahead=(lookahead if lookahead is not None
                             else self.lookahead),
            data_meta=(data_meta if data_meta is not None
                       else self.data_meta))

    def verify_repro(self, manifest: dict) -> dict:
        from ..experiment import verify_repro_manifest
        return verify_repro_manifest(manifest, self)

    def verify_repro_file(self, path) -> dict:
        from ..experiment import verify_repro_manifest_file
        return verify_repro_manifest_file(path, self)

    def save_repro(self, path, *, lookahead: dict | None = None,
                   data_meta: dict | None = None) -> str:
        from ..experiment import write_repro_manifest
        manifest = self.reproducibility(lookahead=lookahead,
                                        data_meta=data_meta)
        return write_repro_manifest(manifest, path)

    @property
    def chart_model(self):
        """便捷属性：从本结果提取 ``ChartModel``（等价 ``to_chart_model()``）✓"""
        return self.to_chart_model()

    def to_chart_model(self, *, version: str = '1'):
        """从本结果的策略实例提取 ``ChartModel``（若结果未保留策略返回 None）✓"""
        if self.strategy is None:
            return None
        from ..viz.extract import extract_chart_model
        return extract_chart_model(self.strategy, version=version)

    def to_pylightcharts_payload(self, *, version: str = '1') -> dict | None:
        model = self.to_chart_model(version=version)
        if model is None:
            return None
        from ..viz.pylightcharts_adapter import to_pylightcharts_payload
        return to_pylightcharts_payload(model)

    def to_bokeh_payload(self, *, version: str = '1') -> dict | None:
        model = self.to_chart_model(version=version)
        if model is None:
            return None
        from ..viz.bokeh_adapter import to_bokeh_payload
        return to_bokeh_payload(model)

    def to_bokeh_figure(self, *, width: int = 900, height: int = 420,
                        version: str = '1'):
        model = self.to_chart_model(version=version)
        if model is None:
            return None
        from ..viz.bokeh_adapter import to_bokeh_figure
        return to_bokeh_figure(model, width=width, height=height)

    def to_bokeh_tabs(self, **kwargs):
        """用现有 Bokeh 回测图链路渲染本结果（延迟导入 bokeh）✓"""
        if self.strategy is None:
            raise ValueError('BacktestResult 未保留 strategy 实例')
        from ..strategy.bokeh_plot import plot_result
        return plot_result(self, **kwargs)

    def report(self, path: str | None = None) -> str:
        """``to_html`` 的语义化别名 ✓"""
        return self.to_html(path)

    def save(self, path, *, format: str | None = None) -> str:
        """按扩展名/format 保存结果（``json`` / ``html`` / ``md``）✓"""
        target = str(path)
        fmt = str(format or '').strip().lower()
        if not fmt:
            ext = target.rsplit('.', 1)[-1].lower() if '.' in target else ''
            if ext in ('html', 'htm'):
                fmt = 'html'
            elif ext in ('md', 'markdown'):
                fmt = 'markdown'
            else:
                fmt = 'json'
        if fmt in ('html', 'htm'):
            return self.to_html(target)
        if fmt in ('md', 'markdown'):
            from pathlib import Path as _Path
            text = self.to_markdown()
            _Path(target).write_text(text, encoding='utf-8')
            return text
        return self.to_json(target)

    def to_markdown(self) -> str:
        """生成轻量 Markdown 摘要（适合日志 / 文档 / PR 评论）✓"""
        title = f'{self.strategy_name or "Strategy"} Backtest Result'
        lines = [
            f'# {title}',
            '',
            f'- bars: {self.bars}',
            f'- final_equity: {self.final_equity:.6g}',
            f'- profit: {self.profit:.6g}',
            f'- trades: {self.trade_count}',
            f'- data_fingerprint: `{self.data_fingerprint}`',
            '',
        ]
        if self.metrics:
            lines += ['## Metrics', '', '| metric | value |', '|---|---:|']
            for key, value in sorted(self.metrics.items()):
                lines.append(f'| {key} | {float(value):.6g} |')
            lines.append('')
        if self.params:
            lines += ['## Params', '', '| param | value |', '|---|---|']
            for key, value in sorted(self.params.items()):
                lines.append(f'| {key} | {value} |')
            lines.append('')
        if isinstance(self.data_meta, dict):
            contracts = list(self.data_meta.get('contracts') or [])
            if contracts:
                rows = sum(int(item.get('rows') or 0) for item in contracts
                           if isinstance(item, dict))
                lines += ['## Data', '',
                          f'- contracts: {len(contracts)}',
                          f'- rows: {rows}']
                meta_fp = self.data_meta.get('fingerprint')
                if meta_fp:
                    lines.append(f'- fingerprint: `{meta_fp}`')
                if self.data_meta.get('as_of') is not None:
                    lines.append(f"- as_of: {self.data_meta.get('as_of')}")
                for item in contracts:
                    if not isinstance(item, dict):
                        continue
                    symbol = item.get('symbol') or '?'
                    chunk = f"- {symbol}: {item.get('rows', 0)} rows"
                    if item.get('start') or item.get('end'):
                        chunk += (f" ({item.get('start', '?')} → "
                                  f"{item.get('end', '?')})")
                    lines.append(chunk)
                lines.append('')
        if isinstance(self.lookahead, dict) and self.lookahead.get('status'):
            lines += ['## Lookahead', '',
                      f"- status: {self.lookahead.get('status')}"]
            if self.lookahead.get('scope'):
                lines.append(f"- scope: {self.lookahead.get('scope')}")
            findings = self.lookahead.get('findings')
            if isinstance(findings, (list, tuple, dict)):
                lines.append(f'- findings: {len(findings)}')
            lines.append('')
        return '\n'.join(lines).rstrip() + '\n'

    def to_html(self, path: str | None = None) -> str:
        """生成轻量 HTML 报告（不依赖 quantstats / matplotlib）✓"""
        title = f'{self.strategy_name or "Strategy"} Backtest Result'
        metric_rows = ''.join(
            f'<tr><td>{_html.escape(str(key))}</td>'
            f'<td>{float(value):.6g}</td></tr>'
            for key, value in sorted(self.metrics.items()))
        if len(self.trades):
            trades = self.trades.copy()
            trades_html = trades.to_html(index=False, border=0,
                                         float_format=lambda v: f'{v:.6g}')
        else:
            trades_html = '<p>（无成交）</p>'
        lookahead_html = ''
        if isinstance(self.lookahead, dict) and self.lookahead.get('status'):
            lookahead_html = (
                f'<p>lookahead: <code>'
                f'{_html.escape(str(self.lookahead.get("status")))}'
                f'</code></p>')
        data_meta_html = ''
        if isinstance(self.data_meta, dict):
            contracts = list(self.data_meta.get('contracts') or [])
            if contracts:
                rows = sum(int(item.get('rows') or 0) for item in contracts
                           if isinstance(item, dict))
                extra = ''
                meta_fp = self.data_meta.get('fingerprint')
                if meta_fp:
                    extra = f' / fingerprint {_html.escape(str(meta_fp))}'
                as_of = self.data_meta.get('as_of')
                if as_of is not None:
                    extra += f' / as_of {_html.escape(str(as_of))}'
                data_meta_html = (
                    f'<p>data_meta: {len(contracts)} contracts / '
                    f'{rows} rows{extra}</p>')
        params_html = ''
        if self.params:
            param_rows = ''.join(
                f'<tr><td>{_html.escape(str(key))}</td>'
                f'<td>{_html.escape(str(value))}</td></tr>'
                for key, value in sorted(self.params.items()))
            params_html = f'<h2>Params</h2><table>{param_rows}</table>'
        timings_html = ''
        if self.timings:
            timing_rows = ''.join(
                f'<tr><td>{_html.escape(str(key))}</td>'
                f'<td>{float(value):.3f} ms</td></tr>'
                for key, value in self.timings.items())
            timings_html = f'<h2>Timings</h2><table>{timing_rows}</table>'
        body = f'''<!doctype html>
<html><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,Arial,sans-serif;margin:24px;}}
table{{border-collapse:collapse;margin:12px 0;}}
td,th{{padding:4px 10px;border-bottom:1px solid #ddd;text-align:left;}}
h1,h2{{font-weight:600;}}</style></head><body>
<h1>{_html.escape(title)}</h1>
<p>bars={self.bars} / final_equity={self.final_equity:.2f} /
profit={self.profit:.2f} / trades={self.trade_count}</p>
<p>data_fingerprint: <code>{_html.escape(self.data_fingerprint)}</code></p>
<p>result_fingerprint: <code>{_html.escape(self.reproducibility()['result_fingerprint'])}</code></p>
{data_meta_html}
{lookahead_html}
<h2>Metrics</h2><table>{metric_rows}</table>
{params_html}
{timings_html}
<h2>Trades</h2>{trades_html}
</body></html>'''
        if path:
            from pathlib import Path
            Path(path).write_text(body, encoding='utf-8')
        return body


def _data_meta_from_strategy(strategy) -> dict | None:
    """从策略已加载的 K 线提取数据快照元数据（P2-6 自动复现）✓"""
    datasets = getattr(strategy, '_btklinedataset', None) or {}
    try:
        from ..data.catalog import fingerprint_dataframe
    except Exception:                                            # noqa: BLE001
        return None
    contracts = []
    try:
        items = list(datasets.items())
    except Exception:                                            # noqa: BLE001
        return None
    for key, kline in items:
        frame = getattr(kline, 'pandas_object', None)
        if frame is None or not hasattr(frame, 'columns') or not len(frame):
            continue
        try:
            item = {
                'symbol': str(getattr(kline, 'symbol', '') or key),
                'cycle': int(getattr(kline, 'cycle', 0) or 0),
                'rows': int(len(frame)),
                'fingerprint': fingerprint_dataframe(frame),
            }
            if 'datetime' in frame.columns:
                item['start'] = str(frame['datetime'].iloc[0])
                item['end'] = str(frame['datetime'].iloc[-1])
            contracts.append(item)
        except Exception:                                        # noqa: BLE001
            continue
    return {'contracts': contracts} if contracts else None


def build_backtest_result(strategy, *, params: dict | None = None,
                          include_metrics: bool = True,
                          lookahead: dict | None = None,
                          data_meta: dict | None = None,
                          as_of=None) -> BacktestResult:
    """从已完成回测的 ``Strategy`` 实例构建 ``BacktestResult`` ✓"""
    equity_raw = getattr(strategy, 'profits', None)
    if equity_raw is None:
        try:
            equity_raw = strategy._account.get_profits()
        except Exception:                                        # noqa: BLE001
            equity_raw = pd.Series(dtype='float64')
    equity = pd.Series(equity_raw).copy()
    history_frames = _extract_history_frames(strategy)
    trades = _extract_trades(strategy, history_frames)
    positions = _extract_positions(history_frames)
    metrics: dict[str, float] = {}
    if include_metrics:
        try:
            raw_metrics = strategy._compute_backtest_metrics()
        except Exception:                                        # noqa: BLE001
            raw_metrics = None
        if isinstance(raw_metrics, dict):
            for key, value in raw_metrics.items():
                if key == 'formatted':
                    continue
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    continue
                if np.isfinite(number):
                    metrics[key] = number
    strategy_params = dict(getattr(strategy, 'params', None) or {})
    if params:
        strategy_params.update(dict(params))
    bars = max((len(frame) for _name, frame in history_frames), default=0)
    if not bars:
        bars = int(len(equity))
    if data_meta is None:
        data_meta = _data_meta_from_strategy(strategy)
    if as_of is not None:
        data_meta = dict(data_meta or {})
        data_meta['as_of'] = as_of
    return BacktestResult(
        equity=equity,
        trades=trades,
        positions=positions,
        metrics=metrics,
        params=strategy_params,
        data_fingerprint=_data_fingerprint(strategy),
        strategy_name=strategy.__class__.__name__,
        bars=int(bars),
        timings=dict(getattr(strategy, '_stage_timings', None) or {}),
        lookahead=lookahead,
        data_meta=data_meta,
        strategy=strategy,
    )
