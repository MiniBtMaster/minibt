"""``minibt lab`` 子命令（命令行用，不依赖策略类 ✓）

    minibt lab gate --stage backtest --metrics metrics.json
    minibt lab overfit --returns trades.csv --trials scan.csv --perf scan.csv
    minibt lab factor --factor df.csv --column rsi14 --price df.csv \\
                      --price-column close --out strategy-lab/factor_eval
    minibt lab ledger --root strategy-lab list
    minibt lab ledger --root strategy-lab add --record run.json

设计原则：**只吃文件、只吐文件/文本**，方便在脚本 / CRON / desk 里调用 ✓
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

__all__ = ['add_parser', 'run']


def add_parser(sub) -> None:
    """把 ``lab`` 挂到 ``minibt`` 的 subparsers 上 ✓"""
    lab = sub.add_parser(
        'lab', help='指标 / 策略开发流水线工具（因子评估 / 过拟合检验 / 门槛 / 台账）')
    lab_sub = lab.add_subparsers(dest='lab_command')

    gate = lab_sub.add_parser('gate', help='检查某个阶段是否达标（回测 / 稳健性 / 模拟 / 实盘）')
    gate.add_argument('--stage', required=True,
                      choices=('research', 'backtest', 'robustness',
                               'papertrade', 'live'))
    gate.add_argument('--metrics', required=True,
                      help='指标 JSON（文件路径或直接 JSON 字符串）')
    gate.add_argument('--rules', default=None,
                      help='自定义规则 JSON（可选）')
    gate.add_argument('--root', default=None,
                      help='流水线根目录（给了就记录到 pipeline.json）')
    gate.add_argument('--json', action='store_true', help='输出 JSON')

    overfit = lab_sub.add_parser('overfit', help='PSR / DSR / PBO 过拟合检验')
    overfit.add_argument('--returns', required=True,
                         help='收益率 CSV（一列）或净值 CSV（配合 --equity）')
    overfit.add_argument('--column', default=None, help='收益率列名')
    overfit.add_argument('--equity', action='store_true',
                         help='--returns 给的是净值 → 先转收益率')
    overfit.add_argument('--trials', default=None,
                         help='参数扫描 CSV（取单期夏普做 DSR 方差）')
    overfit.add_argument('--trial-column', default=None, help='扫描表的夏普列名')
    overfit.add_argument('--perf', default=None,
                         help='收益率矩阵 CSV（T×N，每列一组参数 → PBO）')
    overfit.add_argument('--json', action='store_true')

    factor = lab_sub.add_parser('factor', help='因子有效性评估（IC / ICIR / 分层 / 衰减）')
    factor.add_argument('--factor', required=True, help='因子 CSV')
    factor.add_argument('--column', required=True, help='因子列名')
    factor.add_argument('--price', default=None, help='价格 CSV（与因子同文件也行）')
    factor.add_argument('--price-column', default='close', help='价格列名')
    factor.add_argument('--horizons', default='1,2,3,5,10',
                        help='未来收益周期，逗号分隔')
    factor.add_argument('--out', default=None, help='结果落盘目录（可选）')
    factor.add_argument('--json', action='store_true')

    workflow = lab_sub.add_parser(
        'workflow', help='一条配置跑完：数据→特征→信号→组合→报告→台账')
    workflow.add_argument('--config', required=True,
                          help='YAML / JSON 配置文件（或直接 JSON 字符串）')
    workflow.add_argument('--root', default=None,
                          help='输出 / 台账根目录（默认从配置或当前目录 strategy-lab）')
    workflow.add_argument('--theme', choices=('dark', 'light'), default='dark')
    workflow.add_argument('--no-record', dest='no_record', action='store_true',
                          help='只跑不写台账')
    workflow.add_argument('--json', action='store_true')

    ledger = lab_sub.add_parser('ledger', help='实验台账（runs.jsonl / runs.csv）')
    ledger.add_argument('--root', default='strategy-lab', help='台账目录')
    ledger.add_argument('action', choices=('list', 'add', 'compare', 'manifest'))
    ledger.add_argument('--record', default=None,
                        help='add: 记录 JSON（文件路径或直接 JSON）')
    ledger.add_argument('--run-ids', default=None,
                        help='compare: 逗号分隔的 run_id')
    ledger.add_argument('--stage', default=None, help='list: 只看某阶段')
    ledger.add_argument('--json', action='store_true')


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def _load_json(value):
    """文件路径或 JSON 字符串 → dict ✓"""
    if isinstance(value, dict):
        return value
    text = str(value)
    path = Path(text)
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    return json.loads(text)


def _read_frame(path) -> pd.DataFrame:
    frame = pd.read_csv(Path(path))
    if frame.empty:
        raise ValueError(f'{path} 是空表')
    return frame


def _read_series(path, column=None, name='value') -> pd.Series:
    frame = _read_frame(path)
    if column:
        if column not in frame.columns:
            raise ValueError(f'列 {column!r} 不在 {list(frame.columns)}')
        series = frame[column]
    elif frame.shape[1] == 1:
        series = frame.iloc[:, 0]
    elif 'returns' in frame.columns:
        series = frame['returns']
    else:
        raise ValueError(f'表里有多列，请用 --column 指定：{list(frame.columns)}')
    return pd.Series(series.to_numpy(), name=name)


def _cmd_gate(args) -> int:
    from .gates import Pipeline, check_stage

    metrics = _load_json(args.metrics)
    rules = None
    if args.rules:
        payload = _load_json(args.rules)
        from .gates import Rule
        items = payload.get(args.stage, payload) if isinstance(payload, dict) else payload
        rules = [Rule(**item) for item in items]
    if args.root:
        report = Pipeline(args.root).check(args.stage, metrics, rules=rules)
    else:
        report = check_stage(args.stage, metrics, rules=rules)

    if args.json:
        print(json.dumps({'summary': report.summary(),
                          'rules': report.results},
                         ensure_ascii=False, indent=2))
    else:
        print(f'[minibt lab] 阶段 {report.stage}：'
              f'{"通过 ✓" if report.passed else "未通过 ✗"}')
        print(report.to_frame().to_string(index=False))
    return 0 if report.passed else 1


def _cmd_overfit(args) -> int:
    from .metrics import deflated_sharpe_ratio, pbo_cscv

    values = _read_series(args.returns, args.column, name='returns')
    if args.equity:
        from .metrics import equity_to_returns
        values = equity_to_returns(values)

    payload: dict = {'n_obs': int(values.dropna().size)}
    trial_sharpes = None
    if args.trials:
        trials = _read_frame(args.trials)
        column = args.trial_column
        if column is None:
            for candidate in ('sharpe', 'oos_sharpe', 'metric_sharpe'):
                if candidate in trials.columns:
                    column = candidate
                    break
        if column is None:
            raise ValueError(f'扫描表里找不到夏普列：{list(trials.columns)}')
        trial_sharpes = pd.to_numeric(trials[column], errors='coerce').dropna()

    payload['dsr'] = deflated_sharpe_ratio(values, trial_sharpes=trial_sharpes)
    if args.perf:
        perf = _read_frame(args.perf)
        numeric = perf.select_dtypes(include='number')
        payload['pbo'] = pbo_cscv(numeric)

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        dsr = payload['dsr']
        print(f'[minibt lab] 夏普（年化）: {dsr["sharpe_annual"]:.3f}  '
              f'单期: {dsr["sharpe_period"]:.4f}')
        print(f'[minibt lab] 尝试次数 N={dsr["n_trials"]}  '
              f'PSR={dsr["psr"]:.3f}  DSR={dsr["dsr"]:.3f}  '
              f'{"显著 ✓" if dsr["significant"] else "不显著 ✗"}')
        if 'pbo' in payload:
            pbo = payload['pbo']
            print(f'[minibt lab] PBO={pbo["pbo"]:.3f} '
                  f'（切分 {pbo["n_splits"]}，组合 {pbo["n_combos"]}）'
                  f'{"  低风险 ✓" if pbo["pbo"] <= 0.1 else "  过拟合风险高 ✗"}')
    # 退出码要能直接卡 CI：DSR 显著 **且** PBO 低才算通过 ✓
    ok = bool(payload['dsr'].get('significant'))
    if 'pbo' in payload:
        ok = ok and payload['pbo']['pbo'] <= 0.10
    return 0 if ok else 1


def _cmd_factor(args) -> int:
    from .factor import evaluate_factor

    frame = _read_frame(args.factor)
    if args.column not in frame.columns:
        raise ValueError(f'列 {args.column!r} 不在 {list(frame.columns)}')
    horizons = tuple(int(item) for item in
                     str(args.horizons).split(',') if str(item).strip())

    price = None
    if args.price:
        price_frame = frame if str(args.price) == str(args.factor) else _read_frame(
            args.price)
        if args.price_column not in price_frame.columns:
            raise ValueError(f'价格列 {args.price_column!r} 不在 '
                             f'{list(price_frame.columns)}')
        price = price_frame[args.price_column]
        price.index = frame.index

    report = evaluate_factor(frame[args.column], price=price,
                             name=args.column, horizons=horizons)
    if args.out:
        paths = report.save(args.out)
        report.meta['saved'] = paths
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2,
                         default=str))
    else:
        summary = report.summary()
        print(f'[minibt lab] 因子 {report.name}：'
              f'{"有效 ✓" if summary["passed"] else "无效 ✗"}')
        print(report.to_frame().to_string())
        for reason in summary['reasons']:
            print(f'  - {reason}')
    return 0 if report.verdict.get('passed') else 1


def _cmd_ledger(args) -> int:
    from .ledger import Ledger, RunRecord

    ledger = Ledger(args.root)
    if args.action == 'list':
        items = ledger.filter(stage=args.stage) if args.stage else ledger.records()
        if args.json:
            print(json.dumps([item.to_dict() for item in items],
                             ensure_ascii=False, indent=2, default=str))
        else:
            print(ledger.to_frame().to_string(index=False)
                  if items else '[minibt lab] 台账为空')
        return 0
    if args.action == 'add':
        if not args.record:
            raise ValueError('add 需要 --record（JSON 文件或字符串）')
        payload = _load_json(args.record)
        record = (RunRecord.from_dict(payload) if payload.get('run_id')
                  else RunRecord.create(**payload))
        ledger.add(record)
        print(f'[minibt lab] 已记录 {record.run_id}（{record.stage}）')
        return 0
    if args.action == 'compare':
        ids = [item.strip() for item in str(args.run_ids or '').split(',')
               if item.strip()]
        frame = ledger.compare(ids)
        print(frame.to_string() if not frame.empty else '[minibt lab] 没找到记录')
        return 0 if not frame.empty else 1
    payload = ledger.manifest()
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_workflow(args) -> int:
    from . import workflow as _workflow

    result = _workflow.run(args.config, root=args.root,
                           record=not bool(args.no_record),
                           theme=args.theme)
    if args.json:
        print(json.dumps(result.summary, ensure_ascii=False, indent=2,
                         default=str))
    else:
        summary = result.summary
        print(f'[minibt lab] 工作流 {summary["name"]}：'
              f'{summary["n_instruments"]} 标的 × {summary["n_dates"]} 天')
        metrics = summary.get('metrics') or {}
        for key in ('annual_return', 'sharpe', 'max_drawdown',
                    'information_ratio', 'ic_mean'):
            if key in metrics:
                print(f'  {key}: {metrics[key]:.4f}')
        print(f'  图表: {len(summary.get("charts") or {})} 个')
        print(f'  台账: {summary.get("ledger_id") or "（未记录）"}')
        print(f'  输出: {summary.get("output")}')
    return 0


_COMMANDS = {
    'gate': _cmd_gate,
    'overfit': _cmd_overfit,
    'factor': _cmd_factor,
    'ledger': _cmd_ledger,
    'workflow': _cmd_workflow,
}


def run(args) -> int:
    """``minibt lab ...`` 的入口 ✓"""
    handler = _COMMANDS.get(getattr(args, 'lab_command', None))
    if handler is None:
        print('[minibt lab] 用法：minibt lab {gate,overfit,factor,ledger} ...')
        print('提示：minibt lab gate --stage backtest --metrics metrics.json')
        return 2
    return handler(args)


def _build_for_test():      # pragma: no cover - 方便手动构建 parser
    parser = argparse.ArgumentParser(prog='minibt lab')
    sub = parser.add_subparsers(dest='command')
    add_parser(sub)
    return parser
